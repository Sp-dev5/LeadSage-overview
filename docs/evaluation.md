# Evaluation

How well the scorer agrees with a person, measured on companies labelled by hand from the ideal customer's rules before the scorer's answer was seen.

Everything below comes from runs of 8 December 2026 in the shipped configuration, which means the second opinion on borderline leads (`--second-opinion`), three runs per lead with the majority verdict (`--runs 3`), website text where there is a website, and open sales roles from the company's own job board where one can be read. All runs used ICP `06a66f3e0a62`.

The 50 real companies were scored in one run from a clean tree, commit `cadb247`, every lead three runs out of three. An earlier run the same day gave the same verdict and the same fit for all 50; the code between the two changed what is saved to the result file and hardened steps scoring does not use, never the scoring itself. The 10 other real companies and the 47 made-up ones come from that earlier run: commit `8e91fa3` plus a change committed afterwards that saves the quote behind each score into the result files and does not touch scoring. That is why `benchmark.py` prints a warning above those two sets that their files came from an uncommitted tree.

## The headline question: worth a rep's time?

A lead is worth a rep's time if it is qualify or review, not disqualify. This is the decision that costs money. A false negative is a good lead nobody ever sees. A false positive is a lead a rep reads and drops.

| Set | Precision | Recall | False positives | False negatives |
|---|---|---|---|---|
| 50 real companies, labelled blind | 80% | 91% | 5 | 2 |
| 10 real companies | 100% | 100% | 0 | 0 |
| 47 made-up companies | 100% | 100% | 0 | 0 |

**The row to trust is the 50 real companies.** They were found from a public list, labelled by the project owner without seeing any score, and scored from their own websites (45 of them; for BackerKit, Forge Automation, Stayflexi, Fresh Factory and CocuSocial the site could not be read and the typed description from the list was scored instead). None of the 10 other real companies is labelled disqualify, so there was nothing there for the scorer to wrongly keep. The 47 are companies this project invented, so they say more about rule-following than about the world.

On the 50, the scorer sent a rep 5 of the 28 companies the owner would have dropped, and dropped 2 of the 22 the owner wanted kept. The two it dropped are Suger, where a disqualify rule fired on "possible competitor" and its site also reads as a marketplace, which alone caps it at disqualify, and Easol, whose site reads as a services business.

## Compared with no model at all

The same 50 companies and labels, against two rules that call no model:

- **Headcount only.** Under the ideal customer's minimum headcount (45 here) is disqualify, anything else is review. It never says qualify.
- **Keyword matching.** The scorer's own maths, gates, rules and cut-offs, with the model's reading replaced by searching the same website text for words. The buyer and problem words come from the ideal customer; a short fixed list covers things like "software" or "consumers". The list was written before the first run and not changed after it. It does not get the job-board roles the scorer gets. Where the text does not say how a company sells, the keyword rule cannot read the sales motion and parks the company at review: this is a deliberate, known gap of word-matching, not a tuning weakness, and closing it is what the model is for.

| On the 50 | Exact match | Precision | Recall |
|---|---|---|---|
| Headcount only | 43 of 50 | 76% (22 of 29) | 100% (22 of 22) |
| Keyword matching | 42 of 50 | 80% (20 of 25) | 91% (20 of 22) |
| The scorer | 40 of 50 | 80% (20 of 25) | 91% (20 of 22) |

**On this set the models show no clear gain over either rule.** Both rules match more labels exactly. The keyword rule ties the scorer on precision and recall. The headcount rule keeps the 2 wanted companies the scorer dropped, and sends a rep 2 more that were not wanted. The keyword rule and the scorer keep or drop the same way on 46 of the 50. Without job data the scorer matches 42 of the 50, level with the keyword rule. Against the labels as first written, the order is the same: 41, 40 and 38 of 50.

Most of this is headcount. 21 of the 50 are under 45 staff and all 21 are labelled disqualify. Of the other 29, 7 are labelled disqualify: the headcount rule catches none of them, and the keyword rule and the scorer catch 2 each.

What this comparison cannot show:

- **Qualify.** None of the 50 is labelled qualify, so the set cannot test what the models are for: picking out the companies worth writing to first, with a quoted reason.
- **A fair test of the floor.** The minimum of 45 staff was set after these labels had been seen, which helps all three rows.
- **Other customers.** The headcount rule only works when the customer's ideal customer states a size range. Where size does not decide, it has nothing to go on.

## Hard-set pre-registration

The comparison above cannot separate the models from the rules: size decides most of the 50 and none is labelled qualify, so a plain headcount rule wins by design. The honest next test is a set where size cannot decide. This block fixes the terms of that test before any company in it has been seen, so the result counts whichever way it falls.

**The set.** 40 real companies, every one 50 to 500 staff so size cannot separate them. 20 drawn at random over that size band, 20 drawn from an outside job-board search for open sales roles, not from the scorer's own job fetcher. The list of 40 is saved before any company is scored. The owner labels all 40 blind, from the same website text and job data the scorer reads.

