import argparse
import json
import os
import subprocess
import sys

from . import boost, calendar, locations, photos, pipeline, sources, vision
from .util import ROOT, cfg, settings


def cmd_index(args):
    """Index own photos (inbox + Drive) and optionally a few web photos per category with Claude vision."""
    import anthropic
    client = anthropic.Anthropic()
    idx = photos.load_index()
    budget = cfg("settings")["max_vision_calls_per_run"]
    calls = 0
    for path in sorted((ROOT / "inbox" / "photos").glob("*")):
        if path.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
            continue
        pid = f"inbox-{sources.sha1(path.read_bytes())[:12]}" if hasattr(sources, "sha1") else f"inbox-{path.stem}"
        if pid in idx["photos"] or calls >= budget:
            continue
        gps = sources.exif_gps(path)
        v = vision.analyze(path, pid, client)
        calls += 1
        if gps:
            country, city = photos.city_from_gps(*gps)
            if country:
                v["country"], v["city"] = country, city
        ok, why = vision.judge(v)
        if ok:
            idx["photos"][pid] = vision.to_photo_record(pid, "inbox", v, {"inbox_path": str(path.relative_to(ROOT))})
    svc = sources.drive_service()
    folder = os.environ.get("DRIVE_FOLDER_ID")
    if svc and folder:
        for f in sources.list_drive_photos(svc, folder):
            pid = f"drive-{f['id']}"
            if pid in idx["photos"] or calls >= budget:
                continue
            raw = sources.CACHE / "raw" / pid
            sources.download_drive(svc, f["id"], raw)
            small = sources.normalise_jpeg(raw, sources.CACHE / "photos" / f"{pid}.jpg")
            v = vision.analyze(small, pid, client)
            calls += 1
            loc = (f.get("imageMediaMetadata") or {}).get("location")
            if loc:
                country, city = photos.city_from_gps(loc["latitude"], loc["longitude"])
                if country:
                    v["country"], v["city"] = country, city
            ok, why = vision.judge(v)
            if ok:
                idx["photos"][pid] = vision.to_photo_record(pid, "drive", v, {"drive_id": f["id"]})
    for cat, q in [("people", "business meeting professionals"), ("study", "student studying laptop"), ("books", "open book desk"),
                   ("writing", "writing notebook pen"), ("classroom", "classroom teacher"), ("city", "Mexico City street"),
                   ("architecture", "Madrid architecture"), ("culture", "Seville plaza")]:
        for fn in sources.WEB_SOURCES:
            if calls >= budget:
                break
            for cand in fn(q, 3):
                if cand["id"] in idx["photos"] or calls >= budget:
                    continue
                dest = sources.CACHE / "photos" / f"{cand['id']}.jpg"
                try:
                    sources.normalise_jpeg(sources.download(cand["url"], sources.CACHE / "raw" / cand["id"]), dest)
                    v = vision.analyze(dest, cand["id"], client)
                except Exception as e:  # one bad image must not stop indexing
                    print(f"index: skipped {cand['id']}: {type(e).__name__}: {str(e)[:160]}")
                    continue
                calls += 1
                ok, why = vision.judge(v)
                if ok:
                    idx["photos"][cand["id"]] = vision.to_photo_record(cand["id"], cand["origin"], v, {
                        k: cand[k] for k in ("url", "credit", "license", "attribution_required") if k in cand})
    photos.save_index(idx)
    print(f"indexed {len(idx['photos'])} photos, {calls} vision calls")


