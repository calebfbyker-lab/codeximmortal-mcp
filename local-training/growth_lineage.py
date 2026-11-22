"""Opt-in durable synthetic lineage scheduler. No model training or external tools."""
import argparse
import json
import sqlite3
import time
import uuid
from contextlib import contextmanager


def positive(value, name):
    if type(value) is not int or not 0 < value <= 1000000:
        raise ValueError(name + ' must be an integer in 1..1000000')
    return value


class Growth:
    def __init__(self, path, clock=time.time):
        self.clock = clock
        self.db = sqlite3.connect(str(path), isolation_level=None, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        PRAGMA journal_mode=WAL;
        PRAGMA synchronous=FULL;
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS growth_runs(
          id TEXT PRIMARY KEY, remaining INTEGER NOT NULL CHECK(remaining>=0),
          deadline REAL NOT NULL, paused INTEGER NOT NULL DEFAULT 0,
          fanout INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS growth_agents(
          id TEXT PRIMARY KEY, run TEXT NOT NULL REFERENCES growth_runs(id),
          parent TEXT REFERENCES growth_agents(id), generation INTEGER NOT NULL,
          state TEXT NOT NULL, evidence TEXT);
        CREATE INDEX IF NOT EXISTS growth_queue ON growth_agents(state,run);
        CREATE TABLE IF NOT EXISTS growth_events(
          seq INTEGER PRIMARY KEY, time REAL NOT NULL, agent TEXT, kind TEXT NOT NULL);
        """)

    @contextmanager
    def transaction(self):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            yield
            self.db.execute('COMMIT')
        except BaseException:
            self.db.execute('ROLLBACK')
            raise

    def event(self, agent, kind):
        self.db.execute('INSERT INTO growth_events(time,agent,kind) VALUES(?,?,?)',
                        (self.clock(), agent, kind))

    def create(self, nodes, seconds, fanout=2, parent=None):
        positive(nodes, 'nodes'); positive(seconds, 'seconds'); positive(fanout, 'fanout')
        with self.transaction():
            generation = 0
            if parent is not None:
                row = self.db.execute('SELECT * FROM growth_agents WHERE id=?', (parent,)).fetchone()
                if row is None or row['state'] != 'PASSED':
                    raise ValueError('Continuation needs a passed synthetic ancestor')
                generation = row['generation'] + 1
            run, agent = str(uuid.uuid4()), str(uuid.uuid4())
            self.db.execute('INSERT INTO growth_runs(id,remaining,deadline,fanout) VALUES(?,?,?,?)',
                            (run, nodes-1, self.clock()+seconds, fanout))
            self.db.execute('INSERT INTO growth_agents VALUES(?,?,?,?,?,NULL)',
                            (agent, run, parent, generation, 'QUEUED'))
            self.event(agent, 'created.synthetic')
        return {'run': run, 'agent': agent}

    def pause(self, run, paused=True):
        if type(paused) is not bool:
            raise ValueError('paused must be boolean')
        with self.transaction():
            if self.db.execute('UPDATE growth_runs SET paused=? WHERE id=?',
                               (int(paused), run)).rowcount != 1:
                raise LookupError('Unknown run')
            self.event(None, 'paused' if paused else 'resumed')

    def tick(self, run):
        # Entire deterministic evaluation and child admission commit atomically.
        # Never put model/network/process execution inside this transaction.
        with self.transaction():
            policy = self.db.execute('SELECT * FROM growth_runs WHERE id=?', (run,)).fetchone()
            if policy is None:
                raise LookupError('Unknown run')
            if policy['paused']:
                return {'state': 'paused'}
            if self.clock() >= policy['deadline']:
                self.db.execute("UPDATE growth_agents SET state='EXPIRED' WHERE run=? AND state='QUEUED'", (run,))
                return {'state': 'expired'}
            row = self.db.execute("SELECT * FROM growth_agents WHERE run=? AND state='QUEUED' ORDER BY rowid LIMIT 1", (run,)).fetchone()
            if row is None:
                return {'state': 'idle'}
            # Fixed integrity exercise, NOT training, intelligence, or a fitness benchmark.
            evidence = json.dumps({'synthetic': True, 'trained': False, 'modelCalls': 0,
                                   'check': 'lineage_integer_v1', 'generation': row['generation']})
            self.db.execute("UPDATE growth_agents SET state='PASSED',evidence=? WHERE id=?", (evidence, row['id']))
            self.event(row['id'], 'evaluated.synthetic')
            children = min(policy['fanout'], policy['remaining'])
            for _ in range(children):
                child = str(uuid.uuid4())
                self.db.execute('INSERT INTO growth_agents VALUES(?,?,?,?,?,NULL)',
                                (child, run, row['id'], row['generation']+1, 'QUEUED'))
                self.event(child, 'spawned.synthetic')
            self.db.execute('UPDATE growth_runs SET remaining=remaining-? WHERE id=?', (children, run))
            return {'state': 'evaluated', 'agent': row['id'], 'children': children}

    def status(self, run):
        row = self.db.execute('SELECT * FROM growth_runs WHERE id=?', (run,)).fetchone()
        if row is None:
            raise LookupError('Unknown run')
        counts = self.db.execute('SELECT state,COUNT(*) FROM growth_agents WHERE run=? GROUP BY state', (run,)).fetchall()
        return dict(row) | {'counts': dict(counts), 'mode': 'synthetic-only',
                            'maxGenerationPolicy': None, 'trainingEnabled': False}

    def close(self):
        self.db.close()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('create', 'run', 'status', 'pause', 'resume'))
    p.add_argument('--run-id'); p.add_argument('--parent')
    p.add_argument('--nodes', type=int, default=32)
    p.add_argument('--seconds', type=int, default=60)
    p.add_argument('--fanout', type=int, default=2)
    p.add_argument('--steps', type=int, default=32)
    a = p.parse_args(argv)
    if a.action != 'create' and not a.run_id:
        p.error('--run-id required')
    positive(a.steps, 'steps')
    # Reuse the existing external-storage validation. No repo database writes.
    import lab
    path = lab.config()['home'] / 'growth-synthetic.sqlite3'
    g = Growth(path)
    try:
        if a.action == 'create':
            result = g.create(a.nodes, a.seconds, a.fanout, a.parent)
        elif a.action == 'run':
            for _ in range(a.steps):
                if g.tick(a.run_id)['state'] != 'evaluated':
                    break
            result = g.status(a.run_id)
        elif a.action in ('pause', 'resume'):
            g.pause(a.run_id, a.action == 'pause'); result = g.status(a.run_id)
        else:
            result = g.status(a.run_id)
        print(json.dumps(result, indent=2))
    finally:
        g.close()


if __name__ == '__main__':
    main()
