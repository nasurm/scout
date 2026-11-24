"""Scout: GitHub, explained. Every hour, the open-source repos worth knowing about, in plain English, for everyone.

For each of twelve topics it asks GitHub's search for two kinds of repo: rising ones (created in the last 45 days, most
stars first) and proven ones (well starred and pushed in the last month). For every repo it reads the README and looks
for the files that say how it runs (Docker, npm, Python, Go, Rust), then writes a card:

  - what it does, in one plain sentence, and who it is for;
  - the business gate (what it changes for a team or a company) and the technical gate (stack, licence, upkeep);
  - how hard it is to get going (easy / medium / hard) and a verdict: worth it, maybe, or not worth it, with the reason;
  - a ready command to run it locally, taken from its own README or built from its files, never made up;
  - for the owner's office only: which of his projects it could help.

A model writes the plain lines and the verdict: the shared gateway when SCOUT_LLM_KEY is set, else Google's Gemini
when GEMINI_API_KEY is set (gemini-flash-lite-latest, the full one when that is busy), else a local Ollama. Without
any, the lines come from GitHub's own words and the rules below, so the page never stops filling. Fake "free download"
repos and descriptions in a script we cannot word are left out.

Standard library only. `python3 scout.py serve` refreshes every hour and serves the page (index.html) at :8080/ and
the data at :8080/scout.json; `python3 scout.py` runs one refresh and prints it.
Optional: SCOUT_GITHUB_TOKEN (more search requests), SCOUT_LLM_URL / SCOUT_LLM_KEY / SCOUT_LLM_MODEL, GEMINI_API_KEY /
GEMINI_MODEL, OLLAMA_URL.
"""
import json, os, re, sys, threading, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

STATE = os.environ.get("STATE_DIRECTORY", "data")
OUT = os.path.join(STATE, "scout.json")
EVERY = 3600
NEW_DAYS = 45       # rising: created within this many days
ACTIVE_DAYS = 30    # proven: pushed within this many days
RISING, PROVEN = 6, 4
REDO_DAYS = 7       # a card is read and worded again after this long
MODEL_CARDS = 60    # cards worded by the model per refresh, at most (about 12 calls)
UA = "scout"        # a plain name: nothing about the owner leaves the server

# The twelve topics: id, colour, name, Arabic name (for the office), lane (business / technical / both), a verb, one
# line about it, the GitHub search for rising repos, and the one for proven ones.
TOPICS = [
    ("ai", "#C9A24A", "AI & agents", "الذكاء الاصطناعي", "technical", "Put AI to work",
     "Models, agents and the tools around them.", "topic:llm", "topic:ai-agents"),
    ("devtools", "#3F6E8C", "Developer tools", "أدوات المطورين", "technical", "Build faster",
     "Editors, CLIs, testing and everything that speeds up making software.", "topic:developer-tools", "topic:cli"),
    ("web", "#2E6F8E", "Web & apps", "تطبيقات الويب", "technical", "Ship the product",
     "Frameworks, UI kits and starters for web and mobile apps.", "topic:nextjs", "topic:react"),
    ("data", "#8C3B2E", "Data & analytics", "البيانات والتحليل", "technical", "Know your numbers",
     "Databases, dashboards and analysis.", "topic:data-visualization", "topic:database"),
    ("ops", "#4A4F57", "Self-hosting & DevOps", "الاستضافة والتشغيل", "technical", "Run it yourself",
     "Servers, deployment, monitoring and backups you control.", "topic:self-hosted", "topic:devops"),
    ("security", "#6E2F3A", "Security & privacy", "الأمان والخصوصية", "technical", "Stay safe",
     "Protecting apps, servers, accounts and data.", "topic:security", "topic:privacy"),
    ("creative", "#6B4E8C", "3D, games & media", "ثلاثي الأبعاد والوسائط", "technical", "Make it move",
     "3D, game engines, images, video and audio.", "topic:threejs", "topic:game-engine"),
    ("biz", "#2F6B4F", "Business apps", "تطبيقات الأعمال", "business", "Run the company",
     "CRM, ERP, invoices, accounting, HR: the systems a company runs on.", "topic:crm", "topic:erp"),
    ("auto", "#B86A2E", "Automation & no-code", "الأتمتة بلا كود", "business", "Automate the busywork",
     "Workflows, bots and tools that join systems together without much code.", "topic:automation", "topic:no-code"),
    ("productivity", "#7A6A2E", "Productivity & docs", "الإنتاجية والمستندات", "business", "Work smoother",
     "Notes, documents, knowledge bases and team tools.", "topic:productivity", "topic:knowledge-base"),
    ("language", "#2F5B6B", "Arabic & language", "العربية واللغة", "both", "Speak the language",
     "Arabic, translation, speech and text tools.", "topic:arabic", "topic:nlp"),
    ("learn", "#5A3A22", "Learning & guides", "التعلم والمراجع", "both", "Learn the ground",
     "Curated lists, courses and guides to read before you build.", "topic:awesome-list", "topic:tutorial"),
]

