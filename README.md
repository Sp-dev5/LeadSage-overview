# LeadSage

[![Demo: three real companies are scored with reasons, an email is drafted with its source, approved, and the audit trail shows every step](docs/images/demo.gif)](https://github.com/Sp-dev5/LeadSage-overview/releases/download/demo-v1/leadsage-demo.mp4)

*68 second demo on three real company websites. Click it for the full-size video. Nothing was sent.*

**Prospect research and first emails for teams that sell to businesses.**

A lot of a salesperson's day goes into reading up on companies, tracking down the right person to email, and writing "personal" notes one at a time. LeadSage takes that over. You tell it the kind of customer you're after and hand it a list of companies; it reads up on each one, scores it and explains the score, works out who to write to, and drafts the emails. Nothing leaves your outbox until a person has read it and said yes.

![Leads page: three companies scored, one qualify and two disqualify, with fit, contact and the reason each was held back](docs/images/leads.webp)

*The real app on made-up companies.*

## What it does

- Pulls companies from public lists and reads up on each from its website, job boards and startup news.
- Scores a company against your ideal customer and gives the reasons.
- Drafts a first email and follow-ups to the right person at each company.
- Waits for someone to approve each email, then sends it from that person's own Gmail. A reply stops the follow-ups; a "not interested" puts the company on a do-not-contact list.
- Runs on your laptop with local models. No paid APIs.

**Built with** Python, FastAPI, SQLite and local open-source language models. 968 automated tests run on every change.

## Results

**Against a person's labels.** The question that costs money is whether a lead is worth a rep's time: qualify or review, against disqualify. Real and made-up companies are reported apart, never added together.

| Set | Exact match | Precision | Recall |
|---|---|---|---|
| **50 real companies, labelled blind** | 40 of 50 | 80% | 91% |
| 10 real companies | 6 of 10 | none labelled disqualify | 100% |
| 47 made-up companies | 40 of 47 | 100% | 100% |

On the 50, it sent a rep 5 companies that should have been dropped and dropped 2 that were wanted. None of the 50 was labelled qualify, so qualify precision cannot be measured there; all 3 it qualified were labelled review.

Two caveats. Seven labels were corrected after the output had been seen; against the original labels the exact matches are 38 of 50, 3 of 10 and 39 of 47. And the rules were adjusted after reading results on these sets, so none is a clean held-out test.

Earlier versions of this page showed 70% and 59% on 57 companies taken together. Those came from a single run on older code without the second opinion the app uses, and are withdrawn.

**A run on 66 real companies** (from the Y Combinator list and Indian startups, read mostly from their own websites, scored before December's rule changes): 55 worth contacting (11 qualify, 24 strong fits held back by one rule, 20 to review), 11 disqualified, 29 emails drafted.

**Sending and replies** were tested end to end on real Gmail: an approved email sent, a "not interested" reply found, the company moved to do-not-contact and its follow-ups stopped.

**What this does not show.** No real sales campaign was run, so there are no reply rates or revenue figures. One person labelled every set, and the same person wrote the rules.

## The code

The code is in a private repository. To read it or see a live run, request access: message [Sp-dev5 on GitHub](https://github.com/Sp-dev5).

## Who built it

Built by Shaivi Prasad. More of my work, and how to reach me: [sp-dev5.github.io](https://sp-dev5.github.io).
