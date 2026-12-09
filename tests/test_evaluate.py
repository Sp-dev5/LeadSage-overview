"""Grading the scorer against blind labels, as the Label page runs it. No model, no network."""

import csv
import sys
from types import SimpleNamespace

import pytest

from agent import benchmark, evaluate
from agent.llm import OllamaUnreachable

ROWS = [
    {"name": "Acme", "industry": "B2B", "size": "120", "location": "India", "url": "", "description": "Payroll.",
     "my_label": "Qualify"},
    {"name": "Bolt", "industry": "B2C", "size": "80", "location": "India", "url": "", "description": "Games.",
     "my_label": "qualify"},
    {"name": "Cove", "industry": "B2B", "size": "60", "location": "India", "url": "", "description": "Expenses.",
     "my_label": ""},
]


class Scored:
    def __init__(self, verdict, fit):
        self.verdict, self.fit = verdict, fit


@pytest.fixture
def scorer(monkeypatch):
    verdicts = {}
    monkeypatch.setattr(evaluate, "lead_text", lambda row, how: (row["description"], "typed"))

    def score(icp, company):
        outcome = verdicts[company.name]
        if isinstance(outcome, Exception):
            raise outcome
        return Scored(*outcome)

    monkeypatch.setattr(evaluate, "score_with_second_opinion", score)
    return verdicts


def test_only_labelled_rows_are_scored_and_graded(scorer):
    scorer.update(Acme=("review", 60), Bolt=("disqualify", 20))
    lines = []
    results = evaluate.grade_rows(ROWS, icp=None, report=lines.append)
    assert [(r["name"], r["grade"]) for r in results] == [("Acme", "near"), ("Bolt", "MISS")]
    assert evaluate.grade_summary(results) == ["OK 0  near 1  MISS 1  errors 0  (of 2)",
                                               "MISS: Bolt: you qualify, scorer disqualify 20"]
    assert lines[0] == "[1/2] Acme: you qualify, scorer review 60 (near)"


class Rated:
    def __init__(self, criterion, score, quote=""):
        self.criterion, self.score, self.quote = criterion, score, quote


class Scoredetail:
    criteria = [Rated("industry match", 5), Rated("buyer persona fit", 2, "our sales team of six")]
    facts = {"customers": "businesses", "sales_motion": "unknown"}
    disqualifier_hit = False
    disqualifier_reason = "not hit"
    review_flags = ["sales motion unknown", "no quote for the buyer"]
    rejected_quotes = ["buyer: not in the text", "pain: too short"]


def test_the_detail_explains_the_verdict_without_a_new_model_call():
    detail = evaluate.detail_of(Scoredetail())
    assert detail["criteria"] == {"industry match": 5, "buyer persona fit": 2}
    assert detail["quotes"] == {"industry match": "", "buyer persona fit": "our sales team of six"}
    assert detail["facts"]["customers"] == "businesses"
    assert detail["review_flags"] == "sales motion unknown; no quote for the buyer"
    assert detail["rejected_quotes"] == 2


def test_a_disqualifier_reason_is_only_written_when_it_fired():
    score = Scoredetail()
    assert evaluate.detail_of(score)["disqualifier"] == ""
    score.disqualifier_hit = True
    assert evaluate.detail_of(score)["disqualifier"] == "not hit"


def test_the_detail_columns_line_up_with_their_values():
    details = [evaluate.detail_of(Scoredetail()), {}]
    criteria, facts = evaluate.detail_names(details)
    header = evaluate.detail_header(criteria, facts)
    assert header == ["score_industry_match", "score_buyer_persona_fit",
                      "quote_industry_match", "quote_buyer_persona_fit", "disqualifier",
                      "review_flags", "rejected_quotes", "fact_customers", "fact_sales_motion"]
    for detail in details:
        assert len(evaluate.detail_row(detail, criteria, facts)) == len(header)
    assert evaluate.detail_row({}, criteria, facts) == [""] * len(header)


def test_the_quote_columns_carry_the_words_behind_each_model_scored_criterion():
    criteria, facts = evaluate.detail_names([evaluate.detail_of(Scoredetail())])
    row = evaluate.detail_row(evaluate.detail_of(Scoredetail()), criteria, facts)
    header = evaluate.detail_header(criteria, facts)
    assert row[header.index("quote_buyer_persona_fit")] == "our sales team of six"
    assert row[header.index("quote_industry_match")] == ""


