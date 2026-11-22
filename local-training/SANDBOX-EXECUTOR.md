# Durable local playbook executor (experimental)

This additive patch preserves commercial_playbooks.py, the 12 playbooks and their
existing tests. sandbox_executor.py imports commercial_playbooks.brief directly.
It executes only the registered local operation brief.render and stores the
resulting artifact and receipt in SQLite. It makes no model or network calls.
A receipt proves local task completion, not capability, sales, training or profit.

## Agent use
Select a playbook and review its hash using commercial_playbooks.py validate.
A local operator creates a run bound to an agent label, unit allocation and expiry.
An agent then submits tasks with that run, label, unique key and reviewed hash,
and executes the returned task ID. One accepted task consumes one unit. Duplicate
submission reuses the task without consuming another unit; conflicting payloads
are rejected. Completion receipts survive process restart and replay without
rendering again. Admission and completion use BEGIN IMMEDIATE transactions.
Failed tasks retain their allocated unit and cannot automatically retry. A crash
rolls back the active transaction; since rendering has no external side effect,
retrying an uncommitted render is safe. Revocation blocks even cached execution.

## Commands from repository root
Use the existing dedicated Python environment. Put the SQLite file outside source
control, for example in an operator-owned temporary directory. Replace identifiers
and HASH with actual output, not invented evidence.

    python local-training/sandbox_executor.py create --db DB --agent agent1 --units 4 --seconds 300
    python local-training/sandbox_executor.py submit --db DB --agent agent1 --run RUN --key first --playbook demand.discover --hash HASH
    python local-training/sandbox_executor.py execute --db DB --agent agent1 --run RUN --task TASK
    python local-training/sandbox_executor.py revoke --db DB --agent agent1 --run RUN
    python -m unittest discover -s local-training/tests -p test_sandbox_executor.py -v

## Trust boundary and unfinished work
This is NOT a remotely authenticated service, financial ledger or signed grant
issuer. Agent labels provide application-level binding, not identity verification.
The local operator and process own the database and allocation authority; arbitrary
code with that filesystem access can change them. Do not expose this API to
untrusted agents, mount its database into their sandbox, or add financial handlers.
No tenant isolation or operating-system sandbox is established by this module.
Schema code is local state only; no commerce database or deployment is migrated.
No unit represents money, no allocation renews itself, and no generation limit is
introduced. Existing dashboards and lineage schedulers are not automatically wired.

Self-reported commercial evidence is not accepted: promotion() always denies until
an independent authoritative-commerce adapter and approved promotion process exist.
Live sales, outreach, price changes, payments, deployment and training remain absent.
Do not promote on synthetic receipts or weaken policy to claim autonomous commerce.

## Evidence
14 preparation-environment tests passed using a mocked briefing dependency and
real temporary SQLite files, including concurrent connections and restart/replay.
Actual Windows execution, the full repo suite, actual briefing integration and
production operation remain unverified. Expected full Python count: 107 if the
previous 93 tests remain unchanged; that count has not been observed.
