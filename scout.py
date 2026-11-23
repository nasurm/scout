"""رف الاكتشافات (the Discovery Shelf): every hour, the newest well-liked GitHub repos that could help our projects.

For each topic it asks GitHub's search for public repos created in the last few weeks, most stars first, and keeps the
best few. Each one gets three short lines in plain English: what it does, what it could do for the business (and for
which of our projects), and how it fits technically (language, licence, age). The shared model gateway words the first
two better when it answers (SCOUT_LLM_URL + SCOUT_LLM_KEY; on the server http://llm-shared:3001/v1), or else Ollama;
without one the lines come from GitHub's own words and the rules below, so the shelf never stops filling.
Lures (fake "free download" repos for paid software) and repos described in a script we cannot word are left out.

Standard library only. `python3 scout.py serve` refreshes every hour and serves the shelf at :8080/scout.json and its
page (index.html) at :8080/; the office reads the JSON through its showcase service, and scout.nassirmajed.sa reaches
the page through Caddy, which asks the showcase who may see it; `python3 scout.py` runs one refresh and prints it.
Optional: SCOUT_GITHUB_TOKEN (more search requests), SCOUT_LLM_URL / SCOUT_LLM_KEY / SCOUT_LLM_MODEL, OLLAMA_URL.
"""
import json, os, re, sys, threading, time, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime, timedelta, timezone

HERE_STATE = os.environ.get("STATE_DIRECTORY", "data")
OUT = os.path.join(HERE_STATE, "scout.json")
EVERY = 3600
NEW_DAYS = 45      # "latest": created within this many days
PER_TOPIC = 6
UA = "office-scout"  # a plain name: nothing about the owner leaves the server

# Our projects, what each would gain, and the words that tie a repo to it.
PROJECTS = {
    "Preddy": ("sharper market and news reads", ["trading", "finance", "market", "stock", "crypto", "news", "forecast", "quant", "sentiment", "time-series", "backtest"]),
    "Probensol": ("better problem analysis and answers", ["agent", "reasoning", "rag", "knowledge", "llm", "decision", "planning", "research"]),
    "Kalemat": ("better Arabic writing and cards", ["arabic", "writing", "text-generation", "nlp", "font", "typography", "poetry", "greeting"]),
    "Seerah Atlas": ("richer maps and history stories", ["map", "maps", "gis", "geospatial", "timeline", "history", "leaflet", "maplibre"]),
    "Rafiq": ("better matching of people", ["matching", "recommendation", "search", "embedding", "vector", "profile", "semantic-search"]),
    "Tessel": ("clearer process maps", ["workflow", "diagram", "flowchart", "bpmn", "process", "graph", "react-flow", "low-code"]),
    "Walashy": ("a smoother marketplace", ["marketplace", "ecommerce", "payment", "listing", "image", "upload", "fraud", "checkout"]),
    "Beldor": ("a richer 3D game", ["threejs", "three-js", "webgl", "webgpu", "game", "physics", "3d", "animation", "shader"]),
    "WhatAuto": ("smarter WhatsApp automation", ["whatsapp", "chatbot", "messaging", "scheduler", "automation", "notifications", "bot"]),
    "The server": ("a safer, cheaper server", ["self-hosted", "selfhosted", "docker", "monitoring", "observability", "backup", "devops", "homelab", "proxy", "security", "caddy"]),
}

# Each topic: its shelf colour, English and Arabic names, the GitHub topics searched, and its usual projects.
TOPICS = [
    ("ai", "#C9A24A", "AI agents & models", "الذكاء الاصطناعي", ["ai-agents", "llm"], ["Probensol", "Preddy"]),
    ("web", "#3F6E8C", "Web apps & UI", "تطبيقات الويب", ["nextjs", "react"], ["Kalemat", "Walashy"]),
    ("arabic", "#2F6B4F", "Arabic & language", "العربية واللغة", ["arabic", "nlp"], ["Kalemat", "Seerah Atlas"]),
    ("data", "#8C3B2E", "Markets & data", "الأسواق والبيانات", ["trading", "data-visualization"], ["Preddy"]),
    ("3d", "#6B4E8C", "3D & games", "ثلاثي الأبعاد والألعاب", ["threejs", "webgpu"], ["Beldor"]),
    ("auto", "#B86A2E", "Automation & messaging", "الأتمتة والرسائل", ["automation", "whatsapp"], ["WhatAuto", "Tessel"]),
    ("maps", "#4A7A7A", "Maps & diagrams", "الخرائط والمخططات", ["maps", "diagram"], ["Seerah Atlas", "Tessel"]),
    ("server", "#4A4F57", "Servers & security", "الخوادم والأمان", ["self-hosted", "security"], ["The server"]),
]

