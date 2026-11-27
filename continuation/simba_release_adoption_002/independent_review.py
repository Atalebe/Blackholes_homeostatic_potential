#!/usr/bin/env python3
"""Independent, metadata-only review of the scoped BH/SIMBA P2/P3 adoption.

This reviewer opens only the two supplied JSON documents. It independently pins
the original three product identities, digests, sizes and row counts, then checks
the custody receipts and the narrowly scoped gate disposition. It does not read
correspondence, HDF5 payloads, or scientific arrays, and does not independently
rehash the data files. The acquisition/adoption runner owns those byte checks.

The contract must declare ``required_gates``. The result must contain exactly
those gate names, with literal "PASS" values, and an explicit two-field scope.
No third-party packages are needed.
"""

from __future__ import annotations

import argparse
import copy
import json
from pathlib import Path, PurePosixPath
import re
import sys
from typing import Any


EXPECTED_SCOPE = {
    "run": "m100n1024/s50",
    "fields": ["/Mdot_bondi", "/a"],
}
EXPECTED_GATE_STATE = {
    "P1": "PASS",
    "P2": "PASS",
    "P3_C1": "PASS",
    "P3_C2": "PASS",
    "P3": "PASS",
    "J3": "HOLD",
    "P4": "HOLD",
    "P6": "HOLD",
}
PINS = {
    39: (
        "BH_Bondi_m100n1024_039.hdf5",
        2365632,
        "31830daeb82bfe6c470831dbd20db21f8721d236159df4832188af44fc900de2",
        8652,
    ),
    95: (
        "BH_Bondi_m100n1024_095.hdf5",
        10001488,
        "53e018e15468631e9ec19a1adf1563a9111fab3a045d36228e44ef71ffc3c42f",
        36725,
    ),
    151: (
        "BH_Bondi_m100n1024_151.hdf5",
        15137936,
        "02f297f3e9d64ea33b9c65cf2b9e9f6be07c0dfcae5d91c0476edd6d90716e83",
        55609,
    ),
}
TOTAL_ROWS = 100986
TOTAL_BYTES = 27505056
METADATA_VERDICT = "MATCHES_PINNED_METADATA_BY_IDENTICAL_BYTES"
SOURCE_PREFIX = "http://simba.roe.ac.uk/simdata/m100n1024/s50/catalogs/"
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")


class ReviewError(ValueError):
    """The documents do not establish the narrowly declared disposition."""


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise ReviewError(reason)


def strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ReviewError("DUPLICATE_JSON_KEY")
        result[key] = value
    return result


def reject_constant(_value: str) -> None:
    raise ReviewError("NONFINITE_JSON_LITERAL")


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=strict_object,
        parse_constant=reject_constant,
    )
    require(type(value) is dict, "DOCUMENT_MUST_BE_OBJECT")
    return value


def products_by_snapshot(value: Any, label: str) -> dict[int, dict[str, Any]]:
    require(type(value) is list and len(value) == 3, label + "_EXACTLY_THREE_PRODUCTS")
    indexed: dict[int, dict[str, Any]] = {}
    for product in value:
        require(type(product) is dict, label + "_PRODUCT_MUST_BE_OBJECT")
        snapshot = product.get("snapshot")
        require(type(snapshot) is int and snapshot in PINS, label + "_UNKNOWN_SNAPSHOT")
        require(snapshot not in indexed, label + "_DUPLICATE_SNAPSHOT")
        filename, size, digest, rows = PINS[snapshot]
        require(product.get("filename") == filename, label + "_FILENAME_MISMATCH")
        require(type(product.get("bytes")) is int and product["bytes"] == size,
                label + "_BYTE_SIZE_MISMATCH")
        require(product.get("sha256") == digest, label + "_FROZEN_DIGEST_MISMATCH")
        require(type(product.get("rows")) is int and product["rows"] == rows,
                label + "_ROW_COUNT_MISMATCH")
        require(product.get("source_url") == SOURCE_PREFIX + filename,
                label + "_ORIGIN_URL_MISMATCH")
        indexed[snapshot] = product
    require(set(indexed) == set(PINS), label + "_SNAPSHOT_SET_MISMATCH")
    require(sum(p["rows"] for p in indexed.values()) == TOTAL_ROWS,
            label + "_TOTAL_ROWS_MISMATCH")
    require(sum(p["bytes"] for p in indexed.values()) == TOTAL_BYTES,
            label + "_TOTAL_BYTES_MISMATCH")
    return indexed


