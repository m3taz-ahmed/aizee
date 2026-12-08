# Common findings checklist, ranked by how often they showed up

We went back through the records of 29 companies we audited or advised, from a one-person consultancy to large, well-known platforms. This is what we found, most frequent first. The count is how many of the 29 clearly showed the finding in our records. It is a floor: not every audit checked every item.

Run down this list on your own site before anything else.

|   # | Finding                                                                                                          | Companies | Check                                                                                                                             |
| --: | ---------------------------------------------------------------------------------------------------------------- | --------: | --------------------------------------------------------------------------------------------------------------------------------- |
|   1 | Named far less when the buyer describes the problem than when they use the category's words                      |        16 | Ask 20 questions in your category's words and 20 in your buyer's words, with category words banned. Compare.                      |
|   2 | Wrong facts in AI answers that come from your own pages                                                          |        13 | Ask engines your price, plans, limits, certifications. Search your own site for the wrong version.                                |
|   3 | Crawler or indexing problems that robots.txt does not show                                                       |        13 | Fetch key pages as each AI crawler. Check status, `X-Robots-Tag`, canonical, JavaScript-only text, bot challenges, staging hosts. |
|   4 | Most answers to buyer-words questions name no product at all                                                     |         8 | Count answers that name nobody. Rank those questions as your content order.                                                       |
|   5 | Name collision: engines mix you up with another company, a phrase, or your old name                              |         8 | Ask "what is [name]?" on four engines. Read who they describe.                                                                    |
|   6 | Missing from the third-party pages AI cites most                                                                 |         7 | List cited third-party pages, fetch them, search for your name.                                                                   |
|   7 | Cited but not named: engines read your page and leave your name out                                              |         6 | Count answers that cite your domain without naming you. Name yourself in the first sentence of those pages.                       |
|   8 | Engines describe your old product or old positioning                                                             |         6 | Read how answers frame you. Fix titles, meta, schema, llms.txt, About.                                                            |
|   9 | No plain price in text, or no pricing page                                                                       |         6 | Can a crawler read your price without JavaScript? Is there Offer schema?                                                          |
|  10 | Dead URLs still cited or still collecting impressions                                                            |         5 | Pull Search Console 404s with impressions and cited URLs that 404. Redirect each.                                                 |
|  11 | Your own comparison or "best X" pages leave you out, rank you first with no facts, or give facts only for rivals |         3 | Read your own comparison pages as a buyer would.                                                                                  |
|  12 | Not listed in the directories or registries your category uses                                                   |         3 | Check the review sites, agency directories, MCP registries and integration lists your buyers see.                                 |
|  13 | One engine near zero because a robots rule blocks its crawler on some paths or hosts                             |         2 | Tabulate cited hosts by engine. A zero on one engine with normal numbers elsewhere is a crawl clue.                               |

## Patterns behind the counts

- **Identity is rarely the problem.** In almost every audit, engines described the company correctly when asked by name. The gap was discovery: being picked when not asked by name.
- **The company is usually the source of its own errors.** Old tutorials, stale limits, two prices, certification overclaims, old mirrors.
- **The job market is a different market.** It is usually emptier, and it is built from communities, authorities and docs rather than vendor sites.
- **Third parties decide the category.** About half of citations in unbranded answers go to independent publishers; about 1% to the audited company.
- **llms.txt alone did little.** It was cited in about 0.2% of answers across our data. Keep it accurate, but do not expect it to move discovery.

## What to do first

1. Fix your own wrong facts (finding 2). Fastest to ship, no new pages.
2. Fix crawl problems (3, 9, 10, 13). One afternoon with curl.
3. Fix how your site defines you (5, 8).
4. Write buyer-question pages for the emptiest questions (1, 4, 7). See [buyer-question-answer-pages.md](buyer-question-answer-pages.md).
5. Start third-party placement (6, 12). See [third-party-lists-and-listicles.md](third-party-lists-and-listicles.md).
6. Rebuild your own comparison pages with facts for everyone (11). See [comparison-and-alternatives-pages.md](comparison-and-alternatives-pages.md).
