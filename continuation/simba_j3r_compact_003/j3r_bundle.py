#!/usr/bin/env python3
"""Qualify and, when admitted, execute the prospective compact J3R route."""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import urllib.request

import h5py
import numpy as np

from hdf5_guard import extract_arrays, compare_replay
from identity_oracle import adjudicate
from sorted_join import compare_with_oracle
from range_transport import VersionBoundRangeFile


HERE = Path(__file__).resolve().parent
GROUPS = {
    "transport_adversarial": "test_range_transport.py",
    "hdf5_schema_guards": "test_hdf5_guard.py",
    "exact_identity_oracle": "test_identity_oracle.py",
    "independent_sorted_join": "test_sorted_join.py",
    "compact_pipeline_offline_replay": "test_compact_pipeline.py",
    "bundle_admission_guards": "test_bundle_guards.py",
}
SNAPSHOTS = (39, 95, 151)
REMOTE_ROLES = ("ordinary_CAESAR_catalogue", "full_snapshot")
SOURCE_KEYS = {"snapshot", "role", "url", "content_length", "etag", "last_modified"}
QUALIFICATION_SCHEMA = "bh.simba.j3r.qualification-result.v1"
QUALIFICATION_STATUS = "PASS_ENGINEERING_QUALIFICATION_REAL_SOURCE_TRANSPORT_HOLD"
FIXED_GATES = {"source_scope_and_parent_custody", "isolated_runtime_identity",
               "local_release_whole_file_revalidation", "protected_worktree_preservation"}
UNCHANGED_GATE_STATE = {"P2": "PASS_SCOPED", "P3": "PASS_SCOPED", "J3_original": "HOLD",
                        "J3R": "QUALIFIED_IMPLEMENTATION_NOT_EXECUTED_ON_REAL_IDENTIFIERS",
                        "P4": "HOLD", "P6": "HOLD"}


class QualificationError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise QualificationError(message)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1048576), b""):
            h.update(block)
    return h.hexdigest()


def load(path):
    def pairs(items):
        out = {}
        for key, value in items:
            require(key not in out, "duplicate JSON key")
            out[key] = value
        return out
    def invalid(value):
        raise QualificationError("nonfinite JSON: " + value)
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=pairs, parse_constant=invalid)


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def manifest(directory, name="MANIFEST.sha256"):
    directory = Path(directory)
    files = sorted(p for p in directory.rglob("*") if p.is_file() and p.name != name
                   and "__pycache__" not in p.parts and not p.name.startswith("."))
    (directory / name).write_text("".join(sha(p) + "  " + p.relative_to(directory).as_posix() + "\n" for p in files))
    verify_manifest(directory / name)


def verify_manifest(path, required=()):
    seen = set()
    base = Path(path).resolve().parent
    for line in Path(path).read_text().splitlines():
        digest, rel = line.split("  ", 1)
        relative = Path(rel)
        require(re.fullmatch(r"[0-9a-f]{64}", digest) is not None
                and not relative.is_absolute() and ".." not in relative.parts
                and relative.as_posix() == rel, "invalid manifest entry")
        target = (base / rel).resolve()
        require(rel not in seen and target.is_relative_to(base)
                and not (base / rel).is_symlink(), "manifest path ambiguity")
        require(sha(target) == digest, "manifest byte mismatch: " + rel)
        seen.add(rel)
    require(seen, "empty manifest")
    require(set(required).issubset(seen), "required files absent from manifest")
    return len(seen)


