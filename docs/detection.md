# What scrapeplanner detects, and how it picks a method

## Why plan before you scrape

Most of the time lost on a scraping job goes into the wrong method: a browser fleet for a
store that publishes `products.json`, CSS selectors for a job board with a public API, or a
week of work on a site that blocks every automated request anyway. Those answers are usually
on the first page.

In the battle run of 12 Dec 2026 ([`battle-2026-12-12`](../proof/runs/battle-2026-12-12.json),
version 0.2.0) scrapeplanner sent 3,402 requests to the 810 public pages it reached, never
more than its cap of 10 on a page. On the webscraper.io practice store (run
[`009-practice`](../checks/results/009-practice/), 8 Dec 2026) it found Product records in
microdata: about 334 requests for 1,000 products, against 1,008 for page-by-page HTML.

## What it looks at

| Check | What it looks at | Why it matters |
|---|---|---|
| robots.txt and sitemaps | Rules for every path the plan would use, crawl-delay, request-rate; one sitemap or sitemap index (URL count, newest `lastmod`) | Decides what may be collected at all, the minimum delay, and how detail URLs can be found without crawling |
| Platform | Headers, cookies, generator tags, asset paths, the page URL: Shopify, WooCommerce, Magento 2, BigCommerce, Salesforce Commerce Cloud, Greenhouse, Lever, Ashby, CKAN, Socrata, Wix, Squarespace, Webflow, WordPress, Drupal, Hugo, Sphinx, Docusaurus, Next.js, Nuxt, Gatsby, Remix, SvelteKit, Astro, Angular, React, Vue, Lit | The platform says which public feeds exist and which page structure to expect |
| Public feeds and APIs | Shopify `/products.json` and `/products/<handle>.js`, WooCommerce Store API, WordPress REST, Greenhouse / Lever / Ashby job-board APIs, CKAN `package_search`, RSS / Atom / JSON feeds linked from the page; each is requested once and its shape checked | A working feed is usually the cheapest and most stable source, often all records in one or a few requests |
| Structured data | JSON-LD and microdata: Product, Offer, JobPosting, Article, Event, Recipe, LocalBusiness, ItemList and more, with which key fields are filled | Clean, typed fields straight from the HTML, no selectors to maintain |
| Embedded state | `__NEXT_DATA__`, Next.js flight data, Nuxt state, Apollo / Redux state, large `application/json` scripts | The full data model behind a page, often richer than what is shown |
| Raw HTML or browser | Visible text without JavaScript, empty app shells (`#root`, `#__next`), `<noscript>` warnings | Whether a plain HTTP client is enough or a headless browser is needed |
| Anti-bot vendor (detection only) | Headers, cookie names and block-page markers of Cloudflare, Akamai, DataDome, HUMAN/PerimeterX, Imperva, Kasada, AWS WAF, and a site's own CAPTCHA page; CDN-only vs bot management vs challenge | Sets a slower rate, caps requests per day, or says "not a fit". It never explains how to get past them |
| The plan | Methods cheapest first, polite rate, requests and hours for N records, risks, next steps | The decision you need before writing a scraper |

## How accurate is platform detection?

In the battle run of 12 Dec 2026 ([`battle-2026-12-12`](../proof/runs/battle-2026-12-12.json),
version 0.2.0), on the 442 decided pages where the tool or the browser load named a platform,
the two agreed on 410 (92.8%, 95% interval 90.0 to 94.8%), measured on the pages the rules
were written from. Pages with no public marker are reported as `unknown` rather than
guessed.

## How it picks a scraping method

1. **Method ladder.** Feed / API → structured data → embedded JSON → HTML → browser. The
   first method that works and can reach all N records is recommended. A feed that only
   holds the latest entries (an RSS feed of 24 posts) is listed but marked partial.
2. **Polite rate.** At least 1 second between requests; more if robots.txt asks for it
   (`Crawl-delay`, `Request-rate`). With bot management in front of the site, or after a 429
   during the run, 5 seconds and at most 5,000 requests a day. One request at a time.
3. **Request estimate.** Pages needed for N records at the method's page size (250 per
   Shopify `products.json` page, 100 per WooCommerce or WordPress page, 1,000 per CKAN
   page, the records seen per listing page for structured data), plus the sitemap files
   needed to find detail pages. Time is requests × delay. When a feed reports its total, the
   estimate stops there.

The rules and thresholds are in [docs/architecture.md](architecture.md) and the
reasons behind them in [docs/decisions.md](decisions.md).
