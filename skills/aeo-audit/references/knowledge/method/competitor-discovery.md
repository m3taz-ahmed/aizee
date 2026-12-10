# Competitor discovery

The competitors a founder lists are rarely the ones AI recommends instead. The list you track decides your share of voice, so build it from the answers, not from memory.

## Start with a seed, then let the answers correct it

1. **Seed** with 3 to 6 names from the site's own comparison pages, a search for "<category> alternatives", and the founder.
2. **Collect** the answers.
3. **Mine** the answers for capitalised names that recur. Count, per name, how many distinct answers contain it. Ignore names in fewer than 3 answers.
4. **Mine the citations** too: list the most cited domains.
5. **Classify** each recurring name (by hand, or with a model given the brand's positioning and both lists):
   - **owned product**: a product or sub-brand of the brand itself. It counts as the brand, never as a competitor.
   - **competitor**: a direct alternative a buyer would compare.
   - **adjacent**: recommended alongside, but not an alternative (a cloud vendor, a framework, a platform it runs on).
   - **same name**: a different company that shares the brand's name. Answers about it are not about the brand. Record its domain.
   - skip people, places, publications and generic words.
6. **Write match terms** for each: specific enough not to fire on ordinary words ("Parallel Web Systems", not "Parallel"; "Brave Search", not "Brave").
7. **Rescan** the stored answers with the new list. No new collection needed if you kept the raw text.

## Corroborate before you admit a name

A name that appears once, in prose, with no link, is often a hallucination or a misread. Admit a new competitor when either:

- one of its own domains appears as a cited source next to the name, or
- the name recurs across several distinct answers.

Resolve a competitor's real domain from the sources the answers cite, not by guessing `<name>.com`. A guessed suffix is wrong surprisingly often (country domains, `.io`, `.ai`).

## Why this changes the result

- **Rank moves.** In one rank audit, adding a single competitor the seed list missed moved the brand to 3rd. The brand hadn't changed; the field had been incomplete.
- **Competitors added later get lost.** If you add a competitor by name after the first scan, make sure the next scan actually matches it. We had a bug where a competitor added after research sat on the list but was never matched in any answer, because the scan only used the names research had found. Spot-check: does every listed competitor have at least one match, or a reason it has none?
- **The job cohort has different competitors.** When you ask in the buyer's job words (see [prompt-research.md](prompt-research.md)), the leaderboard is often general tools (a notes app, an automation tool, a to-do app) and channels (GitHub, Reddit, Stack Overflow), not the category's vendors. Track them in that cohort, or the job cohort's share of voice is meaningless.
- **Non-software markets.** If your extractor or rubric says "only software companies", a business selling physical goods or services gets an empty leaderboard. Describe competitors by what they sell to the same buyer.

## Head-to-head check

After the list settles, for each competitor that's recommended ahead of the brand in 2 or more answers, record:

- the prompts where it wins
- the pages the answers cite for it
- whether the brand has an equivalent page

That table is the input to [deciding-what-to-fix.md](deciding-what-to-fix.md).

## By hand

Read 10 answers. Write every vendor name you see on a list with a tally. Anything with 3 or more ticks that isn't on your competitor list goes on it. Then search your answer files for each new name (`grep -ril "name" answers/`) to get its real count.
