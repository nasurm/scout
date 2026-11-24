"""The scout's rules and its catalog, without the network: python3 test_scout.py"""
import os, tempfile

os.environ["STATE_DIRECTORY"] = tempfile.mkdtemp()
import scout


def repo(name="tool", owner="someone", desc="A small tool", lang="Python", lic="MIT", topics=(), size=500, **kw):
    return {"name": name, "full_name": f"{owner}/{name}", "html_url": f"https://github.com/{owner}/{name}", "owner": {"login": owner},
            "description": desc, "language": lang, "license": {"spdx_id": lic} if lic else None, "topics": list(topics), "size": size,
            "created_at": "2026-11-01T00:00:00Z", "pushed_at": scout.iso(scout.now()), "stargazers_count": 100, **kw}


# lures: paid software "for free", and brand names in a stranger's repo
assert scout.lure(repo("microsoft-visio-orveven", desc="Diagramming tools"))
assert scout.lure(repo("tableau-desktop-win", desc="Tableau for Windows 10/11", lang=None, lic=None))
assert scout.lure(repo("thing", desc="Get the full version, free download"))
assert not scout.lure(repo("vscode", owner="microsoft", desc="Editor"))
assert not scout.lure(repo("agent", desc="A coding agent"))

# descriptions the page can show
assert scout.latin("Hello world") and scout.latin("واجهة عربية")
assert not scout.latin("词光 词汇 学习")

# the owner's projects, for the office
assert scout.projects_for("Self-hosted options trading terminal with backtest trading")[0] == "Preddy"
assert scout.projects_for("Nothing in common") == []
assert scout.ours("Preddy (sharper market and news reads)") == "Preddy"
assert scout.ours("WhatAuto: automate phone replies") == "WhatAuto: automate phone replies"
assert scout.ours("none of them") == ""

# licences
assert scout.licence_of("MIT") == ("MIT", "open")
assert scout.licence_of("NOASSERTION") == ("Custom licence", "other")
assert scout.licence_of("") == ("No licence", "none")
assert scout.licence_of("apache-2.0") == ("APACHE-2.0", "open")

# rows from both sources
gh = scout.gh_row(repo(stargazers_count=5000), "ai", "proven")
assert gh["id"] == "gh:someone/tool" and gh["licence_kind"] == "open" and gh["source"] == "github"
hf = scout.hf_row({"id": "org/model-GGUF", "likes": 900, "downloads": 12000, "pipeline_tag": "text-to-image", "tags": ["license:apache-2.0"],
                   "createdAt": scout.iso(scout.now()), "siblings": [{"rfilename": "model-Q4.gguf"}]}, "model")
assert hf["id"] == "hf:org/model-GGUF" and hf["topic"] == "creative" and hf["kind"] == "rising" and "gguf" in hf["tags"].split()
ds = scout.hf_row({"id": "org/data", "likes": 5, "tags": [], "createdAt": "2025-01-01T00:00:00Z"}, "dataset")
assert ds["topic"] == "data" and ds["url"] == "https://huggingface.co/datasets/org/data" and ds["kind"] == "proven"

# verdicts: "worth it" only ever from a full review; abandoned is "not"
assert scout.verdict_rule(gh)[0] == "maybe"
assert scout.verdict_rule({**gh, "pushed": "2024-01-01"})[0] == "not"
assert scout.too_big({"params": 7.6e11}, {"verdict": "worth"})["verdict"] == "maybe"
assert scout.too_big({"params": 8e9}, {"verdict": "worth"}) == {}

# commands: only real lines from the README's code blocks; no checks, logins, placeholders or half lines
text = ("```bash\n$ git clone https://github.com/a/b.git\ncd b && cp -r x y \\\n  more\ndocker --version\n"
        "npm login --registry=x\nnpm install\nnpm run dev\nexport KEY=<your-key>\ncurl -H 'Authorization: Bearer $token' http://127.0.0.1:9/x\n```")
assert scout.readme_commands(text) == ["git clone https://github.com/a/b.git", "npm install", "npm run dev"], scout.readme_commands(text)
it = {"name": "a/b", "source": "github", "sort": "repo", "lang": "Go", "tags": ""}
lines, note = scout.run_lines(it, set(), ["npm install", "cd my-app", "npm run dev"])
assert lines == ["git clone https://github.com/a/b.git", "cd b", "npm install", "npm run dev"] and note == "From its README."
assert scout.run_lines(it, set(), ["pip install b"])[0] == ["pip install b"]
assert scout.run_from_files(it, {"compose.yaml", "Dockerfile"})[0][-1] == "docker compose up -d"
assert scout.run_from_files({**it, "lang": None}, set())[0] == []
# Hugging Face: Ollama for GGUF, hf download otherwise, the Space's app, the dataset's files
assert scout.run_from_files({"name": "org/m-GGUF", "source": "huggingface", "sort": "model", "tags": "gguf"}, set())[0] == ["ollama run hf.co/org/m-GGUF"]
assert scout.run_from_files({"name": "org/m", "source": "huggingface", "sort": "model", "tags": ""}, set())[0][-1].startswith("hf download org/m")
assert scout.run_from_files({"name": "org/s", "source": "huggingface", "sort": "space", "tags": ""}, set())[0][0] == "git clone https://huggingface.co/spaces/org/s"
assert "--repo-type dataset" in scout.run_from_files({"name": "org/d", "source": "huggingface", "sort": "dataset", "tags": ""}, set())[0][-1]
assert scout.PIPED.search("curl -fsSL https://x/install.sh | sh") and not scout.usable("curl x | sudo tee /etc/a >")

# the catalog: it only grows, search finds by words, cards keep their review
scout.start_lookup = lambda q, addr: None  # no network in tests
scout.setup()
with scout.lock:
    assert scout.upsert(gh, scout.iso(scout.now())) is True
    assert scout.upsert({**gh, "stars": 5100}, scout.iso(scout.now())) is False  # a project seen again is refreshed, not added
    scout.upsert(hf, scout.iso(scout.now()))
    scout.db().commit()
assert scout.overview()["total"] == 2 and scout.overview()["huggingface"] == 1
assert scout.feed({"q": "small tool"}, "test")["items"][0]["id"] == "gh:someone/tool"
assert scout.feed({"source": "huggingface"})["total"] == 1
assert scout.feed({"topic": "ai"})["items"][0]["stars"] == 5100
assert scout.item("hf:org/model-GGUF")["run"] == []  # not read yet: no command until it is
assert scout.fts_query('C++ "quotes" -x') == '"c"* "quotes"* "x"*'

# cleaning
assert scout.clean("**Fast** `tool` 🚀 for you", 100) == "Fast tool for you"
assert scout.clean("word " * 50, 20).endswith("…")
print("ok")
