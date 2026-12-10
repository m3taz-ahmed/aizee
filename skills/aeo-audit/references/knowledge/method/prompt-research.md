# Prompt research

The prompt set is the instrument. Every number after it (visibility, share of voice, the fix list) is a measurement taken with it. A bad set does not give you a noisy answer; it gives you a confident answer to the wrong question.

This page is how we build one, and the mistakes that taught us each rule.

## Start from the brand, not from keywords

Our first version started from SEO keyword research: pull keywords, turn each one into a question. It produced prompts like "best join teams meeting for teams running self-hosted llms" for a company that sells LLM tooling. Keyword tools expand a seed into whatever has search volume nearby, and "nearby" includes ordinary words, other products and other countries.

What works better:

1. Write down what the product actually does, as a list of capabilities, jobs and pain points, taken from its own site and docs.
2. Group those into **buyer-intent categories**: one capability or buyer intent each, distinct, non-overlapping, written the way a customer describes what they are trying to do. A narrow product has 8 to 10. A broad one has 15 to 20. Don't pad, don't collapse.
3. Write about 5 questions per category, each from a different angle (see below).
4. Use search demand only as a coverage check: if a high-volume intent has no category, add one. Never turn a keyword into a category, and never copy keyword phrasing into a prompt.

A unit of value in AEO is "the set of answers to one buyer intent", not "a keyword".

## The shape of a panel

For a 50-prompt panel we aim for:

| Share     | Role                      | What it asks                                                           |
| --------- | ------------------------- | ---------------------------------------------------------------------- |
| about 60% | commercial and comparison | "best X for Y", "which X helps with Z", "alternatives to <competitor>" |
| about 30% | problem                   | "how should a <role> handle <problem>", "what matters when choosing X" |
| about 10% | branded control           | names the brand; kept out of every visibility number                   |

The commercial majority matters because those are the questions that make an answer name vendors. Problem questions are where you find the vacancies (below).

Within a category, vary the angle across the 5 prompts: a superlative ("best"), a use case, a feature, a persona, and a budget or constraint. Five copies of "Best X for Y?" measure one thing five times.

Every "best X" prompt gets a real constraint from the buyer's world: team size, budget, stack, industry, country. "Best CRM?" is a coin toss. "Best CRM for a 6 person agency that lives in Gmail" is a buyer.

## Two cohorts: category words and job words

The single most useful change we made to our audits.

A prompt set written in the client's own vocabulary ("dictation software", "voice agent platform") measures the **category**. Most buyers don't know the category name yet. They describe their **job**: "how do I answer emails faster without typing", "how do I stop missing calls while I'm with a patient".

So build two discovery cohorts and **report them apart, never pooled**:

- **Category cohort.** The category's own words. Competitor names are allowed, at most one per question.
- **Job cohort.** The problem in the words of the person who has it, with the category vocabulary banned. Write the banned list down (for a voice product: voice, dictate, speech, transcribe, assistant, AI, software, platform, every vendor name) and check every prompt against it with a script, not by eye. A hand-written prompt will quietly reintroduce a banned word.

Situation nouns the asker already lives with stay allowed: their CRM, their phone system, their framework, "an API".

What this showed in one audit of 720 answers across four engines:

|                                 | category words | job words |
| ------------------------------- | -------------- | --------- |
| brand named                     | 8.9%           | 0.0%      |
| brand's own domain cited        | 11.4%          | 0.0%      |
| answers naming no vendor at all | 19.2%          | 63.3%     |

The job cohort was a different market. Six of its seven most-named tools were products the client would never have called competitors. And 63% of answers named nobody: those questions are unclaimed.

Two checks before you claim anything from the job cohort:

- **Does the wording just summon the brand?** Compare the brand's rate on category prompts that happen not to use the category's key words with the rest. If they're the same within noise, the job cohort finding is a vacancy, not hidden traction. Say so.
- **Does publishing work in that space?** Measure what share of citations go to any vendor's own site, per cohort. In the same audit it was 27% for category prompts and 7% for job prompts: job answers were built from Reddit, YouTube, Medium, LinkedIn and platform docs. Publishing more pages on your own site is a strong lever for the category and a weak one for the job. Plan content per cohort accordingly.

