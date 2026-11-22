# Durable delegation fixture (UNCERTIFIED)

Opt-in launcher: `a2a_fixture.py`. Existing chat launchers remain unchanged.
This is a restricted experimental SendMessage/GetTask subset, not full A2A
conformance. MCP 2026-07-28 is a compatibility target only: no MCP adapter is
implemented or enabled. No new CI number or canonical registry change.

## Scope
- SQLite durable task receipts, queue, event sequence and artifacts outside repo.
- Exactly one deterministic worker, 8 outstanding tasks, 60-second queue deadline.
- Three synthetic stages, zero spawned children and zero model calls.
- Read-only means no repository access or mutation; only service-owned DB writes.
- Interrupted WORKING tasks fail on restart, rather than silently replaying.
- An execution error fails that task with a generic reason; it is not stranded.
- Pending fixture tasks may resume. Successful receipts survive restart.
- No shell, network fetch, training, application of patches or tool execution.
- All access maps to one configured local owner; not a multi-tenant service.
- Separate ephemeral A2A and console credentials; neither stored in browser storage.
- Loopback HTTP only; do not expose publicly. No CORS or remote binding added.
- Task history has a 1000-task pilot quota; archive through an operator-reviewed
  future maintenance path, not by deleting audit evidence automatically.

## Phase 1 stabilization
- `FixtureApp` composes the console server, disconnect guard, A2A routes and
  worker explicitly. The launcher no longer replaces functions inside
  chat_reliable. One module global remains: chat_console.PANEL, which the
  existing console handler reads per request.
- The worker reports state (running, stopped, stopped_after_errors), last error
  type and consecutive failures. It stops after 5 consecutive infrastructure
  failures instead of dying silently. The dashboard panel shows this status.
- The dashboard-only `Health` method on `/api/delegation` needs the console
  token and same-origin requests. It is not an A2A method and is not on `/a2a`.
- `lock_diagnostics.py` explains a held `companion.lock` (running PID, reused
  PID, absent PID or unreadable). It never deletes or modifies the lock.
  The fixture launcher uses it; the older launchers are unchanged.

## Setup and checks
Use a dedicated virtual environment with existing console requirements plus
`python -m pip install -r local-training/requirements-a2a-fixture.txt`.
Dependencies require network access unless available in an approved local cache.
The direct SDK pin is not a complete transitive/hash lock or supply-chain audit.
Run `python -m unittest discover -s local-training/tests -v`.
The GeneratedTypesTests test MUST run without skips before local acceptance.
Core, HTTP and composition tests use a codec double and do not prove SDK
conformance. The `main()` launcher path (lab config, ReliableChat, real
workspace lock) is not covered by automated tests; verify it by launching.
Also run `local-training/a2a_acceptance.ps1` against a running launcher.
Windows/browser and actual SDK-client interoperability remain separate checks.

After gracefully stopping the old console and releasing companion.lock, launch:
`python -u local-training/a2a_fixture.py --model llama3:latest --port 8767`.
The existing chat uses Llama; the new delegation panel uses ONLY the synthetic
fixture. Click Run synthetic fixture, then Refresh task. Test restart recovery.
A2A discovery: GET /.well-known/agent-card.json. JSON-RPC: POST /a2a with
A2A-Version: 1.0 and the separate A2A token. Dashboard requests use authenticated
same-origin /api/delegation with the console token. Never share either token.

## Known gaps
- README.md says training is CLI-only, but the console can start the trainer
  with an exact plan hash. Reconcile the documentation or the control.
- No CI workflow is confirmed to run these suites.
- Dependencies are not hash-locked.
- CancelTask, ListTasks and streaming are not implemented.

## Next gates
No three-stage Llama delegation until pinned generated-type, authorization,
persistence, deduplication and Windows browser acceptance pass. Then add approved
context bundles and sequential model calls with shared budgets. AX telemetry,
verification and exercises are prerequisites for broader autonomous expansion.
No model promotion or training is authorized by this fixture.
Rollback: stop normally and run chat_workspace.py. Fixture DB is preserved.
