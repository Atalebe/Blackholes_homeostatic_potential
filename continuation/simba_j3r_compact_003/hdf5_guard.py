"""Allowlisted HDF5 identifier extraction, with complete ordinal coverage.

This module never opens a path reached by an external/soft link and rejects
virtual, external-storage, compound, reference, and variable-length datasets.
Only the declared primitive one-dimensional identifier arrays are decoded.
"""
from __future__ import annotations

import hashlib
from pathlib import PurePosixPath
import h5py
import numpy as np


FIELDS = {
    "BH_Bondi_release_product": ["/ID"],
    "full_snapshot": ["/PartType5/ParticleIDs"],
    "ordinary_CAESAR_catalogue": ["/galaxy_data/GroupID", "/global_lists/galaxy_bhlist",
        "/galaxy_data/lists/bhlist", "/galaxy_data/bhlist_start", "/galaxy_data/bhlist_end"],
}


class SchemaHold(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise SchemaHold(reason)


def guarded_dataset(handle, path, role, max_elements=10_000_000, max_bytes=134_217_728):
    require(role in FIELDS and path in FIELDS[role], "NON_ALLOWLISTED_DATASET")
    parts = PurePosixPath(path).parts
    require(parts[0] == "/" and ".." not in parts, "INVALID_DATASET_PATH")
    parent = handle
    for index, component in enumerate(parts[1:]):
        require(isinstance(parent, h5py.Group), "NON_GROUP_ANCESTOR")
        link = parent.get(component, getlink=True)
        require(isinstance(link, h5py.HardLink), "MISSING_OR_NON_HARD_LINK")
        parent = parent[component]
        if index < len(parts[1:]) - 1:
            require(isinstance(parent, h5py.Group), "NON_GROUP_ANCESTOR")
    dataset = parent
    require(isinstance(dataset, h5py.Dataset), "PATH_IS_NOT_DATASET")
    require(not dataset.is_virtual, "VIRTUAL_DATASET_FORBIDDEN")
    require(not dataset.external, "EXTERNAL_STORAGE_FORBIDDEN")
    require(dataset.ndim == 1 and dataset.shape is not None, "NON_VECTOR_DATASET")
    dtype = dataset.dtype
    require(dtype.fields is None and dtype.subdtype is None and dtype.metadata is None,
            "STRUCTURED_OR_METADATA_DTYPE_FORBIDDEN")
    if role == "BH_Bondi_release_product":
        require(dtype.kind == "f" and dtype.itemsize == 8, "RELEASE_ID_MUST_BE_F64")
    else:
        require(dtype.kind in "iu" and dtype.itemsize in (1, 2, 4, 8),
                "MEMBERSHIP_AND_SNAPSHOT_MUST_BE_PRIMITIVE_INTEGER")
    n = dataset.shape[0]
    require(n <= max_elements and n * dtype.itemsize <= max_bytes, "DECODED_RESOURCE_LIMIT")
    # A compressed chunk is decoded as a whole, including cells beyond a
    # dataset's current extent. Logical vector size alone does not bound it.
    chunks = dataset.chunks
    chunk_bytes = int(chunks[0]) * dtype.itemsize if chunks else None
    require(chunk_bytes is None or chunk_bytes <= max_bytes,
            "DECODED_CHUNK_RESOURCE_LIMIT")
    plist = dataset.id.get_create_plist()
    filters = []
    for i in range(plist.get_nfilters()):
        info = plist.get_filter(i)
        require(info[0] in (1, 2, 3), "UNQUALIFIED_HDF5_FILTER")
        filters.append({"id": int(info[0]), "flags": int(info[1]),
                        "parameters": list(info[2]), "name": info[3].decode("ascii", errors="replace")})
    metadata = {"path": path, "shape": list(dataset.shape), "dtype": dtype.str,
                "logical_bytes": n * dtype.itemsize,
                "chunks": list(chunks) if chunks else None,
                "declared_chunk_decoded_bytes": chunk_bytes,
                "filters": filters, "storage_bytes": int(dataset.id.get_storage_size()),
                "contiguous_offset": dataset.id.get_offset(),
                "hard_link_path_checked": True, "external_storage": False, "virtual": False}
    return dataset, metadata


def extract_arrays(handle, role, block_elements=262_144, max_elements=10_000_000,
                   max_decoded_bytes=134_217_728):
    require(type(block_elements) is int and block_elements > 0, "INVALID_READ_BLOCK")
    require(role in FIELDS, "UNKNOWN_SOURCE_ROLE")
    selected = [guarded_dataset(handle, path, role, max_elements, max_decoded_bytes)
                for path in FIELDS[role]]
    require(sum(meta["logical_bytes"] for _, meta in selected) <= max_decoded_bytes,
            "SOURCE_TOTAL_DECODED_RESOURCE_LIMIT")
    arrays, receipts = {}, []
    for dataset, metadata in selected:
        n = dataset.shape[0]
        result = np.empty((n,), dtype=dataset.dtype)
        coverage = []
        next_ordinal = 0
        for start in range(0, n, block_elements):
            end = min(n, start + block_elements)
            require(start == next_ordinal, "ORDINAL_COVERAGE_GAP")
            block = dataset[start:end]
            require(block.shape == (end-start,) and block.dtype == dataset.dtype,
                    "DECODED_BLOCK_SHAPE_OR_DTYPE_CHANGED")
            result[start:end] = block
            coverage.append([start, end])
            next_ordinal = end
        require(next_ordinal == n, "INCOMPLETE_DATASET")
        metadata.update(coverage_intervals=coverage, complete_logical_extent=True,
                        raw_array_sha256=hashlib.sha256(result.tobytes(order="C")).hexdigest())
        arrays[metadata["path"]] = result
        receipts.append(metadata)
    return arrays, receipts


def compare_replay(first_arrays, first_receipts, replay_arrays, replay_receipts):
    require(first_receipts == replay_receipts, "OFFLINE_SCHEMA_OR_ARRAY_HASH_DISAGREEMENT")
    require(set(first_arrays) == set(replay_arrays), "OFFLINE_DATASET_SET_CHANGED")
    for path in first_arrays:
        before, after = first_arrays[path], replay_arrays[path]
        require(before.dtype == after.dtype and before.shape == after.shape
                and before.tobytes(order="C") == after.tobytes(order="C"),
                "OFFLINE_ARRAY_BYTES_DISAGREE")
    return True
