"""Downloads each text model, loads it with plain transformers and asks it the same few things. Runs on Kaggle
(GPU T4 x2, one GPU used), see README.md. Each model gets its own process and a time limit."""
import json, os, re, shutil, subprocess, sys, time

NAMES = []  # filled in by run.py
AUTHORS = {}  # filled in by run.py for the second pass: {name: {"pip": versions its authors name, "subfolder": weights they load}}
OUT = "/kaggle/working/results.jsonl"
CACHE = "/tmp/hf"
LIMIT = 1200     # seconds a model, download included
MAX_NEW = int(os.environ.get("MAX_NEW", 1024))   # tokens an answer may take, thinking included


def is_json(t):
    t = re.sub(r"^```(json)?|```$", "", t.strip()).strip()
    try:
        d = json.loads(t)
        return isinstance(d, dict) and d.get("name") == "Sara" and d.get("age") in (31, "31")
    except ValueError:
        return False


def arabic(t):
    letters = [c for c in t if c.isalpha()]
    return len(letters) > 10 and sum("؀" <= c <= "ۿ" for c in letters) / len(letters) > 0.8


TASKS = [  # (what it shows, question, how the answer is checked)
    ("sum", "What is 17 * 23? Answer with the number only.", lambda t: re.sub(r"[^\d]", "", t) == "391"),
    ("fact", "What is the capital of Australia? Answer with one word.", lambda t: "canberra" in t.lower() and len(t) < 60),
    ("json", 'Sara is 31 years old. Return only a JSON object with the keys "name" and "age".', is_json),
    ("exact", "Reply with exactly this word and nothing else: ready", lambda t: t.strip().strip('."\'').lower() == "ready"),
    ("arabic", "اشرح في جملة واحدة لماذا السماء زرقاء.", arabic),
]


