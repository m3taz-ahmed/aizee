# Engines and collection

How to get answers you can trust enough to count.

## Which engines

The surfaces we track, and what each one answers from:

| Engine | Where it gets its sources | Notes |
|---|---|---|
| ChatGPT | its own web search | cites inline links; often pulls the same pages that rank on Google |
| Google AI Mode | Google's index | a separate tab on google.com |
| Google AI Overviews | Google's index | the box above normal results; doesn't appear for every query |
| Gemini | Google search grounding | can cite differently from AI Mode; see the robots notes in [site-readiness.md](site-readiness.md) |
| Perplexity | its own index plus live fetches | cites heavily, so it's useful for source analysis |
| Copilot | Bing's index | Bing Webmaster Tools matters here |
| Claude | live web search when it decides to search | answers without links probably came from memory |

Two engines is the minimum worth reporting. ChatGPT plus one Google surface covers most of the audience.

## Consumer app, not the API

API answers are not what buyers see. The consumer apps add their own instructions, search behaviour, personalisation and formatting, so the same question can come back with different brands. Treat an API as a different engine. If a tool tracks you through an API, run 5 of its prompts by hand in the app and compare before you trust it.

Collect from the consumer app when you can:

- Use a temporary chat (ChatGPT: Temporary Chat; other apps: their no-history mode), so your history doesn't steer the answer. A logged-out window works too, but on ChatGPT it can get a different model than signed-in buyers see.
- Set the location to the market you sell in (a VPN, or a colleague there) and record it.
- Copy with the app's own copy button: it keeps the links.

Some consumer apps block automated, logged-out collection. If you ever have to swap one surface for another (an API standing in for an app, one Microsoft surface for another), label it in the report ("Perplexity (API)") and **break the series**: never compare a period on one surface with a period on the other. We had to do exactly this when a logged-out surface stopped answering mid-tracking.

## Check every answer is an answer

A "completed" response is not always an answer. Before you score, scan for:

- error text ("Sorry, something went wrong")
- permission or login prompts ("I'll need your permission to turn on...")
- a one-line preamble captured before the real answer finished
- answers cut off at a length limit (if you collect through an API, check the stop reason; rerun those at a higher limit and keep the original next to it)
- how-to answers whose steps went missing when copied as plain text (some interfaces put the step list in a separate block; check a few long answers against the screen)
- answers about a different company with the same name (see [scoring.md](scoring.md))

Mark these as errors and collect them again. Don't score them as "brand not named".

Before a big run, smoke-test 2 prompts per engine and look at the raw output: is the text complete, are the cited sources there? In one run, an engine's answers were clearly search-grounded but the collector returned an empty source list for every one of them. We only caught it by opening a payload.

## How many prompts, how many runs

Rough sizes we use:

| Purpose                              | Prompts                | Engines | Answers      |
| ------------------------------------ | ---------------------- | ------- | ------------ |
| quick rank check against competitors | 18                     | 2 to 3  | about 50     |
| hand audit for a founder             | 20 to 30               | 2       | 40 to 60     |
| full audit                           | 190 to 240, in cohorts | 4 to 6  | 760 to 1,400 |
| ongoing tracking                     | 50 to several hundred  | 6       | every scan   |

One answer per prompt per engine per run is a sample. It tells you what that engine said that day. It is enough to see big patterns (an engine that never cites you, a competitor on every list, 60% of answers naming nobody). It is not enough to call a 2-point change.

To know your noise, run the same set twice a few days apart before you change anything. In one pair of runs six days apart, the leading vendors' counts moved by 3 to 11 answers out of 360. Movement smaller than what you see between two untouched runs is noise. More on this in [tracking-over-time.md](tracking-over-time.md).

## Keep the raw answers

Store each answer as its own file, named `<engine>-<prompt id>`, with the full text, the cited URLs in order, the date and the location. Everything downstream (brand detection, recommendation labels, citation analysis) should re-read these files rather than a summary of them.

That has three payoffs:

- You can grow the competitor list after the run and rescan, without collecting again.
- Adding a new cohort reuses every existing answer, if the old prompt ids and text are unchanged. In one audit, 400 of 760 answers came from the cache.
- When a number looks wrong, you can open the answer.

Don't put a summariser between the raw answer and your analysis. In our own work a summary once dropped two words from a quote and reversed its meaning.

## By hand

The whole method works with a browser and a folder of text files:

1. Make a paste pack: one numbered block per prompt.
2. Open a temporary chat per engine, paste, wait for the full answer, copy with the copy button, save as `answers/<engine>/<id>.md`.
3. Note the date and country at the top of each file.

Two engines times 20 prompts is about an hour. That is the real cost of doing it yourself, and the main thing tracking tools save.

Template for the log: [templates/answers-log.csv](templates/answers-log.csv).
