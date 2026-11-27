"""Fabricated complete-ID extraction and offline replay across all three roles.

The only HTTP server is an explicitly created loopback fixture. The snapshot
contains allocated non-identifier padding so a passing bounded transfer must
demonstrably fetch less than the complete source file.
"""
import hashlib
import http.server
import io
import json
from pathlib import Path
import re
import tempfile
import threading
import unittest

import h5py
import numpy as np

from hdf5_guard import extract_arrays, compare_replay
from identity_oracle import adjudicate
from range_transport import VersionBoundRangeFile, RangeCustodyError


MODIFIED = "Fri, 27 Nov 2026 00:00:00 GMT"
PADDING_BYTES = 4 * 1024 * 1024
ROLE_FILENAMES = {
    "BH_Bondi_release_product": "release.hdf5",
    "full_snapshot": "snapshot.hdf5",
    "ordinary_CAESAR_catalogue": "caesar.hdf5",
}


class FixtureHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        source = self.server.sources.get(self.path)
        if source is None:
            self.send_response(404)
            self.end_headers()
            return
        expected = source["etag"]
        if self.headers.get("If-Match") != expected:
            self.send_response(412)
            self.end_headers()
            return
        match = re.fullmatch(r"bytes=(\d+)-(\d+)", self.headers.get("Range", ""))
        if match is None:
            self.send_response(400)
            self.end_headers()
            return
        start, end = map(int, match.groups())
        blob = source["blob"]
        if not 0 <= start <= end < len(blob):
            self.send_response(416)
            self.end_headers()
            return
        self.server.requests.append({"path": self.path, "start": start, "end": end,
                                     "if_match": self.headers.get("If-Match")})
        data = blob[start:end + 1]
        self.send_response(206)
        self.send_header("ETag", '"changed-source"' if self.server.change_etag else expected)
        self.send_header("Last-Modified", MODIFIED)
        self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, len(blob)))
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass


class CompactPipelineTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="bh_j3r_pipeline_fixture_")
        self.root = Path(self.temporary.name)
        self.native = {
            "BH_Bondi_release_product": {
                "/ID": np.array([101.0, 202.0, np.nan, 301.0], dtype="<f8")},
            "full_snapshot": {
                "/PartType5/ParticleIDs": np.array([301, 202, 101, 999], dtype="<u8")},
            "ordinary_CAESAR_catalogue": {
                "/galaxy_data/GroupID": np.array([14, 90], dtype="<i8"),
                "/global_lists/galaxy_bhlist": np.array([90, -1, 14, -1], dtype="<i8"),
                "/galaxy_data/lists/bhlist": np.array([2, 0], dtype="<i8"),
                "/galaxy_data/bhlist_start": np.array([0, 1], dtype="<i8"),
                "/galaxy_data/bhlist_end": np.array([1, 2], dtype="<i8"),
            },
        }
        self.files = {}
        sources = {}
        for role, filename in ROLE_FILENAMES.items():
            path = self.root / filename
            with h5py.File(path, "w") as handle:
                if role == "full_snapshot":
                    handle.create_dataset("/non_allowlisted_padding",
                                          data=np.zeros(PADDING_BYTES, dtype=np.uint8))
                    handle.flush()
                for name, values in self.native[role].items():
                    parent, _, leaf = name.rpartition("/")
                    group = handle.require_group(parent or "/")
                    group.create_dataset(leaf, data=values)
                handle.flush()
            blob = path.read_bytes()
            self.files[role] = path
            sources["/" + filename] = {"blob": blob, "etag": '"%s-v1"' % filename}
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FixtureHandler)
        self.server.daemon_threads = True
        self.server.sources = sources
        self.server.requests = []
        self.server.change_etag = False
        self.server_stopped = False
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={"poll_interval": 0.01}, daemon=True)
        self.thread.start()
        self.origin = "http://127.0.0.1:%d" % self.server.server_port

    def stop_server(self):
        if not self.server_stopped:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(timeout=2)
            self.server_stopped = True

    def tearDown(self):
        self.stop_server()
        self.temporary.cleanup()

    def reader(self, role, offline=False):
        filename = ROLE_FILENAMES[role]
        source = self.server.sources["/" + filename]
        return VersionBoundRangeFile(
            url=self.origin + "/" + filename, etag=source["etag"],
            size=len(source["blob"]), last_modified=MODIFIED,
            cache_dir=self.root / (filename + ".cache"), offline=offline,
            page_bytes=65536, max_requests=64, max_bytes=1024 * 1024,
            allow_loopback=True, request_timeout=2,
        )

    def extract(self, role, offline=False):
        with self.reader(role, offline) as stream:
            with h5py.File(stream, "r") as handle:
                arrays, receipts = extract_arrays(handle, role, block_elements=2)
            stats = stream.stats
            manifest_path = stream.manifest_path
        manifest_hash = hashlib.sha256(manifest_path.read_bytes()).hexdigest()
        return arrays, receipts, stats, manifest_hash

    def test_complete_pipeline_then_stopped_server_replay(self):
        online = {}
        for role in ROLE_FILENAMES:
            arrays, receipts, stats, manifest_hash = self.extract(role)
            online[role] = (arrays, receipts, stats, manifest_hash)
            self.assertEqual(set(arrays), set(self.native[role]))
            for receipt in receipts:
                name = receipt["path"]
                original = self.native[role][name]
                self.assertEqual(arrays[name].dtype, original.dtype)
                self.assertEqual(arrays[name].tobytes(), original.tobytes())
                self.assertEqual(receipt["raw_array_sha256"], hashlib.sha256(original.tobytes()).hexdigest())
                self.assertTrue(receipt["complete_logical_extent"])
                intervals = receipt["coverage_intervals"]
                self.assertEqual([index for start, end in intervals for index in range(start, end)],
                                 list(range(len(original))))
            if role == "full_snapshot":
                self.assertGreaterEqual(receipts[0]["contiguous_offset"], PADDING_BYTES)
                self.assertLess(stats["bytes_fetched"], self.files[role].stat().st_size // 4)
                self.assertNotIn("/non_allowlisted_padding", arrays)
        request_count = len(self.server.requests)
        self.stop_server()
        replay = {}
        for role, (first_arrays, first_receipts, first_stats, first_manifest_hash) in online.items():
            arrays, receipts, stats, manifest_hash = self.extract(role, offline=True)
            self.assertTrue(compare_replay(first_arrays, first_receipts, arrays, receipts))
            self.assertEqual(manifest_hash, first_manifest_hash)
            self.assertEqual(stats["requests"], first_stats["requests"])
            self.assertTrue(stats["offline"])
            replay[role] = arrays
        self.assertEqual(len(self.server.requests), request_count)
        release = replay["BH_Bondi_release_product"]
        snapshot = replay["full_snapshot"]
        caesar = replay["ordinary_CAESAR_catalogue"]
        result = adjudicate(
            release["/ID"].tolist(), snapshot["/PartType5/ParticleIDs"].tolist(),
            caesar["/galaxy_data/GroupID"].tolist(), caesar["/global_lists/galaxy_bhlist"].tolist(),
            caesar["/galaxy_data/lists/bhlist"].tolist(), caesar["/galaxy_data/bhlist_start"].tolist(),
            caesar["/galaxy_data/bhlist_end"].tolist(),
        )
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["counts"]["exact_snapshot_match_rows"], 3)
        self.assertEqual(result["counts"]["host_assigned_rows"], 2)
        self.assertEqual(result["counts"]["no_galaxy_rows"], 1)
        self.assertEqual(result["counts"]["nonfinite_release_rows"], 1)
        self.assertEqual([(r["source_row"], r["snapshot_bh_index"], r["group_id"], r["status"])
                          for r in result["crosswalk"]], [
            (0, 2, 14, "EXACT_MATCH_HOST_ASSIGNED"),
            (1, 1, -1, "EXACT_MATCH_NO_GALAXY"),
            (2, None, None, "NONFINITE_RELEASE_ID"),
            (3, 0, 90, "EXACT_MATCH_HOST_ASSIGNED"),
        ])
        # The retained row representation is strict-JSON compatible, including NaN.
        json.dumps(result, allow_nan=False)

    def test_missing_cached_page_blocks_replay(self):
        self.extract("full_snapshot")
        self.stop_server()
        cache = self.root / "snapshot.hdf5.cache"
        next(cache.glob("page_*.bin")).unlink()
        with self.assertRaises(RangeCustodyError):
            self.extract("full_snapshot", offline=True)

    def test_tampered_cached_page_blocks_replay(self):
        self.extract("full_snapshot")
        self.stop_server()
        cache = self.root / "snapshot.hdf5.cache"
        page = next(cache.glob("page_*.bin"))
        data = bytearray(page.read_bytes())
        data[-1] ^= 1
        page.write_bytes(data)
        with self.assertRaises(RangeCustodyError):
            self.extract("full_snapshot", offline=True)

    def test_source_etag_change_blocks_uncached_range(self):
        with self.reader("full_snapshot") as reader:
            self.assertEqual(reader.read(8), self.files["full_snapshot"].read_bytes()[:8])
            self.server.change_etag = True
            reader.seek(-16, io.SEEK_END)
            with self.assertRaises(RangeCustodyError):
                reader.read(16)
            self.assertEqual(reader.stats["cached_pages"], 1)

    def test_incomplete_offline_cache_never_supplies_zero_holes(self):
        with self.reader("full_snapshot") as reader:
            reader.read(8)
        self.stop_server()
        # The ParticleIDs array is physically beyond the captured first page.
        with self.assertRaises((RangeCustodyError, OSError)):
            self.extract("full_snapshot", offline=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
