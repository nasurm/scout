"""The tophub's rules and its catalog, without the network: python3 test_tophub.py"""
import os, struct, tempfile

os.environ["STATE_DIRECTORY"] = tempfile.mkdtemp()
import tophub


def repo(name="tool", owner="someone", desc="A small tool", lang="Python", lic="MIT", topics=(), size=500, **kw):
    return {"name": name, "full_name": f"{owner}/{name}", "html_url": f"https://github.com/{owner}/{name}", "owner": {"login": owner},
            "description": desc, "language": lang, "license": {"spdx_id": lic} if lic else None, "topics": list(topics), "size": size,
            "created_at": tophub.iso(tophub.now() - __import__("datetime").timedelta(days=20)), "pushed_at": tophub.iso(tophub.now()), "stargazers_count": 100, **kw}


# lures: paid software "for free", and brand names in a stranger's repo
assert tophub.lure(repo("microsoft-visio-orveven", desc="Diagramming tools"))
assert tophub.lure(repo("tableau-desktop-win", desc="Tableau for Windows 10/11", lang=None, lic=None))
assert tophub.lure(repo("thing", desc="Get the full version, free download"))
assert not tophub.lure(repo("vscode", owner="microsoft", desc="Editor"))
assert not tophub.lure(repo("agent", desc="A coding agent"))

# descriptions the page can show
assert tophub.latin("Hello world") and tophub.latin("واجهة عربية")
assert not tophub.latin("词光 词汇 学习")

# the owner's projects, for the office
assert tophub.projects_for("Self-hosted options trading terminal with backtest trading")[0] == "Preddy"
assert tophub.projects_for("Nothing in common") == []
assert tophub.ours("Preddy (sharper market and news reads)") == "Preddy"
assert tophub.ours("WhatAuto: automate phone replies") == "WhatAuto: automate phone replies"
assert tophub.ours("none of them") == ""

# licences
assert tophub.licence_of("MIT") == ("MIT", "open")
assert tophub.licence_of("NOASSERTION") == ("Custom licence", "other")
assert tophub.licence_of("") == ("No licence", "none")
assert tophub.licence_of("apache-2.0") == ("APACHE-2.0", "open")

# rows from both sources
gh = tophub.gh_row(repo(stargazers_count=5000), "ai", "proven")
assert gh["id"] == "gh:someone/tool" and gh["licence_kind"] == "open" and gh["source"] == "github"
hf = tophub.hf_row({"id": "org/model-GGUF", "likes": 900, "downloads": 12000, "pipeline_tag": "text-to-image", "tags": ["license:apache-2.0"],
                   "createdAt": tophub.iso(tophub.now()), "siblings": [{"rfilename": "model-Q4.gguf"}]}, "model")
assert hf["id"] == "hf:org/model-GGUF" and hf["topic"] == "creative" and hf["kind"] == "rising" and "gguf" in hf["tags"].split()
ds = tophub.hf_row({"id": "org/data", "likes": 5, "tags": [], "createdAt": "2025-01-01T00:00:00Z"}, "dataset")
assert ds["topic"] == "data" and ds["url"] == "https://huggingface.co/datasets/org/data" and ds["kind"] == "proven"

# verdicts: "worth it" only ever from a full review; abandoned is "not"
assert tophub.verdict_rule(gh)[0] == "maybe"
assert tophub.verdict_rule({**gh, "pushed": "2024-01-01"})[0] == "not"
assert tophub.too_big({"params": 7.6e11}, {"verdict": "worth"})["verdict"] == "maybe"
assert tophub.too_big({"params": 8e9}, {"verdict": "worth"}) == {}

# commands: only real lines from the README's code blocks; no checks, logins, placeholders or half lines
text = ("```bash\n$ git clone https://github.com/a/b.git\ncd b && cp -r x y \\\n  more\ndocker --version\n"
        "npm login --registry=x\nnpm install\nnpm run dev\nexport KEY=<your-key>\ncurl -H 'Authorization: Bearer $token' http://127.0.0.1:9/x\n```")
assert tophub.readme_commands(text) == ["git clone https://github.com/a/b.git", "npm install", "npm run dev"], tophub.readme_commands(text)
it = {"name": "a/b", "source": "github", "sort": "repo", "lang": "Go", "tags": ""}
lines, note = tophub.run_lines(it, set(), ["npm install", "cd my-app", "npm run dev"])
assert lines == ["git clone https://github.com/a/b.git", "cd b", "npm install", "npm run dev"] and note == "From its README."
assert tophub.run_lines(it, set(), ["pip install b"])[0] == ["pip install b"]
assert tophub.run_from_files(it, {"compose.yaml", "Dockerfile"})[0][-1] == "docker compose up -d"
assert tophub.run_from_files({**it, "lang": None}, set())[0] == []
# Hugging Face: Ollama for GGUF, hf download otherwise, the Space's app, the dataset's files
assert tophub.run_from_files({"name": "org/m-GGUF", "source": "huggingface", "sort": "model", "tags": "gguf"}, set())[0] == ["ollama run hf.co/org/m-GGUF"]
assert tophub.run_from_files({"name": "org/m", "source": "huggingface", "sort": "model", "tags": ""}, set())[0][-1].startswith("hf download org/m")
assert tophub.run_from_files({"name": "org/s", "source": "huggingface", "sort": "space", "tags": ""}, set())[0][0] == "git clone https://huggingface.co/spaces/org/s"
assert "--repo-type dataset" in tophub.run_from_files({"name": "org/d", "source": "huggingface", "sort": "dataset", "tags": ""}, set())[0][-1]
assert tophub.PIPED.search("curl -fsSL https://x/install.sh | sh") and not tophub.usable("curl x | sudo tee /etc/a >")

# the catalog: it only grows, search finds by words, cards keep their review
tophub.start_lookup = lambda q, addr: None  # no network in tests
tophub.setup()
with tophub.lock:
    assert tophub.upsert(gh, tophub.iso(tophub.now())) is True
    assert tophub.upsert({**gh, "stars": 5100}, tophub.iso(tophub.now())) is False  # a project seen again is refreshed, not added
    tophub.upsert(hf, tophub.iso(tophub.now()))
    tophub.db().commit()
assert tophub.overview()["total"] == 2 and tophub.overview()["huggingface"] == 1
assert tophub.feed({"q": "small tool"}, "test")["items"][0]["id"] == "gh:someone/tool"
assert tophub.feed({"source": "huggingface"})["total"] == 1
assert tophub.feed({"topic": "ai"})["items"][0]["stars"] == 5100
assert tophub.item("hf:org/model-GGUF")["run"] == []  # not read yet: no command until it is
assert tophub.fts_query('C++ "quotes" -x') == '"c"* "quotes"* "x"*'

# ---------- briefings (newsletter.py): accounts, matching, delivery and feedback ----------
import base64, hmac as _hmac, hashlib, json, struct, time
import newsletter as nl
from datetime import timedelta