**Frozen before the first company is sampled:**
- The scorer is commit `cadb247`. Its scoring files (`agent/score_lead.py`, `agent/llm.py`, `data/icp.json`) are unchanged from there to the commit that adds this block.
- The keyword rule and its word lists (`agent/baseline.py` and `data/keyword_taxonomy.json`) are commit `60b5e58`. They are not changed after the run.
- The scorer runs with `--runs 3` and the majority verdict. The two rules run once each, since they call no model and do not vary.

**Win condition.** The scorer beats the keyword rule by 5 or more on exact match over all 40. This is a practical bar, not statistical proof. The wins and losses are reported side by side with the net and a confidence interval, and the sample is called small: a split such as 8 wins to 3 losses is a net of 5 but is still close to a coin flip under a sign test.

**Recall guard.** A win also requires that the scorer's worth-a-rep recall (qualify plus review) is no lower than the better rule's. An exact-match win bought by dropping companies the owner wanted contacted does not count as a win.

**Not a win condition.** Qualify precision and recall are reported for information only. With about 12 qualifies in 40 they cannot be proven.

**What a win would mean.** The keyword rule reuses the scorer's own gates, maths, rules and cut-offs; only the reading of the text differs. So a win means the model's reading beats word-matching inside the same pipeline, not that the model beats rules. The only pure rule is headcount, and once every company is in the size range it decides nothing.

**If the result is within 3 either way.** Report it as about even, and lead with what the rules cannot do at all: a quoted source behind every verdict and a drafted email.

## Qualify is not measurable on the blind 50

The owner labelled **0 of those 50 qualify**: 22 review, 28 disqualify. With no true positives, qualify precision and recall cannot be computed there. The scorer called 3 of the 50 qualify (Supabase, SkydropX, Solve Intelligence), and all 3 were labelled review.

On the 47 made-up companies, where 11 are labelled qualify, precision is 64% and recall 82%: 9 right, 5 promoted to qualify that the owner put lower, 2 missed. On the 10 real ones, where 4 are labelled qualify, it found 1, missed 3 and promoted 1 other. It is generous at the top on tidy descriptions and misses qualifies on real websites.

This is why the headline above is "worth a rep's time" and not "qualify". Measuring qualify properly needs real companies that are qualifies, and at 0 in 50 that needs far more labels than this project has.

## The sets

| Set | Companies | Text scored | Role |
|---|---|---|---|
| `blind_leads.csv` | 50 real | their own website (45; typed description for 5), plus job boards | Found from a public list, labelled blind; the size floor was set after its labels were in |
| `labelled_leads.csv` | 20 made-up | typed description | Used while writing the rules (tuning set) |
| `unseen_leads.csv` | 15 made-up | typed description | Written and labelled after the first rules |
| `unseen_leads_2.csv` | 12 made-up | typed description | Labelled blind |
| `real_leads.csv` | 10 real | their own website (9; typed description for Tracksuit), plus job boards | Real companies, with job-board evidence |

## Results by set

| Set | Exact | Worth it: precision / recall | Qualify: precision / recall |
|---|---|---|---|
| Real, blind (50) | 40 / 50 (80%) | 80% / 91% | not measurable (0 labelled qualify) |
| Real, with job data (10) | 6 / 10 (60%) | 100% / 100% | 50% / 25% |
| Made-up, tuning (20) | 17 / 20 (85%) | 100% / 100% | 62% / 100% |
| Made-up, held out (15) | 13 / 15 (87%) | 100% / 100% | 67% / 67% |
| Made-up, held out, blind (12) | 10 / 12 (83%) | 100% / 100% | 67% / 67% |
| All made-up (47) | 40 / 47 (85%) | 100% / 100% | 64% / 82% |

The two groups are kept apart on purpose and are never averaged into one headline. The made-up companies have tidy typed descriptions that state who sells and what hurts; real websites mostly do not, which is why the 10 real companies score lowest on exact match while still never dropping a lead the owner wanted.

Rows are the person's label, columns the scorer's verdict.

**50 real companies**

| Label \ scorer | qualify | review | disqualify |
|---|---|---|---|
| **qualify** | 0 | 0 | 0 |
| **review** | 3 | 17 | 2 |
| **disqualify** | 0 | 5 | 23 |

**10 real companies**

| Label \ scorer | qualify | review | disqualify |
|---|---|---|---|
| **qualify** | 1 | 3 | 0 |
| **review** | 1 | 5 | 0 |
| **disqualify** | 0 | 0 | 0 |

**47 made-up companies**

| Label \ scorer | qualify | review | disqualify |
|---|---|---|---|
| **qualify** | 9 | 2 | 0 |
| **review** | 5 | 9 | 0 |
| **disqualify** | 0 | 0 | 22 |

Withdrawn: earlier versions showed 70% exact and 59% qualify precision on 57 companies (one run without the second opinion, on older code, despite saying otherwise) and 39 of 50 agreement against another AI model's labels (not a person's); none of the three should be used.

