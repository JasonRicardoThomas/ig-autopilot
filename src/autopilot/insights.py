"""Weekly Instagram results: pulls each recent post's numbers from Meta and matches them to our posts."""
import datetime as dt
import os
import re

import requests

from .util import ROOT, read_json, write_json

GRAPH = "https://graph.facebook.com/v21.0"
OUT = ROOT / "data" / "insights.json"
POSTS = ROOT / "data" / "posts"
# Asked one at a time: Meta rejects the whole request if any single metric isn't available for a post type.
METRICS = ["reach", "views", "saved", "shares", "likes", "comments", "total_interactions"]


def _get(path, token, **params):
    r = requests.get(f"{GRAPH}/{path}", params={**params, "access_token": token}, timeout=30)
    try:
        body = r.json()
    except ValueError:
        body = {}
    return r.ok, body


def find_account(token):
    """The Instagram account linked to the token's Facebook Page(s)."""
    ok, body = _get("me/accounts", token, fields="name,instagram_business_account{id,username}")
    if not ok:
        return None, body.get("error", {}).get("message", "could not list Pages")
    for page in body.get("data", []):
        ig = page.get("instagram_business_account")
        if ig:
            return ig, None
    return None, "no Instagram account linked to the Page(s) this token can see"


def permissions(token):
    ok, body = _get("me/permissions", token)
    return sorted(p["permission"] for p in body.get("data", []) if p.get("status") == "granted") if ok else []


def _norm(s):
    return re.sub(r"\W+", " ", (s or "").lower()).strip()[:80]


def match_post(media, posts):
    """Match an Instagram post to ours by the start of the caption, else by publish time (within 3 hours)."""
    cap = _norm(media.get("caption"))
    for p in posts:
        if cap and _norm(p.get("caption"))[:60] and cap.startswith(_norm(p["caption"])[:60]):
            return p
    ts = dt.datetime.fromisoformat(media["timestamp"].replace("+0000", "+00:00"))
    best = None
    for p in posts:
        if p.get("published_at"):
            gap = abs((dt.datetime.fromisoformat(p["published_at"]) - ts).total_seconds())
            if gap < 3 * 3600 and (best is None or gap < best[0]):
                best = (gap, p)
    return best[1] if best else None


def collect(token=None, limit=50):
    token = token or os.environ.get("META_ACCESS_TOKEN")
    if not token:
        raise RuntimeError("META_ACCESS_TOKEN is not set")
    ig, err = find_account(token)
    report = {"updated": dt.datetime.utcnow().isoformat(timespec="seconds") + "Z", "permissions": permissions(token)}
    if not ig:
        report["error"] = err
        write_json(OUT, report)
        return report
    report["account"] = ig.get("username")
    ok, body = _get(f"{ig['id']}/media", token, limit=limit,
                    fields="id,caption,timestamp,media_type,media_product_type,permalink,like_count,comments_count")
    if not ok:
        report["error"] = body.get("error", {}).get("message", "could not list posts")
        write_json(OUT, report)
        return report
    import glob, json
    ours = [json.load(open(f)) for f in glob.glob(str(POSTS / "*.json"))]
    ours = [p for p in ours if p.get("status") == "published"]
    items, missing = [], set()
    for m in body.get("data", []):
        stats = {"likes": m.get("like_count"), "comments": m.get("comments_count")}
        for metric in METRICS:
            okm, b = _get(f"{m['id']}/insights", token, metric=metric)
            if okm and b.get("data"):
                v = b["data"][0].get("values", [{}])[0].get("value", b["data"][0].get("total_value", {}).get("value"))
                stats[metric] = v
            elif not okm:
                missing.add(metric)
        p = match_post(m, ours)
        items.append({"media_id": m["id"], "permalink": m.get("permalink"), "timestamp": m["timestamp"],
                      "type": m.get("media_product_type") or m.get("media_type"),
                      "post_id": p["id"] if p else None, "pillar": p.get("pillar") if p else None,
                      "kind": p.get("kind") if p else None, "headline": p.get("headline") if p else _norm(m.get("caption"))[:60],
                      **stats})
    report["posts"] = items
    report["metrics_unavailable"] = sorted(missing - {k for i in items for k in i if i.get(k) is not None})
    report["by_pillar"] = summarise(items)
    write_json(OUT, report)
    return report


def summarise(items):
    """Average results per content theme, so drafting can lean towards what works."""
    groups = {}
    for i in items:
        if not i.get("pillar"):
            continue
        g = groups.setdefault(i["pillar"], {"posts": 0, "likes": 0, "comments": 0, "reach": 0, "saved": 0, "shares": 0, "views": 0})
        g["posts"] += 1
        for k in ("likes", "comments", "reach", "saved", "shares", "views"):
            g[k] += i.get(k) or 0
    for g in groups.values():
        n = g["posts"]
        for k in ("likes", "comments", "reach", "saved", "shares", "views"):
            g[k] = round(g[k] / n, 1)
    return dict(sorted(groups.items(), key=lambda kv: -(kv[1]["saved"] * 3 + kv[1]["shares"] * 4 + kv[1]["comments"] * 2 + kv[1]["likes"] + kv[1]["reach"] / 100)))
