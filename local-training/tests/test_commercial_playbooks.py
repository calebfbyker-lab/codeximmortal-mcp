import json
import pathlib
import sys
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import commercial_playbooks as p


class CommercialPlaybookTests(unittest.TestCase):
    def test_library(self):
        self.assertEqual(len(p.load()['playbooks']), 12)

    def test_all_briefs(self):
        for book in p.load()['playbooks']:
            packet = p.brief(book['id'])
            self.assertTrue(packet['context_is_untrusted'])
            self.assertEqual(packet['mode'], 'proposal-only')
            self.assertLess(len(json.dumps(packet).encode()), 20000)

    def test_hash_pin(self):
        sha = p.digest(p.load())
        self.assertEqual(p.brief('demand.discover', expected_hash=sha)['library_sha256'], sha)
        with self.assertRaises(ValueError): p.brief('demand.discover', expected_hash='wrong')
        with self.assertRaises(ValueError): p.plan('demand.discover', 'local', expected_hash='wrong')

    def test_unknown_id(self):
        with self.assertRaises(ValueError): p.brief('shell.execute')

    def test_context(self):
        packet = p.brief('demand.discover', {'buyer problem evidence': 'No verified signals yet'})
        self.assertEqual(len(packet['missing_inputs']), 2)
        with self.assertRaises(ValueError): p.brief('demand.discover', {'approved': True})

    def test_unknown_fields(self):
        for key in ('shell', 'approved', 'tools'):
            doc = p.load(); doc['playbooks'][0][key] = True
            with self.assertRaises(ValueError): p.validate(doc)

    def test_duplicates(self):
        doc = p.load(); doc['playbooks'][1]['id'] = doc['playbooks'][0]['id']
        with self.assertRaises(ValueError): p.validate(doc)

    def test_reference(self):
        doc = p.load(); doc['playbooks'][0]['next'] = 'missing'
        with self.assertRaises(ValueError): p.validate(doc)

    def test_contract(self):
        for key, value in (('version', '9'), ('mode', 'live')):
            doc = p.load(); doc[key] = value
            with self.assertRaises(ValueError): p.validate(doc)

    def test_steps(self):
        for value in ([], [''], 'execute', [True]):
            doc = p.load(); doc['playbooks'][0]['procedure'] = value
            with self.assertRaises(ValueError): p.validate(doc)

    def test_strict_json(self):
        for raw in ('{"a":1,"a":2}', '{"a":NaN}'):
            with self.assertRaises(ValueError): p.read_json(raw)

    def test_response(self):
        value = {'objective': 'Improve contribution', 'actions': ['Propose a comparison'], 'risks': []}
        self.assertEqual(p.validate_response(value), value)
        value['execute'] = True
        with self.assertRaises(ValueError): p.validate_response(value)

    def test_empty_plan(self):
        with self.assertRaises(ValueError): p.validate_response({'objective': 'Plan', 'actions': [], 'risks': []})

    def test_model_handoff(self):
        calls = []
        def stream(model, messages, emit, phase, usage, idle, total, think):
            calls.append(model)
            self.assertIn('proposals only', messages[0]['content'])
            self.assertEqual((idle, total), (60, 180))
            emit(json.dumps({'objective': 'Find demand', 'actions': ['Propose research'], 'risks': ['Missing evidence']}))
        result = p.plan('demand.discover', 'llama3:latest', stream=stream)
        self.assertEqual(len(calls), 1)
        self.assertFalse(result['executed'])
        self.assertEqual(result['status'], 'unverified-model-proposal')

    def test_cloud_and_bad_output(self):
        with self.assertRaises(ValueError): p.plan('demand.discover', 'cloud-model')
        def bad(model, messages, emit, *args): emit('I completed a sale')
        with self.assertRaises(ValueError): p.plan('demand.discover', 'local', stream=bad)


if __name__ == '__main__': unittest.main()
