"""Nextfit's behavioural insights for the admin view: who the subscribers are, what they actually engage with, and why
they come back or drift away. Read-only, computed from the rows newsletter.py stores (subscribers, briefings,
recommendations, feedback, events); nothing here writes, and nothing is guessed without being labelled as inferred.

Signals and their weights are newsletter.SIGNAL: a click or a view is light; returning to a topic, saving, trying and
adopting are stronger; "not relevant" counts against. Each counts once per project (or topic) per person per day.
A session is a run of a person's activity with no gap over 30 minutes. Rates are shown only with enough behind them
(MIN_N deliveries), so a single click never reads as "100%".
"""
import json
from datetime import timedelta

import tophub as hub
import newsletter as nl

MIN_N = 5          # deliveries needed before a rate is shown
FORECAST_MAX = 400 # active subscribers simulated for the next-edition forecast (each is a read-only pick)
FULL = 3           # picks that make an edition feel complete; fewer is "thin"
# The filters a subscriber set that the forecast lifts one at a time, to see which one leaves their edition short.
RELAX = (("licence", "Allowed at work only", {"licence": "any"}),
         ("setup", "Quick or some setup only", {"setup": "any"}),
         ("sources", "One source only", {"sources": "both"}),
         ("topics", "Their topic picks", None))
GAP = 30 * 60      # seconds between two activities that start a new session
STRONG = ("saved", "tried", "using")


def db():
    return hub.db()


def rate(n, d):
    return round(100 * n / d, 1) if d >= MIN_N else None


def topic_name(tp):
    return hub.TOPIC[tp][2] if tp in hub.TOPIC else tp or "unknown"


def latest_marks(a=None, b=None):
    """The latest mark per person and project (its state), optionally only marks made in [a, b)."""
    cond, args = "", []
    if a:
        cond, args = " WHERE created_at>=? AND created_at<?", [a, b]
    return db().execute(f"""SELECT f.*, i.topic FROM feedback f JOIN (SELECT subscriber_id, item_id, MAX(id) m FROM feedback{cond}
                             GROUP BY subscriber_id, item_id) x ON f.id = x.m LEFT JOIN items i ON i.id = f.item_id""", args).fetchall()


def activity(a, b):
    """Every person's timestamps of activity in [a, b): site signals, briefing clicks and marks."""
    acts = {}
    for r in db().execute("""SELECT subscriber_id sid, at FROM events WHERE kind IN ('visit','view','topic','click') AND subscriber_id IS NOT NULL
                             AND at>=? AND at<?""", (a, b)):
        acts.setdefault(r["sid"], []).append(r["at"])
    for r in db().execute("SELECT subscriber_id sid, created_at at FROM feedback WHERE created_at>=? AND created_at<?", (a, b)):
        acts.setdefault(r["sid"], []).append(r["at"])
    return acts


def sessions_of(times):
    """How many sessions and on how many distinct days, from a list of ISO times."""
    ts = sorted(hub.when(t).timestamp() for t in times)
    n = sum(1 for i, t in enumerate(ts) if i == 0 or t - ts[i - 1] > GAP)
    return n, len({t[:10] for t in times})


def use_name(u):
    return hub.USE[u][1] if u in hub.USE else u or "not set"