assert nl.norm_email("  A@Example.COM ") == "a@example.com" and nl.norm_email("nope") == "" and nl.norm_email("a@b") == ""
assert nl.clean_prefs({"persona": "hacker", "interests": ["ai", "ai", "nope"], "level": "simple", "frequency": "hourly"}) == {"interests": ["ai"], "level": "simple"}
t = nl.token({"s": 1, "i": "gh:a/b", "a": "tried"}, 90)
assert nl.read_token(t)["i"] == "gh:a/b" and nl.read_token(t[:-2] + "xx") is None and nl.read_token("junk") is None
assert nl.read_token(nl.token({"s": 1, "a": "unsub"}, -1)) is None  # expired
# authenticator codes (RFC 6238), as an app would show them
sec = base64.b32encode(b"12345678901234567890").decode()
h = _hmac.new(b"12345678901234567890", struct.pack(">Q", int(time.time() // 30)), hashlib.sha1).digest()
o = h[-1] & 15
assert nl.totp_ok(sec, f"{(struct.unpack('>I', h[o:o + 4])[0] & 0x7FFFFFFF) % 1000000:06d}") and not nl.totp_ok(sec, "000000x") and not nl.totp_ok("", "123456")

# sign-in codes: hashed, used once, five wrong tries at most; the onboarding answers arrive with the confirmation
nl.DEV = True
sent = {}
nl.print = lambda s, **k: sent.update(json.loads(s)) if s.startswith("{") else None  # the dev code goes to the log
assert nl.request_code("x@y.co", {"persona": "founder", "interests": ["biz", "ai"], "level": "simple", "newsletter": True, "frequency": "weekly"}, "t")[0] == 200
assert tophub.db().execute("SELECT confirmed_at FROM subscribers WHERE email='x@y.co'").fetchone()[0] is None  # pending
assert nl.verify_code("x@y.co", "000000" if sent["code"] != "000000" else "111111") is None
sid, new = nl.verify_code("x@y.co", sent["code"])
assert new and nl.verify_code("x@y.co", sent["code"]) is None  # used up
me = nl.public_sub(nl.subscriber(sid))
assert me["persona"] == "founder" and me["interests"] == ["biz", "ai"] and me["newsletter"] and me["frequency"] == "weekly"

# the catalog: three reviewed "Worth it" projects, one "Maybe", one old discovery
def reviewed(iid, topic, verdict="worth", seen_days=1, effort="easy"):
    with tophub.lock:
        tophub.upsert({**gh, "id": iid, "name": iid[3:], "topic": topic}, tophub.iso(tophub.now() - timedelta(days=seen_days)))
        card = {"what": "Does a thing.", "who": "Small teams", "business": "Saves time. Also money.", "technical": "Python.", "effort": effort,
                "verdict": verdict, "reason": "Solid.", "run": ["pip install x"], "run_note": "", "ours": ""}
        tophub.db().execute("UPDATE items SET card=?, verdict=?, worded_at=?, first_seen=? WHERE id=?",
                            (json.dumps(card), verdict, tophub.iso(tophub.now()), tophub.iso(tophub.now() - timedelta(days=seen_days)), iid))
        tophub.db().commit()
reviewed("gh:o/biz1", "biz"); reviewed("gh:o/ai1", "ai"); reviewed("gh:o/ai2", "ai", effort="hard")
reviewed("gh:o/biz-maybe", "biz", verdict="maybe"); reviewed("gh:o/biz-old", "biz", seen_days=60); reviewed("gh:o/web1", "web")
picked = [it["id"] for _, it in nl.pick_for(nl.subscriber(sid))]
assert set(picked) == {"gh:o/biz1", "gh:o/ai1", "gh:o/ai2"}, picked  # worth it, new, in their interests only
assert picked.index("gh:o/ai1") < picked.index("gh:o/ai2")  # a founder leans away from hard setups

# the same review at three levels; the verdict and its reason never change
simple, technical = nl.explain(tophub.item("gh:o/ai1"), "simple"), nl.explain(tophub.item("gh:o/ai1"), "technical")
assert len(simple) < len(technical) and not any(k == "Try it" for k, _ in simple) and any(k == "Technical fit" for k, _ in technical)

# feedback: acted-on projects are never recommended; "too advanced" pushes hard setups down
assert nl.record_feedback(sid, "gh:o/biz1", "tried") and not nl.record_feedback(sid, "gh:o/biz1", "bogus")
assert nl.record_feedback(sid, "gh:o/ai2", "not_relevant", "too_advanced", " too  much ")
assert nl.item_states(sid)["gh:o/ai2"]["note"] == "too much"
assert [it["id"] for _, it in nl.pick_for(nl.subscriber(sid))] == ["gh:o/ai1"]
assert nl.taste(sid)[1]["hard"] < 0

# delivery: no provider, so the edition is held in the outbox, never "sent"; never the same project twice
nl.mail_via = lambda: ""
out = nl.run_briefings()
assert out["held"] == 1 and out["sent"] == 0
row = tophub.db().execute("SELECT * FROM briefings WHERE subscriber_id=?", (sid,)).fetchone()
assert row["status"] == "held" and row["items"] == 1
assert nl.run_briefings()["held"] == 0  # weekly: not due again an hour later
later = tophub.now() + timedelta(days=7)
assert nl.run_briefings(later)["skipped"] == 1  # due, but nothing new qualifies: skipped, not padded
assert [x["item_id"] for x in tophub.db().execute("SELECT item_id FROM recommendations WHERE subscriber_id=?", (sid,))] == ["gh:o/ai1"]
assert nl.history(sid)[0]["status"] == "skipped" and nl.history(sid)[1]["items"][0]["id"] == "gh:o/ai1"

# a provider that fails: recorded as failed, nothing marked delivered, retried only after six hours
nl.mail_via = lambda: "resend"
nl.send_mail = lambda *a, **k: (False, "resend HTTP 500")
reviewed("gh:o/biz2", "biz")
assert nl.run_briefings(later + timedelta(days=7))["failed"] == 1
assert not tophub.db().execute("SELECT 1 FROM recommendations WHERE item_id='gh:o/biz2'").fetchone()
assert nl.run_briefings(later + timedelta(days=7, hours=1))["failed"] == 0
nl.send_mail = lambda *a, **k: (True, "")
assert nl.run_briefings(later + timedelta(days=7, hours=7))["sent"] == 1

# unsubscribe wins everywhere in the delivery path
reviewed("gh:o/biz3", "biz")
assert nl.unsubscribe(sid, "link") and not nl.subscriber(sid)["newsletter"]
assert all(s["id"] != sid for s in nl.active_subscribers())
assert nl.run_briefings(later + timedelta(days=30)) == {"sent": 0, "held": 0, "skipped": 0, "failed": 0, "bounced": 0}

# admin metrics come from the rows above, nothing else
m = nl.metrics({"from": (tophub.now() - timedelta(days=1)).strftime("%Y-%m-%d"), "to": (later + timedelta(days=40)).strftime("%Y-%m-%d")})
assert m["subscribers"]["total"] == 1 and m["subscribers"]["confirmed"] == 1 and m["subscribers"]["active"] == 0 and m["subscribers"]["unsubscribed"] == 1
assert m["briefings"] == {"sent": 1, "held": 1, "skipped": 1, "failed": 1, "bounced": 0}, m["briefings"]
assert m["engagement"]["tried"] == 1 and m["engagement"]["not_relevant"] == 1 and m["engagement"]["reasons"] == {"too_advanced": 1}
assert m["conversion"]["signups"] == 1 and m["conversion"]["signup_rate"] is None  # no invitations shown: no rate
assert nl.admin_change("admin@x.co", sid, "frequency", "monthly") and not nl.admin_change("admin@x.co", sid, "delete")
assert any(x["kind"] == "admin_frequency" for x in nl.subscriber_detail(sid)["timeline"])
assert nl.subscriber_list({"q": "x@y"})["total"] == 1 and nl.subscriber_list({"q": "%"})["total"] == 0
# admin second factor: a password the admin chooses (hashed), unless an authenticator secret is set
import os as _os
_os.environ.pop("NEXTFIT_ADMIN_TOTP_SECRET", None)
_os.environ["NEXTFIT_ADMIN_EMAILS"] = "boss@x.co"
h1 = nl.pw_hash("a long admin password")
assert nl.pw_ok("a long admin password", h1) and not nl.pw_ok("wrong password!", h1) and "a long" not in h1
class _H:  # a request with only the cookies we give it
    def __init__(self, c): self.headers = {"Cookie": c}
boss = {"email": "boss@x.co"}
assert nl.admin_state(_H(""), {"email": "x@y.co"}) == "none"
assert nl.admin_state(_H(""), boss) == "set_password"
tophub.meta("admin_pw:boss@x.co", h1)
assert nl.admin_state(_H(""), boss) == "needs_code"
exp = int(time.time() + 3600)
assert nl.admin_state(_H(f"nf_a={exp}.{nl.sign(f'a|boss@x.co|{exp}')}"), boss) == "ok"
fresh = int(time.time() + 365 * 86400)
assert nl.session_fresh(_H(f"nf_s=1.{fresh}.x")) and not nl.session_fresh(_H(f"nf_s=1.{fresh - 3600}.x"))

# the admins' first briefing: a confirmed weekly subscription for each admin address, then the normal delivery path
nl.mail_via, nl.send_mail = (lambda: "resend"), (lambda *a, **k: (True, ""))
reviewed("gh:o/fresh1", "data")
first = nl.first_briefing()
bid = tophub.db().execute("SELECT id, newsletter, frequency FROM subscribers WHERE email='boss@x.co'").fetchone()
assert bid["newsletter"] == 1 and bid["frequency"] == "weekly" and first[bid["id"]]["sent"] == 1
assert nl.first_briefing()[bid["id"]]["sent"] == 0  # not due again, and nothing resent
subject, body, text, _ = nl.render(nl.subscriber(bid["id"]), [(1, tophub.item("gh:o/fresh1"))], 99)
assert "fresh1" in subject and "Read the review" in body and "Unsubscribe" in body and "Worth it" in body
assert "Technical fit" not in body and "pip install" not in body  # the review itself stays on the site

# rising: GitHub and Hugging Face take turns
with tophub.lock:
    tophub.db().execute("UPDATE items SET kind='rising' WHERE id='gh:o/ai1'")
    tophub.db().execute("UPDATE items SET worded_at=?, verdict='maybe', score=99, card=? WHERE id='hf:org/model-GGUF'",
                        (tophub.iso(tophub.now()), json.dumps({"verdict": "maybe"})))
    tophub.db().commit()
srcs = [c["source"] for c in tophub.overview()["featured"]]
assert srcs[:2] == ["github", "huggingface"], srcs  # the top-scored is Hugging Face, yet GitHub still gets its turn

# ---------- signals, families and insights ----------
import insights
# versions of one project are one discovery
fam = lambda n: nl.family({"id": "hf:" + n, "name": n, "source": "huggingface"})
assert fam("thinkingmachines/Inkling-2-Mini") == fam("unsloth/Inkling-2-Mini-GGUF") == fam("AtomicChat/Inkling-2-Mini-Uncensored-GGUF")
assert fam("org/Inkling-2-Mini") != fam("org/Inkling-3") and nl.family({"id": "gh:a/b", "name": "a/b", "source": "github"}) == "gh:a/b"
# a click is light, a save or a try is strong; repeats on the same day count once
with tophub.lock:
    tophub.db().execute("INSERT INTO subscribers(email, created_at, confirmed_at, interests, persona, level, newsletter, frequency) VALUES('sig@x.co',?,?,?,?,?,1,'weekly')",
                        (tophub.iso(tophub.now()), tophub.iso(tophub.now()), json.dumps(["biz"]), "developer", "simple"))
    sg = tophub.db().execute("SELECT id FROM subscribers WHERE email='sig@x.co'").fetchone()[0]
    for _ in range(5):
        nl.event("click", sg, "gh:o/ai1")
    tophub.db().commit()
assert nl.observed(sg)["ai"]["score"] == 1.0  # five clicks the same day: one signal
nl.record_feedback(sg, "gh:o/ai2", "saved")
with tophub.lock:
    nl.event("topic", sg, None, "ai")
    tophub.db().commit()
o = nl.observed(sg)["ai"]
assert o["score"] == 1.0 + 3.0 + 1.5 and o["items"] == 2 and o["strong"] == 1
# exploring a topic they never picked widens the next briefing a little (inferred), without touching their interests
assert "ai" in nl.taste(sg)[3] and json.loads(nl.subscriber(sg)["interests"]) == ["biz"]
reviewed("gh:o/ai3", "ai")
picked = nl.pick_for(nl.subscriber(sg))
assert any(it["id"] == "gh:o/ai3" and it["_why"] == "growing" for _, it in picked), [(it["id"], it.get("_why")) for _, it in picked]
# the site's signals: only for someone known, and never twice within half an hour
class _R:
    def __init__(self, cookie): self.headers = {"Cookie": cookie}
assert not nl.track(_R(""), {"kind": "view", "item": "gh:o/ai1"})  # anonymous: nothing stored
exp = int(time.time() + 600)
arr = f"nf_v={sg}.7.{exp}.{nl.sign(f'v|{sg}|7|{exp}')}"
assert nl.arrival(_R(arr)) == (sg, 7)
assert nl.track(_R(arr), {"kind": "view", "item": "gh:o/biz1"}) and not nl.track(_R(arr), {"kind": "view", "item": "gh:o/biz1"})
assert tophub.db().execute("SELECT briefing_id FROM events WHERE subscriber_id=? AND kind='view'", (sg,)).fetchone()[0] == 7
assert not nl.track(_R(arr), {"kind": "topic", "topic": "nope"}) and nl.track(_R(arr), {"kind": "topic", "topic": "data"})
# the insights read it all back, and say which are inferred
rep = insights.report({"from": (tophub.now() - timedelta(days=2)).strftime("%Y-%m-%d"), "to": (tophub.now() + timedelta(days=60)).strftime("%Y-%m-%d")})
assert rep["journey"][0]["stage"] == "Registered" and rep["audience"]["total"] >= 2
assert next(x for x in rep["topics"] if x["topic"] == "AI & agents")["growing"] >= 1
assert any("Inferred" in x["text"] for x in rep["takeaways"])
order = ["act", "watch", "good", "info"]
assert [order.index(x["level"]) for x in rep["takeaways"]] == sorted(order.index(x["level"]) for x in rep["takeaways"])  # most urgent first
fc = rep["forecast"]  # the next edition, simulated for every active subscriber
assert fc["people"] == fc["empty"] + fc["thin"] + fc["full"] and sum(fc["dist"].values()) == fc["people"]
assert all(x["picks"] < 3 for x in fc["short"]) and isinstance(fc["limits"], dict)
assert "topics" in rep["supply"] and "uses" in rep["supply"] and "status" in rep["editions"] and isinstance(rep["segments"]["use"], list)
# the forecast names the filter in the way: here only lifting "Allowed at work only" brings picks
_pf, _q = nl.pick_for, nl.qualifying
nl.qualifying = lambda at=None: []
nl.pick_for = lambda s, pool=None, at=None: [1, 2, 3] if nl.pref(s, "licence") == "any" else []
tophub.db().execute("UPDATE subscribers SET newsletter=1, unsubscribed_at=NULL, licence='commercial' WHERE id=?", (sg,))
fc = insights.forecast()[0]
assert fc["limits"].get("Allowed at work only", 0) >= 1 and "Quick or some setup only" not in fc["limits"]
assert any(x["id"] == sg and x["blocker"] == "Allowed at work only" and x["gain"] == 3 for x in fc["short"])
nl.pick_for, nl.qualifying = _pf, _q
me_ = insights.person(sg)
assert me_["inferred"] == ["AI & agents"] and me_["declared"] == ["Business apps"] and me_["sessions"] >= 1

# what fits their work: sources, setup and licence are hard filters; unset means no filtering
assert nl.clean_prefs({"sources": "github", "setup": "quick", "licence": "commercial"}) == {"sources": "github", "setup": "quick", "licence": "commercial"}
assert nl.clean_prefs({"sources": "gitlab", "setup": "slow", "licence": "gpl"}) == {}
assert nl.pref({}, "setup") == "any" and nl.pref({"sources": None}, "sources") == "both" and nl.pref({"licence": "x"}, "licence") == "any"
nl.mail_via = lambda: ""  # development: the code goes to the log
assert nl.request_code("fit@y.co", {"persona": "developer", "interests": ["ai"], "level": "simple", "newsletter": False,
                                    "sources": "github", "setup": "quick", "licence": "commercial"}, "t2")[0] == 200
fid, _ = nl.verify_code("fit@y.co", sent["code"])
fme = nl.public_sub(nl.subscriber(fid))
assert (fme["sources"], fme["setup"], fme["licence"]) == ("github", "quick", "commercial"), fme
assert nl.public_sub(nl.subscriber(sg))["setup"] == "any"  # never chosen: the default
reviewed("gh:o/ai4", "ai", effort="medium"); reviewed("gh:o/ai5", "ai"); reviewed("gh:o/ai6", "ai")
with tophub.lock:
    tophub.db().execute("UPDATE items SET source='huggingface' WHERE id='gh:o/ai5'")
    tophub.db().execute("UPDATE items SET licence_kind='none' WHERE id='gh:o/ai6'")
    tophub.db().commit()
fpicked = {it["id"] for _, it in nl.pick_for(nl.subscriber(fid))}
assert fpicked == {"gh:o/ai1", "gh:o/ai3"}, fpicked  # no hard or medium setup, no Hugging Face, no unlicensed project
with tophub.lock:
    nl.apply_prefs(fid, {"setup": "some", "sources": "both"})
    tophub.db().commit()
fpicked = {it["id"] for _, it in nl.pick_for(nl.subscriber(fid))}
assert fpicked == {"gh:o/ai1", "gh:o/ai3", "gh:o/ai4", "gh:o/ai5"}, fpicked  # still no unlicensed one: commercial use stays on
pe = json.loads(tophub.db().execute("SELECT detail FROM events WHERE subscriber_id=? AND kind='prefs' ORDER BY id DESC", (fid,)).fetchone()[0])
assert pe["setup"] == {"from": "quick", "to": "some"} and pe["sources"] == {"from": "github", "to": "both"}
# the email: a warm headline, a scan list from three picks, why each fits, and what it was tuned to
fpicks = nl.pick_for(nl.subscriber(fid))[:3]
subj, body, text, hdrs = nl.render(nl.subscriber(fid), fpicks, 5)
assert "Your 3 picks this week" in body and "In this issue" in body and "Tuned to you" in body and "/account" in body
assert "Why this one:" in body and "Suits a developer" in body and "Allowed at work" in body and "Quick setup" in body
assert "Easy or moderate setups" in body and "Why it may matter" not in body
assert "In this issue:" in text and "Why this one:" in text and "Tuned to you:" in text and "Unsubscribe:" in text
assert "List-Unsubscribe" in hdrs and "this week" in subj and len(subj) < 70, subj
# the public sample: real picks, for no one, its links open reviews directly and count nothing
sample = nl.sample_briefing()
assert sample and "A sample briefing" in sample and "Set up my briefing" in sample and "/go?t=" not in sample
assert "?act=" not in sample and "unsubscribe?t=" not in sample and "Your 3 picks this week" in sample
subj1, body1, _, _ = nl.render(nl.subscriber(fid), fpicks[:1], 6)
assert "In this issue" not in body1 and "Your pick this week" in body1 and subj1.endswith("your pick this week")

# personas: a vibecoder and a developer are not the same reader. Same pool, same interests, different order; no
# interests, different topics; an unset level is explained at the persona's level
assert set(nl.PERSONA_TOPICS) == set(nl.PERSONAS) == set(nl.PERSONA_DEFAULTS) == set(nl.PERSONA_EFFORT)
assert all(t in tophub.TOPIC for ts in nl.PERSONA_TOPICS.values() for t in ts)
assert all(v in (nl.LEVELS if k == "level" else nl.FIT_PREFS[k]) for d in nl.PERSONA_DEFAULTS.values() for k, v in d.items())
assert nl.leaning("vibecoder", "ai") > nl.leaning("vibecoder", "devtools") and nl.leaning("developer", "devtools") > nl.leaning("developer", "ai")
assert nl.leaning("founder", "creative") == 0 and nl.leaning(None, "ai") == 0
def _sub(email, persona, interests):
    assert nl.request_code(email, {"persona": persona, "interests": interests, "newsletter": False}, "tp")[0] == 200
    return nl.subscriber(nl.verify_code(email, sent["code"])[0])
def _pool(*specs):
    out = []
    for iid, topic, effort in specs:
        r = {"id": iid, "topic": topic, "score": 5.0}
        out.append((r, {"id": iid, "name": iid[3:], "source": "github", "topic": topic, "effort": effort, "licence_kind": "open"}))
    return out
same = _pool(("gh:p/dev-hard", "devtools", "hard"), ("gh:p/ai-easy", "ai", "easy"), ("gh:p/ai-hard", "ai", "hard"), ("gh:p/dev-easy", "devtools", "easy"))
vib, dev = _sub("vib@y.co", "vibecoder", ["ai", "devtools"]), _sub("dev@y.co", "developer", ["ai", "devtools"])
vorder = [it["id"] for _, it in nl.pick_for(vib, same)]
dorder = [it["id"] for _, it in nl.pick_for(dev, same)]
assert set(vorder) == set(dorder) == {it["id"] for _, it in same}  # their interests decide what comes in...
assert vorder != dorder, vorder                                     # ...their persona, the order
assert vorder[0] == "gh:p/ai-easy" and vorder[-1] == "gh:p/dev-hard", vorder   # easy AI first, a serious setup last
assert dorder[0] == "gh:p/dev-hard" and dorder[-1] == "gh:p/ai-easy", dorder   # developer tools and depth first
mixed = _pool(("gh:p/auto", "auto", "easy"), ("gh:p/ops", "ops", "medium"), ("gh:p/biz", "biz", "easy"), ("gh:p/learn", "learn", "easy"), ("gh:p/ai", "ai", "easy"))
vib0, dev0 = _sub("vib0@y.co", "vibecoder", []), _sub("dev0@y.co", "developer", [])
vset = [it["id"] for _, it in nl.pick_for(vib0, mixed)]
dset = [it["id"] for _, it in nl.pick_for(dev0, mixed)]
assert set(vset) == {"gh:p/auto", "gh:p/ai"} and vset[0] == "gh:p/ai", vset   # no interests: what suits a vibecoder
assert set(dset) == {"gh:p/ops", "gh:p/ai"} and "gh:p/biz" not in dset, dset   # and what suits a developer
assert {it["id"] for _, it in nl.pick_for(_sub("fo0@y.co", "founder", []), mixed)} == {"gh:p/auto", "gh:p/biz", "gh:p/ai"}
assert nl.level_of(dev0) == "technical" and nl.level_of(vib0) == "simple" and nl.level_of(nl.subscriber(sid)) == "simple"
assert "Technical explanations" in nl.tuned(dev0) and "Simple explanations" in nl.tuned(vib0)

# no email provider and not in development: sign-in is closed, nothing is stored
nl.DEV, nl.mail_via = False, lambda: ""
assert nl.request_code("new@y.co", None, "t") == (503, {"error": "email_off"})
assert not tophub.db().execute("SELECT 1 FROM subscribers WHERE email='new@y.co'").fetchone()

# cleaning
assert tophub.clean("**Fast** `tool` 🚀 for you", 100) == "Fast tool for you"
assert tophub.clean("word " * 50, 20).endswith("…")

# adult, NSFW and uncensored projects: never stored, never searched for
assert tophub.adult("Llama-3-8B-abliterated") and tophub.adult("an uncensored chat model") and tophub.adult("", "nsfw image generator")
assert not tophub.adult("Middlesex transit data") and not tophub.adult("a React UI kit")
assert tophub.feed({"q": "uncensored llm"}).get("blocked") is True
bad = {"id": "hf:x/model-uncensored", "source": "huggingface", "sort": "model", "name": "x/model-uncensored", "url": "u", "topic": "ai",
       "kind": "rising", "stars": 9, "downloads": 9, "lang": None, "task": None, "params": None, "licence": "", "licence_kind": "none",
       "created": "", "pushed": "", "homepage": "", "about": "", "tags": "", "trend": None}
assert tophub.upsert(bad, tophub.iso(tophub.now())) is False and not tophub.item("hf:x/model-uncensored")

# "Worth it" stands only when the facts agree
d = lambda n: tophub.iso(tophub.now() - tophub.timedelta(days=n))[:10]
base = {"source": "github", "sort": "repo", "lang": "Python", "licence_kind": "open", "stars": 900, "downloads": 0,
        "pushed": d(5), "created": d(200), "readme_len": 4000}
w = {"verdict": "worth", "reason": "clear win", "effort": "easy"}
assert tophub.guard(base, w)[0] == "worth"
assert tophub.guard({**base, "licence_kind": "none"}, w)[0] == "maybe"
assert tophub.guard({**base, "pushed": d(200)}, w)[0] == "maybe"
assert tophub.guard({**base, "pushed": d(400)}, {**w, "verdict": "maybe"})[0] == "not"
assert tophub.guard(base, {**w, "effort": "hard"})[0] == "maybe"
assert tophub.guard({**base, "stars": 5, "created": d(5)}, w)[0] == "maybe"
assert tophub.guard({**base, "readme_len": 120}, w)[0] == "maybe"
assert tophub.guard({**base, "readme_len": 600, "licence_kind": "other", "pushed": d(100)}, w)[0] == "maybe"  # low confidence
# a topic on its own: best judged first; the rising glance only reviewed rising projects
r = tophub.feed({"topic": "ai", "sort": "rated", "per": "60"})["items"]
order = [{"worth": 0, "maybe": 1, "not": 2}[x["verdict"]] for x in r]
assert order == sorted(order)
assert all(x["kind"] == "rising" and x["verdict"] != "not" for x in tophub.feed({"sort": "rising", "per": "60"})["items"])

# ---------- outside signals (no key): OpenSSF Scorecard, deps.dev + downloads, Hacker News, arXiv; Show HN and Lobsters ----------
import urllib.error, urllib.parse
tophub.EXT_GAP = 0  # no politeness wait in tests
calls = []
def http_error(url, code):
    return urllib.error.HTTPError(url, code, "x", {}, None)
def stub(routes):
    """fetch() answering from {url part: dict | list | int (an HTTP error) | Exception}; anything else is a test failure."""
    def fetch(url, headers=None, data=None, timeout=20, method=None):
        calls.append(url)
        for part, ans in routes.items():
            if part in url:
                if isinstance(ans, int):
                    raise http_error(url, ans)
                if isinstance(ans, Exception):
                    raise ans
                return json.dumps(ans).encode()
        raise AssertionError("unexpected call " + url)
    tophub.fetch = fetch
_real_fetch = tophub.fetch

pv = {"versions": [
    {"versionKey": {"system": "NPM", "name": "alemmi", "version": "1"}},                # someone else's package claiming the repo
    {"versionKey": {"system": "NPM", "name": "@depup/express", "version": "1"}},        # a copy under another scope
    {"versionKey": {"system": "NPM", "name": "express", "version": "4.22.3"}},
    {"versionKey": {"system": "NPM", "name": "express", "version": "5.0.0"}},
    {"versionKey": {"system": "GO", "name": "github.com/expressjs/express", "version": "v0.0.0-1"}}]}
assert tophub.main_package(pv["versions"], "expressjs/express") == ("npm", "express")
assert tophub.main_package([{"versionKey": {"system": "PYPI", "name": "requests"}}], "psf/requests") == ("pypi", "requests")
assert tophub.main_package([{"versionKey": {"system": "PYPI", "name": "fastmcp-py"}}], "x/fastmcp") == ("pypi", "fastmcp-py")
assert tophub.main_package([{"versionKey": {"system": "NPM", "name": "@vercel/thing"}}], "someone/thing") is None
assert tophub.main_package([{"versionKey": {"system": "NPM", "name": "@acme/thing"}}], "acme/thing") == ("npm", "@acme/thing")
assert tophub.main_package([{"versionKey": {"system": "NPM", "name": "@next/bundle-analyzer"}}], "vercel/next.js") is None
assert tophub.main_package(pv["versions"][4:], "expressjs/express", "Go") == ("go", "github.com/expressjs/express")
assert tophub.main_package(pv["versions"][4:], "expressjs/express", "JavaScript") is None  # every repo has a Go "module"

hn_hits = {"hits": [{"objectID": "27491583", "points": 547, "num_comments": 150, "url": "https://github.com/BurntSushi/ripgrep/releases/tag/13.0.0"},
                    {"objectID": "1", "points": 900, "num_comments": 9, "url": "https://github.com/BurntSushi/ripgrep-all"},   # another repo
                    {"objectID": "2", "points": 40, "num_comments": 3, "url": "https://github.com/burntsushi/ripgrep"}]}
stub({"securityscorecards.dev": {"date": "2026-11-23T21:19:55Z", "score": 8.94},
      "deps.dev": {"versions": [{"versionKey": {"system": "CARGO", "name": "ripgrep"}}, {"versionKey": {"system": "CARGO", "name": "grep"}}]},
      "crates.io/api/v1/crates/ripgrep": {"crate": {"recent_downloads": 146992}},
      "hn.algolia.com": hn_hits})
assert tophub.scorecard("BurntSushi/ripgrep") == {"score": 8.9, "date": "2026-11-23"}
assert tophub.package("BurntSushi/ripgrep") == {"system": "cargo", "name": "ripgrep", "weekly": 11433}
assert tophub.hn("BurntSushi/ripgrep") == {"stories": 2, "points": 547, "comments": 150, "id": "27491583"}
assert "github.com%2FBurntSushi%2Fripgrep:packageversions" in next(u for u in calls if "deps.dev" in u)
assert "restrictSearchableAttributes=url" in next(u for u in calls if "algolia" in u)
stub({"api.npmjs.org/downloads/point/last-week/express": {"downloads": 194683576, "package": "express"},
      "pypistats.org/api/packages/requests/recent": {"data": {"last_week": 329504863}},
      "securityscorecards.dev": 404, "deps.dev": 404, "hn.algolia.com": {"hits": []}})
assert tophub.weekly_downloads("npm", "express") == 194683576 and tophub.weekly_downloads("pypi", "Requests") == 329504863
assert tophub.scorecard("a/b") == {"score": None} and tophub.package("a/b") == {"name": None} and tophub.hn("a/b") == {"stories": 0}

# a read gathers them; a source that fails (or answers nonsense) keeps its last answer and never breaks the read
tophub.gh_readme = lambda full: "# A readme\n" * 200
tophub.gh_files = lambda full: {"package.json"}
tophub.gh_health = lambda full: {}
stub({"securityscorecards.dev": TimeoutError("slow"), "deps.dev": 500, "hn.algolia.com": {"hits": "junk"},
      "api.npmjs.org": {"downloads": 1}})
old = {"scorecard": {"score": 6.5, "date": "2026-10-01", "at": d(30)}, "licence_change": {"from": "MIT", "to": "BUSL-1.1", "on": "2026-10-01"}}
text, files, params, health = tophub.read_item({"source": "github", "name": "o/fails", "lang": "Go", "health": json.dumps(old)})
assert text.startswith("# A readme") and files == {"package.json"} and params is None
assert health["scorecard"]["score"] == 6.5 and "package" not in health  # kept; nothing new invented
assert health["hn"] == {"stories": 0, "at": d(0)}  # junk hits read as none
# asked within the week: not asked again
calls.clear()
stub({})
fresh = {k: {"stories": 0, "score": None, "name": None, "at": d(2)} for k in tophub.EXT}
assert tophub.read_item({"source": "github", "name": "o/fresh", "lang": None, "health": json.dumps(fresh)})[3] == fresh and not calls
# and only a few projects an hour
tophub._ext_turns.update(hour=tophub.now().strftime("%Y-%m-%dT%H"), n=tophub.EXT_PER_HOUR)
assert tophub.ext_signals("o/later", {}) == {} and not calls
tophub._ext_turns.update(n=0)
assert tophub.read_item({"source": "github", "name": "o/junk", "lang": None, "health": "[1, 2]"})[3] == {}  # unreadable health, every source failing: no crash

# shown: compact health lines, links to check them, a model's paper
r = {"source": "github", "sort": "repo", "name": "o/r", "url": "https://github.com/o/r", "licence_kind": "open", "pushed": d(3), "downloads": 0}
h = {"scorecard": {"score": 7.4, "at": d(1)}, "package": {"system": "npm", "name": "@o/r", "weekly": 120345, "at": d(1)},
     "hn": {"stories": 3, "points": 412, "comments": 180, "id": "123", "at": d(1)}}
lines = {a: (v, tone) for a, v, tone in tophub.health_lines(r, h)}
assert lines["Security score"] == ("7.4/10 (OpenSSF Scorecard)", "good")
assert lines["Downloads"] == ("120k a week on npm (@o/r)", "good")
assert lines["Hacker News"] == ("412 points, 180 comments, 3 stories", "good")
ev = dict(tophub.evidence(r, h))
assert ev["Hacker News discussion"] == "https://news.ycombinator.com/item?id=123" and ev["On npm"] == "https://www.npmjs.com/package/@o/r"
assert ev["OpenSSF Scorecard"].endswith("github.com/o/r")
assert tophub.health_lines(r, {"package": {"system": "cargo", "name": "x", "weekly": 900}, "scorecard": {"score": 2.1}})[:2] == [
    ("Security score", "2.1/10 (OpenSSF Scorecard)", "warn"), ("Downloads", "about 900 a week on crates.io (x)", "plain")]
assert tophub.papers_of(["arxiv:2501.12948", "license:mit", "arxiv:2401.1234v2", "arxiv:hep-th/9901001", "arxiv:junk"]) == ["2501.12948", "2401.1234", "hep-th/9901001"]
m = {"source": "huggingface", "sort": "model", "name": "o/m", "url": "https://huggingface.co/o/m", "licence_kind": "open", "pushed": d(3), "downloads": 10}
assert ("Paper", "arXiv 2501.12948", "plain") in tophub.health_lines(m, {"papers": ["2501.12948"]})
ev = dict(tophub.evidence(m, {"papers": ["2501.12948"]}))
assert ev["Paper"] == "https://arxiv.org/abs/2501.12948" and ev["Paper page"] == "https://huggingface.co/papers/2501.12948"
stub({"huggingface.co/api/models/o/m": {"tags": ["arxiv:2501.12948", "license:mit"], "spaces": [], "safetensors": {"total": 7e9}}})
assert tophub.hf_meta(m) == (7e9, {"spaces": 0, "demo_spaces": [], "papers": ["2501.12948"]})

# judging: real use counts toward confidence where upkeep on GitHub is not shown; a weak Scorecard caps "Worth it"
rv = {**base, "worded_at": "x", "readme_len": 4000, "licence_kind": "other", "pushed": d(5)}  # README + activity: 2 points
assert tophub.confidence(rv, {"closed_90": 0, "releases": 0})[0] == "medium"
assert tophub.confidence(rv, {"closed_90": 0, "releases": 0, "package": {"weekly": 5000}})[1] == "Lower because of an unclear licence."
assert "few closed issues" in tophub.confidence(rv, {"closed_90": 0, "releases": 0, "package": {"weekly": 999}})[1]
assert tophub.confidence(rv, {"hn": {"points": 150}})[1] == "Lower because of an unclear licence."
low = {**base, "readme_len": 600, "licence_kind": "other", "pushed": d(100)}
assert tophub.guard(low, w)[0] == "maybe" and tophub.guard({**low, "health": json.dumps({"hn": {"points": 300}})}, w)[0] == "maybe"  # one point is not enough alone
lift = {**base, "readme_len": 600, "licence_kind": "other"}  # activity only: low, until real use adds a point
assert tophub.guard(lift, w)[0] == "maybe" and tophub.guard({**lift, "health": {"package": {"weekly": 2500}}}, w)[0] == "worth"
assert tophub.confidence({**base, "worded_at": "x"}, {"scorecard": {"score": 5}})[1].startswith("Based on")  # outside signals alone: no "few issues" note
weak = tophub.guard({**base, "health": json.dumps({"scorecard": {"score": 2.4}})}, w)
assert weak == ("maybe", "Promising, but weak security practices (OpenSSF 2.4/10)."), weak
assert tophub.guard({**base, "health": {"scorecard": {"score": 3}}}, w)[0] == "worth"
assert tophub.guard({**base, "health": {"scorecard": {"score": None}}}, w)[0] == "worth"  # not scored is not weak
assert tophub.guard({**base, "health": {"scorecard": {"score": 1}}}, {**w, "verdict": "not"})[0] == "not"  # caps, never lifts
assert "OpenSSF" in tophub.llms_txt() and "Hacker News" in tophub.llms_txt()

# discovery: Show HN and Lobsters links to GitHub, through the live lookups' filters, capped
assert tophub.gh_repo_of("https://github.com/Zabaca/peat") == "Zabaca/peat"
assert tophub.gh_repo_of("http://www.github.com/a-b/c.js.git#readme") == "a-b/c.js"
assert tophub.gh_repo_of("https://github.com/topics/llm") is None and tophub.gh_repo_of("https://gitlab.com/a/b") is None
assert tophub.gh_repo_of("https://github.com/someone") is None and tophub.gh_repo_of(None) is None
def gh_api(name, **kw):
    return repo(name, owner="show", desc=kw.pop("desc", "A neat tool for teams"), stargazers_count=kw.pop("stars", 80), **kw)
stub({"search_by_date": {"hits": [{"url": "https://github.com/show/good"}, {"url": "https://example.com/x"}, {"url": "https://github.com/show/forked"},
                                  {"url": "https://github.com/show/good/tree/main"}, {"url": "https://github.com/show/gone"},
                                  {"url": "https://github.com/show/naughty"}, {"url": "https://github.com/show/tiny"}]},
      "lobste.rs": [{"url": "https://github.com/show/old"}, {"url": "https://github.com/show/lure"}, {"url": "https://github.com/show/c2"},
                    {"url": "https://lobste.rs/s/abc"}],
      "repos/show/good": gh_api("good", topics=["llm"]), "repos/show/forked": gh_api("forked", fork=True),
      "repos/show/gone": 404, "repos/show/naughty": gh_api("naughty", desc="An uncensored nsfw chat"),
      "repos/show/tiny": gh_api("tiny", stars=2), "repos/show/old": gh_api("old", archived=True),
      "repos/show/lure": gh_api("lure", desc="Cracked full version, free download"), "repos/show/c2": gh_api("c2")})
errs = []
assert tophub.discover(errs, limit=6) == 1 and not errs  # six asked: only "good" passes
g = tophub.db().execute("SELECT topic, priority, kind FROM items WHERE id='gh:show/good'").fetchone()
assert tuple(g) == ("ai", 1, "rising"), tuple(g)
assert not tophub.db().execute("SELECT 1 FROM items WHERE id IN ('gh:show/forked','gh:show/naughty','gh:show/tiny','gh:show/old','gh:show/lure')").fetchone()
asked = [u for u in calls if "/repos/" in u]
calls.clear()
assert tophub.discover(errs) == 1 and [u.rsplit("/", 1)[1] for u in calls if "/repos/" in u] == ["lure", "c2"]  # known and refused ones are not asked again
assert len(asked) == 6
stub({"search_by_date": TimeoutError("down"), "lobste.rs": 503})
errs = []
assert tophub.discover(errs) == 0 and len(errs) == 2  # both sources down: nothing added, the cycle goes on
# a link or "owner/repo" names one project
assert tophub.named_in("https://github.com/ibadwi/SEO-GEO-AEO-MASTER-SPEC-SKILL") == ("gh:ibadwi/SEO-GEO-AEO-MASTER-SPEC-SKILL", "gh", "ibadwi/SEO-GEO-AEO-MASTER-SPEC-SKILL")
assert tophub.named_in("github.com/a/b/tree/main/x")[2] == "a/b"
assert tophub.named_in("https://huggingface.co/datasets/org/set")[:2] == ("hfd:org/set", "dataset")
assert tophub.named_in("meta-llama/Llama-3") == ("gh:meta-llama/Llama-3", "gh", "meta-llama/Llama-3")
assert tophub.named_in("vector database") is None and tophub.named_in("https://github.com/topics/x") is None
# Claude skills get their own topic
assert tophub.is_skill("x/pdf-tools", "A Claude skill for PDFs", "") and tophub.is_skill("x/y", "", "agent-skills mcp")
assert not tophub.is_skill("x/skillful", "A skills matrix for HR", "hr")
assert tophub.guess_topic(["claude-skills"], "anything") == "skills" and "skills" in tophub.TOPIC
# the very repo a link names comes in even with no description and few stars
stub({"repos/show/SEO-SKILL": gh_api("SEO-SKILL", desc=None, stars=3), "SKILL.md": 404})
_readme, tophub.gh_readme = tophub.gh_readme, lambda full: "Install it in Claude Code"
assert tophub.lookup_named("gh", "show/SEO-SKILL", tophub.iso(tophub.now())) == 1
g = tophub.db().execute("SELECT topic, priority FROM items WHERE id='gh:show/SEO-SKILL'").fetchone()
assert tuple(g) == ("skills", 1), tuple(g)
assert tophub.feed({"q": "https://github.com/show/SEO-SKILL"})["items"][0]["name"] == "show/SEO-SKILL"
tophub.gh_readme = _readme
# a repo of Markdown for AI agents (a CLAUDE.md, skills) has no code, no licence file and little in it, like a fake download:
# its agent files tell them apart; a link to one that is still left out says why, not "nothing on GitHub"
kp = gh_api("karpathy-skills", desc="A single CLAUDE.md file to improve Claude Code behavior", lang=None, lic=None, size=20, stars=235000)
assert tophub.lure(kp) and not tophub.lure(kp | {"language": "Python"})  # without look, the old rule stands
stub({"repos/show/karpathy-skills": kp, "raw.githubusercontent.com/show/karpathy-skills/HEAD/CLAUDE.md": {}, "SKILL.md": 404,
      "raw.githubusercontent.com/show/karpathy-skills": 404})
assert tophub.agent_files("show/karpathy-skills") and not tophub.lure(kp, look=True)
assert tophub.lookup_named("gh", "show/karpathy-skills", tophub.iso(tophub.now())) == 1
assert tophub.feed({"q": "https://github.com/show/karpathy-skills"})["items"][0]["name"] == "show/karpathy-skills"
empty = gh_api("nothing-here", desc="Tableau desktop for teams", lang=None, lic=None, size=4)
stub({"repos/show/nothing-here": empty, "raw.githubusercontent.com": 404})
assert tophub.left_out(empty, named=True) == "lure" and tophub.lookup_named("gh", "show/nothing-here", tophub.iso(tophub.now())) == 0
assert tophub.left_out(gh_api("f", fork=True)) == "fork" and tophub.left_out(gh_api("a", archived=True)) == "archived"
assert tophub.left_out(gh_api("tiny", stars=2)) == "few_stars" and tophub.left_out(gh_api("tiny", stars=2), named=True) == ""
_sl, tophub.start_lookup = tophub.start_lookup, lambda q, addr: {"state": "done", "added": 0, "at": 0}  # the lookup above, done
res = tophub.feed({"q": "https://github.com/show/nothing-here"})
assert res["items"] == [] and res.get("left_out") == "lure", res
assert "left_out" not in tophub.feed({"q": "https://github.com/show/never-asked"})
tophub.start_lookup = _sl
asked_for = []
tophub.start_lookup = lambda q, addr: asked_for.append(q)
for i in range(25):  # plenty of projects share the words "show" and "skills"
    tophub.upsert(tophub.gh_row(gh_api(f"skills-{i}", desc="Skills to show"), "skills", "proven"), tophub.iso(tophub.now()))
tophub.feed({"q": "show/big-skills"})
assert asked_for == ["https://github.com/show/big-skills"], asked_for  # the repo it names is still fetched
asked_for.clear(); tophub.feed({"q": "show skills"})
assert asked_for == []  # plain words with 20+ matches: no lookup
tophub.start_lookup = _sl
stub({"repos/show/missing": 404})
assert tophub.lookup_named("gh", "show/missing", tophub.iso(tophub.now())) == 0 and tophub._left_out["gh:show/missing"] == "not_found"
# plain words with a slash stay a word search, and the map's small counts never look further
calls.clear()
stub({})
assert tophub.feed({"q": "ci/cd", "per": "1"})["items"] == [] and not calls
# ---------- the admin's AI provider: the key sealed, the server's setup as the fallback ----------
tok = tophub.seal("sk-ant-test-1234567890abcd")
assert tok.startswith("v1.") and "1234567890" not in tok and tophub.unseal(tok) == "sk-ant-test-1234567890abcd"
assert tophub.unseal(tok[:-4] + "AAAA") is None and tophub.unseal("junk") is None  # altered or not ours: nothing
os.environ.pop("GEMINI_API_KEY", None); os.environ.pop("TOPHUB_LLM_KEY", None)
os.environ["OLLAMA_URL"] = "http://127.0.0.1:9"  # no local model either
assert tophub.llm_endpoint() is None
tophub.set_ai_settings(provider="claude", model="claude-haiku-5-5", per_day=200, key="sk-ant-test-1234567890abcd")
st = tophub.ai_settings()
assert st["hint"] == "abcd" and "sk-ant" not in json.dumps(st) and tophub.words_per_day() == 200 and tophub.words_per_hour() == 10
os.environ["GEMINI_API_KEY"] = "g-key"
eps = tophub.llm_endpoint()
assert [e[0] for e in eps] == ["gemini", "claude"] and eps[1][3] == "claude-haiku-5-5"
eps = eps[::-1]  # Claude first below, to test its request and the fallback after it
sent = []
def _claude_ok(url, headers=None, data=None, timeout=20, method=None):
    sent.append((url, headers, json.loads(data) if data else None))
    if "anthropic" in url:
        return json.dumps({"content": [{"type": "text", "text": '{"ok": true}'}], "stop_reason": "end_turn"}).encode()
    raise AssertionError(url)
tophub.fetch = _claude_ok
assert tophub.ask(eps, "hi") == '{"ok": true}' and len(sent) == 1
u, h, body = sent[0]
assert u == "https://api.anthropic.com/v1/messages" and h["x-api-key"].startswith("sk-ant") and h["anthropic-version"] == "2023-06-01"
assert body["model"] == "claude-haiku-5-5" and "fallbacks" not in body and "temperature" not in body
def _claude_down(url, headers=None, data=None, timeout=20, method=None):
    if "anthropic" in url:
        raise http_error(url, 401)
    return json.dumps({"candidates": [{"content": {"parts": [{"text": '{"from": "gemini"}'}]}}]}).encode()
tophub.fetch = _claude_down
assert tophub.ask(eps, "hi") == '{"from": "gemini"}'  # a bad key: the server's setup answers instead
assert json.loads(tophub.meta("ai_last_error"))["who"] == "admin:claude"
tophub.set_ai_settings(model="claude-opus-5-5")
tophub.fetch = _claude_ok; sent.clear()
tophub.ask([tophub.admin_endpoint()], "hi")
assert sent[0][2]["fallbacks"] == "default" and sent[0][1]["anthropic-beta"] == "server-side-fallback-2026-07-01"
tophub.set_ai_settings(provider="", clear_key=True, per_day=1000)
assert tophub.admin_endpoint() is None and "key" not in tophub.ai_settings()
os.environ.pop("GEMINI_API_KEY", None)
tophub.fetch = _real_fetch

# ---------- use cases: tagged from words, filtered, and their own pages ----------
r = {"name": "acme/helpdesk", "about": "Open-source help desk with live chat and support tickets", "tags": "helpdesk", "task": None, "topic": "biz"}
assert tophub.uses_of(r)[0] == "support"
assert tophub.uses_of(r, {"uses": ["data", "bogus"]}) == ["data"]  # the model's pick wins; unknown ids are dropped
assert tophub.uses_of({"name": "x/y", "about": "", "tags": "", "task": None, "topic": "security"}) == ["security"]
with tophub.lock:
    tophub.upsert({**tophub.gh_row(repo("helpdesk", owner="acme", desc="Open-source help desk with live chat and support tickets", stargazers_count=500), "biz", "proven")}, tophub.iso(tophub.now()))
    tophub.db().commit()
assert "support" in tophub.db().execute("SELECT uses FROM items WHERE id='gh:acme/helpdesk'").fetchone()["uses"]
assert any(i["name"] == "acme/helpdesk" for i in tophub.feed({"use": "support"})["items"])
assert not any(i["name"] == "acme/helpdesk" for i in tophub.feed({"use": "security"})["items"])
assert "Customer service" in tophub.topic_page(None, "support") and "/u/support" in tophub.sitemap()
assert any(u["id"] == "support" and u["count"] >= 1 for u in tophub.overview()["uses"])

# a subscriber's use cases: kept, shown, and matching projects first
assert nl.clean_prefs({"uses": ["support", "nope", "support"]}) == {"uses": ["support"]}

# /skills: short handles people can say, two lists, no "awesome" link lists, and a page that renders
assert tophub.slash_name("blader/humanizer") == "/humanizer"
assert tophub.slash_name("mvanhorn/last30days-skill") == "/last30days"
assert tophub.slash_name("emilkowalski/skills") == "/emilkowalski"
assert tophub.slash_name("AgriciDaniel/claude-seo") == "/seo"
sk = tophub.top_skills()
assert set(sk) == {"work", "build"} and all(len(v) <= 10 for v in sk.values())
assert not any(x["name"].split("/")[1].lower().startswith("awesome") for v in sk.values() for x in v)
assert all(5.5 <= x["rating"] <= 10 for v in sk.values() for x in v)
page = tophub.skills_page()
assert "Top 10 skills for Claude" in page and "--worth:" in page and "og-skills.png" in page and "</script>" in page
assert tophub.ads_txt().startswith("google.com, pub-")
# /prompts: the Prompt lab renders in both languages, calls no AI, and is in the sitemap
lab = tophub.lab_page()
assert "--worth:" in lab and "%%" not in lab and "understand you the first time" in lab and "الذكاء الاصطناعي" in lab and "/api/" not in lab
assert 'data-lab="prompts" aria-current="page"' in lab and "<title>Prompt lab" in lab
# /tokens: the Token lab, same shell, also no AI calls, also in the sitemap
tl = tophub.token_lab_page()
assert "%%" not in tl and "/api/" not in tl and "batch API" in tl and "التوكنز" in tl and "<title>Token lab" in tl
assert 'data-lab="tokens" aria-current="page"' in tl and 'href="%s/tokens"' % tophub.SITE in tl
assert "/prompts" in tophub.sitemap() and "/tokens" in tophub.sitemap()

# a skill's point of view: the model's pick first, else its own words
assert tophub.skill_pov("x/reactive-resume", {"what": "A free resume builder"})[0] == "jobs"
assert tophub.skill_pov("x/thing", {"what": "Anything", "pov": "video"})[0] == "video"
assert tophub.skill_pov("x/thing", {"what": "Helps with chores"})[0] == "everyday"
# the rating out of 10 and what it is made of
r_hi, why_hi, _ = tophub.skill_rating({"health": [{"tone": "good"}] * 5, "stars": 200000, "week": 4800, "effort": "easy"})
r_lo, why_lo, _ = tophub.skill_rating({"health": [{"tone": "warn"}] * 3, "stars": 12, "week": 0, "effort": "hard"})
assert 9.5 <= r_hi < 10 and set(why_hi) == {"kept", "used", "rising", "easy"} and 5.5 <= r_lo < 7 and why_lo == []
# the examples /skills plays: written once per skill, kept on its card
with tophub.lock:
    tophub.db().execute("""INSERT OR REPLACE INTO items(id, name, url, topic, verdict, worded_at, card, score, stars, uses, source, sort, kind, licence_kind)
        VALUES ('gh:demo/humanizer', 'demo/humanizer', 'https://github.com/demo/humanizer', 'skills', 'worth', '2026-12-01',
        '{"what": "Rewrites AI text so it reads like a person wrote it.", "who": "Writers"}', 99, 5000, 'content', 'github', 'repo', 'proven', 'open')""")
    tophub.db().execute("""INSERT OR REPLACE INTO items(id, name, url, topic, verdict, worded_at, card, score, stars, uses, source, sort, kind, licence_kind)
        VALUES ('gh:demo/resume-app', 'demo/resume-app', 'https://github.com/demo/resume-app', 'skills', 'worth', '2026-12-01',
        '{"what": "A resume builder website."}', 98, 5000, 'content', 'github', 'repo', 'proven', 'open')""")
    tophub.db().commit()
# only real skills make the list: a SKILL.md somewhere in the repo
_has = tophub.has_skill_md
tophub.has_skill_md = lambda full: full == "demo/humanizer"
try:
    assert tophub.check_skills() >= 2
finally:
    tophub.has_skill_md = _has
ids = {x["id"] for v in tophub.top_skills().values() for x in v}
assert "gh:demo/humanizer" in ids and "gh:demo/resume-app" not in ids
assert tophub.check_skills() == 0  # checked once, not again for a month
# a SKILL.md for the app's own developers (.agents/, .claude/) does not make an app a skill; skills/<name>/SKILL.md does
_fetch, _gj = tophub.fetch, tophub.get_json
def _no_root(*a, **k): raise OSError("no root SKILL.md")
tophub.fetch = _no_root
try:
    tophub.get_json = lambda *a, **k: {"tree": [{"path": ".agents/skills/release/SKILL.md"}, {"path": "src/app.ts"}]}
    assert tophub.has_skill_md("demo/app") is False
    tophub.get_json = lambda *a, **k: {"tree": [{"path": "resources/code-cli-skills/code-mate/SKILL.md"}, {"path": "examples/demo/skills/x/SKILL.md"}, {"path": "cognee/skill.md"}]}
    assert tophub.has_skill_md("demo/app2") is False
    tophub.get_json = lambda *a, **k: {"tree": [{"path": "skills/last30days/SKILL.md"}]}
    assert tophub.has_skill_md("demo/skill") is True
    tophub.get_json = lambda *a, **k: {"tree": [{"path": "plugins/writer/skills/humanize/SKILL.md"}]}
    assert tophub.has_skill_md("demo/plugin") is True
finally:
    tophub.fetch, tophub.get_json = _fetch, _gj
# Arabic next to English words gets a space, so lines wrap cleanly
assert tophub.ar_space("وGPT صدّرهاPDF") == "و GPT صدّرها PDF"
_ask, _readme = tophub.ask, tophub.gh_readme
tophub.gh_readme = lambda full: "Removes the tells of AI writing."
tophub.ask = lambda ep, prompt, effort=None: json.dumps({"items": [{"id": "gh:demo/humanizer", "pov": "writing", "ask": "Make this email sound like me",
    "without": "Here is a polished version of your email.", "with": "Hey Sam, quick one: can we move Friday to 3pm? Thanks!",
    "what_ar": "تعيد كتابة نص الذكاء الاصطناعي ليبدو كأن إنسانًا كتبه.", "ask_ar": "خلّ هالإيميل يبين إني كاتبه", "without_ar": "هذه نسخة مصقولة من إيميلك.",
    "with_ar": "هلا سام، سؤال سريع: نقدر نخلي اجتماع الجمعة الساعة 3؟ شكرًا!"}]})
try:
    assert tophub.skill_demos([("x", "", "", "")], calls=1) >= 1
finally:
    tophub.ask, tophub.gh_readme = _ask, _readme
got = next(x for v in tophub.top_skills().values() for x in v if x["id"] == "gh:demo/humanizer")
assert got["demo"]["ask"].startswith("Make this email sound like me") and got["pov"]["id"] == "writing" and got["slash"] == "/humanizer"
assert got["demo"]["ask_ar"].startswith("خلّ") and got["what_ar"].startswith("تعيد")
# the Top 10 is built once and served from memory until something about the skills changes
first = tophub.top_skills()
assert tophub.top_skills() is first
tophub.skills_changed()
assert tophub.top_skills() is not first
# ---------- BenchLM: the admin's model list, retirements for the reviewer, and self-host sizes (internal only) ----------
os.environ.pop("BENCHLM_API_KEY", None)
assert tophub.benchlm_refresh() == 0  # no key: nothing is read
def _bl_row(key, name, creator, rank, score, pin, pout, notice=None, sup=()):
    return {"modelKey": key, "name": name, "creator": creator, "url": "https://benchlm.ai/models/" + key, "tags": ["hosted-api"],
            "supersededBy": list(sup), "lifecycleNotices": [notice] if notice else [], "overall": {"rank": rank, "score": score},
            "price": {"input": pin, "output": pout}}
_ret = lambda day, repl, stage="deprecated": {"route": "first_party", "stage": stage, "effectiveDate": day, "replacement": {"modelKey": repl}}
BL_FEED = {"dataAsOf": "2026-11-27", "items": [
    _bl_row("gpt-6-2-astra", "GPT-6.2 Astra", "OpenAI", 2, 92.9, 8, 40),
    _bl_row("gpt-6-2-sol", "GPT-6.2 Sol", "OpenAI", 6, 86.7, 2, 10),
    _bl_row("gpt-6-1-terra", "GPT-6.1 Terra", "OpenAI", 9, 80.2, 1, 5),
    _bl_row("gpt-6-1-sol", "GPT-6.1 Sol", "OpenAI", 8, 85, 2, 10, sup=["gpt-6-2-sol"]),
    _bl_row("gpt-5", "GPT-5", "OpenAI", 79, 60, 1.25, 10, _ret("2026-12-11", "gpt-6-1-sol")),
    _bl_row("gpt-5-2-codex", "GPT-5.2 Codex", "OpenAI", 96, 55, 1.75, 14, _ret("2026-07-23", "gpt-6-2-sol", "retired")),
    _bl_row("claude-haiku-5-5", "Claude Haiku 5.5", "Anthropic", 38, 75, 0.1, 0.5),
    _bl_row("claude-opus-5-5", "Claude Opus 5.5", "Anthropic", 7, 86, 4, 20),
    _bl_row("o3", "o3", "OpenAI", 90, 55, 2, 8, _ret("2026-12-11", "gpt-6-1-sol"))]}
BL_OPEN = [{"dataAsOf": "2026-11-27", "pagination": {"nextOffset": 100}, "items": [
    {"id": "big-moe", "name": "Big MoE", "sources": [{"url": "https://huggingface.co/acme/Big-MoE"}, {"url": "https://huggingface.co/collections/acme/x"}],
     "selfHost": {"totalParamsB": 552, "activeParamsB": 16, "placements": [{"quantization": "q4", "gpuName": "NVIDIA H100 (80GB)", "gpuCount": 8, "memoryGb": 640, "recommended": True}]},
     "supersededBy": ["big-moe-2"], "lifecycleNotices": []}]},
    {"dataAsOf": "2026-11-27", "pagination": {"nextOffset": None}, "items": [
    {"id": "tiny", "name": "Tiny", "sources": [{"url": "https://huggingface.co/acme/tiny-3b"}], "selfHost": None,
     "ollama": {"command": "ollama run tiny:3b", "cloud": False, "sizeGb": 2.1}, "supersededBy": [], "lifecycleNotices": []}]}]
bl_calls = []
def _benchlm(url, headers=None, data=None, timeout=20, method=None):
    assert url.startswith("https://data.benchlm.ai/") and headers["Authorization"] == "Bearer bld_test"
    bl_calls.append(url)
    if "/v1/feed/models" in url:
        return json.dumps(BL_FEED).encode()
    return json.dumps(BL_OPEN[0 if "offset=0" in url else 1]).encode()
os.environ["BENCHLM_API_KEY"] = "bld_test"
tophub.fetch = _benchlm
assert tophub.benchlm_refresh() == 3 and tophub.benchlm_refresh() == 0  # the feed daily, the catalog weekly: nothing more today
assert tophub.benchlm_view()["reads_month"] == 3 and tophub.benchlm_view()["models"] == 9
# the admin's list: our own pair first, then the lab's current best, with today's price, rank and any retirement
ms = tophub.provider_models("openai")
ids = [m["id"] for m in ms]
assert ids[:2] == ["gpt-6.1-terra", "gpt-6.2-sol"] and "gpt-6.2-astra" in ids and "gpt-5" not in ids and "gpt-6.1-sol" not in ids
assert ms[0]["label"] == "GPT-6.1 Terra · $1 / $5 · #9"
old = tophub._choice("openai", "gpt-5", "GPT-5", tophub.lab_models("openai")["gpt-5"])
assert old["stage"] == "deprecated" and old["on"] == "2026-12-11" and old["replacement"] == "gpt-6.2-sol" and old["replacement_name"] == "GPT-6.2 Sol"  # 6.1 Sol was replaced too
v = tophub.value_pick("openai")  # the cheapest within 80% of the lab's best (92.9): Terra (80.2 >= 74.3)
assert v["id"] == "gpt-6.1-terra" and v["best_id"] == "gpt-6.2-astra" and v["cost_day"] < v["best_cost_day"]
tophub.set_ai_settings(provider="openai", model="gpt-6.2-astra")
assert tophub.ai_settings()["model"] == "gpt-6.2-astra"  # a model from BenchLM's list may be picked
tophub.set_ai_settings(model="gpt-5")
assert tophub.ai_settings()["model"] == "gpt-6.1-terra"  # a retiring one is not offered, so it falls back to the first
st = tophub.ai_settings(); st["model"] = "gpt-5"; tophub.meta("ai_settings", json.dumps(st))  # saved before it was retiring
kept = [m for m in tophub.provider_models("openai", "gpt-5") if m["id"] == "gpt-5"]
assert kept and kept[0]["stage"] == "deprecated" and "retiring 2026-12-11" in kept[0]["label"]
tophub.set_ai_settings(per_day=900)
assert tophub.ai_settings()["model"] == "gpt-5"  # saving something else never swaps the model behind the admin's back
tophub.set_ai_settings(provider="", per_day=1000)
# the reviewer hears about retiring models a project names; a newer version is not a match
n = tophub.model_notices("Built on GPT-5.2 Codex for code review. Also works with gpt-5.")
assert [x["model"] for x in n] == ["GPT-5", "GPT-5.2 Codex"] or [x["model"] for x in n] == ["GPT-5.2 Codex", "GPT-5"]
assert any("was shut down on 2026-07-23" in x["status"] for x in n)
assert tophub.model_notices("Uses GPT-5.4 and gpt-5-mini") == [] and tophub.model_notices("") == []
assert tophub.model_notices("A plain tool with no model in it") == []  # "o3" is too short to look for
# a Hugging Face model's Setup and hardware from BenchLM's sizing
hfm = {"source": "huggingface", "sort": "model", "name": "acme/Big-MoE", "params": None}
assert tophub.effort_rule(hfm, []) == "hard" and tophub.effort_rule({**hfm, "name": "ACME/tiny-3b"}, []) == "easy"
f = tophub.self_host_facts(hfm)
assert f["recommended_hardware"].startswith("8× NVIDIA H100") and "16B active" in f["parameters"] and f["newer_version"] == "big-moe-2"
assert tophub.too_big(hfm, {"verdict": "worth"})["verdict"] == "maybe"  # 552B, known from BenchLM though the repo gave no size
assert tophub.self_host_facts({"source": "github", "sort": "repo", "name": "acme/Big-MoE"}) is None
os.environ.pop("BENCHLM_API_KEY", None)
tophub.fetch = _real_fetch
# search engines: the IndexNow key is kept, a local copy never pings, and the README badge shows the verdict
k = tophub.indexnow_key()
assert len(k) == 32 and tophub.indexnow_key() == k
_site = tophub.SITE
tophub.SITE = "http://localhost:8091"
assert tophub.indexnow() == 0  # only the real https site pings
tophub.SITE = _site
_fetch, sent = tophub.fetch, []
tophub.fetch = lambda url, headers=None, data=None, timeout=20, method=None: sent.append(json.loads(data))
try:
    n = tophub.indexnow()
finally:
    tophub.fetch = _fetch
assert n and sent[0]["key"] == k and sent[0]["keyLocation"].endswith(k + ".txt") and f"{tophub.SITE}/" in sent[0]["urlList"]
assert tophub.meta("indexnow_at")
b = tophub.badge_svg({"verdict": "worth"})
assert "Worth it" in b and "#3FCF8E" in b and b.startswith("<svg")
assert "Not reviewed yet" in tophub.badge_svg(None)

# tested by Nextfit: every stored result reads, a hand note wins over the automatic words, failures are said
import json, tested
assert tested.RESULTS and all(t["state"] in tested.BADGE and t["en"] and t["ar"] and t["date"] for t in tested.RESULTS.values())
with open(os.path.join(tested.DIR, "notes.json"), encoding="utf-8") as f:
    assert set(json.load(f)) <= set(tested.RESULTS)  # no note without a run behind it
d = tempfile.mkdtemp()
ans = {"ok": True, "text": "391"}
with open(os.path.join(d, "m.jsonl"), "w", encoding="utf-8") as f:
    for r in ({"id": "hf:o/a", "sort": "model", "runs": True, "tested_at": "2026-12-08", "tokens_per_s": 31.4, "gpu_gb": 3.61, "download_gb": 3.5, "load_s": 9,
               "own_code": True, "chat": True, "versions": {"transformers": "5"}, "answers": {"sum": ans, "fact": {**ans, "ok": False}}},
              {"id": "hf:o/b", "sort": "model", "runs": False, "tested_at": "2026-12-08", "errors": ["boom"]}):
        f.write(json.dumps(r) + chr(10))
with open(os.path.join(d, "notes.json"), "w", encoding="utf-8") as f:
    json.dump({"hf:o/a": {"answers": {"sum": False, "fact": True}}, "hf:o/b": {"state": "failed", "en": "Needs a newer library.", "ar": "يحتاج مكتبة أحدث."}}, f)
t = tested.load(d)
assert t["hf:o/a"]["state"] == "ok" and t["hf:o/a"]["answers"] == {"sum": False, "fact": True} and t["hf:o/a"]["right"] == 1 and "31 tokens" in t["hf:o/a"]["en"] and "own code" in t["hf:o/a"]["en"]
assert t["hf:o/b"]["state"] == "failed" and t["hf:o/b"]["en"] == "Needs a newer library." and t["hf:o/b"]["by_hand"]
assert "did not run" in tophub.badge_svg({"verdict": "worth", "tested": t["hf:o/b"]}, test=True)
assert "not tested yet" in tophub.badge_svg({"verdict": "worth"}, test=True)
page = tophub.tested_page()
assert "%%" not in page and "adsbygoogle" not in page  # no ads where the Kaggle runs are shown
# share cards: a real PNG of the right size, and each project's page points at its own
it = tophub.item("gh:o/ai1")
png = tophub.og_for(it)
assert png[:8] == bytes.fromhex("89504e470d0a1a0a") and struct.unpack(">II", png[16:24]) == (1200, 630)
assert tophub.og_for(it) is png  # drawn once, then kept
assert "/og/gh:o/ai1.png?v=" in tophub.project_page(it) and tophub.og_url(it) in tophub.project_page(it)
assert tophub.og_fit("name112", "x" * 200, 400).endswith("…") and tophub.og_width("name112", tophub.og_fit("name112", "x" * 200, 400)) <= 400
assert tophub.og_plain("Café “quoted” 日本", "reason") == 'Cafe "quoted"'

# spotted early: counting starts once, and a Worth it project that grew shows up with its count then and now
tophub.track_spotted()
start = tophub.db().execute("SELECT tracked_at, tracked_stars, worth_at FROM items WHERE id='gh:o/ai1'").fetchone()
assert start["tracked_at"] and start["worth_at"]
tophub.db().execute("UPDATE items SET stars=? WHERE id='gh:o/ai1'", (start["tracked_stars"] + 4000,)); tophub.db().commit()
tophub.track_spotted()
assert tophub.db().execute("SELECT tracked_stars FROM items WHERE id='gh:o/ai1'").fetchone()[0] == start["tracked_stars"]  # never moved
early = tophub.spotted()
assert [x["id"] for x in early] == ["gh:o/ai1"] and "o/ai1" in tophub.early_page()

# the MCP server: the handshake, the tools, and answers that link back to Nextfit
r = tophub.mcp_handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}, "t")
assert r["result"]["protocolVersion"] == "2025-06-18" and r["result"]["capabilities"]["tools"] is not None
assert tophub.mcp_handle({"jsonrpc": "2.0", "method": "notifications/initialized"}, "t") is None
names = [t["name"] for t in tophub.mcp_handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, "t")["result"]["tools"]]
assert names == ["search_projects", "get_project", "list_topics", "spotted_early"]
call = lambda name, args: tophub.mcp_handle({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": name, "arguments": args}}, "t")["result"]
got = call("search_projects", {"topic": "ai", "verdict": "worth", "limit": 2})
assert not got["isError"] and got["structuredContent"]["items"] and all(x["topic"] == "ai" for x in got["structuredContent"]["items"])
assert f"{tophub.SITE}/p/gh:o/ai" in got["content"][0]["text"]
one = call("get_project", {"project": "gh:o/ai1"})
assert one["structuredContent"]["verdict"] == "Worth it" and "pip install x" in one["content"][0]["text"]
assert call("get_project", {"project": "gh:nobody/nothing-here"})["structuredContent"] == {"found": False}
assert "Topics:" in call("list_topics", {})["content"][0]["text"]
assert "o/ai1" in call("spotted_early", {})["content"][0]["text"]
assert tophub.mcp_handle({"jsonrpc": "2.0", "id": 4, "method": "nope"}, "t")["error"]["code"] == -32601
assert tophub.mcp_handle({"jsonrpc": "2.0", "id": 5, "method": "tools/call", "params": {"name": "nope"}}, "t")["error"]["code"] == -32602
# repos GitHub took down leave the catalog; a network error or a rate limit never drops anything
reviewed("gh:o/taken-down", "ai")
_gj = tophub.get_json
def _gh(url, headers=None, data=None, timeout=20):
    if url.endswith("/repos/o/taken-down"):
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
    if url.endswith("/repos/o/ai2"):
        raise urllib.error.HTTPError(url, 403, "rate limited", {}, None)
    return {"full_name": url.rsplit("/repos/", 1)[1]}
tophub.get_json = _gh
try:
    assert tophub.prune_gone(["gh:o/taken-down", "gh:o/ai2", "gh:o/ai1", "hf:org/model-GGUF"]) == ["gh:o/taken-down"]
    assert not tophub.item("gh:o/taken-down") and tophub.item("gh:o/ai2") and tophub.item("gh:o/ai1")
    tophub.meta("gone_cursor", "")
    tophub.sweep_gone(2)
    assert tophub.meta("gone_cursor")  # it moves on through the catalog
finally:
    tophub.get_json = _gj
# AI assistants and scripts get a plain answer page that says Nextfit is a directory; browsers and search engines get the app
assert tophub.is_agent("Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; Claude-User/1.0; +Claude-User@anthropic.com)")
assert tophub.is_agent("Mozilla/5.0 AppleWebKit/537.36; compatible; ChatGPT-User/1.0; +https://openai.com/bot")
assert tophub.is_agent("python-httpx/0.27") and tophub.is_agent("")
assert not tophub.is_agent("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36")
assert not tophub.is_agent("Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)")
assert not tophub.is_agent("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Claude/18.1 Chrome/156.0 Safari/537.36")
assert not tophub.is_agent("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1")
assert tophub.is_agent("Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko; compatible; PerplexityBot/1.0; +https://perplexity.ai/perplexitybot)")
assert tophub.is_agent("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/131.0 Safari/537.36")
assert tophub.fts_any("best repo for ui guidelines") == '"ui"* OR "guidelines"*' and tophub.fts_any("tools") == ""
sp = tophub.search_page("")
assert "Nextfit is a directory" in sp and "noindex" in sp and "/search?q=" in sp
assert "Nextfit is a directory" in tophub.llms_txt() and "directory" in tophub.MCP_INSTRUCTIONS
assert "For AI assistants" in tophub.landing_seo("<html><head></head><body class=x><nav class=\"nav\" id=\"nav\" aria-label=\"Topics\"></nav></body></html>")
print("ok")

# LinkedIn opens its post box with a written post (the verdict, reason and link), and the card's title says the verdict
pp = tophub.project_page(it)
assert "linkedin.com/feed/?shareActive=true&amp;text=" in pp and "share-offsite" not in pp
assert "Full%20review%20on%20Nextfit" in pp and f'og:title" content="{it["name"]}: ' in pp
# ---------- hand-written cards, and the model only for new projects ----------
import shutil
_cards = tempfile.mkdtemp()
tophub.CARDS = _cards
json.dump({"id": "gh:hand/made", "what": "Written by hand.", "who": "Us", "verdict": "maybe", "reason": "Young.", "effort": "medium",
           "run": ["python3 app.py"], "uses": ["coding", "nonsense"]}, open(os.path.join(_cards, "hand__made.json"), "w"))
open(os.path.join(_cards, "broken.json"), "w").write("{not json")
_t = tophub.iso(tophub.now())
with tophub.lock:
    for pid, days in (("gh:hand/made", 0), ("gh:fresh/one", 1), ("gh:old/one", 30), ("gh:asked/old", 30)):
        tophub.upsert({**gh, "id": pid, "name": pid[3:], "stars": 9999}, tophub.iso(tophub.now() - timedelta(days=days)))
        tophub.db().execute("UPDATE items SET first_seen=?, worded_at=NULL WHERE id=?", (tophub.iso(tophub.now() - timedelta(days=days)), pid))
    tophub.db().execute("UPDATE items SET priority=1 WHERE id='gh:asked/old'")
    tophub.db().commit()
assert list(tophub.manual_cards()) == ["gh:hand/made"]  # the unreadable file is skipped, not fatal
ids = [i["id"] for i in tophub.to_do(0, 500)[0]]
assert "gh:fresh/one" in ids and "gh:asked/old" in ids  # new, or asked for by name
assert "gh:old/one" not in ids and "gh:hand/made" not in ids  # old ones keep their quick card; hand-written never go to the model
assert tophub.apply_manual_cards() == 1 and tophub.apply_manual_cards() == 0
hm = tophub.item("gh:hand/made")
assert hm["what"] == "Written by hand." and hm["verdict"] == "maybe" and hm["worded"] and hm["uses"] == ["coding"] and hm["run"] == ["python3 app.py"]
with tophub.lock:  # a re-read rebuilds the card from what is stored; the next cycle puts the hand-written words back
    tophub.db().execute("UPDATE items SET card=json_set(card, '$.what', 'changed') WHERE id='gh:hand/made'")
    tophub.db().commit()
assert tophub.apply_manual_cards() == 1 and tophub.item("gh:hand/made")["what"] == "Written by hand."
shutil.rmtree(_cards)
tophub.CARDS = os.path.join(os.path.dirname(os.path.abspath(tophub.__file__)), "cards")
assert "gh:nasurm/scout" in tophub.manual_cards()  # the repo's own card is valid
# ---------- review prompt caching: fixed instructions first and cached, the projects after; tokens counted ----------
sent = []
def _claude_fetch(url, headers=None, data=None, timeout=20, method=None):
    sent.append(json.loads(data))
    return json.dumps({"content": [{"type": "text", "text": "{}"}], "stop_reason": "end_turn",
                       "usage": {"input_tokens": 300, "cache_read_input_tokens": 950, "cache_creation_input_tokens": 0, "output_tokens": 120}}).encode()
tophub.fetch = _claude_fetch
h1, r1 = tophub.review_prompt("A (x)", '{"id": "gh:a/b"}')
h2, _ = tophub.review_prompt("A (x)", '{"id": "gh:c/d"}')
assert h1 == h2 and "{repos}" not in h1 and "- model: size" in h1 and h1.rstrip().endswith("Projects:")
tophub.ask(("claude", None, "k", "claude-sonnet-5-5"), (h1, r1))
c = sent[-1]["messages"][0]["content"]
assert c[0]["cache_control"] == {"type": "ephemeral"} and c[0]["text"] == h1 and c[1]["text"] == r1 and "cache_control" not in c[1]
t = tophub.claude_tokens()
assert t["cache_read_input_tokens"] >= 950 and t["calls"] >= 1
tophub.fetch = _real_fetch
# ---------- re-reviews through a Claude batch: sent once, collected when ended, hand-written cards left alone ----------
_real_read, _real_ep = tophub.read_item, tophub.claude_ep
tophub.read_item = lambda it: ("A README.", {"package.json"}, None, {})
tophub.claude_ep = lambda: ("claude", None, "k", "claude-sonnet-5-5")
calls = []
def _batch_fetch(url, headers=None, data=None, timeout=20, method=None):
    calls.append((url, json.loads(data) if data else None))
    if url.endswith("/v1/messages/batches"):
        return json.dumps({"id": "msgbatch_1", "processing_status": "in_progress"}).encode()
    if url.endswith("/v1/messages/batches/msgbatch_1"):
        return json.dumps({"id": "msgbatch_1", "processing_status": "ended", "results_url": "https://api.anthropic.com/r/1"}).encode()
    if url == "https://api.anthropic.com/r/1":
        ans = {"items": [{"id": "gh:fresh/one", "what": "Rewritten in a batch.", "verdict": "maybe", "reason": "Young.", "effort": "medium"}]}
        return (json.dumps({"custom_id": "r0", "result": {"type": "succeeded", "message": {"content": [{"type": "text", "text": json.dumps(ans)}],
                "usage": {"input_tokens": 10, "output_tokens": 5}}}}) + "\n").encode()
    raise AssertionError(url)
tophub.fetch = _batch_fetch
tophub.CARDS = _cards = tempfile.mkdtemp()
json.dump({"id": "gh:old/one", "what": "Mine.", "verdict": "maybe"}, open(os.path.join(_cards, "o.json"), "w"))
r = tophub.rereview(["gh:fresh/one", "gh:old/one", "gh:nope/none"])
assert r == {"batch": "msgbatch_1", "requests": 1, "projects": 1}  # the hand-written and the unknown ones are not sent
req = calls[0][1]["requests"][0]
assert req["custom_id"] == "r0" and req["params"]["messages"][0]["content"][0]["cache_control"] == {"type": "ephemeral"} and "fallbacks" not in req["params"]
assert "error" in tophub.rereview(["gh:fresh/one"])  # one batch at a time
assert tophub.collect_batch() == 1 and tophub.item("gh:fresh/one")["what"] == "Rewritten in a batch."
assert not tophub.meta("review_batch") and tophub.collect_batch() == 0
shutil.rmtree(_cards)
tophub.CARDS = os.path.join(os.path.dirname(os.path.abspath(tophub.__file__)), "cards")
tophub.read_item, tophub.claude_ep, tophub.fetch = _real_read, _real_ep, _real_fetch
# ---------- rules from the December 2026 audit ----------
_g = {"source": "github", "sort": "repo", "pushed": tophub.now().strftime("%Y-%m-%d"), "created": "2025-01-01", "stars": 9000, "downloads": 0,
      "licence_kind": "open", "licence": "MIT", "lang": "Python", "readme_len": 5000, "health": "{}"}
assert tophub.guard({**_g, "early": True}, {"verdict": "worth", "effort": "easy"})[0] == "maybe"
assert tophub.guard({**_g, "licence": "cc-by-nc-4.0"}, {"verdict": "worth", "effort": "easy"})[1].endswith("commercial use.")
assert tophub.EARLY.search("A developer preview: expect breaking changes.") and not tophub.EARLY.search("Docs are a work in progress.")
assert tophub.run_from_files({"name": "a/skill", "source": "github", "topic": "skills", "lang": "JavaScript", "tags": ""}, {"package.json"})[0] == []
assert "Facts before impressions" in tophub.review_prompt("x", "y")[0]
tophub.reguard()  # the start-up re-check runs the rules on database rows, not dicts
# While the hub's Qwen serves from Kaggle, Scout asks for "qwen"; otherwise its own model. Errors mean "not live".
os.environ["TOPHUB_LLM_KEY"], os.environ["TOPHUB_LLM_URL"] = "hub-test", "https://hub.test/v1"
_real_fetch = tophub.fetch
def _models(owner):
    def f(url, headers=None, data=None, timeout=20, method=None):
        assert url == "https://hub.test/v1/models" and headers["Authorization"] == "Bearer hub-test"
        return json.dumps({"data": [{"id": "qwen", "owned_by": owner}]}).encode()
    return f
tophub.fetch, tophub._qwen["t"] = _models("kaggle"), 0
assert tophub.qwen_live() and tophub.server_endpoint()[3] == "qwen"
tophub.fetch, tophub._qwen["t"] = _models("freellm"), 0
assert not tophub.qwen_live() and tophub.server_endpoint()[3] == os.environ.get("TOPHUB_LLM_MODEL", "gpt-oss-120b")
def _down(*a, **k): raise OSError("down")
tophub.fetch, tophub._qwen["t"] = _down, 0
assert not tophub.qwen_live()
tophub.fetch = _real_fetch
os.environ.pop("TOPHUB_LLM_KEY"); os.environ.pop("TOPHUB_LLM_URL")
# refresh=True adds the oldest cards after the new ones; without it old cards are left alone
old = tophub.db().execute("SELECT id FROM items WHERE worded_at IS NOT NULL ORDER BY worded_at LIMIT 1").fetchone()
if old:
    tophub.db().execute("UPDATE items SET worded_at=? WHERE id=?", (tophub.iso(tophub.now() - tophub.timedelta(days=40)), old[0]))
    assert old[0] in [i["id"] for i in tophub.to_do(500, 500, refresh=True)[0]]
    assert old[0] not in [i["id"] for i in tophub.to_do(0, 5)[0][:tophub.to_do(0, 5)[1]]]
# project pages: a known id answers 200, the same id in other case moves there (301), a dropped one is Gone (410)
import http.client, threading as _th
_srv = tophub.ThreadingHTTPServer(("127.0.0.1", 0), tophub.Handler)
_th.Thread(target=_srv.serve_forever, daemon=True).start()
def _get(path):
    c = http.client.HTTPConnection("127.0.0.1", _srv.server_address[1], timeout=20)
    c.request("GET", path, headers={"User-Agent": "Mozilla/5.0 (compatible; Googlebot/2.1)"})
    r = c.getresponse()
    out = (r.status, r.getheader("Location"), r.read().decode("utf-8", "replace"))
    c.close()
    return out
_pid = tophub.db().execute("SELECT id FROM items WHERE id LIKE 'gh:%' ORDER BY id LIMIT 1").fetchone()[0]
assert _get("/p/" + _pid)[0] == 200
_st, _loc, _ = _get("/p/" + _pid.upper().replace("GH:", "gh:"))
assert _pid.upper().replace("GH:", "gh:") == _pid or (_st == 301 and _loc == f"{tophub.SITE}/p/{_pid}"), (_st, _loc)
_st, _loc, _ = _get("/p/" + _pid + "/")
assert _st == 301 and _loc == f"{tophub.SITE}/p/{_pid}", (_st, _loc)
_st, _, _body = _get("/p/gh:nobody/never-was")
assert _st == 404 and "noindex" in _body and "/search?q=nobody%20never-was" in _body
tophub.drop(_pid); tophub.db().commit()
_st, _, _body = _get("/p/" + _pid)
assert _st == 410 and "no longer on Nextfit" in _body
assert tophub.was_dropped(_pid) and not tophub.was_dropped("gh:nobody/never-was")
# Google's other fetchers (AdSense, Ads, Search Console's live test) get the real page, not the AI-assistant one
for _ua in ("Mediapartners-Google", "AdsBot-Google (+http://www.google.com/adsbot.html)",
            "Mozilla/5.0 (compatible; Google-InspectionTool/1.0;)", "Mozilla/5.0 (compatible; GoogleOther)"):
    assert not tophub.is_agent(_ua), _ua
# /mcp: a page for people and crawlers (200), 405 only for an MCP client asking for an event stream
_st, _, _body = _get("/mcp")
assert _st == 200 and "Nextfit MCP server" in _body and f"{tophub.SITE}/mcp" in _body and "noindex" not in _body
_c = http.client.HTTPConnection("127.0.0.1", _srv.server_address[1], timeout=20)
_c.request("GET", "/mcp", headers={"Accept": "text/event-stream"})
_r = _c.getresponse(); _r.read(); _c.close()
assert _r.status == 405 and _r.getheader("Allow") == "POST"
_srv.shutdown()
print("ok")

