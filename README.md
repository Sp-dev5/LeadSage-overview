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

**Built with** Python, FastAPI, SQLite and local open-source language models. The full project has 968 automated tests that run on every pull request; the 669 that need no model are in this repo.

## Results

**Against a person's labels.** The question that costs money is whether a lead is worth a rep's time: qualify or review, against disqualify. Real and made-up companies are reported apart, never added together.

| Set | Exact match | Precision | Recall |
|---|---|---|---|
| **50 real companies, labelled blind** | 40 of 50 | 80% | 91% |
| 10 real companies | 6 of 10 | none labelled disqualify | 100% |
| 47 made-up companies | 40 of 47 | 100% | 100% |

On the 50, it sent a rep 5 companies that should have been dropped and dropped 2 that were wanted. None of the 50 was labelled qualify, so qualify precision cannot be measured there; all 3 it qualified were labelled review.

**Against no model at all.** On the same 50, two rules that use no model match more labels exactly than the scorer, so the models are not shown to add accuracy there.

| On the 50 real companies | Exact match | Precision | Recall |
|---|---|---|---|
| Headcount only (under 45 staff is disqualify, else review) | 43 of 50 | 76% | 100% |
| Keyword matching on the same website text | 42 of 50 | 80% | 91% |
| The scorer, two local models | 40 of 50 | 80% | 91% |

Size decides most of the 50, so a harder test is written down in advance: 40 real companies of 50 to 500 staff, where the scorer must beat the keyword rule by 5 exact matches. It has not been run yet. Terms are in [evaluation](docs/evaluation.md#hard-set-pre-registration).

Two caveats. Seven labels were corrected after the output had been seen; against the original labels the exact matches are 38 of 50, 3 of 10 and 39 of 47. And the rules were adjusted after reading results on these sets, so none is a clean held-out test.

Earlier versions of this page showed 70% and 59% on 57 companies taken together. Those came from a single run on older code without the second opinion the app uses, and are withdrawn.

**A run on 66 real companies** (from the Y Combinator list and Indian startups, read mostly from their own websites, scored before December's rule changes): 55 worth contacting (11 qualify, 24 strong fits held back by one rule, 20 to review), 11 disqualified, 29 emails drafted.

**Sending and replies** were tested end to end on real Gmail: an approved email sent, a "not interested" reply found, the company moved to do-not-contact and its follow-ups stopped.

**What this does not show.** No real sales campaign was run, so there are no reply rates or revenue figures. One person labelled every set, and the same person wrote the rules.

## The code

This repo holds the scoring, evaluation, research and drafting code, the labelled data, and a test suite. The web app, the sending and reply handling, and the server deployment stay private. Request access if you want to see a live run: message [Sp-dev5 on GitHub](https://github.com/Sp-dev5).

| Folder | What's in it |
|---|---|
| `agent/` | Company research, scoring against the ideal customer, quote checking, email drafting, and the benchmark and baseline scripts |
| `data/` | The ideal customer, the labelled sets, the demo list, and the saved results of every benchmark run |
| `tests/` | 669 tests that use fake models, so they need no model and no network |
| `docs/` | [Evaluation](docs/evaluation.md) (method, limits) and [architecture](docs/architecture.md) |

Run the tests with Python 3.12:

```
pip install -r requirements-dev.txt
pytest
```

Running the scorer against real companies needs [Ollama](https://ollama.com) and the models named in `agent/llm.py`. The benchmark (`python -m agent.benchmark`) reads the saved results in `data/` and needs no model.

Licensed under [PolyForm Noncommercial 1.0.0](LICENSE): you can read, run and learn from it, but not use it commercially.

## Who built it

Built by Shaivi Prasad. More of my work, and how to reach me: [sp-dev5.github.io](https://sp-dev5.github.io).
