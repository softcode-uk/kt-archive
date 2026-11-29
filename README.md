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

The site is served at **https://kurdistantimes.org** from GitHub Pages. Pushing to `main` runs
`.github/workflows/pages.yml`, which builds and deploys (Settings → Pages → Source: **GitHub Actions**, custom
domain `kurdistantimes.org`). The build writes `CNAME`, and all URLs match the original WordPress site.

| Variable (Settings → Variables → Actions) | Default | Purpose |
| --- | --- | --- |
| `SITE_URL` | `https://kurdistantimes.org` | where the site is served; sets the base path |
| `CANONICAL_URL` | `https://kurdistantimes.org` | canonical origin for search engines |

To preview on the `github.io` project URL instead, set `SITE_URL=https://softcode-uk.github.io/kt-archive`.
