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
from email.utils import formatdate, make_msgid
from http.cookies import SimpleCookie

import tophub as hub

HERE = os.path.dirname(os.path.abspath(__file__))
DEV = os.environ.get("NEXTFIT_DEV") == "1"
OUTBOX = os.path.join(hub.STATE, "outbox")

PERSONAS = ("vibecoder", "developer", "founder", "explorer")
LEVELS = ("simple", "practical", "technical")
# What fits someone's work, beyond topics: all optional, and the first value of each (the default) filters nothing.
SOURCES = ("both", "github", "huggingface")     # open-source projects, AI models and datasets, or both
SETUPS = ("any", "some", "quick")               # quick: only easy setups ; some: easy or medium
LICENCES = ("any", "commercial")                # commercial: only permissive licences (licence_kind "open")
SETUP_OK = {"any": ("easy", "medium", "hard"), "some": ("easy", "medium"), "quick": ("easy",)}
FIT_PREFS = {"sources": SOURCES, "setup": SETUPS, "licence": LICENCES}
FREQ_DAYS = {"daily": 1, "weekly": 7, "monthly": 30}
MAX_ITEMS = {"daily": 3, "weekly": 5, "monthly": 6}   # at most; an edition carries only what qualifies, never padded
ACTIONS = ("saved", "tried", "using", "not_relevant", "cleared")
REASONS = ("wrong_topic", "too_advanced", "too_basic", "not_useful", "have_alternative")
UNSUB_REASONS = ("too_often", "not_relevant", "too_basic", "too_advanced", "other")

# What people do, weighed by how much it says about them. A click or a view is a light signal; coming back to a topic,
# saving, trying and adopting say much more; "not relevant" counts against. Each signal counts once per project (or
# topic) per day, so repeated clicks or reloads never inflate it.
SIGNAL = {"click": 1.0, "view": 1.0, "topic": 1.5, "saved": 3.0, "tried": 4.0, "using": 5.0, "not_relevant": -3.0}
WRONG_TOPIC = -4.0
TRACK_KINDS = ("visit", "view", "topic")   # what the site reports, only for signed-in subscribers or a briefing's arrival
ARRIVAL_MIN = 30                            # minutes a briefing click keeps attributing what happens next on the site
NEW_DAYS = 30            # "genuinely new": first discovered by Nextfit in the last 30 days
PENDING_DAYS = 7         # an address that never confirmed is forgotten after a week

# Who each persona is, in what Nextfit picks for them. Topics are ordered: the first ones weigh most. They decide what a
# briefing carries when someone picks no interests, and nudge the order when they did (a vibecoder and a developer who
# both follow AI and developer tools still get differently ordered picks). The onboarding reads the same tables.
PERSONA_TOPICS = {
    "vibecoder": ("ai", "skills", "auto", "web", "devtools", "creative", "productivity"),   # builds with AI tools, ships fast
    "developer": ("devtools", "ai", "skills", "ops", "web", "data", "security"),          # cares about the stack and the setup
    "founder": ("biz", "auto", "ai", "productivity", "data", "security"),        # what moves the business
    "explorer": ("learn", "ai", "creative", "productivity", "language"),        # sees what's new, learns as they go
}
# How hard a setup suits them: a vibecoder or explorer wants it running in minutes; a developer leans a little to depth.
PERSONA_EFFORT = {
    "vibecoder": {"easy": 0.8, "medium": 0.1, "hard": -0.8},
    "explorer": {"easy": 0.6, "medium": 0.0, "hard": -0.7},
    "founder": {"easy": 0.4, "medium": 0.1, "hard": -0.4},
    "developer": {"easy": 0.0, "medium": 0.2, "hard": 0.25},
}
# What the onboarding recommends (and preselects only while nothing was chosen). The briefing never imposes the fit
# defaults as filters; an unset level is explained at the persona's level.
PERSONA_DEFAULTS = {
    "vibecoder": {"level": "simple", "setup": "quick", "sources": "both"},
    "developer": {"level": "technical", "setup": "any", "sources": "both"},
    "founder": {"level": "practical", "setup": "some", "licence": "commercial"},
    "explorer": {"level": "simple", "setup": "quick"},
}


def leaning(persona, topic):
    """How much a topic suits a persona: 1.0 for its first topic, a little less down its list, 0 when not on it."""
    order = PERSONA_TOPICS.get(persona or "", ())
    return round(max(0.5, 1.0 - 0.1 * order.index(topic)), 2) if topic in order else 0.0


def level_of(s):
    """How to explain things to this subscriber: their choice, else what suits their persona, else practical."""
    return s["level"] or PERSONA_DEFAULTS.get(s["persona"] or "", {}).get("level") or "practical"


SCHEMA = """
CREATE TABLE IF NOT EXISTS subscribers (
  id INTEGER PRIMARY KEY,
  email TEXT NOT NULL UNIQUE,         -- lower-cased; never served outside the owner's own account and the admin view
  persona TEXT, interests TEXT,       -- vibecoder | developer | founder | explorer ; JSON list of topic ids
  level TEXT,                         -- simple | practical | technical
  sources TEXT, setup TEXT, licence TEXT,   -- both | github | huggingface ; any | some | quick ; any | commercial (NULL: no filter)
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
  subscriber_id INTEGER, item_id TEXT, detail TEXT               -- subscriber: anonymous counts) | register | signup (email
);                                                              -- verified) | onboarded | subscribe | unsubscribe | prefs |
                                                                -- frequency | click | visit | view | topic (detail: topic id)
CREATE INDEX IF NOT EXISTS events_at ON events(kind, at);
CREATE INDEX IF NOT EXISTS events_sub ON events(subscriber_id, at);
CREATE TABLE IF NOT EXISTS admin_log (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, admin TEXT NOT NULL, action TEXT NOT NULL, subscriber_id INTEGER, detail TEXT
);
"""


def setup():
    with hub.lock:
        hub.db().executescript(SCHEMA)
        for table in ("events", "feedback"):  # which briefing an event or a mark came from (added after the first release)
            if "briefing_id" not in {r["name"] for r in hub.db().execute(f"PRAGMA table_info({table})")}:
                hub.db().execute(f"ALTER TABLE {table} ADD COLUMN briefing_id INTEGER")
        have = {r["name"] for r in hub.db().execute("PRAGMA table_info(subscribers)")}
        for col in (*FIT_PREFS, "uses"):  # what fits their work (added later): sources, setup, licence, use cases
            if col not in have:
                hub.db().execute(f"ALTER TABLE subscribers ADD COLUMN {col} TEXT")
        hub.db().execute("CREATE INDEX IF NOT EXISTS events_kind_sub ON events(subscriber_id, kind, at)")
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


