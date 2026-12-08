# Regulated categories: compliance facts that engines get wrong

A pattern cluster from seven audits where compliance and trust facts decide the purchase: a patient navigation health service, a voice agent API selling into healthcare and government, a backend platform, an AI marketing workspace, a messaging API, a B2B finance automation startup, and a small medical device regulatory consultancy.

## Situation

In these categories a buyer filters on certifications, data handling, and regulatory status before anything else. If the engine says "no HIPAA support" or "not certified", the product is out.

## What the audits found

**Compliance claims were wrong in both directions.**

- The voice agent API's own pages contradicted each other on HIPAA "certification" (HIPAA has no certification), on what was included in the price, on latency and on a plan price.
- Its trust centre listed an ISO certification, but the trust centre rendered only with JavaScript. The public security page listed neither the ISO certificate nor any government authorisation.
- The AI marketing workspace said SOC 2 and ISO "certified" on one page while its trust centre said "in progress". The trust centre also rate-limited crawlers.
- The backend platform was described in false claims as "can't self-host", "BAA only on Enterprise" and "US-only".
- The messaging API was SOC 2 and HIPAA compliant per its own security page. Not one answer credited it with either.

**Regulatory status was denied or missed.**

- The health service's regulatory status (it is not a HIPAA covered entity), its terms and its "does not replace your doctor" position were stated correctly only by the one engine that reached its subdomain.
- An online education provider (same pattern, different sector) was approved under several state programmes. Engines denied it.

**Authorities dominate the answers.** In the health category, two national health authorities took over half of all brand mentions and about 14% of citations. The commercial services a buyer might choose between were barely present. Answers lean on authorities; vendors win by being cited by them or by answering what authorities do not.

**Government work is not empty.** In the voice agent audit, one competitor held a high government authorisation and a public sector page. The most cited host in government answers was a small vendor blog with one post per service line, ahead of the client's own site.

**Some sites opted out of AI use.** The finance startup's robots.txt carried a content signal that said AI input was not allowed. Its AI referrals had been dropping.

**Pricing and reimbursement were empty.** The regulatory consultancy was named in zero pricing or reimbursement answers.

## What we recommended

1. One public, crawlable security and compliance page with every certification, its status (achieved, in progress, not applicable), dates and scope. No JavaScript-only trust centre as the only source.
2. Use correct words. "HIPAA compliant" with a BAA, not "HIPAA certified". "SOC 2 Type II report available", not "certified" while in progress.
3. Put compliance facts in comparison tables and facts rows, so engines can quote them next to competitors.
4. Put regulatory status, policies and team pages on the main domain.
5. Review robots.txt and content signals with the AI policy you actually want.
6. Write pages for regulated buyer questions: government procurement, healthcare operations, data residency, BAA terms.

## What shipped and what moved

Not recorded for this cluster.

## Lessons

- In regulated categories, a single wrong compliance claim removes you from the shortlist. Audit those claims first.
- Engines can only credit compliance they can read. A JavaScript trust portal is invisible.
- Overclaiming is as costly as underclaiming. "Certified" while "in progress" will be caught, by engines and by buyers.
- Authorities own the informational answers. Plan to be cited by them, or answer the commercial questions they leave open.
- Check your robots.txt and content signals. An opt-out you forgot about looks like a content problem.
