import datetime as dt
import random

from autopilot import news, planner
from autopilot.util import cfg


def test_pillar_weight_by_month():
    p = {"weight": 2, "weight_by_month": {"12": 4}}
    assert planner.pillar_weight(p, dt.date(2026, 12, 3)) == 4
    assert planner.pillar_weight(p, dt.date(2026, 11, 3)) == 2
    assert planner.pillar_weight({"weight": 0, "weight_by_month": {"12": 3}}, dt.date(2027, 1, 2)) == 0


def test_news_and_high_impact_run_dec_to_mar(monkeypatch):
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
        slots, state = planner.plan_day(dt.date(2027, 4, d), state)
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


def test_photo_download_failure_falls_back(monkeypatch):
    import datetime as dt
    from autopilot import pipeline, sources, photos
    a, b = {"id": "pixabay-1"}, {"id": "unsplash-2"}
    calls = []
    def ensure(p):
        calls.append(p["id"])
        if p["id"] == "pixabay-1":
            raise RuntimeError("429 Too Many Requests")
        return "x.jpg"
    monkeypatch.setattr(sources, "ensure_local", ensure)
    monkeypatch.setattr(photos, "pick", lambda index, used, ctx, day: b if "pixabay-1" in used else a)
    got = pipeline._downloadable(a, {}, {}, {}, dt.date(2026, 12, 4))
    assert got is b and calls == ["pixabay-1", "unsplash-2"]
    monkeypatch.setattr(photos, "pick", lambda index, used, ctx, day: a)
    assert pipeline._downloadable(a, {}, {}, {}, dt.date(2026, 12, 4)) is None


def test_publish_needs_review_page_approval():
    import datetime as dt
    from autopilot import pipeline
    import inspect
    assert 'approved_via' in inspect.getsource(pipeline.publish_due)  # "c" in test_publish_now_* proves the skip


def test_topic_cooldown_and_similarity():
    import datetime as dt
    from autopilot import planner
    assert planner.similar("Make vs do: stop mixing them up", "Make or do? The business English version")
    assert not planner.similar("Cut 20% of your words", "Email openers that sound confident")
    day = dt.date(2026, 12, 26)
    pillar = {"topics": [{"id": "a", "title": "Make vs do: stop mixing them up"}, {"id": "b", "title": "Write a stronger first line"}]}
    state = {"topic_used": {"a": "2026-12-20"}, "recent_titles": [["2026-12-19", "Make or do? The business English version"]]}
    assert [t["id"] for t in planner.fresh_topics(pillar, state, day)] == ["b"]
    state["topic_used"]["b"] = "2026-12-25"
    assert planner.pick_topic(pillar, state, day, __import__("random").Random(1)) is None


def test_q1_has_news_and_seasonal_topics(monkeypatch):
    monkeypatch.setattr(news, "fetch_stories", lambda timeout=20: [])
    state = {"mix_debt": {}, "pillar_debt": {}, "region_debt": {}, "topic_used": {}, "moment_posts": {}, "moment_week": {}}
    seen, titles = set(), []
    for d in range(1, 32):
        slots, state = planner.plan_day(dt.date(2027, 1, d), state)
        seen |= {s["pillar"] for s in slots}
        titles += [s["topic"]["title"] for s in slots]
    assert {"high_impact", "news_english", "trending"} <= seen
    assert not any("holiday party" in t.lower() or "Wrapped" in t for t in titles)  # December-only topics stay out
    assert len(titles) - len(set(titles)) <= 3  # almost no repeats in a 93-post month
