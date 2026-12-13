"""第8回: 品質ゲートのテスト（APIキー不要）。

FunctionModel は、決めたとおりに応答する偽モデル。1回目は検索を呼び、2回目に回答を返す。
回答に出典があるかどうかで、ゲートの判定が変わることを確かめる。
"""

import json

import pytest
from pydantic_ai.messages import ModelResponse, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.function import FunctionModel

from app import agent as agent_module
from app import gate

HIT = {"page_id": "lec02-main-p052", "lecture": 2, "page": 52, "content": "元の重みは固定し、差分だけを学習する"}
CASE = {"id": "lec02-lora", "question": "LoRAは何を固定しますか？", "expect_lecture": 2}


def fake_model(answer: str) -> FunctionModel:
    def respond(messages, info):
        searched = any(isinstance(p, ToolReturnPart) for m in messages for p in m.parts)
        if not searched:
            return ModelResponse(parts=[ToolCallPart("search_materials", {"query": "LoRA"})])
        return ModelResponse(parts=[TextPart(answer)])

    return FunctionModel(respond)


def test_citation_rule():
    searched, pages = ["search_materials"], {(2, 52)}
    assert gate.check_answer("元の重みは固定します（第2回・PDF p.52）", searched, [], 2, pages)["citation"]
    assert gate.check_answer("第2回 PDF p.51, p.52 を参照", searched, [], 2, pages)["expected_lecture"]
    checks = gate.check_answer("元の重みは固定します。", searched, [], 2, pages)
    assert not checks["citation"] and not checks["expected_lecture"]
    assert not gate.check_answer("（第3回・PDF p.12）", searched, [], 2, pages)["expected_lecture"]


@pytest.mark.parametrize(
    ("answer", "expected"),
    [
        ("第2回・PDF p.52", True),
        ("第2回・PDF p.99", False),
        ("第2回・PDF p.51、第2回・PDF p.52", True),
        ("第2回・PDF p.52、第2回・PDF p.99", False),
        ("第3回・PDF p.52", False),
        ("引用なし", False),
        ("第2回・PDF p.51, p.52", True),
        ("第2回・PDF p.51, p.99", False),
    ],
    ids=["T01", "T02", "T03", "T04", "T05", "T06", "T07", "T08"],
)
def test_citation_validity_matches_all_cited_pages(answer, expected):
    checks = gate.check_answer(answer, ["search_materials"], [], 2, {(2, 51), (2, 52)})

    assert checks["citation_validity"] is expected


@pytest.mark.parametrize(
    ("answer", "retrieved", "expected"),
    [
        ("第2回・PDF p.51", set(), False),
        ("第2回・PDF p.51、第2回・PDF p.51", {(2, 51)}, True),
        ("第2回・PDF p.51、第3回・PDF p.52", {(2, 51), (3, 52)}, True),
        ("第2回・PDF p.51、第3回・PDF p.52", {(2, 51), (2, 52)}, False),
        ("第2回 PDF p52", {(2, 52)}, True),
        ("第2回,PDF p.52", {(2, 52)}, True),
        ("第2回･PDF p.52", {(2, 52)}, True),
        ("第2回、PDF p.52", {(2, 52)}, True),
    ],
    ids=["empty-retrieved", "duplicate", "different-lectures-match", "lecture-page-pair",
         "legacy-no-dot", "legacy-comma", "legacy-halfwidth-dot", "legacy-japanese-comma"],
)
def test_citation_validity_handles_boundaries_and_existing_formats(answer, retrieved, expected):
    checks = gate.check_answer(answer, ["search_materials"], [], 2, retrieved)

    assert checks["citation_validity"] is expected


def test_case_passes_with_citation(monkeypatch):
    monkeypatch.setattr("app.retrieval.search", lambda *args, **kwargs: [HIT])
    r = gate.run_case(agent_module.agent, CASE, fake_model("元の重みは固定します（第2回・PDF p.52）"))
    assert r["passed"]
    assert r["searches"] == 1 and r["requests"] == 2
    assert r["retrieved"] == [(2, 52)]


