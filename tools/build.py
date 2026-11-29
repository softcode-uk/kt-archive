#!/usr/bin/env python3
"""Static site generator for the Kurdistan Times archive.

    python3 tools/build.py            # builds into _site/

Environment:
    SITE_URL       where the site is served (default https://kurdistantimes.org)
    CANONICAL_URL  canonical origin used in <link rel=canonical>, sitemap, feeds (default https://kurdistantimes.org)
"""
import datetime as dt
import html
import json
import math
import os
import re
import shutil
import sys
import urllib.parse
from collections import defaultdict
from email.utils import format_datetime
from xml.sax.saxutils import escape as xesc

from jinja2 import Environment, FileSystemLoader, select_autoescape

sys.path.insert(0, os.path.dirname(__file__))
from content import Rewriter, clean_html, excerpt  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA, STATIC, TPL, OUT = (os.path.join(ROOT, d) for d in ("data", "static", "templates", "_site"))

SITE_URL = os.environ.get("SITE_URL", "https://kurdistantimes.org").rstrip("/")
CANONICAL = os.environ.get("CANONICAL_URL", "https://kurdistantimes.org").rstrip("/")
BASE = urllib.parse.urlparse(SITE_URL).path.rstrip("/")

SITE_NAME = "کوردستان تایمز"
SITE_NAME_EN = "Kurdistan Times"
SITE_DESC = ("کوردستان تایمز: شیکاری، بەدواداچوون، توێژینەوە و بیروڕا لەسەر سیاسەت، ئابووری و "
             "کۆمەڵگەی کوردستان و ناوچەکە.")
CONTACT = "contact@kurdistantimes.org"
TWITTER = "@TheKRDTimes"
PER_PAGE = 12
LOGO = "/wp-content/uploads/2020/03/Logo-KTIMES-200x1000-1.png"
SOCIAL_FALLBACK = "/wp-content/uploads/2024/09/ktimes.jpg"

FLAG_CATS = {"featured"}                       # used for curation only, never shown as a section
NAV_SLUGS = ["shrove", "followup", "bb", "culture", "regions"]
HOME_SECTIONS = ["shrove", "followup", "bb", "culture"]
PAGE_REDIRECTS = {2: "/", 82: "/", 400: "/", 419: "/", 456: "/"}  # old layout/test pages
AUTHORS_PAGE_ID = 516
OPINION_PAGE_ID = 394

KU_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
KU_MONTHS = ["کانوونی دووەم", "شوبات", "ئازار", "نیسان", "ئایار", "حوزەیران", "تەممووز", "ئاب",
             "ئەیلوول", "تشرینی یەکەم", "تشرینی دووەم", "کانوونی یەکەم"]


# ---------------------------------------------------------------- helpers
def load(name):
    with open(os.path.join(DATA, name + ".json"), encoding="utf8") as f:
        return json.load(f)


def url_for(path: str) -> str:
    """Site-internal href (respects BASE for project pages)."""
    if not path.startswith("/"):
        path = "/" + path
    return BASE + path


def canonical(path: str) -> str:
    return CANONICAL + path


def ku_num(n) -> str:
    return str(n).translate(KU_DIGITS)


def ku_date(d: dt.datetime) -> str:
    return f"{ku_num(d.day)}ی {KU_MONTHS[d.month - 1]} {ku_num(d.year)}"


def parse_dt(s):
    return dt.datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S")


def enc_slug(slug: str) -> str:
    """WordPress stores non-ASCII slugs percent-encoded lowercase; normalise to that form."""
    return urllib.parse.quote(urllib.parse.unquote(slug), safe="-_.~").lower()


def write(path: str, content: str):
    """path is the URL path (percent-encoded); written decoded so GitHub Pages can serve it."""
    fs = urllib.parse.unquote(path).lstrip("/")
    if fs == "" or fs.endswith("/"):
        fs += "index.html"
    full = os.path.join(OUT, fs)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf8") as f:
        f.write(content)


def reading_minutes(plain: str) -> int:
    return max(1, round(len(plain.split()) / 200))


def chunks(seq, n):
    return [seq[i:i + n] for i in range(0, len(seq), n)] or [[]]


