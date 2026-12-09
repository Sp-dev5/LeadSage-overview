import ast
from pathlib import Path

import pytest

from agent import baseline, benchmark, evaluate, fetch, llm
from tests.test_scoring import make_icp

ROW = {"name": "Acme", "my_label": "review", "industry": "B2B", "size": "120 employees",
       "location": "Chennai, India", "url": "https://acme.example", "description": "Software for businesses."}


@pytest.fixture(autouse=True)
def no_model_no_network(monkeypatch):
    def forbidden(*a, **k):
        raise AssertionError("a baseline must not call a model or fetch a page")

    for name in ("generate_structured", "generate_writing", "embed"):
        monkeypatch.setattr(llm, name, forbidden)
    for name in ("fetch_page", "fetch_homepage"):
        monkeypatch.setattr(fetch, name, forbidden)


@pytest.mark.parametrize("size, expected", [
    ("44 employees", "disqualify"), ("45 employees", "review"), ("11-30", "disqualify"),
    ("11-50", "review"), ("unknown", "review"), ("", "review"), ("90,000 employees", "review"),
])
def test_headcount_drops_only_what_is_under_the_floor(size, expected):
    assert baseline.headcount_verdict(make_icp(min_headcount=45), size) == expected


def test_headcount_floor_comes_from_the_icp():
    assert baseline.headcount_verdict(make_icp(min_headcount=10), "20 employees") == "review"
    assert baseline.headcount_verdict(make_icp(min_headcount=30), "20 employees") == "disqualify"


def test_buyer_and_pain_words_come_from_the_icp():
    icp = make_icp(buyer_persona="Head of Plumbing", pain_solved="Leaking pipes")
    _, _, detail = baseline.keyword_score(icp, "120 employees", "Software for businesses with leaking pipes.")
    assert detail["criteria"]["pain match"] == 5
    assert detail["criteria"]["buyer persona fit"] == icp.settings.unknown_score


def test_words_match_whole_words_only():
    assert baseline.has_any("We build an app.", ["app"])
    assert not baseline.has_any("We are happy to help.", ["app"])


def test_a_disqualify_rule_found_by_word_match_disqualifies():
    icp = make_icp()
    verdict, _, detail = baseline.keyword_score(icp, "120 employees", "Software for consumers.")
    assert detail["facts"]["customers"] == "consumers"
    assert verdict == "disqualify"


def test_text_comes_from_the_cache_or_the_typed_description(tmp_path):
    assert baseline.cached_text(ROW, tmp_path) == (ROW["description"], "typed")
    page = fetch.Page(url=ROW["url"], text="Cached words.", fetched_at="2026-10-31", ok=True, error="")
    (tmp_path / "acme.json").write_text(page.model_dump_json(), encoding="utf-8")
    assert baseline.cached_text(ROW, tmp_path) == ("Cached words.", "fetched")


@pytest.mark.parametrize("name", baseline.BASELINES)
def test_benchmark_reads_a_baseline_file_unchanged(name, tmp_path):
    path = tmp_path / "result.csv"
    results = baseline.run(name, [ROW], make_icp(), tmp_path)
    evaluate.write_results(path, results, {"commit": "abc", "dirty": "true", "icp_hash": "x", "scored_at": "d"})
    pairs = benchmark.read_pairs(path)
    assert len(pairs) == 1 and pairs[0].label == "review"


def test_headcount_never_says_qualify():
    icp = make_icp()
    sizes = ["", "1", "44", "45", "200", "5000", "11-5000"]
    assert {baseline.headcount_verdict(icp, s) for s in sizes} <= {"review", "disqualify"}


def test_the_comparison_can_be_read_on_the_labels_before_a_change(tmp_path):
    path = tmp_path / "result.csv"
    path.write_text("name,my_label,ollama_verdict\nAcme,review,review\n", encoding="utf-8")
    text = "\n".join(baseline.comparison({"headcount": path}, {"Acme": "disqualify"}))
    current, before = text.split("Labels before any were changed")
    assert "1 of 1" in current and "0 of 1" in before


def test_baseline_never_imports_the_model_module():
    tree = ast.parse(Path(baseline.__file__).read_text(encoding="utf-8"))
    names = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    modules = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert "llm" not in names and "agent.llm" not in modules and "agent.llm" not in names