def validate_contract_scope(contract):
    """Reject omitted/duplicated objects or tests before any real source access."""
    require(contract.get("schema") == "bh.simba.j3r.compact-custody.v1"
            and contract.get("stage") == "BH-SIMBA-J3R-003", "unexpected contract identity")
    require(contract.get("original_J3_full_file_contract_changed") is False and
            all(contract.get(k) == "HOLD" for k in ("original_J3_state", "P4_state", "P6_state")),
            "original gate boundary changed")
    names = contract.get("qualification_groups")
    require(type(names) is list and len(names) == len(GROUPS)
            and set(names) == set(GROUPS), "qualification group set incomplete or duplicated")
    remote = contract.get("remote_sources")
    require(type(remote) is list and len(remote) == 6
            and all(type(p) is dict and set(p) == SOURCE_KEYS and type(p["snapshot"]) is int for p in remote),
            "six complete remote source tuples required")
    require({(p["snapshot"], p["role"]) for p in remote} ==
            {(s, r) for s in SNAPSHOTS for r in REMOTE_ROLES}, "remote object set incomplete or duplicated")
    products = contract.get("local_products")
    require(type(products) is list and len(products) == 3
            and all(type(p) is dict and type(p.get("snapshot")) is int for p in products)
            and {p["snapshot"] for p in products} == set(SNAPSHOTS), "three distinct release products required")
    for p in products:
        require(type(p.get("filename")) is str and Path(p["filename"]).name == p["filename"]
                and type(p.get("bytes")) is int and p["bytes"] > 0
                and type(p.get("rows")) is int and p["rows"] > 0
                and type(p.get("sha256")) is str and re.fullmatch(r"[0-9a-f]{64}", p["sha256"]) is not None,
                "invalid release custody tuple")
    parents = contract.get("parent_sources")
    require(type(parents) is list and len(parents) == 3
            and len({p["path"] for p in parents}) == 3, "three distinct parent records required")
    decode = contract["decode"]
    require(contract.get("decode_options") == {
        "max_elements": decode["max_elements_per_dataset"],
        "max_decoded_bytes": decode["max_decoded_bytes_per_source"],
        "block_elements": decode["block_elements"]}, "decode options differ from declared bounds")
    require(contract["transport"]["retry"] is False
            and contract["transport"]["full_source_sha256_claimed"] is False,
            "transport or full-source custody boundary changed")


def validate_historical_sources(contract, historical):
    validate_contract_scope(contract)
    require(type(historical) is list and len(historical) == 9, "nine historical objects required")
    expected = {(s, r) for s in SNAPSHOTS for r in REMOTE_ROLES + ("BH_Bondi_release_product",)}
    require(all(type(p) is dict and type(p.get("snapshot")) is int for p in historical),
            "invalid historical source tuples")
    indexed = {(p["snapshot"], p["role"]): p for p in historical}
    require(set(indexed) == expected, "historical object set incomplete or duplicated")
    for source in contract["remote_sources"]:
        prior = indexed[(source["snapshot"], source["role"])]
        require(all(prior.get(key) == source[key] for key in SOURCE_KEYS), "historical source tuple changed")
    for product in contract["local_products"]:
        prior = indexed[(product["snapshot"], "BH_Bondi_release_product")]
        require(prior.get("url") == product["source_url"] and prior.get("content_length") == product["bytes"]
                and prior.get("frozen_BH_Bondi_sha256") == product["sha256"]
                and prior.get("frozen_BH_Bondi_rows") == product["rows"],
                "historical release source tuple changed")


def registered_product_receipts(contract):
    return [{key: product[key] for key in ("snapshot", "filename", "bytes", "rows", "sha256")}
            for product in contract["local_products"]]


def verify_local_products(contract):
    for product in contract["local_products"]:
        path = Path(contract["local_custody_root"]) / product["filename"]
        require(path.stat().st_size == product["bytes"] and sha(path) == product["sha256"],
                "local released bytes changed")
    return registered_product_receipts(contract)


def custody_state(repo, contract):
    """Revalidate the same source, parents, repository and local-file pins twice."""
    validate_contract_scope(contract)
    verify_manifest(HERE / "SOURCE_MANIFEST.sha256", {
        "j3r_bundle.py", "contract.json", "hdf5_guard.py", "range_transport.py",
        "identity_oracle.py", "sorted_join.py", contract["preregistration"],
        contract["prospective_HTTP_supplement"], *GROUPS.values()})
    require(load(HERE / "contract.json") == contract, "contract changed in memory or on disk")
    parent_hashes = {}
    for parent in contract["parent_sources"]:
        digest = sha(repo / parent["path"])
        require(digest == parent["sha256"], "parent evidence changed")
        parent_hashes[parent["path"]] = digest
    validate_historical_sources(contract, load(repo / contract["parent_sources"][2]["path"]))
    git(repo, "merge-base", "--is-ancestor", contract["base_commit"], "HEAD")
    return {"source_manifest_sha256": sha(HERE / "SOURCE_MANIFEST.sha256"),
            "contract_sha256": sha(HERE / "contract.json"), "parent_sha256": parent_hashes,
            "protected_state": protected_state(repo, contract),
            "local_product_hashes": verify_local_products(contract)}


