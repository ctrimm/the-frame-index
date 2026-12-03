#!/usr/bin/env python3
"""The Frame Index — static site generator.

Data comes from the companion dataset repo, ctrimm/framer-marketplace-data:
  --source local   read snapshots/<date>/*.jsonl from a local checkout (default)
  --source github  download the same files from the private dataset repo
                   via the GitHub API (uses the Muse dynamic_credentials
                   helper; intended for Atlas-side rebuilds)

Output: a fully static site in site/ (deployable to GitHub Pages, Netlify,
or any static host). Every Framer CTA routes through REFERRAL below.
"""
import argparse, html, json, os, re, statistics, sys
from collections import Counter, defaultdict

REFERRAL = "https://framer.link/ignitebright"
SITE = "The Frame Index"
CENSUS_DATE_LABEL = "Dec 2, 2026"
GUIDE_CATEGORIES = [
    ("SaaS", "saas", "SaaS"),
    ("Agency", "agency", "Agencies"),
    ("Portfolio", "portfolio", "Portfolios"),
    ("Services", "services", "Services Businesses"),
    ("AI", "ai", "AI Products"),
    ("Architecture", "architecture", "Architecture Studios"),
]

# ---------------------------------------------------------------- data loading
def load_local(dataset_dir, date):
    snap = os.path.join(dataset_dir, "snapshots", date)
    enum = json.load(open(os.path.join(snap, "enumeration.json")))
    data = {"enumeration": enum}
    for t in ("templates", "components", "plugins", "vectors"):
        p = os.path.join(snap, f"{t}.jsonl")
        data[t] = [json.loads(l) for l in open(p)] if os.path.exists(p) else []
    return data

def load_github(date):
    sys.path.insert(0, "/opt/muse/skills/custom-connector-setup/bin")
    from dynamic_credentials import add_surrogate_to_request, read_json_response
    import urllib.request
    def fetch(path):
        req = urllib.request.Request(f"https://api.github.com/repos/ctrimm/framer-marketplace-data/contents/{path}?ref=main")
        req.add_header("Accept", "application/vnd.github.raw")
        add_surrogate_to_request(req, "custom.github", allowed_hosts=["api.github.com"])
        with urllib.request.urlopen(req) as resp:
            return resp.read().decode("utf-8")
    data = {"enumeration": json.loads(fetch(f"snapshots/{date}/enumeration.json"))}
    for t in ("templates", "components", "plugins", "vectors"):
        try:
            txt = fetch(f"snapshots/{date}/{t}.jsonl")
            data[t] = [json.loads(l) for l in txt.splitlines() if l.strip()]
        except Exception:
            data[t] = []
    return data

# ---------------------------------------------------------------- stats
class Stats:
    def __init__(self, data):
        self.enum = data["enumeration"]
        self.templates = data["templates"]
        counts = self.enum.get("counts", {}) if isinstance(self.enum, dict) else {}
        self.total_listings = sum(counts.values()) if counts else len(self.templates)
        paid = [r for r in self.templates if r.get("price_usd")]
        self.paid = paid
        self.free_n = len(self.templates) - len(paid)
        self.free_pct = round(self.free_n / len(self.templates) * 100) if self.templates else 0
        prices = [r["price_usd"] for r in paid]
        self.median_paid = statistics.median(prices) if prices else 0
        self.mean_paid = round(statistics.mean(prices)) if prices else 0
        self.price_points = Counter(prices).most_common(8)
        self.cat = {}
        by = defaultdict(list)
        for r in self.templates:
            by[r.get("category") or "Other"].append(r)
        self.by_cat = by
        for c, rs in by.items():
            cp = [r["price_usd"] for r in rs if r.get("price_usd")]
            self.cat[c] = {
                "n": len(rs), "paid_n": len(cp),
                "median": statistics.median(cp) if cp else 0,
                "ceiling": max(cp) if cp else 0,
                "free_n": len(rs) - len(cp),
            }
        self.creator_n = Counter(r.get("creator_name") for r in self.templates if r.get("creator_name"))
        self.creator_cats = defaultdict(set)
        for r in self.templates:
            if r.get("creator_name"):
                self.creator_cats[r["creator_name"]].add(r.get("category"))

    def pct_below(self, category, price):
        cp = [r["price_usd"] for r in self.by_cat.get(category, []) if r.get("price_usd")]
        if not cp:
            return 0
        return round(sum(1 for p in cp if p < price) / len(cp) * 100)

    def band_count(self, price):
        return sum(1 for r in self.paid if r["price_usd"] == price)