# ---------------------------------------------------------------- model
class Site:
    def __init__(self):
        self.media = load("media")
        self.rw = Rewriter(url_for, self.media)
        atts = {a["id"]: a for a in load("attachments")}
        self.atts = atts

        meta = defaultdict(lambda: defaultdict(list))
        for m in load("postmeta"):
            meta[m["post_id"]][m["key"]].append(m["value"])

        # terms
        self.terms = {}
        by_tt = {}
        for t in load("terms"):
            t["slug"] = enc_slug(t["slug"])
            t["posts"] = []
            self.terms[t["term_id"]] = t
            by_tt[t["tt_id"]] = t
        for t in self.terms.values():
            if t["taxonomy"] == "category":
                chain, cur = [], t
                while cur:
                    chain.insert(0, cur["slug"])
                    cur = self.terms.get(cur["parent"])
                t["path"] = "/category/" + "/".join(chain) + "/"
            else:
                t["path"] = "/tag/" + t["slug"] + "/"
            t["url"] = url_for(t["path"])

        # authors
        umeta = defaultdict(dict)
        for m in load("authormeta"):
            umeta[m["user_id"]][m["key"]] = m["value"]
        self.authors = {}
        for u in load("authors"):
            um = umeta[u["id"]]
            name = u["display_name"].strip()
            if name.lower() in ("ktimes", "admin"):
                name = SITE_NAME
            a = dict(id=u["id"], slug=enc_slug(u["nicename"]), name=name, bio=(um.get("description") or "").strip(),
                     posts=[], avatar=self.image(um.get("wp_user_avatar")))
            a["social"] = []
            for k, label in (("twitter", "X"), ("facebook", "Facebook"), ("linkedin", "LinkedIn"),
                             ("instagram", "Instagram"), ("youtube", "YouTube")):
                v = (um.get(k) or "").strip()
                if v:
                    if k == "twitter" and not v.startswith("http"):
                        v = "https://x.com/" + v.lstrip("@")
                    if v.startswith("http"):
                        a["social"].append((label, v))
            if (u.get("url") or "").startswith("http") and "kurdistantimes.org" not in u["url"]:
                a["social"].append(("Website", u["url"]))
            a["path"] = f"/author/{a['slug']}/"
            a["url"] = url_for(a["path"])
            self.authors[u["id"]] = a

        rels = defaultdict(list)
        for r in load("term_relationships"):
            if r["tt_id"] in by_tt:
                rels[r["post_id"]].append(by_tt[r["tt_id"]])

        self.posts, self.pages, self.redirects = [], [], {}
        for p in load("posts"):
            pm = meta[p["id"]]
            d = parse_dt(p["date"])
            p["dt"], p["mdt"] = d, parse_dt(p["modified"])
            p["dt_gmt"] = parse_dt(p["date_gmt"]) if not p["date_gmt"].startswith("0000") else d
            p["mdt_gmt"] = parse_dt(p["modified_gmt"]) if not p["modified_gmt"].startswith("0000") else p["mdt"]
            p["slug"] = enc_slug(p["slug"]) or str(p["id"])
            p["date_ku"] = ku_date(d)
            p["iso"] = p["dt_gmt"].replace(tzinfo=dt.timezone.utc).isoformat()
            p["iso_mod"] = p["mdt_gmt"].replace(tzinfo=dt.timezone.utc).isoformat()
            p["author_obj"] = self.authors.get(p["author"])
            p["image"] = self.image((pm.get("_thumbnail_id") or [None])[0])
            p["views"] = int((pm.get("post_views_count") or ["0"])[0] or 0)
            p["html"], plain, _ = clean_html(p["content"], self.rw, CONTACT)
            ex = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", p["excerpt"]))).strip()
            p["dek"] = ex
            p["description"] = excerpt(ex or plain)
            p["minutes"] = reading_minutes(plain)
            p["plain"] = plain
            if p["type"] == "post":
                p["path"] = f"/{d:%Y}/{d:%m}/{d:%d}/{p['slug']}/"
                p["url"] = url_for(p["path"])
                cats = [t for t in rels[p["id"]] if t["taxonomy"] == "category"]
                p["tags"] = [t for t in rels[p["id"]] if t["taxonomy"] == "post_tag"]
                p["featured"] = any(t["slug"] in FLAG_CATS for t in cats)
                p["cats"] = [t for t in cats if t["slug"] not in FLAG_CATS]
                prim = (pm.get("_yoast_wpseo_primary_category") or [None])[0]
                prim = self.terms.get(int(prim)) if prim and prim.isdigit() else None
                if not prim or prim["slug"] in FLAG_CATS or prim not in p["cats"]:
                    # prefer the deepest category
                    prim = max(p["cats"], key=lambda t: t["path"].count("/"), default=None)
                p["cat"] = prim
                for t in cats + p["tags"]:
                    t["posts"].append(p)
                if p["author_obj"]:
                    p["author_obj"]["posts"].append(p)
                self.posts.append(p)
                for old in pm.get("_wp_old_slug", []):
                    self.redirects[f"/{d:%Y}/{d:%m}/{d:%d}/{enc_slug(old)}/"] = p["path"]
                for od in pm.get("_wp_old_date", []):
                    try:
                        o = dt.datetime.strptime(od, "%Y-%m-%d")
                    except ValueError:
                        continue
                    for s in {p["slug"], *map(enc_slug, pm.get("_wp_old_slug", []))}:
                        self.redirects[f"/{o:%Y}/{o:%m}/{o:%d}/{s}/"] = p["path"]
            else:
                p["path"] = f"/{p['slug']}/"
                p["url"] = url_for(p["path"])
                self.pages.append(p)

        self.posts.sort(key=lambda p: p["dt"], reverse=True)
        for t in self.terms.values():
            t["posts"].sort(key=lambda p: p["dt"], reverse=True)
            t["count"] = len(t["posts"])
        for a in self.authors.values():
            a["posts"].sort(key=lambda p: p["dt"], reverse=True)
        for i, p in enumerate(self.posts):
            p["newer"] = self.posts[i - 1] if i > 0 else None
            p["older"] = self.posts[i + 1] if i + 1 < len(self.posts) else None
        # never let a redirect shadow a real page
        real = {p["path"] for p in self.posts + self.pages}
        self.redirects = {k: v for k, v in self.redirects.items() if k not in real and k != v}

        self.cat_by_slug = {t["slug"]: t for t in self.terms.values() if t["taxonomy"] == "category"}
        self.nav = []
        for s in NAV_SLUGS:
            t = self.cat_by_slug.get(s)
            if t:
                kids = sorted((c for c in self.terms.values() if c["parent"] == t["term_id"] and c["count"]),
                              key=lambda c: -c["count"])
                self.nav.append(dict(name=t["name"], url=t["url"], children=kids))

    def image(self, att_id):
        """Featured image dict from an attachment id."""
        try:
            a = self.atts.get(int(att_id))
        except (TypeError, ValueError):
            return None
        if not a or not a.get("file") or a["file"] not in self.media:
            return None
        m = self.media[a["file"]]
        if not m.get("w"):
            return None
        img = dict(src=url_for("/wp-content/uploads/" + urllib.parse.quote(a["file"])),
                   abs=canonical("/wp-content/uploads/" + urllib.parse.quote(a["file"])),
                   w=m["w"], h=m["h"], alt=(a.get("alt") or "").strip(),
                   caption=re.sub(r"<[^>]+>", "", a.get("caption") or "").strip())
        if m.get("card"):
            c = m["card"]
            img["card"] = dict(src=url_for("/wp-content/uploads/" + urllib.parse.quote(c["src"])), w=c["w"], h=c["h"])
        else:
            img["card"] = dict(src=img["src"], w=img["w"], h=img["h"])
        return img