def test_case_result_can_be_saved_as_json(monkeypatch, capsys):
    """結果は MLflow とベースラインのファイルに JSON で保存する。保存できない型が混ざらないこと。"""
    from decimal import Decimal

    from pydantic_ai.usage import RunUsage

    monkeypatch.setattr("app.retrieval.search", lambda *args, **kwargs: [HIT])
    monkeypatch.setattr(RunUsage, "cost", property(lambda self: Decimal("0.000123")), raising=False)
    r = gate.run_case(agent_module.agent, CASE, fake_model("元の重みは固定します（第2回・PDF p.52）"))
    assert r["cost_usd"] == 0.000123
    metrics = gate.summarize([[r], [r]])
    assert metrics["citation_validity_rate"] == 1.0
    assert metrics["latency_sec_median"] <= metrics["latency_sec_max"]
    gate.print_summary(metrics, None)
    assert "出典ページの妥当性: 1.00 ± 0.00" in capsys.readouterr().out
    json.dumps({"rounds": [[r]], "metrics": metrics})


def test_case_fails_without_citation(monkeypatch):
    monkeypatch.setattr("app.retrieval.search", lambda *args, **kwargs: [HIT])
    r = gate.run_case(agent_module.agent, CASE, fake_model("元の重みは固定します。"))
    assert not r["passed"]
    assert not r["checks"]["citation"] and r["checks"]["searched"]


def test_search_error_is_detected(monkeypatch):
    def broken(*args, **kwargs):
        raise FileNotFoundError("検索DBがありません。")

    monkeypatch.setattr("app.retrieval.search", broken)
    r = gate.run_case(agent_module.agent, CASE, fake_model("（第2回・PDF p.52）"))
    assert not r["checks"]["no_search_error"] and not r["passed"]


def test_fingerprint_detects_instruction_change(monkeypatch):
    config = gate.load_gate_config()
    before = gate.fingerprint(agent_module, config)
    monkeypatch.setattr(
        agent_module,
        "BASIC_RAG_INSTRUCTIONS",
        agent_module.BASIC_RAG_INSTRUCTIONS + "- 口調はていねいにする。\n",
    )
    after = gate.fingerprint(agent_module, config)
    assert gate.changed_categories(after, before) == ["指示"]


def test_fingerprint_includes_evaluation_rule_version():
    fingerprint = gate.fingerprint(agent_module, gate.load_gate_config())

    assert fingerprint["evaluation_rules_sha"] == gate.evaluation_rules_sha()


def test_fingerprint_matches_instructions_used_by_default_agent():
    observed_instructions = []

    def respond(messages, info):
        observed_instructions.append(info.instructions)
        return ModelResponse(parts=[TextPart("確認しました")])

    agent_module.agent.run_sync("テスト", model=FunctionModel(respond))
    fingerprint = gate.fingerprint(agent_module, gate.load_gate_config())

    assert observed_instructions == [agent_module.BASIC_RAG_INSTRUCTIONS]
    assert fingerprint["instructions_sha"] == gate.sha(observed_instructions[0])


def test_regression_cases_are_well_formed():
    """ゲートを守るテスト。退行ケースの形が崩れたら、段階0で止まる。"""
    config = gate.load_gate_config()
    assert config["eval_set_version"].startswith("v")
    assert "citation_validity" in config["checks"]
    assert gate.CHECK_NAMES["citation_validity"] == "出典ページの妥当性"
    cases = gate.load_cases(config)
    assert cases
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids)), "id が重複しています"
    for c in cases:
        assert c["question"].strip()
        assert isinstance(c["expect_lecture"], int) and 1 <= c["expect_lecture"] <= 13
    json.dumps(cases, ensure_ascii=False)