# The owner's projects (shown in his office only), what each would gain, and the words that tie a repo to it.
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

PERMISSIVE = {"mit", "apache-2.0", "bsd-2-clause", "bsd-3-clause", "isc", "0bsd", "unlicense", "mpl-2.0", "cc0-1.0", "zlib"}
COPYLEFT = {"gpl-2.0", "gpl-3.0", "agpl-3.0", "lgpl-2.1", "lgpl-3.0", "sspl-1.0"}
NOT_CODE = {None, "", "Jupyter Notebook", "TeX", "Markdown"}

# Fake "free download / cracked" repos that game GitHub's stars; and description words that mean the same.
LURE = re.compile(r"\b(crack(ed)?|keygen|activat(or|ion key)|license key|serial key|full version|free download|premium unlocked|"
                  r"cheats?|aimbot|spoofer|executor|injector|loader|mod menu|unlocker|bypass)\b|windows 10/11", re.I)
LURE_NAME = re.compile(r"-(win|windows|pc|mac|macos|free|download|full)$", re.I)
# paid software named in a repo that its maker does not own
BRANDS = ("microsoft", "adobe", "autodesk", "tableau", "qlik", "power-bi", "photoshop", "visio", "fl-studio", "ableton",
          "solidworks", "coreldraw", "camtasia", "matlab", "davinci", "office-365", "windows-11")

# The files that say how a repo runs, looked for at its root.
RUN_FILES = ["docker-compose.yml", "compose.yaml", "docker-compose.yaml", "compose.yml", "Dockerfile", "package.json",
             "pyproject.toml", "requirements.txt", "go.mod", "Cargo.toml", "Makefile"]

lock = threading.Lock()