OUR_STACK = {"TypeScript", "JavaScript", "Python", "HTML", "CSS", "Shell", "Dockerfile", "Vue", "Svelte"}
PERMISSIVE = {"mit", "apache-2.0", "bsd-2-clause", "bsd-3-clause", "isc", "0bsd", "unlicense", "mpl-2.0", "cc0-1.0", "zlib"}
COPYLEFT = {"gpl-2.0", "gpl-3.0", "agpl-3.0", "lgpl-2.1", "lgpl-3.0", "sspl-1.0"}

# Fake "free download / cracked" repos that game GitHub's stars; and description words that mean the same.
LURE = re.compile(r"\b(crack(ed)?|keygen|activat(or|ion key)|license key|serial key|full version|free download|premium unlocked|"
                  r"cheats?|aimbot|spoofer|executor|injector|loader|mod menu|unlocker|bypass)\b|windows 10/11", re.I)
LURE_NAME = re.compile(r"-(win|windows|pc|mac|macos|free|download|full)$", re.I)
# paid software named in a repo that its maker does not own
BRANDS = ("microsoft", "adobe", "autodesk", "tableau", "qlik", "power-bi", "photoshop", "visio", "fl-studio", "ableton",
          "solidworks", "coreldraw", "camtasia", "matlab", "davinci", "office-365", "windows-11")

lock = threading.Lock()


def now():
    return datetime.now(timezone.utc)


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def read():
    try:
        with open(OUT, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def write(doc):
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False)
    os.replace(tmp, OUT)


def get_json(url, headers=None, data=None, timeout=20):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def search(topic, since):
    q = f"topic:{topic} created:>{since} stars:>15 archived:false fork:false"
    url = "https://api.github.com/search/repositories?" + urllib.parse.urlencode({"q": q, "sort": "stars", "order": "desc", "per_page": 15})
    h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    tok = os.environ.get("SCOUT_GITHUB_TOKEN")
    if tok:
        h["Authorization"] = "Bearer " + tok
    return get_json(url, h).get("items", [])


def clean(text, n):
    text = re.sub(r"[\U0001F000-\U0001FFFF☀-➿️]", "", text or "")  # emoji
    text = re.sub(r"\s+", " ", re.sub(r"[`*_#>\[\]]", "", text)).strip(" -–—:|")
    if len(text) > n:
        text = text[:n].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return text


def latin(text):
    """Mostly in a script we can show as plain English (or Arabic, which the owner reads)."""
    letters = [c for c in text if c.isalpha()]
    ok = [c for c in letters if c.isascii() or "؀" <= c <= "ۿ"]
    return bool(letters) and len(ok) >= 0.7 * len(letters)


def lure(repo):
    d = repo.get("description") or ""
    no_code = not repo.get("language") and not repo.get("license")
    name, owner = (repo.get("name") or "").lower(), ((repo.get("owner") or {}).get("login") or "").lower()
    brand = any(b in name and b.split("-")[0] not in owner for b in BRANDS)
    return bool(LURE.search(d) or LURE_NAME.search(name) or brand or (no_code and repo.get("size", 0) < 50))


def projects_for(repo, default):
    words = " ".join([repo.get("description") or "", repo.get("name") or "", " ".join(repo.get("topics") or [])]).lower()
    score = {p: sum(1 for w in kw if re.search(r"(^|[^a-z])" + re.escape(w) + r"($|[^a-z])", words)) for p, (_, kw) in PROJECTS.items()}
    best = [p for p, s in sorted(score.items(), key=lambda x: -x[1]) if s > 0][:2]
    return best or default[:1]


def age(created):
    days = (now() - datetime.fromisoformat(created.replace("Z", "+00:00"))).days
    return "today" if days < 1 else f"{days} day{'s' if days != 1 else ''} old" if days < 14 else f"{days // 7} weeks old"


