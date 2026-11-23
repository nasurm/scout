# Scout · رف الاكتشافات

The Discovery Shelf in the office at [nassirmajed.sa](https://nassirmajed.sa): a shelf of coloured books under
Kalemat's card, one run of books per topic. Every hour it reads GitHub for the newest well-liked open-source repos
that could help our projects, and says in short, plain English what each one is good for.

## What it does

1. For each of eight topics (AI agents & models, Web apps & UI, Arabic & language, Markets & data, 3D & games,
   Automation & messaging, Maps & diagrams, Servers & security) it asks GitHub's search for public repos created in
   the last 45 days, most stars first.
2. It drops fake "free download" repos for paid software, forks, archived repos and descriptions it cannot word,
   then keeps six per topic.
3. Each card gets three lines:
   - **What it does**, in one plain sentence.
   - **Business**: what it could bring, and to which of our projects (Preddy, Probensol, Kalemat, Seerah Atlas, Rafiq,
     Tessel, Walashy, Beldor, WhatAuto, the server).
   - **Technical**: its language against our stack, whether its licence lets us use it, and how new it is.
4. Repos first seen in the last day are marked **NEW**.

The first two lines come from the shared model gateway ([freellmapi](https://github.com/nasurm/freellmapi)) when the
`LLM_GATEWAY_KEY` secret is set; without it they come from GitHub's own description and fixed rules, so the shelf
never stops filling. The projects, their keywords and the topics are at the top of [`scout.py`](scout.py).

## How it runs

| | |
|---|---|
| Server | `/opt/apps/scout/production`, one `python:3.13-alpine` container on `127.0.0.1:8091` (bound to localhost) |
| Serves | `/` (the shelf's page), `/scout.json` and `/health` |
| Address | [scout.nassirmajed.sa](https://scout.nassirmajed.sa), through Caddy in oci-edge, which asks the showcase service first (`/api/pass?tool=scout`) |
| Read by | the office's showcase service (`oci-edge/ops/showcase.py`, `/server/api/scout`), which applies the shelf's public / private / hidden setting from the black box |
| Data | the `scout_data` volume (`scout.json`: the cards, when each repo was first seen, and the model's words) |
| Model | `http://llm-shared:3001/v1` on the `ai-shared` network |

Standard library only, no build step. Pushes to `main` deploy it (`.github/workflows/deploy.yml`), using the same
`OCI_SSH_KEY`, `OCI_HOST` and `OCI_USER` secrets as the other projects, plus optional `LLM_GATEWAY_KEY`.

## Locally

```bash
python3 test_scout.py          # the rules
python3 scout.py               # one refresh, printed (takes about two minutes: GitHub allows 10 searches a minute)
python3 scout.py serve         # http://127.0.0.1:8080/ and /scout.json, refreshed every hour
```
