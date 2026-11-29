#!/usr/bin/env python3
"""Export PUBLIC content only from the local MySQL (docker compose in ../local) into data/*.json.

Never exports emails, password hashes, IPs, drafts, form submissions or options with secrets.
"""
import json, subprocess, sys, os

COMPOSE_DIR = os.environ.get("KT_COMPOSE_DIR", os.path.join(os.path.dirname(__file__), "..", "..", "local"))
OUT = os.path.join(os.path.dirname(__file__), "..", "data")

def q(sql):
    cmd = ["docker", "compose", "exec", "-T", "db", "mysql", "-ukt", "-pkt", "ktimes",
           "--default-character-set=utf8mb4", "--batch", "--raw", "--skip-column-names", "-e", sql]
    out = subprocess.run(cmd, cwd=COMPOSE_DIR, capture_output=True, check=True).stdout.decode("utf8")
    return [json.loads(l) for l in out.splitlines() if l.strip()]

def dump(name, rows):
    with open(os.path.join(OUT, name + ".json"), "w", encoding="utf8") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    print(f"{name}: {len(rows)}")

PUBLIC = "post_status='publish' AND post_password=''"

posts = q(f"""SELECT JSON_OBJECT('id',ID,'type',post_type,'author',post_author,'date',post_date,
  'date_gmt',post_date_gmt,'modified',post_modified,'modified_gmt',post_modified_gmt,'slug',post_name,
  'title',post_title,'excerpt',post_excerpt,'content',post_content,'parent',post_parent,'menu_order',menu_order)
  FROM wp_posts WHERE post_type IN ('post','page') AND {PUBLIC} ORDER BY post_date DESC""")
ids = [p["id"] for p in posts]
idlist = ",".join(map(str, ids)) or "0"

meta_keys = "'_thumbnail_id','post_views_count','_yoast_wpseo_primary_category','_wp_old_slug','_wp_old_date','_wp_page_template','_yoast_wpseo_metadesc','_yoast_wpseo_title'"
meta = q(f"""SELECT JSON_OBJECT('post_id',post_id,'key',meta_key,'value',meta_value) FROM wp_postmeta
  WHERE post_id IN ({idlist}) AND meta_key IN ({meta_keys})""")

terms = q("""SELECT JSON_OBJECT('term_id',t.term_id,'tt_id',tt.term_taxonomy_id,'taxonomy',tt.taxonomy,'name',t.name,
  'slug',t.slug,'description',tt.description,'parent',tt.parent,'count',tt.count)
  FROM wp_terms t JOIN wp_term_taxonomy tt USING(term_id) WHERE tt.taxonomy IN ('category','post_tag')""")
rels = q(f"""SELECT JSON_OBJECT('post_id',object_id,'tt_id',term_taxonomy_id) FROM wp_term_relationships
  WHERE object_id IN ({idlist})""")

# Authors: only users who authored a public post; only public profile fields.
users = q(f"""SELECT JSON_OBJECT('id',u.ID,'nicename',u.user_nicename,'display_name',u.display_name,'url',u.user_url)
  FROM wp_users u WHERE u.ID IN (SELECT DISTINCT post_author FROM wp_posts WHERE ID IN ({idlist}))""")
uids = ",".join(str(u["id"]) for u in users) or "0"
umeta = q(f"""SELECT JSON_OBJECT('user_id',user_id,'key',meta_key,'value',meta_value) FROM wp_usermeta
  WHERE user_id IN ({uids}) AND meta_key IN ('description','first_name','last_name','facebook','twitter','linkedin',
  'instagram','youtube','wp_user_avatar','profile_avatar','pp_profile_avatar')""")

# Attachments referenced as featured images or living under a public post, plus their metadata.
atts = q(f"""SELECT JSON_OBJECT('id',p.ID,'parent',p.post_parent,'title',p.post_title,'caption',p.post_excerpt,
  'mime',p.post_mime_type,'guid',p.guid,
  'file',(SELECT meta_value FROM wp_postmeta WHERE post_id=p.ID AND meta_key='_wp_attached_file' LIMIT 1),
  'alt',(SELECT meta_value FROM wp_postmeta WHERE post_id=p.ID AND meta_key='_wp_attachment_image_alt' LIMIT 1))
  FROM wp_posts p WHERE p.post_type='attachment'""")

opts = q("""SELECT JSON_OBJECT('name',option_name,'value',option_value) FROM wp_options WHERE option_name IN
  ('blogname','blogdescription','home','permalink_structure','WPLANG','posts_per_page','date_format','page_on_front','show_on_front')""")

dump("posts", posts); dump("postmeta", meta); dump("terms", terms); dump("term_relationships", rels)
dump("authors", users); dump("authormeta", umeta); dump("attachments", atts); dump("site", opts)
