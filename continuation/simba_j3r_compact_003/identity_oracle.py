#!/usr/bin/env python3
"""Independent exact released-ID / snapshot / CAESAR membership adjudicator.

This module uses only built-in Python values and does not read HDF5, contact a
server, or assert source custody. The caller must separately establish complete
source-dataset coverage and native storage dtypes before using its result.
Crosswalks contain identifiers and are intended for local retained evidence,
not console output or public publication.
"""
from __future__ import annotations

from collections import Counter
import math
from typing import Any


SAFE_FLOAT_INTEGER = (1 << 53) - 1
MAX_UINT64 = (1 << 64) - 1


def _representation(value: Any) -> dict[str, str]:
    if type(value) is float:
        if math.isnan(value):
            rendered = "nan"
        elif math.isinf(value):
            rendered = "+inf" if value > 0 else "-inf"
        else:
            rendered = repr(value)
        return {"kind": "float", "value": rendered}
    if type(value) is int:
        return {"kind": "int", "value": str(value)}
    if type(value) is bool:
        return {"kind": "bool", "value": str(value)}
    return {"kind": type(value).__name__, "value": "unsupported"}


def _release_id(value: Any) -> tuple[int | None, str | None]:
    if type(value) is int:
        if 0 <= value <= MAX_UINT64:
            return value, None
        return None, "INVALID_INTEGER_RELEASE_ID_RANGE"
    if type(value) is not float:
        return None, "INVALID_RELEASE_ID_TYPE"
    if not math.isfinite(value):
        return None, "NONFINITE_RELEASE_ID"
    if not value.is_integer():
        return None, "FRACTIONAL_RELEASE_ID"
    if abs(value) > SAFE_FLOAT_INTEGER:
        return None, "UNSAFE_FLOAT_RELEASE_ID"
    # int(-0.0) == 0 is deliberate: signed zeros name the same equality key.
    return int(value), None


