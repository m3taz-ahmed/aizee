# Pikkit: the category leader that cleaned up its own facts

Pikkit is a sports betting tracker app. This case is public: the numbers below are the same ones published on the Jam case studies page.

## Situation

Pikkit was already the most visible brand in its category before any work started. The question was not "how do we get mentioned" but "how do we stay first, and where are we still losing".

## What the audit found

- Baseline (late September): 190 questions across four AI engines, 720 answers. Pikkit was named in about 28% of answers, the highest of all tracked brands.
- In questions using the category's own words (tracker, sync, closing line value, line shopping), Pikkit was named in about two thirds of answers.
- In questions written in the bettor's own words ("am I actually winning?", "how much did I lose last year?"), it was named in about 11%. Most of those answers named no product at all. Spreadsheets were the default answer for several jobs.
- The site disagreed with itself. Different pages gave different user counts (100,000, 200,000, 600,000), different review counts, and conflicting statements about how account credentials are handled and whether manual bet entry exists.
- An old 2023 list of supported sportsbooks was still live and still feeding answers, including books that no longer existed.
- llms.txt left out seven important pages.

## What we recommended

1. Retire stale pages that engines keep quoting.
2. Make every page say the same thing about numbers, security and features. One fact, one wording.
3. Bring llms.txt up to date with the product.
4. Name the product inside the blog posts engines already cite. One ROI guide named Pikkit nowhere in its body.
5. Write job pages in the bettor's words for the emptiest questions: "am I a good bettor or just lucky", tax-year totals, open bet exposure, expiring promos.

## What shipped

Within about ten days Pikkit shipped items 1 to 4:

- The 2023 list was removed and replaced with a current page.
- Security and feature wording was unified across the site ("read-only", what the app can and cannot do).
- One user count and one review count everywhere. A plain availability line: works in all 50 US states.
- llms.txt rewritten to cover the missing pages.
- The ROI post now names Pikkit several times in its body.

The job pages were proposed and not yet shipped at the rerun.

## What moved

Rerun nine days later, same 190 questions, same engines:

- Visibility went from about 27.6% to 29.0% of answers, still first of 80 tracked brands.
- Named in 155 of 240 category answers, with pikkit.com cited in 101 of them.
- The nearest rival held flat and another slid about 3 points over the same window.

This is a small move on a short window, and one snapshot per run. It shows the direction, not a trend.

## Lessons

- A leader's biggest risk is its own contradictions. Engines repeat whichever version of a fact they find first.
- Fact cleanup is the fastest work to ship. It needs no new pages.
- Being named in category questions does not carry over to job questions. Those need their own pages, written in the user's words.
- Naming yourself in your own how-to posts matters. A cited post that never says your name gives the credit to nobody.
