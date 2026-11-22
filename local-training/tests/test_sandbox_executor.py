import concurrent.futures
import json
import pathlib
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import sandbox_executor as ex

H = 'a' * 64


class SandboxExecutorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.temp.name) / 'tasks.sqlite'
        self.store = ex.Sandbox(self.path)
        self.mock = patch.object(ex.cp, 'brief', return_value={'library_sha256': H, 'mode': 'proposal-only'})
        self.render = self.mock.start()
        self.run = self.store.create('agent', 2, 300)

    def tearDown(self):
        self.mock.stop()
        self.temp.cleanup()

    def submit(self, key='one', run=None):
        return self.store.submit(run or self.run, 'agent', key, 'demand.discover', H)

    def test_real_execution_and_restart_receipt(self):
        task = self.submit()
        receipt = self.store.execute(self.run, 'agent', task)
        self.assertFalse(receipt['commercial_value_verified'])
        self.assertEqual(receipt['action'], 'brief.render')
        self.assertEqual(ex.Sandbox(self.path).execute(self.run, 'agent', task), receipt)
        self.render.assert_called_with('demand.discover', expected_hash=H)

    def test_duplicate_does_not_consume(self):
        task = self.submit()
        self.assertEqual(self.submit(), task)
        self.submit('two')
        with self.assertRaises(ValueError): self.submit('three')

    def test_conflicting_key_rejected(self):
        self.submit()
        with self.assertRaises(ValueError):
            self.store.submit(self.run, 'agent', 'one', 'offer.design', H)

    def test_scope(self):
        task = self.submit()
        with self.assertRaises(ValueError): self.store.execute(self.run, 'other', task)
        other = self.store.create('agent', 2, 300)
        with self.assertRaises(ValueError): self.store.execute(other, 'agent', task)

    def test_revocation_blocks_cached_execution(self):
        task = self.submit()
        self.store.execute(self.run, 'agent', task)
        self.store.revoke(self.run, 'agent')
        with self.assertRaises(ValueError): self.store.execute(self.run, 'agent', task)
        with self.assertRaises(ValueError): self.submit('new')

    def test_expiry(self):
        task = self.submit()
        with patch.object(ex.time, 'time', return_value=1e12):
            with self.assertRaises(ValueError): self.store.execute(self.run, 'agent', task)
            with self.assertRaises(ValueError): self.submit('new')

    def test_bad_allocations(self):
        for bad in (True, 0, -1, 1.5, float('nan'), 2**63):
            with self.assertRaises(ValueError): self.store.create('agent', bad, 1)
            with self.assertRaises(ValueError): self.store.create('agent', 1, bad)

    def test_invalid_identifiers_and_hash(self):
        with self.assertRaises(ValueError): self.store.create('', 1, 1)
        with self.assertRaises(ValueError):
            self.store.submit(self.run, 'agent', 'one', 'demand.discover', 'not-hash')

    def test_failure_is_durable_and_terminal(self):
        task = self.submit()
        self.render.side_effect = ValueError('Changed playbook')
        with self.assertRaises(ValueError): self.store.execute(self.run, 'agent', task)
        self.render.side_effect = None
        with self.assertRaises(ValueError): ex.Sandbox(self.path).execute(self.run, 'agent', task)

    def test_failed_admission_does_not_consume(self):
        self.render.side_effect = ValueError('Unknown or modified playbook')
        with self.assertRaises(ValueError): self.submit()
        self.render.side_effect = None
        self.submit(); self.submit('two')

    def test_expiry_during_render_discards_artifact(self):
        task = self.submit()
        with patch.object(ex.time, 'time', side_effect=[0, 1e12]):
            with self.assertRaises(ValueError): self.store.execute(self.run, 'agent', task)

    def test_concurrent_allocations(self):
        run = self.store.create('agent', 1, 300)
        def attempt(key):
            try:
                return ex.Sandbox(self.path).submit(run, 'agent', key, 'demand.discover', H)
            except ValueError:
                return None
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            results = list(pool.map(attempt, ['a', 'b']))
        self.assertEqual(sum(x is not None for x in results), 1)

    def test_concurrent_replay_is_single_execution(self):
        task = self.submit()
        before = self.render.call_count
        def attempt(_):
            return ex.Sandbox(self.path).execute(self.run, 'agent', task)
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            results = list(pool.map(attempt, [0, 1]))
        self.assertEqual(results[0], results[1])
        self.assertEqual(self.render.call_count - before, 1)

    def test_no_self_reported_promotion(self):
        with self.assertRaises(ValueError): self.store.promotion(profit=100000, trained=True)


if __name__ == '__main__': unittest.main()
