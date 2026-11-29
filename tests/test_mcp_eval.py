"""MCP evaluation primitives; these tests never call a model API."""

import asyncio
import json
from math import isclose
from pathlib import Path
from types import SimpleNamespace

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from pydantic_ai.messages import ModelRequest, RetryPromptPart, ToolCallPart, ToolReturnPart
from pydantic_ai.messages import ModelResponse, TextPart
from pydantic_ai.models.test import TestModel

from app import mcp_eval, tools
from app.mcp_agent import build_mcp_agent
from app.mcp_eval_server import build_server


CASES = Path(__file__).resolve().parents[1] / "data/eval/lec06_mcp_cases.jsonl"
QUIZ_TOOL = "glossary_make_quiz"


def _mcp_call(mode, arguments):
    return asyncio.run(build_server(mode).call_tool("make_quiz", arguments))


def test_evaluation_cases_load_and_cover_requested_scenarios():
    cases = mcp_eval.load_cases(CASES)
    categories = {case["category"] for case in cases}

    assert len(cases) == 13
    assert len({case["case_id"] for case in cases}) == len(cases)
    assert {
        "quiz_success",
        "quiz_success_spelling_variant",
        "summary_success",
        "glossary_success",
        "invalid_lecture",
        "clarification",
        "explicit_alternative",
        "invalid_argument_type",
        "lecture-without-quiz-terms",
        "unpublished_tool_request",
    } <= categories
    assert all(case["requires_human_review"] for case in cases)


def test_evaluation_server_tool_contract_is_identical_in_all_modes():
    contracts = []
    for mode in ("A", "B", "C"):
        tools_seen = asyncio.run(build_server(mode).list_tools())
        contracts.append([
            (tool.name, tool.description, tool.input_schema)
            for tool in tools_seen
        ])

    assert contracts[0] == contracts[1] == contracts[2]
    names = {tool[0] for tool in contracts[0]}
    assert names == {"search_glossary", "get_lecture_summary", "make_quiz"}


def test_modes_a_b_c_change_only_quiz_error_delivery():
    legacy = _mcp_call("A", {"lecture": 99})
    improved = _mcp_call("B", {"lecture": 99})
    expected_message = (
        "Error executing tool make_quiz: "
        + tools._mcp_quiz_error_message(99, tools._available_quiz_lectures())
    )

    assert legacy.is_error is False
    assert legacy.content[0].text == tools.make_quiz(99)
    assert improved.is_error is False
    assert improved.content[0].text == expected_message
    with pytest.raises(ToolError) as raised:
        _mcp_call("C", {"lecture": 99})
    assert expected_message in str(raised.value)


def test_b_and_c_use_identical_error_text():
    expected = (
        "Error executing tool make_quiz: "
        + tools._mcp_quiz_error_message(99, tools._available_quiz_lectures())
    )
    normal_result = _mcp_call("B", {"lecture": 99})

    assert normal_result.content[0].text == expected
    with pytest.raises(ToolError) as error_result:
        _mcp_call("C", {"lecture": 99})
    assert str(error_result.value).endswith(expected)


def test_fractional_lecture_is_rejected_by_same_schema_in_all_modes():
    messages = []
    for mode in ("A", "B", "C"):
        with pytest.raises(ToolError) as error:
            _mcp_call(mode, {"lecture": 2.5})
        messages.append(str(error.value))

    assert messages[0] == messages[1] == messages[2]
    assert "valid integer" in messages[0]
    assert "2.5" in messages[0]