def sender_address():
    """The address briefings come from, for "add us to your contacts"."""
    via = mail_via()
    raw = os.environ.get("EMAIL_FROM") if via == "resend" else os.environ.get("GMAIL_USER") if via == "gmail" else ""
    m = re.search(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", raw or "")
    return m.group(0) if m else ""


def send_mail(to, subject, html_body, text, headers=None):
    """(ok, error). Never raises."""
    via = mail_via()
    try:
        if via == "resend":
            data = {"from": os.environ["EMAIL_FROM"], "to": [to], "subject": subject, "html": html_body, "text": text}
            if os.environ.get("EMAIL_REPLY_TO"):
                data["reply_to"] = os.environ["EMAIL_REPLY_TO"]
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
            # what a careful sender always sets: a date, an id from our own name, and somewhere a reply reaches
            m["Date"] = formatdate(localtime=False)
            m["Message-ID"] = make_msgid(domain=urllib.parse.urlparse(hub.SITE).hostname or "nextfit")
            m["Reply-To"] = os.environ.get("EMAIL_REPLY_TO") or os.environ["GMAIL_USER"]
            for k, v in (headers or {}).items():
                m[k] = v
            m.set_content(text)
            m.add_alternative(html_body, subtype="html")
            with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=ssl.create_default_context(), timeout=20) as s:
                s.login(os.environ["GMAIL_USER"], re.sub(r"\s+", "", os.environ["GMAIL_APP_PASSWORD"]))
                s.send_message(m)
            return True, ""
        return False, "no email provider configured"
    except smtplib.SMTPRecipientsRefused:
        return False, "bounced: the address was refused"
    except urllib.error.HTTPError as e:
        if e.code == 422:
            return False, "bounced: the address was refused"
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
    if isinstance(p.get("uses"), list):
        out["uses"] = [u for u in dict.fromkeys(p["uses"]) if u in hub.USE][:8]
    if "newsletter" in p:
        out["newsletter"] = bool(p["newsletter"])
    if p.get("frequency") in FREQ_DAYS:
        out["frequency"] = p["frequency"]
    for k, allowed in FIT_PREFS.items():
        if p.get(k) in allowed:
            out[k] = p[k]
    return out


def pref(s, k):
    """A fit preference of this subscriber, or its default (no filtering) when it was never set."""
    try:
        v = s[k]
    except (IndexError, KeyError):
        v = None
    return v if v in FIT_PREFS[k] else FIT_PREFS[k][0]


def fits(s, it):
    """The hard filters: where it comes from, how much setup it takes, and whether its licence allows commercial use."""
    src = pref(s, "sources")
    if src != "both" and it.get("source") != src:
        return False
    if it.get("effort") not in SETUP_OK[pref(s, "setup")] and pref(s, "setup") != "any":
        return False
    if pref(s, "licence") == "commercial" and it.get("licence_kind") != "open":
        return False
    return True


def event(kind, sid=None, item_id=None, detail=None, at=None, briefing_id=None):
    db().execute("INSERT INTO events(at, kind, subscriber_id, item_id, detail, briefing_id) VALUES(?,?,?,?,?,?)",
                 (at or now_iso(), kind, sid, item_id, json.dumps(detail) if isinstance(detail, (dict, list)) else detail, briefing_id))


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
    if "uses" in prefs:
        sets.append("uses=?"); args.append(json.dumps(prefs["uses"]))
    for k in FIT_PREFS:
        if k in prefs:
            sets.append(f"{k}=?"); args.append(prefs[k])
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
    if actor_event:
        before = {"persona": s["persona"], "interests": json.loads(s["interests"] or "[]"), "level": s["level"], "uses": uses_of(s), **{k: pref(s, k) for k in FIT_PREFS}}
        changed = {k: {"from": before[k], "to": prefs[k]} for k in ("persona", "interests", "level", "uses", *FIT_PREFS) if k in prefs and prefs[k] != before[k]}
        if changed:
            event("prefs", sid, detail=changed)


def unsubscribe(sid, how, reason=None):
    with hub.lock:
        s = subscriber(sid)
        if s and s["newsletter"]:
            db().execute("UPDATE subscribers SET newsletter=0, unsubscribed_at=?, updated_at=? WHERE id=?", (now_iso(), now_iso(), sid))
            event("unsubscribe", sid, detail={"how": how, "reason": reason if reason in UNSUB_REASONS else None})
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
            cur = db().execute("INSERT INTO subscribers(email, created_at) VALUES(?,?)", (email, now_iso()))  # pending until confirmed
            event("register", cur.lastrowid)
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
            if new and any(k in prefs for k in ("persona", "interests", "level", "newsletter", *FIT_PREFS)):
                event("onboarded", s["id"], detail={k: prefs[k] for k in ("persona", "level", "frequency", *FIT_PREFS) if k in prefs})
        db().commit()
    return s["id"], new


def uses_of(s):
    """The use cases a subscriber said their team wants AI for ([] when never asked)."""
    try:
        return [u for u in json.loads(s["uses"] or "[]") if u in hub.USE]
    except (IndexError, KeyError, ValueError, TypeError):
        return []


def public_sub(s):
    """The subscriber's own view of their account."""
    return {"email": s["email"], "persona": s["persona"], "interests": json.loads(s["interests"] or "[]"), "level": s["level"], "uses": uses_of(s),
            "sources": pref(s, "sources"), "setup": pref(s, "setup"), "licence": pref(s, "licence"),
            "newsletter": bool(s["newsletter"]), "frequency": s["frequency"], "since": (s["confirmed_at"] or "")[:10],
            "subscribed_at": s["subscribed_at"], "unsubscribed_at": s["unsubscribed_at"]}


# ---------- feedback ----------

def item_states(sid):
    """The latest action per project for this subscriber."""
    rows = db().execute("""SELECT f.* FROM feedback f JOIN (SELECT item_id, MAX(id) m FROM feedback WHERE subscriber_id=? GROUP BY item_id) x
                           ON f.id = x.m ORDER BY f.id DESC""", (sid,)).fetchall()
    return {r["item_id"]: r for r in rows}


def record_feedback(sid, item_id, action, reason=None, note=None, via="account", briefing_id=None):
    if action not in ACTIONS or not db().execute("SELECT 1 FROM items WHERE id=?", (item_id,)).fetchone():
        return False
    if action == "not_relevant":
        reason = reason if reason in REASONS else None
        note = re.sub(r"\s+", " ", (note or "")).strip()[:200] or None
    else:
        reason = note = None
    with hub.lock:
        db().execute("INSERT INTO feedback(subscriber_id, item_id, created_at, action, reason, note, via, briefing_id) VALUES(?,?,?,?,?,?,?,?)",
                     (sid, item_id, now_iso(), action, reason, note, via, briefing_id))
        db().commit()
    return True


