"""The hand checks behind tested/notes.json, from the raw files and without datasets_check.py's code: python recount.py
Needs huggingface_hub."""
import gzip, json
from huggingface_hub import HfApi, hf_hub_download


def lines(name, file):
    path = hf_hub_download(name, file, repo_type="dataset")
    with (gzip.open if file.endswith(".gz") else open)(path, "rt", encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


hh, first = "Anthropic/hh-rlhf", lambda r: r["chosen"].split("\n\nAssistant:")[0]
files = HfApi().list_repo_files(hh, repo_type="dataset")
train, test = ([r for f in files if f.endswith(s + ".jsonl.gz") and "red-team" not in f for r in lines(hh, f)] for s in ("train", "test"))
seen = {first(r) for r in train}
print(hh, "| train", len(train), "| better and worse answer identical:", sum(r["chosen"] == r["rejected"] for r in train),
      "| test", len(test), "| opening question also in train:", sum(first(r) in seen for r in test))
tw = "poseljacob/tweet-human-vs-ai-v5"
for f in ("human_vs_ai_train_v5.jsonl", "human_vs_ai_eval_v5.jsonl"):
    print(tw, f, len(lines(tw, f)))
