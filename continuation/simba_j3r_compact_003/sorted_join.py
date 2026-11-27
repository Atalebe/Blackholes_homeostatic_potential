"""Independent sorted-search implementation of the exact J3 identifier rule."""
from bisect import bisect_left
import math


class JoinHold(ValueError):
    pass


def check(test, reason):
    if not test:
        raise JoinHold(reason)


def sorted_crosswalk(release_ids, snapshot_ids, group_ids, global_bhlist,
                     bhlist, bhlist_start, bhlist_end):
    """Return PASS rows or HOLD without importing the dictionary-based oracle."""
    try:
        for seq in [release_ids, snapshot_ids, group_ids, global_bhlist, bhlist,
                    bhlist_start, bhlist_end]:
            check(type(seq) in (list, tuple), "NON_NATIVE_SEQUENCE")
        n, g = len(snapshot_ids), len(group_ids)
        check(all(type(v) is int and 0 <= v < 2**64 for v in snapshot_ids), "SNAPSHOT_ID_DOMAIN")
        ordered = sorted((v, index) for index, v in enumerate(snapshot_ids))
        keys = [v for v, index in ordered]
        check(all(keys[i] != keys[i-1] for i in range(1, len(keys))), "DUPLICATE_SNAPSHOT_ID")
        check(all(type(v) is int and 0 <= v < 2**64 for v in group_ids), "GROUP_ID_DOMAIN")
        sorted_groups = sorted(group_ids)
        check(all(sorted_groups[i] != sorted_groups[i-1] for i in range(1, g)), "DUPLICATE_GROUP_ID")
        check(len(global_bhlist) == n, "GLOBAL_MEMBERSHIP_LENGTH")
        for value in global_bhlist:
            check(type(value) is int and -1 <= value < 2**64, "GLOBAL_MEMBERSHIP_DOMAIN")
            if value >= 0:
                index = bisect_left(sorted_groups, value)
                check(index < g and sorted_groups[index] == value, "UNKNOWN_GLOBAL_GROUP_ID")
        check(len(bhlist_start) == g and len(bhlist_end) == g, "BOUND_VECTOR_LENGTH")
        intervals = []
        for row, (begin, end) in enumerate(zip(bhlist_start, bhlist_end)):
            check(type(begin) is int and type(end) is int and 0 <= begin <= end <= len(bhlist),
                  "INVALID_MEMBERSHIP_BOUNDS")
            if begin != end:
                intervals.append((begin, end, row))
        cursor = 0
        for begin, end, row in sorted(intervals):
            check(begin == cursor, "INCOMPLETE_OR_OVERLAPPING_FLAT_MEMBERSHIP")
            cursor = end
        check(cursor == len(bhlist), "INCOMPLETE_FLAT_MEMBERSHIP")
        reconstructed = [-1] * n
        assigned = set()
        for begin, end, row in intervals:
            for index in bhlist[begin:end]:
                check(type(index) is int and 0 <= index < n, "SERIALIZED_BH_INDEX_DOMAIN")
                check(index not in assigned, "REPEATED_SERIALIZED_BH_INDEX")
                assigned.add(index)
                reconstructed[index] = group_ids[row]
        check(reconstructed == list(global_bhlist), "GLOBAL_SERIALIZED_MEMBERSHIP_DISAGREEMENT")
        normalized, seen = [], set()
        for value in release_ids:
            check(type(value) in (int, float), "RELEASE_ID_TYPE")
            if type(value) is float:
                if not math.isfinite(value):
                    normalized.append(None)
                    continue
                check(value.is_integer() and abs(value) <= 2**53-1, "RELEASE_FLOAT_ID_DOMAIN")
            key = int(value)
            check(key not in seen, "DUPLICATE_RELEASE_ID")
            seen.add(key)
            normalized.append(key)
        rows = []
        for source_row, key in enumerate(normalized):
            if key is None:
                rows.append([source_row, None, None, "NONFINITE_RELEASE_ID"])
                continue
            index = bisect_left(keys, key)
            check(index < n and keys[index] == key, "UNMATCHED_FINITE_RELEASE_ID")
            original_index = ordered[index][1]
            group = global_bhlist[original_index]
            status = "EXACT_MATCH_NO_GALAXY" if group == -1 else "EXACT_MATCH_HOST_ASSIGNED"
            rows.append([source_row, original_index, group, status])
        return {"status": "PASS", "rows": rows}
    except JoinHold as exc:
        return {"status": "HOLD", "reason": str(exc), "rows": []}


def compare_with_oracle(inputs, oracle_result):
    independent = sorted_crosswalk(*inputs)
    check(independent["status"] == oracle_result["status"], "INDEPENDENT_ADJUDICATION_DISAGREEMENT")
    if independent["status"] == "PASS":
        expected = [[r["source_row"], r["snapshot_bh_index"], r["group_id"], r["status"]]
                    for r in oracle_result["crosswalk"]]
        check(independent["rows"] == expected, "INDEPENDENT_CROSSWALK_DISAGREEMENT")
    return {"status": "PASS_INDEPENDENT_SORTED_COMPARISON", "crosswalk_status": independent["status"],
            "rows_compared": len(independent["rows"]), "implementation": "sorted identifiers and binary search"}