def observed(sid):
    """What this person's behaviour says about each topic, from stored events and marks (facts, not guesses):
    {topic: {"score", "items" (projects with a positive signal), "strong" (saved / tried / using), "wrong_topic", "days"}}.
    Clicks, views and topic visits count once per project (or topic) per day; marks count by their latest state."""
    out = {}

    def at(tp):
        return out.setdefault(tp, {"score": 0.0, "items": set(), "strong": 0, "wrong_topic": 0, "days": set()})
    seen = set()
    for r in db().execute("""SELECT e.kind, e.item_id, e.detail, substr(e.at, 1, 10) day, i.topic FROM events e
                             LEFT JOIN items i ON i.id = e.item_id
                             WHERE e.subscriber_id=? AND e.kind IN ('click', 'view', 'topic') ORDER BY e.id DESC LIMIT 2000""", (sid,)):
        tp = r["detail"] if r["kind"] == "topic" else r["topic"]
        key = (r["kind"] == "topic", r["item_id"] or tp, r["day"])
        if not tp or tp not in hub.TOPIC or key in seen:
            continue
        seen.add(key)
        o = at(tp)
        o["score"] += SIGNAL[r["kind"]]
        o["days"].add(r["day"])
        if r["item_id"]:
            o["items"].add(r["item_id"])
    states = item_states(sid)
    if states:
        topics = {r["id"]: r["topic"] for r in db().execute(f"SELECT id, topic FROM items WHERE id IN ({','.join('?' * len(states))})", list(states))}
        for iid, f in states.items():
            tp = topics.get(iid)
            if not tp or f["action"] == "cleared":
                continue
            o = at(tp)
            if f["action"] == "not_relevant":
                o["score"] += WRONG_TOPIC if f["reason"] == "wrong_topic" else SIGNAL["not_relevant"]
                o["wrong_topic"] += f["reason"] == "wrong_topic"
            else:
                o["score"] += SIGNAL[f["action"]]
                o["strong"] += 1
                o["items"].add(iid)
    for o in out.values():
        o["items"], o["days"] = len(o["items"]), len(o["days"])
        o["score"] = round(o["score"], 1)
    return out


def emerging(obs, declared):
    """Topics the person did not pick but keeps choosing: a strong mark and positive signals on two projects or more.
    An inference, shown as one; it widens the next briefing a little and never changes what they declared."""
    return {tp for tp, o in obs.items() if tp not in declared and o["score"] >= 5 and o["items"] >= 2 and o["strong"] >= 1}


def taste(sid):
    """Nudges for matching, from the combination of signals: per topic, per setup effort, the topics to leave out
    ("wrong topic" said twice or more) and the topics they seem to be growing into. Never touches the review."""
    obs = observed(sid)
    by_topic = {tp: max(-3.0, min(2.0, o["score"] * 0.15)) for tp, o in obs.items()}
    effort = {}
    for r in db().execute("""SELECT f.reason FROM feedback f JOIN (SELECT item_id, MAX(id) m FROM feedback WHERE subscriber_id=? GROUP BY item_id) x
                             ON f.id = x.m WHERE f.action='not_relevant'""", (sid,)):
        if r["reason"] == "too_advanced":
            effort["hard"] = effort.get("hard", 0) - 1.0
            effort["medium"] = effort.get("medium", 0) - 0.3
        elif r["reason"] == "too_basic":
            effort["easy"] = effort.get("easy", 0) - 1.0
    s = subscriber(sid)
    declared = set(json.loads(s["interests"] or "[]")) if s else set()
    left_out = {tp for tp, o in obs.items() if o["wrong_topic"] >= 2}
    return by_topic, {k: max(-3.0, min(1.0, v)) for k, v in effort.items()}, left_out, emerging(obs, declared)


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


VARIANT = re.compile(r"[-_.](gguf|ggml|awq|gptq|mlx|exl2|onnx|openvino|fp8|fp16|bf16|int4|int8|nf4|[2-8]bit|q[2-8](_k(_[msl])?)?|"
                     r"uncensored|abliterated|instruct|it|chat|hf|dpo|sft|i1|imatrix)$", re.I)


def family(it):
    """What makes two catalog entries the same discovery: for Hugging Face, the model's base name without its formats and
    quantisations (whoever published it); for GitHub, the repository itself."""
    if it["source"] != "huggingface":
        return it["id"]
    name = it["name"].split("/")[-1].lower()
    while True:
        new = VARIANT.sub("", name)
        if new == name:
            return "hf:" + name
        name = new


def relevance(s, r, it, tastes):
    """How well a qualifying project matches this subscriber, or None when it does not match at all. Their declared
    interests decide; a topic they keep choosing without having picked it may come in too (and is said so)."""
    interests = json.loads(s["interests"] or "[]")
    lean = PERSONA_TOPICS.get(s["persona"] or "", ())
    by_topic, by_effort, left_out, growing = tastes
    tp = r["topic"]
    if tp in left_out or not fits(s, it):
        return None
    if interests and tp not in interests and tp not in growing:
        return None
    if not interests and lean and tp not in lean and tp not in growing:
        return None
    score = (r["score"] or 0) + leaning(s["persona"], tp)
    if set(uses_of(s)) & set(it.get("uses") or []):
        score += USE_BONUS
    score += PERSONA_EFFORT.get(s["persona"] or "", {}).get(it["effort"], 0)
    score += by_topic.get(tp, 0) + by_effort.get(it["effort"], 0)
    return round(score, 3)


USE_BONUS = 1000  # what their team wants AI for outranks everything else that fits them