def technical(repo):
    lang = repo.get("language")
    lic = ((repo.get("license") or {}).get("spdx_id") or "").lower()
    fit = f"{lang}, fits our stack" if lang in OUR_STACK else f"{lang}, outside our usual stack" if lang else "Mixed languages"
    use = ("free to use in our code" if lic in PERMISSIVE else "copyleft licence: careful in closed code" if lic in COPYLEFT
           else "no licence yet: read, don't copy" if lic in ("", "noassertion") else f"{lic.upper()} licence: check before use")
    return f"{fit}; {use}; {age(repo['created_at'])}."


def business(repo, projs):
    if not projs:
        return "Worth a look for future work."
    return f"Could bring {PROJECTS[projs[0]][0]}."  # the card names the projects on its own line


# ---------- an optional local model, for plainer words ----------

def llm_endpoint():
    """("openai", url, key, model) | ("ollama", url, None, model) | None, whichever answers."""
    key = os.environ.get("SCOUT_LLM_KEY", "")
    url = os.environ.get("SCOUT_LLM_URL") or ("http://127.0.0.1:8087/v1" if key else "")
    if url:
        return ("openai", url.rstrip("/"), key, os.environ.get("SCOUT_LLM_MODEL", "gpt-oss-120b"))
    base = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    try:
        models = [m["name"] for m in get_json(base + "/api/tags", timeout=3).get("models", [])]
    except Exception:
        return None
    want = os.environ.get("OLLAMA_MODEL")
    model = want if want in models else next((m for m in models if "embed" not in m), None)
    return ("ollama", base, None, model) if model else None


PROMPT = """You write for a busy business owner. For each GitHub repo below, write two lines in very simple, short English
(at most 14 words each, no hype, no emoji):
- what: what it does
- business: what it could do for the named project of ours
Our projects: {projects}.
Answer only JSON: {{"items": [{{"id": "...", "what": "...", "business": "..."}}]}}
Repos:
{repos}"""


def llm_words(ep, batch):
    """{full_name: {"what", "business"}} from the model, or {} if it fails."""
    kind, url, key, model = ep
    projects = "; ".join(f"{p} ({g})" for p, (g, _) in PROJECTS.items())
    repos = "\n".join(json.dumps({"id": r["full_name"], "about": clean(r.get("description"), 240), "topics": (r.get("topics") or [])[:8],
                                  "for": projs}) for r, projs in batch)
    msgs = [{"role": "user", "content": PROMPT.format(projects=projects, repos=repos)}]
    try:
        if kind == "ollama":
            out = get_json(url + "/api/chat", {"Content-Type": "application/json"},
                           json.dumps({"model": model, "messages": msgs, "stream": False, "format": "json", "options": {"temperature": 0.2}}).encode(), 180)
            text = out["message"]["content"]
        else:
            h = {"Content-Type": "application/json"}
            if key:
                h["Authorization"] = "Bearer " + key
            out = get_json(url + "/chat/completions", h, json.dumps({"model": model, "messages": msgs, "temperature": 0.2,
                                                                       "response_format": {"type": "json_object"}}).encode(), 120)
            text = out["choices"][0]["message"]["content"]
        items = json.loads(text[text.find("{"):text.rfind("}") + 1]).get("items", [])
        return {i["id"]: {"what": clean(i.get("what"), 120), "business": clean(i.get("business"), 120)}
                for i in items if isinstance(i, dict) and i.get("id") and i.get("what") and i.get("business")}
    except Exception as e:
        print(f"scout: model words skipped ({type(e).__name__})", flush=True)
        return {}


# ---------- one refresh ----------