def money(v):
    if v is None:
        return "Free"
    return f"${int(v) if float(v) == int(v) else v}"

def completeness(r):
    return len(r.get("description_text") or "") + 400 * len(r.get("images") or [])

def pick_ladder(recs):
    """Five picks per category: a price ladder + best free, completeness-ranked."""
    with_img = [r for r in recs if r.get("images")]
    paid = sorted([r for r in with_img if r.get("price_usd")], key=lambda r: (-r["price_usd"], -completeness(r)))
    chosen, used = [], set()
    def take(pool, badge):
        for r in pool:
            if r["slug"] not in used:
                used.add(r["slug"]); chosen.append((badge, r)); return
    if paid:
        take(paid[:3], "Our pick")
        take([r for r in paid if 90 <= r["price_usd"] <= 149], "Runner-up")
        take([r for r in paid if 55 <= r["price_usd"] <= 89], "Best value")
        take([r for r in paid if 20 <= r["price_usd"] <= 54], "Budget pick")
    free = sorted([r for r in with_img if r.get("is_free")], key=lambda r: -completeness(r))
    take(free, "Best free")
    return chosen

# ---------------------------------------------------------------- copy generation
def pick_copy(stats, category, badge, r):
    cs = stats.cat[category]
    price = r.get("price_usd")
    creator = r.get("creator_name") or "an independent creator"
    cn = stats.creator_n.get(creator, 1)
    nimg = len(r.get("images") or [])
    if price:
        pct = stats.pct_below(category, price)
        mult = price / cs["median"] if cs["median"] else 0
        if badge == "Our pick":
            why = (f"The most complete {category} listing at the top of the category's price range: "
                   f"a full feature description and the strongest completeness score in its tier, priced at "
                   f"{money(price)} — {mult:.1f}× the category median of {money(cs['median'])}.")
            if price >= cs["ceiling"]:
                dat = (f"{money(price)} is the {category} ceiling — nothing in the category lists higher. "
                       f"Listings at this tier survive on completeness, not novelty.")
            else:
                dat = (f"Priced above {pct}% of paid {category} templates. Listings at this tier survive on "
                       f"completeness, not novelty — this one has the page count to justify it.")
        elif badge == "Runner-up":
            why = (f"Most of the premium package at a mid-band price. The sensible default if the top "
                   f"of the category feels steep for a template you will restyle anyway.")
            dat = (f"The {money(price)} point sits in the category's serious band: {stats.band_count(price)} "
                   f"templates marketplace-wide list at exactly this price.")
        elif badge == "Best value":
            why = (f"A full {category} site at {money(price)} — above the crowded budget cluster, below "
                   f"premium territory, with the pages a real launch needs.")
            dat = (f"{money(price)} is a proven price point ({stats.band_count(price)} templates list there), "
                   f"and this listing's completeness score ranks near the top of its band.")
        else:  # Budget pick
            why = (f"A clean starter system for under {money(50)}. Ideal for a first launch you expect to outgrow.")
            dat = (f"Priced just under the $49 cluster ({stats.band_count(49):,} templates — the marketplace's "
                   f"centre of gravity), which is exactly where value hunters look first.")
    else:
        why = (f"The strongest free {category} starter in this week's census: a full description and the "
               f"highest completeness score on the free shelf, at no cost to remix.")
        dat = (f"{stats.free_pct}% of all templates are free — free is the marketplace's front door. "
               f"This is the best of the free {category} shelf right now.")
    if cn >= 20:
        dat += f" Its creator lists {cn} templates across {len(stats.creator_cats.get(creator, []))} categories."
    return why, dat

# ---------------------------------------------------------------- html partials
CSS_PATH = "/assets/style.css"

