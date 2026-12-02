# Nextfit launch kit: getting found by search engines, AI assistants and people

The site already does its part: `robots.txt` welcomes Google, Bing, Apple, GPTBot, OAI-SearchBot, ClaudeBot and
PerplexityBot. `/sitemap.xml` lists ~3,800 reviewed pages with `lastmod`, and `/llms.txt`, `/feed.xml`, canonical URLs,
Open Graph tags and JSON-LD are all served. Every crawler gets a 200.

What's missing is that nobody has pointed anything at it yet. There are no search consoles, no links in and no launch.
The steps are in order of impact.

## 1. Search consoles — done 2026-12-03

Google: Domain property `nextfit.dev`, verified by the `google-site-verification=…` TXT record on `@` in Cloudflare
(keep that record, or the verification is lost); sitemap submitted. Bing: imported from Search Console; sitemap and
`/feed.xml` submitted. The steps below are kept for reference.

1. **Google Search Console**: add a *Domain* property for `nextfit.dev` and verify it with the DNS TXT record (in
   Cloudflare). Under *Sitemaps*, submit `https://nextfit.dev/sitemap.xml`. Under *URL inspection*, request indexing for
   `/`, `/skills` and two or three `/t/…` pages. This also covers Gemini and AI Overviews, which use Google's index.
2. **Bing Webmaster Tools**: sign in, choose *Import from Google Search Console* (no second verification), and
   submit the sitemap. **This matters most for AI**: ChatGPT search, Microsoft Copilot and DuckDuckGo draw on Bing's
   index, and Perplexity partly does.
3. **IndexNow** is automatic once this change is deployed. After each hourly cycle the server pings
   `api.indexnow.org` with the pages reviewed since the last ping, which reaches Bing, Yandex, Naver, Seznam and Yep.
   The first ping sends the main pages and the 10,000 best reviews. The key is public by design and is served at
   `/<key>.txt`. Check it in Bing Webmaster Tools → *IndexNow* a day after the deploy.

Expect Bing to pick the site up within days and Google within 1–4 weeks. AI assistants that search the web live
(ChatGPT, Perplexity, Claude, Copilot) can cite it as soon as their search index has it. Being "known" by a model's
training data takes months, and nothing can speed that up.

## 2. Links in (search engines rank on these; there are none yet)

- **The GitHub repo is private**, and its description still says "Discovery Shelf". A private repo gives no link and
  no stars. Making it public would be the single biggest link source: a `nextfit.dev` homepage link on GitHub, plus
  topics such as `open-source`, `github-trending`, `huggingface`, `ai-tools`, `developer-tools`, `curated-list`,
  `self-hosted`. Before you do it, check the git history for secrets (CI already runs gitleaks on every push) and
  decide whether `admin.html` and the ops workflow should be visible.
- **The README badge** (new): `https://nextfit.dev/badge/<id>.svg` shows a project's verdict, for example
  `[![Nextfit: Worth it](https://nextfit.dev/badge/gh:firecrawl/firecrawl.svg)](https://nextfit.dev/p/gh:firecrawl/firecrawl)`.
  Every maintainer who adds it puts a link to Nextfit in a GitHub README. Today nobody can find it, because
  no page offers it yet. A small "Add this badge to your README" box on `/p/<id>` pages for *Worth it* projects would
  change that, but it changes an existing page, so it is your call.
- Do **not** open issues or PRs on other people's repos to announce their review: GitHub treats that as spam and it
  burns the domain's reputation.

## 2b. Being inside AI assistants and on GitHub (built 2026-12-03; these steps need your accounts)

**MCP server** at `https://nextfit.dev/mcp`. Anyone can add it today: Claude (Settings → Connectors → Add custom
connector → that URL), Claude Code (`claude mcp add --transport http nextfit https://nextfit.dev/mcp`), Cursor, VS Code and
ChatGPT developer mode. To be listed where people look for servers:

