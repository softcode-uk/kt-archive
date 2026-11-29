"""Turn stored WordPress post_content into clean, semantic HTML."""
import html
import re
import urllib.parse

from bs4 import BeautifulSoup, Comment, NavigableString

ALLBLOCKS = (r"(?:table|thead|tfoot|caption|col|colgroup|tbody|tr|td|th|div|dl|dd|dt|ul|ol|li|pre|form|map|area|"
             r"blockquote|address|math|style|p|h[1-6]|hr|fieldset|legend|section|article|aside|hgroup|header|"
             r"footer|nav|figure|figcaption|details|menu|summary|iframe)")

SITE_RX = re.compile(r"^(?:https?:)?//(?:www\.)?kurdistantimes\.org", re.I)


def wpautop(text: str) -> str:
    """Port of WordPress' wpautop() (good enough for classic-editor content)."""
    if not text.strip():
        return ""
    pres = []

    def keep(m):
        pres.append(m.group(0))
        return f"<!--PRE{len(pres) - 1}-->"

    text = re.sub(r"<(pre|script|style|svg)[\s>].*?</\1>", keep, text, flags=re.S | re.I)
    text += "\n"
    text = re.sub(r"<br\s*/?>\s*<br\s*/?>", "\n\n", text)
    text = re.sub(r"(<" + ALLBLOCKS + r"[\s/>])", r"\n\n\1", text)
    text = re.sub(r"(</" + ALLBLOCKS + r">)", r"\1\n\n", text)
    text = re.sub(r"<hr\s*?/?>", "<hr />\n\n", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\n\n+", "\n\n", text)
    pees = re.split(r"\n\s*\n", text)
    text = "".join("<p>" + p.strip("\n") + "</p>\n" for p in pees if p.strip())
    text = re.sub(r"<p>\s*</p>", "", text)
    text = re.sub(r"<p>([^<]+)</(div|address|form)>", r"<p>\1</p></\2>", text)
    text = re.sub(r"<p>\s*(</?" + ALLBLOCKS + r"[^>]*>)\s*</p>", r"\1", text)
    text = re.sub(r"<p>(<li.+?)</p>", r"\1", text)
    text = re.sub(r"<p><blockquote([^>]*)>", r"<blockquote\1><p>", text, flags=re.I)
    text = text.replace("</blockquote></p>", "</p></blockquote>")
    text = re.sub(r"<p>\s*(</?" + ALLBLOCKS + r"[^>]*>)", r"\1", text)
    text = re.sub(r"(</?" + ALLBLOCKS + r"[^>]*>)\s*</p>", r"\1", text)
    text = re.sub(r"(?<!<br />)\s*\n", "<br />\n", text)
    text = re.sub(r"(</?" + ALLBLOCKS + r"[^>]*>)\s*<br />", r"\1", text)
    text = re.sub(r"<br />(\s*</?(?:p|li|div|dl|dd|dt|th|pre|td|ul|ol)[^>]*>)", r"\1", text)
    text = re.sub(r"\n</p>$", "</p>", text)
    for i, p in enumerate(pres):
        text = text.replace(f"<!--PRE{i}-->", p)
    return text


def _caption(m):
    attrs, inner = m.group(1), m.group(2)
    am = re.search(r'align="?(align\w+)', attrs)
    align = am.group(1) if am else "alignnone"
    # caption text = whatever follows the last image/link
    media = re.match(r"\s*((?:<a[^>]*>\s*)?<img[^>]*>(?:\s*</a>)?)(.*)$", inner, re.S)
    if media:
        img, cap = media.group(1), media.group(2).strip()
    else:
        img, cap = inner, ""
    cap_html = f"<figcaption>{cap}</figcaption>" if cap else ""
    return f'<figure class="wp-figure {align}">{img}{cap_html}</figure>'


YT_RX = re.compile(r"(?:youtube\.com/(?:watch\?v=|embed/|shorts/)|youtu\.be/)([\w-]{11})")


def _embed_url(url):
    url = html.unescape(url.strip())
    m = YT_RX.search(url)
    if m:
        vid = m.group(1)
        return (f'<figure class="embed"><iframe src="https://www.youtube-nocookie.com/embed/{vid}" '
                f'title="YouTube" loading="lazy" allowfullscreen '
                f'allow="accelerometer; encrypted-media; gyroscope; picture-in-picture"></iframe></figure>')
    return f'<p><a href="{html.escape(url)}" rel="noopener">{html.escape(url)}</a></p>'


def shortcodes(text: str, contact_email: str) -> str:
    text = re.sub(r"\[caption([^\]]*)\](.*?)\[/caption\]", _caption, text, flags=re.S)
    text = re.sub(r"\[embed[^\]]*\](.*?)\[/embed\]", lambda m: _embed_url(m.group(1)), text, flags=re.S)
    text = re.sub(r"\[contact-form-7[^\]]*\]",
                  f'<p class="contact-note"><a href="mailto:{contact_email}">{contact_email}</a></p>', text)
    # bare YouTube URL on its own line = WP auto-embed
    text = re.sub(r"(?m)^\s*(https?://(?:www\.)?(?:youtube\.com|youtu\.be)/\S+)\s*$",
                  lambda m: _embed_url(m.group(1)), text)
    return text


class Rewriter:
    """Maps legacy absolute URLs and upload paths to the new site."""

    def __init__(self, url_for, media):
        self.url_for = url_for  # function(path) -> href with base path
        self.media = media

    def href(self, url):
        if not url:
            return url
        url = url.strip()
        if SITE_RX.match(url):
            path = SITE_RX.sub("", url) or "/"
            return self.url_for(path)
        return url

    def upload_rel(self, url):
        path = SITE_RX.sub("", url or "")
        if path.startswith("/wp-content/uploads/"):
            return urllib.parse.unquote(path[len("/wp-content/uploads/"):].split("?")[0])
        return None


DROP_ATTRS = {"style", "class", "face", "color", "size", "align", "border", "cellpadding", "cellspacing",
              "valign", "bgcolor", "width", "height", "srcset", "sizes", "data-mce-style", "lang",
              "data-mce-href", "data-mce-src", "data-mce-selected", "data-mce-bogus", "aria-hidden",
              "target", "rel", "title"}
KEEP_CLASS_PREFIX = ("wp-figure", "align", "embed", "contact-note")


def clean_html(raw: str, rw: Rewriter, contact_email: str):
    """Returns (html, plain_text, images[list of rel paths])."""
    text = shortcodes(raw or "", contact_email)
    text = wpautop(text)
    soup = BeautifulSoup(text, "html.parser")
    images = []

    for c in soup.find_all(string=lambda s: isinstance(s, Comment)):
        c.extract()
    for t in soup.find_all(["script", "style", "noscript", "form", "input", "button", "meta", "link", "o:p"]):
        t.decompose()
    for t in soup.find_all("h1"):
        t.name = "h2"

    for t in soup.find_all(True):
        classes = [c for c in (t.get("class") or []) if c.startswith(KEEP_CLASS_PREFIX)]
        if t.name == "img":
            for k in ("width", "height"):
                t.attrs.pop(k, None)
        for a in list(t.attrs):
            if a in DROP_ATTRS or a.startswith("data-") or a.startswith("on"):
                if a == "class" and classes:
                    continue
                if t.name == "iframe" and a in ("title",):
                    continue
                del t.attrs[a]
        if classes:
            t["class"] = classes

    for img in soup.find_all("img"):
        src = img.get("src", "")
        rel = rw.upload_rel(src)
        if rel and rel in rw.media:
            m = rw.media[rel]
            img["src"] = rw.url_for("/wp-content/uploads/" + urllib.parse.quote(rel))
            if m.get("w"):
                img["width"], img["height"] = str(m["w"]), str(m["h"])
            images.append(rel)
        elif SITE_RX.match(src):
            img.decompose()  # points at something we don't have
            continue
        img["loading"] = "lazy"
        img["decoding"] = "async"
        if not img.get("alt"):
            img["alt"] = ""

    for a in soup.find_all("a"):
        href = a.get("href", "")
        rel = rw.upload_rel(href)
        if rel is not None:
            if rel in rw.media:
                a["href"] = rw.url_for("/wp-content/uploads/" + urllib.parse.quote(rel))
            else:
                a.unwrap()
            continue
        if SITE_RX.match(href):
            a["href"] = rw.href(href)
        elif href.startswith(("http://", "https://")):
            a["rel"] = "noopener"
        if not a.get_text(strip=True) and not a.find("img"):
            a.decompose()

    for t in soup.find_all(["span", "font"]):
        if not t.attrs or t.attrs == {"dir": "rtl"}:
            t.unwrap()
    for t in soup.find_all("div"):
        if not t.attrs:
            t.unwrap()

    # drop empty paragraphs (incl. &nbsp;)
    for p in soup.find_all(["p", "h2", "h3", "h4", "h5", "h6", "strong", "b", "em"]):
        if not p.get_text(strip=True).replace("\xa0", "") and not p.find(["img", "iframe", "br"]):
            p.decompose()
    for p in soup.find_all("p"):
        kids = [k for k in p.contents if not (isinstance(k, NavigableString) and not k.strip())]
        if kids and all(getattr(k, "name", None) == "br" for k in kids):
            p.decompose()

    for table in soup.find_all("table"):
        wrap = soup.new_tag("div", attrs={"class": "table-wrap"})
        table.wrap(wrap)

    out = str(soup).strip()
    plain = re.sub(r"\s+", " ", soup.get_text(" ")).strip()
    return out, plain, images


def excerpt(plain: str, n=170) -> str:
    plain = plain.replace("\xa0", " ").strip()
    if len(plain) <= n:
        return plain
    cut = plain[:n].rsplit(" ", 1)[0]
    return cut.rstrip("،,.:؛ ") + "…"