def pick_for(s, pool=None, at=None):
    """The discoveries for this subscriber's next edition, best first: new to them (no project, and no other format of
    a project, sent before), not acted on, matching what they said and what they do. Each carries why it is there and
    the other formats of the same project in the pool."""
    pool = pool if pool is not None else qualifying(at)
    sent = db().execute("""SELECT i.id, i.name, i.source FROM recommendations r JOIN items i ON i.id = r.item_id
                           WHERE r.subscriber_id=?""", (s["id"],)).fetchall()
    gone = {r["id"] for r in sent} | {r["item_id"] for r in db().execute("SELECT DISTINCT item_id FROM feedback WHERE subscriber_id=?", (s["id"],))}
    gone_families = {family(r) for r in sent}
    tastes = taste(s["id"])
    interests = set(json.loads(s["interests"] or "[]"))
    best = {}
    variants = {}
    for r, it in pool:
        fam = family(it)
        if r["id"] in gone or fam in gone_families:
            continue
        rel = relevance(s, r, it, tastes)
        if rel is None:
            continue
        variants.setdefault(fam, []).append(it)
        if fam not in best or rel > best[fam][0]:
            best[fam] = (rel, it)
    picks = sorted(best.values(), key=lambda x: -x[0])[:MAX_ITEMS.get(s["frequency"] or "weekly", 5)]
    for rel, it in picks:
        fam = family(it)
        it["_variants"] = [v["name"] for v in variants[fam] if v["id"] != it["id"]]
        it["_why"] = "growing" if it["topic"] in tastes[3] else "declared" if it["topic"] in interests else "persona"
        it["_use"] = next((u for u in it.get("uses") or [] if u in uses_of(s)), None)
    return picks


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
    """Why a group of discoveries is in this person's briefing, said once per topic, never on every item."""
    topic = hub.TOPIC[it["topic"]][2]
    why = it.get("_why")
    if why == "growing":
        return f"You've been exploring {topic} lately"
    if why == "declared" or it["topic"] in json.loads(s["interests"] or "[]"):
        return f"{topic}, which you follow"
    if s["persona"] in PERSONA_EN:
        return f"{topic}, popular with {PERSONA_EN[s['persona']]}"
    return topic


def short(n):
    n = n or 0
    return f"{n / 1e6:.1f}M" if n >= 1e6 else f"{n / 1000:.1f}k".replace(".0k", "k") if n >= 1000 else str(n)


def teaser(txt, n=150):
    """The first sentence of the review, cut at a word: enough to be curious, not the review itself."""
    t = first_sentence(txt or "").strip()
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0].rstrip(",;:") + "…"


PERSONA_ONE = {"vibecoder": "a vibecoder", "developer": "a developer", "founder": "a founder", "explorer": "a curious explorer"}
LEVEL_PHRASE = {"simple": "simple level", "practical": "practical level", "technical": "technical level"}
SETUP_CHIP = {"easy": "Quick setup", "medium": "Some setup", "hard": "Serious setup"}
SETUP_WHY = {"easy": "sets up in minutes", "medium": "needs only some setup"}
TUNE_SETUP = {"any": "Any setup", "some": "Easy or moderate setups", "quick": "Quick setups only"}
TUNE_SOURCES = {"both": "GitHub + Hugging Face", "github": "Open-source projects (GitHub)", "huggingface": "AI models & datasets (Hugging Face)"}
TUNE_LICENCE = {"any": "Any use", "commercial": "Allowed at work"}


def topic_names(ids, n=2):
    names = [hub.TOPIC[t][2] for t in ids if t in hub.TOPIC]
    if len(names) > n:
        return ", ".join(names[:n]) + f" and {len(names) - n} more"
    return ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else "".join(names)


def why_line(s, it):
    """Why this one is in their briefing: who it is built for, then what about it fits them (their persona, a growing
    interest, the setup they asked for). Plain words, one or two short sentences."""
    who = teaser(it.get("who") or "", 110).rstrip(". ")
    fit = []
    if it.get("_why") == "growing":
        fit.append(f"follows your recent interest in {hub.TOPIC[it['topic']][2]}")
    elif s["persona"] in PERSONA_ONE and s["persona"][:6] not in who.lower():  # not when "built for" already says it
        fit.append(f"suits {PERSONA_ONE[s['persona']]}")
    if it.get("_use") in hub.USE:
        fit.insert(0, f"fits your team's {hub.USE[it['_use']][1].lower()} work".replace("software development work", "software work"))
    if pref(s, "setup") != "any" and it.get("effort") in SETUP_WHY:
        fit.append(SETUP_WHY[it["effort"]])
    out = f"Built for {who[0].lower() + who[1:]}." if who else ""
    if fit:
        f = " and ".join(fit)
        out += (" " if out else "") + f[0].upper() + f[1:] + "."
    return out


def tuned(s):
    """Their preferences in one line, for the footer: what the picks were tuned to, and where to change it."""
    interests = json.loads(s["interests"] or "[]")
    topics = topic_names(interests, 3) if interests else "All topics that suit you"
    return " · ".join([topics, f"{LEVEL_EN.get(level_of(s))} explanations", TUNE_SETUP[pref(s, "setup")],
                       TUNE_SOURCES[pref(s, "sources")], TUNE_LICENCE[pref(s, "licence")]])


