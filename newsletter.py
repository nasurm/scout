"""Nextfit's briefings: subscriber accounts, personalised newsletters, feedback on recommendations, and the admin view.

A layer on top of the catalog in tophub.py, which it never changes: the discovery, the reviews, the verdicts, the
confidence and the scores stay exactly as they are. Personalisation only chooses, among the projects the catalog already
judged "Worth it" in a full review, which ones to put in front of each subscriber, and how much detail to show.

Accounts follow Kalemat's approach: sign in with your own email and a 6-digit code (stored hashed, 10 minutes, 5 tries,
at most 5 a hour per address), then a signed, http-only session cookie. The admin view needs the signed-in address to be
one of NEXTFIT_ADMIN_EMAILS plus a second factor: a current authenticator code when NEXTFIT_ADMIN_TOTP_SECRET is set, or
else an admin password the admin chooses on the admin page on first visit (stored as a salted PBKDF2 hash; it can be
reset only within 15 minutes of a fresh email-code sign-in). Remembered for 12 hours in a signed cookie scoped to /api/admin.

Email goes through Resend (RESEND_API_KEY + EMAIL_FROM) or Gmail (GMAIL_USER + GMAIL_APP_PASSWORD), as in Kalemat. With
neither, nothing is sent: sign-in is closed (except with NEXTFIT_DEV=1, where codes print to the server log) and due
briefings are written to STATE_DIRECTORY/outbox and recorded as "held", never as "sent".

Tables (added next to the catalog's, never replacing them): subscribers, login_codes, briefings, recommendations,
feedback, events, admin_log.
"""
import base64, hashlib, hmac, html, json, os, re, secrets, smtplib, ssl, struct, time, urllib.error, urllib.parse, urllib.request
from datetime import timedelta
from email.message import EmailMessage
from http.cookies import SimpleCookie

import tophub as hub

HERE = os.path.dirname(os.path.abspath(__file__))
DEV = os.environ.get("NEXTFIT_DEV") == "1"
OUTBOX = os.path.join(hub.STATE, "outbox")

PERSONAS = ("vibecoder", "developer", "founder", "explorer")
LEVELS = ("simple", "practical", "technical")
FREQ_DAYS = {"daily": 1, "weekly": 7, "monthly": 30}
MAX_ITEMS = {"daily": 4, "weekly": 6, "monthly": 8}   # at most; an edition carries only what qualifies
ACTIONS = ("saved", "tried", "using", "not_relevant", "cleared")
REASONS = ("wrong_topic", "too_advanced", "too_basic", "not_useful", "have_alternative")
NEW_DAYS = 30            # "genuinely new": first discovered by Nextfit in the last 30 days
PENDING_DAYS = 7         # an address that never confirmed is forgotten after a week

# Which topics each persona leans to when they pick no interests, and a small nudge for how hard a setup suits them.
PERSONA_TOPICS = {
    "vibecoder": ("ai", "devtools", "web", "auto", "creative"),
    "developer": ("devtools", "web", "data", "ops", "security", "ai"),
    "founder": ("biz", "auto", "productivity", "ai", "data"),
    "explorer": ("learn", "ai", "creative", "productivity", "language"),
}
PERSONA_EFFORT = {
    "vibecoder": {"easy": 0.6, "medium": 0.2, "hard": -0.5},
    "explorer": {"easy": 0.6, "medium": 0.0, "hard": -0.7},
    "founder": {"easy": 0.4, "medium": 0.1, "hard": -0.4},
    "developer": {},
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS subscribers (
  id INTEGER PRIMARY KEY,
  email TEXT NOT NULL UNIQUE,         -- lower-cased; never served outside the owner's own account and the admin view
  persona TEXT, interests TEXT,       -- vibecoder | developer | founder | explorer ; JSON list of topic ids
  level TEXT,                         -- simple | practical | technical
  newsletter INTEGER NOT NULL DEFAULT 0, frequency TEXT,   -- explicit opt-in ; daily | weekly | monthly
  created_at TEXT NOT NULL, confirmed_at TEXT, updated_at TEXT,
  subscribed_at TEXT, unsubscribed_at TEXT, last_seen_at TEXT
);
CREATE TABLE IF NOT EXISTS login_codes (
  email TEXT PRIMARY KEY, code_hash TEXT, expires REAL, attempts INTEGER, window_start REAL, sent INTEGER, prefs TEXT
);
CREATE TABLE IF NOT EXISTS briefings (
  id INTEGER PRIMARY KEY, subscriber_id INTEGER NOT NULL, created_at TEXT NOT NULL,
  status TEXT NOT NULL,               -- sent | held (no email provider) | skipped (nothing qualified) | failed
  frequency TEXT, level TEXT, items INTEGER DEFAULT 0, error TEXT
);
CREATE INDEX IF NOT EXISTS briefings_sub ON briefings(subscriber_id, created_at);
CREATE INDEX IF NOT EXISTS briefings_at ON briefings(created_at);
CREATE TABLE IF NOT EXISTS recommendations (
  subscriber_id INTEGER NOT NULL, item_id TEXT NOT NULL, briefing_id INTEGER NOT NULL, created_at TEXT NOT NULL,
  relevance REAL, clicked_at TEXT,
  PRIMARY KEY (subscriber_id, item_id)   -- one delivery per subscriber and project, ever
);
CREATE INDEX IF NOT EXISTS recs_at ON recommendations(created_at);
CREATE TABLE IF NOT EXISTS feedback (
  id INTEGER PRIMARY KEY, subscriber_id INTEGER NOT NULL, item_id TEXT NOT NULL, created_at TEXT NOT NULL,
  action TEXT NOT NULL,               -- saved | tried | using | not_relevant | cleared ; the latest row is the state
  reason TEXT, note TEXT, via TEXT    -- reason only for not_relevant ; via: email | account | page
);
CREATE INDEX IF NOT EXISTS feedback_sub ON feedback(subscriber_id, item_id, id);
CREATE INDEX IF NOT EXISTS feedback_at ON feedback(created_at);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, kind TEXT NOT NULL,  -- invite_shown | invite_dismissed | flow_started (no
  subscriber_id INTEGER, item_id TEXT, detail TEXT               -- subscriber: anonymous counts) | signup | subscribe |
);                                                              -- unsubscribe | prefs | frequency | click
CREATE INDEX IF NOT EXISTS events_at ON events(kind, at);
CREATE INDEX IF NOT EXISTS events_sub ON events(subscriber_id, at);
CREATE TABLE IF NOT EXISTS admin_log (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, admin TEXT NOT NULL, action TEXT NOT NULL, subscriber_id INTEGER, detail TEXT
);
"""


def setup():
    with hub.lock:
        hub.db().executescript(SCHEMA)
        hub.db().commit()


def now_iso():
    return hub.iso(hub.now())


def db():
    return hub.db()


# ---------- secrets, signatures and codes ----------

_secret = None


def secret():
    """NEXTFIT_AUTH_SECRET, or one made once and kept in the private database."""
    global _secret
    if _secret is None:
        s = os.environ.get("NEXTFIT_AUTH_SECRET") or hub.meta("auth_secret")
        if not s:
            s = secrets.token_urlsafe(48)
            hub.meta("auth_secret", s)
        _secret = s.encode()
    return _secret


def b64(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def unb64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def sign(value):
    return b64(hmac.new(secret(), value.encode(), hashlib.sha256).digest())


def same(a, b):
    return hmac.compare_digest(str(a).encode(), str(b).encode())


def token(payload, days=None):
    """A signed link token: who, which project, what to do. Lets an email's links work without signing in, for that one thing."""
    if days:
        payload = {**payload, "e": int(time.time() + days * 86400)}
    body = b64(json.dumps(payload, separators=(",", ":")).encode())
    return body + "." + sign("t|" + body)


def read_token(t):
    try:
        body, mac = (t or "").split(".", 1)
        if not same(mac, sign("t|" + body)):
            return None
        p = json.loads(unb64(body))
        return None if p.get("e") and p["e"] < time.time() else p
    except Exception:
        return None


