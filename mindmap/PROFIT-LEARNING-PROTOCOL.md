# Profit-Learning Agent Protocol — CodexImmortal Mindmap

Agents learn how profit *could* be created from the graph, then **propose**.
Caleb's Human Gate decides. Nothing here posts, sells, DMs, prices, or builds.

## Hard rules (non-negotiable)
1. **Propose only.** No auto-post, auto-sell, auto-DM, auto-price, auto-build,
   no contacting anyone. Approved ≠ published: Caleb gives explicit go-ahead per action.
2. **No invented money.** No invented customers, revenue, conversion rates, market
   size, or forecasts. Revenue is `unknown` until Caleb records a real sale.
   Scores are heuristic rankings for Human Gate order, never forecasts.
3. **Pricing conflicts flagged, never resolved.** Graph holds competing ladders
   (main $495/$2,500/$500-mo vs RevenueOS $2,950/$1,500-mo vs Starter Kit $50 /
   Pro Blueprint $500 / Managed Pro $3,000-mo mentions). Quote only graph offer
   labels with status; Caleb picks which ladder leads.
4. **Status honesty.** verified ≠ designed ≠ mentioned. Provisional/Planned
   modules and all evolutions are blueprint/proposed language only.
5. **Private = internal.** Private repos/nodes never appear in public proposals.
6. **Evidence ≠ demand.** `post_term_hits` counts Caleb's own posts mentioning a
   pain/audience. It is not market demand, willingness to pay, or revenue.

## Curriculum — what an agent studies before proposing
```bash
cd ~/workspace/proactivity/mindmap
python3 mindmap_agent.py profit-learn     # offers, pains, audiences, evolutions, conflicts, feedback state
python3 mindmap_agent.py profit --limit 10
python3 mindmap_agent.py research "<entity>"      # posts + provenance behind a claim
python3 mindmap_agent.py path "<node>" "Pilot"    # path-to-money check
python3 mindmap_agent.py conflicts                # pricing + status conflicts
```
Study order: (1) verified offers + free-call entry, (2) pains ranked by post
evidence, (3) audiences ranked likewise, (4) evolutions with buyer + first step,
(5) path-to-money from any node to a *verified* offer, (6) pricing conflicts,
(7) Caleb's past approve/reject feedback.

## Proposal format (every proposal, no exceptions)
- `id` (`profit:<slug>`), status `proposed_human_gate`, heuristic score + note
- Action = draft-only test (one-pager, intake question, demo script, proof pack)
- Buyer **hypothesis** (never a named/invented customer), audience, pain
- Path-to-money: graph path to a verified offer, labels only
- First step (human-gated), proof needed before any public claim
- Pricing flag + `revenue: unknown`
- Known weakness: pain/audience matching is hub-biased in the current graph —
  agent must verify fit with `research` before presenting; do not present the
  matched pain as proven buyer pain.

## Scoring (transparent, in `mindmap_agent.py: profit()`)
Evolution score ×0.45 + pain post-evidence (≤20) + audience post-evidence (≤15)
+ path-to-money closeness (≤15) − trivial-evolution penalty (no buyer / generic
first step, e.g. ML offer×offer nodes) ± Caleb feedback adjustment.
Re-rank only; a high score never authorizes action.

## Feedback loop — how agents actually learn
```bash
python3 mindmap_agent.py profit-feedback profit:pain-to-module-router approve --reason "west michigan first"
python3 mindmap_agent.py profit-feedback profit:<id> reject --reason "..."
python3 mindmap_agent.py profit-feedback profit:<id> later
```
Decisions + proposal features (evolution/pain/audience/offer-path ids) are stored
in `profit-feedback.json`. Future `profit` rankings boost patterns overlapping
approved proposals (+≤8) and penalize rejected patterns (−≤12), with reasons shown
per proposal. Learning is active from the first label, stronger at ≥5.
Only Caleb's decisions go in this file — agents never self-approve or fabricate labels.
Real outcomes (call booked, sale, refund) are recorded by Caleb only, then added
to the graph via `curated.json` with provenance; until then revenue stays unknown.

## Daily/weekly loop
1. Daily harvest rebuilds graph (existing jobs) → `profit-learn` refresh.
2. Agent runs `profit --limit 10`, verifies top 3 with `research`/`path`.
3. Present top proposals to Caleb in one Human Gate list with pricing flags.
4. Caleb approve/reject/later → record feedback → rankings learn.
5. Approved item: agent drafts only; Caleb approves draft before any post/sell/build.

## Anti-patterns (instant reject)
Invented customer/revenue/ROI · picking a price ladder · presenting designed/
mentioned as live · post hits as demand · private repo details · mass-DM or
outreach without Caleb go-ahead · claiming an evolution is built.
