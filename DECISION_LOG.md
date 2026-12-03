# Decision Log — The Frame Index frontend

**D1 — Direction B, "Wirecutter Editorial" (2026-12-02, Cory).** Three
directions were mocked up twice (Studio pipeline, then Atlas-built directory
redesigns). Cory picked the Wirecutter-style editorial direction: serif
display type, numbered picks, "Why we picked it / The data" per pick,
rankings argued from census numbers. Trust and purchase intent are the
design goals; every buy-path CTA routes through the Framer referral link
(framer.link/ignitebright) to maximize referral revenue within the
program's rules (no paid ads, no brand-term bidding).

**D2 — Static generator, data lives in the dataset repo (2026-12-02, Cory).**
The frontend is a stdlib-Python static site generator. It holds no data:
`build.py` reads the latest snapshot from ctrimm/framer-marketplace-data
(local checkout or GitHub API). Generated output is committed to `docs/`
so the repo is deployable as-is via GitHub Pages. The dataset repo stays
private — it is the moat; this repo publishes only what the pages show.

**D3 — Picks are rule-based, copy is computed (2026-12-02).** Per category,
picks follow a price ladder (premium / runner-up / value / budget / best
free), ranked inside each band by a completeness score (description depth +
gallery). All editorial copy is generated from computed census statistics
(price vs. category median, percentile, band counts, creator listing
counts) — no invented claims, no fake ratings. When crawler v2 adds public
like counts to the dataset, the ranking rule gets a real popularity signal.

**D4 — Self-hosted fonts, hotlinked listing images (2026-12-02).**
Newsreader + Inter are served from the repo (no Google Fonts dependency).
Listing covers use the marketplace CDN URLs stored in the dataset —
always current, zero asset bloat.
