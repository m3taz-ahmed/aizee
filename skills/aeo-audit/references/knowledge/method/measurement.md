# Measurement and attribution

Visibility is a leading indicator. Signups and revenue are the result. Set up both, and be honest about how much of the second you can attribute to the first.

## What you can measure directly

**AI referral visits.** Visits from AI assistants usually carry a referrer from their domain. Track at least:

```
chatgpt.com, chat.openai.com, perplexity.ai, gemini.google.com,
copilot.microsoft.com, claude.ai
```

Make an "AI assistants" channel in your analytics with a regex on source or referrer, placed above the generic referral channel so these visits don't fall into it.

**UTM parameters added by engines.** Some engines append a `utm_source` to the links they cite. We saw ChatGPT's cited links carry `utm_source=openai` when collected through its API. Check your analytics for `utm_source` values containing `openai` or `chatgpt` as well as referrers, and count both into the AI channel.

**Conversions from that channel.** Tie the AI channel to the event you already track (signup, trial, demo booked), so the report shows signups from AI, not only visits.

**Self-reported source.** Add "ChatGPT or another AI assistant" to the "how did you hear about us" field, plus a free-text box. This catches visits the referrer misses.

## What you can't measure directly

- Many AI-driven visits arrive with no referrer: copied links, app traffic, a buyer who read the answer and typed your name into Google later. AI referral counts undercount.
- Branded search impressions (Search Console) and direct traffic often rise when engines name a brand more. Both have other causes. Use them as supporting evidence next to visibility changes, never as proof on their own.

## Landing pages tell you which answers convert

Look at which pages AI visitors land on. They usually land deep in the site, on the page an answer cited, not the homepage. Pages that get AI visits and convert badly are the next page edits: the answer sent the buyer there for a reason, and the page didn't finish the job.

## Write down a baseline

Before you ship fixes, record the last 30 days: AI visits, AI-attributed signups, self-reported AI answers, branded search impressions. Without it, the rerun can only show visibility, not business impact.

Template: the measurement columns in [templates/rerun-log.csv](templates/rerun-log.csv).
