# Deciding what to fix

The output of an audit is a short, ranked list of actions. Each one names a page, a prompt cluster or a source, says who wins it now and why, and cites the evidence. This page is how we get there.

## The evidence gate

**Every action must cite evidence from the answers or a check you ran.** No evidence, no action.

This sounds like bureaucracy. It's the opposite. When we automated content planning, the plans that lacked a link back to a tracked prompt were not random: they were almost all off-topic. Topics like "join teams meeting" for an LLM tooling company, "reverse phone lookup" for a clinic scheduling product, an index fund for a software studio. The on-topic plans had evidence; the junk didn't, because junk is exactly what no buyer prompt points to. Forcing evidence links onto those plans would have published nonsense to live customer sites.

So the evidence requirement is the quality filter. If a fix you want to make has no evidence, either collect some (add the prompt, run it) or drop it.

What counts as evidence:

- a prompt (or several) where the brand loses, with counts
- the pages those answers cite, and who they name
- a live check of a page (it does or doesn't name the brand, ranks it Nth)
- a site check result
- a factual claim in an answer, compared with the brand's own page

## Turn the answers into facts first

Before writing any action, write numbered facts. Each one is a sentence whose numbers come straight from the data. Useful fact types:

- **Per topic**: share of answers recommending the brand, who is recommended instead, prompts where the brand is named on no engine.
- **Per engine**: recommended rate, own domain cited rate. One engine that never cites the brand is its own finding.
- **Own source vs outcome**: when the brand's own domain is among an answer's sources, how often the brand is recommended, against when it isn't. Correlation, not proof, but it tells you whether owned pages convert.
- **List position decides the answer**: for answers citing a list page, the brand's recommended rate when the best-placed list ranks it 1st, 2nd or 3rd, 4th or lower, or leaves it off.
- **Read but lost**: questions where answers read the brand's own pages and still picked a rival first. Name the pages.
- **Figures next to the brand**: prices, limits and numbers that recur beside the brand's name, traced to the page they came from.
- **Page type converts**: for each page type (pricing, comparison, listicle, docs, guide), how often a vendor whose own page of that type is cited gets recommended.
- **Competitor-written roundups**: rival blogs' "best X" lists among the most cited pages.
- **Names used**: which names answers use for the brand, and which product they mean.

## Read the winning pages

For the brand's weakest topics, open the pages answers cite and record, per page:

- page type: listicle, comparison, docs, guide, benchmark, vendor landing, pricing, forum, video
- does it name the brand, and at what position in its list
- the top 3 products it ranks
- what makes it citable: a comparison table, prices with a unit ("per 1,000 requests"), a benchmark with numbers, a verdict per use case, code samples, a year in the title, a last-updated date, spec lists, step-by-step setup
- the 1 or 2 statements an answer would most likely lift from it

That tells you **why** winners win, which is what turns "make a comparison page" into "make a comparison page with a per-seat price table at 10 and 50 seats, like the one that wins these 6 prompts".

## Action types

| Type          | When                                                                                                                                                         |
| ------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| **page edit** | the brand's own page is already cited but the topic still loses, or a missed prompt maps to an existing page. Name the page.                                 |
| **new page**  | a prompt cluster the brand loses with no fitting page: a comparison, alternatives, a definition, a guide, a benchmark, a use case                            |
| **outreach**  | a heavily cited third-party page an editor controls (listicle, roundup, directory, review site) leaves the brand out or ranks it low                         |
| **community** | a cited Reddit, Hacker News, Stack Overflow, Quora or forum thread, dev.to post or YouTube video where the brand is a genuine answer. Name the exact thread. |
| **technical** | crawler blocks, bot challenges, copy missing from HTML, duplicate URLs splitting citations, dead cited URLs                                                  |

Tag each action with the gap it closes: left off a cited list; on a list but ranked low; a wrong claim; own page read but rival won; no page for the intent; technical defect; one engine never uses the brand's sources; absent from the community; unclear positioning.

## Rules that kept our plans honest

These came from grading many automated plans against hand-made ones.

- **Name who wins and why.** Every action says who currently wins the target prompts or sources, and the specific reason: their page type, structure, numbers, freshness. An action without that is incomplete.
- **Quote a number.** Every action states at least one visibility number for its topic or source. Every number must appear in a fact you can point to; never compute new percentages in the action text.
- **Scope claims exactly.** "Not named on any engine" is about that prompt. Never say the brand is "never" named for a topic where it has a share above zero; quote the share.
- **Check existing pages first.** Before proposing a new page, search the site for one that covers it. If one exists, make it a page edit that names the URL. In our evaluations, removing "already exists" proposals was one of the biggest quality gains.
- **Match the page type to the question.** Pricing questions want a short pricing page. Comparison questions want comparison or alternatives pages. "Best X" questions want a ranked roundup. Adding a table or an FAQ to the wrong type of page doesn't help.
- **Read but lost means positioning.** When answers read the brand's pages and still pick a rival, add a positioning opener to those pages (what it is, who it's for, price, how it compares), not more reference content.
- **Outreach goes to neutral parties.** Publishers, list authors, directories, communities. Never pitch a company that sells a competing product. A directory listing targets the directory, not a competitor's profile on it. Filter the most cited hosts to independent ones before building the outreach list: in one audit the top 40 cited hosts were almost all rivals' own blogs, useless for outreach. The top independent hosts held the real asks.
- **Say where the target page stands.** For outreach, state whether the page already lists the brand and where, and why it leaves the brand out if you can tell (it predates a launch; it only lists products with public pricing).
- **Use the brand's own facts.** When an action involves prices, limits, free tiers or product names, state the brand's current figures from its own pages. Don't ask a writer to look them up.
- **One deliverable per action.** No bundles. No two actions on the same page or prompt cluster; merge them.
- **Fit the product.** Recommend only what fits what the brand sells. Never position it as a different kind of product. Never call a live product "former" or "deprecated" unless the brand's own pages say so.
- **Ask only for work the brand can do from what it has.** Don't require a new benchmark unless the action is to produce one.
- **Competitor roundups.** If rival-written "best X" lists are among the most cited pages and the brand has none, an honest roundup of its own is a fair action, plus separate vs or alternatives pages for the rivals that win head-to-heads. Naming rivals on your site is a brand decision; say so.
- **Correct figures at the source.** When a stale price or limit recurs next to the brand and traces to a third-party page, the first fix is a correction request to that page. Your own comparison page is the fallback if they ignore it. In our own audit, one competitor's comparison page was the source of a wrong price and an outdated description in 8 of 24 branded answers.

## Ranking

Rank by how many answers and buyer-intent prompts an action can move, weighted by how much the sources involved are cited. Weight prompts close to buying (alternatives, vs, pricing) above general ones. Roughly the top 40% of the list is high impact; most of the rest medium; a few low.

## When the right answer is no new content

If the brand already wins a topic (recommended, cited, first), the correct action for that topic is nothing. Our planner is built to decline in that case. That once fooled our own test: a test brand that won every prompt made the planner decline every week, and the run looked green while testing nothing. If your plan is empty, check whether you're already winning before assuming it's broken.

## Variance in the plan itself

A model writing the plan varies run to run. In our evaluations, two plans from the same evidence differed noticeably, and a second "coverage" pass over facts that no action used yet recovered good actions the first pass missed. If you use a model: give it the numbered facts, ask for actions that cite fact ids, drop any action whose numbers don't appear in its cited facts, then run a second pass over the unused facts.

## By hand

1. From your scoring sheet, list the 10 prompts closest to buying where the brand loses.
2. For each, open the top cited page and write one line: who wins, and why.
3. Write one action per line, using the types above, with the count that justifies it.
4. Strike any action with no number and no page behind it.

Template: [templates/action-card.md](templates/action-card.md).
