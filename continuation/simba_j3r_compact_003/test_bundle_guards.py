"""Fail-closed bundle admission/publication, using fabricated receipts only."""
import contextlib
import copy
import io
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import j3r_bundle as bundle


class BundleGuardTests(unittest.TestCase):
    def setUp(self):
        self.contract = bundle.load(bundle.HERE / 'contract.json')
        self.contract['qualification_groups'] = list(bundle.GROUPS)
        self.source_digest, self.contract_digest = 'a' * 64, 'b' * 64
        self.report = {
            'schema': bundle.QUALIFICATION_SCHEMA, 'stage': self.contract['stage'],
            'status': bundle.QUALIFICATION_STATUS,
            'source_manifest_sha256': self.source_digest, 'contract_sha256': self.contract_digest,
            'qualification_gates': {name: 'PASS' for name in set(bundle.GROUPS) | bundle.FIXED_GATES},
            'test_groups': {name: {'methods_run': 1, 'failures': 0, 'errors': 0,
                                   'skips': 0, 'successful': True} for name in bundle.GROUPS},
            'test_methods_run': len(bundle.GROUPS), 'gate_state': dict(bundle.UNCHANGED_GATE_STATE),
            'local_product_hashes': bundle.registered_product_receipts(self.contract),
            'real_identifier_values_decoded': 0, 'real_other_scientific_values_decoded': 0,
            'real_model_fits': 0,
        }
        self.historical = copy.deepcopy(self.contract['remote_sources']) + [
            {'snapshot': p['snapshot'], 'role': 'BH_Bondi_release_product',
             'url': p['source_url'], 'content_length': p['bytes'],
             'frozen_BH_Bondi_sha256': p['sha256'], 'frozen_BH_Bondi_rows': p['rows']}
            for p in self.contract['local_products']]

    def validate(self):
        bundle.validate_qualification(self.report, self.contract, self.source_digest, self.contract_digest)

    def test_complete_qualification_and_reordered_history_accepted(self):
        self.validate()
        bundle.validate_historical_sources(self.contract, list(reversed(self.historical)))

    def test_empty_or_partial_gate_sets_rejected(self):
        for gates in ({}, {'source_scope_and_parent_custody': 'PASS'}):
            with self.subTest(gates=gates):
                self.report['qualification_gates'] = gates
                with self.assertRaises(bundle.QualificationError):
                    self.validate()

    def test_changed_result_identity_or_hash_rejected(self):
        for key in ('schema', 'stage', 'status', 'source_manifest_sha256', 'contract_sha256'):
            with self.subTest(key=key):
                prior = self.report[key]
                self.report[key] = 'changed'
                with self.assertRaises(bundle.QualificationError):
                    self.validate()
                self.report[key] = prior

    def test_absent_failed_skipped_or_boolean_test_count_rejected(self):
        name = next(iter(bundle.GROUPS))
        prior = copy.deepcopy(self.report['test_groups'][name])
        for key, value in [('methods_run', 0), ('methods_run', True), ('failures', 1),
                           ('errors', 1), ('skips', 1), ('successful', False)]:
            with self.subTest(key=key, value=value):
                self.report['test_groups'][name] = dict(prior, **{key: value})
                with self.assertRaises(bundle.QualificationError):
                    self.validate()
        del self.report['test_groups'][name]
        with self.assertRaises(bundle.QualificationError):
            self.validate()

    def test_gate_promotion_and_release_receipt_tamper_rejected(self):
        self.report['gate_state']['J3_original'] = 'PASS'
        with self.assertRaises(bundle.QualificationError):
            self.validate()
        self.report['gate_state'] = dict(bundle.UNCHANGED_GATE_STATE)
        self.report['local_product_hashes'][0]['rows'] += 1
        with self.assertRaises(bundle.QualificationError):
            self.validate()

    def test_empty_duplicate_or_missing_contract_groups_rejected(self):
        for names in ([], list(bundle.GROUPS)[:-1], [next(iter(bundle.GROUPS))] * len(bundle.GROUPS)):
            with self.subTest(names=names):
                self.contract['qualification_groups'] = names
                with self.assertRaises(bundle.QualificationError):
                    bundle.validate_contract_scope(self.contract)

    def test_truncated_or_duplicate_remote_objects_rejected(self):
        original = copy.deepcopy(self.contract['remote_sources'])
        for remote in ([], original[:-1], original[:-1] + [original[0]]):
            with self.subTest(count=len(remote)):
                self.contract['remote_sources'] = remote
                with self.assertRaises(bundle.QualificationError):
                    bundle.validate_historical_sources(self.contract, self.historical)

    def test_historical_source_version_and_frozen_release_rows_rejected(self):
        for index, key in [(0, 'etag'), (6, 'frozen_BH_Bondi_sha256'), (6, 'frozen_BH_Bondi_rows')]:
            with self.subTest(key=key):
                history = copy.deepcopy(self.historical)
                history[index][key] = 'changed'
                with self.assertRaises(bundle.QualificationError):
                    bundle.validate_historical_sources(self.contract, history)

    def test_duplicate_local_products_rejected(self):
        self.contract['local_products'][-1] = self.contract['local_products'][0]
        with self.assertRaises(bundle.QualificationError):
            bundle.validate_contract_scope(self.contract)

    def test_decode_option_drift_rejected(self):
        self.contract['decode_options']['max_elements'] += 1
        with self.assertRaises(bundle.QualificationError):
            bundle.validate_contract_scope(self.contract)

    def test_invalid_qualification_never_attempts_remote_head(self):
        with tempfile.TemporaryDirectory(prefix='bh_j3r_admission_fixture_') as directory:
            root = Path(directory)
            proof = root / 'qualification'; proof.mkdir()
            self.report['qualification_gates'] = {}
            bundle.save(proof / 'RESULT.json', self.report)
            bundle.save(proof / 'ENVIRONMENT.json', {})
            bundle.manifest(proof)
            args = SimpleNamespace(repo_root=str(root), output=str(root / 'execute'),
                                   qualification_result=str(proof / 'RESULT.json'))
            state = {'source_manifest_sha256': self.source_digest, 'contract_sha256': self.contract_digest}
            with patch.object(bundle, 'custody_state', return_value=state), \
                    patch.object(bundle, 'check_environment', return_value={}), \
                    patch.object(bundle, 'admit_sources') as head, \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(bundle.execute(args, self.contract), 2)
            head.assert_not_called()
            self.assertFalse((root / 'execute' / 'REAL_RESULT.json').exists())
            self.assertTrue((root / 'execute' / 'EXECUTION_HOLD.json').exists())

    def test_failed_publication_retains_logbook_and_rejects_success_result(self):
        with tempfile.TemporaryDirectory(prefix='bh_j3r_publication_fixture_') as directory:
            root = Path(directory)
            logbook = root / 'continuation' / 'SIMBA_CONTINUATION_LOGBOOK.jsonl'
            logbook.parent.mkdir()
            original = b'{"entry":1,"stage":"PREVIOUS"}\n'
            logbook.write_bytes(original)
            state = {'source_manifest_sha256': self.source_digest, 'contract_sha256': self.contract_digest,
                     'protected_state': {}, 'parent_sha256': {}}
            args = SimpleNamespace(repo_root=str(root), work_root=str(root),
                                   output=str(root / 'qualification'), mode='certify')
            def fixture_suite(*args, **kwargs):
                return unittest.TestSuite([unittest.FunctionTestCase(lambda: None)])
            with patch.object(bundle, 'custody_state', return_value=state), \
                    patch.object(bundle, 'check_environment', return_value={}), \
                    patch.object(bundle, 'verify_local_products', return_value=bundle.registered_product_receipts(self.contract)), \
                    patch.object(bundle, 'source_preflight_summary', return_value={}), \
                    patch.object(unittest.TestLoader, 'discover', side_effect=fixture_suite), \
                    patch.object(bundle, 'manifest', side_effect=OSError('fabricated publication failure')), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(bundle.qualify(args, self.contract), 1)
            self.assertEqual(logbook.read_bytes(), original)
            self.assertFalse((root / 'qualification' / 'RESULT.json').exists())
            self.assertTrue((root / 'qualification' / 'REJECTED_RESULT.json').exists())
            self.assertTrue((root / 'qualification' / 'FAILED_ATTEMPT.json').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