## Pin every prompt to a capability

Give each discovery prompt the id of the capability (or capabilities) it is a question about. After scoring, a capability whose prompts never produced an answer naming the brand is **unconnected**. The list of unconnected capabilities, split by cohort, is a ready-made content plan, and it catches the "non-obvious features" that a category-only prompt set never asks about.

## Branded prompts are diagnostics

Prompts that name the brand ("what is X", "how much does X cost", "X vs Y") only tell you whether the engine knows the brand and whether what it says is true. Keep them in their own set, give them their own ids, and exclude them from every visibility rate. A visibility score that includes branded prompts is measuring name recognition.

## Head-to-head prompts

"Competitor A vs Competitor B" prompts are real buyer questions, but they structurally shut the brand out: an answer comparing two named products rarely adds a third. In one audit, a run with several of these made the brand look weaker than its category position. Either leave them out, cap them at a few, or report them as their own type. Never let them drag down the headline rate unlabelled.

## Locale

Market and language are part of the prompt, not a setting you apply afterwards.

- Decide the country and language before you research demand. In one project the keyword research defaulted to the wrong country, and a career tool for job seekers in one country ended up with prompts about another country's job boards. Every weekly refresh reproduced it, because the source data was wrong, not the wording.
- Write prompts natively in the target language. Translating English prompts gives you English questions in another language.
- Any automated check on prompt quality (length, question shape, banned words) must be relaxed for other languages, never tightened. An English-only rule like "must start with a question word" rejects every Spanish prompt.
- When you collect, set the engine's location to the market where possible, and report each country apart.

## Gates against skew

If you automate any part of this, the filters are where bias hides.

- **Vertical skew.** Our early quality gates decided "is this a real customer problem?" with a hardcoded word list (tool, software, platform, pricing, automate, scale). For a company selling physical ingredients to manufacturers, every candidate prompt was rejected: zero prompts, setup blocked. When we removed the list from one gate, the same assumption turned up in four others, including the competitor extractor ("only software companies") and the few-shot examples that steered the model. Fix: decide relevance relative to the brand's own vocabulary (its capabilities, audience, pain points), and let fixed word lists be advisory at most.
- **Demand contamination.** Keyword expansion pulls in high-volume terms that share a word with the seed and nothing else: "cell phone plans" for a clinic scheduling tool, "vim tools" for a machine learning library, an unrelated retailer for an engineering product. Give every candidate a topical relevance check against the brand profile before it becomes a prompt. Then check the output by reading it: if a prompt would embarrass you on the customer's own dashboard, the filter is wrong.
- **Template leaks.** A fill-in template ("best {tool} for {audience} who want to {job}") breaks the moment a slot gets the wrong part of speech, and produces "who want to choosing task management tools". If you template, check grammar on the output. Better, have a model write the question from the capability and the persona.

## Freeze the set

Once you start tracking, the prompt set is the baseline. Changing it breaks every comparison.

- Keep prompt ids **and text** byte-identical across runs. Add new prompts with new ids; never renumber.
- Number prompts within their cohort ("job-07"), not globally, so adding a cohort doesn't shift every id.
- Recreating prompts on a schedule is a trap. We once had a weekly job that recreated the prompt set under new ids and archived the old ones, which detached every past answer from its prompt and reset the history to "not scanned".
- Change the set deliberately: a user edit, a new product line, a new market. Record the date, and compare old and new prompts separately.

## Checklist

- [ ] Categories come from what the product does, not from keywords.
- [ ] About 5 prompts per category, each from a different angle, each with a real constraint.
- [ ] A job cohort with the category vocabulary banned by a script.
- [ ] Every discovery prompt pinned to a capability.
- [ ] Branded prompts in their own set, excluded from visibility.
- [ ] Head-to-heads capped or reported apart.
- [ ] Country and language fixed before research; prompts written natively.
- [ ] Every prompt read by a human once. Off-topic prompts deleted, not tolerated.
- [ ] Ids frozen.

Template: [templates/prompt-set-worksheet.md](templates/prompt-set-worksheet.md).