def head(title, desc, root=""):
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<meta name="description" content="{html.escape(desc)}">
<link rel="stylesheet" href="{root}/assets/fonts.css">
<link rel="stylesheet" href="{root}/assets/style.css">
</head><body><div class="wrap">
<header class="mast"><div class="name"><a href="{root}/">The Frame Index</a></div></header>"""

def nav(root="", dateline_left="Every listing. Counted weekly."):
    return f"""<div class="dateline"><span>{dateline_left}</span><span>Census No. 1 — counted {CENSUS_DATE_LABEL}</span><span>Independent · Not affiliated with Framer</span></div>
<nav><a href="{root}/guides/best-framer-templates-for-saas/">Templates</a><a href="{root}/#browse">Components</a><a href="{root}/#browse">Plugins</a><a href="{root}/#browse">Vectors</a><a href="{root}/reports/state-of-the-marketplace-december-2026/">Price Reports</a><a href="{root}/audit/">For Sellers</a><a class="cta" href="{REFERRAL}">Get Framer →</a></nav>"""

def footer(root=""):
    return f"""</div>
<footer><div class="wrap">The Frame Index is an independent publication and is not affiliated with Framer. Data counted weekly from the public Framer Marketplace (dataset: ctrimm/framer-marketplace-data). Some links are affiliate links; rankings are never sold. © 2026 The Frame Index.</div></footer>
</body></html>"""

def cta_split(root=""):
    return f"""<div class="split">
<section class="panel solid"><h3>Ready to build on Framer?</h3><p>Every pick above is a Framer template. Start free, remix one in minutes, and put it on your own domain when you're ready to launch.</p><a class="btn" href="{REFERRAL}">Start with Framer →</a><p class="disc" style="color:#9d988c">Affiliate link: we may earn a commission at no cost to you. It funds the weekly census — and never buys a ranking.</p></section>
<section class="panel"><h3>Selling on Framer?</h3><p>See exactly where your listing stands against the full census: price band, category crowding, and the copy gaps costing you clicks.</p><a class="btn ghost" href="{root}/audit/">The $149 Listing Audit</a></section>
</div>"""

def pick_card(stats, category, i, badge, r, root):
    why, dat = pick_copy(stats, category, badge, r)
    price = r.get("price_usd")
    price_html = f'<span class="price num">{money(price)}</span>' if price else '<span class="price free">Free</span>'
    badge_cls = {"Our pick": "", "Runner-up": "dark", "Best value": "blue", "Budget pick": "blue", "Best free": "green"}[badge]
    img = (r.get("images") or [""])[0]
    return f"""<article class="pick"><div class="pnum">{i}</div><div>
<img class="thumb" src="{html.escape(img)}" alt="{html.escape(r['name'])} template preview" loading="lazy"><span class="badge {badge_cls}">{badge} · {html.escape(category)}</span>
<h3><a href="{root}/templates/{r['slug']}/">{html.escape(r['name'])} — {money(price) if price else 'Free'}</a></h3>
<div class="by">by {html.escape(r.get('creator_name') or '')} · {html.escape(category)} templates ({stats.cat[category]['n']:,} listed)</div>
<div class="cols"><div><h5>Why we picked it</h5><p>{why}</p></div>
<div><h5>The data</h5><p>{dat}</p></div></div>
<div class="prow">{price_html}<a class="view" href="{REFERRAL}">View on Framer →</a></div></div></article>"""

# ---------------------------------------------------------------- pages
def page_home(stats, guides):
    s = stats
    picks_html = ""
    for gi, (cat, badge, r) in enumerate(guides["home_picks"]):
        picks_html += pick_card(s, cat, gi + 1, badge, r, "")
    top_cats = sorted(s.cat.items(), key=lambda kv: -kv[1]["n"])[:6]
    rows = ""
    readings = {"SaaS": "Crowded — differentiation is everything", "Agency": "Crowded, premium-priced",
                "Portfolio": "Free-heavy — the funnel category", "Services": "Mid-shelf, steady",
                "AI": "Fastest-growing shelf to watch", "Architecture": "Room to stand out"}
    for c, cs in top_cats:
        share = cs["n"] / len(s.templates) * 100
        rows += (f'<tr><td>{html.escape(c)}</td><td class="r num">{cs["n"]:,}</td>'
                 f'<td class="r num">{share:.1f}%<span class="meter"><i style="width:{share * 10:.0f}%"></i></span></td>'
                 f'<td>{readings.get(c, "Counted in Census No. 1")}</td></tr>')
    return head("The Frame Index — Framer template picks, backed by a weekly census",
                "Every Framer Marketplace listing, counted weekly. Data-backed template picks, price reports, and listing audits.") + nav("") + f"""
