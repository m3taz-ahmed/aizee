# Scoring

Turning a folder of answers into numbers that mean something.

## Mention, recommendation, citation

Three different things. Track all three and never let one stand in for another.

|                    | Meaning                                                                    | Why it's separate                                             |
| ------------------ | -------------------------------------------------------------------------- | ------------------------------------------------------------- |
| **Mention**        | the answer names the brand                                                 | can be a passing mention, a warning, or a list of what exists |
| **Recommendation** | the answer presents the brand as an option or pick the reader could choose | this is what wins the customer                                |
| **Citation**       | the answer uses one of the brand's own URLs as a source                    | engines cite pages for facts and still recommend someone else |

A recommendation is a list entry, a "use X", a comparison row offered as a choice. These are **not** recommendations: a passing mention, a vendor credited as a data source, a vendor named as a counterexample, a vendor that appears only inside a cited link. In an "alternatives to X" answer, X itself is not recommended.

When you report how the brand does, lead with recommendation and first-place rates, not mentions. They show who actually wins the answer.

### Cited is not named

Citation and recommendation come apart more than you'd expect, in both directions:

- **Cited, not recommended.** The engine read your page and picked a rival. Your page supplied facts but not the case for choosing you. This is fixable on the page (see [deciding-what-to-fix.md](deciding-what-to-fix.md)).
- **Named only when asked.** In one devtool audit, answers that named the brand cited its site 23 times out of 24. Unbranded answers almost never did. The engine could find the pages; what was missing was selection.
- **Problem-space content earns citations, not names.** In the same audit, several vendors whose articles were cited in 9 to 13 problem-space answers each were named in none. Of 185 answers citing some vendor's page, 133 named no vendor at all.

## Labelling recommendations

A script can find a name. It can't tell a recommendation from a warning. So:

1. **Find candidate names** with a script (exact brand terms, per brand).
2. **Label each answer** by reading it, or with a small model given a strict rubric: return the recommended vendors in order of first appearance, whether the brand is among them, its position, and the exact words the answer used for the brand.
3. **Recompute** the brand's rank and the recommended flag from that ordered list, not from what the labeller claims separately.

Skip the labeller for answers that name no tracked vendor at all; they're "vendorless" by definition.

Also record which of the brand's products the answer meant (API vs app, consumer vs enterprise plan). A brand can be recommended for the wrong product.

## Brand detection traps

Matching names in text is where most silent errors come from.

- **Names that are ordinary words.** Linear, Make, Guru, Freedom, Alfred, Granola: each needs a context gate (words that must or must not appear nearby). Then run a **both-directions control**: list every match the gate accepted and every raw match it rejected, with 70 characters of context either side, and read them. One audit needed 49 such gates.
- **Names inside URLs.** ChatGPT links cited through its API carried `utm_source=openai`. A case-insensitive match for "OpenAI" then fired on nearly every ChatGPT answer, and made "no vendor named" rates look lower than they were. Match brands that can appear in URLs with exact casing, and strip URLs before matching names.
- **Inline citation labels.** Some engines print the source domain as link text, "(linkedin.com)". Decide whether that counts as a mention, and apply it the same way on every run.
- **Accents.** A simple word-boundary rule treats accented letters as boundaries, so "áudio" matched a brand called Udio. Use exact casing for short names, or a Unicode-aware boundary.
- **Same name, different company.** If another product shares the brand's name, keep a "not to be confused with" list: its name, its domain, and phrases that only describe it. Mask its domain first. An answer that names the other product and never uses a spelling only your brand has (your domain, a distinct alias) is about the other product. Otherwise count the mention only in sentences that don't name the other product.
- **Your own products as competitors.** If your product line has separate names, make sure none of them is on the competitor list. Mention rates are wrong until you check.

## Position

Report where the brand sits, not just whether it appears. Being 7th of 8 is barely being there.

For citations we weight by the source's position in the answer's own source list:

```
rank_quality(position) = 1.0 at position 1
                         minus 0.1 per position down to 0.1 at position 10
                         0.05 below that
contribution           = rank_quality(position) if the brand's domain is a cited source, else 0
visibility score       = sum of contributions / number of eligible answers x 100
```

Compute it the same way for the brand and every competitor, over the same set of answers, so the scores compare like with like.

## The numbers

Over discovery prompts only, never branded:

- **Recommended rate**: answers recommending the brand / all answers.
- **First place**: answers where the brand is the first recommended.
- **Mention rate**: answers naming the brand / all answers.
- **Citation rate**: answers citing the brand's own domain / all answers.
- **Share of voice**: the brand's recommendations / all recommendations in the labelled lists. Computed for every brand.
- **Vendorless rate**: answers that recommend no vendor / all answers.

Split every number by engine, by cohort (category words vs job words), by prompt type, and by capability. Pooled numbers hide the findings.

## Vacancy is the asset

A high vendorless rate is not a failure. It is a question nobody has claimed yet. Rank prompts or jobs by vendorless rate and that's an order for content. For a consumer course provider we audited, 89% of answers named no program at all: the headline was the vacancy, not the rank.

## When a rank is worth headlining

A rank like "#4 of 12" from a handful of answers is a coin flip. Our rule of thumb before showing a rank as a headline:

- at least 30 eligible answers behind it
- at least 3 answers that cite the brand
- the brand's citation share at least 3%
- cited on at least 2 engines

Below that, show the raw counts and say "too few answers to rank".

## Searched or from memory

An answer with cited links probably searched the web. One with none probably answered from what the model already knew. They move differently: pages and third-party lists change searched answers quickly; answers from memory move slowly, through how widely and consistently the brand is described across the web. Tag each answer and split the results.

## Honesty

- Write "one sample per prompt" next to every number from a single run.
- Don't compare runs collected differently: different engines, logged in vs out, a different country, a changed collector.
- Quote counts with their denominator: "6 of 360", not "1.7%" alone.
- Every sentence about the data gets checked against the data. See [avoiding-false-conclusions.md](avoiding-false-conclusions.md).

Template: [templates/scoring-sheet.csv](templates/scoring-sheet.csv).