def forecast():
    """What every active subscriber's next edition would hold if it went out now (pick_for only reads), and for the ones
    it leaves short, which of their own filters is in the way: each is lifted on its own and the gain counted."""
    pool = nl.qualifying()
    subs = db().execute("""SELECT * FROM subscribers WHERE confirmed_at IS NOT NULL AND newsletter=1 AND unsubscribed_at IS NULL
                           ORDER BY id LIMIT ?""", (FORECAST_MAX,)).fetchall()
    dist, limits, rows = {}, {}, []
    for r in subs:
        sd = {k: r[k] for k in r.keys()}
        cap = nl.MAX_ITEMS.get(sd.get("frequency") or "weekly", 5)
        n = len(nl.pick_for(sd, pool))
        dist[n] = dist.get(n, 0) + 1
        gain = {}
        if n < min(cap, FULL):
            for key, label, change in RELAX:
                if key == "topics":
                    if not json.loads(sd.get("interests") or "[]"):
                        continue
                    alt = {**sd, "interests": json.dumps(list(hub.TOPIC))}
                elif nl.pref(sd, key) == nl.FIT_PREFS[key][0]:
                    continue  # not set: nothing to lift
                else:
                    alt = {**sd, **change}
                more = len(nl.pick_for(alt, pool)) - n
                if more > 0:
                    gain[label] = more
            for label in gain:
                limits[label] = limits.get(label, 0) + 1
        rows.append({"id": r["id"], "persona": r["persona"], "frequency": sd.get("frequency") or "weekly", "picks": n, "cap": cap,
                     "blocker": max(gain, key=gain.get) if gain else None, "gain": max(gain.values()) if gain else 0})
    short = [x for x in rows if x["picks"] < min(x["cap"], FULL)]
    by_freq = {}
    for x in rows:
        f = by_freq.setdefault(x["frequency"], {"people": 0, "picks": 0, "cap": x["cap"]})
        f["people"] += 1
        f["picks"] += x["picks"]
    return {"people": len(rows), "pool": len(pool), "dist": {str(k): dist[k] for k in sorted(dist)},
            "empty": sum(1 for x in rows if x["picks"] == 0), "thin": sum(1 for x in rows if 0 < x["picks"] < min(x["cap"], FULL)),
            "full": sum(1 for x in rows if x["picks"] >= min(x["cap"], FULL)),
            "avg": round(sum(x["picks"] for x in rows) / len(rows), 1) if rows else None,
            "by_frequency": [{"frequency": k, "people": v["people"], "avg": round(v["picks"] / v["people"], 1), "cap": v["cap"]} for k, v in sorted(by_freq.items())],
            "limits": dict(sorted(limits.items(), key=lambda x: -x[1])),
            "short": sorted(short, key=lambda x: (x["picks"], -x["gain"]))[:20], "short_n": len(short), "capped": len(subs) == FORECAST_MAX}, pool


def supply(pool, subs):
    """Demand (people who asked for a topic or a use case) next to supply (projects that qualify for a briefing now)."""
    topics, uses = {}, {}
    for r, it in pool:
        topics[r["topic"]] = topics.get(r["topic"], 0) + 1
        for u in it.get("uses") or []:
            uses[u] = uses.get(u, 0) + 1
    want_t, want_u = {}, {}
    for r in subs.values():
        for tp in json.loads(r["interests"] or "[]"):
            want_t[tp] = want_t.get(tp, 0) + 1
        for u in nl.uses_of(r):
            want_u[u] = want_u.get(u, 0) + 1
    row = lambda name, want, have: {"name": name, "people": want, "projects": have, "per_person": round(have / want, 1) if want else None}
    t = [row(topic_name(tp), want_t.get(tp, 0), topics.get(tp, 0)) for tp in hub.TOPIC if want_t.get(tp) or topics.get(tp)]
    u = [row(use_name(x[0]), want_u.get(x[0], 0), uses.get(x[0], 0)) for x in hub.USES if want_u.get(x[0]) or uses.get(x[0])]
    key = lambda x: (-(x["people"]), x["projects"])
    return {"topics": sorted(t, key=key), "uses": sorted(u, key=key)}


def editions(a, b):
    """The editions that actually went out (or were held, or skipped because nothing qualified) in the range."""
    st, hist, n, items = {}, {}, 0, 0
    for r in db().execute("SELECT status, items FROM briefings WHERE created_at>=? AND created_at<?", (a, b)):
        st[r["status"]] = st.get(r["status"], 0) + 1
        if r["status"] in ("sent", "held"):
            k = str(r["items"] or 0)
            hist[k] = hist.get(k, 0) + 1
            n += 1
            items += r["items"] or 0
    return {"status": st, "items": dict(sorted(hist.items(), key=lambda x: int(x[0]))), "avg_items": round(items / n, 1) if n else None, "out": n}


