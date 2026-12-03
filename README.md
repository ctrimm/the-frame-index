# The Frame Index

The public frontend for **The Frame Index** (theframeindex.com) — an independent
directory and data publication for the Framer Marketplace, styled as a
Wirecutter-style buyer's guide: ranked picks with the census data behind every
recommendation, price reports, and a listing-audit service for sellers.

Rankings are never sold. Every number on the site is computed at build time
from a full census of the marketplace.

## Where the data comes from

This repo contains **no crawler and no dataset**. All data lives in the
companion private repo, **[ctrimm/framer-marketplace-data](https://github.com/ctrimm/framer-marketplace-data)**,
which recounts the entire Framer Marketplace every Monday (32,452+ listings:
price, category, creator, description, images).

`build.py` pulls the latest snapshot from that repo in one of two ways:

```bash
# Local checkout of the dataset repo (default)
python3 build.py --source local --dataset ~/workspace/framer-marketplace-data

# Straight from GitHub (authenticated; used for Atlas-side rebuilds)
python3 build.py --source github --date 2026-12-01
```

## What the build produces

A fully static site in `docs/` (stdlib-only Python, no dependencies):

- `/` — homepage: this week's picks, category table, guide links
- `/guides/best-framer-templates-for-<category>/` — ranked buying guides
  (SaaS, Agency, Portfolio, Services, AI, Architecture), five picks each,
  chosen by a price-ladder + completeness rule and argued from census stats
- `/templates/<slug>/` — a census-context page for every pick: price position
  vs. its category, creator stats, and alternatives
- `/reports/state-of-the-marketplace-december-2026/` — the flagship census report
- `/audit/` — the $149 Listing Audit offer for marketplace sellers
- `sitemap.xml`, `robots.txt`, `404.html`

Fonts are self-hosted (`assets/fonts/`); listing images hotlink the
marketplace's own CDN URLs from the dataset. Every Framer CTA routes through
the referral link configured as `REFERRAL` at the top of `build.py`.

## Deploying

`docs/` is GitHub Pages-ready: enable Pages on the `main` branch with the
`/docs` folder, then point the custom domain `theframeindex.com` at it.
Any other static host works equally well — publish the `docs/` directory.

## Rebuilding after each weekly census

1. The dataset repo's Monday job commits the new snapshot.
2. Run `build.py` (either source), commit the regenerated `docs/`, push.
3. The site footer and report pages always cite the census they were built from.

## Independence

The Frame Index is an independent publication and is not affiliated with
Framer. Some outbound links are affiliate links (disclosed on every page);
they never influence rankings.
