# Devtool playbook: be the tool the engine and the coding agent pick

Distilled from about a dozen developer-tool audits: connectivity, hosting, backend, databases, observability, retrieval, media and voice APIs, and our own product. Developers ask AI engines which tool to use, and then a coding agent installs it from your docs. Both steps can fail.

## What is different about devtools

- **Docs are the product page.** ChatGPT leaned on vendor docs more than any other engine (docs appeared in about 55% of its cited answers). Your docs site is what gets read.
- **Claude names more tools.** It named the client most often in several devtool audits, partly because its answers list more products. Collect Claude's answers.
- **Coding-agent questions are empty.** In our own audit, about 93% of answers to "my coding agent keeps picking the other library" named no vendor at all.
- **The rival is often a stack, not a product.** "Postgres plus a server plus Redis plus WebSockets" beat a backend platform in job answers.
- **Being famous for one thing hides the rest.** See [../case-studies/devtool-known-for-one-thing.md](../case-studies/devtool-known-for-one-thing.md).

## Checklist

### Crawlability, per user agent

- [ ] Fetch your docs root, pricing and three deep docs pages as GPTBot, OAI-SearchBot, ChatGPT-User, ClaudeBot, Claude-User, PerplexityBot, Perplexity-User and Google-Extended's host. Check status, `X-Robots-Tag`, canonical, and whether the text is in the HTML.
- [ ] If you serve markdown to agents (`Accept: text/markdown` or by user agent), check that the markdown keeps lists and tables rendered by components. One docs site's markdown dropped every item on a 27-item reference page.
- [ ] Do not send `noindex` on the HTML URL to AI search crawlers. One company did, and ChatGPT cited its docs source repo on GitHub about 47 times against 3 current docs pages.
- [ ] Docs root and component pages must not be JavaScript-only. One docs root was 0 words to a crawler.
- [ ] Read robots.txt per host (www and docs can differ). One main site blocked Google's AI crawler while docs did not, and Gemini cited only the docs.
- [ ] Legacy docs hosts should redirect to the matching page, not the docs home or a 404.

### Your own stale content

- [ ] Search your docs and guides for deprecated flags, old package names, old domains and old version numbers. Engines repeat them as current.
- [ ] If your llms.txt has a "corrections for out-of-date training data" list, search your own guides for each corrected belief. In one audit, the company's own CLI guide said the exact thing its correction list denied.
- [ ] Every link in llms.txt should resolve. One pointed at a 404 GitHub repo.
- [ ] New product pages must exist. In one audit, the MCP page, the agents page and two product pages all returned 404.

### Install from docs alone

- [ ] Give a coding agent only your docs URL and ask it to install and run your hello-world. Note where it guesses.
- [ ] Ask it to write code against your SDK from memory, with no docs. Note what is outdated. Put the current version in a prominent quickstart.
- [ ] Keep one canonical quickstart per language, with the current package name and version, copy-pasteable.
- [ ] Publish the agent-facing surfaces you support: llms.txt, an MCP server if relevant, and listings in MCP registries and skill directories. One voice API had none, while community-written skills for it existed.

### Problem pages

- [ ] Write pages for the problems your newer products solve, in the developer's words, each stating its limits. Examples from audits: fail over between LLM providers, rate limit by API key, SSO in front of an internal app, leaving a retired ingress controller, reaching a home server behind carrier NAT, SSH into a device fleet.
- [ ] Write the "build it yourself" comparison when that is your real competitor.
- [ ] Get onto framework docs, official integration lists and community guides that answer those problems. In one audit, the official docs of a model provider, a protocol site and a connectors directory fed dozens of answers.

### Facts engines need

- [ ] Pricing in text with Offer schema, including usage rates.
- [ ] Limits of the free plan, stated once, the same everywhere.
- [ ] Compliance status on a crawlable page.
- [ ] After a rename, both names on key pages for a long time.

## How to measure

Ask three sets of questions and keep them apart:

1. Category: "best [category] for [use case]".
2. Problem, in the developer's words, with your category vocabulary banned: "my webhook tests break every time I restart my laptop".
3. By name: does the engine know each product line exists and what it does?

If set 3 is right and set 2 is empty, it is an association problem. Write problem pages and get placed where those answers come from.