def report(params):
    a, b, fr, to = nl.day_range(params)
    subs = {r["id"]: r for r in db().execute("SELECT * FROM subscribers WHERE confirmed_at IS NOT NULL")}
    seg = lambda r, k: (r[k] if r and r[k] else "not set")
    recs = db().execute("""SELECT r.*, i.topic, i.name FROM recommendations r LEFT JOIN items i ON i.id = r.item_id
                           WHERE r.created_at>=? AND r.created_at<?""", (a, b)).fetchall()
    marks = {(m["subscriber_id"], m["item_id"]): m for m in latest_marks()}
    marks_in = latest_marks(a, b)
    acts = activity(a, b)
    out = {"range": {"from": fr, "to": to}, "min_n": MIN_N}

    # ---------- the journey: how far the people who registered in the range got ----------
    cohort = [r for r in db().execute("SELECT * FROM subscribers WHERE created_at>=? AND created_at<?", (a, b))]
    ids = [r["id"] for r in cohort]

    def reached(sql):
        if not ids:
            return 0
        return db().execute(sql.format(ids=",".join("?" * len(ids))), ids).fetchone()[0]
    out["journey"] = [
        {"stage": "Registered", "n": len(ids), "def": "Gave an email address (in the range)"},
        {"stage": "Verified", "n": sum(1 for r in cohort if r["confirmed_at"]), "def": "Confirmed it with the emailed code"},
        {"stage": "Onboarded", "n": reached("SELECT COUNT(DISTINCT subscriber_id) FROM events WHERE kind='onboarded' AND subscriber_id IN ({ids})")
            + sum(1 for r in cohort if r["confirmed_at"] and (r["persona"] or r["level"]) and not db().execute(
                "SELECT 1 FROM events WHERE kind='onboarded' AND subscriber_id=?", (r["id"],)).fetchone()),
         "def": "Answered the onboarding questions"},
        {"stage": "Subscribed", "n": reached("SELECT COUNT(DISTINCT subscriber_id) FROM events WHERE kind='subscribe' AND subscriber_id IN ({ids})"), "def": "Turned the briefing on"},
        {"stage": "Received", "n": reached("SELECT COUNT(DISTINCT subscriber_id) FROM recommendations WHERE subscriber_id IN ({ids})"), "def": "Got at least one discovery"},
        {"stage": "Clicked", "n": reached("SELECT COUNT(DISTINCT subscriber_id) FROM events WHERE kind='click' AND subscriber_id IN ({ids})"), "def": "Opened a discovery from a briefing"},
        {"stage": "Explored", "n": reached("SELECT COUNT(DISTINCT subscriber_id) FROM events WHERE kind IN ('view','topic') AND subscriber_id IN ({ids})"), "def": "Viewed projects or topics on the site"},
        {"stage": "Saved or adopted", "n": reached("SELECT COUNT(DISTINCT subscriber_id) FROM feedback WHERE action IN ('saved','tried','using') AND subscriber_id IN ({ids})"),
         "def": "Saved, tried or said they use a project"},
    ]

    # ---------- who they are ----------
    def count_by(key):
        c = {}
        for r in subs.values():
            c[seg(r, key)] = c.get(seg(r, key), 0) + 1
        return c
    declared = {}
    for r in subs.values():
        for tp in json.loads(r["interests"] or "[]"):
            declared[tp] = declared.get(tp, 0) + 1
    out["audience"] = {"total": len(subs), "persona": count_by("persona"), "level": count_by("level"),
                       "frequency": {k: v for k, v in count_by("frequency").items()},
                       "persona_level": [{"persona": p, "level": l, "n": sum(1 for r in subs.values() if seg(r, "persona") == p and seg(r, "level") == l)}
                                         for p in sorted({seg(r, "persona") for r in subs.values()}) for l in sorted({seg(r, "level") for r in subs.values()})],
                       "declared_topics": {topic_name(k): v for k, v in sorted(declared.items(), key=lambda x: -x[1])}}

    # ---------- engagement by segment: what each persona, level and frequency does with what it receives ----------
    def outcome(rows):
        d = len(rows)
        clicked = sum(1 for r in rows if r["clicked_at"])
        m = [marks.get((r["subscriber_id"], r["item_id"])) for r in rows]
        saved = sum(1 for x in m if x and x["action"] == "saved")
        adopted = sum(1 for x in m if x and x["action"] in ("tried", "using"))
        nr = sum(1 for x in m if x and x["action"] == "not_relevant")
        return {"delivered": d, "click_rate": rate(clicked, d), "save_rate": rate(saved, d), "adopt_rate": rate(adopted, d), "not_relevant_rate": rate(nr, d),
                "clicks": clicked, "saved": saved, "adopted": adopted, "not_relevant": nr}

    def by(key):
        groups = {}
        for r in recs:
            groups.setdefault(seg(subs.get(r["subscriber_id"]), key), []).append(r)
        rows = []
        for k, rs in sorted(groups.items()):
            people = {r["subscriber_id"] for r in rs}
            sess = [sessions_of(acts.get(p, []))[0] for p in people]
            rows.append({"segment": k, "people": len(people), "sessions_per_person": round(sum(sess) / len(sess), 1) if sess else 0, **outcome(rs)})
        return rows
    out["segments"] = {"persona": by("persona"), "level": by("level"), "frequency": by("frequency")}
    groups = {}
    for r in recs:
        for u in nl.uses_of(subs.get(r["subscriber_id"]) or {"uses": None}) or ["not set"]:
            groups.setdefault(use_name(u) if u != "not set" else u, []).append(r)
    out["segments"]["use"] = [{"segment": k, "people": len({r["subscriber_id"] for r in rs}), **outcome(rs)} for k, rs in sorted(groups.items())]

    # ---------- will the next edition be full? supply against demand ----------
    out["forecast"], pool = forecast()
    out["supply"] = supply(pool, subs)
    out["editions"] = editions(a, b)

    # ---------- topics: declared, delivered, and what people actually did ----------
    topic_rows = {}
    for tp in hub.TOPIC:
        topic_rows[tp] = {"topic": topic_name(tp), "declared": declared.get(tp, 0), "views": 0, "explored": 0, "observed": 0, "growing": 0, "ignored": 0}
    for r in db().execute("""SELECT e.kind, e.detail, i.topic, COUNT(*) n FROM events e LEFT JOIN items i ON i.id = e.item_id
                             WHERE e.kind IN ('view','topic') AND e.at>=? AND e.at<? GROUP BY e.kind, e.detail, i.topic""", (a, b)):
        tp = r["detail"] if r["kind"] == "topic" else r["topic"]
        if tp in topic_rows:
            topic_rows[tp]["explored" if r["kind"] == "topic" else "views"] += r["n"]
    per_topic_recs = {}
    for r in recs:
        per_topic_recs.setdefault(r["topic"], []).append(r)
    people_obs = {sid: nl.observed(sid) for sid in subs}
    for sid, obs in people_obs.items():
        dec = set(json.loads(subs[sid]["interests"] or "[]"))
        grow = nl.emerging(obs, dec)
        delivered_by_topic = {}
        for r in db().execute("SELECT i.topic, COUNT(*) n FROM recommendations r JOIN items i ON i.id=r.item_id WHERE r.subscriber_id=? GROUP BY i.topic", (sid,)):
            delivered_by_topic[r["topic"]] = r["n"]
        for tp, o in obs.items():
            if tp in topic_rows and o["score"] >= 3:
                topic_rows[tp]["observed"] += 1
        for tp in grow:
            if tp in topic_rows:
                topic_rows[tp]["growing"] += 1
        for tp in dec:
            if tp in topic_rows and delivered_by_topic.get(tp, 0) >= 3 and obs.get(tp, {}).get("score", 0) <= 0:
                topic_rows[tp]["ignored"] += 1
    out["topics"] = sorted(({**row, **outcome(per_topic_recs.get(tp, []))} for tp, row in topic_rows.items()),
                           key=lambda x: -(x["declared"] + x["observed"] + x["delivered"] + x["views"]))

    # ---------- which topics attract each persona (observed signals in the range, weighted) ----------
    pt = {}
    seen = set()
    for r in db().execute("""SELECT e.subscriber_id sid, e.kind, e.item_id, e.detail, substr(e.at,1,10) day, i.topic FROM events e
                             LEFT JOIN items i ON i.id=e.item_id WHERE e.kind IN ('click','view','topic') AND e.at>=? AND e.at<?
                             AND e.subscriber_id IS NOT NULL""", (a, b)):
        tp = r["detail"] if r["kind"] == "topic" else r["topic"]
        key = (r["sid"], r["kind"] == "topic", r["item_id"] or tp, r["day"])
        if tp not in hub.TOPIC or key in seen or r["sid"] not in subs:
            continue
        seen.add(key)
        p = seg(subs[r["sid"]], "persona")
        pt.setdefault(p, {}).setdefault(tp, 0.0)
        pt[p][tp] += nl.SIGNAL[r["kind"]]
    for m in marks_in:
        if m["subscriber_id"] in subs and m["topic"] in hub.TOPIC and m["action"] != "cleared":
            p = seg(subs[m["subscriber_id"]], "persona")
            w = nl.WRONG_TOPIC if m["reason"] == "wrong_topic" else nl.SIGNAL[m["action"]]
            pt.setdefault(p, {}).setdefault(m["topic"], 0.0)
            pt[p][m["topic"]] += w
    out["persona_topics"] = [{"persona": p, "top": [{"topic": topic_name(tp), "score": round(v, 1)} for tp, v in sorted(t.items(), key=lambda x: -x[1]) if v > 0][:4],
                              "avoid": [topic_name(tp) for tp, v in t.items() if v < 0]} for p, t in sorted(pt.items())]

    # ---------- which discoveries lead somewhere ----------
    per_item = {}
    for r in recs:
        x = per_item.setdefault(r["item_id"], {"item": r["item_id"], "name": r["name"] or r["item_id"], "topic": topic_name(r["topic"]), "rows": []})
        x["rows"].append(r)
    items = []
    for x in per_item.values():
        o = outcome(x.pop("rows"))
        items.append({**x, **o, "value": o["clicks"] + 3 * o["saved"] + 4.5 * o["adopted"] - 3 * o["not_relevant"]})
    out["discoveries"] = {"best": sorted(items, key=lambda x: -x["value"])[:8], "worst": sorted((i for i in items if i["not_relevant"]), key=lambda x: -x["not_relevant"])[:5]}

    # ---------- why people say no ----------
    reasons, by_persona, by_level = {}, {}, {}
    for m in marks_in:
        if m["action"] != "not_relevant":
            continue
        k = m["reason"] or "no reason given"
        reasons[k] = reasons.get(k, 0) + 1
        s = subs.get(m["subscriber_id"])
        by_persona.setdefault(seg(s, "persona"), {}).setdefault(k, 0)
        by_persona[seg(s, "persona")][k] += 1
        by_level.setdefault(seg(s, "level"), {}).setdefault(k, 0)
        by_level[seg(s, "level")][k] += 1
    notes = [m["note"] for m in marks_in if m["action"] == "not_relevant" and m["note"]][:10]
    out["rejections"] = {"reasons": reasons, "by_persona": by_persona, "by_level": by_level, "notes": notes}

    # ---------- coming back, and drifting away ----------
    active_now = [r for r in subs.values() if r["newsletter"] and not r["unsubscribed_at"]]
    month = hub.iso(hub.now() - timedelta(days=30))
    returning = sum(1 for sid, t in acts.items() if sessions_of(t)[1] >= 2)
    repeat = db().execute("""SELECT COUNT(*) FROM (SELECT subscriber_id FROM events WHERE kind='click' AND briefing_id IS NOT NULL AND at>=? AND at<?
                             GROUP BY subscriber_id HAVING COUNT(DISTINCT briefing_id) >= 2)""", (a, b)).fetchone()[0]
    drifting = []
    for r in active_now:
        got = db().execute("SELECT COUNT(*) FROM briefings WHERE subscriber_id=? AND status IN ('sent','held') AND created_at>=?", (r["id"], month)).fetchone()[0]
        did = db().execute("SELECT COUNT(*) FROM events WHERE subscriber_id=? AND kind IN ('click','view','topic','visit') AND at>=?", (r["id"], month)).fetchone()[0] + \
            db().execute("SELECT COUNT(*) FROM feedback WHERE subscriber_id=? AND created_at>=?", (r["id"], month)).fetchone()[0]
        if got >= 2 and not did:
            drifting.append({"id": r["id"], "persona": r["persona"], "frequency": r["frequency"], "editions": got})
    unsubs = []
    for r in db().execute("SELECT * FROM events WHERE kind='unsubscribe' AND at>=? AND at<?", (a, b)):
        d = json.loads(r["detail"]) if r["detail"] and r["detail"][:1] == "{" else {"how": r["detail"]}
        got = db().execute("SELECT COUNT(*) FROM briefings WHERE subscriber_id=? AND status IN ('sent','held') AND created_at<=?", (r["subscriber_id"], r["at"])).fetchone()[0]
        unsubs.append({"reason": d.get("reason") or "no reason given", "editions_before": got})
    unsub_reasons = {}
    for u in unsubs:
        unsub_reasons[u["reason"]] = unsub_reasons.get(u["reason"], 0) + 1
    out["retention"] = {
        "active": len(active_now), "with_activity": len(acts), "returning": returning, "repeat_clickers": repeat,
        "drifting": drifting[:20], "drifting_n": len(drifting),
        "unsubscribes": len(unsubs), "unsub_reasons": unsub_reasons,
        "editions_before_unsub": round(sum(u["editions_before"] for u in unsubs) / len(unsubs), 1) if unsubs else None,
    }

    # ---------- from the email to the site ----------
    clicks = db().execute("SELECT subscriber_id, item_id, briefing_id, at FROM events WHERE kind='click' AND at>=? AND at<?", (a, b)).fetchall()
    further = after_mark = 0
    for c in clicks:
        end = hub.iso(hub.when(c["at"]) + timedelta(minutes=nl.ARRIVAL_MIN))
        if db().execute("""SELECT 1 FROM events WHERE subscriber_id=? AND kind IN ('view','topic') AND at>? AND at<=? AND COALESCE(item_id,'')!=?""",
                        (c["subscriber_id"], c["at"], end, c["item_id"])).fetchone():
            further += 1
        if db().execute("SELECT 1 FROM feedback WHERE subscriber_id=? AND action IN ('saved','tried','using') AND created_at>=? AND created_at<=?",
                        (c["subscriber_id"], c["at"], end)).fetchone():
            after_mark += 1
    delivered = len(recs)
    out["email_to_site"] = {"delivered": delivered, "arrivals": len(clicks), "unique_clicks": sum(1 for r in recs if r["clicked_at"]),
                            "click_rate": rate(sum(1 for r in recs if r["clicked_at"]), delivered),
                            "explored_further": further, "explored_rate": round(100 * further / len(clicks), 1) if len(clicks) >= MIN_N else None,
                            "saved_after": after_mark, "saved_rate": round(100 * after_mark / len(clicks), 1) if len(clicks) >= MIN_N else None}

    # ---------- what changed ----------
    changes = {"persona": {}, "level": {}, "frequency": {}, "interests_added": {}, "interests_removed": {}}
    for r in db().execute("SELECT kind, detail FROM events WHERE kind IN ('prefs','frequency') AND at>=? AND at<?", (a, b)):
        d = json.loads(r["detail"]) if r["detail"] and r["detail"][:1] == "{" else {}
        if r["kind"] == "frequency" and "from" in d:
            k = f"{d['from']} → {d['to']}"
            changes["frequency"][k] = changes["frequency"].get(k, 0) + 1
        for f in ("persona", "level"):
            if isinstance(d.get(f), dict):
                k = f"{d[f]['from'] or 'not set'} → {d[f]['to']}"
                changes[f][k] = changes[f].get(k, 0) + 1
        if isinstance(d.get("interests"), dict):
            old, new = set(d["interests"]["from"] or []), set(d["interests"]["to"] or [])
            for tp in new - old:
                changes["interests_added"][topic_name(tp)] = changes["interests_added"].get(topic_name(tp), 0) + 1
            for tp in old - new:
                changes["interests_removed"][topic_name(tp)] = changes["interests_removed"].get(topic_name(tp), 0) + 1
    out["changes"] = changes

    # ---------- the trend, week by week ----------
    weeks = []
    start = hub.when(a)
    while start < hub.when(b):
        end = min(start + timedelta(days=7), hub.when(b))
        x, y = hub.iso(start), hub.iso(end)
        weeks.append({"week": x[:10],
                      "active_people": len([1 for t in activity(x, y).values() if t]),
                      "delivered": db().execute("SELECT COUNT(*) FROM recommendations WHERE created_at>=? AND created_at<?", (x, y)).fetchone()[0],
                      "clicks": db().execute("SELECT COUNT(*) FROM events WHERE kind='click' AND at>=? AND at<?", (x, y)).fetchone()[0],
                      "strong": db().execute("SELECT COUNT(*) FROM feedback WHERE action IN ('saved','tried','using') AND created_at>=? AND created_at<?", (x, y)).fetchone()[0]})
        start = end
    out["weeks"] = weeks
    out["takeaways"] = takeaways(out)
    return out


