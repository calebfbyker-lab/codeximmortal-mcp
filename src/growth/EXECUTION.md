# Growth worker: optional durable service execution

## Change
The growth daemon can now drain already-admitted commerce jobs before processing
proposal tasks. It calls the EXISTING commerceWorkerFromEnvironment factory and
DurableWorker.runOnce; it does not implement another wallet, charge API, service
provider or financial ledger. The existing authority owns admission, buyer and
delegation checks, reservations, provider validation, settlement and receipts.
A new successful service result returns executed; a proposal remains completed.
Retries return deferred. Stale/already-finalized outcomes are not execution success.
When commerce is idle, the worker continues its existing proposal queue.

Files: execution.ts (typed dispatcher and opt-in selection), worker.ts (dispatch
integration), worker-main.ts (real factory composition and resource shutdown),
execution.test.ts (18 authored Vitest cases). No Python, catalog, payment terms,
pricing, database schema, release guard or deployment configuration is changed.

## Enablement boundary
Default behavior is unchanged: GROWTH_EXECUTION unset or off creates no commerce
worker. on composes it; every other value is rejected. The existing factory still
requires AGENT_COMMERCE_WORKER_ENABLED=true, the reviewed authority acknowledgement
AGENT_COMMERCE_AUTHORITY_CONTRACT=postgres-commerce-v1-reviewed, and a configured
AGENT_COMMERCE_DATABASE_URL. Never set an acknowledgement as a substitute for review.
The growth process independently requires DATABASE_URL and GROWTH_WORKER=on.
Use existing secret configuration, not credentials in prompts or repository files.

Growth policy must contain exactly one row with paused=false before a commerce
dispatch is scheduled. Query failure blocks dispatch. Pausing is a scheduling
check, not atomic cancellation of work already started; shutdown waits for the
current step, subject to the existing provider deadline. The commerce authority
continues to enforce its own per-job grants and leases. Operators must approve
activation only after the real database/provider/recovery release checks pass.

## Actual execution scope
The existing composition supplies pricing_snapshot capture with buyer-owned
sources and hardened fetch, and pricing_compare using owned snapshot pairs.
document_extract has no production provider in this build and remains disabled.
No model may submit a shell command or arbitrary handler. No new purchase,
customer message, refund, price publication, automatic top-up or deployment action
is enabled. Fulfillment can consume an existing admitted reservation through the
existing accounting path; this is not permission to initiate new customer charges.
This patch does not create demand, connect the Python dashboard, train models,
implement model-selected goals or prove profit. It connects real fulfillment to
the existing growth daemon rather than relabeling briefing generation as commerce.

Lease fencing protects settlement, not exactly-once provider side effects.
Retry and duplicate-provider behavior remain properties of the existing providers.
Prefer one configured worker deployment; concurrent workers retain the existing
PostgreSQL lease/settlement controls. Sustained commerce traffic takes priority
and can delay proposal work. Provider and infrastructure costs still need separate
verified reconciliation before profit-based expansion or authority promotion.

## Verification and acceptance
Preparation: 17 dependency-free runtime assertions passed on type-erased copies
under Node 20, with a mocked commerce executor. This is NOT a TypeScript build,
Vitest pass, production-provider test or the repository-required Node 22 validation.
The 18 new Vitest cases are authored but have not been run in preparation.
The previously observed 107 Python passes are unchanged evidence, not TS coverage.

On the repository-supported Node version, build and run:

    npm run build
    npm test -- src/growth/execution.test.ts src/growth/worker.test.ts src/agent-commerce/commerce-worker.test.ts

Before activation also run the full Node suite and the existing real PostgreSQL
commerce-worker/durable-worker/growth integration suites with their documented
fixtures. A skipped database suite is NOT a database pass. Acceptance requires an
authorized admitted job reaching its actual provider, result, settlement and
receipt, plus duplicate, isolation, retry, pause and shutdown checks. No live
configuration or deployment was verified or activated while preparing this patch.