def validate_qualification(report, contract, source_digest, contract_digest):
    """Admission is a complete successful bundle, never an empty all(...)."""
    validate_contract_scope(contract)
    require(type(report) is dict and report.get("schema") == QUALIFICATION_SCHEMA
            and report.get("stage") == contract["stage"] and report.get("status") == QUALIFICATION_STATUS,
            "qualification identity/status differs")
    require(report.get("source_manifest_sha256") == source_digest
            and report.get("contract_sha256") == contract_digest, "qualification source or contract changed")
    gates = report.get("qualification_gates")
    require(type(gates) is dict and set(gates) == set(GROUPS) | FIXED_GATES
            and all(v == "PASS" for v in gates.values()), "qualification gate set incomplete or failed")
    groups = report.get("test_groups")
    require(type(groups) is dict and set(groups) == set(GROUPS), "qualification test groups incomplete")
    for group in groups.values():
        require(type(group) is dict and type(group.get("methods_run")) is int and group["methods_run"] > 0
                and group.get("successful") is True
                and all(type(group.get(k)) is int and group[k] == 0 for k in ("errors", "failures", "skips")),
                "qualification contains absent, failed or skipped tests")
    require(type(report.get("test_methods_run")) is int
            and report["test_methods_run"] == sum(g["methods_run"] for g in groups.values()),
            "qualification method count differs")
    require(report.get("gate_state") == UNCHANGED_GATE_STATE
            and report.get("local_product_hashes") == registered_product_receipts(contract),
            "qualification gate boundary or release custody differs")
    require(all(type(report.get(k)) is int and report[k] == 0 for k in
                ("real_identifier_values_decoded", "real_other_scientific_values_decoded", "real_model_fits")),
            "engineering qualification claims real scientific work")


def git(repo, *args):
    p = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=30)
    require(p.returncode == 0, "git inspection failed")
    return p.stdout


def protected_state(repo, contract):
    for relative, digest in contract["protected_modified_files"].items():
        require(sha(repo / relative) == digest, "pre-existing tracked edit changed: " + relative)
    index = Path(git(repo, "rev-parse", "--git-path", "index").strip())
    if not index.is_absolute():
        index = repo / index
    return {"head": git(repo, "rev-parse", "HEAD").strip(),
            "status": git(repo, "status", "--porcelain", "--untracked-files=no"),
            "diff_sha256": hashlib.sha256(git(repo, "diff", "--binary").encode()).hexdigest(),
            "staged_diff_sha256": hashlib.sha256(git(repo, "diff", "--cached", "--binary").encode()).hexdigest(),
            "index_sha256": sha(index),
            "refs_sha256": hashlib.sha256(git(repo, "show-ref").encode()).hexdigest()}


def check_environment(contract):
    current = {"python_major_minor": str(sys.version_info.major) + "." + str(sys.version_info.minor),
               "python_full": sys.version, "python_executable": sys.executable,
               "h5py": h5py.__version__, "numpy": np.__version__, "hdf5": h5py.version.hdf5_version}
    require(all(current[k] == v for k,v in contract["environment"].items()), "unqualified runtime version")
    current["python_executable_sha256"] = sha(sys.executable)
    package_sources = {}
    for module in [h5py, np]:
        base = Path(module.__file__).resolve().parent
        package_sources[module.__name__] = [
            {"path": str(p.relative_to(base)), "sha256": sha(p)}
            for p in sorted(base.rglob("*")) if p.is_file() and p.suffix in (".py", ".so")]
    current["package_source_file_counts"] = {name:len(items) for name,items in package_sources.items()}
    current["package_source_hashes"] = package_sources
    return current


