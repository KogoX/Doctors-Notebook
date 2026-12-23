# Doctor's Notebook public website

This is a standalone, responsive website for the public app overview, install
prompt, Privacy Policy, and Terms of Service. Its semantic page content is
present in the original HTML so search crawlers can read it without running
JavaScript.

## Run locally

```powershell
npm install
npm run dev
```

## Configure before public launch

1. Add the final Google Play listing URL to `src/config.js`. The install panel
   then links directly to the listing and generates its QR code locally in the
   browser using the `qrcode` package. While the URL is blank, install actions
   display the "coming soon" state and no misleading QR is shown.
2. Set `VITE_SITE_URL` to the final HTTPS website origin when building. For
   example, in PowerShell:

   ```powershell
   $env:VITE_SITE_URL = "https://your-public-domain.example"
   npm run build
   ```

   The production build then includes canonical and Open Graph URLs on the
   landing page, `robots.txt`, and a sitemap containing the landing, privacy,
   and terms pages. Without a domain, the build omits canonical URLs and the
   sitemap rather than publishing placeholder URLs.
3. Review and complete `privacy.html` and `terms.html` with the actual
   operator identity, hosting and email providers, privacy contact, retention
   and security practices, jurisdictions, and any required legal terms. The
   included copy reflects current application behavior but is a draft, not
   legal advice or a compliance certification.
4. Update landing-page availability and supported-platform copy when the
   Google Play release is live. Check all public claims against the actual
   production app and backend.

## Build and preview

```powershell
npm run build
npm run preview
```

Deploy the contents of `dist/` to a static HTTPS host. Add the production
domain to Google Search Console and submit `/sitemap.xml` after configuring
`VITE_SITE_URL`. Search indexing is controlled by Google and is not
guaranteed.