def now():
    return datetime.now(timezone.utc)


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def when(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def read():
    try:
        with open(OUT, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def write(doc):
    os.makedirs(os.path.dirname(OUT) or ".", exist_ok=True)
    tmp = OUT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False)
    os.replace(tmp, OUT)


def fetch(url, headers=None, data=None, timeout=20, method=None):
    req = urllib.request.Request(url, data=data, method=method, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def get_json(url, headers=None, data=None, timeout=20):
    return json.loads(fetch(url, headers, data, timeout))


def search(q):
    url = "https://api.github.com/search/repositories?" + urllib.parse.urlencode({"q": q, "sort": "stars", "order": "desc", "per_page": 20})
    h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    tok = os.environ.get("SCOUT_GITHUB_TOKEN")
    if tok:
        h["Authorization"] = "Bearer " + tok
    return get_json(url, h).get("items", [])


# ---------- words and rules ----------

def clean(text, n):
    text = re.sub(r"[\U0001F000-\U0001FFFF☀-➿️]", "", text or "")  # emoji
    text = re.sub(r"\s+", " ", re.sub(r"[`*_#>\[\]]", "", text)).strip(" -–—:|")
    if len(text) > n:
        text = text[:n].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return text


def latin(text):
    """Mostly in a script the page can show (English; Arabic for the Arabic topic)."""
    letters = [c for c in text if c.isalpha()]
    ok = [c for c in letters if c.isascii() or "؀" <= c <= "ۿ"]
    return bool(letters) and len(ok) >= 0.7 * len(letters)


def lure(repo):
    d = repo.get("description") or ""
    no_code = not repo.get("language") and not repo.get("license")
    name, owner = (repo.get("name") or "").lower(), ((repo.get("owner") or {}).get("login") or "").lower()
    brand = any(b in name and b.split("-")[0] not in owner for b in BRANDS)
    return bool(LURE.search(d) or LURE_NAME.search(name) or brand or (no_code and repo.get("size", 0) < 50))


def projects_for(repo):
    words = " ".join([repo.get("description") or "", repo.get("name") or "", " ".join(repo.get("topics") or [])]).lower()
    score = {p: sum(1 for w in kw if re.search(r"(^|[^a-z])" + re.escape(w) + r"($|[^a-z])", words)) for p, (_, kw) in PROJECTS.items()}
    return [p for p, s in sorted(score.items(), key=lambda x: -x[1]) if s > 0][:2]


def licence(repo):
    lic = ((repo.get("license") or {}).get("spdx_id") or "").lower()
    if lic in PERMISSIVE:
        return lic.upper(), "open"
    if lic in COPYLEFT:
        return lic.upper(), "copyleft"
    if lic == "noassertion":  # a licence GitHub cannot name: usually custom or dual
        return "Custom licence", "other"
    if not lic:
        return "No licence", "none"
    return lic.upper(), "other"


def days_since(s):
    return (now() - when(s)).days if s else 9999


def technical(repo, files):
    lang = repo.get("language") or "Mixed"
    name, kind = licence(repo)
    use = {"open": "free to use and change", "copyleft": "copyleft: share your changes if you ship it",
           "none": "no licence yet, so read it but don't copy it", "other": "check its licence before use"}[kind]
    pushed = days_since(repo.get("pushed_at"))
    life = "updated this week" if pushed < 7 else f"updated {pushed} days ago" if pushed < 60 else "quiet for months"
    how = "runs with Docker" if any("compose" in f or f == "Dockerfile" for f in files) else ""
    return "; ".join(x for x in [lang, use, life, how] if x) + "."


def effort(repo, files):
    if any("compose" in f for f in files):
        return "easy"
    if files & {"Dockerfile", "package.json", "pyproject.toml", "requirements.txt", "go.mod", "Cargo.toml"}:
        return "medium"
    return "hard" if repo.get("language") not in NOT_CODE else "easy"


def verdict(repo, files):
    """A rule-based verdict, used when no model answers: (verdict, reason)."""
    stars, pushed = repo["stargazers_count"], days_since(repo.get("pushed_at"))
    _, kind = licence(repo)
    if repo.get("archived") or pushed > 365:
        return "not", "No longer maintained, so you would be on your own."
    if kind == "none" and repo.get("language") not in NOT_CODE:
        return "maybe", "No licence yet, so you can try it but not build on it."
    if stars >= 2000 and pushed < 30 and kind in ("open", "copyleft"):
        return "worth", "Widely used, actively maintained and free to use."
    if days_since(repo.get("created_at")) < 60:
        return "maybe", "Promising but young; try it on the side before you depend on it."
    return "maybe", "Solid, but check it fits your stack before you commit."


# ---------- reading a repo: README and run files (raw.githubusercontent.com, outside the API's rate limit) ----------

def raw(full, path, timeout=10):
    return f"https://raw.githubusercontent.com/{full}/HEAD/{urllib.parse.quote(path)}"


def has(full, path):
    try:
        fetch(raw(full, path), method="HEAD", timeout=8)
        return True
    except Exception:
        return False


def readme(full):
    for name in ("README.md", "readme.md", "Readme.md", "README.rst", "README"):
        try:
            return fetch(raw(full, name), timeout=10)[:60000].decode("utf-8", "replace")
        except Exception:
            continue
    return ""


def package_scripts(full):
    try:
        pkg = json.loads(fetch(raw(full, "package.json"), timeout=10))
        return pkg.get("scripts") or {}, pkg.get("packageManager") or ""
    except Exception:
        return {}, ""


def run_from_files(repo, files):
    """A command built from the files at the repo's root: (lines, note)."""
    full, name = repo["full_name"], repo["name"]
    head = [f"git clone https://github.com/{full}.git", f"cd {name}"]
    compose = next((f for f in RUN_FILES if "compose" in f and f in files), None)
    if compose:
        return head + ["docker compose up -d" if compose in ("compose.yaml", "compose.yml", "docker-compose.yml") else f"docker compose -f {compose} up -d"], \
            "Starts it with Docker Compose. Check the README for the address it serves."
    if "package.json" in files:
        scripts, pm = package_scripts(full)
        tool = "pnpm" if pm.startswith("pnpm") else "yarn" if pm.startswith("yarn") else "bun" if pm.startswith("bun") else "npm"
        go = "dev" if "dev" in scripts else "start" if "start" in scripts else None
        run = f"{tool} run {go}" if go else "# see package.json for how to start it"
        return head + [f"{tool} install", run], "Needs Node.js."
    if "pyproject.toml" in files or "requirements.txt" in files:
        inst = "pip install -r requirements.txt" if "requirements.txt" in files else "pip install -e ."
        return head + ["python3 -m venv .venv && . .venv/bin/activate", inst], "Needs Python 3. The README says what to run next."
    if "go.mod" in files:
        return head + ["go run ."], "Needs Go."
    if "Cargo.toml" in files:
        return head + ["cargo run --release"], "Needs Rust."
    if "Dockerfile" in files:
        return head + [f"docker build -t {name.lower()} .", f"docker run --rm -it {name.lower()}"], "Builds and runs its Docker image."
    if repo.get("language") in NOT_CODE:
        return [], "A list or guide: read it on GitHub, nothing to install."
    return head, "No standard setup file at its root; follow the README."


SELF_CONTAINED = ("git clone", "docker run", "docker pull", "npx ", "bunx ", "pnpm dlx", "pip install", "pipx", "uv tool", "uvx",
                  "brew ", "curl ", "wget ", "npm install -g", "npm i -g", "go install", "cargo install", "helm ")


def run_lines(repo, files, picked):
    """The commands on the card: the README's own (picked by the model from what it really says), with a clone first
    when they assume the code is already there; else the ones built from its files."""
    if picked:
        # "cd" only into the repo or a folder a clone above it made, never into an example folder from the README
        dirs = {repo["name"]} | {c.split()[-1].removesuffix(".git").rsplit("/", 1)[-1] for c in picked if c.startswith("git clone")}
        picked = [c for c in picked if not c.startswith("cd ") or c[3:].strip().split()[0].rstrip("/") in dirs or "&&" in c]
    if picked:
        head = [] if picked[0].startswith(SELF_CONTAINED) else [f"git clone https://github.com/{repo['full_name']}.git", f"cd {repo['name']}"]
        return head + picked, "From its README."
    return run_from_files(repo, files)


def look(repo):
    """README excerpt and the run files present, for one repo."""
    full = repo["full_name"]
    with ThreadPoolExecutor(6) as ex:
        found = list(ex.map(lambda f: f if has(full, f) else None, RUN_FILES))
    return readme(full), {f for f in found if f}


# checks, logins, placeholders, secrets, calls to a running local server, and lines cut in the middle of a pipe
CHECK = re.compile(r"(--version\b|\bversion$|\blogin\b|\bauth\b|<[^>]+>|your[-_]|YOUR_|authorization:|bearer |\$token|api[_-]?key|"
                   r"127\.0\.0\.1|localhost:|/etc/|[|>&\\]\s*$)", re.I)
# a script from the internet piped straight into a shell: shown, with a warning to read it first
PIPED = re.compile(r"\|\s*(sudo\s+)?(ba|z)?sh\b|\|\s*iex\b", re.I)


def usable(line):
    return not CHECK.search(line)


def readme_commands(text):
    """Shell lines from the README's code blocks, in order: the model may only pick from these."""
    lines = []
    for block in re.findall(r"```[ \t]*(?:bash|sh|shell|console|zsh|cmd|powershell)?[^\n]*\n(.*?)```", text, re.S):
        for ln in block.splitlines():
            ln = ln.strip().lstrip("$> ").strip()
            if 3 < len(ln) < 160 and not ln.startswith("#") and not ln.endswith(("\\", "^", "`")) and not CHECK.search(ln) and re.match(r"(git|docker|npm|npx|pnpm|yarn|bun|pip|pipx|uv|uvx|python|python3|go|cargo|brew|curl|wget|make|deno|helm|kubectl|composer|php|dotnet|java|mvn|gradle|cd)\b", ln):
                lines.append(ln)
    return list(dict.fromkeys(lines))[:40]


# ---------- the model ----------

def llm_endpoint():
    """("openai", url, key, model) | ("gemini", None, key, model) | ("ollama", url, None, model) | None."""
    key = os.environ.get("SCOUT_LLM_KEY", "")
    if key:  # the gateway only counts with its key: without one it would just refuse
        url = os.environ.get("SCOUT_LLM_URL") or "http://127.0.0.1:8087/v1"
        return ("openai", url.rstrip("/"), key, os.environ.get("SCOUT_LLM_MODEL", "gpt-oss-120b"))
    if os.environ.get("GEMINI_API_KEY"):
        return ("gemini", None, os.environ["GEMINI_API_KEY"], os.environ.get("GEMINI_MODEL", "gemini-flash-lite-latest"))
    base = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
    try:
        models = [m["name"] for m in get_json(base + "/api/tags", timeout=3).get("models", [])]
    except Exception:
        return None
    want = os.environ.get("OLLAMA_MODEL")
    model = want if want in models else next((m for m in models if "embed" not in m), None)
    return ("ollama", base, None, model) if model else None


def gemini(key, model, prompt):
    """Gemini's own API: the key in a header (never the URL, which servers log). The lite model is quick and plenty;
    the full one is tried when it is busy, over quota or slow."""
    body = json.dumps({"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                       "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}).encode()
    last = None
    for m in dict.fromkeys([model, "gemini-flash-lite-latest", "gemini-flash-latest"]):
        try:
            out = get_json(f"https://generativelanguage.googleapis.com/v1beta/models/{urllib.parse.quote(m)}:generateContent",
                           {"Content-Type": "application/json", "x-goog-api-key": key}, body, 60)
            return "".join(p.get("text", "") for p in out["candidates"][0]["content"]["parts"])
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 503):  # anything but busy or over the free quota is ours to fix
                raise
            last = e
        except TimeoutError as e:
            last = e
    raise last


def ask(ep, prompt):
    kind, url, key, model = ep
    msgs = [{"role": "user", "content": prompt}]
    if kind == "gemini":
        return gemini(key, model, prompt)
    if kind == "ollama":
        return get_json(url + "/api/chat", {"Content-Type": "application/json"},
                        json.dumps({"model": model, "messages": msgs, "stream": False, "format": "json", "options": {"temperature": 0.2}}).encode(), 180)["message"]["content"]
    h = {"Content-Type": "application/json", **({"Authorization": "Bearer " + key} if key else {})}
    return get_json(url + "/chat/completions", h, json.dumps({"model": model, "messages": msgs, "temperature": 0.2,
                                                               "response_format": {"type": "json_object"}}).encode(), 120)["choices"][0]["message"]["content"]


PROMPT = """You explain GitHub repositories to busy people who are not experts. For each repo below, judge it as an
outside reviewer would for a small team or company thinking of using it. Plain, short English: no hype, no emoji,
no marketing words, at most 22 words per line.

Return only JSON: {{"items": [{{
  "id": "<repo id as given>",
  "what": "what it does, in one plain sentence",
  "who": "who it is for (a role or kind of team), a few words",
  "business": "what it changes for a team or company: time, money, risk or customers",
  "technical": "how it is built and what running it takes: stack, hosting, upkeep, maturity",
  "effort": "easy | medium | hard (to get running and keep running)",
  "verdict": "worth | maybe | not",
  "reason": "why that verdict, one line: e.g. a proven tool with a clear win, or onboarding headache for a small gain",
  "run": ["only commands copied exactly from the repo's own commands list below, in order, to try it locally; [] if none fit"],
  "ours": "which ONE of these projects it could help and how, in a few words, or empty: {projects}"
}}]}}

Judge durability (activity, age, licence, stars) and usability (setup, docs, fit). "worth" only when the benefit is
clear and the cost to adopt is low; "not" when it is abandoned, risky, or the headache outweighs the gain.

Repos:
{repos}"""


def cap(s):
    s = (s or "").strip()
    return s[:1].upper() + s[1:] + ("" if not s or s[-1] in ".!?…" else ".")


def ours(text):
    """"Project: how", for one of the owner's projects the model named, or ""."""
    text = clean(re.sub(r"\([^)]*\)", "", text or ""), 140)
    name = next((p for p in PROJECTS if text.lower().startswith(p.lower())), None)
    if not name:
        return ""
    rest = text[len(name):].strip(" :,-–—.")
    return f"{name}: {rest}" if rest else name


def word(ep, batch):
    """{full_name: {...}} from the model for a few repos, or {} if it fails."""
    projects = "; ".join(f"{p} ({g})" for p, (g, _) in PROJECTS.items())
    parts = []
    for r, text, files, cmds in batch:
        name, _ = licence(r)
        parts.append(json.dumps({
            "id": r["full_name"], "about": clean(r.get("description"), 300), "topics": (r.get("topics") or [])[:10],
            "stars": r["stargazers_count"], "language": r.get("language"), "licence": name,
            "created": (r.get("created_at") or "")[:10], "last_push": (r.get("pushed_at") or "")[:10],
            "open_issues": r.get("open_issues_count"), "archived": r.get("archived"), "root_files": sorted(files),
            "commands": cmds, "readme": clean(re.sub(r"<[^>]+>", " ", text), 2500)}, ensure_ascii=False))
    try:
        text = ask(ep, PROMPT.format(projects=projects, repos="\n".join(parts)))
        items = json.loads(text[text.find("{"):text.rfind("}") + 1]).get("items", [])
    except Exception as e:
        print(f"scout: model skipped a batch ({type(e).__name__})", flush=True)
        return {}
    out = {}
    for i in items:
        if not isinstance(i, dict) or not i.get("id") or not i.get("what"):
            continue
        allowed = next((c for r, _, _, c in batch if r["full_name"] == i["id"]), [])
        out[i["id"]] = {
            "what": cap(clean(i.get("what"), 160)), "who": clean(i.get("who"), 90),
            "business": cap(clean(i.get("business"), 170)), "technical": cap(clean(i.get("technical"), 170)),
            "effort": i.get("effort") if i.get("effort") in ("easy", "medium", "hard") else None,
            "verdict": i.get("verdict") if i.get("verdict") in ("worth", "maybe", "not") else None,
            "reason": cap(clean(i.get("reason"), 160)),
            # a command is kept only if the README really has it
            "run": [c for c in (i.get("run") or []) if isinstance(c, str) and c.strip() in allowed][:5],
            "ours": ours(i.get("ours")),
        }
    return out


# ---------- one refresh ----------

def gather(errors):
    """[(topic, kind, repo)] for every topic: rising first, then proven, no repo twice."""
    t = now()
    since, active = (t - timedelta(days=NEW_DAYS)).strftime("%Y-%m-%d"), (t - timedelta(days=ACTIVE_DAYS)).strftime("%Y-%m-%d")
    taken, out = set(), []
    for tp in TOPICS:
        tid, q1, q2 = tp[0], tp[7], tp[8]
        for kind, qs, n in (("rising", [f"{q} created:>{since} stars:>15" for q in (q1, q2)], RISING),
                            ("proven", [f"{q1} stars:>1500 pushed:>{active}"], PROVEN)):
            found = []
            for q in qs:
                try:
                    found += search(q + " archived:false fork:false")
                except Exception as e:
                    errors.append(str(e))
                    print(f"scout: search failed: {q} ({e})", flush=True)
                time.sleep(7)  # GitHub allows 10 searches a minute without a token
            kept = 0
            for r in sorted({r["full_name"]: r for r in found}.values(), key=lambda r: -r["stargazers_count"]):
                if kept >= n:
                    break
                if r["full_name"] in taken or not r.get("description") or lure(r) or not latin(r["description"]):
                    continue
                taken.add(r["full_name"])
                out.append((tid, kind, r))
                kept += 1
    return out


def refresh():
    old = read()
    seen, cards, stars = old.get("seen", {}), old.get("cards", {}), old.get("stars", {})
    t, errors = now(), []
    found = gather(errors)
    if not found:
        old.update(ok=False, tried=iso(t))
        write(old)
        return old
    # read again the repos not read lately, and the ones still waiting for the model's words (a few each hour)
    ep = llm_endpoint()
    due = [r for _, _, r in found if days_since(cards.get(r["full_name"], {}).get("read")) >= REDO_DAYS]
    waiting = [r for _, _, r in found if ep and r not in due and not cards[r["full_name"]].get("model")]
    todo = due + waiting[:max(0, MODEL_CARDS - len(due))]
    looked = {}
    with ThreadPoolExecutor(4) as ex:
        for r, got in zip(todo, ex.map(look, todo)):
            looked[r["full_name"]] = got
    batch = [(r, *looked[r["full_name"]], readme_commands(looked[r["full_name"]][0])) for r in todo][:MODEL_CARDS]
    words = {}
    for i in range(0, len(batch), 5) if ep else ():
        words.update(word(ep, batch[i:i + 5]))
        time.sleep(4)  # inside the free tier's requests per minute
    for r in todo:
        full = r["full_name"]
        text, files = looked[full]
        before = cards.get(full, {})
        w = words.get(full) or (before if before.get("model") else {})  # a failed batch keeps the last good words
        v, why = verdict(r, files)
        lines, note = run_lines(r, files, w.get("run") if words.get(full) else None)
        cards[full] = {
            "read": iso(t), "files": sorted(files), "model": bool(w),
            "what": w.get("what") or clean(r.get("description"), 160),
            "who": w.get("who") or "",
            "business": w.get("business") or "",
            "technical": w.get("technical") or technical(r, files),
            "effort": w.get("effort") or effort(r, files),
            "verdict": w.get("verdict") or v, "reason": w.get("reason") or why,
            "run": lines if words.get(full) or not before.get("run") else before["run"],
            "run_note": note if words.get(full) or not before.get("run") else before.get("run_note", ""),
            "ours": w.get("ours") or "",
        }
    # stars over time, for "+N this week"
    day = t.strftime("%Y-%m-%d")
    for _, _, r in found:
        hist = stars.setdefault(r["full_name"], {})
        hist[day] = r["stargazers_count"]
        for d in sorted(hist)[:-15]:
            del hist[d]
    out = []
    for tp in TOPICS:
        tid, color, label, ar, lane, verb, blurb = tp[:7]
        items = []
        for ttid, kind, r in found:
            if ttid != tid:
                continue
            c, full = cards[r["full_name"]], r["full_name"]
            seen.setdefault(full, iso(t))
            hist = stars.get(full, {})
            week = (t - timedelta(days=7)).strftime("%Y-%m-%d")
            base = next((hist[d] for d in sorted(hist) if d >= week), None)
            name, lic_kind = licence(r)
            items.append({
                "name": full, "url": r["html_url"], "kind": kind, "stars": r["stargazers_count"],
                "week": r["stargazers_count"] - base if base is not None and len(hist) > 1 else None,
                "lang": r.get("language"), "licence": name, "licence_kind": lic_kind,
                "created": (r.get("created_at") or "")[:10], "pushed": (r.get("pushed_at") or "")[:10],
                "homepage": r.get("homepage") or "", "since": seen[full],
                "projects": projects_for(r),
                **{k: c[k] for k in ("what", "who", "business", "technical", "effort", "verdict", "reason", "run", "run_note", "ours")},
            })
        out.append({"id": tid, "color": color, "label": label, "ar": ar, "lane": lane, "verb": verb, "blurb": blurb, "items": items})
    keep = {r["full_name"] for _, _, r in found}
    doc = {"v": 2, "at": iso(t), "ok": not errors, "next": iso(t + timedelta(seconds=EVERY)), "model": bool(words) or old.get("model", False),
           "topics": out,
           "seen": {k: v for k, v in seen.items() if k in keep or v > iso(t - timedelta(days=30))},
           # cards kept a while, so a repo that drops off and comes back is not read and worded again at once
           "cards": {k: v for k, v in cards.items() if k in keep or days_since(v.get("read")) < REDO_DAYS},
           "stars": {k: v for k, v in stars.items() if k in keep}}
    write(doc)
    return doc


def public(doc=None):
    """The page's data: topics and cards, with "new" for repos first seen in the last day."""
    doc = doc or read()
    if doc.get("v") != 2 or not doc.get("topics"):
        return {"at": None, "topics": [], "next": doc.get("next")}
    day = iso(now() - timedelta(days=1))
    return {"at": doc["at"], "next": doc.get("next"), "ok": doc.get("ok", True),
            "topics": [{**tp, "items": [card_out(c, day) for c in tp["items"]]} for tp in doc["topics"]]}


def card_out(c, day):
    """A card as served: "new" for the last day, unusable command lines dropped (also from cards read before a rule
    was added), and a flag when a line pipes a script from the internet into a shell."""
    run = [ln for ln in c.get("run") or [] if usable(ln)]
    return {**c, "run": run, "piped": any(PIPED.search(ln) for ln in run), "new": c["since"] > day}


def refresh_forever():
    # A shelf saved by an older version, or without a model now that one is set: refresh at once.
    first = read()
    redo = first.get("v") != 2 or bool(first.get("topics") and not first.get("model") and (os.environ.get("SCOUT_LLM_KEY") or os.environ.get("GEMINI_API_KEY")))
    while True:
        doc = read()
        last = max(filter(None, [doc.get("at"), doc.get("tried")]), default=None)
        wait = EVERY - (now() - when(last)).total_seconds() if last else 0
        if redo:
            wait, redo = 0, False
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
        if path in ("/", "/index.html"):  # the page, at scout.nassirmajed.sa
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
            body = {"ok": True, "v": d.get("v"), "at": d.get("at"), "tried": d.get("tried"), "topics": len(d.get("topics") or []),
                    "worded": sum(1 for c in (d.get("cards") or {}).values() if c.get("model"))}
        else:
            return self.send_error(404)
        data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")  # open data: anyone may build on it
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__" and sys.argv[1:] == ["serve"]:
    threading.Thread(target=refresh_forever, daemon=True, name="refresh").start()
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "8080"))), Handler).serve_forever()
elif __name__ == "__main__":  # one refresh by hand: python3 scout.py
    d = refresh()
    for tp in d.get("topics", []):
        print(f"\n## {tp['label']} ({tp['lane']})")
        for c in tp["items"]:
            print(f"- [{c['kind']}] {c['name']} ★{c['stars']} · {c['verdict']} ({c['effort']}): {c['what']}\n"
                  f"  reason: {c['reason']}\n  run: {' && '.join(c['run'])}")