# ---------------------------------------------------------------- rendering
def make_env(site):
    env = Environment(loader=FileSystemLoader(TPL), autoescape=select_autoescape(["html", "xml"]),
                      trim_blocks=True, lstrip_blocks=True)
    env.globals.update(
        url_for=url_for, canonical=canonical, ku_num=ku_num, site=site, SITE_NAME=SITE_NAME,
        SITE_NAME_EN=SITE_NAME_EN, SITE_DESC=SITE_DESC, CONTACT=CONTACT, TWITTER=TWITTER, LOGO=url_for(LOGO),
        LOGO_ABS=canonical(LOGO), SOCIAL_FALLBACK=canonical(SOCIAL_FALLBACK), YEAR_RANGE="٢٠٢٠–٢٠٢٥",
        asset=lambda p: url_for("/assets/" + p) + f"?v={ASSET_VERSION}",
    )
    env.filters["json"] = lambda v: json.dumps(v, ensure_ascii=False).replace("</", "<\\/")
    env.filters["quote"] = lambda v: urllib.parse.quote(v, safe="")
    return env


ASSET_VERSION = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d%H%M")


def breadcrumbs_ld(items):
    return {"@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n, "item": canonical(p)}
                                for i, (n, p) in enumerate(items)]}


def paginate(env, tpl, base_path, posts, title, **ctx):
    pages = chunks(posts, PER_PAGE)
    total = len(pages)
    for i, chunk in enumerate(pages, 1):
        path = base_path if i == 1 else f"{base_path}page/{i}/"
        prev_p = None if i == 1 else (base_path if i == 2 else f"{base_path}page/{i - 1}/")
        next_p = f"{base_path}page/{i + 1}/" if i < total else None
        page_title = title if i == 1 else f"{title} - لاپەڕەی {ku_num(i)}"
        write(path, env.get_template(tpl).render(
            posts=chunk, page_num=i, total_pages=total, path=path, title=page_title,
            prev_path=prev_p, next_path=next_p, **ctx))


