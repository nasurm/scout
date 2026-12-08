"""Tested by Nextfit: models and datasets that were downloaded and run, not only read about.

tested/*.jsonl holds what the checks measured (checks/, one JSON a line, newest last), tested/notes.json what was then
confirmed by hand: {id: {"state": ok | partly | failed, "en": ..., "ar": ...}}. A note's words win over the automatic
ones, and its "answers": {question: true | false} over the automatic marking. When a thing was run twice the later line
counts. "Tested" means it ran in our setup that day; it says nothing about safety."""
import html, json, os

DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tested")
PAGE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tested.html")
RAW = "https://github.com/nasurm/scout/blob/main/tested/"
COLOUR = {"ok": "#3FCF8E", "partly": "#F2B544", "failed": "#F26D6D"}
BADGE = {"ok": "works", "partly": "works, with a catch", "failed": "did not run"}


def words(r):
    """(state, English line, Arabic line) from the measurements alone."""
    if r["sort"] == "dataset":
        if not r.get("opens"):
            return "failed", "Did not open the usual way in our test.", "لم تفتح بالطريقة المعتادة في اختبارنا."
        rows = sum(s["rows"] for s in r["splits"].values())
        dup = sum(s["duplicates"] for s in r["splits"].values())
        cut = any(s["cut"] for s in r["splits"].values())
        n = f"{rows:,}"
        blank = 100 * sum(s["empty"] for s in r["splits"].values()) / max(1, sum(s["cells"] for s in r["splits"].values()))
        en = (f"Opens. We read the first {n} rows: " if cut else f"Opens. {n} rows: ") + (f"{dup:,} repeated" if dup else "none repeated")
        ar = (f"تفتح. قرأنا أول {n} صف: " if cut else f"تفتح. {n} صف: ") + (f"{dup:,} مكرر" if dup else "بلا تكرار")
        if blank >= 1:
            en, ar = en + f", {blank:.0f}% of cells empty", ar + f"، و{blank:.0f}% من الخانات فارغة"
        return "ok", en + ".", ar + "."
    if not r.get("runs"):
        return "failed", "Did not run in our test.", "لم يعمل في اختبارنا."
    en = f"Runs on a free GPU at {r['tokens_per_s']:.0f} tokens a second, in {r['gpu_gb']:.1f} GB of its memory."
    ar = f"يعمل على معالج رسومي مجاني بسرعة {r['tokens_per_s']:.0f} توكن في الثانية، ويحتاج {r['gpu_gb']:.1f} جيجابايت من ذاكرته."
    if r.get("own_code"):
        en, ar = en + " Only with the model's own code switched on.", ar + " بشرط تشغيل الكود الخاص بالنموذج."
    return "ok", en, ar


def load(folder=DIR):
    out = {}
    try:
        with open(os.path.join(folder, "notes.json"), encoding="utf-8") as f:
            notes = json.load(f)
        files = sorted(f for f in os.listdir(folder) if f.endswith(".jsonl"))
    except OSError:
        return out
    for name in files:
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            for n, line in enumerate(f, 1):
                if not line.strip():
                    continue
                r = json.loads(line)
                state, en, ar = words(r)
                note = notes.get(r["id"], {})
                t = {"state": note.get("state", state), "en": note.get("en", en), "ar": note.get("ar", ar), "date": r["tested_at"],
                     "by_hand": bool(note), "sort": r["sort"], "version": (r.get("revision") or "")[:8], "proof": f"{RAW}{name}#L{n}"}
                if r["sort"] == "model" and r.get("runs"):
                    a = {k: note.get("answers", {}).get(k, x["ok"]) for k, x in r["answers"].items()}
                    t.update(speed=r["tokens_per_s"], gpu_gb=r["gpu_gb"], download_gb=r["download_gb"], load_s=r["load_s"], own_code=r["own_code"],
                             chat=r["chat"], right=sum(a.values()) if r["chat"] else None, asked=len(a),
                             answers=a if r["chat"] else {}, library=r["versions"]["transformers"])
                elif r["sort"] == "dataset" and r.get("opens"):
                    s = r["splits"].values()
                    t.update(rows=sum(x["rows"] for x in s), cut=any(x["cut"] for x in s), repeated=sum(x["duplicates"] for x in s),
                             empty=round(100 * sum(x["empty"] for x in s) / max(1, sum(x["cells"] for x in s)), 1))
                out[r["id"]] = t
    return out


RESULTS = load()


def line(t, item_id):
    """One sentence for a project's own page (/p/...)."""
    return (f'<p><a href="/tested#{html.escape(item_id)}"><b style="color:{COLOUR[t["state"]]}">Tested by Nextfit, {t["date"]}</b></a><br>{html.escape(t["en"])}</p>'
            if t else "")


def page(site, css, items):
    """/tested. items: {id: the catalog's item} for the results it still holds. No ads here: the runs use Kaggle's free
    machines, which are for non-commercial work."""
    rows = [{"id": i, "name": i.split(":", 1)[1], "stars": (items.get(i) or {}).get("stars") or 0, "what": (items.get(i) or {}).get("what") or "",
             "listed": i in items, **t} for i, t in RESULTS.items()]
    with open(PAGE, encoding="utf-8") as f:
        src = f.read()
    plain = "".join(f"<li><b>{html.escape(r['name'])}</b>: {html.escape(r['en'])}</li>" for r in rows)
    return (src.replace("%%CSS%%", css).replace("%%SITE%%", site).replace("%%PLAIN%%", plain)
            .replace("%%DATA%%", json.dumps(rows, ensure_ascii=False).replace("</", "<\\/")))
