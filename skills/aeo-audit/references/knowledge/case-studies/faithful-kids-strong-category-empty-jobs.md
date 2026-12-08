# Faithful Kids: strong in its category, absent from the parent's question

Faithful Kids is a Bible app for children. This case is public: the headline numbers appear on the Jam case studies page.

## Situation

A small team with a large blog (hundreds of posts), a big llms.txt and about twenty comparison pages. They wanted to know whether any of it was working.

## What the audit found

The audit asked the same market twice, and kept the two sets apart.

|                           | Category questions ("Bible app for kids") | Job questions (a parent's words, no app vocabulary) |
| ------------------------- | ----------------------------------------- | --------------------------------------------------- |
| Brand named               | about 17%                                 | 1 answer in 360                                     |
| Own site cited            | about 28%                                 | about 1%                                            |
| Answers naming no product | about a third                             | about 80%                                           |

- In the category, it worked. faithfulkids.app was the single most cited domain across all category answers, ahead of much larger brands. On "choosing a Bible app for kids" it was named in 24 of 60 answers.
- It was uneven. "Teaching the Bible by age" was 0 of 60, with most answers naming nobody. Church and homeschool use was about 3%, even though the product gives ministries free accounts.
- In job questions ("the bedtime routine keeps collapsing", "I'm volunteering with other people's kids"), no Bible app appeared at all. Answers were built from ministries, pediatric bodies and publishers, not vendor sites. Only about 5% of citations went to any vendor's own domain.
- The brand was on none of the 22 third-party sites that fed these answers, including roundups listing up to 20 competitors.
- One engine invented a price. It quoted monthly and yearly figures that exist nowhere. There was no pricing page and no Offer schema. Price lived in a homepage block and one line of llms.txt.
- The machine surface was half built. llms.txt was large, but the blog had no RSS feed, and conventional paths such as llms-full.txt returned the 404 page.

## What we recommended

- Tier 1, fixes: a real pricing page with structured price data; the brand named in the opening sentence of pages engines already retrieve; a feed and the missing machine paths.
- Tier 2, six job pages ordered by how empty the question was. Built to be cited by the ministries and publishers those answers trust, not to rank as product pages.
- Tier 3, four category pages, starting with Bible-by-age, the biggest single opening.
- Outreach to the third-party lists that already cite twenty competitors.

## What shipped and what moved

Not measured yet. The public case study is the baseline. A rerun on the same questions is the only fair way to show change.

## Lessons

- Owned content can win a category outright. A focused blog plus comparison pages made a small app the most cited domain.
- The job market is a different market. Measure it separately or the category result hides it.
- Before writing job pages, check who gets cited there. If vendor sites carry 5% of citations, the lever is getting cited by the authorities, not publishing more on your own site.
- A missing pricing page invites invented prices. One engine filled the gap; the others read the homepage correctly.
- When checking a brand matcher, test both directions. The first pass missed "Faithful Kids costs..." and over-counted prices that belonged to competitors in the same sentence.