def test_a_lead_that_failed_to_score_still_fills_its_row():
    criteria, facts = evaluate.detail_names([{}])
    assert (criteria, facts) == ([], [])
    assert evaluate.detail_row({}, criteria, facts) == ["", "", ""]


def test_one_failed_lead_is_an_error_but_ollama_down_stops_the_run(scorer):
    scorer.update(Acme=RuntimeError("bad json"), Bolt=("qualify", 80))
    results = evaluate.grade_rows(ROWS, icp=None, report=lambda line: None)
    assert [r["grade"] for r in results] == ["ERR", "OK"]
    scorer["Acme"] = OllamaUnreachable("down")
    with pytest.raises(OllamaUnreachable):
        evaluate.grade_rows(ROWS, icp=None, report=lambda line: None)


FULL = "eval_results_leads_ollama.csv"


class Verdict(Scoredetail):
    def __init__(self, verdict, fit):
        self.verdict, self.fit = verdict, fit


@pytest.fixture
def run_main(tmp_path, monkeypatch):
    """evaluate.main on a two-lead file in a temp data folder, with the model, the website and
    the ICP faked. `outcomes[name]` is a list consumed one run at a time: a (verdict, fit) pair,
    or an exception to raise."""
    with (tmp_path / "leads.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(ROWS[0]))
        w.writeheader()
        w.writerows(ROWS[:2])
    (tmp_path / FULL).write_text("the full run, untouched\n", encoding="utf-8")
    outcomes = {}

    def score(icp, company):
        outcome = outcomes[company.name].pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return Verdict(*outcome)

    monkeypatch.setattr(evaluate, "DATA", tmp_path)
    monkeypatch.setattr(evaluate, "load_icp", lambda path: None)
    monkeypatch.setattr(evaluate, "stamp", lambda path: {"commit": "abc1234", "dirty": "false",
                                                         "icp_hash": "aaaaaaaaaaaa", "scored_at": "2026-12-08"})
    monkeypatch.setattr(evaluate, "locate", lambda icp, where: SimpleNamespace(country="India", in_region="yes"))
    monkeypatch.setattr(evaluate, "lead_text", lambda row, how, refetch=False: (row["description"], "typed"))
    monkeypatch.setattr(evaluate, "score_lead", score)

    def run(*args):
        monkeypatch.setattr(sys, "argv", ["evaluate", "--file", "leads.csv", *args])
        evaluate.main()

    return SimpleNamespace(run=run, outcomes=outcomes, data=tmp_path)


def rows_of(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def test_a_names_run_never_overwrites_the_full_results_file(run_main):
    run_main.outcomes.update(Acme=[("qualify", 80)])
    run_main.run("--names", "Acme")
    assert (run_main.data / FULL).read_text(encoding="utf-8") == "the full run, untouched\n"
    assert [r["name"] for r in rows_of(run_main.data / "eval_results_leads_names_ollama.csv")] == ["Acme"]


def test_ollama_down_stops_the_run_and_saves_only_a_partial_file(run_main):
    run_main.outcomes.update(Acme=[("qualify", 80)], Bolt=[OllamaUnreachable("down")])
    with pytest.raises(SystemExit) as stop:
        run_main.run()
    assert stop.value.code == 1
    assert (run_main.data / FULL).read_text(encoding="utf-8") == "the full run, untouched\n"
    saved = rows_of(run_main.data / "eval_results_leads_partial_ollama.csv")
    assert [r["name"] for r in saved] == ["Acme"]
    assert "error" not in {r["ollama_verdict"] for r in saved}


def test_a_lead_that_lost_a_run_is_flagged_against_the_runs_asked_for(run_main):
    run_main.outcomes.update(Acme=[("qualify", 80), RuntimeError("bad json"), ("qualify", 90)],
                             Bolt=[("review", 60)] * 3)
    run_main.run("--runs", "3")
    saved = rows_of(run_main.data / FULL)
    assert {r["name"]: (r["ollama_votes"], r["runs_asked"]) for r in saved} == {"Acme": ("2/2", "3"),
                                                                                "Bolt": ("3/3", "3")}
    assert benchmark.short_of_runs(saved) == [("Acme", 2, 3)]