def source_preflight_summary(work):
    records = []
    expected = {"PREFLIGHT_HEAD.json": "7d76a0bc92e3ebd065849ce64596762fdce596c96e146ff74bf1f590203120ca",
                "PREFLIGHT_HEAD_HTTP.json": "809c2cfb74f7dce80b2954105c7f0e1365531065d7b96aa8c2ed89fa004a728a"}
    for filename, digest in expected.items():
        path = work / filename
        require(path.is_file() and sha(path) == digest, "preflight evidence missing or changed: " + filename)
        entries = load(path)
        require(type(entries) is list and len(entries) > 0, "empty preflight receipt")
        records.append({"file": filename, "sha256": digest, "requests": len(entries),
                        "receipts": [{k:v for k,v in r.items() if k != "expected"} for r in entries]})
    return {"status": "HOLD_SOURCE_METADATA_NOT_ADMITTED", "evidence": records,
            "real_identifiers_decoded": 0,
            "scope": "These bounded metadata attempts establish no source-array availability or crosswalk result.",
            "retry_performed_by_qualification": False}


def qualify(args, contract):
    repo, work, output = Path(args.repo_root).resolve(), Path(args.work_root).resolve(), Path(args.output).resolve()
    require(not output.exists(), "output already exists")
    output.mkdir(parents=True)
    groups, gates = {}, {}
    try:
        before = custody_state(repo, contract)
        gates["source_scope_and_parent_custody"] = "PASS"
        print("PASS source_scope_and_parent_custody", flush=True)

        environment = check_environment(contract)
        save(output / "ENVIRONMENT.json", environment)
        gates["isolated_runtime_identity"] = "PASS"
        print("PASS isolated_runtime_identity", flush=True)

        for name in contract["qualification_groups"]:
            stream = io.StringIO()
            suite = unittest.TestLoader().discover(str(HERE), pattern=GROUPS[name])
            result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
            (output / (name + ".txt")).write_text(stream.getvalue(), encoding="utf-8")
            groups[name] = {"methods_run": result.testsRun, "failures": len(result.failures),
                            "errors": len(result.errors), "skips": len(result.skipped),
                            "successful": result.wasSuccessful()}
            require(result.testsRun > 0 and result.wasSuccessful() and not result.skipped,
                    "qualification failed: " + name)
            gates[name] = "PASS"
            print("PASS " + name + " methods=" + str(result.testsRun), flush=True)

        # Full hashes bind the local release products, but no real ID is decoded.
        product_receipts=verify_local_products(contract)
        gates["local_release_whole_file_revalidation"] = "PASS"
        print("PASS local_release_whole_file_revalidation", flush=True)

        after=custody_state(repo,contract)
        require(before == after, "protected source/parent/worktree/local custody changed during qualification")
        gates["protected_worktree_preservation"] = "PASS"
        print("PASS protected_worktree_preservation", flush=True)
        preflight=source_preflight_summary(work)
        report={"schema":QUALIFICATION_SCHEMA,"stage":contract["stage"],
                "timestamp_utc":datetime.now(timezone.utc).isoformat(),
                "status":QUALIFICATION_STATUS,
                "qualification_gates":gates,"test_groups":groups,
                "test_methods_run":sum(g["methods_run"] for g in groups.values()),
                "random_fabricated_crosschecks":600,
                "real_source_admission":preflight,
                "real_identifier_values_decoded":0,"real_other_scientific_values_decoded":0,
                "real_model_fits":0,"local_product_hashes":product_receipts,
                "public_provider_requests_in_qualification":0,
                "loopback_http_fixture_requests":True,
                "source_manifest_sha256":after['source_manifest_sha256'],
                "contract_sha256":after['contract_sha256'],"protected_state":after['protected_state'],
                "parent_source_hashes":after['parent_sha256'],
                "gate_state":UNCHANGED_GATE_STATE,
                "provenance_limit":"Range checksums and extracted-array hashes do not authenticate unacquired full remote source files.",
                "transport_limit":"Original public HTTP sources are unauthenticated; HTTPS metadata request also timed out.",
                "scientific_claim":"No real crosswalk or non-Markovian result.",
                "next_step":"Fresh admission of all six exact remote source versions, then execute unchanged exact crosswalk with cache-only replay."}
        validate_qualification(report, contract, after['source_manifest_sha256'], after['contract_sha256'])
        save(output/'RESULT.json',report)
        manifest(output)

        pending=None;logbook=repo/'continuation/SIMBA_CONTINUATION_LOGBOOK.jsonl'
        prior_logbook_bytes=None
        if args.mode=='certify':
            prior_logbook_bytes=logbook.read_bytes() if logbook.exists() else None
            prior=prior_logbook_bytes.decode('utf-8').splitlines() if prior_logbook_bytes is not None else []
            entries=[json.loads(line) for line in prior]
            require(not any(e.get('stage')==contract['stage'] for e in entries),'stage already logged; use qualify')
            entry={'entry':len(entries)+1,'stage':contract['stage'],'kind':'engineering_qualification',
                   'timestamp_utc':report['timestamp_utc'],'what_was_tested':'Compact version-bound HDF5 identifier transport, offline replay and exact identity/host join',
                   'methods':'Loopback adversarial HTTP fixtures, HDF5 schema guards, complete-array coverage, dictionary and sorted-search comparison',
                   'results':{'qualification_gates':len(gates),'test_methods':report['test_methods_run'],'random_fabricated_crosschecks':600},
                   'failures':[],'external_blocker':'Source HEAD requests timed out; real acquisition not admitted',
                   'remaining_limits':['No real identifiers decoded','Original J3/P4/P6 HOLD'],
                   'next_steps':report['next_step'],'result_sha256':sha(output/'RESULT.json')}
            save(output/'LOGBOOK_ENTRY.json',entry)
            manifest(output)
            logbook.parent.mkdir(parents=True,exist_ok=True)
            fd,name=tempfile.mkstemp(prefix='.j3r_pending_logbook_',dir=logbook.parent)
            os.close(fd);pending=Path(name)
            pending.write_text('\n'.join(prior+[json.dumps(entry,sort_keys=True,allow_nan=False)])+'\n')
        print('RESULT '+str(output/'RESULT.json'),flush=True)
        if pending is not None:
            require((logbook.read_bytes() if logbook.exists() else None) == prior_logbook_bytes,
                    'logbook changed before publication')
            os.replace(pending,logbook)
        return 0
    except Exception as error:
        if (output/'RESULT.json').exists():
            os.replace(output/'RESULT.json',output/'REJECTED_RESULT.json')
        save(output/'FAILED_ATTEMPT.json',{'status':'FAILED_QUALIFICATION_NO_LOGBOOK','error':str(error),
                                          'completed_groups':groups,'completed_gates':gates})
        print('FAIL '+str(error),file=sys.stderr,flush=True)
        return 1


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def admit_sources(contract, output, label):
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    receipts=[]
    for source in contract['remote_sources']:
        row={'source':source,'timestamp_utc':datetime.now(timezone.utc).isoformat()}
        try:
            request=urllib.request.Request(source['url'],method='HEAD',headers={'Accept-Encoding':'identity','User-Agent':'BH-SIMBA-J3R-003/1.0'})
            with opener.open(request,timeout=contract['transport']['request_timeout_seconds']) as response:
                require(response.status==200 and response.geturl()==source['url'],'HEAD status/URL differs')
                encodings=response.headers.get_all('Content-Encoding')
                require(encodings is None or encodings==['identity'],'HEAD representation encoding differs')
                headers={}
                for key in ['ETag','Content-Length','Last-Modified']:
                    values=response.headers.get_all(key)
                    require(values is not None and len(values)==1,'HEAD required header absent/duplicate')
                    headers[key]=values[0]
                require(headers['ETag']==source['etag'] and headers['Content-Length']==str(source['content_length'])
                        and headers['Last-Modified']==source['last_modified'],'HEAD historical version differs')
            row.update(status='PASS',headers=headers)
        except Exception as error:
            row.update(status='HOLD',error_type=type(error).__name__,error=str(error))
        receipts.append(row)
        save(output/(label+'.json'),receipts)
        if row['status']!='PASS':
            return False
    return len(receipts)==6


