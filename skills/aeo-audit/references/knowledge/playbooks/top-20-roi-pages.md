# The top 20 ROI pages method: which pages to build first

A revenue-first way to choose the first 20 pages for search and AI answers. We ran it for our own site and for six customers. It turns a long keyword list into a ranked build order with a reason for every row.

## What you need

- Search Console for the last 90 days (or longer). Without it, you only have third-party estimates.
- A keyword tool with volume, keyword difficulty and the top 10 results per keyword.
- A handful of AI answers per target query (ChatGPT and Google's AI answer at least), to see who gets cited.
- Your real numbers if you have them: average contract value, visit to trial rate, trial to paid rate. Use placeholders if not, and label them.

## Steps

1. **Fix before you build.** Pull from Search Console:
   - URLs that return 404 but still collect impressions. On our own site, 13 dead URLs held about a third of all impressions. Redirect each to the nearest live page.
   - 307 or 302 redirects that should be 301. In one customer's data, Google still ranked the old URL for about 80% of the topic's impressions.
   - Two of your URLs competing for the same query (cannibalisation). Merge them.
   - Pages that should be in the sitemap and are not.
   - AI crawlers blocked outside a few paths.
2. **Seed keywords from three places.** Your product's categories, your competitors' names ("X alternatives", "X pricing", "X vs Y"), and the queries Search Console already shows you.
3. **Cluster keywords into pages.** One page per cluster. If the top 10 results for two keywords overlap heavily, they belong on the same page.
4. **Read the results page for each cluster.** Note the two dominant result types (listicle, vendor page, guide, community). Build the page type that is winning, not the one you prefer.
5. **Score winnability (0 to 1).** A simple formula works: lower keyword difficulty, more weak domains in the top 10, more weak domains in the top 3, and a bonus when community results (Reddit, YouTube) take slots. Halve it when your page type does not match the results.
6. **Model revenue per page.** Monthly clicks = volume x share you expect to reach top 3 x average top 3 click rate. Trials = clicks x conversion. Customers = trials x trial to paid. Use a lower conversion for informational and hire-intent pages.
7. **Score = revenue x winnability / effort.** Effort: small, medium, large. Sort. Take the top 20.
8. **Write a brief per page.** Title, slug, type, parent keyword, volume, difficulty, who holds the top 3, whether it is new or an expansion of an existing page, and which redirects feed it.
9. **Work back from the target.** How many customers a year pay for the content spend? How many searches does that need? Does the top 20 hold enough? If not, say so.

## What we learned running it

- **Commercial pages lead.** "Best X tools", the core product page and "X alternatives" ranked first in most runs. Pillar guides had the biggest volume and the lowest winnability.
- **Segment pages often have no measurable volume.** "X for SaaS", "X for devtools" and "vs us" returned no volume in our own run (185 of 204 segment seeds). Use the segment angle inside pages, not as the keyword.
- **Hire-intent demand can be bigger than expected.** "X agency" and "X services" queries were sizeable even for a software product. Convert them at a lower rate and build an honest "software vs agency" page.
- **Branded traffic hides the gap.** One customer had about 83% of clicks from people searching its name, and 90 clicks in 90 days from everything else.
- **Retitle before you rewrite.** Guides titled for no one's search got zero impressions. Putting the competitor's name in the title ("X alternatives") was the cheapest fix.
- **Do not trust a sudden backlink jump.** Ours rose more than tenfold in referring domains, almost all from spam top-level domains. Treat real strength as unchanged.
- **Do not trust volume multipliers.** A common rule says third-party volume undercounts by 1.5x to 2x. Where we ranked first, Search Console showed 0.5x to 1.3x. Show both or use 1x.
- **Prompt-shaped queries with zero clicks** ("what criteria matter for selecting...") appeared in Search Console. They look like automated agent searches. Do not count them as demand.
- **Brand impression spikes with zero clicks** (desktop, non-US, position 1) were bot or rank-tracker noise in one customer's data.

## The output

A one-page proposal (see [audit-report-founders-can-act-on.md](audit-report-founders-can-act-on.md)): fixes first, then the pages grouped by type, then what it could be worth, then results to expect in 90 days. Keep the full table as a spreadsheet behind it.