def totp_ok(secret_b32, code):
    """RFC 6238 (the codes authenticator apps show): SHA-1, 30-second steps, one step of drift either way."""
    given = re.sub(r"\D", "", code or "")
    if len(given) != 6 or not secret_b32:
        return False
    key = base64.b32decode(re.sub(r"[\s=-]", "", secret_b32).upper() + "=" * (-len(re.sub(r"[\s=-]", "", secret_b32)) % 8))
    ok = False
    for drift in (-1, 0, 1):
        h = hmac.new(key, struct.pack(">Q", int(time.time() // 30) + drift), hashlib.sha1).digest()
        o = h[-1] & 15
        ok |= same(f"{(struct.unpack('>I', h[o:o + 4])[0] & 0x7FFFFFFF) % 1000000:06d}", given)
    return ok


def code_hash(email, code):
    return sign(f"c|{email}|{code}")


EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s.]{2,}$")


def norm_email(e):
    e = (e or "").strip().lower()
    return e if len(e) <= 254 and EMAIL_RE.match(e) else ""


_hits = {}


def limited(key, n, window):
    """True when key was seen n times in the last window seconds (kept in memory; enough for one small server)."""
    t = time.time()
    seen = [x for x in _hits.get(key, []) if x > t - window]
    if len(seen) >= n:
        _hits[key] = seen
        return True
    _hits[key] = seen + [t]
    if len(_hits) > 5000:
        for k in list(_hits)[:2500]:
            del _hits[k]
    return False


# ---------- email ----------

def mail_via():
    if os.environ.get("RESEND_API_KEY") and os.environ.get("EMAIL_FROM"):
        return "resend"
    if os.environ.get("GMAIL_USER") and os.environ.get("GMAIL_APP_PASSWORD"):
        return "gmail"
    return ""


def send_mail(to, subject, html_body, text, headers=None):
    """(ok, error). Never raises."""
    via = mail_via()
    try:
        if via == "resend":
            data = {"from": os.environ["EMAIL_FROM"], "to": [to], "subject": subject, "html": html_body, "text": text}
            if headers:
                data["headers"] = headers
            req = urllib.request.Request("https://api.resend.com/emails", data=json.dumps(data).encode(), method="POST",
                                         headers={"Authorization": "Bearer " + os.environ["RESEND_API_KEY"], "Content-Type": "application/json",
                                                  "User-Agent": hub.UA})
            with urllib.request.urlopen(req, timeout=15) as r:
                return 200 <= r.status < 300, ""
        if via == "gmail":
            m = EmailMessage()
            m["From"] = f"Nextfit <{os.environ['GMAIL_USER']}>"
            m["To"], m["Subject"] = to, subject
            for k, v in (headers or {}).items():
                m[k] = v
            m.set_content(text)
            m.add_alternative(html_body, subtype="html")
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=20) as s:
                s.login(os.environ["GMAIL_USER"], re.sub(r"\s+", "", os.environ["GMAIL_APP_PASSWORD"]))
                s.send_message(m)
            return True, ""
        return False, "no email provider configured"
    except urllib.error.HTTPError as e:
        return False, f"{via} HTTP {e.code}"
    except Exception as e:
        return False, f"{via} {type(e).__name__}"


def sign_in_open():
    return bool(mail_via()) or DEV


# ---------- subscribers ----------

def clean_prefs(p):
    """Only what we need, only values we know."""
    p = p if isinstance(p, dict) else {}
    out = {}
    if p.get("persona") in PERSONAS:
        out["persona"] = p["persona"]
    if isinstance(p.get("interests"), list):
        out["interests"] = [t for t in dict.fromkeys(p["interests"]) if t in hub.TOPIC][:12]
    if p.get("level") in LEVELS:
        out["level"] = p["level"]
    if "newsletter" in p:
        out["newsletter"] = bool(p["newsletter"])
    if p.get("frequency") in FREQ_DAYS:
        out["frequency"] = p["frequency"]
    return out


def event(kind, sid=None, item_id=None, detail=None, at=None):
    db().execute("INSERT INTO events(at, kind, subscriber_id, item_id, detail) VALUES(?,?,?,?,?)",
                 (at or now_iso(), kind, sid, item_id, json.dumps(detail) if isinstance(detail, (dict, list)) else detail))


def subscriber(sid):
    return db().execute("SELECT * FROM subscribers WHERE id=?", (sid,)).fetchone()


def apply_prefs(sid, prefs, actor_event=True):
    """Saves preferences; turning the newsletter on or off is recorded with its time, for the delivery path and the metrics."""
    s = subscriber(sid)
    if not s or not prefs:
        return
    t = now_iso()
    sets, args = ["updated_at=?"], [t]
    if "persona" in prefs:
        sets.append("persona=?"); args.append(prefs["persona"])
    if "interests" in prefs:
        sets.append("interests=?"); args.append(json.dumps(prefs["interests"]))
    if "level" in prefs:
        sets.append("level=?"); args.append(prefs["level"])
    freq = prefs.get("frequency")
    if freq and freq != s["frequency"]:
        sets.append("frequency=?"); args.append(freq)
        if s["frequency"] and actor_event:
            event("frequency", sid, detail={"from": s["frequency"], "to": freq})
    if "newsletter" in prefs and bool(prefs["newsletter"]) != bool(s["newsletter"]):
        if prefs["newsletter"]:
            sets += ["newsletter=1", "subscribed_at=?", "unsubscribed_at=NULL"]; args.append(t)
            if not freq and not s["frequency"]:
                sets.append("frequency='weekly'")
            event("subscribe", sid)
        else:
            sets += ["newsletter=0", "unsubscribed_at=?"]; args.append(t)
            event("unsubscribe", sid)
    db().execute(f"UPDATE subscribers SET {', '.join(sets)} WHERE id=?", args + [sid])
    if actor_event and any(k in prefs for k in ("persona", "interests", "level")):
        event("prefs", sid, detail={k: prefs[k] for k in ("persona", "interests", "level") if k in prefs})


def unsubscribe(sid, how):
    with hub.lock:
        s = subscriber(sid)
        if s and s["newsletter"]:
            db().execute("UPDATE subscribers SET newsletter=0, unsubscribed_at=?, updated_at=? WHERE id=?", (now_iso(), now_iso(), sid))
            event("unsubscribe", sid, detail=how)
        db().commit()
    return bool(s)


def request_code(email, prefs, addr):
    """Sends a sign-in code. The answer is the same whether or not the address has an account."""
    if not sign_in_open():
        return 503, {"error": "email_off"}
    email = norm_email(email)
    if not email:
        return 400, {"error": "email"}
    if limited("code-ip:" + addr, 12, 3600):
        return 429, {"error": "slow_down"}
    code = f"{secrets.randbelow(10 ** 6):06d}"
    t = time.time()
    with hub.lock:
        row = db().execute("SELECT window_start, sent FROM login_codes WHERE email=?", (email,)).fetchone()
        fresh = not row or t - row["window_start"] > 3600
        if not fresh and row["sent"] >= 5:
            return 429, {"error": "slow_down"}
        db().execute("""INSERT INTO login_codes(email, code_hash, expires, attempts, window_start, sent, prefs) VALUES(?,?,?,0,?,1,?)
                        ON CONFLICT(email) DO UPDATE SET code_hash=excluded.code_hash, expires=excluded.expires, attempts=0,
                        window_start=?, sent=?, prefs=excluded.prefs""",
                     (email, code_hash(email, code), t + 600, t, json.dumps(clean_prefs(prefs)) if prefs else None,
                      t if fresh else row["window_start"], 1 if fresh else row["sent"] + 1))
        if not db().execute("SELECT 1 FROM subscribers WHERE email=?", (email,)).fetchone():
            db().execute("INSERT INTO subscribers(email, created_at) VALUES(?,?)", (email, now_iso()))  # pending until confirmed
        db().commit()
    spaced = code[:3] + " " + code[3:]
    if not mail_via():
        print(json.dumps({"evt": "dev_sign_in_code", "to": email, "code": code}), flush=True)  # NEXTFIT_DEV only
        return 200, {"ok": True, "dev": True}
    body = (f'<div style="font-family:Arial,sans-serif;max-width:440px;margin:24px auto;padding:28px;border:1px solid #E3E8F0;border-radius:18px;color:#111827">'
            f'<p style="font-size:20px;font-weight:bold;margin:0 0 8px">Your Nextfit code</p><p style="margin:0 0 20px;color:#364152">Type it on the page to continue. It works for 10 minutes.</p>'
            f'<p style="font-size:34px;letter-spacing:8px;font-weight:bold;text-align:center;margin:0 0 20px;font-family:Menlo,Consolas,monospace">{spaced}</p>'
            f'<p style="font-size:13px;color:#667085;margin:0">If you did not ask for it, ignore this email; nothing happens.</p></div>')
    ok, err = send_mail(email, f"Your Nextfit code: {spaced}", body, f"Your Nextfit code: {spaced}\nIt works for 10 minutes. If you did not ask for it, ignore this email.")
    if not ok:
        print(json.dumps({"evt": "email_send_failed", "kind": "code", "error": err}), flush=True)
        return 502, {"error": "send_failed"}
    return 200, {"ok": True}


def verify_code(email, code):
    """(subscriber id, is_new) when the code is right, else None. A right code is used up."""
    email = norm_email(email)
    given = re.sub(r"\D", "", code or "")
    with hub.lock:
        row = db().execute("SELECT * FROM login_codes WHERE email=?", (email,)).fetchone()
        if not row or row["expires"] < time.time() or row["attempts"] >= 5:
            return None
        if not same(row["code_hash"], code_hash(email, given)):
            db().execute("UPDATE login_codes SET attempts=attempts+1 WHERE email=?", (email,))
            db().commit()
            return None
        db().execute("UPDATE login_codes SET expires=0, prefs=NULL WHERE email=?", (email,))
        s = db().execute("SELECT * FROM subscribers WHERE email=?", (email,)).fetchone()
        if not s:
            db().execute("INSERT INTO subscribers(email, created_at) VALUES(?,?)", (email, now_iso()))
            s = db().execute("SELECT * FROM subscribers WHERE email=?", (email,)).fetchone()
        new = not s["confirmed_at"]
        t = now_iso()
        db().execute("UPDATE subscribers SET confirmed_at=COALESCE(confirmed_at, ?), last_seen_at=? WHERE id=?", (t, t, s["id"]))
        if new:
            event("signup", s["id"])
        prefs = json.loads(row["prefs"]) if row["prefs"] else {}
        if prefs:
            apply_prefs(s["id"], prefs, actor_event=not new)
        db().commit()
    return s["id"], new


def public_sub(s):
    """The subscriber's own view of their account."""
    return {"email": s["email"], "persona": s["persona"], "interests": json.loads(s["interests"] or "[]"), "level": s["level"],
            "newsletter": bool(s["newsletter"]), "frequency": s["frequency"], "since": (s["confirmed_at"] or "")[:10],
            "subscribed_at": s["subscribed_at"], "unsubscribed_at": s["unsubscribed_at"]}


# ---------- feedback ----------

def item_states(sid):
    """The latest action per project for this subscriber."""
    rows = db().execute("""SELECT f.* FROM feedback f JOIN (SELECT item_id, MAX(id) m FROM feedback WHERE subscriber_id=? GROUP BY item_id) x
                           ON f.id = x.m ORDER BY f.id DESC""", (sid,)).fetchall()
    return {r["item_id"]: r for r in rows}


def record_feedback(sid, item_id, action, reason=None, note=None, via="account"):
    if action not in ACTIONS or not db().execute("SELECT 1 FROM items WHERE id=?", (item_id,)).fetchone():
        return False
    if action == "not_relevant":
        reason = reason if reason in REASONS else None
        note = re.sub(r"\s+", " ", (note or "")).strip()[:200] or None
    else:
        reason = note = None
    with hub.lock:
        db().execute("INSERT INTO feedback(subscriber_id, item_id, created_at, action, reason, note, via) VALUES(?,?,?,?,?,?,?)",
                     (sid, item_id, now_iso(), action, reason, note, via))
        db().commit()
    return True


def taste(sid):
    """What this subscriber's feedback says, as small nudges per topic and per setup effort. Never touches the review."""
    topic, effort = {}, {}
    for r in db().execute("""SELECT f.action, f.reason, i.topic, i.card FROM feedback f JOIN items i ON i.id=f.item_id
                             WHERE f.subscriber_id=? ORDER BY f.id DESC LIMIT 300""", (sid,)):
        tp = r["topic"]
        ef = (json.loads(r["card"]) if r["card"] else {}).get("effort") or ""
        if r["action"] in ("tried", "using", "saved"):
            topic[tp] = topic.get(tp, 0) + 0.4
        elif r["action"] == "not_relevant":
            if r["reason"] == "wrong_topic":
                topic[tp] = topic.get(tp, 0) - 1.0
            elif r["reason"] in ("not_useful", None):
                topic[tp] = topic.get(tp, 0) - 0.4
            elif r["reason"] == "have_alternative":
                topic[tp] = topic.get(tp, 0) - 0.2
            elif r["reason"] == "too_advanced":
                effort["hard"] = effort.get("hard", 0) - 1.0
                effort["medium"] = effort.get("medium", 0) - 0.3
            elif r["reason"] == "too_basic":
                effort["easy"] = effort.get("easy", 0) - 1.0
    return {k: max(-3, min(2, v)) for k, v in topic.items()}, {k: max(-3, min(1, v)) for k, v in effort.items()}


# ---------- matching ----------

def qualifying(at=None):
    """Projects good enough for any briefing: discovered in the last NEW_DAYS days and judged "Worth it" in a full review
    (Nextfit's own rule: "Worth it" only ever comes from one). The catalog's verdict is used as it is."""
    at = at or hub.now()
    rows = db().execute("""SELECT * FROM items WHERE verdict='worth' AND worded_at IS NOT NULL AND first_seen >= ?
                           ORDER BY score DESC LIMIT 400""", (hub.iso(at - timedelta(days=NEW_DAYS)),)).fetchall()
    out = []
    for r in rows:
        it = hub.out_item(r)
        if it["verdict"] == "worth" and it["worded"]:
            out.append((r, it))
    return out


def relevance(s, r, it, tastes):
    """How well a qualifying project matches this subscriber, or None when it does not match at all."""
    interests = json.loads(s["interests"] or "[]")
    leaning = PERSONA_TOPICS.get(s["persona"] or "", ())
    if interests and r["topic"] not in interests:
        return None
    if not interests and leaning and r["topic"] not in leaning:
        return None
    by_topic, by_effort = tastes
    if by_topic.get(r["topic"], 0) <= -2:  # they said "wrong topic" about this topic more than once
        return None
    score = (r["score"] or 0) + (1.0 if r["topic"] in leaning else 0)
    score += PERSONA_EFFORT.get(s["persona"] or "", {}).get(it["effort"], 0)
    score += by_topic.get(r["topic"], 0) + by_effort.get(it["effort"], 0)
    return round(score, 3)


def pick_for(s, pool=None, at=None):
    """The projects for this subscriber's next edition, best first: new to them, not acted on, matching their interests."""
    pool = pool if pool is not None else qualifying(at)
    gone = {r["item_id"] for r in db().execute("SELECT item_id FROM recommendations WHERE subscriber_id=?", (s["id"],))}
    gone |= {r["item_id"] for r in db().execute("SELECT DISTINCT item_id FROM feedback WHERE subscriber_id=?", (s["id"],))}
    tastes = taste(s["id"])
    scored = []
    for r, it in pool:
        if r["id"] in gone:
            continue
        rel = relevance(s, r, it, tastes)
        if rel is not None:
            scored.append((rel, it))
    scored.sort(key=lambda x: -x[0])
    return scored[:MAX_ITEMS.get(s["frequency"] or "weekly", 6)]


EFFORT_EN = {"easy": "Easy to set up", "medium": "Some setup", "hard": "A serious setup"}


def first_sentence(txt):
    m = re.match(r"^(.{20,}?[.!?])(\s|$)", (txt or "").strip())
    return m.group(1) if m else (txt or "").strip()


def explain(it, level):
    """The same review, told at the subscriber's level: more or fewer of its own sentences. The verdict never changes."""
    lines = [("", it["what"])]
    if it.get("who"):
        lines.append(("Good for", it["who"].rstrip(". ")))
    if level in ("practical", "technical"):
        lines.append(("Setup", EFFORT_EN.get(it["effort"], it["effort"])))
        if it.get("business"):
            lines.append(("What it changes", first_sentence(it["business"]) if level == "practical" else it["business"]))
    if level == "technical":
        if it.get("technical"):
            lines.append(("Technical fit", it["technical"]))
        lines.append(("Licence", it["licence"]))
        lines.append(("Confidence", it["confidence"].capitalize() + ". " + it["confidence_why"]))
    run = it.get("run") or []
    if run and level != "simple":
        lines.append(("Try it", "\n".join(run[:1] if level == "practical" else run[:4])))
    return lines


# ---------- briefings ----------

def active_subscribers():
    """Who may receive a briefing: confirmed, opted in, not unsubscribed. The delivery path checks again just before sending."""
    return db().execute("""SELECT * FROM subscribers WHERE newsletter=1 AND confirmed_at IS NOT NULL AND unsubscribed_at IS NULL
                           AND frequency IN ('daily','weekly','monthly')""").fetchall()


def due(s, at):
    """Frequency is the most often an edition can go, never a quota: due once its period has passed since the last edition
    (sent, held or skipped). After a failure, wait six hours before trying again."""
    last = db().execute("SELECT created_at, status FROM briefings WHERE subscriber_id=? ORDER BY id DESC LIMIT 1", (s["id"],)).fetchone()
    if not last:
        return True
    gap = (at - hub.when(last["created_at"])).total_seconds()
    if last["status"] == "failed":
        prev = db().execute("SELECT created_at FROM briefings WHERE subscriber_id=? AND status!='failed' ORDER BY id DESC LIMIT 1", (s["id"],)).fetchone()
        return gap >= 6 * 3600 and (not prev or (at - hub.when(prev["created_at"])).total_seconds() >= FREQ_DAYS[s["frequency"]] * 86400 - 3600)
    return gap >= FREQ_DAYS[s["frequency"]] * 86400 - 3600  # an hour's slack, so the hourly loop does not slip a day


PERSONA_EN = {"vibecoder": "vibecoders", "developer": "developers", "founder": "founders", "explorer": "curious explorers"}
LEVEL_EN = {"simple": "Simple", "practical": "Practical", "technical": "Technical"}
SOURCE_EN = {"github": "GitHub", "huggingface": "Hugging Face"}


def why_you(s, it):
    """One honest line on why this project is in this person's briefing."""
    interests = json.loads(s["interests"] or "[]")
    topic = hub.TOPIC[it["topic"]][2]
    if it["topic"] in interests:
        return f"You follow {topic}"
    if it["topic"] in PERSONA_TOPICS.get(s["persona"] or "", ()):
        return f"A {topic} pick for {PERSONA_EN[s['persona']]}"
    return f"New in {topic}"


def short(n):
    n = n or 0
    return f"{n / 1e6:.1f}M" if n >= 1e6 else f"{n / 1000:.1f}k".replace(".0k", "k") if n >= 1000 else str(n)


def render(s, picks, bid):
    """The briefing as an email: built from tables and inline styles so it holds up in Gmail, Outlook and Apple Mail,
    on a phone and on a desktop. Light, calm, one accent colour; every word of each project comes from its review."""
    e = html.escape
    level = s["level"] or "practical"
    freq = s["frequency"] or "weekly"
    period = {"daily": "today", "weekly": "this week", "monthly": "this month"}[freq]
    edition = {"daily": "Daily", "weekly": "Weekly", "monthly": "Monthly"}[freq] + " briefing"
    d = hub.now()
    today = f"{d.day} {d.strftime('%b %Y')}"
    unsub = f"{hub.SITE}/unsubscribe?t={token({'s': s['id'], 'a': 'unsub'})}"
    manage = f"{hub.SITE}/account"
    interests = json.loads(s["interests"] or "[]")
    profile = " · ".join(x for x in (
        (s["persona"] or "").capitalize().replace("Explorer", "Curious explorer"),
        ", ".join(hub.TOPIC[t][2] for t in interests[:3]) + (f" +{len(interests) - 3}" if len(interests) > 3 else "") if interests and len(interests) < len(hub.TOPICS) else "All topics",
        LEVEL_EN.get(level, "") + " explanations") if x)
    ink, ink2, muted, line, soft, accent, green, greenbg = "#111827", "#364152", "#667085", "#E3E8F0", "#F4F6FA", "#2563EB", "#13834F", "#EAF7EF"
    font = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
    mono = "'SFMono-Regular',Menlo,Consolas,monospace"

    def chip(text, fg=ink2, bg=soft):
        return f'<span style="display:inline-block;font-size:11px;font-weight:700;color:{fg};background:{bg};border-radius:6px;padding:3px 8px;margin:0 4px 4px 0">{e(text)}</span>'

    def link(a, it):
        return f"{hub.SITE}/account?act={token({'s': s['id'], 'i': it['id'], 'a': a}, 90)}"

    def card(n, rel, it, top):
        go = f"{hub.SITE}/go?t={token({'s': s['id'], 'i': it['id'], 'b': bid}, 365)}"
        name = it["name"].split("/", 1)[-1] if it["source"] == "github" else it["name"]
        owner = it["name"].split("/", 1)[0]
        facts = " · ".join(x for x in (
            ("★ " if it["source"] == "github" else "♥ ") + short(it["stars"]),
            it.get("lang") or it.get("task") or "", it.get("licence") or "") if x)
        details = ""
        for k, v in explain(it, level)[1:]:
            if k == "Try it":
                details += (f'<tr><td style="padding:10px 0 0"><div style="font-size:11px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;color:{muted};margin:0 0 6px">Try it</div>'
                            f'<div style="background:#0F141D;color:#E5E9F2;border-radius:10px;padding:10px 12px;font:12px/1.6 {mono};white-space:pre-wrap;word-break:break-all">{e(v)}</div></td></tr>')
            else:
                details += (f'<tr><td style="padding:8px 0 0;font-size:14px;line-height:1.55;color:{ink2}">'
                            f'<span style="color:{muted};font-weight:700">{e(k)}</span>&nbsp; {e(v)}</td></tr>')
        actions = " &nbsp;·&nbsp; ".join(f'<a href="{link(a, it)}" style="color:{muted};text-decoration:none;font-weight:600">{lbl}</a>' for a, lbl in (
            ("saved", "Save for later"), ("tried", "Tried"), ("using", "Already using"), ("not_relevant", "Not relevant")))
        label = "Top pick" if top else f"{n:02d}"
        border = f"2px solid {accent}" if top else f"1px solid {line}"
        return f'''
<tr><td style="padding:0 0 16px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#FFFFFF;border:{border};border-radius:16px">
<tr><td style="padding:20px 22px 18px">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
    <td style="font-size:12px;font-weight:800;letter-spacing:.06em;text-transform:uppercase;color:{accent if top else muted}">{label}</td>
    <td align="right" style="font-size:12px;color:{muted}">{e(why_you(s, it))}</td>
  </tr></table>
  <div style="padding:10px 0 2px">{chip(hub.TOPIC[it["topic"]][2])}{chip(SOURCE_EN.get(it["source"], it["source"]))}{chip("Worth it", green, greenbg)}</div>
  <a href="{go}" style="display:block;font-size:{22 if top else 19}px;line-height:1.25;font-weight:800;color:{ink};text-decoration:none;letter-spacing:-.01em">{e(name)}</a>
  <div style="font-size:12.5px;color:{muted};padding:2px 0 10px">by {e(owner)} · {e(facts)}</div>
  <div style="font-size:15px;line-height:1.55;color:{ink}">{e(it["what"])}</div>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0">{details}</table>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:14px 0 0;background:{greenbg};border-radius:10px"><tr>
    <td style="padding:10px 12px;font-size:13.5px;line-height:1.5;color:{green}"><b>Why it's worth it:</b> {e(it["reason"])}</td></tr></table>
  <table role="presentation" cellpadding="0" cellspacing="0" style="margin:16px 0 0"><tr>
    <td style="background:{accent if top else ink};border-radius:10px"><a href="{go}" style="display:inline-block;padding:11px 18px;font-size:14px;font-weight:700;color:#FFFFFF;text-decoration:none">Open the review &rarr;</a></td>
  </tr></table>
  <div style="font-size:12.5px;padding:12px 0 0">{actions}</div>
</td></tr></table>
</td></tr>'''

    cards = "".join(card(n, rel, it, n == 1) for n, (rel, it) in enumerate(picks, 1))
    toc = "".join(f'<tr><td style="padding:3px 0;font-size:14px;color:{ink2}"><span style="color:{muted};font:12px {mono}">{n:02d}</span>&nbsp;&nbsp;'
                  f'<b style="color:{ink}">{e(it["name"].split("/", 1)[-1])}</b> <span style="color:{muted}">· {e(hub.TOPIC[it["topic"]][2])}</span></td></tr>'
                  for n, (rel, it) in enumerate(picks, 1))
    count = f"{len(picks)} new project{'s' if len(picks) != 1 else ''}"
    pre = f"{count} judged Worth it {period}, picked for you. Top pick: {picks[0][1]['name'].split('/', 1)[-1]}."
    html_body = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><meta name="supported-color-schemes" content="light"><title>Nextfit</title></head>
<body style="margin:0;padding:0;background:{soft};font-family:{font};color:{ink};-webkit-font-smoothing:antialiased">
<div style="display:none;max-height:0;overflow:hidden;opacity:0">{e(pre)}&#8199;&#847;&#8199;&#847;&#8199;&#847;&#8199;&#847;&#8199;&#847;</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{soft}"><tr><td align="center" style="padding:24px 12px 40px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px">
<tr><td style="padding:0 4px 18px">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
    <td><a href="{hub.SITE}" style="text-decoration:none"><img src="{hub.SITE}/brand/logo-light.png" width="96" height="25" alt="Nextfit" style="display:block;border:0;height:25px;width:auto"></a></td>
    <td align="right" style="font-size:12px;color:{muted}">{edition} · {e(today)}</td>
  </tr></table>
</td></tr>
<tr><td style="padding:0 0 16px">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#0F141D;border-radius:18px"><tr><td style="padding:26px 24px 22px">
    <div style="font-size:12px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:#6FA1FF">Your briefing</div>
    <div style="font-size:26px;line-height:1.2;font-weight:800;color:#F5F7FA;letter-spacing:-.02em;padding:8px 0 8px">{e(count)} worth your time {period}.</div>
    <div style="font-size:14.5px;line-height:1.55;color:#C3CAD6">Every one was discovered by Nextfit in the last 30 days and judged <b style="color:#3FCF8E">Worth it</b> in a full review. Nothing here is filler: when nothing qualifies, there is no briefing.</div>
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:16px 0 0;border-top:1px solid #232B3A"><tr>
      <td style="padding:12px 0 0;font-size:12.5px;color:#8C96A8">Picked for: <span style="color:#F5F7FA;font-weight:700">{e(profile)}</span></td>
      <td align="right" style="padding:12px 0 0;font-size:12.5px"><a href="{manage}" style="color:#9DBEFF;text-decoration:none;font-weight:700">Adjust</a></td>
    </tr></table>
  </td></tr></table>
</td></tr>
{f"""<tr><td style="padding:0 0 16px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#FFFFFF;border:1px solid {line};border-radius:16px"><tr><td style="padding:16px 22px">
  <div style="font-size:11px;font-weight:800;letter-spacing:.08em;text-transform:uppercase;color:{muted};padding:0 0 6px">In this briefing</div>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0">{toc}</table></td></tr></table></td></tr>""" if len(picks) > 1 else ""}
{cards}
<tr><td style="padding:8px 8px 0;font-size:12.5px;line-height:1.65;color:{muted};text-align:center">
  <b style="color:{ink2}">How Nextfit picks:</b> new projects from GitHub and Hugging Face, read and reviewed by an AI model and checked by rules (no person reviews them), then matched to what you told us. Your “Not relevant” marks make the next one fit better.<br><br>
  You get this {e(freq)} briefing because you asked for it at nextfit.nassirmajed.sa.<br>
  <a href="{manage}" style="color:{ink2};font-weight:700">Change topics, level or frequency</a> &nbsp;·&nbsp; <a href="{unsub}" style="color:{ink2};font-weight:700">Unsubscribe</a>
</td></tr>
</table></td></tr></table></body></html>'''
    texts = []
    for n, (rel, it) in enumerate(picks, 1):
        go = f"{hub.SITE}/go?t={token({'s': s['id'], 'i': it['id'], 'b': bid}, 365)}"
        texts.append(f"{n:02d}. {it['name']} (Worth it) - {why_you(s, it)}\n" + "\n".join((k + ": " if k else "") + v for k, v in explain(it, level)) +
                     f"\nWhy it's worth it: {it['reason']}\nOpen: {go}\n")
    text = (f"Nextfit · {edition}\n{count} worth your time {period}. Picked for: {profile}\n\n" + "\n".join(texts) +
            f"\nChange what you get: {manage}\nUnsubscribe: {unsub}\n")
    headers = {"List-Unsubscribe": f"<{hub.SITE}/api/unsubscribe?t={token({'s': s['id'], 'a': 'unsub'})}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}
    top = picks[0][1]["name"].split("/", 1)[-1]
    subject = f"{top}" + (f" and {len(picks) - 1} more worth your time" if len(picks) > 1 else f": worth your time {period}")
    return subject, html_body, text, headers


def run_briefings(at=None, only=None):
    """One pass of the delivery path: each due subscriber gets an edition, a skip (nothing qualified), or a recorded failure."""
    at = at or hub.now()
    pool = qualifying(at)
    summary = {"sent": 0, "held": 0, "skipped": 0, "failed": 0}
    with hub.lock:  # forget addresses that never confirmed
        cut = hub.iso(at - timedelta(days=PENDING_DAYS))
        db().execute("DELETE FROM subscribers WHERE confirmed_at IS NULL AND created_at < ?", (cut,))
        db().execute("DELETE FROM login_codes WHERE window_start < ?", (time.time() - 86400,))
        db().commit()
    for s in active_subscribers():
        if only and s["id"] != only:
            continue
        if not due(s, at):
            continue
        picks = pick_for(s, pool, at)
        t = hub.iso(at)
        if not picks:
            with hub.lock:
                db().execute("INSERT INTO briefings(subscriber_id, created_at, status, frequency, level, items, error) VALUES(?,?,?,?,?,0,?)",
                             (s["id"], t, "skipped", s["frequency"], s["level"], "nothing new qualified"))
                db().commit()
            summary["skipped"] += 1
            continue
        with hub.lock:
            cur = db().execute("INSERT INTO briefings(subscriber_id, created_at, status, frequency, level, items) VALUES(?,?,?,?,?,?)",
                               (s["id"], t, "building", s["frequency"], s["level"], len(picks)))
            bid = cur.lastrowid
            db().commit()
        subject, body, text, headers = render(s, picks, bid)
        fresh = subscriber(s["id"])  # unsubscribe wins, even one made a moment ago
        if not fresh or not fresh["newsletter"] or fresh["unsubscribed_at"]:
            with hub.lock:
                db().execute("DELETE FROM briefings WHERE id=?", (bid,))
                db().commit()
            continue
        if mail_via():
            ok, err = send_mail(fresh["email"], subject, body, text, headers)
            status = "sent" if ok else "failed"
        else:
            os.makedirs(OUTBOX, exist_ok=True)
            with open(os.path.join(OUTBOX, f"briefing-{bid}.html"), "w", encoding="utf-8") as f:
                f.write(body)
            status, err = "held", "no email provider configured: written to the outbox, not sent"
        with hub.lock:
            db().execute("UPDATE briefings SET status=?, error=? WHERE id=?", (status, err or None, bid))
            if status != "failed":  # delivered (or held for delivery): never again to this subscriber
                db().executemany("INSERT OR IGNORE INTO recommendations(subscriber_id, item_id, briefing_id, created_at, relevance) VALUES(?,?,?,?,?)",
                                 [(s["id"], it["id"], bid, t, rel) for rel, it in picks])
            db().commit()
        summary[status] += 1
        if status == "failed":
            print(json.dumps({"evt": "briefing_failed", "briefing": bid, "error": err}), flush=True)
    print(f"nextfit: briefings {summary}", flush=True)
    return summary


def first_briefing():
    """The admins' own first briefing, now: each address in NEXTFIT_ADMIN_EMAILS gets a confirmed, subscribed account (weekly,
    all topics) unless it unsubscribed before, then one pass of the normal delivery path for it. Run by the ops workflow."""
    out = {}
    for email in sorted(admin_emails()):
        with hub.lock:
            s = db().execute("SELECT * FROM subscribers WHERE email=?", (email,)).fetchone()
            t = now_iso()
            if not s:
                db().execute("""INSERT INTO subscribers(email, created_at, confirmed_at, updated_at, newsletter, frequency, level, subscribed_at)
                                VALUES(?,?,?,?,1,'weekly','practical',?)""", (email, t, t, t, t))
                s = db().execute("SELECT * FROM subscribers WHERE email=?", (email,)).fetchone()
                event("signup", s["id"], detail="admin")
                event("subscribe", s["id"], detail="admin")
            elif not s["confirmed_at"]:
                db().execute("UPDATE subscribers SET confirmed_at=? WHERE id=?", (t, s["id"]))
            if not s["newsletter"] and not s["unsubscribed_at"]:
                db().execute("UPDATE subscribers SET newsletter=1, frequency=COALESCE(frequency,'weekly'), subscribed_at=? WHERE id=?", (t, s["id"]))
                event("subscribe", s["id"], detail="admin")
            db().commit()
        out[s["id"]] = run_briefings(only=s["id"])
    return out


# ---------- the subscriber's account, as JSON ----------

def mini(it, extra=None):
    return {"id": it["id"], "name": it["name"], "topic": it["topic"], "verdict": it["verdict"], "what": it["what"], "reason": it["reason"], **(extra or {})}


def history(sid):
    out = []
    for b in db().execute("SELECT * FROM briefings WHERE subscriber_id=? AND status!='building' ORDER BY id DESC LIMIT 60", (sid,)).fetchall():
        items = []
        for r in db().execute("""SELECT i.*, r.clicked_at FROM recommendations r JOIN items i ON i.id=r.item_id
                                 WHERE r.briefing_id=? ORDER BY r.relevance DESC""", (b["id"],)).fetchall():
            items.append(mini(hub.out_item(r), {"clicked": bool(r["clicked_at"])}))
        out.append({"id": b["id"], "at": b["created_at"], "status": b["status"], "frequency": b["frequency"], "items": items})
    return out


def my_items(sid):
    states = item_states(sid)
    keep = {k: v for k, v in states.items() if v["action"] != "cleared"}
    rows = {r["id"]: r for r in db().execute(f"SELECT * FROM items WHERE id IN ({','.join('?' * len(keep))})", list(keep)).fetchall()} if keep else {}
    lists = {a: [] for a in ("saved", "tried", "using", "not_relevant")}
    for iid, f in keep.items():
        if iid in rows:
            lists[f["action"]].append(mini(hub.out_item(rows[iid]), {"at": f["created_at"], "reason": f["reason"]}))
    return lists


# ---------- admin metrics: every number from the stored rows, each defined where it is computed ----------

def day_range(params):
    """[from, to) in ISO time from YYYY-MM-DD dates; the "to" day is included. Default: the last 30 days."""
    def d(s):
        return s if s and re.match(r"^\d{4}-\d{2}-\d{2}$", s) else None
    to = d(params.get("to")) or hub.now().strftime("%Y-%m-%d")
    fr = d(params.get("from")) or (hub.when(to) - timedelta(days=29)).strftime("%Y-%m-%d")
    if fr > to:
        fr, to = to, fr
    return fr + "T00:00:00Z", hub.iso(hub.when(to) + timedelta(days=1)), fr, to


def metrics(params):
    c = db()
    a, b, fr, to = day_range(params)
    one = lambda sql, args=(): c.execute(sql, args).fetchone()[0] or 0
    rate = lambda n, d: round(100 * n / d, 1) if d else None
    now_t = now_iso()
    subs = {
        # as of now
        "total": one("SELECT COUNT(*) FROM subscribers"),
        "confirmed": one("SELECT COUNT(*) FROM subscribers WHERE confirmed_at IS NOT NULL"),
        "active": one("SELECT COUNT(*) FROM subscribers WHERE newsletter=1 AND confirmed_at IS NOT NULL AND unsubscribed_at IS NULL"),
        "unsubscribed": one("SELECT COUNT(*) FROM subscribers WHERE newsletter=0 AND unsubscribed_at IS NOT NULL"),
        # in the range
        "new": one("SELECT COUNT(*) FROM subscribers WHERE created_at>=? AND created_at<?", (a, b)),
        "new_confirmed": one("SELECT COUNT(*) FROM subscribers WHERE confirmed_at>=? AND confirmed_at<?", (a, b)),
        "subscribed_in_range": one("SELECT COUNT(*) FROM events WHERE kind='subscribe' AND at>=? AND at<?", (a, b)),
        "unsubscribed_in_range": one("SELECT COUNT(*) FROM events WHERE kind='unsubscribe' AND at>=? AND at<?", (a, b)),
    }
    personas = {r[0] or "not set": r[1] for r in c.execute("SELECT persona, COUNT(*) FROM subscribers WHERE confirmed_at IS NOT NULL GROUP BY persona")}
    freqs = {r[0]: r[1] for r in c.execute("""SELECT frequency, COUNT(*) FROM subscribers WHERE newsletter=1 AND confirmed_at IS NOT NULL
                                              AND unsubscribed_at IS NULL GROUP BY frequency""")}
    br = {r[0]: r[1] for r in c.execute("SELECT status, COUNT(*) FROM briefings WHERE created_at>=? AND created_at<? AND status!='building' GROUP BY status", (a, b))}
    delivered = one("SELECT COUNT(*) FROM recommendations WHERE created_at>=? AND created_at<?", (a, b))
    clicks = one("SELECT COUNT(*) FROM events WHERE kind='click' AND at>=? AND at<?", (a, b))
    clicked_recs = one("SELECT COUNT(*) FROM recommendations WHERE created_at>=? AND created_at<? AND clicked_at IS NOT NULL", (a, b))
    fb = {r[0]: r[1] for r in c.execute("SELECT action, COUNT(*) FROM feedback WHERE created_at>=? AND created_at<? GROUP BY action", (a, b))}
    reasons = {r[0] or "no reason given": r[1] for r in c.execute(
        "SELECT reason, COUNT(*) FROM feedback WHERE action='not_relevant' AND created_at>=? AND created_at<? GROUP BY reason", (a, b))}
    nr_on_delivered = one("""SELECT COUNT(DISTINCT f.subscriber_id || '|' || f.item_id) FROM feedback f JOIN recommendations r
                             ON r.subscriber_id=f.subscriber_id AND r.item_id=f.item_id
                             WHERE f.action='not_relevant' AND r.created_at>=? AND r.created_at<?""", (a, b))
    shown = one("SELECT COUNT(*) FROM events WHERE kind='invite_shown' AND at>=? AND at<?", (a, b))
    started = one("SELECT COUNT(*) FROM events WHERE kind='flow_started' AND at>=? AND at<?", (a, b))
    signups = one("SELECT COUNT(*) FROM events WHERE kind='signup' AND at>=? AND at<?", (a, b))
    # 30-day retention: of the opt-ins in the range that are at least 30 days old, the share not unsubscribed within 30 days
    cohort_end = min(b, hub.iso(hub.now() - timedelta(days=30)))
    cohort = c.execute("SELECT subscriber_id, at FROM events WHERE kind='subscribe' AND at>=? AND at<?", (a, cohort_end)).fetchall() if a < cohort_end else []
    kept = 0
    for r in cohort:
        end = hub.iso(hub.when(r["at"]) + timedelta(days=30))
        if not c.execute("SELECT 1 FROM events WHERE kind='unsubscribe' AND subscriber_id=? AND at>=? AND at<?", (r["subscriber_id"], r["at"], end)).fetchone():
            kept += 1
    return {
        "range": {"from": fr, "to": to}, "at": now_t,
        "subscribers": subs, "by_persona": personas, "by_frequency": freqs,
        "briefings": {"sent": br.get("sent", 0), "held": br.get("held", 0), "skipped": br.get("skipped", 0), "failed": br.get("failed", 0)},
        "engagement": {
            "delivered": delivered, "clicks": clicks, "clicked_recommendations": clicked_recs, "click_rate": rate(clicked_recs, delivered),
            "saved": fb.get("saved", 0), "tried": fb.get("tried", 0), "using": fb.get("using", 0), "not_relevant": fb.get("not_relevant", 0),
            "not_relevant_rate": rate(nr_on_delivered, delivered), "reasons": reasons,
        },
        "conversion": {"invites_shown": shown, "flows_started": started, "signups": signups, "signup_rate": rate(signups, shown)},
        "retention": {"cohort": len(cohort), "kept_30d": kept, "rate": rate(kept, len(cohort))},
        "provider": mail_via() or None,
    }


def subscriber_list(params):
    q = (params.get("q") or "").strip().lower()[:80]
    status = params.get("status")
    where, args = [], []
    if q:
        where.append("email LIKE ? ESCAPE '\\'")
        args.append("%" + q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
    if params.get("persona") in PERSONAS:
        where.append("persona=?"); args.append(params["persona"])
    if status == "active":
        where.append("newsletter=1 AND confirmed_at IS NOT NULL AND unsubscribed_at IS NULL")
    elif status == "unsubscribed":
        where.append("newsletter=0 AND unsubscribed_at IS NOT NULL")
    elif status == "pending":
        where.append("confirmed_at IS NULL")
    cond = " WHERE " + " AND ".join(where) if where else ""
    page = max(0, int(params.get("page") or 0)) if str(params.get("page") or "0").isdigit() else 0
    total = db().execute("SELECT COUNT(*) FROM subscribers" + cond, args).fetchone()[0]
    rows = db().execute("SELECT * FROM subscribers" + cond + " ORDER BY id DESC LIMIT 50 OFFSET ?", args + [page * 50]).fetchall()
    return {"total": total, "page": page, "items": [{"id": r["id"], "email": r["email"], "persona": r["persona"], "frequency": r["frequency"],
                                                     "status": status_of(r), "created_at": r["created_at"]} for r in rows]}


def status_of(r):
    if not r["confirmed_at"]:
        return "pending"
    if r["newsletter"] and not r["unsubscribed_at"]:
        return "active"
    return "unsubscribed" if r["unsubscribed_at"] else "account only"


def subscriber_detail(sid):
    s = subscriber(sid)
    if not s:
        return None
    names = {}
    tl = []
    for r in db().execute("SELECT * FROM events WHERE subscriber_id=?", (sid,)):
        tl.append({"at": r["at"], "kind": r["kind"], "item": r["item_id"], "detail": json.loads(r["detail"]) if r["detail"] and r["detail"][:1] in "{[" else r["detail"]})
    for r in db().execute("SELECT * FROM briefings WHERE subscriber_id=? AND status!='building'", (sid,)):
        items = [x["item_id"] for x in db().execute("SELECT item_id FROM recommendations WHERE briefing_id=?", (r["id"],))]
        tl.append({"at": r["created_at"], "kind": "briefing_" + r["status"], "items": items, "detail": r["error"]})
    for r in db().execute("SELECT * FROM feedback WHERE subscriber_id=?", (sid,)):
        tl.append({"at": r["created_at"], "kind": "feedback_" + r["action"], "item": r["item_id"], "detail": r["reason"], "note": r["note"], "via": r["via"]})
    for r in db().execute("SELECT * FROM admin_log WHERE subscriber_id=?", (sid,)):
        tl.append({"at": r["at"], "kind": "admin_" + r["action"], "detail": r["detail"], "by": r["admin"]})
    tl.sort(key=lambda x: x["at"])
    for x in tl:
        for iid in ([x["item"]] if x.get("item") else []) + (x.get("items") or []):
            names[iid] = iid.split(":", 1)[-1]
    return {"id": s["id"], **public_sub(s), "status": status_of(s), "created_at": s["created_at"], "confirmed_at": s["confirmed_at"],
            "last_seen_at": s["last_seen_at"], "timeline": tl, "names": names}


def admin_change(admin, sid, action, value=None):
    s = subscriber(sid)
    if not s:
        return False
    with hub.lock:
        if action == "unsubscribe":
            if s["newsletter"]:
                db().execute("UPDATE subscribers SET newsletter=0, unsubscribed_at=?, updated_at=? WHERE id=?", (now_iso(), now_iso(), sid))
                event("unsubscribe", sid, detail="by admin")
            detail = None
        elif action == "frequency" and value in FREQ_DAYS:
            db().execute("UPDATE subscribers SET frequency=?, updated_at=? WHERE id=?", (value, now_iso(), sid))
            detail = f"{s['frequency']} -> {value}"
        else:
            return False
        db().execute("INSERT INTO admin_log(at, admin, action, subscriber_id, detail) VALUES(?,?,?,?,?)", (now_iso(), admin, action, sid, detail))
        db().commit()
    return True


def admin_emails():
    return {e.strip().lower() for e in os.environ.get("NEXTFIT_ADMIN_EMAILS", "").split(",") if e.strip()}


# ---------- HTTP ----------

PAGES = {"/account": "account.html", "/unsubscribe": "account.html", "/admin": "admin.html"}


def handles(path):
    return path in PAGES or path == "/go" or path.startswith(("/api/me", "/api/auth/", "/api/admin", "/api/unsubscribe", "/api/onboarding"))


class Reply:
    def __init__(self, h):
        self.h, self.cookies = h, []

    def cookie(self, name, value, path="/", max_age=None):
        secure = "" if (self.h.headers.get("Host") or "").split(":")[0] in ("localhost", "127.0.0.1") else "; Secure"
        self.cookies.append(f"{name}={value}; Path={path}; HttpOnly; SameSite=Lax{secure}" + (f"; Max-Age={max_age}" if max_age is not None else ""))

    def send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        data = body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body, ensure_ascii=False, separators=(",", ":"))).encode()
        h = self.h
        h.send_response(code)
        h.send_header("Content-Type", ctype)
        h.send_header("Cache-Control", "no-store")  # private: never cached, never open to other sites (no CORS header)
        h.send_header("Referrer-Policy", "no-referrer")
        h.send_header("X-Content-Type-Options", "nosniff")
        h.send_header("X-Frame-Options", "DENY")
        for c in self.cookies:
            h.send_header("Set-Cookie", c)
        for k, v in (extra or {}).items():
            h.send_header(k, v)
        h.send_header("Content-Length", str(len(data)))
        h.end_headers()
        h.wfile.write(data)


def cookies_of(h):
    c = SimpleCookie()
    try:
        c.load(h.headers.get("Cookie") or "")
    except Exception:
        return {}
    return {k: v.value for k, v in c.items()}


def session(h):
    """The signed-in subscriber's row, or None."""
    raw = cookies_of(h).get("nf_s", "")
    try:
        sid, exp, mac = raw.split(".")
        if int(exp) < time.time() or not same(mac, sign(f"s|{sid}|{exp}")):
            return None
        s = subscriber(int(sid))
        return s if s and s["confirmed_at"] else None
    except Exception:
        return None


def start_session(rep, sid):
    exp = int(time.time() + 365 * 86400)
    rep.cookie("nf_s", f"{sid}.{exp}.{sign(f's|{sid}|{exp}')}", max_age=365 * 86400)


def totp_mode():
    return bool(os.environ.get("NEXTFIT_ADMIN_TOTP_SECRET"))


def pw_hash(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    return b64(salt) + "." + b64(hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310000))


def pw_ok(password, stored):
    try:
        salt, _ = stored.split(".")
        return same(pw_hash(password, unb64(salt)), stored)
    except Exception:
        return False


def session_fresh(h, minutes=15):
    """Whether the session cookie was issued by an email-code sign-in in the last few minutes."""
    try:
        exp = int(cookies_of(h).get("nf_s", "").split(".")[1])
        return time.time() - (exp - 365 * 86400) < minutes * 60
    except Exception:
        return False


def admin_state(h, s):
    """none | set_password (password mode, none chosen yet) | needs_code (authenticator code or password) | ok."""
    if not s or s["email"] not in admin_emails():
        return "none"
    if not totp_mode() and not hub.meta("admin_pw:" + s["email"]):
        return "set_password"
    raw = cookies_of(h).get("nf_a", "")
    try:
        exp, mac = raw.split(".")
        if int(exp) > time.time() and same(mac, sign(f"a|{s['email']}|{exp}")):
            return "ok"
    except Exception:
        pass
    return "needs_code"


def body_of(h):
    n = int(h.headers.get("Content-Length") or 0)
    if n > 20000:
        return None
    raw = h.rfile.read(n) if n else b""
    ctype = (h.headers.get("Content-Type") or "").split(";")[0].strip()
    if ctype == "application/json":
        try:
            v = json.loads(raw or b"{}")
            return v if isinstance(v, dict) else None
        except Exception:
            return None
    if ctype == "application/x-www-form-urlencoded":
        return {k: v[0] for k, v in urllib.parse.parse_qs(raw.decode(errors="replace")).items()}
    return {} if not raw else None


def same_origin(h):
    """POSTs must come from this site's own pages (or carry no Origin, like a mail client's one-click unsubscribe)."""
    o = h.headers.get("Origin")
    if not o:
        return True
    host = h.headers.get("X-Forwarded-Host") or h.headers.get("Host") or ""
    return urllib.parse.urlparse(o).netloc == host


def topics_out():
    return [{"id": t[0], "label": t[2], "ar": t[3], "color": t[1]} for t in hub.TOPICS]


def get(h, path, params):
    rep = Reply(h)
    if path in PAGES:
        with open(os.path.join(HERE, PAGES[path]), "rb") as f:
            return rep.send(200, f.read(), "text/html; charset=utf-8")
    if path == "/go":  # a briefing's link: count the click, then open the project in the app
        p = read_token(params.get("t"))
        if not p or not p.get("i"):
            return rep.send(302, b"", extra={"Location": "/"})
        with hub.lock:
            db().execute("UPDATE recommendations SET clicked_at=COALESCE(clicked_at, ?) WHERE subscriber_id=? AND item_id=?", (now_iso(), p["s"], p["i"]))
            event("click", p["s"], p["i"], detail={"briefing": p.get("b")})
            db().commit()
        return rep.send(302, b"", extra={"Location": "/#" + urllib.parse.quote(p["i"], safe=":/")})
    s = session(h)
    if path == "/api/me":
        out = {"signed_in": bool(s), "sign_in": sign_in_open(), "dev": DEV and not mail_via(), "topics": topics_out(),
               "personas": PERSONAS, "levels": LEVELS, "frequencies": list(FREQ_DAYS), "reasons": REASONS}
        if s:
            out["me"] = public_sub(s)
            out["states"] = {k: v["action"] for k, v in item_states(s["id"]).items() if v["action"] != "cleared"}
            out["admin"] = admin_state(h, s) != "none"
            with hub.lock:
                db().execute("UPDATE subscribers SET last_seen_at=? WHERE id=?", (now_iso(), s["id"]))
                db().commit()
        return rep.send(200, out)
    if path == "/api/me/history":
        return rep.send(200, {"briefings": history(s["id"])}) if s else rep.send(401, {"error": "sign_in"})
    if path == "/api/me/items":
        return rep.send(200, my_items(s["id"])) if s else rep.send(401, {"error": "sign_in"})
    if path.startswith("/api/admin"):
        st = admin_state(h, s)
        if path == "/api/admin/state":
            return rep.send(200, {"state": st if s else "signed_out", "configured": bool(admin_emails()),
                                  "factor": "authenticator" if totp_mode() else "password", "fresh": bool(s) and session_fresh(h)})
        if st != "ok":
            return rep.send(403, {"error": "forbidden"})
        if path == "/api/admin/metrics":
            return rep.send(200, metrics(params))
        if path == "/api/admin/subscribers":
            return rep.send(200, subscriber_list(params))
        if path == "/api/admin/subscriber":
            d = subscriber_detail(int(params["id"])) if str(params.get("id", "")).isdigit() else None
            return rep.send(200 if d else 404, d or {"error": "not found"})
        if path == "/api/admin/log":
            rows = db().execute("SELECT * FROM admin_log ORDER BY id DESC LIMIT 200").fetchall()
            return rep.send(200, {"items": [dict(r) for r in rows]})
    return rep.send(404, {"error": "not found"})


def post(h, path, params, addr):
    rep = Reply(h)
    data = body_of(h)
    if data is None:
        return rep.send(400, {"error": "bad request"})
    if not same_origin(h):
        return rep.send(403, {"error": "origin"})
    if path == "/api/unsubscribe":  # one click from the email (RFC 8058) or the unsubscribe page; the signed link is the key
        p = read_token(params.get("t") or data.get("t"))
        if not p or p.get("a") != "unsub":
            return rep.send(400, {"error": "link"})
        unsubscribe(p["s"], "link")
        return rep.send(200, {"ok": True})
    if path == "/api/onboarding/event":  # anonymous counts for the signup conversion rate: no identifier is stored
        kind = data.get("kind")
        if kind in ("invite_shown", "invite_dismissed", "flow_started") and not limited(f"ev:{addr}:{kind}", 3, 86400):
            with hub.lock:
                event(kind)
                db().commit()
        return rep.send(200, {"ok": True})
    if (h.headers.get("Content-Type") or "").split(";")[0].strip() != "application/json":
        return rep.send(415, {"error": "json only"})
    if path == "/api/auth/code":
        code, out = request_code(data.get("email"), data.get("prefs"), addr)
        return rep.send(code, out)
    if path == "/api/auth/verify":
        if limited("verify-ip:" + addr, 30, 3600):
            return rep.send(429, {"error": "slow_down"})
        got = verify_code(data.get("email"), data.get("code"))
        if not got:
            return rep.send(400, {"error": "code"})
        start_session(rep, got[0])
        return rep.send(200, {"ok": True, "new": got[1]})
    if path == "/api/auth/logout":
        rep.cookie("nf_s", "", max_age=0)
        rep.cookie("nf_a", "", path="/api/admin", max_age=0)
        return rep.send(200, {"ok": True})
    if path == "/api/me/act":  # a feedback link from an email: works for that one project and action without signing in
        p = read_token(data.get("t"))
        if not p or p.get("a") not in ACTIONS or not p.get("i"):
            return rep.send(400, {"error": "link"})
        action = p["a"]
        ok = record_feedback(p["s"], p["i"], action, data.get("reason"), data.get("note"), via="email")
        it = hub.item(p["i"])
        return rep.send(200 if ok else 400, {"ok": ok, "action": action, "item": mini(it) if it else None})
    s = session(h)
    if not s:
        return rep.send(401, {"error": "sign_in"})
    if path == "/api/me/prefs":
        prefs = clean_prefs(data)
        if "interests" in data and "interests" not in prefs:
            prefs["interests"] = []
        with hub.lock:
            apply_prefs(s["id"], prefs)
            db().commit()
        return rep.send(200, {"ok": True, "me": public_sub(subscriber(s["id"]))})
    if path == "/api/me/feedback":
        ok = record_feedback(s["id"], str(data.get("item") or ""), data.get("action"), data.get("reason"), data.get("note"), via=data.get("via") if data.get("via") in ("page", "account") else "account")
        return rep.send(200 if ok else 400, {"ok": ok})
    if path.startswith("/api/admin"):
        st = admin_state(h, s)
        if st == "none":
            return rep.send(403, {"error": "forbidden"})
        email = s["email"]

        def admit(action):
            exp = int(time.time() + 12 * 3600)
            rep.cookie("nf_a", f"{exp}.{sign(f'a|{email}|{exp}')}", path="/api/admin", max_age=12 * 3600)
            with hub.lock:
                db().execute("INSERT INTO admin_log(at, admin, action) VALUES(?,?,?)", (now_iso(), email, action))
                db().commit()
            return rep.send(200, {"ok": True})
        if path == "/api/admin/password":  # choose the admin password: on first visit, or to reset it right after an email-code sign-in
            if totp_mode() or (st != "set_password" and not session_fresh(h)):
                return rep.send(403, {"error": "forbidden"})
            pw = str(data.get("password") or "")
            if len(pw) < 10 or len(pw) > 200:
                return rep.send(400, {"error": "short"})
            hub.meta("admin_pw:" + email, pw_hash(pw))
            return admit("password_set")
        if path == "/api/admin/code":
            if limited("admin2:" + email, 5, 600):
                return rep.send(429, {"error": "slow_down"})
            ok = totp_ok(os.environ.get("NEXTFIT_ADMIN_TOTP_SECRET"), data.get("code")) if totp_mode() else \
                pw_ok(str(data.get("code") or ""), hub.meta("admin_pw:" + email) or "")
            return admit("sign_in") if ok else rep.send(400, {"error": "code"})
        if st != "ok":
            return rep.send(403, {"error": "forbidden"})
        if path == "/api/admin/subscriber":
            ok = admin_change(s["email"], int(data.get("id") or 0), data.get("action"), data.get("value"))
            return rep.send(200 if ok else 400, {"ok": ok})
    return rep.send(404, {"error": "not found"})
