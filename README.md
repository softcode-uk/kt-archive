# Kurdistan Times archive

A static, read-only archive of [kurdistantimes.org](https://kurdistantimes.org) (2020–2025): every published
article, page, category, tag and author profile, with the images they use. It's rebuilt from the original
WordPress database into a fast, accessible, SEO-friendly site and served by GitHub Pages.

## What's here

| Path | What |
| --- | --- |
| `data/` | Public content exported from the WordPress database (published posts/pages, terms, author profiles). No emails, passwords, drafts, comments or settings. |
| `static/wp-content/uploads/` | Images and documents referenced by public content, optimised (≤1600px), at their **original URLs**. |
| `static/assets/` | CSS, search script, self-hosted fonts (Vazirmatn, Noto Naskh Arabic, both OFL). |
| `templates/` | Jinja templates. |
| `tools/build.py` | Static site generator → `_site/`. |
| `tools/export_db.py`, `tools/optimize_media.py` | One-off scripts used to produce `data/` and the uploads from the backup. |

## URLs and SEO

- Original permalinks are kept: `/YYYY/MM/DD/slug/`, `/category/…/`, `/tag/…/`, `/author/…/` and pages.
  All 517 URLs in the old Yoast sitemap resolve.
- Old slugs/dates, retired pages and `/feed/` become redirect pages.
- Every page has a canonical URL, description, Open Graph/Twitter tags and JSON-LD (`NewsArticle`,
  `BreadcrumbList`, `ProfilePage`, `CollectionPage`). There's also `sitemap.xml`, `feed.xml`, `robots.txt`, and
  client-side search at `/search/`.

## Build locally

```sh
pip install -r requirements.txt
SITE_URL=http://localhost:8000 python3 tools/build.py
python3 -m http.server 8000 -d _site
```

## Deploy

The site is live at **https://kurdistantimes.org**, served by GitHub Pages. It replaced the WordPress site, and
all URLs match the original. Pushing to `main` runs `.github/workflows/pages.yml`, which builds and deploys.
Changes are live within a minute or two.

GitHub settings:

- **Settings → Pages:** Source **GitHub Actions**, custom domain `kurdistantimes.org`, **Enforce HTTPS** on.
  With Actions deploys, the domain comes from this setting, not from the `CNAME` file in the build.
- **Settings → Variables → Actions** (optional; leave unset in normal use):

  | Variable | Default | Purpose |
  | --- | --- | --- |
  | `SITE_URL` | `https://kurdistantimes.org` | where the site is served; sets the base path |
  | `CANONICAL_URL` | `https://kurdistantimes.org` | canonical origin for search engines |

DNS is on Cloudflare, with all records set to **DNS only (grey cloud)**:

| Type | Name | Value |
| --- | --- | --- |
| A | `@` | `185.199.108.153`, `185.199.109.153`, `185.199.110.153`, `185.199.111.153` |
| CNAME | `www` | `softcode-uk.github.io` |

GitHub issues and renews the HTTPS certificate (Let's Encrypt) itself. Turning the Cloudflare proxy on can block
renewal. If you ever do turn it on, set SSL/TLS mode to **Full**, not Flexible.

To preview changes before pushing, use the local build above. The `github.io` URL now redirects to the domain.
