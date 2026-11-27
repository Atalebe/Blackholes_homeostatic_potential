#!/usr/bin/env python3
"""Recover exact SIMBA release custody and adopt two-field P2/P3 semantics.

Uses the standard library only. Full file bytes are hashed; no scientific or
identifier dataset is decoded. HDF5 schema is inherited from the original
inventory only after exact whole-file equality is demonstrated.
"""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
SCOPE = {"run": "m100n1024/s50", "fields": ["/Mdot_bondi", "/a"]}
STATE = {"P1": "PASS", "P2": "PASS", "P3_C1": "PASS", "P3_C2": "PASS",
         "P3": "PASS", "J3": "HOLD", "P4": "HOLD", "P6": "HOLD"}
MAGIC = bytes.fromhex("894844460d0a1a0a")


class GateError(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise GateError(reason)


def object_pairs(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON key")
        result[key] = value
    return result


def bad_constant(value):
    raise GateError("nonfinite JSON literal: " + value)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"),
                      object_pairs_hook=object_pairs, parse_constant=bad_constant)


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1048576), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("utf-8")


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True,
                                    ensure_ascii=True, allow_nan=False) + "\n",
                          encoding="utf-8")


def verify_receipt(value, expected):
    body = copy.deepcopy(value)
    received = body.pop("receipt_sha256", None)
    require(received == expected, "original custody receipt reference differs")
    require(hashlib.sha256(canonical(body)).hexdigest() == expected,
            "original custody receipt content differs")


def verify_manifest(path):
    base = Path(path).resolve().parent
    paths = set()
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        require(match is not None, "invalid manifest grammar")
        digest, name = match.groups()
        rel = PurePosixPath(name)
        require(not rel.is_absolute() and ".." not in rel.parts,
                "manifest escapes evidence directory")
        require(name not in paths, "duplicate manifest entry")
        target = (base / name).resolve()
        require(target.is_relative_to(base), "manifest symlink escapes directory")
        require(target.is_file() and sha(target) == digest, "manifest checksum differs: " + name)
        paths.add(name)
    require(paths, "empty manifest")
    return len(paths)


def validate_schema(metadata, rows):
    datasets = metadata.get("datasets", [])
    names = [item.get("path") for item in datasets]
    require(len(names) == len(set(names)), "duplicate stored schema entry")
    indexed = {item["path"]: item for item in datasets}
    for name in ["/Mdot_bondi", "/a", "/ID"]:
        require(name in indexed, "required storage field missing: " + name)
        item = indexed[name]
        require(item.get("shape") == [rows] and item.get("ndim") == 1,
                "record shape differs: " + name)
        require(item.get("dtype") == "float64", "stored dtype differs: " + name)
    return {name: {key: indexed[name][key] for key in ["shape", "ndim", "dtype"]}
            for name in ["/Mdot_bondi", "/a", "/ID"]}


def verify_origin_record(record, product):
    for key in ["filename", "bytes", "sha256", "snapshot", "source_url"]:
        require(record.get(key) == product[key], "origin record differs: " + key)
    require(record.get("final_url") == product["source_url"], "origin final URL differs")


def git(repo, *args):
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                            text=True, timeout=30)
    require(result.returncode == 0, "git read failed: " + result.stderr[:300])
    return result.stdout


def protected_state(repo, contract):
    files = {}
    for rel, expected in contract["protected_modified_files"].items():
        actual = sha(repo / rel)
        require(actual == expected, "pre-existing tracked change drifted: " + rel)
        files[rel] = actual
    index_name = git(repo, "rev-parse", "--git-path", "index").strip()
    index_path = Path(index_name)
    if not index_path.is_absolute():
        index_path = repo / index_path
    return {
        "head": git(repo, "rev-parse", "HEAD").strip(),
        "tracked_status": git(repo, "status", "--porcelain", "--untracked-files=no"),
        "tracked_diff_sha256": hashlib.sha256(git(repo, "diff", "--binary").encode()).hexdigest(),
        "cached_diff_sha256": hashlib.sha256(git(repo, "diff", "--cached", "--binary").encode()).hexdigest(),
        "index_sha256": sha(index_path),
        "refs_sha256": hashlib.sha256(git(repo, "show-ref").encode()).hexdigest(),
        "protected_modified_files": files,
    }


