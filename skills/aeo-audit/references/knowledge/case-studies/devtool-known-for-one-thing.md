# Devtools known for one thing: strong docs, invisible for everything else

A pattern cluster from six developer-tool audits: a developer connectivity tool, a cloud hosting platform, a backend-as-a-service, a time-series database company, a voice agent API, and a media model API. All had good docs. Most were well known for their first product and nearly invisible for the products they launched after.

## Situation

Each company had a famous first product and a newer line it wanted to grow: gateways and security, background jobs and compliance, agent memory, inbound regulated work, and so on. Each assumed AI engines "knew" the newer products because the docs were public and thorough.

## What the audits found

**Strong on the first product, near zero on the rest.**

- The connectivity tool was named in about 94% of answers about its original use case, and in about 1% of answers about API gateways, 0% about LLM apps in production, 0% about edge security. Across about 900 product-area answers it was named in under 8%, and only about 2% described the newer product.
- The hosting platform was named in over 90% of "alternatives to the old incumbent" answers, and in 4% to 8% of answers about background jobs, compliance, database operations and self-hosting.
- The backend-as-a-service was named in about 19% of category answers and about 2% of job answers. It scored 0% in six topic clusters, including durable workflows and background work. In job answers the rival was not another product but a stack: Postgres plus a Node server plus Redis plus WebSockets.
- The database company was named in 99% of time-series answers, and in 3% of agent answers and 1% of data platform answers. Engines defaulted to a different database for agents in every engine.

**Engines knew the products when asked by name.** In brand-name diagnostic questions, all six engines confirmed the newer products existed and described them correctly. So this was an association gap, not a knowledge gap. The newer products were never retrieved for the problem they solve.

**The wrong facts came from the company's own pages.** In every one of these audits, the costliest false claims repeated something on the company's site:

- A stale "free plan limitation" appeared in about 60 answers on all six engines, usually as the reason to pick a competitor. The company's own CLI guide still said it, while its llms.txt said the opposite.
- Deprecated flags and old domain names in guides were repeated in answers. One engine told security teams to block an outdated domain.
- Tutorials and product pages from older versions were repeated as current.
- A product page contradicted the trust centre on certifications. Two pages gave different prices.

**Crawler details mattered more than robots.txt.**

- One docs site served AI search crawlers a markdown copy with a `noindex` header on the HTML URL, while training crawlers got normal HTML. ChatGPT then cited the docs source repository on GitHub about 47 times and only 3 current docs pages. That pattern did not show up in robots.txt at all.
- One docs root returned zero words to a crawler: the page was rendered by JavaScript.
- One company served markdown by user agent, inconsistently, and the markdown version of the pricing page dropped storage prices.
- A rename hurt. The database company's new name appeared in only about 13% of the answers naming it. The rest used the old name.
- Several new product pages returned 404 (an MCP page, an agents page, a lakehouse page).

**Claude named devtools most often.** Where it was collected, Claude named the client more often than other engines, partly because its answers list more products. Collect it for developer tools.

## What we recommended

1. Fix the company's own stale pages first. List every sentence that contradicts the current product and edit it.
2. Check every crawler user agent against docs and pricing pages: status, headers (`X-Robots-Tag`), canonical, and whether the text is in the HTML.
3. Write pages for the problem, in the developer's words: "fail over between LLM providers", "rate limit by API key", "put SSO in front of an internal app", "reach a home server behind carrier NAT". Each one states its limits.
4. Get onto the third-party pages that already answer those problems: framework docs, official integration lists, community guides.
5. For the backend-as-a-service: write the comparison against the do-it-yourself stack, not only against other products.
6. Lead reports with per-topic rank, not the pooled score. A generalist always tops a leaderboard of its own topics.

## What shipped and what moved

These audits ended at the recommendation stage in our records. No reruns are recorded for this cluster. Treat the lessons as diagnosis, not proven lift.

## Lessons

- Being famous for one thing hides you for everything else. Ask problem-worded questions for each product line.
- Diagnostic questions (asked by name) separate "unknown" from "not retrieved". Run them before writing content.
- Audit your own docs for stale statements before blaming the engines. Most wrong claims were copied from the company.
- Test per user agent and read the headers. A noindex on markdown negotiation is invisible from robots.txt.
- After a rename, assume the old name dominates for months. Put both names on key pages.
- When the real competitor is "build it yourself", write that comparison honestly.