def build():
    site = Site()
    env = make_env(site)
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    shutil.copytree(STATIC, OUT)

    posts = site.posts
    urls = []  # (path, lastmod)

    # --- articles
    for p in posts:
        related = []
        if p["cat"]:
            related = [q for q in p["cat"]["posts"] if q is not p][:3]
        if len(related) < 3:
            related += [q for q in posts if q is not p and q not in related][:3 - len(related)]
        crumbs = [(SITE_NAME, "/")]
        if p["cat"]:
            chain, cur = [], p["cat"]
            while cur:
                chain.insert(0, cur)
                cur = site.terms.get(cur["parent"])
            crumbs += [(c["name"], c["path"]) for c in chain]
        crumbs.append((p["title"], p["path"]))
        write(p["path"], env.get_template("article.html").render(
            p=p, path=p["path"], related=related, crumbs=crumbs, crumbs_ld=breadcrumbs_ld(crumbs)))
        urls.append((p["path"], p["iso_mod"]))

    # --- static pages
    for p in site.pages:
        if p["id"] in PAGE_REDIRECTS:
            site.redirects[p["path"]] = PAGE_REDIRECTS[p["id"]]
            continue
        if p["id"] == OPINION_PAGE_ID and "bb" in site.cat_by_slug:
            site.redirects[p["path"]] = site.cat_by_slug["bb"]["path"]
            continue
        if p["id"] == AUTHORS_PAGE_ID:
            authors = sorted((a for a in site.authors.values() if a["posts"]), key=lambda a: -len(a["posts"]))
            write(p["path"], env.get_template("authors.html").render(p=p, path=p["path"], authors=authors))
            site.authors_page = p
        else:
            write(p["path"], env.get_template("page.html").render(p=p, path=p["path"]))
        urls.append((p["path"], p["iso_mod"]))

    # --- home
    featured = [p for p in posts if p["featured"] and p["image"]][:5]
    if len(featured) < 5:
        featured += [p for p in posts if p not in featured and p["image"]][:5 - len(featured)]
    latest = [p for p in posts if p not in featured][:6]
    shown = {id(p) for p in featured + latest}
    sections = []
    for s in HOME_SECTIONS:
        t = site.cat_by_slug.get(s)
        if t:
            picks = [p for p in t["posts"] if id(p) not in shown][:4]
            shown.update(id(p) for p in picks)
            sections.append(dict(term=t, posts=picks))
    popular = sorted(posts, key=lambda p: -p["views"])[:6]
    write("/", env.get_template("home.html").render(
        path="/", featured=featured, sections=sections, latest=latest, popular=popular, title=None))
    urls.append(("/", posts[0]["iso_mod"]))

    # --- categories & tags
    for t in site.terms.values():
        if not t["posts"]:
            # empty terms existed on the old site: keep the URL alive
            site.redirects.setdefault(t["path"], "/archive/")
            continue
        if t["slug"] in FLAG_CATS and t["taxonomy"] == "category":
            # keep the featured listing reachable, but don't promote it
            paginate(env, "archive.html", t["path"], t["posts"], t["name"], term=t, kind=t["taxonomy"],
                     noindex=True)
            continue
        kids = [c for c in site.terms.values() if c["parent"] == t["term_id"] and c["posts"]]
        paginate(env, "archive.html", t["path"], t["posts"], t["name"], term=t, kind=t["taxonomy"], children=kids)
        urls.append((t["path"], t["posts"][0]["iso_mod"]))

    # --- authors
    for a in site.authors.values():
        if not a["posts"]:
            continue
        paginate(env, "author.html", a["path"], a["posts"], a["name"], author=a)
        urls.append((a["path"], a["posts"][0]["iso_mod"]))

    # --- date archives (WordPress had /YYYY/ and /YYYY/MM/)
    by_year, by_month = defaultdict(list), defaultdict(list)
    for p in posts:
        by_year[p["dt"].year].append(p)
        by_month[(p["dt"].year, p["dt"].month)].append(p)
    for y, ps in by_year.items():
        paginate(env, "archive.html", f"/{y}/", ps, f"بابەتەکانی ساڵی {ku_num(y)}", kind="date", noindex=True)
    for (y, m), ps in by_month.items():
        paginate(env, "archive.html", f"/{y}/{m:02d}/", ps, f"{KU_MONTHS[m - 1]} {ku_num(y)}", kind="date",
                 noindex=True)

    # --- full archive index
    years = []
    for y in sorted(by_year, reverse=True):
        months = [(m, by_month[(y, m)]) for m in range(12, 0, -1) if (y, m) in by_month]
        years.append(dict(year=y, months=[dict(name=KU_MONTHS[m - 1], num=m, posts=ps) for m, ps in months]))
    write("/archive/", env.get_template("archive_index.html").render(path="/archive/", years=years,
                                                                     title="ئەرشیفی بابەتەکان"))
    urls.append(("/archive/", posts[0]["iso_mod"]))

    # --- search page + index
    write("/search/", env.get_template("search.html").render(path="/search/", title="گەڕان"))
    index = [dict(t=p["title"], u=p["url"], d=p["date_ku"], a=p["author_obj"]["name"] if p["author_obj"] else "",
                  c=p["cat"]["name"] if p["cat"] else "", e=p["description"],
                  k=" ".join(t["name"] for t in p["tags"]), b=p["plain"][:4000])
             for p in posts]
    with open(os.path.join(OUT, "search-index.json"), "w", encoding="utf8") as f:
        json.dump(index, f, ensure_ascii=False, separators=(",", ":"))

    # --- redirects (old slugs, retired pages, WordPress feed URL)
    site.redirects.setdefault("/feed/", "/feed.xml")
    site.redirects.setdefault("/page/2/", "/archive/")
    for src, dst in site.redirects.items():
        write(src, env.get_template("redirect.html").render(target=dst))

    # --- 404, feed, sitemap, robots
    write("/404.html", env.get_template("404.html").render(path="/404.html", title="لاپەڕەکە نەدۆزرایەوە",
                                                           latest=posts[:6]))
    write_feed(posts[:30])
    write_sitemap(urls)
    with open(os.path.join(OUT, "robots.txt"), "w") as f:
        f.write(f"User-agent: *\nAllow: /\n\nSitemap: {SITE_URL}/sitemap.xml\n")
    open(os.path.join(OUT, ".nojekyll"), "w").close()
    if urllib.parse.urlparse(SITE_URL).path in ("", "/") and "github.io" not in SITE_URL:
        with open(os.path.join(OUT, "CNAME"), "w") as f:
            f.write(urllib.parse.urlparse(SITE_URL).hostname + "\n")

    n = sum(len(fs) for _, _, fs in os.walk(OUT))
    print(f"built {len(posts)} posts, {len(site.pages)} pages, {len(site.redirects)} redirects, "
          f"{n} files -> {OUT}\n  SITE_URL={SITE_URL}  CANONICAL_URL={CANONICAL}")