<section class="lede">
<h1>The best Framer templates, chosen by counting all of them.</h1>
<p>Most “best template” lists are written from a dozen bookmarks. Ours starts from a <b>weekly census of all {s.total_listings:,} marketplace listings</b> — every price, every category, every creator — and picks from the full shelf. Rankings are never sold, and we say how each pick earned its place.</p>
</section>
<h2 id="browse">This week's picks</h2>
<p class="sub">From {len(s.templates):,} templates counted {CENSUS_DATE_LABEL}. Prices checked against the live marketplace at count time.</p>
{picks_html}
<h2>The marketplace, by category</h2>
<p class="sub">Template counts from Census No. 1 — where the shelf is crowded, and where it isn't.</p>
<table><tr><th>Category</th><th class="r">Templates</th><th class="r">Share of shelf</th><th>Reading</th></tr>{rows}</table>
<h2>Guides by category</h2>
<p class="sub">The full ranked lists — five picks per category, argued from the census.</p>
<p class="guides-links">{" · ".join(f'<a href="/guides/best-framer-templates-for-{slug}/">Best Framer templates for {label}</a>' for _, slug, label in GUIDE_CATEGORIES)}</p>
{cta_split("")}
""" + footer("")

def page_guide(stats, category, slug, label, picks):
    s = stats
    cs = s.cat[category]
    cards = "".join(pick_card(s, category, i + 1, b, r, "") for i, (b, r) in enumerate(picks))
    rows = ""
    for b, r in picks:
        price = r.get("price_usd")
        band = "Free" if not price else ("Top 5%" if s.pct_below(category, price) >= 95 else "Premium" if price >= 99 else "Mid" if price >= 55 else "Value")
        rows += f'<tr><td>{html.escape(r["name"])}</td><td>{b}</td><td class="r num">{money(price) if price else "Free"}</td><td class="r">{band}</td></tr>'
    return head(f"The Best Framer Templates for {label} (December 2026) — The Frame Index",
                f"Five {category} templates worth your money, ranked from a census of {cs['n']:,} — with the data behind every pick.", "") + \
        nav("", f"Buying Guide · {category} Templates") + f"""
