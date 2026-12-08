# Content quality

What we learned from reading, line by line, every machine-written article that reached a real pull request in our own pipeline, and checking every citation in them. These are the rules that came out of it.

## Citations: check support, not existence

A citation that resolves is not a citation that supports the sentence. Our first quality gate checked that links existed and loaded. It gave a perfect score to a draft with three unfaithful citations: a collaboration-tools roundup cited for a claim about field-service response times, and a language-learning company cited for "reduce errors and improve customer satisfaction".

When we read 252 citations across 20 drafts, the honest numbers were:

|                       | citations   |
| --------------------- | ----------- |
| supports the sentence | 232 (92.1%) |
| does not support it   | 9 (3.6%)    |
| tangential            | 5 (2.0%)    |
| dead link             | 4 (1.6%)    |

An earlier 5-draft sample had said 10% were bad. That sample was biased: it took the most-cited draft from each project, which happened to include most of the worst. Census beats sample when you can afford it.

**The predictor that worked:** every failure attached a specific, checkable claim about a named third party or a regulation ("this package handles webhooks", "tool X has no persistent memory"). Soft attributions ("X notes that...") pointed at a page whose title matched were nearly always faithful. So the check to run on every draft:

- For each sentence that states a fact about a named product, company, law or standard, open the cited page and find the supporting text. If you can't, cut the claim or the citation.
- Treat regulatory and compliance claims as high risk. The one dangerous error in our census told readers a rule required something the cited official page said could be satisfied two other ways.

## Never print your own telemetry as evidence

Our early template wrote sentences like "Demand research confirms that operators are actively searching for..." and "Visibility observations across major AI platforms show...". Those were our own internal tables rendered as prose. A reader can't check them. They appeared in 39 of 43 drafts before we caught it.

Rule: every claim in a published page must be checkable by the reader, from a source they can open or from the brand's own product. Internal research shapes what you write; it isn't a citation.

## Don't publish a competitor directory on your own blog

In 9 of 11 projects we read, drafts cited competitors as supporting authority, and one article linked 11 named competitors. One draft cited the brand's own product as if it were a neutral third-party example, without saying so.

Rules:

- Cite competitors only for facts about themselves, and only when the comparison is the point of the page.
- Don't link out to a competitor's sales page as a source for a general claim.
- If you cite your own product, say it's yours.

## Templated headings

Headings that are the raw task title with a stock prefix ("What the evidence shows about...", "How to evaluate options for...") appeared in most of our early drafts. Readers notice and so do engines: the page looks like every other page. In our case the cause was an outline step that silently failed (its output was cut off at a length limit) so every article fell back to the template. If every article from a pipeline has the same section names, look for a failed step upstream.

## Honest vs pages

- Same criteria for both products, with real numbers at a stated volume.
- A section on where the competitor is better and who should pick it.
- A source for every claim about the competitor, checked recently.
- Dated, with an honest date.

Pages that only praise the brand get ignored, or get cited for the competitor's facts.

## Format follows the question

From reading winning pages (see [deciding-what-to-fix.md](deciding-what-to-fix.md)):

- the first two sentences answer the question directly
- one page per question or comparison, not a homepage covering everything
- prices, limits and specs as text, with units
- a comparison table where there's a comparison
- who it's for and who it isn't for
- a year in the title only if the page is really maintained that year

## A human reviews before it ships

In one case a pull request with our article was merged with no review comments, and the receiving repository's automated content checks passed a draft we had rejected, because the checks only covered a hardcoded list of existing pages. Don't assume someone downstream will catch it. The author, human or agent, owns the check.

## Review checklist

Run on every page before it goes live:

- [ ] Every fact about the brand is true on its live site today.
- [ ] Every claim about a named third party or a rule has been checked against its cited page.
- [ ] No sentence presents internal research as published evidence.
- [ ] No invented numbers, customers, quotes or results.
- [ ] Competitors described fairly, with sources; no competitor cited as a general authority.
- [ ] Self-citations disclosed.
- [ ] The first two sentences answer the question.
- [ ] Headings written for this page, not a template.
- [ ] Prices and limits are text, not images.
- [ ] No dead links.
