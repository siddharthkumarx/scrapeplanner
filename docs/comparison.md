# How scrapeplanner compares with Wappalyzer, wafw00f and extruct

| | scrapeplanner | Wappalyzer, BuiltWith | wafw00f | extruct | By hand in browser devtools |
|---|---|---|---|---|---|
| Recommends a collection method | Yes, cheapest first | No | No | No | Yes, by judgement |
| Estimates requests and time for N records | Yes | No | No | No | No |
| Names the platform | 28 platforms and frameworks | Far more technologies (their main job) | No | No | When you recognise it |
| Tries the platform's public feeds | Yes, each once | No | No | No | If you know them |
| Reads structured data | JSON-LD, microdata | No | No | JSON-LD, microdata, RDFa, microformats, OpenGraph | Yes |
| Names the anti-bot vendor | Yes, from ordinary requests | Some, as a technology | Yes, more vendors, by sending probe requests | No | Sometimes |
| Runs as | CLI | Browser extension, web service | CLI | Python library | Your browser |
| Licence | MIT | Proprietary | BSD-3-Clause | BSD-3-Clause | |

Wappalyzer and BuiltWith are the better fit to profile a site's full technology stack,
wafw00f to identify a web application firewall, and extruct to extract every structured-data
format. scrapeplanner combines the parts of each that decide how to collect the data, within
10 polite requests.

## And scrapewatch?

scrapeplanner runs once, before you write a scraper, and tells you how to collect the data.
[scrapewatch](https://pypi.org/project/scrapewatch/) runs with the scraper afterwards and
checks every run.
