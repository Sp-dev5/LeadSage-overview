"""What produced a result file, and the benchmark's warning when it is not what is running now.

No model, no network. git is faked, so these pass inside a checkout and outside one.
"""

import subprocess
from datetime import date

from agent import benchmark, evaluate, provenance

NOW = {"commit": "28b7973", "dirty": "false", "icp_hash": "aaaaaaaaaaaa", "scored_at": "2026-12-07"}


def fake_git(monkeypatch, answers: dict[str, str], code: int = 0):
    """Answer `git <first argument>` from `answers`, so no real repository is needed."""
    def run(args, **kwargs):
        return subprocess.CompletedProcess(args, code, stdout=answers.get(args[1], ""), stderr="")
    monkeypatch.setattr(provenance.subprocess, "run", run)


def test_the_stamp_is_the_commit_the_dirty_flag_the_icp_hash_and_the_date(tmp_path, monkeypatch):
    fake_git(monkeypatch, {"rev-parse": "28b7973\n", "status": ""})
    icp = tmp_path / "icp.json"
    icp.write_text('{"a": 1}', encoding="utf-8")
    stamp = provenance.stamp(icp, today=date(2026, 12, 7))
    assert set(stamp) == set(provenance.COLUMNS)
    assert stamp["commit"] == "28b7973"
    assert stamp["dirty"] == "false"
    assert stamp["scored_at"] == "2026-12-07"
    assert len(stamp["icp_hash"]) == 12


def test_a_modified_tracked_file_makes_the_run_dirty(monkeypatch):
    fake_git(monkeypatch, {"status": " M data/icp.json\n"})
    assert provenance.dirty() == "true"
    fake_git(monkeypatch, {"status": ""})
    assert provenance.dirty() == "false"


def test_the_icp_hash_follows_the_file_not_its_name(tmp_path):
    one, two = tmp_path / "icp.json", tmp_path / "variant.json"
    one.write_text('{"min_headcount": 10}', encoding="utf-8")
    two.write_text('{"min_headcount": 45}', encoding="utf-8")
    assert provenance.file_hash(one) != provenance.file_hash(two)
    two.write_text('{"min_headcount": 10}', encoding="utf-8")
    assert provenance.file_hash(one) == provenance.file_hash(two)


def test_without_git_the_columns_read_unknown_and_nothing_crashes(tmp_path, monkeypatch):
    def missing(args, **kwargs):
        raise OSError("no git here")
    monkeypatch.setattr(provenance.subprocess, "run", missing)
    stamp = provenance.stamp(tmp_path / "gone.json", today=date(2026, 12, 7))
    assert stamp == {"commit": "unknown", "dirty": "unknown", "icp_hash": "unknown",
                     "scored_at": "2026-12-07"}


def test_a_folder_that_is_not_a_checkout_reads_unknown(monkeypatch):
    fake_git(monkeypatch, {"rev-parse": ""}, code=128)
    assert provenance.head_commit() == "unknown"
    assert provenance.dirty() == "unknown"


def test_a_matching_file_gets_no_warning():
    assert provenance.warning(dict(NOW), NOW) == ""


def test_a_file_from_another_commit_names_both():
    stamped = dict(NOW, commit="3e7abdc")
    note = provenance.warning(stamped, NOW)
    assert "commit 3e7abdc, you are on 28b7973" in note
    assert "ICP" not in note


def test_a_file_from_another_icp_names_the_icp_not_the_commit():
    note = provenance.warning(dict(NOW, icp_hash="bbbbbbbbbbbb"), NOW)
    assert "ICP bbbbbbbbbbbb, now aaaaaaaaaaaa" in note
    assert "commit" not in note


def test_an_uncommitted_run_says_the_commit_does_not_name_the_whole_setup():
    assert "uncommitted changes" in provenance.warning(dict(NOW, dirty="true"), NOW)
    assert "uncommitted changes" in provenance.warning(dict(NOW), dict(NOW, dirty="true"))


def test_a_file_with_no_provenance_says_so():
    assert provenance.stamp_of([{"name": "Acme", "my_label": "qualify"}]) == {}
    assert "no provenance" in provenance.warning({}, NOW)


def test_the_stamp_is_read_back_off_a_saved_result_file(tmp_path):
    path = tmp_path / "eval_results_x_ollama.csv"
    results = [{"name": "Acme", "label": "qualify", "text_source": "typed", "sales_roles": 0,
                "country": "India", "in_region": "yes",
                "result": evaluate.Result("qualify", 80, "OK", "1/1"), "detail": {}}]
    evaluate.write_results(path, results, dict(NOW))
    assert benchmark.read_stamp(path) == NOW
    assert provenance.warning(benchmark.read_stamp(path), NOW) == ""
    assert benchmark.read_pairs(path) == [benchmark.Pair("qualify", "qualify")]


def test_an_edited_commit_in_a_saved_file_is_caught(tmp_path):
    path = tmp_path / "eval_results_x_ollama.csv"
    results = [{"name": "Acme", "label": "qualify", "text_source": "typed", "sales_roles": 0,
                "country": "India", "in_region": "yes",
                "result": evaluate.Result("qualify", 80, "OK", "1/1"), "detail": {}}]
    evaluate.write_results(path, results, dict(NOW, commit="3e7abdc"))
    assert "3e7abdc" in provenance.warning(benchmark.read_stamp(path), NOW)


def test_rows_pasted_in_from_another_run_are_caught_even_when_the_first_row_looks_clean():
    rows = [dict(NOW, name="Acme"), dict(NOW, name="Bolt"), dict(NOW, name="Cove", commit="2b65d2b")]
    assert provenance.stamp_of(rows) == NOW
    note = provenance.mixed(rows)
    assert "more than one run" in note
    assert "28b7973 (2 rows)" in note and "2b65d2b (1 rows)" in note
    assert "icp_hash" not in note
    assert provenance.mixed([dict(NOW), dict(NOW, scored_at="2026-12-09")]) == ""
    assert provenance.mixed([{"name": "Acme"}, {"name": "Bolt"}]) == ""


def test_the_published_result_files_share_one_icp_and_each_comes_from_one_run():
    stamps = [benchmark.read_stamp(benchmark.DATA / name) for name in benchmark.HUMAN_SETS]
    assert len({s["icp_hash"] for s in stamps}) == 1
    for name in benchmark.HUMAN_SETS:
        assert provenance.mixed(benchmark._read(benchmark.DATA / name)) == "", name