def adjudicate(
    release_ids: list | tuple,
    snapshot_ids: list | tuple,
    group_ids: list | tuple,
    global_bhlist: list | tuple,
    bhlist: list | tuple,
    bhlist_start: list | tuple,
    bhlist_end: list | tuple,
) -> dict[str, Any]:
    """Return a deterministic PASS/HOLD receipt and a row-preserving crosswalk.

    Integer vectors require built-in int, excluding bool. Snapshot IDs use the
    full unsigned 64-bit domain. Finite float release identifiers must be exact
    integers within +/- (2**53 - 1); no rounding or nearest match is performed.
    Nonfinite released identifiers remain explicit unmatched rows and alone do
    not cause HOLD. All finite valid IDs must have exactly one snapshot match.

    Every flat membership ordinal must be covered by exactly one galaxy slice.
    Each snapshot BH may appear in at most one membership entry, and the full
    reconstructed membership must equal the global assignment, including -1.
    Empty slices are valid. No assumption of sorted or contiguous GroupIDs is
    made, and galaxy array ordinal is never substituted for GroupID.
    """
    vectors = {
        "release_ids": release_ids, "snapshot_ids": snapshot_ids,
        "group_ids": group_ids, "global_bhlist": global_bhlist,
        "bhlist": bhlist, "bhlist_start": bhlist_start, "bhlist_end": bhlist_end,
    }
    issues: Counter[str] = Counter()
    issue_positions: dict[str, list[int]] = {}

    def problem(code: str, position: int | None = None) -> None:
        issues[code] += 1
        if position is not None and len(issue_positions.setdefault(code, [])) < 8:
            issue_positions[code].append(position)

    for name, values in vectors.items():
        if type(values) not in (list, tuple):
            problem("INVALID_VECTOR_" + name.upper())
    if issues:
        return {"status": "HOLD", "reason_codes": sorted(issues),
                "issue_counts": dict(sorted(issues.items())), "issue_positions": {},
                "counts": {}, "crosswalk": [], "complete": False,
                "crosswalk_is_admitted": False,
                "custody_claim": "NOT_ASSESSED_BY_IDENTITY_ORACLE"}

    nrelease, nsnapshot = len(release_ids), len(snapshot_ids)
    ngroup, nflat = len(group_ids), len(bhlist)
    snapshot_index: dict[int, int] = {}
    duplicate_snapshot: set[int] = set()
    snapshot_valid = [False] * nsnapshot
    for index, value in enumerate(snapshot_ids):
        if type(value) is not int:
            problem("INVALID_SNAPSHOT_ID_TYPE", index)
        elif not 0 <= value <= MAX_UINT64:
            problem("INVALID_SNAPSHOT_ID_RANGE", index)
        else:
            snapshot_valid[index] = True
            if value in snapshot_index:
                problem("DUPLICATE_SNAPSHOT_ID", index)
                duplicate_snapshot.add(value)
            else:
                snapshot_index[value] = index

    group_index: dict[int, int] = {}
    duplicate_groups: set[int] = set()
    groups_valid = [False] * ngroup
    for ordinal, value in enumerate(group_ids):
        if type(value) is not int:
            problem("INVALID_GROUP_ID_TYPE", ordinal)
        elif not 0 <= value <= MAX_UINT64:
            problem("INVALID_GROUP_ID_RANGE", ordinal)
        else:
            groups_valid[ordinal] = True
            if value in group_index:
                problem("DUPLICATE_GROUP_ID", ordinal)
                duplicate_groups.add(value)
            else:
                group_index[value] = ordinal

    if len(global_bhlist) != nsnapshot:
        problem("GLOBAL_MEMBERSHIP_LENGTH_MISMATCH")
    global_valid = [False] * len(global_bhlist)
    for index, value in enumerate(global_bhlist):
        if type(value) is not int:
            problem("INVALID_GLOBAL_GROUP_ID_TYPE", index)
        elif value < -1 or value > MAX_UINT64:
            problem("INVALID_GLOBAL_GROUP_ID_RANGE", index)
        elif value >= 0 and value not in group_index:
            problem("UNKNOWN_GLOBAL_GROUP_ID", index)
        elif value in duplicate_groups:
            problem("AMBIGUOUS_GLOBAL_GROUP_ID", index)
        else:
            global_valid[index] = True

    if len(bhlist_start) != ngroup or len(bhlist_end) != ngroup:
        problem("MEMBERSHIP_BOUNDS_LENGTH_MISMATCH")
    intervals: list[tuple[int, int] | None] = [None] * ngroup
    coverage_delta = [0] * (nflat + 1)
    bounds_valid = len(bhlist_start) == ngroup and len(bhlist_end) == ngroup
    for ordinal in range(min(ngroup, len(bhlist_start), len(bhlist_end))):
        start, end = bhlist_start[ordinal], bhlist_end[ordinal]
        if type(start) is not int or type(end) is not int:
            problem("INVALID_MEMBERSHIP_BOUND_TYPE", ordinal)
            bounds_valid = False
        elif start < 0 or end < start or end > nflat:
            problem("INVALID_MEMBERSHIP_BOUND_RANGE", ordinal)
            bounds_valid = False
        else:
            intervals[ordinal] = (start, end)
            coverage_delta[start] += 1
            coverage_delta[end] -= 1

    coverage = 0
    coverage_valid = bounds_valid
    for ordinal in range(nflat):
        coverage += coverage_delta[ordinal]
        if coverage == 0:
            problem("UNCOVERED_FLAT_MEMBERSHIP_ENTRY", ordinal)
            coverage_valid = False
        elif coverage > 1:
            problem("OVERLAPPING_MEMBERSHIP_SLICES", ordinal)
            coverage_valid = False

    seen_members: set[int] = set()
    members_valid = True
    for ordinal, index in enumerate(bhlist):
        if type(index) is not int:
            problem("INVALID_MEMBERSHIP_INDEX_TYPE", ordinal)
            members_valid = False
        elif not 0 <= index < nsnapshot:
            problem("INVALID_MEMBERSHIP_INDEX_RANGE", ordinal)
            members_valid = False
        elif index in seen_members:
            problem("DUPLICATE_BH_MEMBERSHIP", ordinal)
            members_valid = False
        else:
            seen_members.add(index)

    serialized_membership: list[int] | None = None
    if coverage_valid and members_valid and all(groups_valid) and not duplicate_groups:
        serialized_membership = [-1] * nsnapshot
        # With disjoint exhaustive slices this visits each flat ordinal once.
        for galaxy_ordinal, interval in enumerate(intervals):
            assert interval is not None
            start, end = interval
            for ordinal in range(start, end):
                serialized_membership[bhlist[ordinal]] = group_ids[galaxy_ordinal]
        if len(global_bhlist) == nsnapshot:
            for index, assigned in enumerate(serialized_membership):
                if global_valid[index] and assigned != global_bhlist[index]:
                    problem("GLOBAL_SERIALIZED_MEMBERSHIP_CONTRADICTION", index)

    rows = []
    first_release_index: dict[int, int] = {}
    duplicate_release: set[int] = set()
    for source_row, original in enumerate(release_ids):
        key, classification = _release_id(original)
        row = {"source_row": source_row, "original_identifier": _representation(original),
               "normalized_id": key, "snapshot_bh_index": None, "group_id": None,
               "status": classification or "PENDING_EXACT_LOOKUP"}
        if classification == "NONFINITE_RELEASE_ID":
            pass
        elif classification is not None:
            problem(classification, source_row)
        else:
            assert key is not None
            if key in first_release_index:
                duplicate_release.add(key)
                problem("DUPLICATE_RELEASE_ID", source_row)
            else:
                first_release_index[key] = source_row
        rows.append(row)

    for row in rows:
        if row["status"] != "PENDING_EXACT_LOOKUP":
            continue
        key = row["normalized_id"]
        if key in duplicate_release:
            row["status"] = "DUPLICATE_RELEASE_ID"
        if key in duplicate_snapshot:
            row["status"] = "AMBIGUOUS_SNAPSHOT_MATCH"
            problem("AMBIGUOUS_SNAPSHOT_MATCH", row["source_row"])
            continue
        if key not in snapshot_index:
            row["status"] = "UNMATCHED_FINITE_RELEASE_ID"
            problem("UNMATCHED_FINITE_RELEASE_ID", row["source_row"])
            continue
        index = snapshot_index[key]
        row["snapshot_bh_index"] = index
        if len(global_bhlist) != nsnapshot or not global_valid[index]:
            if key not in duplicate_release:
                row["status"] = "HOST_ASSIGNMENT_UNQUALIFIED"
            continue
        row["group_id"] = global_bhlist[index]
        if serialized_membership is None or serialized_membership[index] != global_bhlist[index]:
            if key not in duplicate_release:
                row["status"] = "HOST_ASSIGNMENT_UNQUALIFIED"
            continue
        if key not in duplicate_release:
            row["status"] = "EXACT_MATCH_NO_GALAXY" if global_bhlist[index] == -1 else "EXACT_MATCH_HOST_ASSIGNED"

    status_counts = Counter(row["status"] for row in rows)
    status = "HOLD" if issues else "PASS"
    counts = {
        "release_rows": nrelease, "snapshot_bh_rows": nsnapshot,
        "galaxy_rows": ngroup, "flat_membership_rows": nflat,
        "finite_integral_release_rows": sum(row["normalized_id"] is not None for row in rows),
        "nonfinite_release_rows": status_counts["NONFINITE_RELEASE_ID"],
        "invalid_release_rows": sum(row["normalized_id"] is None and row["status"] != "NONFINITE_RELEASE_ID" for row in rows),
        "exact_snapshot_match_rows": sum(row["snapshot_bh_index"] is not None for row in rows),
        "finite_unmatched_rows": status_counts["UNMATCHED_FINITE_RELEASE_ID"],
        "host_assigned_rows": status_counts["EXACT_MATCH_HOST_ASSIGNED"],
        "no_galaxy_rows": status_counts["EXACT_MATCH_NO_GALAXY"],
        "snapshot_unhosted_rows": sum(value == -1 for value in global_bhlist if type(value) is int),
    }
    return {
        "status": status, "reason_codes": sorted(issues),
        "issue_counts": dict(sorted(issues.items())),
        "issue_positions": {code: issue_positions[code] for code in sorted(issue_positions)},
        "counts": dict(sorted(counts.items())), "row_status_counts": dict(sorted(status_counts.items())),
        "crosswalk": rows, "complete": True, "crosswalk_is_admitted": status == "PASS",
        "source_custody_required_separately": True,
        "custody_claim": "NOT_ASSESSED_BY_IDENTITY_ORACLE",
        "semantic_claim_cap": "Deterministic exact crosswalk only; no independent proof of released-ID semantics, time persistence, physical units, or memory.",
    }
