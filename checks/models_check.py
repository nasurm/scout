"""Downloads each text model, loads it with plain transformers and asks it the same few things. Runs on Kaggle
(GPU T4 x2, one GPU used), see README.md. Each model gets its own process and a time limit."""
import json, os, re, shutil, subprocess, sys, time

NAMES = []  # filled in by run.py
OUT = "/kaggle/working/results.jsonl"
CACHE = "/tmp/hf"
LIMIT = 1200     # seconds a model, download included
MAX_NEW = 1024   # tokens an answer may take, thinking included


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


def check(name, own_code):
    import torch, transformers
    from huggingface_hub import HfApi, snapshot_download
    from transformers import AutoConfig, AutoModelForCausalLM, AutoTokenizer
    info = HfApi().model_info(name)
    r = {"revision": info.sha, "versions": {"transformers": transformers.__version__, "torch": torch.__version__}, "own_code": own_code}
    t = time.time()
    path = snapshot_download(name, revision=info.sha, cache_dir=CACHE, ignore_patterns=["*.bin", "*.gguf", "*.onnx", "*.pth", "*.pt", "*.msgpack", "*.h5"])
    r["download_s"] = round(time.time() - t, 1)
    r["download_gb"] = round(sum(os.path.getsize(os.path.join(a, f)) for a, _, fs in os.walk(path) for f in fs) / 1e9, 2)
    t = time.time()
    tok = AutoTokenizer.from_pretrained(path, trust_remote_code=own_code)
    cls = AutoModelForCausalLM
    try:
        model = cls.from_pretrained(path, dtype="auto", device_map={"": 0}, trust_remote_code=own_code)
    except ValueError as e:
        if "Unrecognized configuration class" not in str(e):
            raise
        from transformers import AutoModelForImageTextToText  # text models kept in a text-and-image class
        model = AutoModelForImageTextToText.from_pretrained(path, dtype="auto", device_map={"": 0}, trust_remote_code=own_code)
    model.eval()
    r["load_s"], r["dtype"] = round(time.time() - t, 1), str(model.dtype).replace("torch.", "")
    r["chat"] = bool(tok.chat_template)

    def ask(text):
        if r["chat"]:
            x = tok.apply_chat_template([{"role": "user", "content": text}], add_generation_prompt=True, return_tensors="pt", return_dict=True)
        else:
            x = tok(text, return_tensors="pt")
        x = {k: v.to(0) for k, v in x.items() if k in ("input_ids", "attention_mask")}
        torch.cuda.synchronize(); s = time.time()
        with torch.no_grad():
            y = model.generate(**x, max_new_tokens=MAX_NEW if r["chat"] else 60, do_sample=False, pad_token_id=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id)
        torch.cuda.synchronize()
        new = y[0][x["input_ids"].shape[1]:]
        return tok.decode(new, skip_special_tokens=True), len(new), time.time() - s

    ask("Hello" if r["chat"] else "The sky is")  # warm up, not counted
    r["answers"], tokens, secs = {}, 0, 0.0
    for key, q, ok in (TASKS if r["chat"] else [("continue", "The capital of France is", lambda t: "Paris" in t[:40])]):
        text, n, s = ask(q)
        tokens, secs = tokens + n, secs + s
        final = re.split(r"</think(?:ing)?>", text)[-1].strip()
        unfinished = n >= MAX_NEW
        r["answers"][key] = {"ok": bool(ok(final)) and not unfinished, "unfinished": unfinished, "text": final[:400], "tokens": n, "s": round(s, 1)}
    r["tokens_per_s"] = round(tokens / secs, 1)
    r["gpu_gb"] = round(torch.cuda.max_memory_allocated() / 1e9, 2)
    r["runs"] = True
    return r


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--one":
        print("\nRESULT" + json.dumps(check(sys.argv[2], sys.argv[3] == "1")), flush=True)
        os._exit(0)
    subprocess.run([sys.executable, "-m", "pip", "install", "-qU", "transformers", "accelerate", "huggingface_hub"], check=True)
    print(subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True).stdout)
    # the model's process gets none of the notebook's own variables (Kaggle keeps session tokens there)
    env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "LD_LIBRARY_PATH", "PYTHONPATH") if k in os.environ}
    env.update(HF_HOME=CACHE, CUDA_VISIBLE_DEVICES="0")
    for name in NAMES:
        t, r, tries = time.time(), None, []
        for own_code in ("0", "1"):  # plain transformers first; the model's own code only when that fails
            try:
                p = subprocess.run([sys.executable, __file__, "--one", name, own_code], capture_output=True, text=True, timeout=LIMIT, env=env)
                found = [l for l in p.stdout.splitlines() if l.startswith("RESULT")]
                if found:
                    r = json.loads(found[-1][6:])
                    break
                tries.append(p.stderr.strip()[-1500:])
            except subprocess.TimeoutExpired:
                tries.append(f"not finished after {LIMIT // 60} minutes")
                break
        r = {"id": "hf:" + name, "sort": "model", "tested_at": time.strftime("%Y-%m-%d", time.gmtime()), "runs": False,
             "seconds": round(time.time() - t), **(r or {}), **({"errors": tries} if tries else {})}
        with open(OUT, "a") as f:
            f.write(json.dumps(r) + "\n")
        print(json.dumps(r, ensure_ascii=False)[:900], flush=True)
        shutil.rmtree(CACHE, ignore_errors=True)