## What this does not show

- **It is small.** 107 labelled companies in total. One lead moves a percentage by two points on the 50 or the 47, and by ten on the 10. Every number here should be read with that margin, not to the decimal.
- **One person labelled almost everything**, and it is the same person who wrote the rules. A second labeller on the same companies would show how much two people disagree before the scorer is blamed for anything.
- **Rules changed after results had been read.** Two December rules (a sales-tool seller is disqualified; no qualify outside the size range) came from wrong calls on the 47 and the 10, and the 45-staff floor was set after the labels on the 50 were in. No set here is a clean held-out test of the current rules. The two December rules changed no verdict on the 50: the two companies the competitor rule fired on (Suger, RocketSDR) were rescored without either rule, three runs each, and both stayed disqualify.
- **47 of the 107 are invented companies.** They test whether the scorer follows the ICP, not whether the ICP finds buyers.
- **7 labels were changed after their output had been seen**, each because the old label rested on something the scorer cannot know, such as a sales motion that is nowhere in the company's text. Two are in the 50 (Poll Everywhere, DimOrder), three in the 10 (Zluri, Exotel, Tookitaki) and two in the 47 (Mapleleaf Software, Orbital Ledger). The old values are kept in the lead files as `label_before_phase2`. Against the original labels the same run reads **38 of 50** (worth a rep's time 72% / 90%), **3 of 10** (90% / 100%) and **39 of 47** (96% / 96%). The difference is the yardstick moving, not the scorer improving.
- **Runs vary.** The same code on the same text moves one to three verdicts per set between runs, which is why every number here is a majority of three runs. A change smaller than that cannot be measured by a single run.
- **Labels follow the ideal customer's rules, not outcomes.** Agreeing with a person is not the same as finding companies that buy. That needs a real campaign, which was never run.
- **Job-board evidence reaches a minority of real companies.** Of the 50, only 14 have a job board this project can read, and 6 have an open selling role on it. The rest use platforms with no public list (Workday, Rippling, BambooHR) or load their list with JavaScript. So "no sales roles found" almost always means "we could not look", and the scorer treats it that way: it never reads silence as "no sales team".
- **Job data makes the top end more generous, not more accurate.** Adding it to the 50 moved Supabase and SkydropX from review to qualify, both against a review label, so exact match went from 42 to 40 while nothing was corrected. The mechanism is plain in the result files: an open Account Executive posting turns an unknown sales motion into evidence of a sales team.
- **The exact title rule only reads English.** A posted role counts as sales evidence if an ICP title appears in it word for word; SkydropX's "Ejecutivo de Ventas" and "Supervisor(a) de Vendas Outbound" do not match any of them. Those two were only picked up because a model's second pass judged them, and that pass is what the quote check then has to police. Companies hiring in other languages are weaker evidence than they look.
- **A small company hiring several reps is dropped on headcount alone.** Anything under 45 staff is a hard fail, with no exception for sales hiring. On these labels that cost nothing: 21 of the 50 real companies are under 45 and the owner labelled all 21 disqualify. The floor was set after those labels were in, so this is not an independent test of it.

## A pattern the checks cannot catch

The email writer read "Finance teams at more than 900 businesses use Northwind" as Northwind's own finance teams in three of the four drafts written for it ([worked example](examples/northwind-payroll.md)). The quote check passes it because the words are on the page. It is the clearest case of what the checks cannot catch, and the reason a person approves every email.

The same shape shows in scoring. NovaStack was called qualify at fit 85 on a buyer quote that reads "Founder-led sales so far": the quote is real, and it says the opposite of what the score claims.

## How to reproduce

```
python -m agent.evaluate --file blind_leads.csv --text fetched --jobs signals_blind_leads.csv --second-opinion --runs 3
python -m agent.evaluate --file real_leads.csv  --text fetched --jobs signals_leads.csv       --second-opinion --runs 3
python -m agent.evaluate --file labelled_leads.csv  --second-opinion --runs 3
python -m agent.evaluate --file unseen_leads.csv     --second-opinion --runs 3
python -m agent.evaluate --file unseen_leads_2.csv   --second-opinion --runs 3
python -m agent.benchmark
python -m agent.baseline
```

`agent.baseline` needs no model and no network. Its keyword rule reads the website text cached by the scoring run, which is not in the repository: on a fresh copy it reads the one-line descriptions instead, says so, and gives different numbers. The result files behind the table above are in the repository.

Scoring needs `ollama serve` with `qwen3.5:9b` and `qwen3.5:4b`; `benchmark.py` needs no model, it reads the saved result files, which are in the repository. Scoring the real companies again reads their websites and job boards as they are on that day, so those verdicts can differ. Every result row carries the commit, whether the tree was dirty, a hash of the ICP file and the date it was scored, and `benchmark.py` prints a warning above any set whose file was produced by a different setup. A warning that names only a different commit means newer commits exist; on its own it does not mean the scoring changed.