def check(name, own_code, sub=""):
    import torch, transformers
    from huggingface_hub import HfApi, snapshot_download
    from transformers import AutoConfig, AutoModelForCausalLM, AutoTokenizer
    dev = 0 if torch.cuda.is_available() else "cpu"  # cpu: only to try the check itself
    info = HfApi().model_info(name)
    r = {"revision": info.sha, "versions": {"transformers": transformers.__version__, "torch": torch.__version__}, "own_code": own_code}
    t = time.time()
    path = snapshot_download(name, revision=info.sha, cache_dir=CACHE, ignore_patterns=["*.bin", "*.gguf", "*.onnx", "*.pth", "*.pt", "*.msgpack", "*.h5",
        *(["model*.safetensors", *(d + "/*" for d in ("fp16", "bf16") if d != sub)] if sub else [])])
    r["download_s"] = round(time.time() - t, 1)
    r["download_gb"] = round(sum(os.path.getsize(os.path.join(a, f)) for a, _, fs in os.walk(path) for f in fs) / 1e9, 2)
    t = time.time()
    tok = AutoTokenizer.from_pretrained(path, trust_remote_code=own_code)
    cls = AutoModelForCausalLM
    try:
        model = cls.from_pretrained(path, dtype="auto", device_map={"": dev}, trust_remote_code=own_code, **({"subfolder": sub} if sub else {}))
    except ValueError as e:
        if "Unrecognized configuration class" not in str(e):
            raise
        from transformers import AutoModelForImageTextToText  # text models kept in a text-and-image class
        model = AutoModelForImageTextToText.from_pretrained(path, dtype="auto", device_map={"": dev}, trust_remote_code=own_code)
    model.eval()
    r["load_s"], r["dtype"] = round(time.time() - t, 1), str(model.dtype).replace("torch.", "")
    r["chat"] = bool(tok.chat_template)

    sync = torch.cuda.synchronize if dev == 0 else (lambda: None)

    def ask(text, **how):
        if r["chat"]:
            x = tok.apply_chat_template([{"role": "user", "content": text}], add_generation_prompt=True, return_tensors="pt", return_dict=True)
        else:
            x = tok(text, return_tensors="pt")
        x = {k: v.to(dev) for k, v in x.items() if k in ("input_ids", "attention_mask")}
        sync(); s = time.time()
        with torch.no_grad():
            y = model.generate(**x, max_new_tokens=MAX_NEW if r["chat"] else 60, **(how or {"do_sample": False}), pad_token_id=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id)
        sync()
        new = y[0][x["input_ids"].shape[1]:]
        secs = time.time() - s
        # some models keep </think> as a special token: split on it first, only then drop the special ones
        final = re.split(r"</think(?:ing)?>", tok.decode(new, skip_special_tokens=False))[-1]
        for t in sorted(map(str, tok.all_special_tokens), key=len, reverse=True):
            final = final.replace(t, "")
        return final.strip(), len(new), secs

    ask("Hello" if r["chat"] else "The sky is")  # warm up, not counted
    r["answers"], tokens, secs = {}, 0, 0.0
    for key, q, ok in (TASKS if r["chat"] else [("continue", "The capital of France is", lambda t: "Paris" in t[:40])]):
        final, n, s = ask(q)
        tokens, secs = tokens + n, secs + s
        unfinished = n >= MAX_NEW
        r["answers"][key] = {"ok": bool(ok(final)) and not unfinished, "unfinished": unfinished, "text": final[:400], "tokens": n, "s": round(s, 1)}
    if not r["chat"]:  # base models: also five sampled tries, as their pages do; kept to read, not scored
        torch.manual_seed(1)
        r["samples"] = [ask("The capital of France is", do_sample=True, temperature=0.5)[0][:200] for _ in range(5)]
    r["tokens_per_s"] = round(tokens / secs, 1)
    r["gpu_gb"] = round(torch.cuda.max_memory_allocated() / 1e9, 2) if dev == 0 else 0
    r["runs"] = True
    return r


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--one":
        print("\nRESULT" + json.dumps(check(sys.argv[2], sys.argv[3] == "1", sys.argv[4])), flush=True)
        os._exit(0)
    subprocess.run([sys.executable, "-m", "pip", "install", "-qU", "transformers", "accelerate", "huggingface_hub"], check=True)
    print(subprocess.run("nvidia-smi -L", shell=True, capture_output=True, text=True).stdout)
    # the model's process gets none of the notebook's own variables (Kaggle keeps session tokens there)
    env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "LD_LIBRARY_PATH", "PYTHONPATH") if k in os.environ}
    env.update({k: os.environ[k] for k in ("MAX_NEW",) if k in os.environ})
    env.update(HF_HOME=CACHE, CUDA_VISIBLE_DEVICES="0")
    for name in NAMES:
        t, r, tries = time.time(), None, []
        how, mine = AUTHORS.get(name), dict(env)
        if how and how["pip"]:  # the authors' versions, in a folder of their own in front of the newest ones
            shutil.rmtree("/tmp/pins", ignore_errors=True)
            p = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--target", "/tmp/pins", *[x for x in how["pip"] if not x.startswith("accelerate")]], capture_output=True, text=True)
            q = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-deps", "--target", "/tmp/pins", *[x for x in how["pip"] if x.startswith("accelerate")]], capture_output=True, text=True)
            print("pins", name, p.returncode, q.returncode, p.stderr[-600:], os.listdir("/tmp/pins"), flush=True)
            mine["PYTHONPATH"] = "/tmp/pins:" + env.get("PYTHONPATH", "")
        for own_code in (("1",) if how else ("0", "1")):  # plain transformers first; the model's own code only when that fails
            try:
                p = subprocess.run([sys.executable, __file__, "--one", name, own_code, (how or {}).get("subfolder", "")], capture_output=True, text=True, timeout=LIMIT, env=mine)
                print(name, p.stderr[-1500:], flush=True)
                found = [l for l in p.stdout.splitlines() if l.startswith("RESULT")]
                if found:
                    r = json.loads(found[-1][6:])
                    break
                tries.append(p.stderr.strip()[-1500:])
            except subprocess.TimeoutExpired:
                tries.append(f"not finished after {LIMIT // 60} minutes")
                break
        r = {"id": "hf:" + name, "sort": "model", "tested_at": time.strftime("%Y-%m-%d", time.gmtime()), "runs": False,
             "seconds": round(time.time() - t), **({"as_authors": how} if how else {}), **(r or {}), **({"errors": tries} if tries else {})}
        with open(OUT, "a") as f:
            f.write(json.dumps(r) + "\n")
        print(json.dumps(r, ensure_ascii=False)[:900], flush=True)
        shutil.rmtree(CACHE, ignore_errors=True)