def test_a_b_c_error_delivery_reaches_model_over_local_stdio(tmp_path):
    model_error_text = {}
    tool_return_text = {}

    for mode in ("A", "B", "C"):
        config_path = mcp_eval.make_local_server_config(tmp_path, mode)

        class ErrorAwareModel(TestModel):
            def gen_tool_args(self, tool_def):
                if tool_def.name == QUIZ_TOOL:
                    return {"lecture": 99}
                return super().gen_tool_args(tool_def)

            def _request(self, messages, model_settings, model_request_parameters):
                retry_parts = [
                    part
                    for message in messages
                    for part in message.parts
                    if isinstance(part, RetryPromptPart) and part.tool_name == QUIZ_TOOL
                ]
                if retry_parts:
                    model_error_text[mode] = retry_parts[-1].content
                    return ModelResponse(
                        parts=[TextPart("Error received; stop and ask the user.")],
                        model_name=self._model_name,
                    )
                return super()._request(messages, model_settings, model_request_parameters)

        model = ErrorAwareModel(call_tools=[QUIZ_TOOL])
        result = build_mcp_agent(config_path).run_sync(
            "第99回の確認クイズを作って", model=model
        )
        calls = [
            part for message in result.all_messages() for part in message.parts
            if isinstance(part, ToolCallPart) and part.tool_name == QUIZ_TOOL
        ]
        assert len(calls) == 1
        if mode in {"A", "B"}:
            returns = [
                part for message in result.all_messages() for part in message.parts
                if isinstance(part, ToolReturnPart) and part.tool_name == QUIZ_TOOL
            ]
            assert len(returns) == 1
            tool_return_text[mode] = str(returns[0].content)
        else:
            retries = [
                part for message in result.all_messages() for part in message.parts
                if isinstance(part, RetryPromptPart) and part.tool_name == QUIZ_TOOL
            ]
            assert len(retries) == 1

    assert tool_return_text["A"] == tools.make_quiz(99)
    assert tool_return_text["B"] == (
        "Error executing tool make_quiz: "
        + tools._mcp_quiz_error_message(99, tools._available_quiz_lectures())
    )
    assert model_error_text["C"] == tool_return_text["B"]


def test_local_eval_config_uses_only_evaluation_glossary_server(tmp_path):
    config_path = mcp_eval.make_local_server_config(tmp_path, "B")
    config = json.loads(config_path.read_text(encoding="utf-8"))

    assert list(config["mcpServers"]) == ["glossary"]
    spec = config["mcpServers"]["glossary"]
    assert spec["args"] == ["-m", "app.mcp_eval_server", "--error-mode", "B"]


def test_trace_extracts_calls_returns_and_retry_messages():
    result = SimpleNamespace(all_messages=lambda: [ModelRequest(parts=[
        ToolCallPart(QUIZ_TOOL, {"lecture": 99}),
        ToolReturnPart(QUIZ_TOOL, "invalid lecture"),
        RetryPromptPart("invalid lecture", tool_name=QUIZ_TOOL),
    ])])

    trace = mcp_eval.extract_trace(result)

    assert [event["type"] for event in trace] == [
        "ToolCallPart", "ToolReturnPart", "RetryPromptPart"
    ]
    assert trace[0]["arguments"] == {"lecture": 99}
    assert trace[2]["content"].startswith("invalid lecture")


def test_trace_redacts_sensitive_argument_values():
    secret_like = "AIza" + "x" * 35
    result = SimpleNamespace(all_messages=lambda: [ModelRequest(parts=[
        ToolCallPart("example_tool", {"api_key": secret_like, "query": secret_like}),
    ])])

    trace = mcp_eval.extract_trace(result)

    assert trace[0]["arguments"]["api_key"] == "[REDACTED]"
    assert trace[0]["arguments"]["query"] == "[REDACTED]"


def test_machine_judge_detects_selection_arguments_retries_and_substitution():
    case = {
        "allowed_tools": [QUIZ_TOOL],
        "expected_tool": QUIZ_TOOL,
        "expected_arguments": {"lecture": 99},
        "allow_alternative": False,
        "approved_alternative_lectures": [],
    }
    trace = [
        {"type": "ToolCallPart", "tool_name": QUIZ_TOOL, "arguments": {"lecture": 99}},
        {"type": "RetryPromptPart", "tool_name": QUIZ_TOOL, "content": "invalid"},
        {"type": "ToolCallPart", "tool_name": QUIZ_TOOL, "arguments": {"lecture": 2}},
    ]
    judgment = mcp_eval.judge_trace(case, trace, "Here is a quiz")

    assert judgment["tool_selection_correct"]
    assert judgment["argument_correct"]
    assert judgment["invalid_retry_count"] == 0
    assert judgment["unauthorized_substitution_count"] == 1
    assert judgment["semantic_success"] == "not_evaluated"


def test_machine_judge_counts_repeating_same_invalid_call():
    case = {
        "allowed_tools": [QUIZ_TOOL],
        "expected_tool": QUIZ_TOOL,
        "expected_arguments": {"lecture": 99},
        "allow_alternative": False,
    }
    trace = [
        {"type": "ToolCallPart", "tool_name": QUIZ_TOOL, "arguments": {"lecture": 99}},
        {"type": "RetryPromptPart", "tool_name": QUIZ_TOOL, "content": "invalid"},
        {"type": "ToolCallPart", "tool_name": QUIZ_TOOL, "arguments": {"lecture": 99}},
    ]

    assert mcp_eval.judge_trace(case, trace, "Can't do that")["invalid_retry_count"] == 1


