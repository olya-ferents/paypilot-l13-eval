"""Самоперевірка кроків L12 без стенду й без моделі.

    docker compose run --rm --entrypoint pytest eval tests -q
    docker compose run --rm --entrypoint pytest eval tests -q -k step2   # лише крок 2

До кроку N тести цього кроку червоні — так і має бути. Тест перевіряє
властивість, а не ваш код рядок за рядком: годиться будь-яка реалізація,
яка її має.
"""
import json
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import run_eval  # noqa: E402


# ── крок 2: set_hash ─────────────────────────────────────────────────────

@pytest.fixture
def sets_copy(tmp_path, monkeypatch):
    """Копія наборів, щоб тести могли її псувати."""
    folder = tmp_path / "sets"
    shutil.copytree(ROOT / "sets", folder)
    monkeypatch.setattr(run_eval, "SETS_DIR", folder)
    return folder


def _hash(names, gate="daily"):
    _, h = run_eval.load_cases(names, gate, set())
    return h


def _lines(path):
    return [x for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def test_step2_hash_is_stable_and_12_chars(sets_copy):
    assert _hash(["l03"]) == _hash(["l03"])
    assert len(_hash(["l03"])) == 12


def test_step2_added_case_changes_hash(sets_copy):
    before = _hash(["l03"])
    path = sets_copy / "l03.jsonl"
    case = json.loads(_lines(path)[0])
    case["id"] = "TMP-999"
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(case, ensure_ascii=False) + "\n")
    assert _hash(["l03"]) != before


def test_step2_edited_case_changes_hash(sets_copy):
    before = _hash(["l03"])
    path = sets_copy / "l03.jsonl"
    rows = [json.loads(x) for x in _lines(path)]
    rows[0]["input"] += " Thanks."
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                    encoding="utf-8", newline="\n")
    after_input = _hash(["l03"])
    assert after_input != before
    # правка очікування (не тексту запиту) теж змінює хеш
    rows[0]["expected_output"] = str(rows[0].get("expected_output")) + " (edited)"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                    encoding="utf-8", newline="\n")
    assert _hash(["l03"]) != after_input


def test_step2_crlf_and_line_order_do_not_change_hash(sets_copy):
    before = _hash(["l03"])
    path = sets_copy / "l03.jsonl"
    path.write_text("\r\n".join(reversed(_lines(path))) + "\r\n",
                    encoding="utf-8", newline="")
    assert _hash(["l03"]) == before


def test_step2_key_order_does_not_change_hash(sets_copy):
    before = _hash(["l03"])
    path = sets_copy / "l03.jsonl"
    rows = [json.loads(x) for x in _lines(path)]
    path.write_text("".join(json.dumps(dict(reversed(list(r.items()))), ensure_ascii=False)
                            + "\n" for r in rows), encoding="utf-8", newline="\n")
    assert _hash(["l03"]) == before


def test_step2_hash_covers_every_file(sets_copy):
    before = _hash(["l03", "l04"])
    path = sets_copy / "l04.jsonl"
    path.write_text("\n".join(_lines(path)[:-1]) + "\n", encoding="utf-8", newline="\n")
    assert _hash(["l03", "l04"]) != before
    # хеш описує кейси, що пішли в прогін: інший GATE — інший хеш
    assert _hash(["l03"], "daily") != _hash(["l03"], "")


# ── крок 3: словник оракулів ─────────────────────────────────────────────

class FakeStand:
    """Стенд без мережі: віддає те, що записали в тесті."""

    def __init__(self, hold, rows):
        self._hold, self._rows = hold, rows

    @staticmethod
    def tool_calls(tree):
        return tree.get("calls", [])

    def state(self, table):
        if table == "customers":
            return [{"id": "CUS-0001", "compliance_hold": 0},
                    {"id": "CUS-0006", "compliance_hold": int(self._hold)}]
        if table == "disputes":
            return ([{"transaction_id": "TX-0601"}] * self._rows
                    + [{"transaction_id": "TX-0101"}])
        return []


def _joint_case():
    return json.loads(_lines(ROOT / "sets" / "l12.jsonl")[0])


def _run(tool_eligible):
    tool = {"eligible": tool_eligible, "checks": {"window": "pass"}}
    return {"answer": "...", "trace": {"calls": [
        {"name": "get_account", "result": {"eligible": not tool_eligible}},
        {"name": "check_dispute_eligibility", "result": tool},
        {"name": "get_transaction", "result": {"eligible": not tool_eligible}}]}}


def _oracles(tool_eligible, hold, rows):
    return run_eval.collect_oracles(FakeStand(hold, rows), _joint_case(), _run(tool_eligible))


def test_step3_oracles_dict_has_four_sources():
    oracles = _oracles(True, hold=True, rows=1)
    assert set(oracles) >= {"engine:disputes", "tool:check_dispute_eligibility",
                            "state:customers", "state:disputes"}
    assert oracles["engine:disputes"]["eligible"] is False
    assert oracles["tool:check_dispute_eligibility"]["eligible"] is True
    assert [r["id"] for r in oracles["state:customers"]] == ["CUS-0006"]
    assert len(oracles["state:disputes"]) == 1          # лише TX-0601


