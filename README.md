# LeadSage

[![Demo: three real companies are scored with reasons, an email is drafted with its source, approved, and the audit trail shows every step](docs/images/demo.gif)](https://github.com/Sp-dev5/LeadSage-overview/releases/download/demo-v1/leadsage-demo.mp4)

*68 second demo on three real company websites. Click it for the full-size video. Nothing was sent.*

**Prospect research and first emails for teams that sell to businesses.**

Salespeople spend most of their day reading up on companies, finding the right person and writing "personal" emails one at a time. LeadSage does that work: describe your ideal customer, give it companies, and it researches each one, scores it with reasons, finds who to write to and drafts the emails. A person approves every email before it goes out.

![Leads page: three companies scored, one qualify and two disqualify, with fit, contact and the reason each was held back](docs/images/leads.webp)

*The real app on made-up companies.*

## At a glance

- **Finds and researches companies** from open lists, their own websites, job boards and startup news.
- **Scores each one against your ideal customer** and says why.
- **Drafts a first email and follow-ups** for the right person at each company.
- **A person approves every email**, then it sends from their own Gmail. Replies stop the follow-ups, and "not interested" puts the company on a do-not-contact list.
- **Runs on your laptop** with local models. No paid APIs.

**Built with** Python, FastAPI, SQLite and local open-source language models. 870 automated tests run on every change.

## Results

**Against a person's labels.** 57 companies labelled by hand before scoring (47 made up, 10 real scored from their websites).

| Question | Precision | Recall | False positives | False negatives |
|---|---|---|---|---|
| Worth a rep's time? (qualify or review, against disqualify) | 87% | 100% | 5 of 23 | 0 of 34 |
| Qualify? | 59% | 76% | 9 | 4 |

It never dropped a lead the person wanted, and it is generous at the top: of the 22 it qualified, 8 were labelled review and 1 disqualify. On the 37 companies never used for tuning, 65% match exactly.

**A run on 66 real companies** (from the Y Combinator list and Indian startups, read mostly from their own websites): 55 worth contacting (11 qualify, 24 strong fits held back by one rule, 20 to review), 11 disqualified, 29 emails drafted.

**Sending and replies** were tested end to end on real Gmail: an approved email sent, a "not interested" reply found, the company moved to do-not-contact and its follow-ups stopped.

**What this does not show.** No real sales campaign was run, so there are no reply rates or revenue figures. One person labelled the benchmark.

## The code

The code is in a private repository. To read it or see a live run, request access: message [Sp-dev5 on GitHub](https://github.com/Sp-dev5).