def takeaways(o):
    """Plain sentences from the numbers, only where enough is behind them, most urgent first: {"level": act | watch |
    good | info, "text"}. "act" names something to change; "watch" a pattern worth keeping an eye on."""
    t = []
    f = o.get("forecast") or {}
    if f.get("people"):
        if f["empty"] or f["thin"]:
            top = next(iter(f["limits"]), None)
            t.append({"level": "act", "text": f"If editions went out now, {f['empty']} of {f['people']} active subscribers would get nothing and {f['thin']} fewer than {FULL} picks"
                      + (f"; the filter most in the way is “{top}” ({f['limits'][top]} people)." if top else "; there are simply too few new “Worth it” projects in their topics.")})
        else:
            t.append({"level": "good", "text": f"Every active subscriber's next edition would carry {FULL} or more picks (about {f['avg']} on average)."})
    sup = (o.get("supply") or {}).get("topics") or []
    gaps = [x for x in sup if x["people"] >= 2 and (x["per_person"] or 0) < 1]
    if gaps:
        t.append({"level": "act", "text": "Wanted but short of new “Worth it” projects: " + ", ".join(f"{x['name']} ({x['people']} people, {x['projects']} projects)" for x in gaps[:3])
                  + ". More reviews in these topics fill those editions."})
    ugaps = [x for x in (o.get("supply") or {}).get("uses") or [] if x["people"] >= 2 and x["projects"] < 3]
    if ugaps:
        t.append({"level": "watch", "text": "Use cases with few fresh matches: " + ", ".join(f"{x['name']} ({x['projects']})" for x in ugaps[:3]) + "."})
    ed = o.get("editions") or {}
    if ed.get("status", {}).get("skipped"):
        t.append({"level": "watch", "text": f"{ed['status']['skipped']} edition(s) were skipped in this range because nothing qualified for the person."})
    jr = [j for j in o.get("journey") or [] if j["n"]]
    if len(jr) >= 3 and jr[0]["n"] >= MIN_N:
        drops = [(jr[i]["stage"], jr[i + 1]["stage"], 1 - jr[i + 1]["n"] / jr[i]["n"]) for i in range(len(jr) - 1) if jr[i]["n"] and jr[i + 1]["n"] <= jr[i]["n"]]
        a, b, d = max(drops, key=lambda x: x[2]) if drops else ("", "", 0)
        if d >= 0.3:
            t.append({"level": "watch", "text": f"The biggest drop in the journey is from {a.lower()} to {b.lower()}: {round(100 * d)}% stop there."})
    lv = [x for x in o["segments"]["level"] if x["click_rate"] is not None]
    if len(lv) >= 2:
        best = max(lv, key=lambda x: (x["save_rate"] or 0) + (x["click_rate"] or 0))
        t.append({"level": "info", "text": f"“{best['segment']}” explanations engage best: {best['click_rate']}% of their discoveries are opened, {best['save_rate'] or 0}% saved."})
    for p in o["persona_topics"]:
        if p["top"] and p["persona"] != "not set":
            t.append({"level": "info", "text": f"{p['persona'].capitalize()}s engage most with {', '.join(x['topic'] for x in p['top'][:2])}."})
    grow = [x for x in o["topics"] if x["growing"]]
    if grow:
        t.append({"level": "info", "text": "Inferred: " + ", ".join(f"{x['growing']} {'person' if x['growing'] == 1 else 'people'} exploring {x['topic']} without having picked it" for x in grow[:3]) + "."})
    ign = [x for x in o["topics"] if x["ignored"]]
    if ign:
        t.append({"level": "watch", "text": "Picked but ignored: " + ", ".join(f"{x['topic']} ({x['ignored']})" for x in ign[:3]) + "."})
    r = o["rejections"]["reasons"]
    if sum(r.values()) >= 3:
        k = max(r, key=r.get)
        t.append({"level": "watch", "text": f"The most common reason to dismiss a discovery: {k.replace('_', ' ')} ({r[k]} of {sum(r.values())})."})
    if o["retention"]["drifting_n"]:
        t.append({"level": "act", "text": f"{o['retention']['drifting_n']} active subscriber(s) got two or more briefings in 30 days without opening anything."})
    order = {"act": 0, "watch": 1, "good": 2, "info": 3}
    return sorted(t, key=lambda x: order[x["level"]]) or [{"level": "info", "text": "Not enough activity yet to say anything with confidence."}]