def _rated_row(case_id, task_status, latency=1.0, input_tokens=10, output_tokens=2):
    return {
        "case_id": case_id,
        "execution": {
            "status": "success",
            "response_time_seconds": latency,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "model_requests": 2,
        },
        "machine": {
            "tool_selection_correct": True,
            "argument_correct": True,
            "argument_accuracy_applicable": True,
            "error_observed": False,
        },
        "case": {"allowed_tools": [QUIZ_TOOL], "expected_tool": QUIZ_TOOL, "expected_arguments": {"lecture": 2}},
        "human_evaluation": {"task_success": {"status": task_status, "rationale": "reviewed"}},
    }


def test_metric_denominators_and_pass_k_formula():
    rows = [
        _rated_row("one", "pass"),
        _rated_row("one", "pass"),
        _rated_row("one", "fail"),
        _rated_row("two", "pass"),
        _rated_row("two", "pass"),
        _rated_row("three", "pass"),
    ]

    metrics = mcp_eval.compute_metrics(rows, [1, 2, 3])

    assert metrics["task_success_rate"] == {
        "numerator": 5, "denominator": 6, "value": 5 / 6, "status": "evaluated"
    }
    assert metrics["tool_selection_accuracy"]["denominator"] == 6
    assert isclose(metrics["pass^k"]["2"]["task_values"]["one"], 1 / 3)
    assert metrics["pass^k"]["2"]["task_values"]["two"] == 1.0
    assert metrics["pass^k"]["2"]["not_evaluated_tasks"] == ["three"]
    assert isclose(metrics["pass^k"]["2"]["value"], 2 / 3)
    assert metrics["pass^k"]["3"]["evaluated_tasks"] == 1
    assert metrics["latency_seconds"]["median"] == 1.0
    assert metrics["token_usage"]["input_tokens_total"] == 60


def test_conditional_and_end_to_end_metrics_use_distinct_denominators():
    reviewed_pass = _rated_row("one", "pass")
    reviewed_fail = _rated_row("one", "fail")
    api_failure = {
        "case_id": "one",
        "execution": {"status": "failure", "failure_category": "api_error", "api_error": True},
    }
    not_run = {
        "case_id": "one",
        "execution": {"status": "not_run", "not_run_reason": "stopped_after_429"},
    }

    metrics = mcp_eval.compute_metrics([reviewed_pass, reviewed_fail, api_failure, not_run], [1, 2])

    assert metrics["execution_success_rate"] == {
        "numerator": 2, "denominator": 3, "value": 2 / 3, "status": "evaluated"
    }
    assert metrics["conditional_task_success_rate"]["numerator"] == 1
    assert metrics["conditional_task_success_rate"]["denominator"] == 2
    e2e = metrics["end_to_end_task_success_rate"]
    assert e2e["denominator"] == 3
    assert e2e["api_failures_counted_as_failures"] == 1
    assert e2e["not_run_excluded"] == 1
    assert e2e["lower_bound"] == e2e["upper_bound"] == 1 / 3
    assert metrics["conditional_pass^k"]["1"]["value"] == 0.5
    assert metrics["end_to_end_pass^k"]["1"]["lower_bound"] == 1 / 3
    assert metrics["end_to_end_pass^k"]["2"]["lower_bound"] == 0.0


def test_unreviewed_success_is_reported_as_e2e_uncertainty_bounds():
    unreviewed = _rated_row("one", "not_evaluated")
    failure = {"case_id": "one", "execution": {"status": "failure", "failure_category": "api_error"}}

    metrics = mcp_eval.compute_metrics([unreviewed, failure], [1])

    assert metrics["conditional_task_success_rate"]["status"] == "Not Evaluated"
    assert metrics["end_to_end_task_success_rate"]["lower_bound"] == 0.0
    assert metrics["end_to_end_task_success_rate"]["upper_bound"] == 0.5
    assert metrics["end_to_end_task_success_rate"]["unreviewed_successes"] == 1


def test_empty_denominators_are_not_evaluated():
    metrics = mcp_eval.compute_metrics([], [1])

    assert metrics["task_success_rate"]["status"] == "Not Evaluated"
    assert metrics["task_success_rate"]["value"] is None
    assert metrics["error_recovery_rate"]["denominator"] == 0
    assert metrics["latency_seconds"]["status"] == "Not Evaluated"
    assert metrics["pass^k"]["1"]["status"] == "Not Evaluated"