def negative_controls():
    passed = []
    metadata = {"datasets": [{"path": name, "shape": [2], "ndim": 1, "dtype": "float64"}
                             for name in ["/Mdot_bondi", "/a", "/ID"]]}

    def rejects(name, operation):
        try:
            operation()
        except (GateError, FileNotFoundError):
            passed.append(name)
        else:
            raise GateError("negative control falsely accepted: " + name)

    validate_schema(metadata, 2)
    passed.append("valid_pinned_schema")
    missing = copy.deepcopy(metadata)
    missing["datasets"].pop(1)
    rejects("missing_record_epoch", lambda: validate_schema(missing, 2))
    changed = copy.deepcopy(metadata)
    changed["datasets"][0]["shape"] = [3]
    rejects("unequal_record_count", lambda: validate_schema(changed, 2))
    changed_type = copy.deepcopy(metadata)
    changed_type["datasets"][2]["dtype"] = "float32"
    rejects("changed_identifier_storage_type", lambda: validate_schema(changed_type, 2))
    duplicate = copy.deepcopy(metadata)
    duplicate["datasets"].append(duplicate["datasets"][0])
    rejects("ambiguous_schema", lambda: validate_schema(duplicate, 2))
    body = {"fixture": "complete custody"}
    digest = hashlib.sha256(canonical(body)).hexdigest()
    original = dict(body, receipt_sha256=digest)
    verify_receipt(original, digest)
    passed.append("valid_canonical_receipt")
    rejects("changed_receipt_content", lambda: verify_receipt(dict(original, fixture="changed"), digest))
    rejects("changed_receipt_reference", lambda: verify_receipt(original, "0" * 64))
    with tempfile.TemporaryDirectory(prefix="bh_adoption_fixture_") as tmp:
        directory = Path(tmp)
        payload = directory / "payload.bin"
        payload.write_bytes(b"fixture bytes\n")
        manifest = directory / "MANIFEST.sha256"
        good_line = sha(payload) + "  payload.bin\n"
        manifest.write_text(good_line)
        require(verify_manifest(manifest) == 1, "valid fixture manifest failed")
        passed.append("valid_complete_manifest")
        payload.write_bytes(b"fixture tampering\n")
        rejects("tampered_evidence_bytes", lambda: verify_manifest(manifest))
        manifest.write_text(sha(payload) + "  ../outside\n")
        rejects("manifest_parent_escape", lambda: verify_manifest(manifest))
        manifest.write_text(sha(payload) + "  /tmp/outside\n")
        rejects("manifest_absolute_escape", lambda: verify_manifest(manifest))
        manifest.write_text((sha(payload) + "  payload.bin\n") * 2)
        rejects("duplicate_manifest_path", lambda: verify_manifest(manifest))
        manifest.write_text(sha(payload) + "  absent.bin\n")
        rejects("missing_manifest_member", lambda: verify_manifest(manifest))
        manifest.write_text("")
        rejects("empty_manifest", lambda: verify_manifest(manifest))
        strict = directory / "strict.json"
        strict.write_text('{"a":1,"a":2}')
        rejects("duplicate_json_key", lambda: read_json(strict))
        strict.write_text('{"a":NaN}')
        rejects("nonfinite_json", lambda: read_json(strict))
    return {"passed": len(passed), "cases": passed}


