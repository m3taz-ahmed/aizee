# Category leaders: first overall, losing on specific lines

A pattern cluster from five audits of companies that already led or nearly led their category: a large compensation data site, a creator payments platform, a cloud hosting platform, a voice agent API, and a communications API company. Pikkit, a public case, fits the same pattern (see [pikkit-category-leader-fixes-its-facts.md](pikkit-category-leader-fixes-its-facts.md)).

## Situation

These companies did not need to be "discovered". They needed to know where they were losing and why, without a report that just said "you're number one".

## What the audits found

**The pooled score flatters a leader.**

- The compensation data site was named in about 63% of category answers and first of about 150 rivals. But it was 6th on employer-side benchmarking, weak on offer letter questions, 11th on recruiting, and most answers on vesting and benefits named no product.
- The hosting platform topped a pooled leaderboard of its own topics. Broken out by topic, it was 6th on static sites (about 37% vs about 93% for the leader) and 4% to 8% on background jobs, compliance and self-hosting.
- The creator payments platform was third behind two rivals. When it appeared next to its closest rival, the rival was listed first in about two thirds of those answers, usually framed around fees. In over 100 answers, a feature it offered was credited to rivals.
- The voice agent API was third in category answers. About 64% of job answers named no vendor (about 88% in healthcare operations and collections). Of the answers that named it, about half framed it as an outbound campaign tool, though its site now leads with regulated inbound work.

**Rivals can own the label, not the problem.** In the voice agent enterprise audit, two well-funded competitors appeared in dozens of "AI customer service agent" answers and in zero of about 675 job answers. They owned the category label. Nobody owned the buyer's problem. The client was named in 0 of 10 "alternatives to those competitors" answers, despite having alternatives pages.

**Robots rules split engines.** The compensation data site's robots.txt allowed Google's AI crawler only on certain paths, and missed several important ones. Gemini cited the site in about 2% of sourced answers. ChatGPT cited it in about 47%. Another large review site showed the same split. A separate audit saw the same thing: a main site blocked Google's AI crawler and the docs host did not; Gemini cited only the docs. This is a consistent pattern, not proven cause.

**The leader's own site caused false claims.** The creator payments platform's pages said "paid instantly" in places, gave two different creator counts, and two different country counts. Engines repeated all of them.

**A big rival announcement changed the story.** A partnership between the compensation site and a competitor was announced the day of the audit. Engines would not know it for a while.

**First-party listicles can backfire in Google.** The communications API company's first-party "best X" resource pages had dropped in Google. AI answers were still citing those pages anyway.

## What we recommended

1. Lead the report with per-topic rank, not the overall score. "First in 15 of 18 topics" is honest and shows the three to fix.
2. Fix robots.txt rules per crawler and per path. Check the paths without trailing slashes too.
3. One version of every number: payouts, user counts, countries, fees.
4. Pages for the weak lines, written as the buyer's question (employer benchmarking, offer letters, static sites, background jobs).
5. For the voice agent API: reframe key pages around the current product, and win the buyer's problem where the category leaders are absent.
6. State big announcements (partnerships, launches) on your own site in plain words, with a date.
7. For the communications company: stop publishing first-party listicles and get onto third-party ones (see [self-ranked-listicles-stopped-working.md](self-ranked-listicles-stopped-working.md)).

## What shipped and what moved

Pikkit is the only leader in this cluster with a recorded rerun: about +1.4 points in nine days after fact cleanup.

## Lessons

- For a leader, the useful report is the list of lines you lose, not the headline rank.
- Check how answers frame you, not just whether they name you. Being named as the "old use case" is a quiet loss.
- A partial robots rule for one crawler can remove you from one engine. Tabulate cited hosts by engine before blaming content.
- Rivals that own the label often leave the buyer's problem empty. That is where a leader can grow.