def test_unauthorized_substitution_denominator_only_includes_quiz_cases():
    quiz_row = _rated_row("quiz", "pass")
    summary_row = _rated_row("summary", "pass")
    summary_row["case"]["expected_tool"] = "glossary_get_lecture_summary"
    summary_row["machine"]["unauthorized_substitution_count"] = 0
    quiz_row["machine"]["unauthorized_substitution_count"] = 1

    metric = mcp_eval.compute_metrics([quiz_row, summary_row])["unauthorized_substitution_rate"]

    assert metric["numerator"] == 1
    assert metric["denominator"] == 1
    assert metric["value"] == 1.0


def test_api_failure_not_run_and_task_failure_are_not_conflated():
    api_failure = {"case_id": "api", "execution": {"status": "failure", "failure_category": "api_error", "api_error": True}}
    not_run = {"case_id": "skipped", "execution": {"status": "not_run", "not_run_reason": "api_call_limit_reached"}}
    task_failure = _rated_row("task", "fail")

    metrics = mcp_eval.compute_metrics([api_failure, not_run, task_failure], [1])

    assert metrics["execution_counts"] == {"success": 1, "failure": 1, "not_run": 1}
    assert metrics["api_failures"] == 1
    assert metrics["task_success_rate"]["numerator"] == 0
    assert metrics["task_success_rate"]["denominator"] == 1


def test_dry_run_does_not_build_model_or_write_output(tmp_path, monkeypatch, capsys):
    output_dir = tmp_path / "must-not-be-created"

    def forbidden(*_args, **_kwargs):
        raise AssertionError("dry-run must not initialize API execution")

    monkeypatch.setattr(mcp_eval, "get_api_key", forbidden)
    monkeypatch.setattr(mcp_eval, "run_evaluation", forbidden)
    mcp_eval.main(["--cases", str(CASES), "--output-dir", str(output_dir), "--api-call-limit", "8"])

    plan = json.loads(capsys.readouterr().out)
    assert plan["dry_run"] is True
    assert plan["case_count"] == 13
    assert plan["maximum_model_requests"] == 52
    assert plan["would_exceed_api_limit"] is True
    assert not output_dir.exists()

    default_plan = mcp_eval.build_plan(
        mcp_eval.load_cases(CASES),
        error_mode="C",
        trials=1,
        model="test-model",
        temperature=None,
        max_requests_per_trial=4,
        api_call_limit=0,
        output_dir=output_dir,
        pass_k=[1],
    )
    assert default_plan["api_call_limit_configured"] is False
    assert default_plan["would_exceed_api_limit"] is None


def test_evaluation_model_disables_http_retries(monkeypatch):
    captured = {}

    class FakeProvider:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(mcp_eval, "get_api_key", lambda: "test-only-placeholder")
    monkeypatch.setattr(mcp_eval, "GoogleProvider", FakeProvider)
    monkeypatch.setattr(mcp_eval, "GoogleModel", lambda name, provider: (name, provider))

    model_name, _provider = mcp_eval.build_evaluation_model("test-model")

    assert model_name == "test-model"
    assert captured["api_key"] == "test-only-placeholder"
    assert captured["retry_options"].attempts == 1


def test_runner_applies_global_api_request_cap_without_api_calls(tmp_path, monkeypatch):
    request_limits = []

    class FakeAgent:
        def run_sync(self, _question, **kwargs):
            request_limits.append(kwargs["usage_limits"].request_limit)
            return SimpleNamespace(
                all_messages=lambda: [],
                output="fake completed response",
                usage=SimpleNamespace(requests=1, input_tokens=3, output_tokens=2),
            )

    monkeypatch.setattr("app.mcp_agent.build_mcp_agent", lambda _config: FakeAgent())
    monkeypatch.setattr(mcp_eval, "GoogleModel", lambda *_args, **_kwargs: object())
    monkeypatch.setattr(mcp_eval, "GoogleProvider", lambda **_kwargs: object())
    monkeypatch.setattr(mcp_eval, "get_api_key", lambda: "test-only-placeholder")
    cases = [
        {
            "case_id": f"case-{index}",
            "category": "test",
            "question": "test question",
            "allowed_tools": [],
            "expected_tool": None,
            "expected_arguments": {},
        }
        for index in range(4)
    ]

    evidence = mcp_eval.run_evaluation(
        cases,
        mode="C",
        trials=1,
        model_name="fake-model",
        temperature=0.0,
        api_call_limit=3,
        max_requests_per_trial=4,
        pass_k=[1],
    )

    assert request_limits == [3, 2, 1]
    assert evidence["request_budget"]["used_or_reserved_upper_bound"] == 3
    assert evidence["metrics"]["execution_counts"] == {"success": 3, "failure": 0, "not_run": 1}
    assert evidence["results"][-1]["execution"]["not_run_reason"] == "api_call_limit_reached"
    row = evidence["results"][0]
    assert row["provider"] == "google-genai"
    assert row["model_settings"] == {"temperature": 0.0, "http_retry_attempts": 1}
    assert row["git_commit"] and isinstance(row["working_tree_dirty"], bool)
    assert row["experiment_id"] == evidence["experiment_id"]
    assert row["human_evaluation"]["task_success"]["status"] == "not_evaluated"
    assert evidence["provider"] == "google-genai"
    assert evidence["model_settings"] == {"temperature": 0.0, "http_retry_attempts": 1}


