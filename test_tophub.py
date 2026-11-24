"""The tophub's rules and its catalog, without the network: python3 test_tophub.py"""
import os, tempfile

os.environ["STATE_DIRECTORY"] = tempfile.mkdtemp()
import tophub


def repo(name="tool", owner="someone", desc="A small tool", lang="Python", lic="MIT", topics=(), size=500, **kw):
    return {"name": name, "full_name": f"{owner}/{name}", "html_url": f"https://github.com/{owner}/{name}", "owner": {"login": owner},
            "description": desc, "language": lang, "license": {"spdx_id": lic} if lic else None, "topics": list(topics), "size": size,
            "created_at": "2026-11-01T00:00:00Z", "pushed_at": tophub.iso(tophub.now()), "stargazers_count": 100, **kw}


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

# cleaning
assert tophub.clean("**Fast** `tool` 🚀 for you", 100) == "Fast tool for you"
assert tophub.clean("word " * 50, 20).endswith("…")
print("ok")
