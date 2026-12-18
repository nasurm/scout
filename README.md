# Nextfit · The next thing that fits

[nextfit.dev](https://nextfit.dev): a catalog of open-source projects from GitHub and models,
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
  archived repos and descriptions it cannot word are left out. A repo with no code, no licence file and almost nothing
  in it looks like a fake download, unless it holds files for AI agents at its root (`SKILL.md`, `CLAUDE.md`, `AGENTS.md`,
  Cursor rules, a `skills/` or `.claude-plugin/` folder): skill and prompt repos are Markdown and nothing else.
- **Hugging Face**: the trending models, datasets and Spaces, and those most liked this week.

New projects get a **quick card** from their own metadata at once. Then, hottest first, Nextfit reads them (README and
the files that say how they run) and the model, through the AI hub, writes the **full review**: at most **1,000 a
day**, spread over the hours. To save that budget, the model only
reviews projects first seen in the last 7 days (or asked for by name); older ones keep their quick card. Every project
is re-read after a week (stars, health, commands) without the model, and a review is never rewritten.

**Hand-written cards** (`cards/*.json`, one file a project: its `id` and the card's `what`, `who`, `business`,
`technical`, `effort`, `verdict`, `reason`, `run`, `run_note`, `uses`) replace the model's review for that project and
are put back every hour, exactly as written. `cards/nasurm__scout.json` is Nextfit's own.
The 29 others came from a December 2026 audit of the most-seen cards (Top 10 skills, top rated) against their repos.

**What that audit changed in the reviewer** (4 of 34 cards were right): the prompt now asks for facts before impressions
(real requirements, paid tiers, telemetry, the licence as given, "young" under three months; skills are Markdown, not
packages; no repeating a project's own claims; run commands that install *and* start it). Two rules cap "Worth it" at
"Maybe": a README that calls itself a preview or warns of breaking changes, and a non-commercial licence. A skill whose
README gives no commands gets none, instead of a guessed `npm install`.

**Model**: every review goes through the AI hub (nasurm/ai-hub) with Scout's own key and model `auto`; the hub picks the
provider from Scout's order there and falls back between them. The review instructions (the same on every call) are
sent first, so providers that cache a repeated start bill them lower. **Re-reviews**: list ids in `cards/rereview.txt`
(or `all-worth`) and run the Ops workflow's `rereview` task; those projects go to the front of the queue and the hourly
cycles rewrite them within the daily review limit.

**Search** covers the whole catalog (SQLite full-text search). When it finds fewer than five, Nextfit asks GitHub and
Hugging Face directly, adds what they return and reviews those first (a few lookups a minute per visitor).

Every reviewed project has its own page at `/p/<id>` for search engines, listed in `/sitemap.xml`; `/feed.xml` is an
RSS feed of the newest reviews.

- **Share cards**: each project page's link preview is its own 1200×630 card (`/og/<id>.png`) with the name, the
  verdict, the reason and the facts. It is drawn by the server with the standard library alone, from
  `brand/og-kit.bin` (Manrope's letters, the logo and the verdict pills, baked by `tools/build_og_kit.py`).
- **Spotted early** (`/early`): Worth it projects that kept growing after Nextfit first found them, with their star count
  then and now. Counting starts the first time a project is seen (for older ones, at the oldest count kept).
- **MCP server** (`https://nextfit.dev/mcp`, Streamable HTTP, read-only, no key): `search_projects`, `get_project`,
  `list_topics` and `spotted_early`, for Claude, ChatGPT, Cursor and other MCP clients. Answers link each project's page.
- **README badge** (`/badge/<id>.svg`) and the **browser extension** in `extension/`, which shows the verdict on GitHub and
  Hugging Face pages.
- **Tested by Nextfit** (`/tested`, data at `/api/tested`): models and datasets that were downloaded and run, not only read
  about. Three views: surprises (what their pages leave out), model boards (fastest, lightest, most right answers) and
  datasets; failures stay listed. A tested project shows it in the list, under its verdict and on its page, and has a README
  badge (`/badge/<id>.svg?show=tested`). "Tested" means it ran that day, not that it is safe. How: [checks/](checks/README.md).
- **IndexNow**: after each hour's reviews, Bing and the other IndexNow engines are told about the new pages.

## Briefings and accounts

An optional layer in `newsletter.py`, `account.html` and `admin.html`, on top of the catalog. It never changes a review,
verdict, confidence or score: it only chooses which reviewed projects to show each subscriber, and how much of the
review to show. Browsing needs no account.

- **Onboarding** (`/account`, offered once to first-time visitors by a small card, and behind "Sign in" at the top
  right): persona (vibecoder, developer, founder, curious explorer), interests (the twelve topics, or all of them),
  explanation level (simple, practical, technical), then the briefing, on by default with its frequency (daily, weekly,
  monthly) and the reasons to keep it, and a plain "I'm not interested in a briefing" to turn it off.
- **Sign-in** works like Kalemat's: a 6-digit code by email (stored hashed, 10 minutes, 5 tries, 5 a hour per address),
  then a signed, http-only cookie. Addresses that never confirm are deleted after 7 days.
- **The account** shows the preferences (each editable), the briefing status and frequency, unsubscribe, every past
  edition, and saved / tried / already-using / dismissed projects. The same four actions appear on a project's page
  for signed-in subscribers, and as links in each briefing; "Not relevant" asks for a reason (wrong topic, too advanced,
  too basic, not useful, already have an alternative).
- **What a briefing holds**: projects first discovered in the last 30 days that a full review judged *Worth it*, in
  the subscriber's interests (or their persona's usual topics when they chose none), never sent to them before, and not
  marked by them as anything. Feedback nudges the order (a topic called "wrong topic" twice is dropped; "too advanced"
  pushes hard setups down). The frequency is the most often an edition goes; when nothing qualifies the edition is
  skipped and recorded as skipped, never padded. Unsubscribed people are checked again just before each send.
- **The email is a hook, not the review**: at most 3 / 5 / 6 discoveries (daily / weekly / monthly), grouped by topic,
  each with its name, what it does in a sentence, why it may matter to you, its verdict and one "Explore this discovery"
  button to the full review on Nextfit. Fit, confidence, setup, health and commands stay on the site. Different formats
  of one model (its GGUF, MLX, quantised or uncensored builds) are one discovery, sent once.
- **Learning from behaviour, not clicks alone**: a click or a project view counts 1, coming back to a topic 1.5, a save 3,
  a try 4, "already using" 5, "not relevant" −3 (−4 for "wrong topic"), each once per project or topic per day. The
  next briefing leans toward topics that score well and may include a topic someone keeps choosing without having
  picked it (marked as such); their declared preferences are never changed. The site reports a visit, a project opened
  and a topic explored only for signed-in subscribers, or for half an hour after a briefing click (attributed to that
  briefing); nothing is collected about anonymous visitors, and email opens are not tracked.
- **Delivery** runs after each hour's cycle (`python3 tophub.py briefings` runs it once). The **Ops** workflow
  (Actions → Ops → Run workflow) runs `briefings`, `first-briefing` (the admins' own first briefing, now) or `preview-briefing` (each admin gets a
  "[Preview]" of their next edition, not recorded as delivered) on the server. Every recommendation is
  stored per subscriber, so nothing is sent twice. Briefings carry RFC 8058 one-click unsubscribe headers.
- **Admin** (`/admin`): the signed-in address must be in `NEXTFIT_ADMIN_EMAILS`, plus a second step: the admin password,
  chosen on the admin page at the first visit (stored as a salted PBKDF2 hash; to reset it, sign in again with an email
  code and set a new one within 15 minutes), or a current authenticator code instead when `NEXTFIT_ADMIN_TOTP_SECRET` is set. It shows numbers counted from stored rows
  (each defined on the page), with a date range; a searchable subscriber list; each subscriber's preferences and timeline;
  and a log of admin changes (sign-ins, unsubscribes, frequency changes). **Insights** (`insights.py`, read-only) answers:
  how far people get (registered → verified → onboarded → subscribed → received → opened → explored → saved or adopted),
  who they are, what they engage with versus what they picked (observed facts, and inferred "growing" interests,
  labelled as such), what attracts each persona, which explanation level / persona / frequency engages best, which
  discoveries lead somewhere, why people say no, who returns or drifts, whether the email brings people in, and which
  preferences change. Each subscriber's page shows declared vs observed and their sessions. Rates need 5+ deliveries.

Email goes through **Resend** (`RESEND_API_KEY` + `EMAIL_FROM`, on a domain verified in Resend) or **Gmail**
(`GMAIL_USER` + `GMAIL_APP_PASSWORD`). **With neither, nothing is emailed**: sign-in is closed (the email step says so),
and due briefings are written to `outbox/` in the data volume and recorded as *held*, never as *sent*. Locally,
`NEXTFIT_DEV=1` prints sign-in codes to the server log instead. All of these come from GitHub secrets of the same names.

## How it runs

| | |
|---|---|
| Server | `/opt/apps/tophub/production`, one `python:3.13-alpine` container on `127.0.0.1:8091` (bound to localhost) |
| Serves | `/` (the page), `/account`, `/admin` and their private `/api/me`, `/api/auth/*`, `/api/admin/*` (never cached, no CORS), `/api/overview`, `/api/feed` (paged, filtered, searched), `/api/item`, `/p/<id>`, `/sitemap.xml`, `/feed.xml`, `/tophub.json` (the office's shelf) and `/health`; JSON is open to any site |
| Address | [nextfit.dev](https://nextfit.dev), through Caddy in oci-edge, which asks the showcase service first (`/api/pass?tool=scout`); nextfit.nassirmajed.sa, www.nextfit.dev, scout. and tophub. redirect there. DNS: [docs/cloudflare-nextfit-dev.md](docs/cloudflare-nextfit-dev.md) |
| Read by | the office's showcase service (`oci-edge/ops/showcase.py`, `/server/api/scout`), which applies the shelf's public / private / hidden setting from the black box |
| Data | the `tophub_data` volume: `tophub.db`, the catalog (SQLite with full-text search) and the subscriber tables; `outbox/` when no email sender is set |
| Model | only the AI hub `https://qwen.nassirmajed.sa/v1`, with Scout's own hub key in the `HUB_KEY` secret (or the older `LLM_GATEWAY_KEY`) |
| Meaning | `embed`: Qwen3-Embedding-0.6B on the CPU (llama.cpp, `ghcr.io/ggml-org/llama.cpp:server`). Each project has a 256-number vector in `vecs`; search blends the closest projects into the word matches, and `/api/similar?id=` lists a project's nearest. The first 4,170 came from a Kaggle batch (`kaggle-batch/jobs/scout-embed`), new ones each hour |

Standard library only, no build step. Pushes to `main` deploy it (`.github/workflows/deploy.yml`), using the same
`OCI_SSH_KEY`, `OCI_HOST` and `OCI_USER` secrets as the other projects, plus `SCOUT_GITHUB_TOKEN` (the secret keeps its old name; a token with no permissions:
GitHub search 30 a minute instead of 10) and `HUB_KEY` (Scout's AI hub key). For local runs the
key is in `.env.local` (not in Git).

## The labs: Prompt lab and Token lab

`/prompts` teaches five parts of a clear prompt in a 2-minute build: the result you want (not the steps), context,
one real example, a quick look at how it's usually done well (for bigger jobs), and an invitation for the AI to ask
you questions. Pick a world (founder, developer, vibecoder, student), then for each part tap the better of two
prompts and write your own. The examples are written the way people type, lowercase and all. Your prompt grows
beside it while the AI's questions ("Who's this for?", "What did you forget to mention?") drop away.

`/tokens` teaches five habits that spend fewer tokens for the same answer, for three kinds of use: chat apps, coding
agents and paid APIs. Each step shows a costly ask and a lean one with rough token counts. It ends with a prompt
check that estimates tokens and points out what to trim.

Both run in the browser: no AI is called and nothing typed is sent anywhere. A Prompts | Tokens switch links them.
On the homepage two small blue index tabs, Prompts and Tokens, stick out from the top corner (right in English, left
in Arabic). Tapping one slides its page out with the tab attached; swiping the page sideways (or the arrow keys) turns
to the other lab, and "Hide these tabs" removes them for good.

## Locally

```bash
python3 test_tophub.py          # the rules
python3 tophub.py once          # one cycle: gather, read, review; prints a summary
python3 tophub.py serve         # http://127.0.0.1:8080/, a cycle every hour
```

## Licence

MIT, see [LICENSE](LICENSE). The Manrope letters baked into `brand/og-kit.bin` are under the SIL Open Font Licence.
