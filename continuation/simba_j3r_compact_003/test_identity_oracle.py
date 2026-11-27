#!/usr/bin/env python3
"""Fabricated identity fixtures; no real source arrays are read."""
from __future__ import annotations

import copy
import json
import math
import random
import unittest

from identity_oracle import adjudicate, MAX_UINT64, SAFE_FLOAT_INTEGER


def fixture():
    # Group IDs deliberately differ from galaxy-array ordinals.
    return {"release_ids": [303.0, 101.0, 202.0, float("nan")],
            "snapshot_ids": [101, 202, 303, 404],
            "group_ids": [40, 7], "global_bhlist": [7, -1, 40, 40],
            "bhlist": [2, 3, 0], "bhlist_start": [0, 2], "bhlist_end": [2, 3]}


class IdentityOracleTests(unittest.TestCase):
    def rejects(self, mutate, reason):
        source = fixture()
        mutate(source)
        result = adjudicate(**source)
        self.assertEqual(result["status"], "HOLD")
        self.assertIn(reason, result["reason_codes"])
        self.assertFalse(result["crosswalk_is_admitted"])
        self.assertEqual(len(result["crosswalk"]), len(source["release_ids"]))
        json.dumps(result, allow_nan=False)

    def test_exact_crosswalk_preserves_source_order_and_nonfinite(self):
        result = adjudicate(**fixture())
        self.assertEqual(result["status"], "PASS")
        self.assertEqual([r["snapshot_bh_index"] for r in result["crosswalk"]], [2, 0, 1, None])
        self.assertEqual([r["group_id"] for r in result["crosswalk"]], [40, 7, -1, None])
        self.assertEqual(result["counts"]["host_assigned_rows"], 2)
        self.assertEqual(result["counts"]["no_galaxy_rows"], 1)
        self.assertEqual(result["crosswalk"][-1]["original_identifier"]["value"], "nan")
        json.dumps(result, allow_nan=False)

    def test_all_nonfinite_rows_explicit_and_permitted(self):
        source = fixture()
        source["release_ids"] = [float("nan"), float("inf"), -float("inf")]
        result = adjudicate(**source)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["counts"]["nonfinite_release_rows"], 3)
        self.assertEqual([r["original_identifier"]["value"] for r in result["crosswalk"]], ["nan", "+inf", "-inf"])
        json.dumps(result, allow_nan=False)

    def test_empty_galaxy_interval(self):
        source = fixture()
        source["group_ids"].append(99)
        source["bhlist_start"].append(2)
        source["bhlist_end"].append(2)
        self.assertEqual(adjudicate(**source)["status"], "PASS")

    def test_nonmonotone_galaxy_intervals(self):
        source = fixture()
        source["group_ids"] = [7, 40]
        source["bhlist_start"], source["bhlist_end"] = [2, 0], [3, 2]
        self.assertEqual(adjudicate(**source)["status"], "PASS")

    def test_no_galaxies_all_snapshot_bhs_unhosted(self):
        result = adjudicate([1.0], [1, MAX_UINT64], [], [-1, -1], [], [], [])
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["counts"]["no_galaxy_rows"], 1)

    def test_uint64_above_signed_limit_is_retained(self):
        source = fixture()
        source["snapshot_ids"][3] = (1 << 63) + 5
        self.assertEqual(adjudicate(**source)["status"], "PASS")

    def test_maximum_uint64_exact_integer_join(self):
        # Synthetic integer adapter path only; real released dtype is float64.
        result = adjudicate([MAX_UINT64], [MAX_UINT64], [8], [8], [0], [0], [1])
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["crosswalk"][0]["normalized_id"], MAX_UINT64)

    def test_safe_float_boundary(self):
        result = adjudicate([float(SAFE_FLOAT_INTEGER)], [SAFE_FLOAT_INTEGER], [], [-1], [], [], [])
        self.assertEqual(result["status"], "PASS")

    def test_unsafe_float_boundary_rejected_without_rounding(self):
        self.rejects(lambda x: x["release_ids"].__setitem__(0, float(1 << 53)), "UNSAFE_FLOAT_RELEASE_ID")

    def test_fractional_release_identifier(self):
        self.rejects(lambda x: x["release_ids"].__setitem__(0, 303.25), "FRACTIONAL_RELEASE_ID")

    def test_boolean_release_identifier(self):
        self.rejects(lambda x: x["release_ids"].__setitem__(0, True), "INVALID_RELEASE_ID_TYPE")

    def test_string_release_identifier(self):
        self.rejects(lambda x: x["release_ids"].__setitem__(0, "303"), "INVALID_RELEASE_ID_TYPE")

    def test_duplicate_release_identifier(self):
        self.rejects(lambda x: x["release_ids"].__setitem__(1, 303.0), "DUPLICATE_RELEASE_ID")

    def test_signed_zero_duplicate_normalizes_to_same_key(self):
        result = adjudicate([0.0, -0.0], [0], [], [-1], [], [], [])
        self.assertEqual(result["status"], "HOLD")
        self.assertIn("DUPLICATE_RELEASE_ID", result["reason_codes"])
        self.assertEqual(result["crosswalk"][1]["original_identifier"]["value"], "-0.0")

    def test_signed_zero_single_valid(self):
        result = adjudicate([-0.0], [0], [], [-1], [], [], [])
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["crosswalk"][0]["normalized_id"], 0)

    def test_finite_unmatched_retained(self):
        self.rejects(lambda x: x["release_ids"].__setitem__(0, 999.0), "UNMATCHED_FINITE_RELEASE_ID")

    def test_negative_finite_release_retained_unmatched(self):
        self.rejects(lambda x: x["release_ids"].__setitem__(0, -1.0), "UNMATCHED_FINITE_RELEASE_ID")

    def test_duplicate_snapshot_identifier(self):
        self.rejects(lambda x: x["snapshot_ids"].__setitem__(3, 303), "DUPLICATE_SNAPSHOT_ID")

    def test_snapshot_float_is_not_coerced(self):
        self.rejects(lambda x: x["snapshot_ids"].__setitem__(0, 101.0), "INVALID_SNAPSHOT_ID_TYPE")

    def test_snapshot_boolean_is_not_integer(self):
        self.rejects(lambda x: x["snapshot_ids"].__setitem__(0, True), "INVALID_SNAPSHOT_ID_TYPE")

    def test_snapshot_negative_rejected(self):
        self.rejects(lambda x: x["snapshot_ids"].__setitem__(3, -1), "INVALID_SNAPSHOT_ID_RANGE")

    def test_snapshot_uint64_overflow_rejected(self):
        self.rejects(lambda x: x["snapshot_ids"].__setitem__(3, MAX_UINT64 + 1), "INVALID_SNAPSHOT_ID_RANGE")

    def test_duplicate_group_id(self):
        self.rejects(lambda x: x["group_ids"].__setitem__(1, 40), "DUPLICATE_GROUP_ID")

    def test_boolean_group_id(self):
        self.rejects(lambda x: x["group_ids"].__setitem__(1, True), "INVALID_GROUP_ID_TYPE")

    def test_negative_group_id(self):
        self.rejects(lambda x: x["group_ids"].__setitem__(1, -1), "INVALID_GROUP_ID_RANGE")

    def test_unknown_global_group(self):
        self.rejects(lambda x: x["global_bhlist"].__setitem__(0, 99), "UNKNOWN_GLOBAL_GROUP_ID")

    def test_negative_global_group_other_than_minus_one(self):
        self.rejects(lambda x: x["global_bhlist"].__setitem__(1, -2), "INVALID_GLOBAL_GROUP_ID_RANGE")

    def test_boolean_global_group(self):
        self.rejects(lambda x: x["global_bhlist"].__setitem__(1, False), "INVALID_GLOBAL_GROUP_ID_TYPE")

    def test_global_length_short(self):
        self.rejects(lambda x: x["global_bhlist"].pop(), "GLOBAL_MEMBERSHIP_LENGTH_MISMATCH")

    def test_global_length_long(self):
        self.rejects(lambda x: x["global_bhlist"].append(-1), "GLOBAL_MEMBERSHIP_LENGTH_MISMATCH")

    def test_bounds_wrong_count(self):
        self.rejects(lambda x: x["bhlist_start"].pop(), "MEMBERSHIP_BOUNDS_LENGTH_MISMATCH")

    def test_bounds_boolean(self):
        self.rejects(lambda x: x["bhlist_start"].__setitem__(0, False), "INVALID_MEMBERSHIP_BOUND_TYPE")

    def test_bounds_float(self):
        self.rejects(lambda x: x["bhlist_end"].__setitem__(0, 2.0), "INVALID_MEMBERSHIP_BOUND_TYPE")

    def test_reversed_bounds(self):
        self.rejects(lambda x: x["bhlist_start"].__setitem__(0, 3), "INVALID_MEMBERSHIP_BOUND_RANGE")

    def test_out_of_range_bounds(self):
        self.rejects(lambda x: x["bhlist_end"].__setitem__(1, 4), "INVALID_MEMBERSHIP_BOUND_RANGE")

    def test_overlapping_intervals(self):
        self.rejects(lambda x: x["bhlist_start"].__setitem__(1, 1), "OVERLAPPING_MEMBERSHIP_SLICES")

    def test_uncovered_flat_ordinal(self):
        self.rejects(lambda x: x["bhlist_end"].__setitem__(0, 1), "UNCOVERED_FLAT_MEMBERSHIP_ENTRY")

    def test_duplicate_member_even_with_disjoint_slices(self):
        self.rejects(lambda x: x["bhlist"].__setitem__(2, 2), "DUPLICATE_BH_MEMBERSHIP")

    def test_invalid_member_boolean(self):
        self.rejects(lambda x: x["bhlist"].__setitem__(0, True), "INVALID_MEMBERSHIP_INDEX_TYPE")

    def test_invalid_member_out_of_range(self):
        self.rejects(lambda x: x["bhlist"].__setitem__(0, 4), "INVALID_MEMBERSHIP_INDEX_RANGE")

    def test_serialized_host_disagrees(self):
        self.rejects(lambda x: x["global_bhlist"].__setitem__(0, 40), "GLOBAL_SERIALIZED_MEMBERSHIP_CONTRADICTION")

    def test_global_host_assignment_missing_from_serialized_list(self):
        self.rejects(lambda x: x["global_bhlist"].__setitem__(1, 7), "GLOBAL_SERIALIZED_MEMBERSHIP_CONTRADICTION")

    def test_serialized_member_declared_globally_unhosted(self):
        self.rejects(lambda x: x["global_bhlist"].__setitem__(0, -1), "GLOBAL_SERIALIZED_MEMBERSHIP_CONTRADICTION")

    def test_invalid_vector_no_implicit_iteration(self):
        source = fixture()
        source["snapshot_ids"] = "101,202,303,404"
        result = adjudicate(**source)
        self.assertEqual(result["status"], "HOLD")
        self.assertFalse(result["complete"])

    def test_input_values_are_not_modified(self):
        source = fixture()
        before = copy.deepcopy(source)
        adjudicate(**source)
        for key in source:
            for left, right in zip(source[key], before[key]):
                if type(left) is float and math.isnan(left):
                    self.assertTrue(math.isnan(right))
                else:
                    self.assertEqual(left, right)

    def test_random_valid_lookup_against_exhaustive_scanner(self):
        rng = random.Random(628314)
        for case in range(400):
            n = rng.randrange(1, 23)
            particles = rng.sample(range(100, 50000), n)
            galaxies = rng.sample(range(50, 100), rng.randrange(0, 6))
            assigned = [rng.choice([-1] + galaxies) for _ in particles]
            flat, starts, ends = [], [], []
            for group in galaxies:
                starts.append(len(flat))
                flat.extend(i for i in range(n) if assigned[i] == group)
                ends.append(len(flat))
            order = rng.sample(range(n), rng.randrange(0, n + 1))
            release = [float(particles[i]) for i in order] + [float("nan")]
            result = adjudicate(release, particles, galaxies, assigned, flat, starts, ends)
            self.assertEqual(result["status"], "PASS", msg="fabricated case " + str(case))
            # This oracle independently exhaustively scans values and every
            # galaxy slice, without using the implementation's dictionary.
            for row, value in zip(result["crosswalk"], release):
                if not math.isfinite(value):
                    self.assertEqual(row["status"], "NONFINITE_RELEASE_ID")
                    continue
                matches = [j for j, candidate in enumerate(particles) if candidate == value]
                self.assertEqual(len(matches), 1)
                hosts = [galaxies[g] for g in range(len(galaxies))
                         if matches[0] in flat[starts[g]:ends[g]]]
                expected_host = hosts[0] if hosts else -1
                self.assertEqual(row["snapshot_bh_index"], matches[0])
                self.assertEqual(row["group_id"], expected_host)
                self.assertEqual(expected_host, assigned[matches[0]])


if __name__ == "__main__":
    unittest.main(verbosity=2)
