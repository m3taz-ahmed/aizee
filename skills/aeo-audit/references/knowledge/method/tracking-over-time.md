# Tracking over time

One audit is a snapshot. The point of tracking is to tell real movement from noise, and to see which fixes moved which answers.

## Hold everything constant except the thing you changed

A rerun compares only if these are identical:

- prompt ids **and** prompt text
- engines, and the surface for each (app vs API, which Microsoft or Google surface)
- logged in or out, and the location
- how you collect and how you score (same brand terms, same gates, same rule for inline citation labels)

When something has to change (a surface stops answering, a collector changes), mark the date and treat before and after as separate series. Don't draw one line through them.

Add new prompts freely, with new ids, and report them as a new cohort until they have their own history. Never recreate or renumber the existing set. We once lost the history of a whole prompt set because a scheduled job recreated the prompts under new ids and archived the originals.

## Know your noise floor first

Before you ship anything, run the same set twice, a few days apart. The differences between those two runs are your noise floor.

An example from one of our own reruns, six days apart, 360 answers each, same prompts and engines: the three leading vendors' counts went from 25 to 33, 34 to 31, and 32 to 21, and the most cited URL changed. Those were other vendors, not the brand being audited. If one of them had been your brand, a jump from 25 to 33 would have looked like a win. Treat churn of that size as normal until you've measured your own.

Rules of thumb:

- Movement inside your noise floor is not movement.
- Changes in **who gets recommended** are noisier than changes in **whether your domain gets cited at all**. Zero to something is easier to trust than 12 to 15.
- For counts out of the same denominator, use a two-proportion test before you call it. In that rerun, citations of our own site went from 0 of 360 to 6 of 360: p of about 0.03 on one snapshot each. That's "a first signal", not a trend, and it's what we wrote.
- Say "one snapshot per run" on every comparison until you have several.

## What "moved" means

Report movement at the level the evidence supports:

| Level          | Example                                       | What you can say                   |
| -------------- | --------------------------------------------- | ---------------------------------- |
| retrieval      | your page appears as a source where it didn't | "engines started reading the page" |
| mention        | the brand is named                            | "engines started naming us"        |
| recommendation | the brand is presented as a pick              | "engines started recommending us"  |
| first place    | the brand is the first pick                   | "we won the answer"                |

These move in that order and at different speeds. In our rerun, retrieval moved (0 to 6) and naming did not (0 to 0). That's a real, useful result: the pages could be found but weren't yet changing the answer. It points at the page's positioning, not at indexing.

Tie each change to a fix. Keep a dated log of what shipped (page, URL, date) and, for each rerun, list the prompts whose result changed and which shipped page they cite. A change on a prompt that doesn't cite anything you shipped is probably noise or a competitor's move.

## Cadence

- **After a fix:** give it 2 to 4 weeks before judging. Searched answers can pick up a new page faster; answers from memory move much more slowly.
- **Ongoing:** weekly is enough for most brands. Daily helps when you're shipping often or tracking a launch.
- **Event reruns:** after a competitor launch, a major model update, or your own release.

Scanning a large set every day costs real money if you pay per answer. Rotating a large pool (a different slice each day, every prompt covered each week) keeps cost flat while keeping every prompt fresh.

## Watch the outputs, not the job status

If you automate tracking, check the data, not whether the job said "success". We've had jobs that reported success while producing an empty plan, and a dashboard that looked busy because a sync job touched rows every hour while nothing new had shipped in weeks. Count the things you care about directly: answers stored, prompts scanned this week, pages shipped.

## By hand

- Keep the `aeo/` folder from the first audit.
- Rerun into `answers-<date>/` with the same paste pack.
- Score with the same script and the same competitor list.
- Put the two scoreboards side by side, with the shipped log next to them.

Template: [templates/rerun-log.csv](templates/rerun-log.csv).

Jam runs this on a schedule: https://www.spreadjam.com/?utm_source=openaeo&utm_medium=github
