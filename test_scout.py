"""The scout's rules, without the network: python3 test_scout.py"""
import scout


def repo(name="tool", owner="someone", desc="A small tool", lang="Python", lic="MIT", topics=(), size=500):
    return {"name": name, "owner": {"login": owner}, "description": desc, "language": lang,
            "license": {"spdx_id": lic} if lic else None, "topics": list(topics), "size": size,
            "created_at": "2026-11-01T00:00:00Z"}


# lures: paid software "for free", and brand names in a stranger's repo
assert scout.lure(repo("microsoft-visio-orveven", desc="Diagramming tools"))
assert scout.lure(repo("tableau-desktop-win", desc="Tableau for Windows 10/11", lang=None, lic=None))
assert scout.lure(repo("thing", desc="Get the full version, free download"))
assert not scout.lure(repo("vscode", owner="microsoft", desc="Editor"))
assert not scout.lure(repo("agent", desc="A coding agent"))

# descriptions we can show
assert scout.latin("Hello world") and scout.latin("واجهة عربية")
assert not scout.latin("词光 词汇 学习")

# projects, business and technical lines
r = repo(desc="Self-hosted options trading terminal with backtest", topics=["trading"], lang="TypeScript")
assert scout.projects_for(r, ["Preddy"])[0] == "Preddy"
assert scout.business(r, ["Preddy"]) == "Could bring sharper market and news reads."
assert scout.technical(r).startswith("TypeScript, fits our stack; free to use in our code;")
assert "copyleft" in scout.technical(repo(lic="GPL-3.0"))
assert "no licence yet" in scout.technical(repo(lic=None))
assert scout.projects_for(repo(desc="Nothing in common"), ["Kalemat"]) == ["Kalemat"]

# cleaning
assert scout.clean("**Fast** `tool` 🚀 for you", 100) == "Fast tool for you"
assert scout.clean("word " * 50, 20).endswith("…")
print("ok")
