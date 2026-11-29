import datetime as dt
import random

from autopilot import news, planner
from autopilot.util import cfg


def test_pillar_weight_by_month():
    p = {"weight": 2, "weight_by_month": {"12": 4}}
    assert planner.pillar_weight(p, dt.date(2026, 12, 3)) == 4
    assert planner.pillar_weight(p, dt.date(2026, 11, 3)) == 2
    assert planner.pillar_weight({"weight": 0, "weight_by_month": {"12": 3}}, dt.date(2027, 1, 2)) == 0


def test_new_pillars_only_in_december(monkeypatch):
    monkeypatch.setattr(news, "fetch_stories", lambda timeout=20: [])
    state = {"mix_debt": {}, "pillar_debt": {}, "region_debt": {}, "topic_used": {}, "moment_posts": {}, "moment_week": {}}
    dec = set()
    for d in range(1, 32):
        slots, state = planner.plan_day(dt.date(2026, 12, d), state)
        dec |= {s["pillar"] for s in slots}
    assert {"high_impact", "trending", "news_english"} <= dec
    state = {"mix_debt": {}, "pillar_debt": {}, "region_debt": {}, "topic_used": {}, "moment_posts": {}, "moment_week": {}}
    jan = set()
    for d in range(1, 31):
        slots, state = planner.plan_day(dt.date(2027, 1, d), state)
        jan |= {s["pillar"] for s in slots}
    assert not jan & {"high_impact", "trending", "news_english"}


def test_news_story_picked_and_not_reused(monkeypatch):
    stories = [{"id": "news_a", "source": "BBC News", "title": "Chipmaker shares soar after strong demand for AI servers",
                "summary": "Shares rose sharply.", "url": "https://example.com/a"}]
    state = {}
    t = news.pick_story(state, random.Random(1), stories)
    assert t["live"] == "news" and t["source"]["name"] == "BBC News"
    assert news.pick_story(state, random.Random(1), stories) is None


def test_hard_news_filtered():
    assert news.AVOID.search("Three killed in factory fire")
    assert news.AVOID.search("Election result shakes markets")
    assert not news.AVOID.search("Streaming giant launches cheaper plan with adverts")