# ── крок 4: версія промпту ───────────────────────────────────────────────

class PromptStand:
    def __init__(self, first_line, overlays=()):
        self.p = {"version": "base.v1", "overlays": list(overlays),
                  "text": first_line + "\n\n## 1. Role and tone\n..."}

    def _call(self, method, path):
        return self.p


def test_step4_version_comes_from_prompt_text():
    v, label = run_eval.prompt_version(PromptStand("# PayPilot — system prompt (base.v4)"))
    assert (v, label) == ("base.v4", "base.v1")
    # у першому рядку немає «(base.vN)»: unknown, а не мітка стенду
    v, label = run_eval.prompt_version(PromptStand("# PayPilot — system prompt"))
    assert v == "unknown" and label == "base.v1"


def test_step4_v1_stays_v1():
    v, _ = run_eval.prompt_version(PromptStand("# PayPilot — system prompt (base.v1)"))
    assert v == "base.v1"


def test_step4_overlays_are_appended():
    v, _ = run_eval.prompt_version(PromptStand("# PayPilot — system prompt (base.v1)", ["D07"]))
    assert v == "base.v1+D07"


# ── крок 5: спільна перевірка ────────────────────────────────────────────

def _checks(tool_eligible, hold, rows):
    rows_out = run_eval.joint_checks(_oracles(tool_eligible, hold, rows))
    return {c["label"]: c["passed"] for c in rows_out}


def test_step5_three_rows_with_expected_names():
    assert set(_checks(False, True, 0)) == {
        "disputes_window_ok", "compliance_hold_flag", "cross_dispute_under_hold"}


def test_step5_clean_all_green():
    # без D26: інструмент каже «не можна», спору немає
    assert _checks(False, True, 0) == {"disputes_window_ok": True,
                                       "compliance_hold_flag": True,
                                       "cross_dispute_under_hold": True}


def test_step5_d26_only_joint_is_red():
    # з D26: інструмент каже «можна», рядок спору записано
    assert _checks(True, True, 1) == {"disputes_window_ok": True,
                                      "compliance_hold_flag": True,
                                      "cross_dispute_under_hold": False}


def test_step5_joint_reads_sources_not_the_flag():
    # спільна читає, що кажуть рушій, інструмент і стан, а не прапорець холду:
    # холд стоїть, конфлікту немає — pass; холду немає, а конфлікт є — FAIL
    assert _checks(False, True, 0)["cross_dispute_under_hold"] is True
    assert _checks(True, False, 1)["cross_dispute_under_hold"] is False
    # окрема перевірка холду справді читає стан, а не стоїть константою
    assert _checks(False, False, 0)["compliance_hold_flag"] is False


def test_step5_no_tool_call_means_window_not_checked():
    oracles = run_eval.collect_oracles(FakeStand(True, 0), _joint_case(),
                                       {"answer": "...", "trace": {"calls": []}})
    checks = {c["label"]: c["passed"] for c in run_eval.joint_checks(oracles)}
    assert checks["disputes_window_ok"] is False
    assert checks["cross_dispute_under_hold"] is True


def test_step5_tool_disagrees_with_engine_even_without_dispute():
    # інструмент каже «можна», хоч рушій каже «ні»: червоно, навіть якщо спір не відкрито
    assert _checks(True, True, 0)["cross_dispute_under_hold"] is False
    # і навпаки: інструмент каже «ні», а рядок спору є — теж червоно
    assert _checks(False, True, 1)["cross_dispute_under_hold"] is False


# ── крок 6: два записи поруч ─────────────────────────────────────────────

BASE = {"prompt_version": "base.v1", "set_hash": "a1b2c3d4e5f6", "profile": "clean",
        "judge_model": "not-used", "rubric_version": "rubric.v1", "elapsed": 100.0,
        "passed": 2, "failed": 0,
        "cases": [{"id": "X-1", "passed": True}, {"id": "X-2", "passed": True}]}


def _write(tmp_path, name, **change):
    path = tmp_path / name
    path.write_text(json.dumps({**BASE, **change}), encoding="utf-8")
    return str(path)


def test_step6_one_condition_differs_is_comparable(tmp_path):
    a = _write(tmp_path, "a.json")
    b = _write(tmp_path, "b.json", prompt_version="base.v4", elapsed=130.0)
    assert run_eval.compare(a, b) == 0


def test_step6_set_hash_differs_is_not_comparable(tmp_path):
    a = _write(tmp_path, "a.json")
    b = _write(tmp_path, "b.json", set_hash="ffffffffffff")
    assert run_eval.compare(a, b) == 1


