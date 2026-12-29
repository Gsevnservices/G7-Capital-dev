# Moving the website to Cloudflare Pages

**Prepared 29 December 2026. Nothing in this file has been applied.** Pallav does the DNS part by hand.

| | Now | After |
|---|---|---|
| Live site | GitHub Pages, repo `G7-Capital` | Cloudflare Pages project `g7-site` |
| Dev site | GitHub Pages, repo `G7-Capital-dev` | Cloudflare Pages project `g7-site-dev`, `https://g7-site-dev.pages.dev` |
| DNS | Hostinger (`ns1.dns-parking.com`, `ns2.dns-parking.com`) | Cloudflare, free plan |
| Domain owner account | Hostinger | Hostinger (unchanged, keep renewing it there) |

---

## 1. DNS records

### What is publicly visible today

| Type | Name | Value | After the move |
|---|---|---|---|
| A | `@` | `185.199.108.153` | Replaced in step D |
| A | `@` | `185.199.109.153` | Replaced in step D |
| A | `@` | `185.199.110.153` | Replaced in step D |
| A | `@` | `185.199.111.153` | Replaced in step D |
| CNAME | `www` | `gsevnservices.github.io` | Replaced in step D |
| TXT | `@` | `google-site-verification=obh0lDe0lp8s8-PyX8qkwaHnE4otmPcWYedv7zDpfpY` | **Keep** |
| TXT | `_dmarc` | `v=DMARC1; p=none;` | **Keep** |

### What was looked for and not found

| Kind | Names tried | Meaning |
|---|---|---|
| MX (receiving mail) | `@`, `send` and common names | The domain cannot receive email today |
| SPF | TXT on `@` and `send` | None |
| DKIM | `resend`, `default`, `google`, `k1`, `dkim`, `hostingermail-a/b/c`, `hostingermail1` | None found |
| Resend | `send` (MX and TXT), `resend._domainkey` | **None found. Resend does not look set up for this domain**, so Scout's emails from this domain would not be trusted |
| Others | AAAA, CAA, DS (DNSSEC), `mail`, `ftp`, `autodiscover`, `go`, `api` | None |

A public lookup only finds names you ask for. **The Hostinger list decides.** Every record in Hostinger that is missing from the first table must be added to it here before step C.

### What Cloudflare will import

Cloudflare scans for common names and usually finds `@` and `www`. It can miss `_dmarc`, `send`, `resend._domainkey` and other unusual names. So compare line by line and add what is missing by hand.

---

## 2. Click by click

### A. Before you start
1. Check that both website tests passed on `g7-site` and `g7-site-dev`.
2. In Hostinger: **Domains > gsevnservices.in > DNS / Nameservers**. Take a screenshot of every record, including the bottom of the list. Also write down the two nameservers: `ns1.dns-parking.com` and `ns2.dns-parking.com`.
3. On the same screens, check that **DNSSEC** is off. It looks off from outside. If it is on, turn it off and wait 24 hours.

### B. Add the domain to Cloudflare (visitors notice nothing)
1. Go to `dash.cloudflare.com` and sign in to the account that already holds the Scout servers.
2. Choose **Add a domain** (it may say **Onboard a domain**). Type `gsevnservices.in`. Keep the option that scans for DNS records. Continue.
3. Choose the **Free** plan.
4. On the records page, compare with your screenshot, line by line. For each missing record press **Add record** and copy type, name, value and, for MX, the priority.
5. For the four `A` records and `www`, click the orange cloud so it turns grey (**DNS only**). The site then keeps working from GitHub exactly as now.
6. TXT, MX and mail records are always grey.
7. Continue. Cloudflare shows **two nameservers**. Copy them exactly.

### C. Change the nameservers at Hostinger
1. Hostinger: **Domains > gsevnservices.in > DNS / Nameservers > Change Nameservers**.
2. Choose **Change nameservers** (your own). Remove the two old ones. Paste the two from Cloudflare. Save.
3. Do not delete the records at Hostinger. They are the way back.
4. In Cloudflare press **Check nameservers now**. Wait for the email saying the domain is **Active**. Usually under an hour, at most 24 to 48 hours. The site works the whole time because both sides hold the same records.
5. Open `https://gsevnservices.in` and one Scout page. Both must look as before.