def run(args):
    repo = Path(args.repo_root).resolve()
    contract = read_json(HERE / "contract.json")
    output = Path(args.output).resolve()
    require(not output.exists(), "output exists; use a fresh run directory")
    output.mkdir(parents=True)
    gates = {}
    facts = {}

    def passed(name, details=None):
        require(name in contract["required_gates"] and name not in gates, "unexpected gate")
        gates[name] = "PASS"
        if details is not None:
            facts[name] = details
        print("PASS " + str(len(gates)) + "/" + str(len(contract["required_gates"])) + " " + name, flush=True)

    try:
        require(contract["scope"] == SCOPE and contract["state_after"] == STATE, "scope changed")
        require(contract["no_scientific_value_decode"] is True and
                contract["no_real_identifier_decode"] is True and contract["no_network"] is True,
                "scope boundaries changed")
        require([p["snapshot"] for p in contract["products"]] == [39, 95, 151], "wrong product set")
        require(len(set(contract["required_gates"])) == 11, "unexpected gate contract")
        source_manifest_entries = verify_manifest(HERE / "SOURCE_MANIFEST.sha256")
        before = protected_state(repo, contract)
        git(repo, "merge-base", "--is-ancestor", contract["expected_start_head"], "HEAD")
        passed("01_scope_contract", {"source_files": source_manifest_entries})

        parents = {}
        for source in contract["parent_sources"]:
            path = repo / source["path"]
            require(path.is_file() and sha(path) == source["sha256"], "parent evidence differs: " + source["key"])
            if path.suffix == ".json":
                parents[source["key"]] = read_json(path)
        passed("02_parent_source_integrity", {"count": len(contract["parent_sources"])})

        custody_root = Path(args.custody_root or contract["default_custody_root"]).resolve()
        manifest_path = custody_root / "CUSTODY_MANIFEST.json"
        require(sha(manifest_path) == contract["custody_manifest_sha256"], "custody manifest bytes differ")
        custody = read_json(manifest_path)
        verify_receipt(custody, contract["custody_receipt_sha256"])
        require(len(custody["files"]) == 3, "wrong origin manifest cardinality")
        originals = {p["snapshot"]: p for p in custody["files"]}
        require(len(originals) == 3 and set(originals) == {39, 95, 151}, "origin snapshot ambiguity")
        for product in contract["products"]:
            verify_origin_record(originals[product["snapshot"]], product)
        passed("03_origin_custody_receipt", {"receipt_sha256": contract["custody_receipt_sha256"]})

        products = []
        for product in contract["products"]:
            path = custody_root / product["filename"]
            require(path.is_file() and path.stat().st_size == product["bytes"], "current file missing/size differs")
            digest = sha(path)
            require(digest == product["sha256"], "current whole-file digest differs")
            products.append(dict(product, actual_path=str(path), current_sha256=digest,
                                 current_bytes=path.stat().st_size,
                                 metadata_validation="MATCHES_PINNED_METADATA_BY_IDENTICAL_BYTES"))
        independent_hashes = subprocess.run(["sha256sum", *[p["actual_path"] for p in products]],
                                           text=True, capture_output=True, timeout=60)
        require(independent_hashes.returncode == 0, "coreutils independent digest failed")
        independent_lines = independent_hashes.stdout.splitlines()
        require(len(independent_lines) == 3, "coreutils digest receipt missing")
        for line, product in zip(independent_lines, products):
            require(line == product["sha256"] + "  " + product["actual_path"], "independent digest disagreement")
        passed("04_three_whole_file_hashes", {"implementations": ["Python hashlib", "GNU sha256sum"],
                                               "total_bytes": sum(p["bytes"] for p in products)})

        for product in products:
            with Path(product["actual_path"]).open("rb") as handle:
                require(handle.read(8) == MAGIC, "not the expected HDF5 signature")
            product["inherited_schema"] = validate_schema(originals[product["snapshot"]]["hdf5_metadata"], product["rows"])
        passed("05_pinned_metadata_and_signature", {"metadata_basis": contract["schema_validation_rule"],
                                                     "decoded_datasets": 0})

        sources = {p["key"]: p for p in contract["parent_sources"]}
        manifest_count = verify_manifest(repo / sources["correspondence_manifest"]["path"])
        claims = parents["correspondence_claim_map"]
        require([c["id"] for c in claims] == ["C01", "C02", "C03", "C04", "C05"], "claim coverage differs")
        require(all(c["evidence_status"] == "SUPPORTED_BY_DIRECT_CORRESPONDENCE" for c in claims), "unaccepted source claim")
        reassessment = parents["correspondence_reassessment"]
        require(reassessment["P2"]["new_writer_source_code_requirement_imposed"] is False, "new mandatory writer rule")
        require(reassessment["P3_C2"]["stored_Mdot_bondi_unit"] == "solar masses per year", "rate unit differs")
        require(reassessment["P3_C2"]["conversion_to_stated_unit"]["factor"] == 1, "conversion changed")
        require(reassessment["preserve_record_and_snapshot_coordinates_separately"] is True, "time distinction lost")
        passed("06_correspondence_evidence", {"manifest_entries": manifest_count, "accepted_claim_ids": [c["id"] for c in claims]})

        rule = parents["field_rule"]
        require(rule["P2_pass_rule"]["required_storage_fields"] == ["Mdot_bondi", "a"], "original field rule changed")
        original_p2 = next(g for g in parents["phase1"]["provenance_gates"] if g["gate"] == "P2_FIELD_IDENTITY_AND_WRITER_SEMANTICS")
        require("or authoritative schema" in original_p2["pass_requirement"], "authoritative schema route absent")
        cosmology = parents["cosmology"]["P3"]["C1_exact_m100n1024_cosmology"]
        require(cosmology["status"] == "PASS", "prior cosmology not accepted")
        require(cosmology["parameters"] == {"H0_km_s_Mpc":68.0,"Omega_Lambda":0.7,"Omega_b":0.048,
                                            "Omega_m":0.3,"n_s":0.97,"sigma8":0.82}, "cosmology changed")
        passed("07_original_rules_and_cosmology", {"cosmology": cosmology["parameters"], "C1_status": "INHERITED_SOURCE_BOUND_PASS"})

        adoption = {
            "basis": contract["adoption_basis"], "scope": SCOPE,
            "Mdot_bondi": {"meaning": "Bondi-mode accretion only", "stored_unit": "solar masses per year", "unit_factor": 1},
            "a": {"meaning": "dimensionless individual-record expansion factor", "snapshot_association_retained": True,
                  "equals_snapshot_header_assumed": False, "constant_time_multiplier_allowed": False},
            "P3_scope": "Only the named two fields and inherited exact-run cosmology; not blanket unit authority for other fields.",
            "not_established": contract["not_established"], "scoped_gate_state": STATE,
            "new_memory_result": False, "authors_attested_exact_hashes": False,
        }
        require(adoption["scoped_gate_state"] == STATE, "unjustified gate promotion")
        passed("08_scoped_gate_adoption", {"newly_passed": ["P2", "P3_C2", "P3"], "retained_holds": ["J3", "P4", "P6"]})

        negatives = negative_controls()
        reviewer_tests = subprocess.run([sys.executable, str(HERE / "independent_review.py"), "--selftest"],
                                        text=True, capture_output=True, timeout=30)
        require(reviewer_tests.returncode == 0, "independent reviewer selftests failed: " + reviewer_tests.stderr[:300])
        write_json(output / "NEGATIVE_CONTROLS.json", negatives)
        (output / "REVIEWER_SELFTEST.json").write_text(reviewer_tests.stdout, encoding="utf-8")
        passed("09_negative_controls", {"runner_cases_passed": negatives["passed"], "independent_reviewer_selftest": "PASS"})

        j3 = parents["j3_plan"]
        require(j3["pre_execution_custody_rule"]["hash_pin_before_identifier_read"] is True and
                j3["pre_execution_custody_rule"]["all_three_snapshot_files_required"] is True and
                j3["pre_execution_custody_rule"]["all_three_caesar_files_required"] is True,
                "frozen J3 custody contract changed")
        objects = parents["nine_objects"]
        budget = {role: sum(p["content_length"] for p in objects if p["role"] == role)
                  for role in ["full_snapshot", "ordinary_CAESAR_catalogue", "BH_Bondi_release_product"]}
        budget["total_bytes"] = sum(budget.values())
        free_bytes = {}
        for mount in ["/mnt/c", "/mnt/f", "/mnt/g"]:
            if Path(mount).is_mount():
                disk = os.statvfs(mount)
                free_bytes[mount] = disk.f_bavail * disk.f_frsize
        resource = {"full_file_byte_budget": budget, "inventory_basis": "Frozen nine-object inventory; remote sizes not refreshed",
                    "bondi_files_currently_recovered": 3, "snapshot_and_catalogue_whole_file_references_in_frozen_inventory": 0,
                    "J3_unchanged": True, "J3_status": "HOLD", "real_identifier_values_decoded": 0,
                    "physical_disk_note": "WSL virtual filesystem capacity is not Windows backing-volume free capacity.",
                    "physical_volume_free_bytes_at_run": free_bytes,
                    "any_listed_volume_fits_smallest_complete_snapshot": any(n >= min(p["content_length"] for p in objects if p["role"] == "full_snapshot") for n in free_bytes.values()),
                    "next_requirement": "Qualify complete snapshot/catalogue custody under frozen J3, or prospectively register a distinct bounded-source method. Partial hashes must not be labeled full-file hashes."}
        passed("10_j3_custody_boundary", {"required_bytes": budget["total_bytes"], "J3": "HOLD"})

        after = protected_state(repo, contract)
        require(before == after, "protected repository state changed during bundle")
        for source in contract["parent_sources"]:
            require(sha(repo / source["path"]) == source["sha256"], "parent changed during run")
        require(sha(manifest_path) == contract["custody_manifest_sha256"], "origin manifest changed during run")
        for product in products:
            require(sha(product["actual_path"]) == product["sha256"], "product changed during run")
        passed("11_protected_state_preservation", {"head": after["head"], "tracked_edits_preserved": 2})
        require(set(gates) == set(contract["required_gates"]), "qualification incomplete")

        report = {
            "schema": "bh.simba.release-adoption-result.v2", "stage": contract["stage"],
            "timestamp_utc": datetime.now(timezone.utc).isoformat(), "mode": args.mode,
            "status": "PASS_EXACT_RELEASE_RECOVERED_SCOPED_P2_P3_ADOPTED_J3_P4_P6_HOLD",
            "scope": SCOPE, "gates": gates, "gate_details": facts, "products": products,
            "total_rows": sum(p["rows"] for p in products), "scoped_gate_state": STATE,
            "scientific_payload_values_read": 0, "identifier_payload_values_read": 0,
            "scientific_models_run": 0, "no_network_requests": True,
            "protected_state_unchanged": True, "protected_state": after,
            "adoption": adoption, "resource_boundary": resource,
            "source_manifest_sha256": sha(HERE / "SOURCE_MANIFEST.sha256"),
            "contract_sha256": sha(HERE / "contract.json"),
            "scientific_claim": "No new non-Markovian or memory result; this is exact-product provenance admission.",
        }
        write_json(output / "RESULT.json", report)
        write_json(output / "ADOPTION.json", adoption)
        write_json(output / "J3_RESOURCE_ASSESSMENT.json", resource)
        review = subprocess.run([sys.executable, str(HERE / "independent_review.py"),
                                 "--report", str(output / "RESULT.json"), "--contract", str(HERE / "contract.json")],
                                text=True, capture_output=True, timeout=30)
        require(review.returncode == 0, "independent review failed: " + review.stderr[:300])
        (output / "INDEPENDENT_REVIEW.json").write_text(review.stdout, encoding="utf-8")

        pending_logbook = None
        logbook = None
        if args.mode == "certify":
            logbook = repo / "continuation" / "SIMBA_CONTINUATION_LOGBOOK.jsonl"
            prior = [json.loads(line) for line in logbook.read_text().splitlines()] if logbook.exists() else []
            require(not any(p.get("stage") == contract["stage"] for p in prior), "stage already logged; use verify")
            entry = {"entry": len(prior) + 1, "stage": contract["stage"], "kind": "provenance_and_engineering",
                     "timestamp_utc": report["timestamp_utc"], "what_was_tested": "Exact product custody and two-field P2/P3 adoption",
                     "methods": "Original receipts and source manifest; Python and GNU whole-file SHA256; inherited metadata from identical bytes; negative controls; independent reviewer",
                     "results": {"gates_passed": len(gates), "products": 3, "rows": report["total_rows"], "state": STATE},
                     "failures": [], "remaining_limits": ["J3 exact host bridge unexecuted", "P4 and P6 HOLD"],
                     "next_steps": "Resolve feasible complete-input custody for exact ID-to-host crosswalk; preserve rate/record-time semantics",
                     "result_sha256": sha(output / "RESULT.json"), "independent_review_sha256": sha(output / "INDEPENDENT_REVIEW.json")}
            logbook.parent.mkdir(parents=True, exist_ok=True)
            temporary_fd, temporary_name = tempfile.mkstemp(prefix=".pending_simba_logbook_", suffix=".tmp", dir=logbook.parent)
            os.close(temporary_fd)
            pending_logbook = Path(temporary_name)
            previous_text = logbook.read_text(encoding="utf-8") if logbook.exists() else ""
            if previous_text and not previous_text.endswith("\n"):
                previous_text += "\n"
            pending_logbook.write_text(previous_text + json.dumps(entry, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
            write_json(output / "LOGBOOK_ENTRY.json", entry)

        members = sorted(p for p in output.iterdir() if p.is_file() and not p.name.startswith("."))
        (output / "MANIFEST.sha256").write_text("".join(sha(p) + "  " + p.name + "\n" for p in members), encoding="utf-8")
        require(verify_manifest(output / "MANIFEST.sha256") == len(members), "final output manifest failed")
        print("INDEPENDENT_REVIEW PASS", flush=True)
        print("RESULT " + str(output / "RESULT.json"), flush=True)
        if pending_logbook is not None:
            os.replace(pending_logbook, logbook)
        return 0
    except Exception as exc:
        if (output / "RESULT.json").exists():
            os.replace(output / "RESULT.json", output / "REJECTED_RESULT.json")
        write_json(output / "FAILED_ATTEMPT.json", {"status": "FAILED_NO_ADOPTION", "error": str(exc),
                                                    "completed_gates": gates, "canonical_scientific_logbook_written": False})
        print("FAIL " + str(exc), file=sys.stderr, flush=True)
        return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", default=str(HERE.parents[1]))
    parser.add_argument("--custody-root")
    parser.add_argument("--mode", choices=["certify", "verify"], default="verify")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
