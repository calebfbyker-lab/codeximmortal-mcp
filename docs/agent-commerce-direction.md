# Agent commerce direction — v1 (2026-12-25)

## Purpose

One page that guides what gets built next: sellable services that AI agents can
discover, pay for, and verify. Owner direction for this cycle: at least three
agent services, aiming above and beyond, not below the market.

## Where things stand (verified)

- The eleven storefront module offers ($49-$449) are human-checkout product
  pages. Agents cannot buy them autonomously, and the catalog declares payment
  mode `test` with live payouts disabled.
- Web-to-JSON ($10 / 50 extractions) is human-authorized hosted checkout on
  Base44. It is not connected to the Render/MCP runtime.
- The standalone commerce engine (quotes, wallets, delegations, jobs, funding)
  is written and unit-tested in `src/agent-commerce/`, but:
  - No PostgreSQL database is attached to the live service.
  - No Stripe or token-introspection settings are configured.
  - The job worker is not deployed.
  - The prices table is empty and every service is marked planned/UNCERTIFIED.
  - Integration tests requiring PostgreSQL have no recorded passing run.
  - Publication is deliberately blocked (`assertPublicationAllowed` throws).
- RevenueOS has working lead-scoring, qualification, and signal-hunter fetchers
  (SAM.gov and SEC sources) that are not exposed as purchasable services.
- Market check (Dec 2026): agents pay roughly $0.001-$0.002 per page read,
  $0.004-$0.008 per search, ~$0.005 per SEC/company lookup. Raw fetching is a
  commodity; structured, evidence-backed results are the differentiator.

## The nine proposed services

This expands the approved three-service standalone scope (pricing_snapshot,
pricing_compare, document_extract) and requires owner approval before any
publication. Nothing here overrides REPOSITORY_RULES.md until approved.

| # | Service | What the agent gets | Starting price (proposal) | Wave |
|---|---------|----------------------|---------------------------|------|
| 1 | `pricing_snapshot` | Pricing page to structured plans with evidence hash | $0.05 per capture | 1 |
| 2 | `pricing_compare` | Diff between two owned snapshots | $0.02 per comparison | 1 |
| 3 | `attestation_verify` | Verify an attestation by ID or hash (already built) | free-$0.001 | 1 |
| 4 | `mcp_listing_audit` | Audit an agent card / server.json / manifest for drift | $2 per audit | 1 |
| 5 | `rfp_signals` | Federal contract notices matching keywords | $0.10 per query | 2 |
| 6 | `funding_signals` | Companies with fresh capital-raise filings | $0.05 per query | 2 |
| 7 | `document_extract` | Named fields from a document with page/evidence refs | $0.25 per document | 2 |
| 8 | `pricing_watch` | Monitor a page, report changes | $5 per page-month | 3 |
| 9 | `intent_score` | Company-level buying-intent score with reason codes | $0.02 per score | 3 |

All prices are untested proposals for market discovery, not approved catalog
terms. Customer zero for `mcp_listing_audit` is our own listing: the drift
between mcp-manifest.json and server.json was found by hand and is unfixed.

## Why this can win

Every result carries an evidence hash and a receipt. Competing per-call APIs
return data without provenance. Agents spending a delegated budget need to
prove what they bought; verifiable output is the moat, governance is already
in the architecture.

## Build order

1. Platform once: PostgreSQL database, payment settings, token
   introspection, deployed job worker, prices table, publication gate.
2. Wave 1 (mostly built or self-contained): services 1-4.
3. Wave 2 (parsers and feeds): services 5-7.
4. Wave 3 (stateful/monitoring): services 8-9.
5. Distribution after Wave 1 is live: Agent Card with all skills, MCP
   Registry listing, tool-router listings (Monid/Locus/Delegate class),
   x402 evaluation for signup-free payment.

## Relationship to prior blueprints

This document complements, and does not replace, the CodexImmortal
External-Agent Commerce Dashboard Evolution Blueprint (v0.1, 2026-11-15).
That blueprint's commercial lifecycle, attribution contract, financial
reporting rules, and delivery Phases A-E remain the governing engineering
plan. What this document adds is the service portfolio direction: which
sellable services to build, in what order, at what proposed prices, and
why nine rather than three. Where the two documents overlap on process,
the v0.1 blueprint wins; where they overlap on scope, this document is
the owner proposal pending approval.

## Provenance

- docs/buyer-guide.md and catalog.json v1.2.5: verified storefront and
  Web-to-JSON state as of 2026-12-25.
- src/agent-commerce/ inventory and live service settings inspection,
  2026-12-25: engine built, undeployed, no database or payment settings.
- Market price observations for per-call agent services, Dec 2026.
- RevenueOS PR #73 signal fetchers and lead scorer: verified working in
  the RevenueOS repository.

## Guardrails that do not change

- No live money movement, real charges, or payout enablement without
  separate owner approval.
- Human authorization stays in front of buyer wallets and publication.
- Personal data is not sold; intent scoring stays at company level.
- Catalog.json terms are not amended by this document.

## Decisions needed from the owner

1. Approve expanding standalone scope beyond the three services.
2. Approve Wave 1 as the next increment.
3. Pick the third Wave 1 service if document_extract slips: the RevenueOS
   lead/intent scorer behind a gateway is the fallback.
4. Confirm whether to pursue prepaid-wallet first or x402 first.