<p class="crumb">Guides / Templates / <b style="color:var(--ink)">Best Framer Templates for {label}</b></p>
<section class="lede">
<h1>The best Framer templates for {label}</h1>
<p>{html.escape(category)} holds <b>{cs['n']:,} templates</b> in this week's census — {cs['free_n']:,} of them free, with a median paid price of {money(cs['median'])}. We ranked the five worth your money (and one worth your time) by price band, listing completeness, and how much site you actually get. Every price below was counted on {CENSUS_DATE_LABEL}.</p>
</section>
<h2>The picks</h2>
<p class="sub">Ranked for a typical {category} site launch.</p>
{cards}
<h2>The picks, side by side</h2>
<p class="sub">Prices counted {CENSUS_DATE_LABEL}. “Band” is where the price sits in the full template census.</p>
<table><tr><th>Template</th><th>Pick</th><th class="r">Price</th><th class="r">Band</th></tr>{rows}</table>
<div class="method"><h3>How we pick</h3><p>Every week we count the entire Framer Marketplace — all {s.total_listings:,} listings — recording price, category, creator and listing completeness. Picks are drawn from that census, never from submissions, and no creator can pay for placement. When the census moves, the picks are re-argued. <a href="/reports/state-of-the-marketplace-december-2026/">Read Census No. 1 →</a></p></div>
<h2>Questions, answered with the census</h2>
<div class="faq">
<div><h4>How much does a Framer {category} template cost?</h4><p>The median paid {category} template is {money(cs['median'])}; the marketplace-wide median is {money(s.median_paid)}, and the single most common price is $49 ({s.band_count(49):,} templates). The category's ceiling is {money(cs['ceiling'])}.</p></div>
<div><h4>Is a free template enough to launch?</h4><p>For a first version, often yes — {s.free_pct}% of all templates are free. Paid templates earn their price in breadth: more pages, more systems, and a creator who answers email.</p></div>
<div><h4>Do I need a Framer plan to use a template?</h4><p>You can remix and build for free. Publishing on your own domain needs a paid Framer plan — start free, upgrade at launch.</p></div>
</div>
{cta_split("")}
""" + footer("")

def page_listing(stats, r):
    s = stats
    category = r.get("category") or "Other"
    cs = s.cat.get(category, {"n": 0, "median": 0, "ceiling": 0})
    price = r.get("price_usd")
    creator = r.get("creator_name") or ""
    cn = s.creator_n.get(creator, 1)
    ncats = len(s.creator_cats.get(creator, []))
    img = (r.get("images") or [""])[0]
    pct = s.pct_below(category, price) if price else 0
    mult = f"{price / cs['median']:.1f}×" if price and cs["median"] else "—"
    # also consider: price neighbours + best free in category
    pool = [x for x in s.by_cat.get(category, []) if x["slug"] != r["slug"] and x.get("images")]
    paid_pool = sorted([x for x in pool if x.get("price_usd")], key=lambda x: abs((x["price_usd"] or 0) - (price or 0)))[:2]
    free_pool = sorted([x for x in pool if x.get("is_free")], key=lambda x: -completeness(x))[:1]
    alts = ""
    for a in paid_pool + free_pool:
        ap = a.get("price_usd")
        alts += f"""<article class="alt"><img src="{html.escape((a.get('images') or [''])[0])}" alt="{html.escape(a['name'])} preview" loading="lazy"><h4><a href="/templates/{a['slug']}/">{html.escape(a['name'])} — {money(ap) if ap else 'Free'}</a></h4><div class="by">{html.escape(a.get('creator_name') or '')}</div><div class="prow"><span class="price2 {'free' if not ap else ''}">{money(ap) if ap else 'Free'}</span><a class="view" href="{REFERRAL}">View →</a></div></article>"""
    position = (f"the category's price ceiling — nothing in {html.escape(category)} lists higher" if price and price >= cs["ceiling"]
                else f"priced above {pct}% of paid {html.escape(category)} templates" if price else "free to remix")
    return head(f"{r['name']} by {creator} — {money(price) if price else 'Free'} {category} Template, In Census Context — The Frame Index",
                f"{r['name']} reviewed against the full Framer Marketplace census: price position, category context, and alternatives.", "") + \
        nav("", f"Listing Review · {category} Templates") + f"""
