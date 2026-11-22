# Standalone synthetic lineage scheduler

Status: experimental / UNCERTIFIED. New opt-in CLI; no existing files or launchers
are changed. No CI identifier, War Lab integration, payment or deployment change.

This is a partial control-plane foundation, NOT trained agents, self-improving
models, independent processes, or full autonomous evolution. Rows represent
synthetic logical agents. PASSED means the fixed synthetic step completed; it is
not a capability evaluation or permission to execute tools. The current step
records lineage metadata and always passes. It does not measure improvement.

## Implemented
- Durable SQLite runs, ancestry, generations, status and event records.
- Automatic child-record creation during each synthetic tick.
- Shared node allocation per run, transactionally enforced across connections.
- Pause/resume, queue expiration, atomic rollback and restart persistence.
- No fixed lineage-generation policy ceiling. SQLite integer and physical storage
  limits still apply; this is not mathematically infinite growth.
- A new explicitly created run may descend from a passed ancestor, preserving
  generation numbering. This allocates a NEW owner-requested budget; the scheduler
  never renews its own budget. Within a run, children consume the same allocation.
- No token-bucket growth-rate policy: the sequential runner ticks as fast as its
  finite step count, deadline and SQLite allow. It does not maximize hardware use.

## Deliberate boundaries
Per-run nodes, seconds, fanout and invocation steps are positive integers capped
at 1,000,000 for input validation. Defaults are 32 nodes, 60 seconds, fanout 2,
32 steps. These are operating limits, not a lifetime generation cap.
No automatic budget replenishment, global disk quota, parallel inference scheduler,
retention compactor, authenticated multi-user API, process sandbox or daemon.
CLI authority is the local OS account; do not expose this module directly to
models or remote users. The library accepts a DB path for tests; the CLI uses
lab.config() external storage validation. Records are never automatically deleted.
Pause blocks new ticks; it does not extend the deadline. Existing A2A fixture
limits and all training/promotion guards remain unchanged.

## Commands from repository root
Use the dedicated Python environment. Replace RUN_ID and PASSED_AGENT_ID with
actual IDs returned by create/run, not literal placeholders.

    python local-training/growth_lineage.py create --nodes 32 --seconds 300 --fanout 2
    python local-training/growth_lineage.py run --run-id RUN_ID --steps 32
    python local-training/growth_lineage.py status --run-id RUN_ID
    python local-training/growth_lineage.py pause --run-id RUN_ID
    python local-training/growth_lineage.py resume --run-id RUN_ID
    python local-training/growth_lineage.py create --parent PASSED_AGENT_ID --nodes 32 --seconds 300

Run targeted tests:

    python -m unittest discover -s local-training/tests -p test_growth_lineage.py -v

11 tests passed in the assistant Python environment against these two new Python
files. The full repository suite, Windows CLI path and live dashboard integration
were not tested here. Dashboard integration is not implemented.

## Next implementation requirements
Real workers need approved model/checkpoint identity, provenance, task-specific
held-out evaluations, finite call/token budgets, leases and recovery outside DB
transactions. Child capabilities must not exceed parent authority. Training and
promotion require separate reviewed execution, resource isolation and measured
results; no trained flag or deployment is granted by synthetic PASSED status.
