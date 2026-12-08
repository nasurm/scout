"""Opens each dataset the way its users would and counts what is inside. Runs on Kaggle (CPU), see README.md.

Only data files are read: loading scripts are never run. Each dataset gets its own process and a time limit."""
import hashlib, json, os, re, subprocess, sys, time

NAMES = []  # filled in by run.py
OUT = "/kaggle/working/results.jsonl"
LIMIT = 900          # seconds a dataset
MAX_ROWS = 300_000   # rows read per split; the result says when that cut it short
ID_COLUMN = re.compile(r"^(id|idx|index|uuid|guid|row_id|sample_id|_id|__index_level_0__)$", re.I)


def digest(v, h):
    if isinstance(v, dict):
        for k in sorted(v):
            if k != "path":  # an image or sound is its bytes, not its file name
                h.update(k.encode()); digest(v[k], h)
    elif isinstance(v, (list, tuple)):
        h.update(b"[")
        for x in v:
            digest(x, h)
    else:
        h.update(v if isinstance(v, bytes) else repr(v).encode("utf-8", "replace"))
    h.update(b"\0")


def empty(v):
    return v is None or (isinstance(v, (str, bytes, list, dict)) and len(v) == 0) or (isinstance(v, str) and not v.strip())


def check(name):
    import datasets
    from huggingface_hub import HfApi
    r = {"id": "hfd:" + name, "sort": "dataset", "versions": {"datasets": datasets.__version__}, "opens": False}
    t = time.time()
    r["revision"] = HfApi().dataset_info(name).sha
    configs = datasets.get_dataset_config_names(name, revision=r["revision"])
    r["configs"], r["config"] = len(configs), "default" if "default" in configs else configs[0]
    d = datasets.load_dataset(name, r["config"], revision=r["revision"], streaming=True)
    seen, r["splits"] = {}, {}
    for split, rows in d.items():
        for col, f in (rows.features or {}).items():  # count files as they are, without decoding them
            if type(f).__name__ in ("Image", "Audio", "Video", "Pdf"):
                rows = rows.cast_column(col, type(f)(decode=False))
        hashes, n, dup, cells, blank, cut = set(), 0, 0, 0, 0, False
        for row in rows:
            if "first_row_s" not in r:
                r["first_row_s"] = round(time.time() - t, 1)
                r["opens"], r["columns"] = True, list(row)[:40]
            if n >= MAX_ROWS:
                cut = True
                break
            h = hashlib.sha1()
            digest({k: v for k, v in row.items() if not ID_COLUMN.match(k)}, h)
            key = h.digest()
            dup += key in hashes
            hashes.add(key)
            n += 1
            cells += len(row)
            blank += sum(map(empty, row.values()))
        seen[split] = hashes
        r["splits"][split] = {"rows": n, "cut": cut, "duplicates": dup, "cells": cells, "empty": blank}
    if "train" in seen:
        for split, hashes in seen.items():
            if split != "train":
                r["splits"][split]["also_in_train"] = len(hashes & seen["train"])
    r["seconds"] = round(time.time() - t)
    return r


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--one":
        print("RESULT" + json.dumps(check(sys.argv[2])), flush=True)
        os._exit(0)
    subprocess.run([sys.executable, "-m", "pip", "install", "-qU", "datasets", "huggingface_hub"], check=True)
    for name in NAMES:
        t = time.time()
        try:
            p = subprocess.run([sys.executable, __file__, "--one", name], capture_output=True, text=True, timeout=LIMIT)
            found = [l for l in p.stdout.splitlines() if l.startswith("RESULT")]
            r = json.loads(found[-1][6:]) if found else {"error": p.stderr.strip()[-1500:]}
        except subprocess.TimeoutExpired:
            r = {"error": f"not finished after {LIMIT // 60} minutes", "timeout": True}
        r = {"id": "hfd:" + name, "sort": "dataset", "tested_at": time.strftime("%Y-%m-%d", time.gmtime()), "seconds": round(time.time() - t), **r}
        with open(OUT, "a") as f:
            f.write(json.dumps(r) + "\n")
        print(json.dumps(r)[:700], flush=True)
