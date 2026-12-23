import { defineConfig } from "vite";

const siteUrl = process.env.VITE_SITE_URL?.replace(/\/+$/, "");

function publicSiteMetadata() {
  return {
    name: "public-site-metadata",
    transformIndexHtml(html) {
      if (!siteUrl) return html;
      return html.replace(
        "</head>",
        `  <link rel="canonical" href="${siteUrl}/">\n` +
          `  <meta property="og:url" content="${siteUrl}/">\n` +
          "</head>"
      );
    },
    generateBundle() {
      this.emitFile({
        type: "asset",
        fileName: "robots.txt",
        source: [
          "User-agent: *",
          "Allow: /",
          ...(siteUrl ? [`Sitemap: ${siteUrl}/sitemap.xml`] : []),
          "",
        ].join("\n"),
      });

      if (siteUrl) {
        const pages = ["", "privacy.html", "terms.html"];
        const urls = pages
          .map((page) => `  <url><loc>${siteUrl}/${page}</loc></url>`)
          .join("\n");
        this.emitFile({
          type: "asset",
          fileName: "sitemap.xml",
          source:
            '<?xml version="1.0" encoding="UTF-8"?>\n' +
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' +
            `${urls}\n</urlset>\n`,
        });
      }
    },
  };
}

export default defineConfig({
  base: "./",
  plugins: [publicSiteMetadata()],
  build: {
    outDir: "dist",
    emptyOutDir: true,
    rollupOptions: {
      input: {
        main: "index.html",
        privacy: "privacy.html",
        terms: "terms.html",
      },
    },
  },
});
