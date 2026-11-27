import tempfile
import unittest
from pathlib import Path
import h5py
import numpy as np
from hdf5_guard import SchemaHold, guarded_dataset, extract_arrays, compare_replay


class HDF5GuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "fixture.hdf5"

    def tearDown(self):
        self.tmp.cleanup()

    def test_contiguous_big_endian_unsigned_full_coverage(self):
        expected = np.array([0, 2**63+5, 2**64-1], dtype=">u8")
        with h5py.File(self.path, "w") as f:
            f.create_dataset("/PartType5/ParticleIDs", data=expected)
        with h5py.File(self.path, "r") as f:
            arrays, receipts = extract_arrays(f, "full_snapshot", block_elements=2)
        self.assertEqual(arrays["/PartType5/ParticleIDs"].tobytes(), expected.tobytes())
        self.assertEqual(receipts[0]["coverage_intervals"], [[0, 2], [2, 3]])
        self.assertEqual(arrays["/PartType5/ParticleIDs"].tolist(), [0, 2**63+5, 2**64-1])

    def test_chunked_compressed_coverage_and_replay(self):
        with h5py.File(self.path, "w") as f:
            f.create_dataset("/PartType5/ParticleIDs", data=np.arange(101,dtype="u8"),
                             chunks=(13,), compression="gzip", shuffle=True, fletcher32=True)
        with h5py.File(self.path, "r") as f:
            a, r = extract_arrays(f, "full_snapshot", block_elements=17)
        with h5py.File(self.path, "r") as f:
            b, s = extract_arrays(f, "full_snapshot", block_elements=17)
        self.assertTrue(compare_replay(a, r, b, s))
        b["/PartType5/ParticleIDs"][1] = 999
        with self.assertRaises(SchemaHold):
            compare_replay(a, r, b, s)

    def test_release_float_bits_and_nonfinite_preserved(self):
        data = np.array([-0.0, float("nan"), float("inf"), 42.0], dtype="f8")
        with h5py.File(self.path, "w") as f:
            f.create_dataset("ID", data=data)
        with h5py.File(self.path, "r") as f:
            a, _ = extract_arrays(f, "BH_Bondi_release_product")
        self.assertEqual(a["/ID"].tobytes(), data.tobytes())

    def test_external_link_rejected(self):
        with h5py.File(self.path, "w") as f:
            f["PartType5"] = h5py.ExternalLink("unopened_missing.h5", "/external")
        with h5py.File(self.path, "r") as f:
            with self.assertRaisesRegex(SchemaHold, "NON_HARD"):
                extract_arrays(f, "full_snapshot")

    def test_soft_link_ancestor_rejected(self):
        with h5py.File(self.path, "w") as f:
            f.create_dataset("real/ParticleIDs", data=[1,2])
            f["PartType5"] = h5py.SoftLink("/real")
        with h5py.File(self.path, "r") as f:
            with self.assertRaisesRegex(SchemaHold, "NON_HARD"):
                extract_arrays(f, "full_snapshot")

    def test_soft_link_leaf_rejected(self):
        with h5py.File(self.path, "w") as f:
            f.create_dataset("real", data=[1,2])
            f["PartType5/ParticleIDs"] = h5py.SoftLink("/real")
        with h5py.File(self.path, "r") as f:
            with self.assertRaisesRegex(SchemaHold, "NON_HARD"):
                extract_arrays(f, "full_snapshot")

    def test_virtual_dataset_rejected(self):
        layout = h5py.VirtualLayout(shape=(3,), dtype="u8")
        layout[:] = h5py.VirtualSource("unopened_missing.h5", "/ids", shape=(3,))
        with h5py.File(self.path, "w") as f:
            f.create_virtual_dataset("PartType5/ParticleIDs", layout)
        with h5py.File(self.path, "r") as f:
            with self.assertRaisesRegex(SchemaHold, "VIRTUAL"):
                extract_arrays(f, "full_snapshot")

    def test_external_storage_rejected_before_read(self):
        with h5py.File(self.path, "w") as f:
            f.create_dataset("PartType5/ParticleIDs", shape=(3,), dtype="u8",
                             external=[("unopened_missing.bin",0,24)])
        with h5py.File(self.path, "r") as f:
            with self.assertRaisesRegex(SchemaHold, "EXTERNAL_STORAGE"):
                extract_arrays(f, "full_snapshot")

    def test_non_allowlisted_scientific_field_rejected(self):
        with h5py.File(self.path, "w") as f:
            f.create_dataset("Mdot_bondi", data=[1.,2.])
        with h5py.File(self.path, "r") as f:
            with self.assertRaisesRegex(SchemaHold, "NON_ALLOWLISTED"):
                guarded_dataset(f, "/Mdot_bondi", "BH_Bondi_release_product")

    def test_resource_limit_before_decode(self):
        with h5py.File(self.path, "w") as f:
            f.create_dataset("PartType5/ParticleIDs", shape=(1001,), dtype="u8")
        with h5py.File(self.path, "r") as f:
            with self.assertRaisesRegex(SchemaHold, "RESOURCE"):
                extract_arrays(f, "full_snapshot", max_elements=1000)

    def test_chunk_resource_limit_before_decode(self):
        # The 24-byte logical vector fits, but decoding its 128-byte chunk
        # would exceed the declared 64-byte per-source decoded budget.
        with h5py.File(self.path, "w") as f:
            f.create_dataset("PartType5/ParticleIDs", shape=(3,), maxshape=(None,),
                             chunks=(16,), dtype="u8", compression="gzip")
        with h5py.File(self.path, "r") as f:
            with self.assertRaisesRegex(SchemaHold, "CHUNK_RESOURCE"):
                extract_arrays(f, "full_snapshot", max_decoded_bytes=64)

    def test_invalid_dtypes(self):
        for name, dtype in [("bool", "?"), ("float", "f8"), ("complex", "c16"),
                            ("compound", np.dtype([("a","u8")])),
                            ("vlen", h5py.string_dtype())]:
            with self.subTest(name=name):
                with h5py.File(self.path, "w") as f:
                    f.create_dataset("PartType5/ParticleIDs", shape=(2,), dtype=dtype)
                with h5py.File(self.path, "r") as f:
                    with self.assertRaises(SchemaHold):
                        extract_arrays(f, "full_snapshot")

    def test_missing_dataset_rejected(self):
        with h5py.File(self.path, "w") as f:
            f.create_group("PartType5")
        with h5py.File(self.path, "r") as f:
            with self.assertRaises(SchemaHold):
                extract_arrays(f, "full_snapshot")

    def test_nonvector_rejected(self):
        with h5py.File(self.path, "w") as f:
            f.create_dataset("PartType5/ParticleIDs", shape=(2,2), dtype="u8")
        with h5py.File(self.path, "r") as f:
            with self.assertRaisesRegex(SchemaHold, "NON_VECTOR"):
                extract_arrays(f, "full_snapshot")

    def test_empty_membership_vectors_allowed(self):
        paths=["galaxy_data/GroupID", "global_lists/galaxy_bhlist", "galaxy_data/lists/bhlist",
               "galaxy_data/bhlist_start", "galaxy_data/bhlist_end"]
        with h5py.File(self.path, "w") as f:
            for path in paths:
                f.create_dataset(path, shape=(0,), dtype="i8")
        with h5py.File(self.path, "r") as f:
            arrays, receipts=extract_arrays(f, "ordinary_CAESAR_catalogue")
        self.assertEqual(len(arrays),5)
        self.assertTrue(all(r["complete_logical_extent"] for r in receipts))


if __name__ == "__main__":
    unittest.main(verbosity=2)
