"""Daily planning: mix of Reels/carousels/singles, pillars, regions, and max 2 moments per week."""
import datetime as dt
import random
import re

from . import moments as mom
from .util import cfg, read_json, settings, tz, DATA, write_json

STATE_PATH = DATA / "state.json"


def load_state():
    return read_json(STATE_PATH, {"mix_debt": {}, "pillar_debt": {}, "region_debt": {}, "topic_used": {},
                                  "moment_posts": {}, "moment_week": {}, "last_published": None})


def save_state(state):
    write_json(STATE_PATH, state)


def pick_weighted(weights, debt):
    """Deterministic weighted rotation: hits the target mix over time."""
    total = sum(weights.values())
    for k, w in weights.items():
        debt[k] = debt.get(k, 0.0) + w / total
    chosen = max(weights, key=lambda k: (debt[k], k))
    debt[chosen] -= 1.0
    return chosen


def iso_week_key(day):
    y, w, _ = day.isocalendar()
    return f"{y}-W{w:02d}"


def pillar_weight(p, day):
    """A pillar's weight for this month: weight_by_month {"12": 3} overrides weight; 0 switches it off."""
    return float(p.get("weight_by_month", {}).get(str(day.month), p["weight"]))


def pick_topic(pillar, state, day, rng):
    if pillar.get("live") == "news":
        from . import news
        try:
            story = news.pick_story(state, rng)
        except Exception:
            story = None
        if story:
            return story
    used = state["topic_used"]
    topic = fresh_topics(pillar, state, day)
    if not topic:
        return None
    topic = sorted(topic, key=lambda t: (used.get(t["id"], "0000-00-00"), rng.random()))[0]
    used[topic["id"]] = day.isoformat()
    state.setdefault("recent_titles", []).append([day.isoformat(), topic.get("title", "")])
    return topic


STOP = set("a an the and or of to in for with your you on at is are how what not vs it its this that by from them up "
           "english business work like do talk talking sounding without stop mixing write which level "
           "minute minutes speaking say one simple right ask".split()) - {"do"}


def words(title):
    return {w for w in re.findall(r"[a-z']+", (title or "").lower().replace("{city}", "")) if w not in STOP and len(w) > 1}


def similar(a, b):
    """Two titles cover the same idea when most of their key words are shared (e.g. 'Make vs do' / 'Make or do?')."""
    wa, wb = words(a), words(b)
    shared = wa & wb
    return len(shared) >= 2 and len(shared) / min(len(wa), len(wb)) >= 0.5


def fresh_topics(pillar, state, day):
    """Topics not used in the last `topic_cooldown_days` and not too close to anything posted in that window."""
    days = settings().get("topic_cooldown_days", 30)
    cutoff = (day - dt.timedelta(days=days)).isoformat()
    used = state["topic_used"]
    recent = [t for d, t in state.get("recent_titles", []) if d > cutoff]
    return [t for t in pillar["topics"]
            if day.month in t.get("months", range(1, 13))
            and used.get(t["id"], "0000-00-00") <= cutoff and not any(similar(t.get("title", ""), r) for r in recent)]


def slot_times(day, n):
    s = settings()
    times = s["post_times_local"]
    out = []
    for i in range(n):
        hh, mm = map(int, times[i % len(times)].split(":"))
        local = dt.datetime(day.year, day.month, day.day, hh, mm, tzinfo=tz())
        out.append(local.astimezone(dt.timezone.utc).isoformat())
    return out


def plan_day(day, state=None, rng=None, count=None):
    """Return a list of slot plans for `day` and mutate `state`."""
    s = settings()
    state = state if state is not None else load_state()
    rng = rng or random.Random(day.toordinal())
    n = count or s["posts_per_day"]
    pillars = {p["id"]: p for p in cfg("pillars")}
    regions = cfg("regions")
    times = slot_times(day, n)
    week = iso_week_key(day)
    moment_slot = None
    chosen_moment = None
    if state["moment_week"].get(week, 0) < s["moments_per_week"] and day.weekday() in s["moment_weekdays"]:
        for m, window in mom.active_moments(day):
            key = mom.occurrence_key(m, window)
            if state["moment_posts"].get(key, 0) < (4 if m.get("campaign") else 2):
                chosen_moment = (m, window, key)
                moment_slot = min(1, n - 1)
                break
    slots = []
    for i in range(n):
        kind = pick_weighted(s["mix"], state["mix_debt"])
        open_pillars = {p["id"]: w for p in pillars.values() if (w := pillar_weight(p, day)) > 0
                        and (p.get("live") == "news" or fresh_topics(p, state, day))}
        if not open_pillars:  # everything on cooldown: fall back to the normal rotation
            open_pillars = {p["id"]: w for p in pillars.values() if (w := pillar_weight(p, day)) > 0}
        pillar_id = pick_weighted(open_pillars, state["pillar_debt"])
        region_key = pick_weighted({k: v["weight"] for k, v in regions.items()}, state["region_debt"])
        moment = None
        if chosen_moment and i == moment_slot:
            m, window, key = chosen_moment
            if mom.region_ok(m, region_key) or True:
                moment = m
                state["moment_posts"][key] = state["moment_posts"].get(key, 0) + 1
                state["moment_week"][week] = state["moment_week"].get(week, 0) + 1
                if "all" not in m.get("regions", ["all"]) and region_key not in m["regions"]:
                    region_key = m["regions"][0]
        pillar = pillars[pillar_id]
        topic = pick_topic(pillar, state, day, rng)
        if topic is None:  # fallback path: least recently used, ignoring the cooldown
            topic = sorted([t for t in pillar["topics"] if day.month in t.get("months", range(1, 13))] or pillar["topics"], key=lambda t: (state["topic_used"].get(t["id"], "0000-00-00"), rng.random()))[0]
            state["topic_used"][topic["id"]] = day.isoformat()
        place_key = rng.choice(regions[region_key]["places"])
        if kind == "carousel":
            n_slides = rng.choice(s["carousel_sizes"])
        elif kind == "reel":
            n_slides = rng.choice(s["reel_frames"])
        else:
            n_slides = 1
        slots.append({
            "slot": i, "scheduled_for": times[i], "kind": kind, "pillar": pillar_id,
            "topic": topic, "region": region_key, "place": place_key,
            "moment": moment["id"] if moment else None,
            "moment_approx": bool(moment and moment.get("approx")),
            "n_slides": n_slides,
        })
    return slots, state