1. **Official MCP Registry** (feeds VS Code, GitHub's MCP list and others): install `mcp-publisher`
   (https://github.com/modelcontextprotocol/registry), run `mcp-publisher init` in this repo, and choose a remote server at
   `https://nextfit.dev/mcp`. Prove you own the `dev.nextfit` namespace with the CLI's DNS login (`mcp-publisher login dns`, following its
   README). It means one TXT record in Cloudflare, like the Google one. Then run `mcp-publisher publish`.
2. **Smithery**, **mcp.so**, **PulseMCP** and **Glama**: submit the URL on each site's form.
3. Post it once: "Ask Claude/ChatGPT which open-source tool to use, with Nextfit's verdicts", with a short screen recording.

**Browser extension** in `extension/`: publish it to the Chrome Web Store ($5 once) and Edge Add-ons (free). The
listing text and the privacy answers are in `extension/README.md`. The store wants a privacy policy URL, so
`/privacy` needs a line about the extension first.

**Share cards** need nothing: every `/p/` link shared on X, LinkedIn, WhatsApp or Slack now shows that project's own card.
The first share of a project in each app may still show the old cached card for a while.

**Spotted early** (`/early`) grows by itself. Once it lists a few big climbers, it's the story to pitch: "Nextfit rated
these Worth it when they had a few hundred stars."

## 3. Launch posts (drafts: post them yourself, one community a day, and answer every comment for the first hours)

### Hacker News (Show HN), Tuesday–Thursday, 14:00–16:00 UTC

> **Show HN: Nextfit – every new GitHub repo and Hugging Face model, reviewed hourly with a verdict**
>
> I kept missing useful new open-source projects, and reading a hundred READMEs a week wasn't working. Nextfit
> watches 60 GitHub topics and Hugging Face's trending models, datasets and Spaces every hour. For each one it writes what it does, who it's for,
> what running it takes (hardware, licence, upkeep), and a verdict: Worth it, Maybe or Not worth it.
>
> The reviews are written by an LLM, then checked by hard rules: "Worth it" needs a licence, a push in the last six
> months and medium or high confidence. A repo with an OpenSSF Scorecard below 3 is capped at Maybe, and so are models
> over 100B parameters. Fake "free download" repos and forks are filtered out. Each card has a "try it locally" command
> copied only from lines the README really contains.
>
> There's an open JSON API (CORS *), an RSS feed and an optional email briefing. No account is needed to browse.
> It's in English and Arabic.
>
> https://nextfit.dev — I'd love to hear where the verdicts are wrong.

### Reddit (read each sub's self-promotion rules first; lead with the thing, not the pitch)

- **r/LocalLLaMA**: "I built a page that reviews every trending Hugging Face model hourly: size, hardware it needs,
  licence, an `ollama run` line for GGUFs, and a verdict." Link `/t/ai`.
- **r/selfhosted**: "New self-hostable projects from GitHub, each with a Docker Compose line and an upkeep verdict."
  Link `/t/ops` or the self-hosting topic page.
- **r/opensource**, **r/SideProject**: the general story, with a link to `/`.

### Product Hunt

Tagline: *New open-source tools and AI models, reviewed every hour.* Gallery: the OG image, a card, `/skills`, and
the briefing email. Launch at 00:01 Pacific, and line up a few people to comment honestly on day one.

### X / LinkedIn, weekly and repeatable

"This week's 5 *Worth it* finds on Nextfit". Pick from `/api/feed?verdict=worth&sort=rising`, one line each with the
`/p/` link, and tag the maintainers, who often repost. The Arabic version of the same post reaches an audience
almost no English-only competitor serves.

### Newsletters that take submissions

Console.dev (devtools), Changelog News, TLDR. Send the one-paragraph HN text.

## 4. Watch

- Search Console / Bing: pages indexed, top queries.
- Server logs: hits from `GPTBot`, `OAI-SearchBot`, `ClaudeBot`, `PerplexityBot` and referrers from `chatgpt.com`,
  `perplexity.ai`.
- `/health` → `worded` keeps climbing. Each new review is a new page that can rank.

## A risk to keep in mind

Google's spam policy targets "scaled content", meaning many AI-written pages with little added value. Nextfit's pages
carry real added value (rules, scores, commands, outside signals), and the sitemap only lists fully reviewed projects,
which is right. Keep it that way: don't add thin quick-card pages to the sitemap, and keep each review's facts checkable.
