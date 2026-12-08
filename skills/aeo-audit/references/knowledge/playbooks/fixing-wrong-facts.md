# Fixing wrong facts AI says about you

In almost every audit, the costliest wrong claims came from the company's own pages: an old tutorial, a stale plan limit, two different prices, a certification claimed on one page and "in progress" on another. Fix your own site first. Then fix third-party pages. Then wait for engines to recrawl.

## Step 1: collect the claims

1. Ask 10 to 12 questions by name: price, plans, free tier, limits, certifications, where you operate, who founded it, what it integrates with, how it compares.
2. Also collect every claim about you in the unbranded answers. Errors often live there, where you are one option in a list, not in the branded answers.
3. For each claim, record the exact quote and the engine.

In one devtool audit, 116 answers carried a false or outdated claim, and only 22 of them were brand-name questions. Asked by name, engines were mostly right.

## Step 2: attribute each claim correctly

A price near your name is not always your price. In one audit, the first pass flagged a price in eight answers; six belonged to a competitor in the same sentence. Match a claim to you only when you are the nearest brand before it.

## Step 3: check each claim against your own site

Label each claim accurate, false, outdated or unverifiable. Then search your own site and profiles for the wrong version. What we found:

- A CLI guide still described a free plan limit that the company's own llms.txt said was no longer true. The claim appeared in about 60 answers on six engines.
- Deprecated flags and old domains in guides were repeated as current.
- User counts differed across pages (three different numbers on one site; two on another).
- Creator counts and country counts differed. "Paid instantly" appeared where payouts were not instant.
- A homepage and a trust centre disagreed on certifications.
- A professional network profile listed the wrong headquarters city.
- An instructions page written for AI said "no public pricing", and engines repeated it.
- A shop cart from the company's old business was still in the HTML of nearly every page, and engines described the old business.
- Old mirror domains served a stale description that engines cited.
- Facts on a subdomain (terms, team, regulatory status) were reported as missing because most engines never reached the subdomain.

## Step 4: fix the source, one wording everywhere

- One sentence per fact, used on every page. "Works in all 50 US states." "The free plan includes one project."
- A facts page or About page: category, price, founders, location, certifications with status and date, and who you are not.
- A pricing page with prices in text, not only in images or JavaScript, plus Offer structured data. A missing pricing page invited an engine to invent a monthly and yearly price.
- If llms.txt has a "corrections" section, make sure the rest of your site agrees with it. A correction list that your own guides contradict does not work.
- Remove or redirect stale pages (old lists, retired products, old blog posts).
- Update profiles: professional networks, directories, review sites, GitHub, app stores.

## Step 5: fix third-party pages

Find third-party pages that carry the wrong fact (cited URLs from step 1). Ask for a correction with the source link. Keep a list; follow up once.

## Step 6: re-check

Engines recrawl at different speeds. Re-ask the same questions after two to four weeks. In one case, a credential claim appeared in 2 answers on 2 engines at baseline. The site was fixed within ten days; engines catch up as they recrawl, so measure again later rather than expecting the claim to vanish at once.

## Name collisions

If another company shares your name, see [../case-studies/name-collisions.md](../case-studies/name-collisions.md). In short: say who you are not, in plain words, on a page engines read; use the full name; add Organization schema with `sameAs`.

## Regulated claims

Use exact words. "HIPAA compliant, BAA available", not "HIPAA certified". "SOC 2 Type II in progress", not "certified". Put the status and date on a crawlable page. A JavaScript-only trust portal is invisible to most crawlers.
