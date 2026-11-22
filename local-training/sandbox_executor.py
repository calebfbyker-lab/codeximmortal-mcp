"""Durable LOCAL sandbox briefing tasks. No live authorization or profit claims."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import pathlib
import re
import sqlite3
import time
import uuid
import commercial_playbooks as cp


def token(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}', value):
        raise ValueError('Invalid identifier')
    return value


def integer(value):
    if type(value) is not int or not 1 <= value <= 2147483647:
        raise ValueError('Positive integer allocation required')
    return value


class Sandbox:
    def __init__(self, path):
        self.path = str(path)
        with self.tx() as db:
            db.execute('CREATE TABLE IF NOT EXISTS sandbox_runs (id TEXT PRIMARY KEY, agent TEXT NOT NULL, remaining INTEGER NOT NULL CHECK(remaining>=0), deadline REAL NOT NULL, revoked INTEGER NOT NULL DEFAULT 0)')
            db.execute('CREATE TABLE IF NOT EXISTS sandbox_tasks (id TEXT PRIMARY KEY, run TEXT NOT NULL REFERENCES sandbox_runs(id), idem TEXT NOT NULL, payload TEXT NOT NULL, state TEXT NOT NULL, receipt TEXT, UNIQUE(run,idem))')

    @contextmanager
    def tx(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def create(self, agent, units, seconds):
        token(agent); integer(units); integer(seconds)
        run = str(uuid.uuid4())
        with self.tx() as db:
            db.execute('INSERT INTO sandbox_runs VALUES (?,?,?,?,0)',
                       (run, agent, units, time.time() + seconds))
        return run

    def active(self, db, run, agent):
        token(run); token(agent)
        row = db.execute('SELECT * FROM sandbox_runs WHERE id=? AND agent=?', (run, agent)).fetchone()
        if row is None or row['revoked'] or time.time() >= row['deadline']:
            raise ValueError('Unknown, expired or revoked sandbox run')
        return row

    def submit(self, run, agent, idem, playbook, library_hash):
        token(idem); token(playbook)
        if not isinstance(library_hash, str) or not re.fullmatch('[0-9a-f]{64}', library_hash):
            raise ValueError('Reviewed library hash required')
        payload = json.dumps({'playbook': playbook, 'hash': library_hash}, sort_keys=True)
        with self.tx() as db:
            row = self.active(db, run, agent)
            old = db.execute('SELECT * FROM sandbox_tasks WHERE run=? AND idem=?', (run, idem)).fetchone()
            if old:
                if old['payload'] != payload:
                    raise ValueError('Conflicting idempotency key')
                return old['id']
            cp.brief(playbook, expected_hash=library_hash)
            if db.execute('UPDATE sandbox_runs SET remaining=remaining-1 WHERE id=? AND remaining>0', (run,)).rowcount != 1:
                raise ValueError('Allocation exhausted')
            task = str(uuid.uuid4())
            db.execute('INSERT INTO sandbox_tasks VALUES (?,?,?,?,?,NULL)',
                       (task, row['id'], idem, payload, 'PENDING'))
        return task

    def execute(self, run, agent, task):
        token(task)
        with self.tx() as db:
            self.active(db, run, agent)
            row = db.execute('SELECT * FROM sandbox_tasks WHERE id=? AND run=?', (task, run)).fetchone()
            if row is None:
                raise ValueError('Unknown task')
            if row['state'] == 'COMPLETED':
                return json.loads(row['receipt'])
            if row['state'] != 'PENDING':
                raise ValueError('Task is terminal; no automatic retry')
            try:
                payload = json.loads(row['payload'])
                brief = cp.brief(payload['playbook'], expected_hash=payload['hash'])
                self.active(db, run, agent)
                raw = json.dumps(brief, sort_keys=True, separators=(',', ':'), allow_nan=False)
                receipt = {'mode': 'sandbox-only', 'action': 'brief.render', 'task': task,
                           'run': run, 'agent': agent, 'library_sha256': payload['hash'],
                           'artifact_sha256': hashlib.sha256(raw.encode()).hexdigest(),
                           'brief': brief, 'commercial_value_verified': False}
                encoded = json.dumps(receipt, allow_nan=False)
                db.execute("UPDATE sandbox_tasks SET state='COMPLETED',receipt=? WHERE id=?", (encoded, task))
            except Exception:
                db.execute("UPDATE sandbox_tasks SET state='FAILED' WHERE id=?", (task,))
                receipt = None
        if receipt is None:
            raise ValueError('Brief execution failed; task marked FAILED, allocation retained')
        return receipt

    def revoke(self, run, agent):
        token(run); token(agent)
        with self.tx() as db:
            if db.execute('UPDATE sandbox_runs SET revoked=1 WHERE id=? AND agent=?', (run, agent)).rowcount != 1:
                raise ValueError('Unknown run')

    def promotion(self, *args, **kwargs):
        raise ValueError('Disabled: independent commerce evidence and owner-authorized promotion adapter required')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('create', 'submit', 'execute', 'revoke'))
    parser.add_argument('--db', required=True)
    parser.add_argument('--agent', required=True)
    parser.add_argument('--run')
    parser.add_argument('--task')
    parser.add_argument('--key')
    parser.add_argument('--playbook')
    parser.add_argument('--hash')
    parser.add_argument('--units', type=int)
    parser.add_argument('--seconds', type=int)
    args = parser.parse_args()
    store = Sandbox(pathlib.Path(args.db))
    if args.action == 'create':
        result = {'run': store.create(args.agent, args.units, args.seconds), 'mode': 'sandbox-only'}
    elif args.action == 'submit':
        result = {'task': store.submit(args.run, args.agent, args.key, args.playbook, args.hash)}
    elif args.action == 'execute':
        result = store.execute(args.run, args.agent, args.task)
    else:
        store.revoke(args.run, args.agent)
        result = {'revoked': True}
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