def write_feed(posts):
    items = []
    for p in posts:
        items.append(f"""  <item>
    <title>{xesc(p['title'])}</title>
    <link>{canonical(p['path'])}</link>
    <guid isPermaLink="true">{canonical(p['path'])}</guid>
    <pubDate>{format_datetime(p['dt_gmt'].replace(tzinfo=dt.timezone.utc))}</pubDate>
    <dc:creator>{xesc(p['author_obj']['name'] if p['author_obj'] else SITE_NAME)}</dc:creator>
    <description>{xesc(p['description'])}</description>
  </item>""")
    feed = f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>{xesc(SITE_NAME)}</title>
  <link>{CANONICAL}/</link>
  <atom:link href="{CANONICAL}/feed.xml" rel="self" type="application/rss+xml"/>
  <description>{xesc(SITE_DESC)}</description>
  <language>ckb</language>
{chr(10).join(items)}
</channel>
</rss>
"""
    with open(os.path.join(OUT, "feed.xml"), "w", encoding="utf8") as f:
        f.write(feed)


def write_sitemap(urls):
    body = "\n".join(f"  <url><loc>{xesc(canonical(p))}</loc><lastmod>{lm}</lastmod></url>" for p, lm in urls)
    with open(os.path.join(OUT, "sitemap.xml"), "w", encoding="utf8") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + body + "\n</urlset>\n")
    # the old Yoast sitemap URLs (registered in Search Console) keep working as an index
    index = ('<?xml version="1.0" encoding="UTF-8"?>\n<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
             f"  <sitemap><loc>{CANONICAL}/sitemap.xml</loc></sitemap>\n</sitemapindex>\n")
    for name in ("sitemap_index.xml", "post-sitemap.xml", "page-sitemap.xml", "category-sitemap.xml",
                 "post_tag-sitemap.xml", "author-sitemap.xml"):
        with open(os.path.join(OUT, name), "w", encoding="utf8") as f:
            f.write(index)


if __name__ == "__main__":
    build()
