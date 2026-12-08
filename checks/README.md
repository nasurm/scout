# Checks: models and datasets, tried for real

Runs on Kaggle as private notebooks, under their own names. **Models and datasets only**: Kaggle's
[acceptable use](https://www.kaggle.com/aup) bars "activity unrelated to ML data science", so GitHub projects are never
tested there. Its [terms](https://www.kaggle.com/terms) also ask for personal, non-commercial use: keep ads off the
results page. The owner knows a risk to the Kaggle account remains.

**What is picked** (`run.py pick`, set before any result was seen): the first 10 of each in Nextfit's own order that are
open without a request and fit.
- Models: text generation, transformers, at most 5B parameters, not a draft model for another one.
- Datasets: at most 3 GB and 1,000 files.

**What is measured**
- Models: loads with plain transformers or only with its own code, download size, load time, GPU memory, tokens a second,
  and five fixed questions (a sum, a fact, JSON, an exact reply, Arabic).
- Datasets: opens or not, time to the first row, rows, exact duplicates (id columns ignored), empty cells, and rows of
  the other splits that are also in train.

**How to run**: `python run.py run datasets` or `run models` (live sessions; saved runs stayed queued for 5 hours on
2026-12-08). Read the results, confirm anything surprising from the raw files (`recount.py` does it for the first ones),
copy `out/<kind>/results.jsonl` to `tested/<kind>.jsonl` and write what you confirmed into `tested/notes.json`.
The automatic checks alone missed all three surprises of the first ten datasets: the hand check is part of the test.