def render(s, picks, bid, sample=False):
    """The briefing: a short, personal invitation to the site. A warm headline, a scan list when there are several, then
    each discovery with a name, what it does in a sentence, why it fits this person, its verdict, and one clear way to the
    full review on Nextfit. The review itself (fit, confidence, health, commands) stays on the site. The footer says what
    the picks were tuned to, with one link to change it. Tables and inline styles, so it holds up in every mail app.
    sample=True: the public sample on the site, for no one; its links open the reviews directly and count nothing."""
    e = html.escape
    level = level_of(s)
    freq = s["frequency"] or "weekly"
    period = {"daily": "today", "weekly": "this week", "monthly": "this month"}[freq]
    unsub = "/account" if sample else f"{hub.SITE}/unsubscribe?t={token({'s': s['id'], 'a': 'unsub'})}"
    manage = "/account" if sample else f"{hub.SITE}/account"
    ink, ink2, muted, line, bg, accent, green, greenbg, soft = "#111827", "#364152", "#667085", "#E6EAF0", "#F4F6FA", "#2563EB", "#13834F", "#EAF7EF", "#EEF3FF"
    font = "-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
    show_setup = level != "simple" or pref(s, "setup") != "any"
    commercial = pref(s, "licence") == "commercial"
    interests = json.loads(s["interests"] or "[]")

    def go(it):
        if sample:
            return "/#" + urllib.parse.quote(it["id"], safe=":/")
        return f"{hub.SITE}/go?t={token({'s': s['id'], 'i': it['id'], 'b': bid}, 365)}"

    def act(it, a):
        if sample:
            return "/account"
        return f"{hub.SITE}/account?act={token({'s': s['id'], 'i': it['id'], 'a': a, 'b': bid}, 90)}"

    def name_of(it):
        return it["name"].split("/", 1)[-1]

    def chips_of(it):
        out = [hub.USE[u][1] for u in (it.get("uses") or [])[:1] if u in hub.USE]  # what a team would use it for
        if show_setup and it.get("effort") in SETUP_CHIP:
            out.append(SETUP_CHIP[it["effort"]])
        if commercial and it.get("licence_kind") == "open":
            out.append("Allowed at work")
        return out

    def chip(txt):
        free = txt == "Allowed at work"
        return (f'<span style="display:inline-block;font-size:11.5px;font-weight:700;color:{green if free else ink2};background:{greenbg if free else bg};'
                f'border-radius:999px;padding:3px 9px;margin:0 6px 0 0;white-space:nowrap">{e(txt)}</span>')

    def card(it, first):
        hf = it["source"] == "huggingface"
        bits = [("♥ " if hf else "★ ") + short(it["stars"]) + (" likes" if hf else " stars")]
        if it.get("week"):
            bits.append(f"+{short(it['week'])} this week")
        if level == "technical":
            bits.append(it.get("params") and f"{it['params']} params" or it.get("lang") or it.get("task") or "")
        meta = " · ".join(b for b in bits if b)
        why = why_line(s, it)
        tags = chips_of(it)
        tag_row = f'<div style="padding:10px 0 0">{"".join(chip(x) for x in tags)}</div>' if tags else ""
        why_row = (f'<div style="font-size:14px;line-height:1.5;color:{ink};padding:10px 0 0"><span style="color:{accent};font-weight:700">Why this one:</span> {e(why)}</div>'
                   if why else "")
        variants = it.get("_variants") or []
        also = (f'<div style="font-size:12.5px;color:{muted};padding:8px 0 0">Also out as {len(variants)} other format{"s" if len(variants) > 1 else ""} '
                f'(like {e(variants[0].split("/")[-1])}): compared on Nextfit.</div>') if variants else ""
        return f'''
<tr><td style="padding:0 0 12px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#FFFFFF;border:1px solid {line};border-radius:16px"><tr><td style="padding:18px 20px">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
    <td style="font-size:12px;color:{muted}">{"🤗 Hugging Face" if hf else "GitHub"} · {e(meta)}</td>
    <td align="right"><span style="display:inline-block;font-size:11px;font-weight:800;color:{green};background:{greenbg};border-radius:999px;padding:3px 9px;white-space:nowrap">Worth it</span></td>
  </tr></table>
  <a href="{go(it)}" style="display:block;padding:8px 0 4px;font-size:{21 if first else 19}px;line-height:1.25;font-weight:800;color:{ink};text-decoration:none;letter-spacing:-.01em">{e(name_of(it))}</a>
  <div style="font-size:15px;line-height:1.5;color:{ink2}">{e(teaser(it["what"]))}</div>
  {tag_row}
  {why_row}
  {also}
  <table role="presentation" cellpadding="0" cellspacing="0" style="margin:16px 0 0"><tr>
    <td style="background:{accent};border-radius:10px"><a href="{go(it)}" style="display:inline-block;padding:12px 20px;font-size:15px;font-weight:700;color:#FFFFFF;text-decoration:none;white-space:nowrap">Read the review &rarr;</a></td>
  </tr></table>
  <div style="font-size:12.5px;padding:10px 0 0"><a href="{act(it, 'saved')}" style="color:{muted};text-decoration:none;font-weight:600">Save for later</a>
    <span style="color:{line}">&nbsp;|&nbsp;</span><a href="{act(it, 'not_relevant')}" style="color:{muted};text-decoration:none;font-weight:600">Not for me</a></div>
</td></tr></table>
</td></tr>'''

    # related discoveries sit together under their topic; the reason for the topic is said once
    groups = []
    for rel, it in picks:
        g = next((g for g in groups if g[0] == it["topic"]), None)
        if not g:
            g = (it["topic"], why_you(s, it), [])
            groups.append(g)
        g[2].append(it)
    body, first, order = "", True, []
    for topic, why, items in groups:
        # the topic you follow needs no saying; a reason is shown only when it tells you something (a growing interest, your persona)
        note = "" if items[0].get("_why") == "declared" else (why.split(",")[-1].strip() if "," in why else why)
        body += (f'<tr><td style="padding:14px 4px 8px;font-size:12px;font-weight:800;letter-spacing:.07em;text-transform:uppercase;color:{muted}">'
                 f'{e(hub.TOPIC[topic][2])}' + (f'<span style="font-weight:600;letter-spacing:0;text-transform:none;color:{accent}"> &nbsp;·&nbsp; {e(note)}</span>' if note else "") + '</td></tr>')
        for it in items:
            body += card(it, first)
            order.append(it)
            first = False
    n = len(picks)
    top = name_of(picks[0][1])
    headline = f"Your {n} picks {period}" if n > 1 else f"Your pick {period}"
    who = PERSONA_ONE.get(s["persona"] or "")
    sub = "For you: " + (f"{topic_names(interests)}, " if interests else "") + f"{LEVEL_PHRASE.get(level, 'practical level')}."
    if sample:
        sub = "For you: the topics you pick, at the level you pick."
    pre = f"{top} leads your {n} picks {period}." if n > 1 else f"{top}: your pick {period}."
    toc = ""
    if n >= 3:  # several: a list to scan first, in the order they appear below
        rows = "".join(f'<tr><td style="padding:0 18px {14 if i == n else 7}px;font-size:14.5px;line-height:1.4">'
                       f'<span style="color:{muted};font-weight:700">{i}.</span>&nbsp; <a href="{go(it)}" style="color:{ink};font-weight:700;text-decoration:none">{e(name_of(it))}</a>'
                       f'<span style="color:{muted}"> &nbsp;·&nbsp; {e(hub.TOPIC[it["topic"]][2])}</span></td></tr>' for i, it in enumerate(order, 1))
        toc = (f'<tr><td style="padding:4px 0 6px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{soft};border-radius:14px">'
               f'<tr><td style="padding:14px 18px 10px;font-size:12px;font-weight:800;letter-spacing:.07em;text-transform:uppercase;color:{muted}">In this issue</td></tr>'
               f'{rows}</table></td></tr>')
    tune = tuned(s)
    # the public sample: says what it is and how yours differs, and ends where yours begins
    sample_top = (f'<tr><td style="padding:0 0 14px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{soft};border-radius:14px"><tr>'
                  f'<td style="padding:12px 16px;font-size:13.5px;line-height:1.55;color:{ink2}"><a href="/" style="color:{accent};font-weight:700;text-decoration:none">&larr; Nextfit</a>'
                  f'&nbsp; <b style="color:{ink}">A sample briefing</b>, from this week\'s real picks. Yours follows your topics and level, and arrives by email '
                  f'daily, weekly or monthly. Tap “Not for me” on one and you get fewer like it.</td></tr></table></td></tr>')
    sample_end = (f'<tr><td align="center" style="padding:22px 0 0"><table role="presentation" cellpadding="0" cellspacing="0"><tr>'
                  f'<td style="background:{accent};border-radius:12px"><a href="/account" style="display:inline-block;padding:14px 26px;font-size:16px;font-weight:800;color:#FFFFFF;text-decoration:none">Set up my briefing &rarr;</a></td>'
                  f'</tr></table></td></tr>')
    html_body = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light"><meta name="supported-color-schemes" content="light"><title>Nextfit</title></head>