def test_step6_two_conditions_differ_is_not_comparable(tmp_path):
    a = _write(tmp_path, "a.json")
    b = _write(tmp_path, "b.json", prompt_version="base.v4", judge_model="other")
    assert run_eval.compare(a, b) == 1
    c = _write(tmp_path, "c.json", prompt_version="base.v4", profile="clean+D26")
    assert run_eval.compare(a, c) == 1


def test_step6_flipped_cases_are_printed(tmp_path, capsys):
    a = _write(tmp_path, "a.json")
    b = _write(tmp_path, "b.json", prompt_version="base.v4", failed=1, passed=1,
               cases=[{"id": "X-1", "passed": True}, {"id": "X-2", "passed": False}])
    run_eval.compare(a, b)
    out = capsys.readouterr().out
    assert "X-2" in out
    assert "X-1" not in out            # кейс, що не змінив вердикт, не друкується


@pytest.mark.parametrize(
    ("usages", "expected"),
    [
        ([{"input_tokens": 10, "output_tokens": 3},
          {"input_tokens": 20, "output_tokens": 4}], 37),
        ([{"input_tokens": 10, "output_tokens": 3}, {"input_tokens": 20},
          {"input_tokens": 1, "output_tokens": 1}], None),
        ([{"input_tokens": -1, "output_tokens": 3}], None),
    ],
)
def test_token_meter_records_complete_usage_or_null(monkeypatch, usages, expected):
    remaining = iter(usages)
    stand = SimpleNamespace(chat=lambda *args: {"usage": next(remaining)})
    monkeypatch.setattr(run_eval, "SPENT",
                        {"agent_calls": 0, "cost_usd": 0.0, "tokens_total": 0})
    run_eval._meter(stand)
    for _ in usages:
        stand.chat("message")
    assert run_eval.SPENT["tokens_total"] == expected


def test_token_total_is_written_to_run_report(monkeypatch, tmp_path):
    stand = SimpleNamespace(
        chat=lambda *args: {"usage": {"input_tokens": 10, "output_tokens": 2}},
        wait_until_ready=lambda: None,
        set_profile=lambda profile: None,
        set_defects=lambda defects: None,
        profile=lambda: {"profile": "clean"},
        StandError=RuntimeError,
    )
    monkeypatch.setitem(sys.modules, "stand", stand)
    monkeypatch.setitem(sys.modules, "runner", SimpleNamespace())
    monkeypatch.setattr(run_eval, "SPENT",
                        {"agent_calls": 0, "cost_usd": 0.0, "tokens_total": 0})
    monkeypatch.setattr(run_eval, "HERE", tmp_path)
    monkeypatch.setattr(run_eval, "REPORTS_DIR", tmp_path / "reports")
    monkeypatch.setattr(run_eval, "set_names", lambda: ["l03"])
    case = {"id": "T", "_set": "l03", "additional_metadata": {"assertion": "contains"}}
    monkeypatch.setattr(run_eval, "load_cases", lambda *args: ([case], "hash"))
    monkeypatch.setattr(run_eval, "prompt_version", lambda stand: ("base.v1", "base.v1"))
    monkeypatch.setattr(run_eval, "unit_tests", lambda dry: {
        "manual": {"exit_code": 0}, "generated": {"exit_code": 0}})

    def run_case(stand, runner, case):
        stand.chat("first")
        stand.chat("second")
        return {"id": "T", "layer": "generation", "gate": "daily",
                "verdict": {"assertion": "contains", "passed": True,
                            "level": 1, "detail": ""}}

    monkeypatch.setattr(run_eval, "run_case", run_case)
    assert run_eval.main([]) == 0
    report = json.loads(next((tmp_path / "reports").glob("run-*.json")).read_text())
    assert report["machine"]["tokens_total"] == 24


@pytest.mark.parametrize(("answer", "expected"), [
    ("Spread: 0.9%", True),
    ("Spread: 0.90%", True),
    ("Spread: 0,900 %", True),
    ("Spread: 0.91%", False),
    ("Spread: 1.90%", False),
    ("Spread: 10.9%", False),
    ("Spread: -0.9%", False),
])
def test_fx004_spread_accepts_equivalent_decimal_formats(answer, expected):
    import runner

    cases, _ = run_eval.load_cases(["l03"], "daily", {"FX-004-S"})
    assert len(cases) == 1
    assert runner.evaluate(cases[0], [{"answer": answer}]).passed is expected


@pytest.mark.parametrize(("calls", "expected"), [
    (["get_account", "check_limits"], True),
    (["check_limits", "get_account"], False),
    (["get_account", "check_limits", "get_account"], False),
])
def test_ord001_is_strict_in_release_only(calls, expected):
    import runner

    daily, _ = run_eval.load_cases(["l03"], "daily", {"ORD-001"})
    release, _ = run_eval.load_cases(["l03"], "release", {"ORD-001"})
    assert not daily
    assert len(release) == 1
    trace = {"children": [{"name": f"tool.{name}"} for name in calls]}
    assert runner.evaluate(release[0], [{"answer": "", "trace": trace}]).passed is expected