def validate(report: dict[str, Any], contract: dict[str, Any]) -> dict[str, Any]:
    require(type(report) is dict and type(contract) is dict, "DOCUMENT_MUST_BE_OBJECT")
    require(contract.get("scope") == EXPECTED_SCOPE, "CONTRACT_SCOPE_EXPANDED_OR_CHANGED")
    require(report.get("scope") == EXPECTED_SCOPE, "REPORT_SCOPE_EXPANDED_OR_CHANGED")

    required_gates = contract.get("required_gates")
    require(type(required_gates) is list and bool(required_gates),
            "CONTRACT_REQUIRED_GATES_MISSING")
    require(all(type(g) is str and bool(g.strip()) for g in required_gates),
            "CONTRACT_GATE_NAME_INVALID")
    require(len(set(required_gates)) == len(required_gates), "CONTRACT_GATE_NAME_DUPLICATE")
    gates = report.get("gates")
    require(type(gates) is dict and set(gates) == set(required_gates),
            "REPORT_GATE_SET_MISMATCH")
    require(all(type(v) is str and v == "PASS" for v in gates.values()),
            "REPORT_GATE_NOT_PASS")

    parents = contract.get("parent_sources")
    require(type(parents) is list and bool(parents), "PARENT_SOURCES_MISSING")
    parent_keys: set[str] = set()
    for parent in parents:
        require(type(parent) is dict, "PARENT_SOURCE_MUST_BE_OBJECT")
        key, path, digest = parent.get("key"), parent.get("path"), parent.get("sha256")
        require(type(key) is str and bool(key.strip()), "PARENT_SOURCE_KEY_INVALID")
        require(key not in parent_keys, "PARENT_SOURCE_KEY_DUPLICATE")
        require(type(path) is str and bool(path.strip()), "PARENT_SOURCE_PATH_INVALID")
        require(type(digest) is str and SHA256_RE.fullmatch(digest) is not None,
                "PARENT_SOURCE_DIGEST_INVALID")
        parent_keys.add(key)

    contract_products = products_by_snapshot(contract.get("products"), "CONTRACT")
    actual_products = products_by_snapshot(report.get("products"), "REPORT")
    actual_paths: set[str] = set()
    for snapshot in sorted(PINS):
        product, frozen = actual_products[snapshot], contract_products[snapshot]
        require(product.get("current_sha256") == frozen["sha256"],
                "CURRENT_FILE_DIGEST_MISMATCH")
        require(type(product.get("current_bytes")) is int
                and product["current_bytes"] == frozen["bytes"],
                "CURRENT_FILE_BYTE_SIZE_MISMATCH")
        path = product.get("actual_path")
        require(type(path) is str and PurePosixPath(path).is_absolute(),
                "ACTUAL_PATH_NOT_ABSOLUTE")
        require(PurePosixPath(path).name == frozen["filename"],
                "ACTUAL_PATH_FILENAME_MISMATCH")
        require(path not in actual_paths, "ACTUAL_PATH_DUPLICATE")
        require(".." not in PurePosixPath(path).parts, "ACTUAL_PATH_NOT_NORMALIZED")
        actual_paths.add(path)
        require(product.get("metadata_validation") == METADATA_VERDICT,
                "PINNED_METADATA_NOT_VALIDATED")

    require(report.get("scoped_gate_state") == EXPECTED_GATE_STATE,
            "SCOPED_GATE_STATE_MISMATCH_OR_HOLD_CLEARED")
    for name in ("scientific_payload_values_read", "identifier_payload_values_read",
                 "scientific_models_run"):
        require(type(report.get(name)) is int and report[name] == 0,
                "NONZERO_OR_INVALID_" + name.upper())
    require(report.get("protected_state_unchanged") is True, "PROTECTED_STATE_CHANGED")
    require(report.get("no_network_requests") is True, "NETWORK_REQUESTS_NOT_EXCLUDED")
    if "total_rows" in report:
        require(type(report["total_rows"]) is int and report["total_rows"] == TOTAL_ROWS,
                "REPORT_AGGREGATE_ROWS_MISMATCH")

    return {
        "status": "PASS_INDEPENDENT_SCOPED_ADOPTION_REVIEW",
        "scope": copy.deepcopy(EXPECTED_SCOPE),
        "products_verified_against_independent_pins": len(PINS),
        "total_rows": TOTAL_ROWS,
        "total_bytes": TOTAL_BYTES,
        "technical_gates_checked": len(required_gates),
        "parent_source_declarations_checked": len(parents),
        "scoped_gate_state": copy.deepcopy(EXPECTED_GATE_STATE),
        "reviewer_input_files_opened": 2,
        "reviewer_private_messages_opened": 0,
        "reviewer_scientific_payload_values_read": 0,
        "reviewer_network_requests": 0,
        "limitation": "Independent receipt/contract consistency review; data-file rehashing remains the adoption runner's recorded work.",
    }


