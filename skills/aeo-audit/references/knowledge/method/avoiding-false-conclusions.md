# Avoiding false conclusions

AEO data is small, noisy and easy to over-read. Most of the costly mistakes we've made were not bad data. They were correct data with a wrong sentence on top. These are the habits that catch them.

## A count of what you detected is not a count of what exists

If a detector (a brand matcher, a keyword filter, a crawler check) finds 30 cases, the true number is 30 divided by its recall. If you don't know its recall, you don't know the number. We've reported a detector's hit count as the size of a whole population and then found, by checking a sample by hand, that about half of the cases it rejected were real.

Two tells:

- You already measured the detector's recall somewhere, and it was well under 100%.
- Every new data source keeps finding more. Diminishing but non-zero returns from each new source mean poor recall, not an exhausted supply.

The cheap fix: hand-check a stratified sample, blinded to what the detector said, with "unknown" allowed as an answer. 50 to 70 items is usually enough to bound the real number.

## A gap is not an opportunity until you check it qualifies

"We're absent from 86% of X" says how much you're missing. It says nothing about whether the missing part is worth having or winnable. We once sized a spend from a well-evidenced coverage gap and got about a twenty-fifth of the predicted result: the missing part was missing precisely because it failed the buyer's own criteria.

In AEO terms: before planning 40 pages for 40 prompts you're absent from, take 5, check each is a real buyer question for your product that you could credibly win, and multiply the hit rate.

## Missing data is not failing data

A field reported as 0 when the truth is "unknown" silently becomes a real, failing value. Check how each data source reports unknowns. In AEO, the common version: an answer that failed to collect (an error page, a cut-off response) scored as "brand not named". Mark collection failures as failures.

## A green test can test nothing

A test or check that cannot exercise the thing it's meant to test will pass and get believed. We ran a multi-week simulation of our content planner that passed every week. The test brand won every prompt, so the planner correctly proposed nothing every week, and the model was never called. Before trusting a pass, confirm the check would have failed on a bad input: give every check a positive control.

## Verify the sentences, not just the numbers

Reports carry prose about their data: "none of the cited domains is a vendor", "the only page anyone retrieved", "four rows are zero". Number checks don't read sentences. In one report, a verifier ran thousands of checks on every figure and passed, while a sentence said no cited domain was a vendor site and the 11th domain in that same list was one. In another, "six answers" became "six citations" in the summary.

Rules:

- For every sentence that makes a claim about the data (counts, "only", "none", "never", ordering, comparisons), recompute it from the raw data.
- Watch for unit drift: answers vs citations vs URLs vs prompts.
- A true statement you have no basis to make (a pooled rate from data that can't support pooling) is still a defect. That needs a human reader.

## Don't attribute your inference to the source

If a conclusion is yours, say so ("our reading"). Don't put it in the mouth of the data, a customer or an engine. When a later reader can't tell evidence from interpretation, they can't correct either.

## Split before you pool

A fleet-wide or prompt-set-wide average can hide everything. Category and job cohorts behave like different markets; engines differ; capabilities differ. Report the splits first and the pooled number, if at all, last.

## When a sample is biased

Picking "the most interesting" answers or drafts to check biases the result. Our 5-draft citation sample said 10% of citations were bad because it picked the highest-citation draft per project; the full census said 3.6%. If you sample, sample randomly or stratify, and say how.
