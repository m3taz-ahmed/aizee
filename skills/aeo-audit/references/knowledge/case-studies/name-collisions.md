# Name collisions: when AI answers about someone else

A pattern cluster from eight audits where the brand name was shared with another company, an ordinary phrase, or the company's own old product. Companies: a patient navigation health service, a small European regulatory consultancy, a software tool for restoration contractors, an online homeschool provider, a design studio, a retrieval API, a database company after a rename, and a synthetic data startup with a separate product name.

## Situation

The brand name was not unique, or the company had changed what it did and kept the name. Each wanted to know why engines described it wrongly or not at all.

## What the audits found

**The engine answered about the wrong company.**

- The health service's name is an ordinary phrase. Asked about it, engines described a primary care chain, a benefits plan, an oncology publisher, a chiropractic practice and a nonprofit. Two engines gave a sign-up route to the wrong organisation. Asked who was on the clinical team, no engine named a real member; two returned full rosters from unrelated clinics.
- The regulatory consultancy shared its name with a large US company and a pharmaceutical importer in a neighbouring country. One engine's search returned none of the consultancy's pages, so it answered with the US company's facts.
- The restoration software's category word collided with a trade. "Restoration software" pricing questions returned property damage software. One engine quoted a roofer's reviews as the client's.
- The homeschool provider used an abbreviation that is also a well-known advocacy group's name. Its tutor feature had the same name as another company.
- The design studio shared a short name with a data software company. One engine mixed the two.
- The retrieval API was confused with a refugee organisation, a consumer appliance brand, and its own retired desktop app.

**Facts that were published were reported as missing.** The health service's turnaround time, privacy policy, terms and team page all existed. Engines said they did not. The cause: those pages lived on a subdomain that three of four engines never reached. The one engine that did reach it got the price, the regulatory status and the scope right, quoting the client's own pages.

**Cited without being named.** Engines often read the client's page and still left the name out. The restoration tool's site was cited in 76 discovery answers and named in 22. The homeschool provider's pages were cited in 51 answers that did not name it.

**A staging site was indexable.** The restoration tool's development subdomain was indexable and cited by one engine.

## What we recommended

1. State the disambiguation on the site. An About or facts page that says who you are, where you are, and who you are not ("not the US company of the same name"). Use Organization schema with `sameAs` links to your real profiles.
2. Use the full name, not the abbreviation, in titles and first sentences.
3. Put critical facts (price, regulatory status, team, policies) on the main domain, or link them prominently from it. Do not hide them on a subdomain.
4. Put the brand name in the first sentence of pages engines already cite.
5. Noindex or password-protect staging and development hosts.
6. When measuring, gate brand matches. Count a mention only with proof it is the company (its domain, a product word, its location). Test the gate in both directions.

## What shipped and what moved

Not recorded for this cluster. These are diagnoses.

## Lessons

- If your name is an ordinary phrase or shared, assume engines will mix you up until your pages say otherwise in plain words.
- Plain substring matching will count "focus on your total wellbeing" as a mention. Your own measurement needs a gate, or the numbers mean nothing.
- Facts on a subdomain may as well not exist for most engines.
- Abbreviations collide. Lead with the full name.
- "Cited but not named" is a fixable problem: name yourself early and often on the pages that get read.