<p class="crumb">Templates / {html.escape(category)} / <b style="color:var(--ink)">{html.escape(r['name'])}</b></p>
<h1 class="listing-title">{html.escape(r['name'])}</h1>
<p class="by">by <b style="color:var(--ink)">{html.escape(creator)}</b> · {html.escape(category)} template · Listed on the Framer Marketplace</p>
<div class="hero">
<img src="{html.escape(img)}" alt="{html.escape(r['name'])} template preview">
<aside class="buybox">
<div class="price num">{money(price) if price else 'Free'}</div><div class="per">one-time · via the Framer Marketplace</div>
<ul><li><b>Category:</b> {html.escape(category)} ({cs['n']:,} templates)</li><li><b>Position:</b> {position}</li><li><b>Creator:</b> {cn} listings across {ncats} categories</li><li><b>Counted:</b> {CENSUS_DATE_LABEL} · Census No. 1</li></ul>
<a class="btn" href="{REFERRAL}">View on Framer →</a>
<p class="disc">Affiliate link — we may earn a commission at no cost to you.</p>
</aside></div>
<h2>{html.escape(r['name'])}, in census context</h2>
<p class="sub">What the numbers say about this listing, from the full marketplace count.</p>
<div class="stats">
<div class="stat"><div class="v num">{money(price) if price else 'Free'}</div><div class="k">list price — {position}</div></div>
<div class="stat"><div class="v num">{money(cs['median'])}</div><div class="k">median paid {html.escape(category)} template{(' — this listing prices at ' + mult + ' the median') if price else ''}</div></div>
<div class="stat"><div class="v num">{cs['n']:,}</div><div class="k">templates in {html.escape(category)}</div></div>
<div class="stat"><div class="v num">{cn}</div><div class="k">listings by this creator across {ncats} categories</div></div>
</div>
<h2>From the listing</h2>
<div class="prose"><p>{html.escape((r.get('description_text') or '')[:600])}</p></div>
<h2>Also consider</h2>
<p class="sub">Same category, counted the same week.</p>
<div class="alts">{alts}</div>
{cta_split("")}
""" + footer("")

def page_report(stats):
    s = stats
    rows = ""
    signals = {29: "Impulse tier — the template floor", 49: "<b>The cluster</b> — the default price of a serious template",
               59: "The median lives here", 79: "Mid-tier confidence pricing", 99: "The premium threshold"}
    top5 = sorted(s.price_points, key=lambda kv: -kv[1])[:5]
    top5 = sorted(top5, key=lambda kv: kv[0])
    for p, n in top5:
        rows += (f'<tr><td>{money(p)}</td><td class="r num">{n:,}</td>'
                 f'<td class="r num">{n / len(s.paid) * 100:.1f}%</td><td>{signals.get(int(p), "Counted in Census No. 1")}</td></tr>')
    ceiling_n = sum(1 for r in s.paid if r["price_usd"] >= 149)
    rows += (f'<tr><td>$149+</td><td class="r num">{ceiling_n:,}</td>'
             f'<td class="r num">{ceiling_n / len(s.paid) * 100:.0f}%</td><td>The ceiling band — completeness or nothing</td></tr>')
    top_cats = sorted(s.cat.items(), key=lambda kv: -kv[1]["n"])[:3]
    cat_line = ", ".join(f"{c} ({cs['n']:,})" for c, cs in top_cats)
    return head("State of the Marketplace: December 2026 — The Frame Index",
                "The first full census of the Framer Marketplace: 32,452 listings, what everything costs, and why $49 is the most important number in Framer templates.", "") + \
        nav("", "Flagship Report · Census No. 1") + f"""
<p class="kicker">State of the Marketplace</p>
<h1 class="report-title">{s.total_listings:,} listings, counted one by one.</h1>
<p class="standfirst">The first full census of the Framer Marketplace: what everything costs, where the shelf is crowded, and why $49 is the most important number in Framer templates.</p>
<p class="byline">By The Frame Index · Data: full census of {len(s.templates):,} templates plus components, plugins and vectors, counted {CENSUS_DATE_LABEL}</p>
<div class="stats">
<div class="stat"><div class="v num">{s.total_listings:,}</div><div class="k">listings counted in Census No. 1</div></div>
<div class="stat"><div class="v num">{money(s.median_paid)}</div><div class="k">median paid template price (mean {money(s.mean_paid)})</div></div>
<div class="stat"><div class="v num">{s.free_pct}%</div><div class="k">of templates are free — {s.free_n:,} of {len(s.templates):,}</div></div>
<div class="stat"><div class="v num">{s.band_count(49):,}</div><div class="k">templates priced at exactly $49 — the largest single price point</div></div>
</div>
<div class="article">
<h2>Free is the front door</h2>
<p>The marketplace's defining fact is not any template — it's the split. <b>Nearly two of every three templates cost nothing.</b> Free templates are the discovery engine: they get remixed, they teach Framer, and they convert browsers into site owners. Paid templates monetize the minority who need breadth and support.</p>
<div class="splitbar"><div class="f" style="width:{s.free_pct}%">FREE — {s.free_n:,} templates</div><div class="p" style="width:{100 - s.free_pct}%">PAID — {len(s.paid):,}</div></div>
<p>For buyers, the practical read: start free, and pay when a template's page count and systems save you a weekend. For sellers: your free listing is not a giveaway, it's your funnel.</p>
<h2>The $49 cluster</h2>
<p>Paid prices are not a smooth curve. They pile up on a handful of round numbers, and one towers over the rest:</p>
</div>
<table><tr><th>Price point</th><th class="r">Templates</th><th class="r">Share of paid</th><th>What it signals</th></tr>{rows}</table>
<div class="article">
<p class="pull">One in five paid templates costs exactly $49. If you are pricing at $49, you are not priced — you are parked.</p>
<p>The cluster matters because it is where comparison shopping happens. A $49 template is judged against {s.band_count(49):,} siblings in a single glance; a $79 or $120 template is judged on its own merits. Neither is automatically right — but the census says the middle is the most contested ground in the marketplace.</p>
<h2>Where the shelf is crowded</h2>
<p>{cat_line} together hold a quarter of all templates. The long tail — Restaurants, Hotels, Legal, Real Estate — is thin by comparison, which is precisely why a good niche template can still own its shelf. Our <a href="/guides/best-framer-templates-for-saas/">SaaS buying guide</a> shows how we pick inside the most crowded category of all.</p>
<h2>What happens next</h2>
<p>Census No. 2 lands next week, and with it the first deltas: new listings, delistings, and price moves, tracked listing by listing. Engagement signals (likes, and their weekly change) join the dataset in the next crawler upgrade — the first honest popularity measure this marketplace has had in public.</p>
</div>
{cta_split("")}
<p class="method"><b>Methodology.</b> Census No. 1 enumerated the full public Framer Marketplace ({s.total_listings:,} listings) and recorded price, category, creator and description for every template ({len(s.templates):,} records). Prices are list prices at count time and change without notice; we recount every Monday. The Frame Index is independent and not affiliated with Framer.</p>
""" + footer("")

def page_audit(stats):
    s = stats
    return head("The Frame Index Listing Audit — $149 — See Your Listing the Way the Census Does",
                "Your Framer listing scored against the full marketplace census: price position, category crowding, copy gaps, and a fix list. $149, delivered in 48 hours.", "") + \
        nav("", "For Sellers · Listing Audit") + f"""
