import concurrent.futures
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from growth_lineage import Growth


class GrowthTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = pathlib.Path(self.tmp.name) / 'growth.db'
        self.now = 1000
        self.g = Growth(self.path, clock=lambda: self.now)

    def tearDown(self):
        self.g.close(); self.tmp.cleanup()

    def test_auto_spawn_consumes_shared_budget(self):
        r = self.g.create(20, 60)
        for _ in range(30): self.g.tick(r['run'])
        s = self.g.status(r['run'])
        self.assertEqual(s['counts'], {'PASSED': 20})
        self.assertEqual(s['remaining'], 0)

    def test_no_generation_ceiling_across_explicit_runs(self):
        parent = None
        for _ in range(10):
            r = self.g.create(1, 60, parent=parent)
            self.g.tick(r['run']); parent = r['agent']
        row = self.g.db.execute('SELECT generation FROM growth_agents WHERE id=?', (parent,)).fetchone()
        self.assertEqual(row[0], 9)

    def test_pause_resume(self):
        r = self.g.create(2, 60)
        self.g.pause(r['run'])
        self.assertEqual(self.g.tick(r['run'])['state'], 'paused')
        self.g.pause(r['run'], False)
        self.assertEqual(self.g.tick(r['run'])['state'], 'evaluated')

    def test_deadline(self):
        r = self.g.create(2, 1); self.now += 2
        self.assertEqual(self.g.tick(r['run'])['state'], 'expired')
        self.assertEqual(self.g.status(r['run'])['counts'], {'EXPIRED': 1})

    def test_unpassed_parent_rejected(self):
        r = self.g.create(1, 60)
        with self.assertRaises(ValueError): self.g.create(1, 60, parent=r['agent'])

    def test_restart(self):
        r = self.g.create(4, 60); self.g.tick(r['run'])
        self.g.close(); self.g = Growth(self.path, clock=lambda: self.now)
        for _ in range(6): self.g.tick(r['run'])
        self.assertEqual(self.g.status(r['run'])['counts'], {'PASSED': 4})

    def test_concurrent_connections_cannot_multiply_budget(self):
        r = self.g.create(12, 60)
        def work(_):
            g = Growth(self.path, clock=lambda: self.now)
            try:
                for _ in range(12): g.tick(r['run'])
            finally: g.close()
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(work, range(4)))
        self.assertEqual(self.g.status(r['run'])['counts'], {'PASSED': 12})

    def test_failure_rolls_back_entire_tick(self):
        r = self.g.create(3, 60)
        original = self.g.event
        def fail(*args): raise OSError('test')
        self.g.event = fail
        with self.assertRaises(OSError): self.g.tick(r['run'])
        self.g.event = original
        self.assertEqual(self.g.status(r['run'])['counts'], {'QUEUED': 1})
        self.assertEqual(self.g.status(r['run'])['remaining'], 2)

    def test_invalid_budgets(self):
        for n in (True, -1, 0, 1.5, 1000001):
            with self.assertRaises(ValueError): self.g.create(n, 60)

    def test_unknown_run(self):
        with self.assertRaises(LookupError): self.g.tick('missing')

    def test_never_claims_training(self):
        r = self.g.create(1, 60); self.g.tick(r['run'])
        evidence = json.loads(self.g.db.execute('SELECT evidence FROM growth_agents').fetchone()[0])
        self.assertFalse(evidence['trained']); self.assertEqual(evidence['modelCalls'], 0)


if __name__ == '__main__': unittest.main()
