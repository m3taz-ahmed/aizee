# Prompt set worksheet

Fill top to bottom. Read the method first: [../prompt-research.md](../prompt-research.md).

## 1. Market

- Brand:
- Domain(s), including docs/blog/help hosts:
- Country:
- Language:
- Other products with the same name (name, domain):

## 2. Capabilities

What the product actually does, from its own site and docs. One line each, with the page that shows it.

| cap id | capability, job or pain point | source page |
|---|---|---|
| cap-01 | | |
| cap-02 | | |

## 3. Buyer-intent categories

One capability or intent each, distinct, in the buyer's words. 8 to 20.

| category | intent (discovery, comparison, evaluation, use case) | covers caps |
|---|---|---|
| | | |

## 4. Personas

Who asks. Role, company size, situation.

| persona | role | situation they're in |
|---|---|---|
| | | |

## 5. Banned words for the job cohort

The category's own vocabulary and every vendor name in the category. Check prompts against this list with a script.

```
banned = [
  # category words
  # vendor names
]
allowed_situation_nouns = [
  # tools the asker already uses: their CRM, framework, phone system
]
```

## 6. Prompts

About 5 per category per cohort. Vary the angle: best, use case, feature, persona, budget or constraint. Every "best X" gets a constraint.

| id | cohort | category | type | caps | persona | prompt |
|---|---|---|---|---|---|---|
| cat-01 | category | | best | cap-01 | | |
| job-01 | job | | howto | cap-01 | | |
| b-01 | branded | | branded | | | |

`cohort`: category, job, branded. `type`: best, persona, alternatives, vs, price, howto, branded.

## 7. Checks before collecting

- [ ] No discovery prompt names the brand.
- [ ] No job prompt contains a banned word (script output pasted below).
- [ ] At most one competitor per category prompt; head-to-heads counted: ___
- [ ] Every discovery prompt has at least one cap id; every cap has at least one prompt.
- [ ] Every prompt read once by a person; off-topic ones deleted.
- [ ] Ids are final. New prompts later get new ids.