<body style="margin:0;padding:0;background:{bg};font-family:{font};color:{ink};-webkit-font-smoothing:antialiased">
<div style="display:none;max-height:0;overflow:hidden;opacity:0">{e(pre)}&#8199;&#847;&#8199;&#847;&#8199;&#847;&#8199;&#847;</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{bg}"><tr><td align="center" style="padding:22px 12px 34px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px">
{sample_top if sample else ""}
<tr><td style="padding:0 4px 16px">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
    <td><a href="{hub.SITE}" style="text-decoration:none"><img src="{hub.SITE}/brand/logo-light.png" width="92" height="24" alt="Nextfit" style="display:block;border:0;height:24px;width:auto"></a></td>
    <td align="right" style="font-size:12px;color:{muted}">Your {e(freq)} briefing</td>
  </tr></table>
</td></tr>
<tr><td style="padding:0 4px 12px">
  <div style="font-size:26px;line-height:1.2;font-weight:800;letter-spacing:-.02em;color:{ink}">{e(headline)}</div>
  <div style="font-size:15px;line-height:1.5;color:{ink};padding:6px 0 0">{e(sub)}</div>
  <div style="font-size:13.5px;line-height:1.55;color:{muted};padding:6px 0 0">New on GitHub and Hugging Face, each judged <b style="color:{green}">Worth it</b> in a full review. Open one to see how it fits your stack, what setup takes and how to try it.</div>
</td></tr>
{toc}
{body}
<tr><td style="padding:10px 0 0">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="border:1px dashed #D2D9E5;border-radius:14px"><tr>
    <td style="padding:12px 16px;font-size:12.5px;line-height:1.6;color:{ink2}"><b style="color:{ink}">Tuned to you:</b> {e(tune)} &nbsp;<a href="{manage}" style="color:{accent};font-weight:700;text-decoration:none">Change</a></td>
  </tr></table>
</td></tr>
<tr><td style="padding:14px 8px 0;font-size:12px;line-height:1.7;color:{muted};text-align:center">
  <b style="color:{ink2}">Nextfit</b> · GitHub &amp; Hugging Face in one place. “Not for me” makes the next one fit better.<br>
  <a href="{manage}" style="color:{ink2}">Preferences &amp; frequency</a> &nbsp;·&nbsp; <a href="{unsub}" style="color:{ink2}">Unsubscribe</a>
  {f'<br>To keep these in your inbox, add {e(sender_address())} to your contacts.' if sender_address() and not sample else ""}