def cmd_refresh_token(args):
    import requests
    r = requests.get("https://graph.facebook.com/v21.0/oauth/access_token", params={
        "grant_type": "fb_exchange_token", "client_id": os.environ["META_APP_ID"], "client_secret": os.environ["META_APP_SECRET"],
        "fb_exchange_token": os.environ["META_ACCESS_TOKEN"]}, timeout=30)
    r.raise_for_status()
    new = r.json()["access_token"]
    subprocess.run(["gh", "secret", "set", "META_ACCESS_TOKEN", "--body", new], check=True,
                   env={**os.environ, "GH_TOKEN": os.environ["GH_PAT"]})
    print("token refreshed (value not printed)")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="autopilot")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("draft"); d.add_argument("--days", type=int, default=2); d.add_argument("--no-render", action="store_true")
    r = sub.add_parser("redo"); r.add_argument("--no-render", action="store_true")
    x = sub.add_parser("reset"); x.add_argument("--wipe-index", action="store_true")
    pb = sub.add_parser("publish"); pb.add_argument("--dry-run", action="store_true"); pb.add_argument("--now", action="store_true", help="ignore scheduled times (drain the queue)"); pb.add_argument("--gap", type=int, default=None, help="minimum minutes since the last post")
    sub.add_parser("index"); sub.add_parser("locations"); sub.add_parser("refresh-token")
    c = sub.add_parser("calendar"); c.add_argument("--year", type=int)
    sub.add_parser("boost")
    sub.add_parser("test")
    sub.add_parser("webhook-test")
    sub.add_parser("news-preview")
    a = ap.parse_args(argv)
    if a.cmd == "draft":
        print(json.dumps(pipeline.draft(a.days, render=not a.no_render)))
    elif a.cmd == "redo":
        print(json.dumps(pipeline.redo_unapproved(render=not a.no_render)))
    elif a.cmd == "reset":
        pipeline.reset_everything(a.wipe_index); print("reset done")
    elif a.cmd == "publish":
        print(json.dumps(pipeline.publish_due(dry_run=a.dry_run, ignore_schedule=a.now, gap_minutes=a.gap)))
    elif a.cmd == "index":
        cmd_index(a)
    elif a.cmd == "locations":
        print(json.dumps(locations.lookup_all()))
    elif a.cmd == "refresh-token":
        cmd_refresh_token(a)
    elif a.cmd == "calendar":
        print(calendar.as_markdown(a.year))
    elif a.cmd == "boost":
        print(json.dumps(boost.plan(), indent=2))
    elif a.cmd == "webhook-test":
        from . import publisher
        sample = {"id": "sample", "kind": "carousel", "caption": "Test caption from autopilot", "alt_text": "Test image",
                  "media_urls": ["https://picsum.photos/id/1015/1080/1350.jpg"] * 4, "location_name": "Polanco, Mexico City", "location_id": ""}
        payload = publisher.build_payload(sample)
        payload["is_test"] = True
        print(publisher.send_webhook(payload))
    elif a.cmd == "news-preview":
        import random
        from . import content, news
        stories = news.fetch_stories()
        print(f"{len(stories)} usable stories after filtering")
        for st in stories[:15]:
            print(f"- [{st['source']}] {st['title']}")
        topic = news.pick_story({}, random.Random(), stories)
        if topic:
            plan = {"kind": "reel", "n_slides": 5, "pillar": "news_english", "topic": topic, "region": next(iter(cfg("regions"))),
                    "moment": None}
            try:
                import anthropic
                out = content.llm_content(plan, anthropic.Anthropic())
            except Exception as e:  # show why, then the fallback
                print("writer error:", type(e).__name__, str(e)[:500])
                try:
                    import anthropic
                    m = anthropic.Anthropic().messages.create(model=settings()["text_model"], max_tokens=300,
                                                              messages=[{"role": "user", "content": 'Reply with {"ok": true}'}])
                    print("probe:", m.stop_reason, [(b.type, getattr(b, "text", "")[:200]) for b in m.content])
                except Exception as e2:
                    print("probe error:", type(e2).__name__, str(e2)[:500])
                out = content.generate_content(plan)
            print(json.dumps(out, indent=2, ensure_ascii=False))
    elif a.cmd == "test":
        sys.exit(subprocess.call([sys.executable, "-m", "pytest", "-q", str(ROOT / "tests")]))


if __name__ == "__main__":
    main()
