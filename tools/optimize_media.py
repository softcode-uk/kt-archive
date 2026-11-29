#!/usr/bin/env python3
"""Copy + optimise every upload referenced by PUBLIC content into static/wp-content/uploads/ (same paths),
and write data/media.json with dimensions for width/height attributes and card thumbnails.

usage: python3 -I tools/optimize_media.py /path/to/backup/wp-content/uploads
"""
import json, os, re, sys, shutil, urllib.parse
from PIL import Image, ImageOps

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
D = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "static", "wp-content", "uploads")
UP = sys.argv[1]
MAX_W, CARD_W = 1600, 720
EXTRA = ["2020/03/Logo-KTIMES-200x1000-1.png", "2024/09/ktimes.jpg"]  # logo + social fallback

posts = json.load(open(f"{D}/posts.json")); meta = json.load(open(f"{D}/postmeta.json"))
atts = {a["id"]: a for a in json.load(open(f"{D}/attachments.json"))}
umeta = json.load(open(f"{D}/authormeta.json"))

rx = re.compile(r'(?:https?:)?//(?:www\.)?kurdistantimes\.org/wp-content/uploads/([^"\'\s<>)?#,]+)'
                r'|(?<=["\'\s])/wp-content/uploads/([^"\'\s<>)?#,]+)')
refs, featured = set(EXTRA), set()
for p in posts:
    for m in rx.finditer(" " + p["content"] + " " + p["excerpt"]):
        refs.add(urllib.parse.unquote(m.group(1) or m.group(2)))
def att_file(v):
    try: a = atts.get(int(v))
    except (TypeError, ValueError): return None
    return a and a["file"]
for m in meta:
    if m["key"] == "_thumbnail_id" and (f := att_file(m["value"])): refs.add(f); featured.add(f)
for m in umeta:
    if m["key"] == "wp_user_avatar" and (f := att_file(m["value"])): refs.add(f); featured.add(f)

media, missing = {}, []
for rel in sorted(refs):
    src = os.path.join(UP, rel)
    if not os.path.isfile(src): missing.append(rel); continue
    dst = os.path.join(OUT, rel); os.makedirs(os.path.dirname(dst), exist_ok=True)
    ext = rel.rsplit(".", 1)[-1].lower()
    if ext not in ("jpg", "jpeg", "png", "gif", "webp"):
        shutil.copy2(src, dst); media[rel] = {"file": True}; continue
    entry = media[rel] = {}
    try:
        im = Image.open(src); im = ImageOps.exif_transpose(im)
    except Exception as e:
        shutil.copy2(src, dst); entry["error"] = str(e); continue
    if not os.path.exists(dst):
        out = im if im.width <= MAX_W else im.resize((MAX_W, round(im.height * MAX_W / im.width)), Image.LANCZOS)
        if ext in ("jpg", "jpeg"):
            out.convert("RGB").save(dst, "JPEG", quality=82, optimize=True, progressive=True)
        elif ext == "png":
            out.save(dst, "PNG", optimize=True)
        else:
            shutil.copy2(src, dst)
        if os.path.getsize(dst) > os.path.getsize(src) and im.width <= MAX_W:
            shutil.copy2(src, dst)  # never make it bigger
    w, h = (im.width, im.height) if im.width <= MAX_W else (MAX_W, round(im.height * MAX_W / im.width))
    entry.update(w=w, h=h)
    if rel in featured and ext != "gif":
        card = re.sub(r"\.[^.]+$", f"-card.webp", rel)
        cdst = os.path.join(OUT, card)
        cw = min(CARD_W, im.width); ch = round(im.height * cw / im.width)
        if not os.path.exists(cdst):
            c = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB").resize((cw, ch), Image.LANCZOS)
            c.save(cdst, "WEBP", quality=78, method=6)
        entry["card"] = {"src": card, "w": cw, "h": ch}

json.dump(media, open(f"{D}/media.json", "w"), ensure_ascii=False, indent=1, sort_keys=True)
total = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(OUT) for f in fs)
print(f"media: {len(media)}  missing: {len(missing)}  output: {total/1e6:.1f} MB")
for m in missing: print("  missing:", m)