</td></tr>
{sample_end if sample else ""}
</table></td></tr></table></body></html>'''
    texts = []
    for it in order:
        why, tags = why_line(s, it), chips_of(it)
        texts.append(f"{name_of(it)} (Worth it" + "".join(f", {x.lower()}" for x in tags) + f")\n{teaser(it['what'])}\n"
                     + (f"Why this one: {why}\n" if why else "") + f"Read the review: {go(it)}\n")
    scan = ("In this issue:\n" + "".join(f"{i}. {name_of(it)}\n" for i, it in enumerate(order, 1)) + "\n") if n >= 3 else ""
    text = (f"Nextfit · {headline}\n{sub}\n\n" + scan + "\n".join(texts)
            + f"\nTuned to you: {tune}\nChange it: {manage}\nUnsubscribe: {unsub}\n"
            + (f"To keep these in your inbox, add {sender_address()} to your contacts.\n" if sender_address() else ""))
    headers = {"List-Unsubscribe": f"<{hub.SITE}/api/unsubscribe?t={token({'s': s['id'], 'a': 'unsub'})}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}
    subject = f"{top} and {n - 1} more pick{'s' if n > 2 else ''} {period}" if n > 1 else f"{top}: your pick {period}"
    return subject, html_body, text, headers


def run_briefings(at=None, only=None):
    """One pass of the delivery path: each due subscriber gets an edition, a skip (nothing qualified), or a recorded failure."""
    at = at or hub.now()
    pool = qualifying(at)
    summary = {"sent": 0, "held": 0, "skipped": 0, "failed": 0, "bounced": 0}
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
                             (s["id"], t, "skipped", s["frequency"], level_of(s), "nothing new qualified"))
                db().commit()
            summary["skipped"] += 1
            continue
        with hub.lock:
            cur = db().execute("INSERT INTO briefings(subscriber_id, created_at, status, frequency, level, items) VALUES(?,?,?,?,?,?)",
                               (s["id"], t, "building", s["frequency"], level_of(s), len(picks)))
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
            status = "sent" if ok else "bounced" if (err or "").startswith("bounced") else "failed"
        else:
            os.makedirs(OUTBOX, exist_ok=True)
            with open(os.path.join(OUTBOX, f"briefing-{bid}.html"), "w", encoding="utf-8") as f:
                f.write(body)
            status, err = "held", "no email provider configured: written to the outbox, not sent"
        with hub.lock:
            db().execute("UPDATE briefings SET status=?, error=? WHERE id=?", (status, err or None, bid))
            if status in ("sent", "held"):  # delivered (or held for delivery): never again to this subscriber
                db().executemany("INSERT OR IGNORE INTO recommendations(subscriber_id, item_id, briefing_id, created_at, relevance) VALUES(?,?,?,?,?)",
                                 [(s["id"], it["id"], bid, t, rel) for rel, it in picks])
            db().commit()
        summary[status] += 1
        if status in ("failed", "bounced"):
            print(json.dumps({"evt": "briefing_" + status, "briefing": bid, "error": err}), flush=True)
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


def preview_briefing():
    """Emails each admin a preview of their next edition, marked as one, without recording it: nothing counts as
    delivered, so the real next edition is unchanged. When everything new was already sent to them, the preview shows
    the best current matches anyway, so the design can always be seen."""
    out = {}
    pool = qualifying()
    for email in sorted(admin_emails()):
        s = db().execute("SELECT * FROM subscribers WHERE email=? AND confirmed_at IS NOT NULL", (email,)).fetchone()
        if not s:
            out[email.split("@")[0][:2] + "…"] = "no confirmed account"
            continue
        picks = pick_for(s, pool)
        if not picks:
            tastes = taste(s["id"])
            seen, picks = set(), []
            for r, it in sorted(pool, key=lambda x: -(x[0]["score"] or 0)):
                if family(it) in seen or relevance(s, r, it, tastes) is None:
                    continue
                seen.add(family(it))
                it["_why"], it["_variants"] = "declared", []
                picks.append((0, it))
            picks = picks[:MAX_ITEMS.get(s["frequency"] or "weekly", 5)]
        if not picks:
            out[s["id"]] = "nothing qualifies"
            continue
        subject, body, text, headers = render(s, picks, None)
        ok, err = send_mail(email, "[Preview] " + subject, body, text, headers) if mail_via() else (False, "no email provider configured")
        out[s["id"]] = {"items": len(picks), "sent": ok, "error": err or None}
    print(json.dumps(out), flush=True)
    return out


SAMPLE_N = 3
_sample = {"t": 0, "html": None}


def sample_briefing():
    """The sample on the site: a weekly edition for no one in particular, made from the best current picks (one per
    project, at most two per topic), so a visitor sees exactly what arrives. Kept ten minutes. None when nothing qualifies."""
    if time.time() - _sample["t"] < 600 and _sample["html"]:
        return _sample["html"]
    s = {"id": 0, "persona": None, "interests": "[]", "level": "practical", "frequency": "weekly"}
    seen, per_topic, picks = set(), {}, []
    for r, it in sorted(qualifying(), key=lambda x: -(x[0]["score"] or 0)):
        fam = family(it)
        if fam in seen or per_topic.get(it["topic"], 0) >= 2:
            continue
        seen.add(fam)
        per_topic[it["topic"]] = per_topic.get(it["topic"], 0) + 1
        it["_why"], it["_variants"] = "declared", []
        picks.append((0, it))
        if len(picks) == SAMPLE_N:
            break
    html_body = render(s, picks, None, sample=True)[1] if picks else None
    _sample.update(t=time.time(), html=html_body)
    return html_body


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
        "briefings": {"sent": br.get("sent", 0), "held": br.get("held", 0), "skipped": br.get("skipped", 0), "failed": br.get("failed", 0), "bounced": br.get("bounced", 0)},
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
    for r in db().execute("SELECT * FROM events WHERE subscriber_id=? ORDER BY id", (sid,)):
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
    import insights
    return {"id": s["id"], **public_sub(s), "status": status_of(s), "created_at": s["created_at"], "confirmed_at": s["confirmed_at"],
            "last_seen_at": s["last_seen_at"], "timeline": tl, "names": names, "behaviour": insights.person(sid)}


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


def ai_view():
    """The AI settings for the admin page: never the key, only whether one is saved and its last four characters."""
    st, day = hub.ai_settings(), hub.now().strftime("%Y-%m-%d")
    calls = {}
    for r in hub.db().execute("SELECT k, v FROM meta WHERE k LIKE ?", (f"ai_calls:{day}:%",)):
        _, _, side, kind, ok = r["k"].split(":")  # ai_calls:<day>:<admin|server>:<provider>:<ok|fail>
        calls.setdefault(f"{side}:{kind}", {"ok": 0, "fail": 0})[ok] = int(r["v"] or 0)
    srv = hub.server_endpoint()
    try:
        last = json.loads(hub.meta("ai_last_error") or "null")
    except Exception:
        last = None
    return {"provider": st.get("provider") or "", "model": st.get("model") or "", "per_day": st.get("per_day"),
            "key_set": bool(st.get("key")), "key_ok": bool(st.get("key")) and hub.unseal(st.get("key")) is not None, "hint": st.get("hint") or "",
            "providers": {k: {"label": v["label"], "models": hub.provider_models(k, st.get("model") if k == st.get("provider") else None), "value": hub.value_pick(k)} for k, v in hub.PROVIDERS.items()},
            "benchlm": hub.benchlm_view(),
        "tokens": hub.claude_tokens(),
            "server": {"kind": srv[0], "model": srv[3]} if srv else None, "server_per_day": hub.WORDS_PER_DAY,
            "per_day_now": hub.words_per_day(), "reviews_today": hub.words_today(), "calls_today": calls, "last_error": last,
            "day_max": hub.AI_DAY_MAX}


def admin_emails():
    return {e.strip().lower() for e in os.environ.get("NEXTFIT_ADMIN_EMAILS", "").split(",") if e.strip()}


# ---------- HTTP ----------

PAGES = {"/account": "account.html", "/unsubscribe": "account.html", "/admin": "admin.html"}


def handles(path):
    return path in PAGES or path in ("/go", "/sample") or path.startswith(("/api/me", "/api/auth/", "/api/admin", "/api/unsubscribe", "/api/onboarding", "/api/track"))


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


def arrival(h):
    """(subscriber id, briefing id) while a briefing click's half-hour arrival window is open in this browser, else None."""
    try:
        sid, bid, exp, mac = cookies_of(h).get("nf_v", "").split(".")
        if int(exp) > time.time() and same(mac, sign(f"v|{sid}|{bid}|{exp}")):
            return int(sid), int(bid) or None
    except Exception:
        pass
    return None


def track(h, data):
    """Stores one of the site's signals (visit, view of a project, a topic explored), attributed to the subscriber and,
    inside an arrival window, to the briefing. The same signal within 30 minutes counts once; a view right after the
    briefing click that opened it is that click, not a second signal."""
    s = session(h)
    arr = arrival(h)
    sid = s["id"] if s else arr[0] if arr else None
    kind = data.get("kind")
    if not sid or kind not in TRACK_KINDS or limited(f"track:{sid}", 400, 3600):
        return False
    item = topic = None
    if kind == "view":
        item = str(data.get("item") or "")[:200]
        if not db().execute("SELECT 1 FROM items WHERE id=?", (item,)).fetchone():
            return False
    if kind == "topic":
        topic = data.get("topic")
        if topic not in hub.TOPIC:
            return False
    since = hub.iso(hub.now() - timedelta(minutes=30))
    with hub.lock:
        dup = db().execute("""SELECT 1 FROM events WHERE subscriber_id=? AND at>=? AND (
                                (kind=? AND COALESCE(item_id,'')=? AND COALESCE(detail,'')=?) OR (?='view' AND kind='click' AND item_id=?))""",
                           (sid, since, kind, item or "", topic or "", kind, item or "")).fetchone()
        if dup:
            return False
        event(kind, sid, item, topic, briefing_id=arr[1] if arr and arr[0] == sid else None)
        db().commit()
    return True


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
    if path == "/sample":  # a sample briefing, for anyone deciding whether to subscribe
        with hub.lock:
            page = sample_briefing()
        if not page:
            return rep.send(302, b"", extra={"Location": "/account"})
        return rep.send(200, page.replace("<title>Nextfit</title>", "<title>Nextfit · A sample briefing</title>"), "text/html; charset=utf-8")
    if path == "/go":  # a briefing's link: count the click, then open the project's full review on Nextfit
        p = read_token(params.get("t"))
        if not p or not p.get("i"):
            return rep.send(302, b"", extra={"Location": "/"})
        sid, bid = int(p["s"]), p.get("b")
        with hub.lock:
            db().execute("UPDATE recommendations SET clicked_at=COALESCE(clicked_at, ?) WHERE subscriber_id=? AND item_id=?", (now_iso(), sid, p["i"]))
            last = db().execute("SELECT at FROM events WHERE subscriber_id=? AND kind='click' AND item_id=? ORDER BY id DESC LIMIT 1", (sid, p["i"])).fetchone()
            if not last or (hub.now() - hub.when(last["at"])).total_seconds() > 60:  # a double click (or a link scanner) counts once
                event("click", sid, p["i"], briefing_id=bid)
            db().commit()
        exp = int(time.time() + ARRIVAL_MIN * 60)  # what they do next on the site belongs to this briefing, for half an hour
        rep.cookie("nf_v", f"{sid}.{bid or 0}.{exp}.{sign(f'v|{sid}|{bid or 0}|{exp}')}", max_age=ARRIVAL_MIN * 60)
        return rep.send(302, b"", extra={"Location": "/#" + urllib.parse.quote(p["i"], safe=":/")})
    s = session(h)
    if path == "/api/me":
        out = {"signed_in": bool(s), "sign_in": sign_in_open(), "dev": DEV and not mail_via(), "topics": topics_out(),
               "personas": PERSONAS, "persona_topics": PERSONA_TOPICS, "persona_defaults": PERSONA_DEFAULTS, "levels": LEVELS, "sources": SOURCES, "setups": SETUPS, "licences": LICENCES, "uses": [{"id": u[0], "label": u[1], "ar": u[2], "blurb": u[3]} for u in hub.USES], "frequencies": list(FREQ_DAYS), "reasons": REASONS, "unsub_reasons": UNSUB_REASONS,
               "track": bool(s) or bool(arrival(h))}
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
        if path == "/api/admin/insights":
            import insights
            return rep.send(200, insights.report(params))
        if path == "/api/admin/subscribers":
            return rep.send(200, subscriber_list(params))
        if path == "/api/admin/subscriber":
            d = subscriber_detail(int(params["id"])) if str(params.get("id", "")).isdigit() else None
            return rep.send(200 if d else 404, d or {"error": "not found"})
        if path == "/api/admin/log":
            rows = db().execute("SELECT * FROM admin_log ORDER BY id DESC LIMIT 200").fetchall()
            return rep.send(200, {"items": [dict(r) for r in rows]})
        if path == "/api/admin/ai":
            return rep.send(200, ai_view())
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
        unsubscribe(p["s"], "link", data.get("reason"))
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
        ok = record_feedback(p["s"], p["i"], action, data.get("reason"), data.get("note"), via="email", briefing_id=p.get("b"))
        it = hub.item(p["i"])
        return rep.send(200 if ok else 400, {"ok": ok, "action": action, "item": mini(it) if it else None})
    if path == "/api/track":  # the site's signals; only for a signed-in subscriber or a briefing's arrival, never anonymous
        return rep.send(200, {"ok": track(h, data)})
    s = session(h)
    if not s:
        return rep.send(401, {"error": "sign_in"})
    if path == "/api/me/prefs":
        prefs = clean_prefs(data)
        if "interests" in data and "interests" not in prefs:
            prefs["interests"] = []
        with hub.lock:
            apply_prefs(s["id"], prefs)
            if data.get("onboarding") and not db().execute("SELECT 1 FROM events WHERE subscriber_id=? AND kind='onboarded'", (s["id"],)).fetchone():
                event("onboarded", s["id"], detail={k: prefs[k] for k in ("persona", "level", "frequency", *FIT_PREFS) if k in prefs})
            db().commit()
        return rep.send(200, {"ok": True, "me": public_sub(subscriber(s["id"]))})
    if path == "/api/me/feedback":
        arr = arrival(h)
        ok = record_feedback(s["id"], str(data.get("item") or ""), data.get("action"), data.get("reason"), data.get("note"),
                             via=data.get("via") if data.get("via") in ("page", "account") else "account",
                             briefing_id=arr[1] if arr and arr[0] == s["id"] else None)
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
        if path == "/api/admin/ai":  # the AI provider, its key (sealed, never sent back) and the daily review limit
            key = str(data.get("key") or "").strip()
            if key and (len(key) < 20 or len(key) > 300 or not re.fullmatch(r"[!-~]+", key)):
                return rep.send(400, {"error": "key"})
            try:
                per_day = int(data["per_day"]) if data.get("per_day") not in (None, "") else None
            except (TypeError, ValueError):
                return rep.send(400, {"error": "per_day"})
            with hub.lock:
                hub.set_ai_settings(provider=data.get("provider"), model=data.get("model"), per_day=per_day,
                                    key=key or None, clear_key=bool(data.get("clear_key")))
                what = ["provider", "model", "per_day"] + (["new key"] if key else []) + (["key removed"] if data.get("clear_key") else [])
                db().execute("INSERT INTO admin_log(at, admin, action, detail) VALUES(?,?,?,?)", (now_iso(), s["email"], "ai_settings", ", ".join(what)))
                db().commit()
            return rep.send(200, {"ok": True, **ai_view()})
        if path == "/api/admin/ai/test":  # one tiny call with the admin's own key, no fallback, so a bad key shows
            if limited("aitest:" + s["email"], 10, 600):
                return rep.send(429, {"error": "slow_down"})
            ep = hub.admin_endpoint()
            if not ep:
                return rep.send(400, {"ok": False, "error": "No provider or key saved yet."})
            try:
                text = hub.ask(ep, 'Reply with only this JSON: {"ok": true}', effort="low")
                return rep.send(200, {"ok": '"ok"' in text, "model": ep[3]})
            except urllib.error.HTTPError as e:
                return rep.send(200, {"ok": False, "error": f"The provider answered {e.code}" + (": check the key" if e.code in (401, 403) else
                                      ": out of credit or rate-limited" if e.code in (402, 429) else "")})
            except Exception as e:
                return rep.send(200, {"ok": False, "error": type(e).__name__})
        if path == "/api/admin/subscriber":
            ok = admin_change(s["email"], int(data.get("id") or 0), data.get("action"), data.get("value"))
            return rep.send(200 if ok else 400, {"ok": ok})
    return rep.send(404, {"error": "not found"})
