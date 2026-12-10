# Comparison and alternatives pages that get cited

What we saw across about 75 audits' worth of AI answers, plus what failed for individual customers.

## Why these pages matter

- On buying questions ("best", "vs", "alternatives", "pricing"), about 28% of cited answers cite a comparison page and about 16% cite an alternatives page. On problem questions it drops to about 11% and 3%. Build these for buying questions.
- When a vendor's own listicle, comparison or alternatives page was cited in an answer, that vendor was named in a median 36% of those answers. When none of its pages was cited, the median was 0.2%. This is an association: brands engines already favour also publish more.
- About 57% of grounded passages from alternatives pages name a vendor, more than any other page type. These pages are where names come from.
- Most of these pages are written by third parties (about 60% to 70%). A rival writes about a fifth. Your own page is one input among many.
- Claude leans on lists and comparisons more than other engines.

## What a cited page looks like

- **A current year in the title.** About 60% of cited alternatives pages and listicles, and about half of cited comparison pages, had the year in the title. Measured on cited pages only.
- **Numbers.** Passages that name a vendor contain a number about 47% of the time, against about 30% for other passages. Prices, limits, latency, plan sizes.
- **Fit language.** "Best for", "ideal for" appears about five times more often in vendor-naming passages.
- **A facts row for every entry, yourself included.** Price, certifications, limits, SDKs or integrations, support.
- **Honest limits.** Say where the other product is the better pick.

## Failures we saw

- **Facts for rivals, none for yourself.** A messaging API's comparison pages listed price, certification and SDK facts for every competitor and none for itself. Engines quoted the competitor rows and left it out.
- **Self-ranked first with no evidence.** A finance startup's ten self-ranked lists fell about 15 positions in Google in one week. Claude explicitly discounted vendor self-ranked lists.
- **Alternatives pages that do not win the alternatives question.** A voice agent API had alternatives pages for two big rivals and was named in 0 of 10 "alternatives to" answers. A page existing is not the same as a page being cited.
- **Not on your own list.** Our own two "best tools" lists did not include us and had no year in the title.
- **Competitor names in titles nobody searches.** Guides titled for no one's search got no impressions. "X alternatives" in the title fixed that.
- **Head-to-head prompts shut you out.** When measuring, "A vs B" questions between two rivals never name a third option. Do not count them against yourself.

## How to build one

1. Pick the three or four rivals that lead your category in AI answers, not the ones you think of as rivals.
2. Read the comparison and alternatives pages already cited for them. Note what every entry includes.
3. For each rival: an alternatives page ("[Rival] alternatives: N options compared on price and data") and a direct comparison ("[You] vs [Rival]").
4. Table first. One row per product, the same columns for everyone, sourced numbers. Date the prices.
5. A short section per product: what it does well, where it falls short, who should pick it.
6. Disclose that you wrote it. State your own limits.
7. Put the year in the title and update it.
8. Link it from your pricing and product pages, and include it in llms.txt and the sitemap.
9. Re-run the questions it targets after a few weeks. If you are retrieved but not named, add facts; if you are not retrieved, work on placement.

## When the rival is "build it yourself"

For one backend platform, the job-answer rival was a stack (a database plus a server plus a cache plus a socket layer). Write that comparison: what it takes to build, run and scale it yourself, and when that is the right choice.