### D. Connect the domain to g7-site (a few minutes)
1. Cloudflare: open the domain > **DNS > Records**. Check `_dmarc` and the Google record are there.
2. **Workers & Pages > g7-site > Custom domains > Set up a custom domain**.
3. Type `gsevnservices.in`, **Continue**, then **Activate domain**. Cloudflare creates the record itself. If it says a record already exists: open **DNS > Records** in a second tab, delete only the four `185.199...` A records, go back and activate at once.
4. Do the same for `www.gsevnservices.in`. If it complains, delete only the `www` record that points to `gsevnservices.github.io`.
5. Wait until both say **Active**.
6. Domain > **SSL/TLS > Edge Certificates**: turn on **Always Use HTTPS**.
7. Domain > **Security > Settings** (or **Scrape Shield**): turn **Email Address Obfuscation** off, and leave **Bot Fight Mode** and **Rocket Loader** off. They add scripts to our pages.
8. To keep sending `www` to the main address, as today: domain > **Rules > Templates > Redirect from WWW to root > Deploy**.
9. Test: `https://gsevnservices.in`, `https://www.gsevnservices.in`, the Scout landing page, a login, and `https://gsevnservices.in/CLAUDE.md` (must say the page doesn't exist).

### E. Wait one week
Leave GitHub Pages on and both repos public for a week. Until then going back takes minutes. After step F it can take a day.

### F. Turn GitHub Pages off and make the repos private
Do the dev repo only after section 3 is applied and login works on `https://g7-site-dev.pages.dev`.

For `G7-Capital`, then for `G7-Capital-dev`:
1. GitHub > the repo > **Settings > Pages**. For `G7-Capital`: remove the **Custom domain** first.
2. Next to "Your site is live", open the **...** menu > **Unpublish site**.
3. **Settings > General > Danger Zone > Change visibility > Make private**. Confirm.
4. Open the old `gsevnservices.github.io` address. It must give 404.

Going private does not take back what was already public. Copies and forks made earlier stay out there.

---

## 3. Prepared changes for the dev address (NOT applied)

### Server file, two places
1. Which websites the dev server accepts. `CORS_DEV` becomes:
   ```js
   const CORS_DEV = ['https://gsevnservices.github.io', 'https://g7-site-dev.pages.dev'];
   ```
   After step F, remove the `github.io` address.
2. Where password-reset links point, in `resetBaseUrl`. Without this, a reset asked for on the new dev address links to the **live** site. Add above the last `return`:
   ```js
   if (origin === 'https://g7-site-dev.pages.dev') return origin;
   ```
   On the prod server this line does nothing harmful: prod does not accept that website.

### `wrangler.toml`, under `[env.dev.vars]` (links in emails and QR codes)
```toml
SITE_URL = "https://g7-site-dev.pages.dev"
```

### `assets/env.js`
**No change needed.** Only `gsevnservices.in` and `www.gsevnservices.in` use the prod server; every other address, including `pages.dev`, uses the dev server. The same rule sits in `scout/r.html`, `scout/my-data.html` and `scout/my-details.html`. `assets/page-guard.js` hides every other address from search engines.

### Tests and notes that name the old dev address
`tests/dom-checks.spec.js`, `tests/e2e-journey.spec.js`, `scripts/test-billing-fixes.mjs`, `scripts/test-free-layout.mjs`, `scripts/test-free-redact.mjs`, `scripts/test-new-device.mjs`, `scripts/test-paid-lockout.mjs`: change `https://gsevnservices.github.io/G7-Capital-dev` to `https://g7-site-dev.pages.dev`. Also the "Dev site URL" rule in `CLAUDE.md`.

### `docs/LAUNCH.md`
- Checklist: "`gsevnservices.in` DNS pointing to GitHub Pages (or Hostinger)" becomes "`gsevnservices.in` connected to the Cloudflare Pages project `g7-site`".
- Section 7: the `go` record is made by adding the Custom Domain to the server; the domain must be on Cloudflare first.
- Section 10: remove "put the push address back" and `git push prod main`. Publishing no longer uses the prod repo.
- Section 10b, new text: "The live site is the Cloudflare Pages project `g7-site`. Only `scripts/build-site.mjs` makes the folder that is published. It copies site files only and stops if a private file appears."
  ```bash
  # Dev site
  node scripts/build-site.mjs dev main && source .env.local && npx wrangler pages deploy dist/g7-site-dev --project-name g7-site-dev --branch main
  # Live site: ONLY when Pallav says "publish the live site"
  node scripts/build-site.mjs prod main && source .env.local && npx wrangler pages deploy dist/g7-site --project-name g7-site --branch main
  ```
- Prod vs dev table: dev `SITE_URL` becomes `https://g7-site-dev.pages.dev`.
- Risk 3 (CORS): the dev address is `https://g7-site-dev.pages.dev`. Risk 3b: the page rules are now real headers too, and other sites can no longer frame our pages.

### Security header to raise later
HSTS is 1 day while going back must stay easy. After two quiet weeks on Cloudflare, set `max-age=31536000` (one year) in `scripts/build-site.mjs`.

### Order to apply
Server file and `wrangler.toml` > tests > code check > dev deploy > publish the dev site > test login and password reset on the new address.

---

## 4. Going back

| When | What to do | How long |
|---|---|---|
| After B | Nothing. Remove the domain from Cloudflare if you like | None |
| After C | Hostinger: put back `ns1.dns-parking.com` and `ns2.dns-parking.com` | The site stays up; the switch can take up to 48 hours |
| After D: the new site has a fault | Cloudflare > `g7-site` > **Deployments** > an earlier one > **... > Rollback** | About a minute |
| After D: back to GitHub | `g7-site` > **Custom domains**: remove both. Then **DNS > Records**: delete what is left for `@` and `www`, and add the four A records and the `www` CNAME from section 1, all **grey cloud** | Minutes |
| After F | Make `G7-Capital` public again > **Settings > Pages** > branch `main`, folder `/ (root)` > custom domain `gsevnservices.in` > then the row above > tick **Enforce HTTPS** | Up to a day, for the certificate |

**If email stops working after C:** compare the MX and TXT records in Cloudflare with the Hostinger screenshot, and add what is missing.
