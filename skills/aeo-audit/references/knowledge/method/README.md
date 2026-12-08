# Method

How we research, measure and decide what to fix when the goal is getting a product recommended by ChatGPT, Claude, Gemini, Perplexity, Copilot and Google's AI answers. Every rule here came from running audits and an automated tracking pipeline, and most of them came from getting something wrong first.

Everything is doable by hand with a browser, a folder of text files and an AI coding agent. Where we automate a step, the page says how to do the manual version.

## Read in this order

| File                                                           | What it covers                                                                                                                                                                                                      |
| -------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [prompt-research.md](prompt-research.md)                       | Building the buyer question set: categories from capabilities, category words vs job words, capability pinning, branded diagnostics, locale, gates against vertical skew and demand contamination, freezing the set |
| [engines-and-collection.md](engines-and-collection.md)         | Which engines, consumer app vs API, checking every answer is complete, sample sizes, keeping raw answers                                                                                                            |
| [scoring.md](scoring.md)                                       | Mention vs recommendation vs citation, labelling, brand detection traps, position weighting, share of voice, vacancy, when a rank is worth showing                                                                  |
| [competitor-discovery.md](competitor-discovery.md)             | Finding the competitors AI actually recommends, including the ones nobody listed                                                                                                                                    |
| [site-readiness.md](site-readiness.md)                         | Robots per host, Google-Extended and Gemini, CDN blocks, JS rendering, pages the sitemap forgets, site identity, duplicates                                                                                         |
| [deciding-what-to-fix.md](deciding-what-to-fix.md)             | The evidence gate, facts before actions, reading winning pages, action types, the rules that keep a fix list honest, ranking                                                                                        |
| [content-quality.md](content-quality.md)                       | Citation faithfulness, no telemetry-as-evidence, no competitor directories, honest vs pages, a review checklist                                                                                                     |
| [tracking-over-time.md](tracking-over-time.md)                 | Reruns, the noise floor, what "moved" means, cadence                                                                                                                                                                |
| [measurement.md](measurement.md)                               | AI referral traffic, UTM parameters, self-reported source, what you can't attribute                                                                                                                                 |
| [avoiding-false-conclusions.md](avoiding-false-conclusions.md) | Detector recall, gaps that don't qualify, vacuous green checks, verifying the sentences                                                                                                                             |

## Templates

| File                                                                   | Use                                                                          |
| ---------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| [templates/prompt-set-worksheet.md](templates/prompt-set-worksheet.md) | Capabilities, categories, personas, banned words, prompts, pre-flight checks |
| [templates/answers-log.csv](templates/answers-log.csv)                 | One row per collected answer                                                 |
| [templates/scoring-sheet.csv](templates/scoring-sheet.csv)             | One row per answer, scored                                                   |
| [templates/action-card.md](templates/action-card.md)                   | One per fix, with the evidence it needs                                      |
| [templates/rerun-log.csv](templates/rerun-log.csv)                     | One row per run, with shipped fixes and business numbers                     |

## The ten rules, short

1. Build prompts from what the product does, not from keywords.
2. Ask in the category's words and in the buyer's job words, and report them apart.
3. Keep branded prompts out of every visibility number.
4. Collect from the consumer apps, in a temporary chat with no history, in the right country.
5. A recommendation is not a mention, and a citation is not either.
6. Build the competitor list from the answers.
7. Check robots per host before explaining a zero with content.
8. No action without evidence; the evidence requirement is the quality filter.
9. Check that citations support the sentence, not just that they load.
10. Measure the noise floor before claiming anything moved.

The openaeo skill in [../../skills/openaeo/](../../skills/openaeo/) runs a one-pass version of this with your agent.
