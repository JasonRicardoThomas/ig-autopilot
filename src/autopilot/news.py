"""Fresh news stories for 'English from the news' posts.

Only headlines and the short feed summaries are read. Posts paraphrase them and teach
vocabulary and grammar; no article text is copied. Hard or tragic stories are skipped."""
import hashlib
import re
import xml.etree.ElementTree as ET

import requests

FEEDS = [
    ("BBC News", "https://feeds.bbci.co.uk/news/business/rss.xml"),
    ("BBC News", "https://feeds.bbci.co.uk/news/technology/rss.xml"),
    ("The Guardian", "https://www.theguardian.com/uk/business/rss"),
    ("NPR", "https://feeds.npr.org/1006/rss.xml"),
]

# Stories touching these are not used for a light English lesson.
AVOID = re.compile(
    r"\b(kill\w*|dead|death\w*|die[sd]?|dying|murder\w*|shoot\w*|shot|stab\w*|war|wars|attack\w*|bomb\w*|terror\w*|"
    r"abuse\w*|assault\w*|rape|suicide|crash\w*|disaster|victim\w*|hostage\w*|missile\w*|genocide|famine|"
    r"election\w*|trump|biden|harris|putin|netanyahu|hamas|israel\w*|gaza|ukrain\w*|russia\w*|iran\w*|"
    r"sex\w*|porn\w*|drug\w*|cartel\w*|arrest\w*|jail\w*|prison\w*|court|trial|lawsuit|sued|charged|"
    r"layoff\w*|redundanc\w*|bankrupt\w*|scam\w*|fraud\w*|hack\w*|breach\w*|collaps\w*|tariff\w*|at risk|"
    r"jobs? cuts?|cuts? jobs|strike\w*|recession\w*)\b", re.I)

UA = {"User-Agent": "ig-autopilot/1.0 (https://livinwithme.net)"}


def _text(el, tag):
    x = el.find(tag)
    return re.sub(r"<[^>]+>", "", (x.text or "") if x is not None else "").strip()


def fetch_stories(timeout=20):
    out = []
    for source, url in FEEDS:
        try:
            r = requests.get(url, headers=UA, timeout=timeout)
            r.raise_for_status()
            root = ET.fromstring(r.content)
        except Exception:
            continue
        for item in root.iter("item"):
            title, summary, link = _text(item, "title"), _text(item, "description"), _text(item, "link")
            if not title or not link or len(title) < 25:
                continue
            if AVOID.search(title) or AVOID.search(summary):
                continue
            out.append({"source": source, "title": title, "summary": summary[:400], "url": link,
                        "id": "news_" + hashlib.sha1(link.encode()).hexdigest()[:10]})
    return out


def pick_story(state, rng, stories=None):
    """Return a topic dict for one unused story, or None if no feed could be read."""
    stories = fetch_stories() if stories is None else stories
    used = state.setdefault("news_used", {})
    fresh = [s for s in stories if s["id"] not in used]
    if not fresh:
        return None
    s = rng.choice(fresh[:12])
    used[s["id"]] = s["title"][:80]
    if len(used) > 400:  # keep the state file small
        for k in list(used)[: len(used) - 400]:
            used.pop(k)
    return {"id": s["id"], "title": s["title"], "points": [s["summary"]] if s["summary"] else [],
            "live": "news", "source": {"name": s["source"], "url": s["url"]}}
