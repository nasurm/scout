# Nextfit for GitHub & Hugging Face (browser extension)

On a GitHub repo or a Hugging Face model, dataset or Space, a small floating pill in the bottom-right corner shows
Nextfit's verdict (Worth it, Maybe or Not worth it). Clicking it opens the reason, the setup effort and licence, and a
link to the full review on nextfit.dev. Projects Nextfit hasn't reviewed get a dimmed "Not reviewed" pill that links to
nextfit.dev, where opening it starts a review. The × hides the pill on that project for the rest of the session.

Chrome, Edge, Brave, Arc and Opera (Manifest V3). No settings, no account.

## Try it locally

1. Open `chrome://extensions` (or `edge://extensions`) and switch on **Developer mode**.
2. **Load unpacked** → choose this `extension` folder.
3. Open any repo, for example https://github.com/firecrawl/firecrawl.

## Publish

Make the zip from this folder:

```powershell
Compress-Archive -Path extension\* -DestinationPath nextfit-extension.zip -Force
```

- **Chrome Web Store**: https://chrome.google.com/webstore/devconsole (one-time $5 developer fee) → New item → upload
  the zip.
- **Edge Add-ons**: https://partner.microsoft.com/dashboard/microsoftedge (free) → the same zip.

Store listing:

- **Category**: Developer Tools.
- **Short description**: See Nextfit's verdict (Worth it, Maybe or Not worth it) on GitHub repos and Hugging Face models.
- **Screenshots** (1280×800): a repo page with the pill closed, the same page with the card open, and a Hugging Face model.
- **Single purpose**: Shows Nextfit's review of the GitHub or Hugging Face project open in the current tab.
- **Host permission justification**: `nextfit.dev` only, to fetch the review of the open project.
- **Data use**: the extension sends only the open project's id (such as `gh:owner/repo`) to nextfit.dev, with no cookies and
  no page address. It stores nothing and collects no personal data. The store's privacy form asks you to declare
  "website content": it is not collected. Before submitting, add a line about the extension to
  https://nextfit.dev/privacy, because the store asks for a privacy policy URL.

## How it works

- `content.js` reads the project from the address (GitHub `owner/repo`; Hugging Face `owner/model`, `datasets/…`,
  `spaces/…`). It draws the pill in a closed shadow root, so the site's styles never reach it, and it checks the
  address once a second because both sites change pages without reloading.
- `background.js` asks `https://nextfit.dev/api/item?id=…` for the review. It keeps answers for an hour, and only
  accepts ids that look like `gh:`, `hf:`, `hfd:` or `hfs:` followed by `owner/name`.
- `/api/item` also matches an id regardless of case, because links on GitHub don't always match the catalog's capitalisation.
