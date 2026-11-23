"""The scout's rules, without the network: python3 test_scout.py"""
import scout


def repo(name="tool", owner="someone", desc="A small tool", lang="Python", lic="MIT", topics=(), size=500, **kw):
    return {"name": name, "full_name": f"{owner}/{name}", "owner": {"login": owner}, "description": desc, "language": lang,
            "license": {"spdx_id": lic} if lic else None, "topics": list(topics), "size": size,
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
assert scout.projects_for(repo(desc="Self-hosted options trading terminal with backtest", topics=["trading"]))[0] == "Preddy"
assert scout.projects_for(repo(desc="Nothing in common")) == []
assert scout.ours("Preddy (sharper market and news reads)") == "Preddy"
assert scout.ours("WhatAuto: automate phone replies") == "WhatAuto: automate phone replies"
assert scout.ours("none of them") == ""

# licences and the rule-based verdict
assert scout.licence(repo(lic="MIT")) == ("MIT", "open")
assert scout.licence(repo(lic="NOASSERTION")) == ("Custom licence", "other")
assert scout.licence(repo(lic=None)) == ("No licence", "none")
assert scout.verdict(repo(archived=True), set())[0] == "not"
assert scout.verdict(repo(stargazers_count=5000), set())[0] == "worth"
assert scout.verdict(repo(lic=None), set())[0] == "maybe"

# commands: only real lines from the README's code blocks; no checks, logins, placeholders or half lines
text = ("```bash\n$ git clone https://github.com/a/b.git\ncd b && cp -r x y \\\n  more\ndocker --version\n"
        "npm login --registry=x\nnpm install\nnpm run dev\nexport KEY=<your-key>\n```")
assert scout.readme_commands(text) == ["git clone https://github.com/a/b.git", "npm install", "npm run dev"], scout.readme_commands(text)
# a clone first when the README's commands assume the code is there; no "cd" into an example folder
lines, note = scout.run_lines({"full_name": "a/b", "name": "b"}, set(), ["npm install", "cd my-app", "npm run dev"])
assert lines == ["git clone https://github.com/a/b.git", "cd b", "npm install", "npm run dev"] and note == "From its README."
lines, _ = scout.run_lines({"full_name": "a/b", "name": "b"}, set(), ["pip install b"])
assert lines == ["pip install b"]
# built from the files when the README gave nothing usable
lines, _ = scout.run_from_files({"full_name": "a/b", "name": "b", "language": "Go"}, {"compose.yaml", "Dockerfile"})
assert lines[-1] == "docker compose up -d"
lines, _ = scout.run_from_files({"full_name": "a/b", "name": "b", "language": None}, set())
assert lines == []

# cleaning
assert scout.clean("**Fast** `tool` 🚀 for you", 100) == "Fast tool for you"
assert scout.clean("word " * 50, 20).endswith("…")
print("ok")