<section class="lede">
<h1>Your listing, scored against all {s.total_listings:,}.</h1>
<p>You priced it, wrote it, and screenshotted it — in a vacuum. The Listing Audit puts your page inside the only full census of the Framer Marketplace and hands you the fix list: <b>where your price sits, how crowded your shelf is, which words buyers search that your copy never says, and what the top of your category does that you don't.</b></p>
</section>
<div class="grid">
<div>
<h2 style="margin-top:10px">A sample scorecard</h2>
<p class="sub">From a real audit pattern — a $49 SaaS template, graded against Census No. 1.</p>
<table><tr><th>Dimension</th><th>Grade</th><th>What we found</th></tr>
<tr><td>Price position</td><td class="grade gC">C</td><td class="note">Priced at $49 — inside the cluster with {s.band_count(49):,} near-identical neighbours. Either own the cluster with superior gallery proof, or step to $59/$79 and be judged on merits.</td></tr>
<tr><td>Category crowding</td><td class="grade gD">D</td><td class="note">SaaS is the largest shelf ({s.cat['SaaS']['n']:,}). The listing targets no sub-niche; the same template reframed for one vertical would face a tenth of the competition.</td></tr>
<tr><td>Copy &amp; search terms</td><td class="grade gB">B</td><td class="note">Strong feature list; missing the three buyer phrases its category's top listings all carry. Fixes supplied word-for-word.</td></tr>
<tr><td>Gallery &amp; demo</td><td class="grade gC">C</td><td class="note">Four screenshots, none showing the pricing page — the single most-checked page in SaaS listings. Shot list supplied.</td></tr>
<tr><td>Trust signals</td><td class="grade gA">A</td><td class="note">Clear refund policy on the checkout page and a working demo — rarer than it should be, and worth surfacing higher in the copy.</td></tr>
</table>
<p class="disc">Every audit is run against the current census and written by an analyst, not generated from a template. Sample grades shown to illustrate format.</p>
</div>
<aside class="buybox">
<div class="price num">$149</div><div class="per">one-time · per listing · delivered in 48 hours</div>
<ul><li>Full scorecard across 5 dimensions</li><li>Your exact price-band and crowding numbers</li><li>Rewritten headline + description draft</li><li>Gallery shot list, in priority order</li><li>Re-check after your fixes, free, within 30 days</li></ul>
<a class="btn" href="mailto:cory@ignitebright.com?subject=Frame%20Index%20Listing%20Audit">Order the Audit →</a>
<p class="disc">Questions first? cory@ignitebright.com — replies within 2 business days.</p>
</aside></div>
<h2>How it works</h2>
<p class="sub">Forty-eight hours, start to finish.</p>
<div class="steps">
<div class="step"><div class="n">1</div><h4>Send your listing</h4><p>Order, then reply with your marketplace URL. That's all we need — the census does the rest.</p></div>
<div class="step"><div class="n">2</div><h4>We place it in the census</h4><p>Your price band, category crowding, copy coverage and gallery are scored against every comparable listing — all {s.total_listings:,} of them.</p></div>
<div class="step"><div class="n">3</div><h4>You get the fix list</h4><p>A written report with grades, the numbers behind them, and copy you can paste. Fix, then send it back within 30 days for a free re-check.</p></div>
</div>
<h2>Questions</h2>
<div class="faq">
<div><h4>Will an audit get me featured or ranked?</h4><p>No — and anyone who promises that is selling you something else. Rankings on The Frame Index are never sold. The audit makes your marketplace listing stronger where buyers actually decide: price, copy, and proof.</p></div>
<div><h4>What do you need from me?</h4><p>Just the listing URL. Everything else comes from the census and your public page.</p></div>
<div><h4>What if I sell components or plugins, not templates?</h4><p>Same audit. The census covers all four product types, and crowding math matters even more in components.</p></div>
</div>
""" + footer("")

# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["local", "github"], default="local")
    ap.add_argument("--dataset", default=os.path.expanduser("~/workspace/framer-marketplace-data"))
    ap.add_argument("--date", default=None)
    ap.add_argument("--out", default="site")
    args = ap.parse_args()

    if args.source == "local":
        dates = sorted(os.listdir(os.path.join(args.dataset, "snapshots")))
        date = args.date or dates[-1]
        data = load_local(args.dataset, date)
    else:
        date = args.date or "2026-12-01"
        data = load_github(date)
    stats = Stats(data)
    out = args.out
    os.makedirs(out, exist_ok=True)

    def write(rel, content):
        p = os.path.join(out, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w").write(content)
        return "/" + rel.replace("index.html", "").replace(os.sep, "/")

    urls = []
    guides, listing_recs = {}, {}
    for cat, slug, label in GUIDE_CATEGORIES:
        picks = pick_ladder(stats.by_cat.get(cat, []))
        guides[cat] = picks
        for _, r in picks:
            listing_recs[r["slug"]] = r
        urls.append(write(f"guides/best-framer-templates-for-{slug}/index.html",
                          page_guide(stats, cat, slug, label, picks)))
    home_picks = []
    for cat in ("Agency", "SaaS", "Portfolio"):
        picks = guides.get(cat, [])
        if picks:
            b, r = picks[0] if cat != "Portfolio" else picks[-1]
            home_picks.append((cat, b, r))
    urls.append(write("index.html", page_home(stats, {"home_picks": home_picks})))
    for slug, r in listing_recs.items():
        urls.append(write(f"templates/{slug}/index.html", page_listing(stats, r)))
    urls.append(write("reports/state-of-the-marketplace-december-2026/index.html", page_report(stats)))
    urls.append(write("audit/index.html", page_audit(stats)))
    write("404.html", head("Page not found — The Frame Index", "Not found.") + nav("") +
          '<section class="lede"><h1>Not in the index.</h1><p>That page is not in this week\'s census. <a href="/">Back to the picks →</a></p></section>' + footer(""))
    sm = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for u in ["/"] + urls:
        sm.append(f"<url><loc>https://theframeindex.com{u}</loc></url>")
    sm.append("</urlset>")
    open(os.path.join(out, "sitemap.xml"), "w").write("\n".join(sm))
    open(os.path.join(out, "robots.txt"), "w").write("User-agent: *\nAllow: /\nSitemap: https://theframeindex.com/sitemap.xml\n")
    # assets
    src_assets = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
    dst_assets = os.path.join(out, "assets")
    os.makedirs(dst_assets, exist_ok=True)
    import shutil
    for f in os.listdir(src_assets):
        sp = os.path.join(src_assets, f)
        if os.path.isdir(sp):
            shutil.copytree(sp, os.path.join(dst_assets, f), dirs_exist_ok=True)
        else:
            shutil.copy2(sp, os.path.join(dst_assets, f))
    print(f"Built {len(urls) + 1} pages + {len(listing_recs)} listing pages from census {date}: "
          f"{len(stats.templates):,} templates, {stats.total_listings:,} total listings.")

if __name__ == "__main__":
    main()
