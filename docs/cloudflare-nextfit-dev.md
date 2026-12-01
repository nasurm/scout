# nextfit.dev on Cloudflare

Nextfit now lives at **https://nextfit.dev**. The app runs where it always did (one container on the OCI server,
`145.241.152.130`, behind Caddy in oci-edge). Cloudflare only holds the DNS.

`nextfit.nassirmajed.sa`, `scout.nassirmajed.sa`, `tophub.nassirmajed.sa` and `www.nextfit.dev` all send a permanent
redirect (301) to the same path on `https://nextfit.dev`, so old links, bookmarks and old briefing emails keep working.

## 1. DNS records (Cloudflare → nextfit.dev → DNS → Records → Add record)

| Type | Name | Content | Proxy status | TTL |
|---|---|---|---|---|
| A | `@` (nextfit.dev) | `145.241.152.130` | **DNS only** (grey cloud) | Auto |
| A | `www` | `145.241.152.130` | **DNS only** (grey cloud) | Auto |
| CAA | `@` | `0 issue "letsencrypt.org"` | — | Auto |
| CAA | `@` | `0 issue "zerossl.com"` | — | Auto |

Why grey cloud: Caddy gets its certificate with the **TLS-ALPN** challenge on port 443 (port 80 challenges are turned
off in oci-edge). With the orange cloud on, Cloudflare answers on 443 instead of Caddy, the challenge fails, and the site
has no certificate. Keep both records **DNS only**. (The CAA records are optional; they say only Caddy's two certificate
authorities may issue for the domain. Leave them out if you add another service later that needs a different CA.)

Leave the old `nextfit` record in **Vercel** (`nassirmajed.sa` → DNS Records, pointing at `145.241.152.130`) as it is:
that record is what makes the redirect from the old address work.

## 2. Cloudflare settings (only matter if you ever turn the orange cloud on)

With DNS only they do nothing, so there is nothing to change now. If you later want Cloudflare's proxy in front:

- SSL/TLS → Overview → **Full (strict)** (never *Flexible*: it loops redirects with Caddy).
- Caddy can no longer renew with TLS-ALPN behind the proxy, so first switch the `nextfit.dev` block in the Caddyfile
  to a Cloudflare Origin Certificate (`tls /etc/caddy/origin.pem /etc/caddy/origin.key`) or to the DNS challenge.

## 3. Deploy order

1. Add the DNS records above and wait until `nslookup nextfit.dev` returns `145.241.152.130`.
2. Deploy **oci-edge** (the Caddyfile serves `nextfit.dev` and redirects the old addresses). Caddy fetches the new
   certificate on the first request.
3. Deploy **scout** (pages, link previews, sitemap and briefing links now say `https://nextfit.dev`).
4. Check: `https://nextfit.dev` opens; `https://nextfit.nassirmajed.sa/p/anything` lands on `https://nextfit.dev/p/anything`.

`.dev` is on the HSTS preload list, so browsers only ever open it over HTTPS; the certificate must be in place before you
share the link.

## 4. Email

Briefings send from `Nextfit <briefing@nextfit.dev>` (the GitHub secret `EMAIL_FROM`) through Resend, where
`nextfit.dev` is a domain of its own (Tokyo region, like the old one). Its records in Cloudflare, all **DNS only**:

| Type | Name | Content | What for |
|---|---|---|---|
| TXT | `resend._domainkey` | `p=MIGfMA0…QIDAQAB` (the DKIM key Resend shows) | DKIM |
| CNAME | `send` | `send.forge.rmta.net` | SPF / sending |
| CNAME | `rsend` | `rsend-apne1.forge.rmta.net` | return path |
| TXT | `_dmarc` | `v=DMARC1; p=none;` | DMARC (tighten to `p=quarantine` after a few clean weeks) |

Resend's receiving MX (`@` → `receive-apne1.forge.rmta.net`) is left out: nothing reads mail sent to @nextfit.dev.
`nextfit.nassirmajed.sa` stays verified in Resend, so it can go back to `EMAIL_FROM` at any time.
