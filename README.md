# Nextfit · The next thing that fits

[nextfit.nassirmajed.sa](https://nextfit.nassirmajed.sa): a catalog of open-source projects from GitHub and models,
datasets and Spaces from Hugging Face that grows every hour, each explained in plain English with a verdict, for
anyone who wants to keep up without reading a hundred READMEs. It is also the shelf of books under Kalemat's card in the
office at [nassirmajed.sa](https://nassirmajed.sa) (رف الاكتشافات).

The page speaks English and Arabic (a right-to-left layout; the reviews themselves stay in English), dark by default.
It was called Scout, then Tophub: the code, container, volume and address keep the name `tophub`, so nothing that
runs or links to it had to move. The logo, icons and link preview are in `brand/`.

## What each card says

- **What it does**, in one plain sentence, and who it is best for.
- **Business gate**: what it changes for a team or a company (time, money, risk, customers).
- **Technical gate**: how it is built and what running it takes (stack or model size, hardware, licence, upkeep).
- **Verdict**: *Worth it*, *Maybe* or *Not worth it*, with the reason in one line, and how hard it is to set up.
  "Worth it" only ever comes from a full review; models over 100B parameters are at most "Maybe".
- **Try it locally**: a ready command, copied from the project's own README (only lines it really contains) or built
  from what it is (Docker Compose, npm, Python, Go, Rust; `hf download`, `ollama run hf.co/…` for GGUF models, a
  Space's app). Commands that pipe a downloaded script into a shell carry a warning.
- **Ask an AI about my project**: a ready prompt, copied or opened in Claude or ChatGPT, that asks for a business and
  technical review and a verdict for *your* project.
- In the owner's office only: which of his projects it could help.

## How the catalog grows

Every hour Nextfit gathers, without ever dropping anything:

- **GitHub**: in 60 GitHub topics grouped into twelve (AI, developer tools, web, data, self-hosting, security, 3D and
  media, business apps, automation, productivity, Arabic and language, learning), the rising repos (created in the
  last 30 days) and the proven ones (1,000+ stars, pushed in the last month). Fake "free download" repos, forks,
  archived repos and descriptions it cannot word are left out.
- **Hugging Face**: the trending models, datasets and Spaces, and those most liked this week.

New projects get a **quick card** from their own metadata at once. Then, hottest first, Nextfit reads them (README and
the files that say how they run) and Gemini writes the **full review**: at most **1,000 a day**, spread over the
hours, so the shared Gemini key stays free for the owner's other projects. Reviews are redone after a week.

**Search** covers the whole catalog (SQLite full-text search). When it finds fewer than five, Nextfit asks GitHub and
Hugging Face directly, adds what they return and reviews those first (a few lookups a minute per visitor).

Every reviewed project has its own page at `/p/<id>` for search engines, listed in `/sitemap.xml`; `/feed.xml` is an
RSS feed of the newest reviews.

## How it runs

| | |
|---|---|
| Server | `/opt/apps/tophub/production`, one `python:3.13-alpine` container on `127.0.0.1:8091` (bound to localhost) |
| Serves | `/` (the page), `/api/overview`, `/api/feed` (paged, filtered, searched), `/api/item`, `/p/<id>`, `/sitemap.xml`, `/feed.xml`, `/tophub.json` (the office's shelf) and `/health`; JSON is open to any site |
| Address | [nextfit.nassirmajed.sa](https://nextfit.nassirmajed.sa), through Caddy in oci-edge, which asks the showcase service first (`/api/pass?tool=scout`) |
| Read by | the office's showcase service (`oci-edge/ops/showcase.py`, `/server/api/scout`), which applies the shelf's public / private / hidden setting from the black box |
| Data | the `tophub_data` volume: `tophub.db`, the catalog (SQLite with full-text search) |
| Model | Gemini (`GEMINI_API_KEY`), or `http://llm-shared:3001/v1` on the `ai-shared` network once `LLM_GATEWAY_KEY` is set |

Standard library only, no build step. Pushes to `main` deploy it (`.github/workflows/deploy.yml`), using the same
`OCI_SSH_KEY`, `OCI_HOST` and `OCI_USER` secrets as the other projects, plus `GEMINI_API_KEY` (Kalemat's second
Gemini key, its own Google project and so its own free quota), `SCOUT_GITHUB_TOKEN` (the secret keeps its old name; a token with no permissions:
GitHub search 30 a minute instead of 10) and optional `LLM_GATEWAY_KEY`. For local runs the
key is in `.env.local` (not in Git).

## Locally

```bash
python3 test_tophub.py          # the rules
python3 tophub.py once          # one cycle: gather, read, review; prints a summary
python3 tophub.py serve         # http://127.0.0.1:8080/, a cycle every hour
```
