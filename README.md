# Scout · GitHub, explained

[scout.nassirmajed.sa](https://scout.nassirmajed.sa): every hour, the open-source projects on GitHub worth knowing
about, in plain English, for anyone who wants to keep up without reading a hundred READMEs. It is also the shelf of
books under Kalemat's card in the office at [nassirmajed.sa](https://nassirmajed.sa) (رف الاكتشافات).

## What each card says

- **What it does**, in one plain sentence, and who it is best for.
- **Business gate**: what it changes for a team or a company (time, money, risk, customers).
- **Technical gate**: how it is built and what running it takes (stack, licence, upkeep, maturity).
- **Verdict**: *Worth it*, *Maybe* or *Not worth it*, with the reason in one line (for example: a proven tool with a
  clear win, or an onboarding headache for a small gain), and how hard it is to set up (easy / medium / hard).
- **Try it locally**: a ready command, copied from the project's own README (only lines it really contains) or built
  from the files at its root (Docker Compose, Dockerfile, package.json, pyproject / requirements, go.mod, Cargo.toml).
- **Ask an AI about my project**: describe your project once and get a ready prompt, copied or opened straight in
  Claude or ChatGPT, that asks for a business and technical review and a verdict for *your* project.
- In the owner's office only: which of his projects (Preddy, Probensol, Kalemat, Seerah Atlas, Rafiq, Tessel, Walashy,
  Beldor, WhatAuto, the server) it could help.

## Where the repos come from

Twelve topics across the two gates: AI & agents, Developer tools, Web & apps, Data & analytics, Self-hosting &
DevOps, Security & privacy, 3D/games & media (technical); Business apps, Automation & no-code, Productivity & docs
(business); Arabic & language, Learning & guides (both). For each, GitHub's search gives the **rising** repos (created
in the last 45 days, most stars first) and the **proven** ones (well starred and pushed in the last month). Fake "free
download" repos, forks, archived repos and descriptions it cannot word are left out. Each repo is read again every
week; stars are kept for two weeks, for "+N this week".

The words come from a model: the shared gateway ([freellmapi](https://github.com/nasurm/freellmapi)) when the
`LLM_GATEWAY_KEY` secret is set, or else Google's Gemini (free tier, `gemini-flash-lite-latest`, the full model when
that is busy) when the `GEMINI_API_KEY` secret is set. Without either they come from GitHub's own description and
fixed rules, so the page never stops filling. Topics, projects and rules are at the top of [`scout.py`](scout.py).

## How it runs

| | |
|---|---|
| Server | `/opt/apps/scout/production`, one `python:3.13-alpine` container on `127.0.0.1:8091` (bound to localhost) |
| Serves | `/` (the page), `/scout.json` (open data, CORS open) and `/health` |
| Address | [scout.nassirmajed.sa](https://scout.nassirmajed.sa), through Caddy in oci-edge, which asks the showcase service first (`/api/pass?tool=scout`) |
| Read by | the office's showcase service (`oci-edge/ops/showcase.py`, `/server/api/scout`), which applies the shelf's public / private / hidden setting from the black box |
| Data | the `scout_data` volume (`scout.json`: the cards, when each repo was first seen, and the model's words) |
| Model | Gemini (`GEMINI_API_KEY`), or `http://llm-shared:3001/v1` on the `ai-shared` network once `LLM_GATEWAY_KEY` is set |

Standard library only, no build step. Pushes to `main` deploy it (`.github/workflows/deploy.yml`), using the same
`OCI_SSH_KEY`, `OCI_HOST` and `OCI_USER` secrets as the other projects, plus `GEMINI_API_KEY` (Kalemat's second
Gemini key, its own Google project and so its own free quota) and optional `LLM_GATEWAY_KEY`. For local runs the
key is in `.env.local` (not in Git).

## Locally

```bash
python3 test_scout.py          # the rules
python3 scout.py               # one refresh, printed (takes about two minutes: GitHub allows 10 searches a minute)
python3 scout.py serve         # http://127.0.0.1:8080/ and /scout.json, refreshed every hour
```