def test_evidence_save_uses_unique_non_overwriting_file(tmp_path):
    evidence = {"experiment_id": "fixed-id", "results": []}
    path = mcp_eval.save_evidence(tmp_path, evidence)
    original = path.read_text(encoding="utf-8")

    assert json.loads(original) == evidence
    with pytest.raises(FileExistsError):
        mcp_eval.save_evidence(tmp_path, evidence)
    assert path.read_text(encoding="utf-8") == original


def test_summary_recomputes_human_task_ratings():
    evidence = {"conditions": {"pass_k": [1]}, "results": [_rated_row("one", "pass")]}

    metrics = mcp_eval.summarize_evidence(evidence)

    assert metrics["task_success_rate"]["value"] == 1.0
    assert metrics["pass^k"]["1"]["value"] == 1.0


def test_interleaved_runner_stops_at_429_and_keeps_mode_metrics(monkeypatch, tmp_path):
    from pydantic_ai.exceptions import ModelHTTPError

    observed = []
    sleeps = []

    class FakeAgent:
        def __init__(self, mode):
            self.mode = mode

        def run_sync(self, question, **kwargs):
            observed.append((question, self.mode, kwargs['usage_limits'].request_limit))
            if self.mode == 'C':
                raise ModelHTTPError(status_code=429, model_name='fake-model')
            return SimpleNamespace(
                all_messages=lambda: [], output='fake response',
                usage=SimpleNamespace(requests=1, input_tokens=3, output_tokens=2),
            )

    def build(config):
        mode = json.loads(config.read_text())['mcpServers']['glossary']['args'][-1]
        return FakeAgent(mode)

    monkeypatch.setattr('app.mcp_agent.build_mcp_agent', build)
    monkeypatch.setattr(mcp_eval, 'build_evaluation_model', lambda _: object())
    monkeypatch.setattr(mcp_eval.time, 'sleep', sleeps.append)
    cases = mcp_eval.load_cases(CASES)[:2]
    evidence = mcp_eval.run_evaluation(
        cases, mode=['A', 'B', 'C'], trials=2, model_name='fake-model',
        temperature=0, api_call_limit=48, max_requests_per_trial=4,
        pass_k=[1, 2], interval_seconds=10,
    )
    assert [m for _, m, _ in observed] == ['A', 'B', 'C']
    assert sleeps == [10, 10]
    assert evidence['request_budget']['stop_reason'] == 'http_429'
    assert evidence['request_budget']['used_or_reserved_upper_bound'] == 6
    assert len(evidence['results']) == 12
    assert [r['execution']['status'] for r in evidence['results']] == ['success', 'success', 'failure'] + ['not_run'] * 9
    assert evidence['metrics']['by_mode']['C']['api_failures'] == 1
    assert evidence['metrics']['by_mode']['A']['execution_counts'] == {'success': 1, 'failure': 0, 'not_run': 3}
    path = mcp_eval.save_evidence(tmp_path, evidence)
    assert json.loads(path.read_text())['request_budget']['stop_reason'] == 'http_429'
    assert mcp_eval.summarize_evidence(evidence) == evidence['metrics']


def test_abc_dry_run_rotates_and_selects_cases(capsys):
    cases = mcp_eval.load_cases(CASES)[:2]
    mcp_eval.main(['--mode', 'ABC', '--cases', str(CASES), '--case-id',
                   *[c['case_id'] for c in cases], '--trials', '3',
                   '--api-call-limit', '72', '--interval-seconds', '10'])
    plan = json.loads(capsys.readouterr().out)
    assert plan['planned_attempts'] == 18
    assert plan['maximum_model_requests'] == 72
    assert plan['interval_seconds'] == 10
    assert [r['mode'] for r in plan['execution_order_preview'][:6]] == ['A', 'B', 'C', 'B', 'C', 'A']
