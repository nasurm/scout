"""Sends the checks to Kaggle as private notebooks and brings the results home.

    python run.py pick              # choose what to test, by the rule in README.md, into picked.json
    python run.py notebook models   # once: make the private notebook (or: datasets)
    python run.py run models        # test what is left; results into out/models/. Run again if Kaggle ends it early
    python run.py again models      # second pass, set up as the authors say (authors.json); adds a newer line each
    python run.py try models        # the second pass with short answers on a processor, only to see that the check works
                                    # (a word after it: only the names with that word)

Needs the kaggle, requests and websocket-client packages, Kaggle's token (~/.kaggle/access_token) and nasurm/ai-hub next
to this repository (its kaggle/worker.py drives the session)."""
import json, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

HERE = Path(__file__).parent
USER = "nassirmajed"
KINDS = {"models": ("models_check.py", "open-models-on-a-free-gpu", "Open models on a free GPU"),
         "datasets": ("datasets_check.py", "whats-inside-open-datasets", "Whats inside open datasets")}
COUNT = 10


def get(url):
    return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "nextfit-checks"}), timeout=40))


def size(p):
    return float(p[:-1]) * {"B": 1e9, "M": 1e6, "K": 1e3}[p[-1]] if p and p[-1] in "BMK" else None


def catalog():
    page = 0
    while True:
        d = get(f"https://nextfit.dev/api/feed?source=huggingface&per=60&page={page}")
        yield from d["items"]
        page += 1
        if page * 60 >= d["total"]:
            return


def fits(it):
    if it["sort"] == "model":
        if it["task"] != "text-generation" or it["lang"] != "transformers" or not size(it["params"]) or size(it["params"]) > 5e9:
            return None
        d = get(f"https://huggingface.co/api/models/{it['name']}")
        draft = any("Draft" in a for a in (d.get("config") or {}).get("architectures") or [])  # only speeds up another model
        return None if d.get("gated") or draft else "models"
    if it["sort"] == "dataset":
        d = get(f"https://huggingface.co/api/datasets/{it['name']}?blobs=true")
        files = d.get("siblings") or []
        data = any(f["rfilename"].endswith((".parquet", ".jsonl", ".csv", ".json", ".gz")) for f in files)
        return "datasets" if not d.get("gated") and data and len(files) <= 1000 and sum(f.get("size") or 0 for f in files) <= 3e9 else None


def kaggle(*args):
    r = subprocess.run([sys.executable, "-m", "kaggle", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return (r.stdout + r.stderr).strip()


def done(kind):
    f = HERE / "out" / kind / "results.jsonl"
    return [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()] if f.exists() else []


def left(kind):
    have = {r["id"].split(":", 1)[1] for r in done(kind)}
    return [n for n in json.loads((HERE / "picked.json").read_text())[kind] if n not in have]


def cpu_session(worker, client):
    """worker.Session without its GPU: datasets only need a processor, and those sessions start at once."""
    from kagglesdk.kernels.types.kernels_api_service import ApiCreateKernelSessionRequest
    q = ApiCreateKernelSessionRequest()
    q.slug, q.language, q.kernel_type, q.enable_internet = worker.NOTEBOOK, "python", "script", True
    op = client.kernels.kernels_api_client.create_kernel_session(q)
    s = worker.Session(client, saved={"id": int(op.metadata["kernelSessionId"]), "url": ""})
    s.op = op
    return s


def run(kind, how="run", only=""):
    """One live session: sends the check, copies each result home as it lands, always stops the session at the end.
    Live, because saved runs ("Save & Run All", kernels push) can stay queued for a day (seen 2026-12-08)."""
    import worker
    from kaggle.api.kaggle_api_extended import KaggleApi
    code, slug, title = KINDS[kind]
    authors = json.loads((HERE / "authors.json").read_text()) if how != "run" else {}
    before = done(kind) if how != "try" else []
    names = [n for n in authors if not any(r["id"] == "hf:" + n and r.get("as_authors") for r in before)] if authors else left(kind)
    names = [n for n in names if only in n]
    if not names:
        return print("nothing left to test")
    api = KaggleApi()
    api.authenticate()
    out = HERE / "out" / (kind if how != "try" else "try")
    out.mkdir(parents=True, exist_ok=True)
    with api.build_kaggle_client() as client:
        worker.NOTEBOOK = f"{USER}/{slug}"
        s = worker.Session(client) if kind == "models" and how != "try" else cpu_session(worker, client)
        try:
            s.wait_gpu(lambda: False)
            print("session started,", len(names), "to test", flush=True)
            s.put("check.py", (HERE / code).read_text(encoding="utf-8").replace("NAMES = []", "NAMES = " + json.dumps(names), 1).replace("AUTHORS = {}", "AUTHORS = " + json.dumps(authors), 1))
            s.run(("import os; os.environ['MAX_NEW'] = '60'\n" if how == "try" else "") + "import subprocess, sys\nwith open('log.txt', 'w') as f: subprocess.run([sys.executable, '/kaggle/working/check.py'], stdout=f, stderr=f)")
            seen, lost = 0, 0
            while lost < 20:
                time.sleep(15)
                try:
                    busy, files = s.busy(), s.files()
                    if "log.txt" in files:
                        s.download("log.txt", out / "log.txt")
                    if "results.jsonl" in files:
                        s.download("results.jsonl", out / "new.jsonl")
                        new = [json.loads(l) for l in (out / "new.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
                        (out / "results.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in before + new), encoding="utf-8")
                        for r in new[seen:]:
                            print(time.strftime("%H:%M"), r["id"], "ok" if r.get("runs") or r.get("opens") else "FAILED", flush=True)
                        seen = len(new)
                    lost = 0
                    if not busy:
                        break
                except (OSError, ValueError):  # a network blip, or the session is gone
                    lost += 1
        finally:
            s.stop()
    print(len(left(kind)), "left")


def main(cmd, kind=None, only=""):
    if cmd == "pick":
        picked = {"models": [], "datasets": []}
        for it in catalog():
            if len(picked[it["sort"] + "s"]) < COUNT if it["sort"] + "s" in picked else False:
                k = fits(it)
                if k:
                    picked[k].append(it["name"])
            if all(len(v) == COUNT for v in picked.values()):
                break
        (HERE / "picked.json").write_text(json.dumps(picked, indent=1) + "\n")
        return print(json.dumps(picked, indent=1))
    if cmd == "notebook":  # once: the private notebook the sessions belong to
        code, slug, title = KINDS[kind]
        with tempfile.TemporaryDirectory() as d:
            Path(d, code).write_text((HERE / code).read_text(encoding="utf-8"), encoding="utf-8")
            Path(d, "kernel-metadata.json").write_text(json.dumps({
                "id": f"{USER}/{slug}", "title": title, "code_file": code, "language": "python", "kernel_type": "script",
                "is_private": True, "enable_gpu": False, "enable_internet": True,
                "dataset_sources": [], "competition_sources": [], "kernel_sources": []}))
            print(kaggle("kernels", "push", "-p", d, "--no-run"))
    elif cmd in ("run", "again", "try"):
        sys.path.insert(0, str(HERE.parent.parent / "ai-hub" / "kaggle"))
        import worker
        while True:
            try:
                return run(kind, cmd, only)
            except worker.NoGpu:
                print(time.strftime("%H:%M"), "no GPU free, asking again in 5 minutes", flush=True)
                time.sleep(300)


if __name__ == "__main__":
    main(*sys.argv[1:]) if len(sys.argv) > 1 else sys.exit(__doc__)
