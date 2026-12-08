# Self-ranked listicles stopped working

A pattern from three engagements: a B2B finance automation startup whose AI and search leads dried up, a communications API company whose own "best X" pages had lost their Google rankings, and a messaging API startup whose comparison pages ranked itself first.

## Situation

All three had published "best X tools" or comparison pages that ranked themselves first. For a while that worked. Then it stopped, or never started.

## What the audits found

**The finance startup: leads fell in one week.**

- The founder said inbound leads from ChatGPT and Claude had dried up over about three months.
- Total Google clicks were rising, but only from glossary and definition posts that never brought buyers. Branded clicks per day roughly halved.
- Its ten self-ranked "best X" listicles fell from about position 7 to about position 22 in Google within a single week. An earlier Google core update had started the slide.
- In AI answers: recommended in about 63 of 300 non-branded answers, but ChatGPT only about 6 of 60.
- About 92% of its AI recommendations needed one of its own pages to be cited in that answer. For a large incumbent, about 20%. It had no independent support: only 3 of about 270 non-owned cited pages named it.
- Claude explicitly discounted vendor self-ranked lists in its answers.
- Its robots.txt also told AI systems not to use its content.

**The communications API company: demoted by Google, still cited by AI.**

- Its first-party resource listicles had dropped in Google. The company decided to publish no more of them.
- AI answers still cited those resource pages.
- The company was named in about 14% of answers for one product line and about 28% for another, across 40 buyer questions on four engines.
- It was missing from 54 of the 68 most cited third-party roundups and benchmarks. Those 54 pages were cited 179 times.
- Where it was measured, it won: three independent benchmark sites ranked it in the top three on latency.

**The messaging API startup: its own comparison pages helped competitors.**

- Its comparison pages ranked itself first, listed price, certification, fallback and SDK facts for competitors, and gave none for itself.
- Engines read those pages, quoted the competitor rows, and left the startup out.
- It was SOC 2 and HIPAA compliant per its security page. No answer credited it.
- About 58% of citations to the top third-party pages went to "best X API" listicles written by competitors. 0 of 53 readable top third-party pages named it.

## What we recommended

- Stop relying on self-ranked lists. If you keep one, disclose that it is yours, include real facts for every entry, yourself included, and accept you may not be first in every row.
- Put hard facts on your own comparison pages: price, certifications, limits, SDKs. Engines quote rows, not claims.
- Move effort to third-party placement: independent roundups, benchmark sites (often a submission form, not a pitch), and directories.
- For the finance startup: redirect or remove thin pages, fix the robots content signal, fix the non-www canonical, and noindex the definition posts that do nothing. A follow-up check found the content signal fixed, about 17 of 96 redirects done, and the rest of the plan still open.
- For the communications company: a target list of cited pages where it was missing or listed low, with a ready-to-paste entry and a sourced number in each pitch.

## What moved

- Finance startup: no recovery recorded at the follow-up. Branded impressions later jumped with no extra clicks, all desktop, non-US, position 1. That looked like rank-tracker or bot traffic, not demand. Do not read impression spikes as recovery without clicks.
- Messaging API: see [what-moved-after-shipping.md](what-moved-after-shipping.md). Its answer pages moved it; the facts row and listing work was still open.

## Lessons

- A self-ranked list is the weakest evidence an engine can find. Some engines say so in the answer.
- If your AI recommendations depend on your own page being cited, you have no independent support. One ranking drop removes you.
- Comparison pages that give facts for rivals and not for you are free advertising for rivals.
- Third-party roundups and benchmarks are where independent support comes from. Rank targets by how often answers cite them.