def refresh():
    old = read()
    seen = old.get("seen", {})
    words = old.get("words", {})
    t = now()
    since = (t - timedelta(days=NEW_DAYS)).strftime("%Y-%m-%d")
    taken, topics, errors = set(), [], 0
    for tid, color, en, ar, gh_topics, default in TOPICS:
        found = []
        for g in gh_topics:
            try:
                found += search(g, since)
            except Exception as e:
                errors += 1
                print(f"scout: search {g} failed ({e})", flush=True)
            time.sleep(7)  # GitHub allows 10 searches a minute without a token
        items = []
        for r in sorted({r["full_name"]: r for r in found}.values(), key=lambda r: -r["stargazers_count"]):
            if r["full_name"] in taken or not r.get("description") or r.get("archived") or r.get("fork") or lure(r):
                continue
            if not latin(r["description"]) and r["full_name"] not in words:
                continue
            taken.add(r["full_name"])
            items.append(r)
            if len(items) >= PER_TOPIC:
                break
        topics.append((tid, color, en, ar, default, items))
    if errors and not any(items for *_, items in topics):
        old.update(ok=False, tried=iso(t))
        write(old)  # "tried" holds the next attempt off for an hour
        return old
    # plainer words from the local model, for repos it has not worded before
    fresh = [(r, projects_for(r, d)) for _, _, _, _, d, items in topics for r in items if r["full_name"] not in words]
    ep = llm_endpoint() if fresh else None
    for i in range(0, min(len(fresh), 24), 8):
        words.update(llm_words(ep, fresh[i:i + 8]) if ep else {})
    out_topics = []
    for tid, color, en, ar, default, items in topics:
        cards = []
        for r in items:
            projs = projects_for(r, default)
            seen.setdefault(r["full_name"], iso(t))
            w = words.get(r["full_name"], {})
            cards.append({
                "name": r["full_name"], "url": r["html_url"], "stars": r["stargazers_count"], "lang": r.get("language"),
                "what": w.get("what") or clean(r.get("description"), 140),
                "business": w.get("business") or business(r, projs),
                "technical": technical(r), "projects": projs, "since": seen[r["full_name"]],
            })
        out_topics.append({"id": tid, "color": color, "en": en, "ar": ar, "items": cards})
    keep = {c["name"] for tp in out_topics for c in tp["items"]}
    doc = {"at": iso(t), "ok": not errors, "next": iso(t + timedelta(seconds=EVERY)), "model": bool(ep),
           "topics": out_topics,
           # remembered a while, so a repo that drops off and comes back is not "new" again
           "seen": {k: v for k, v in seen.items() if k in keep or v > iso(t - timedelta(days=30))},
           "words": {k: v for k, v in words.items() if k in keep}}
    write(doc)
    return doc


def public(doc=None):
    """What the office shows: the topics and cards, with "new" for repos first seen in the last day."""
    doc = doc or read()
    if not doc.get("topics"):
        return {"at": None, "topics": [], "next": doc.get("next")}
    day = iso(now() - timedelta(days=1))
    return {"at": doc["at"], "next": doc.get("next"), "ok": doc.get("ok", True),
            "topics": [{**tp, "items": [{**c, "new": c["since"] > day} for c in tp["items"]]} for tp in doc["topics"]]}


def refresh_forever():
    while True:
        doc = read()
        last = max(filter(None, [doc.get("at"), doc.get("tried")]), default=None)
        wait = EVERY - (now() - datetime.fromisoformat(last.replace("Z", "+00:00"))).total_seconds() if last else 0
        if wait > 0:
            time.sleep(min(wait, EVERY))
            continue
        try:
            with lock:
                refresh()
        except Exception as e:
            print(f"scout: refresh failed ({type(e).__name__}: {e})", flush=True)
            d = read(); d["tried"] = iso(now())
            write(d)


class Handler(BaseHTTPRequestHandler):
    server_version = "scout"

    def log_message(self, fmt, *args):
        pass

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):  # the shelf's own page, at scout.nassirmajed.sa
            try:
                with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html"), "rb") as f:
                    page = f.read()
            except OSError:
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(page)))
            self.end_headers()
            return self.wfile.write(page)
        if path == "/scout.json":
            body = public()
        elif path == "/health":
            d = read()
            body = {"ok": True, "at": d.get("at"), "tried": d.get("tried"), "topics": len(d.get("topics") or [])}
        else:
            return self.send_error(404)
        data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__" and sys.argv[1:] == ["serve"]:
    threading.Thread(target=refresh_forever, daemon=True, name="refresh").start()
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "8080"))), Handler).serve_forever()
elif __name__ == "__main__":  # one refresh by hand: python3 scout.py
    d = refresh()
    for tp in d.get("topics", []):
        print(f"\n## {tp['en']}")
        for c in tp["items"]:
            print(f"- {c['name']} ★{c['stars']}: {c['what']}\n  business: {c['business']}\n  technical: {c['technical']}")