def person(sid):
    """One person's declared preferences next to their observed behaviour (facts) and what that suggests (inferred)."""
    s = db().execute("SELECT * FROM subscribers WHERE id=?", (sid,)).fetchone()
    if not s:
        return None
    obs = nl.observed(sid)
    dec = json.loads(s["interests"] or "[]")
    grow = nl.emerging(obs, set(dec))
    times = [r["at"] for r in db().execute("SELECT at FROM events WHERE subscriber_id=? AND kind IN ('visit','view','topic','click')", (sid,))]
    times += [r["created_at"] for r in db().execute("SELECT created_at FROM feedback WHERE subscriber_id=?", (sid,))]
    n_sessions, days = sessions_of(times) if times else (0, 0)
    got = db().execute("SELECT COUNT(*) FROM briefings WHERE subscriber_id=? AND status IN ('sent','held')", (sid,)).fetchone()[0]
    opened = db().execute("SELECT COUNT(DISTINCT briefing_id) FROM events WHERE subscriber_id=? AND kind='click' AND briefing_id IS NOT NULL", (sid,)).fetchone()[0]
    return {
        "declared": [topic_name(tp) for tp in dec] or ["everything that suits their persona"],
        "observed": [{"topic": topic_name(tp), "score": o["score"], "items": o["items"], "strong": o["strong"], "days": o["days"], "declared": tp in dec}
                     for tp, o in sorted(obs.items(), key=lambda x: -x[1]["score"])],
        "inferred": [topic_name(tp) for tp in grow],
        "ignored": [topic_name(tp) for tp in dec if obs.get(tp, {}).get("score", 0) <= 0 and db().execute(
            "SELECT COUNT(*) FROM recommendations r JOIN items i ON i.id=r.item_id WHERE r.subscriber_id=? AND i.topic=?", (sid, tp)).fetchone()[0] >= 3],
        "sessions": n_sessions, "active_days": days, "last_active": max(times) if times else None,
        "editions": got, "editions_opened": opened,
    }
