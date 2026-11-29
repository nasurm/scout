# Briefings out of spam: Resend + DNS

Today briefings and sign-in codes go out through a personal Gmail account (the deploy log says
"Briefings email through Gmail"), and `nassirmajed.sa` has no SPF, DKIM or DMARC records. Mail providers
treat that as a likely spammer. These steps send from Nextfit's own address, proven by DNS.

**Where things are:** the domain is registered at **Wojod**, but its nameservers are **Vercel**
(`ns1.vercel-dns.com`, `ns2.vercel-dns.com`), so every DNS record (including the A record that points
`nextfit.nassirmajed.sa` to the OCI server, 145.241.152.130) is managed in **Vercel**. Wojod needs no change.
The OCI server needs no change either: email is sent by Resend, not by the server.

Time: about 20 minutes of clicking, then up to a few hours for DNS to verify.

## 1. Create the Resend account

1. Sign up at <https://resend.com> (free plan: 3,000 emails a month, at most 100 a day).
2. **Domains → Add domain** → enter `nextfit.nassirmajed.sa` (a subdomain keeps the main site's
   reputation separate). Region: **Ireland (eu-west-1)**, the closest to Saudi Arabia.
3. Resend shows three records. Keep that page open.

## 2. Add the records in Vercel

Vercel → your team → **Domains** → `nassirmajed.sa` → **DNS Records** → **Add**. Vercel's *Name* is relative
to `nassirmajed.sa`, so drop the `.nassirmajed.sa` ending Resend shows.

| Type | Name (in Vercel) | Value | Priority |
|---|---|---|---|
| MX  | `send.nextfit` | `feedback-smtp.eu-west-1.amazonses.com` (copy Resend's exact value) | 10 |
| TXT | `send.nextfit` | `v=spf1 include:amazonses.com ~all` (copy Resend's exact value) | |
| TXT | `resend._domainkey.nextfit` | the long `p=MIGf…` value from Resend (DKIM) | |
| TXT | `_dmarc` | `v=DMARC1; p=none; adkim=r; aspf=r;` | |

The last one (DMARC) is not from Resend: add it yourself. Start with `p=none`; after two to four weeks of
clean sending, change it to `p=quarantine`.

## 3. Verify and make a key

1. Back in Resend, press **Verify DNS records**. It turns green within minutes to a few hours.
2. **API Keys → Create API key**: permission *Sending access*, domain `nextfit.nassirmajed.sa`. Copy it once.

## 4. Give the key to the deploy

GitHub → `nasurm/scout` → **Settings → Secrets and variables → Actions** (put them where the other secrets
such as `GMAIL_USER` already are: repository secrets or the `production` environment).

| Secret | Value |
|---|---|
| `RESEND_API_KEY` | the key from step 3 |
| `EMAIL_FROM` | `Nextfit <briefing@nextfit.nassirmajed.sa>` |
| `EMAIL_REPLY_TO` | optional: the inbox where replies should go (your Gmail is fine) |

Nextfit prefers Resend as soon as `RESEND_API_KEY` and `EMAIL_FROM` exist; the Gmail secrets can stay.

## 5. Redeploy and check

1. **Actions → Deploy → Run workflow**. The log of *Start and health check* should now say
   **"Briefings email through Resend."**
2. **Actions → Ops → Run workflow → preview-briefing**.
3. In Gmail, open the preview → **⋮ → Show original**. You want **SPF: PASS**, **DKIM: PASS** and
   **DMARC: PASS**.

## Keeping it out of spam

- Ask early subscribers to reply once or add the sender to their contacts (the footer asks too).
- Send steadily rather than in bursts; the free plan's 100 a day is plenty while the list is small.
- Watch [Google Postmaster Tools](https://postmaster.google.com) for `nextfit.nassirmajed.sa` (verify it
  with one more TXT record in Vercel) to see spam rate and reputation.
- Gmail decides between Primary and Promotions on its own; authentication, steady sending and people who
  open and reply are what move it.