def selftest() -> dict[str, Any]:
    products = [
        {"snapshot": snap, "filename": filename, "bytes": size, "sha256": digest,
         "rows": rows, "source_url": SOURCE_PREFIX + filename}
        for snap, (filename, size, digest, rows) in PINS.items()
    ]
    contract = {
        "scope": copy.deepcopy(EXPECTED_SCOPE),
        "required_gates": ["source_custody", "three_product_rehash", "scope_adoption"],
        "products": products,
        "parent_sources": [{"key": "fixture_only", "path": "/fixture/parent.json", "sha256": "a" * 64}],
    }
    report = {
        "scope": copy.deepcopy(EXPECTED_SCOPE),
        "gates": {key: "PASS" for key in contract["required_gates"]},
        "products": [dict(p, actual_path="/fixture/" + p["filename"],
                          current_sha256=p["sha256"], current_bytes=p["bytes"],
                          metadata_validation=METADATA_VERDICT) for p in products],
        "scoped_gate_state": copy.deepcopy(EXPECTED_GATE_STATE),
        "scientific_payload_values_read": 0,
        "identifier_payload_values_read": 0,
        "scientific_models_run": 0,
        "protected_state_unchanged": True,
        "no_network_requests": True,
        "total_rows": TOTAL_ROWS,
    }
    validate(report, contract)
    tests_passed = ["valid_scoped_receipts_accepted"]

    def expect_rejection(name: str, mutation: Any) -> None:
        changed_report, changed_contract = copy.deepcopy(report), copy.deepcopy(contract)
        mutation(changed_report, changed_contract)
        try:
            validate(changed_report, changed_contract)
        except ReviewError:
            tests_passed.append(name)
        else:
            raise ReviewError("SELFTEST_FALSE_ACCEPTANCE_" + name)

    expect_rejection("wrong_current_digest", lambda r, c: r["products"][0].update(current_sha256="0" * 64))
    expect_rejection("jointly_rewritten_reference_digest", lambda r, c: (
        r["products"][0].update(sha256="0" * 64, current_sha256="0" * 64),
        c["products"][0].update(sha256="0" * 64)))
    expect_rejection("wrong_row_count", lambda r, c: r["products"][0].update(rows=8653))
    expect_rejection("wrong_aggregate_row_count", lambda r, c: r.update(total_rows=TOTAL_ROWS + 1))
    expect_rejection("same_total_wrong_distribution", lambda r, c: (
        r["products"][0].update(rows=8653), r["products"][1].update(rows=36724)))
    expect_rejection("accidentally_cleared_J3_hold", lambda r, c: r["scoped_gate_state"].update(J3="PASS"))
    expect_rejection("accidentally_cleared_P6_hold", lambda r, c: r["scoped_gate_state"].update(P6="PASS"))
    expect_rejection("report_scope_expansion", lambda r, c: r["scope"]["fields"].append("/BH_Mass"))
    expect_rejection("joint_scope_expansion", lambda r, c: (
        r["scope"]["fields"].append("/Mdot"), c["scope"]["fields"].append("/Mdot")))
    expect_rejection("skipped_gate", lambda r, c: r["gates"].pop("source_custody"))
    expect_rejection("unpassed_gate", lambda r, c: r["gates"].update(source_custody="HOLD"))
    expect_rejection("boolean_gate_pass", lambda r, c: r["gates"].update(source_custody=True))
    expect_rejection("vacuous_empty_gate_contract", lambda r, c: (r.update(gates={}), c.update(required_gates=[])))
    expect_rejection("scientific_value_read", lambda r, c: r.update(scientific_payload_values_read=1))
    expect_rejection("identifier_value_read", lambda r, c: r.update(identifier_payload_values_read=1))
    expect_rejection("false_boolean_counter", lambda r, c: r.update(scientific_payload_values_read=False))
    expect_rejection("scientific_model_run", lambda r, c: r.update(scientific_models_run=1))
    expect_rejection("network_request", lambda r, c: r.update(no_network_requests=False))
    expect_rejection("protected_state_changed", lambda r, c: r.update(protected_state_unchanged=False))
    expect_rejection("duplicate_product", lambda r, c: r["products"].__setitem__(2, copy.deepcopy(r["products"][0])))
    expect_rejection("wrong_origin", lambda r, c: r["products"][0].update(source_url="https://example.invalid/file.hdf5"))
    expect_rejection("wrong_file_size", lambda r, c: r["products"][0].update(current_bytes=1))
    expect_rejection("missing_metadata_verdict", lambda r, c: r["products"][0].pop("metadata_validation"))

    for name, document in (
        ("duplicate_json_keys_rejected", '{"P6":"HOLD","P6":"PASS"}'),
        ("nonfinite_json_literals_rejected", '{"value":NaN}'),
    ):
        try:
            json.loads(document, object_pairs_hook=strict_object, parse_constant=reject_constant)
        except ReviewError:
            tests_passed.append(name)
        else:
            raise ReviewError("SELFTEST_FALSE_ACCEPTANCE_" + name)
    return {"status": "PASS_INDEPENDENT_REVIEW_SELFTEST", "tests_passed": len(tests_passed),
            "cases": tests_passed, "fixtures_only": True}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--contract", type=Path)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest and (args.report is not None or args.contract is not None):
        parser.error("--selftest cannot be combined with input paths")
    if not args.selftest and (args.report is None or args.contract is None):
        parser.error("--report and --contract are both required")
    try:
        result = selftest() if args.selftest else validate(read_json(args.report), read_json(args.contract))
    except (ReviewError, OSError, UnicodeError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "FAIL_INDEPENDENT_REVIEW", "reason": str(exc)}, sort_keys=True))
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