def execute(args, contract):
    """Never called by qualification. All real ID reads are downstream of six HEAD admissions."""
    repo=Path(args.repo_root).resolve()
    output=Path(args.output).resolve()
    require(not output.exists(),'output already exists')
    output.mkdir(parents=True,mode=0o700)
    all_receipts=[]
    try:
        before=custody_state(repo,contract)
        environment=check_environment(contract)
        qualification_path=Path(args.qualification_result).resolve()
        require(qualification_path.name=='RESULT.json','qualification must be an accepted RESULT.json')
        verify_manifest(qualification_path.parent/'MANIFEST.sha256',
                        {'RESULT.json','ENVIRONMENT.json', *(name+'.txt' for name in GROUPS)})
        qualification=load(qualification_path)
        validate_qualification(qualification,contract,before['source_manifest_sha256'],before['contract_sha256'])
        require(load(qualification_path.parent/'ENVIRONMENT.json')==environment,
                'runtime bytes differ from engineering qualification')
        if not admit_sources(contract,output,'PRE_READ_HEAD'):
            save(output/'SOURCE_HOLD.json',{'status':'HOLD_NO_IDENTIFIER_DECODE','real_identifiers_decoded':0,
                                          'reason':'all six historical source versions were not admitted'})
            return 2
        verify_local_products(contract)
        all_arrays={};total_bytes=0
        transport=contract['transport']
        for source in contract['remote_sources']:
            name=str(source['snapshot']).zfill(3)+'_'+source['role']
            cache=output/'private_ranges'/name
            options=dict(url=source['url'],etag=source['etag'],size=source['content_length'],last_modified=source['last_modified'],cache_dir=cache,
                         page_bytes=transport['page_bytes'],max_requests=transport['max_requests_per_object'],
                         max_bytes=min(transport['max_bytes_per_object'],transport['max_total_bytes']-total_bytes),
                         allowed_http_origin=transport['allowed_http_origin'],
                         request_timeout=transport['request_timeout_seconds'])
            with VersionBoundRangeFile(**options) as reader:
                with h5py.File(reader,'r') as h5:
                    arrays,receipts=extract_arrays(h5,source['role'],**contract['decode_options'])
                stats=reader.stats
                manifest_digest=sha(reader.manifest_path)
            with VersionBoundRangeFile(**options,offline=True) as reader:
                with h5py.File(reader,'r') as h5:
                    replay_arrays,replay_receipts=extract_arrays(h5,source['role'],**contract['decode_options'])
                compare_replay(arrays,receipts,replay_arrays,replay_receipts)
                require(sha(reader.manifest_path)==manifest_digest,'offline replay changed cache manifest')
            total_bytes+=stats['bytes_fetched']
            require(total_bytes<=transport['max_total_bytes'],'aggregate fetch budget exceeded')
            all_arrays[(source['snapshot'],source['role'])]=arrays
            all_receipts.append({'source':source,'range_manifest_sha256':manifest_digest,'transport_stats':stats,
                                 'datasets':receipts,'offline_replay':'PASS','full_source_sha256':None})
            save(output/'DATASET_CUSTODY.json',all_receipts)
        require(admit_sources(contract,output,'POST_READ_HEAD'),'post-read source version changed')
        results=[]
        for product in contract['local_products']:
            snapshot=product['snapshot']
            release_path=Path(contract['local_custody_root'])/product['filename']
            require(release_path.stat().st_size==product['bytes'] and sha(release_path)==product['sha256'],
                    'local release changed before extraction')
            with h5py.File(release_path,'r') as h5:
                release,receipt=extract_arrays(h5,'BH_Bondi_release_product',**contract['decode_options'])
            require(len(release['/ID'])==product['rows'],'release identifier row count differs')
            with h5py.File(release_path,'r') as h5:
                replay_release,replay_receipt=extract_arrays(h5,'BH_Bondi_release_product',**contract['decode_options'])
            compare_replay(release,receipt,replay_release,replay_receipt)
            require(release_path.stat().st_size==product['bytes'] and sha(release_path)==product['sha256'],
                    'local release changed during extraction/replay')
            all_receipts.append({'source':{'snapshot':snapshot,'role':'BH_Bondi_release_product',
                                          'url':product['source_url'],'filename':product['filename']},
                                 'whole_file_bytes':product['bytes'],'registered_rows':product['rows'],
                                 'full_source_sha256':product['sha256'],'datasets':receipt,
                                 'offline_replay':'PASS_LOCAL_WHOLE_FILE'})
            save(output/'DATASET_CUSTODY.json',all_receipts)
            snap=all_arrays[(snapshot,'full_snapshot')]
            cat=all_arrays[(snapshot,'ordinary_CAESAR_catalogue')]
            fields=[release['/ID'],snap['/PartType5/ParticleIDs'],cat['/galaxy_data/GroupID'],cat['/global_lists/galaxy_bhlist'],
                    cat['/galaxy_data/lists/bhlist'],cat['/galaxy_data/bhlist_start'],cat['/galaxy_data/bhlist_end']]
            inputs=[field.tolist() for field in fields]
            verdict=adjudicate(*inputs)
            independent=compare_with_oracle(inputs,verdict)
            private=output/'private_crosswalks';private.mkdir(exist_ok=True,mode=0o700)
            save(private/(str(snapshot).zfill(3)+'.json'),verdict)
            results.append({'snapshot':snapshot,'status':verdict['status'],'counts':verdict['counts'],
                            'reason_codes':verdict['reason_codes'],'independent':independent,
                            'crosswalk_sha256':sha(private/(str(snapshot).zfill(3)+'.json'))})
        require(len(all_receipts)==9 and sum(len(r['datasets']) for r in all_receipts)==21,
                'complete nine-source, 21-dataset custody missing')
        after=custody_state(repo,contract)
        require(before==after,'protected source/parent/worktree/local custody changed during execution')
        require(len(results)==3 and {r['snapshot'] for r in results}==set(SNAPSHOTS),
                'three snapshot adjudications required')
        passed=all(r['status']=='PASS' for r in results)
        save(output/'REAL_RESULT.json',{'status':'PASS_J3R_EXACT_CROSSWALK' if passed else 'HOLD_J3R_EXACT_CROSSWALK',
                                       'snapshots':results,'total_fetched_bytes':total_bytes,
                                       'source_files':9,'selected_dataset_instances':21,
                                       'source_manifest_sha256':after['source_manifest_sha256'],
                                       'contract_sha256':after['contract_sha256'],
                                       'parent_source_hashes':after['parent_sha256'],
                                       'local_product_hashes':after['local_product_hashes'],
                                       'protected_state':after['protected_state'],
                                       'original_J3_full_file_contract':'HOLD_UNCHANGED','P4':'HOLD_PENDING_SEPARATE_ADOPTION','P6':'HOLD',
                                       'real_other_scientific_values_decoded':0,'model_fits':0,
                                       'source_claim':'URL and strong-validator-bound complete logical identifier datasets; not full-file authentication'})
        manifest(output)
        print('REAL_RESULT '+str(output/'REAL_RESULT.json'),flush=True)
        return 0 if passed else 2
    except Exception as error:
        if (output/'REAL_RESULT.json').exists():
            os.replace(output/'REAL_RESULT.json',output/'REJECTED_REAL_RESULT.json')
        save(output/'EXECUTION_HOLD.json',{'status':'HOLD_EXECUTION_NOT_ACCEPTED','error':str(error),
                                          'completed_source_custody_receipts':len(all_receipts),
                                          'scientific_logbook_written':False})
        print('HOLD '+str(error),file=sys.stderr,flush=True)
        return 2


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode',choices=['qualify','certify','execute'],default='qualify')
    parser.add_argument('--repo-root',default='/home/satal/bh_stability_vector_space')
    parser.add_argument('--work-root',default='/home/satal/bh_j3r_work/003')
    parser.add_argument('--output',required=True)
    parser.add_argument('--qualification-result')
    args=parser.parse_args()
    contract=load(HERE/'contract.json')
    if args.mode=='execute':
        require(args.qualification_result,'execute requires a prior qualified result')
        return execute(args,contract)
    return qualify(args,contract)


if __name__=='__main__':
    raise SystemExit(main())
