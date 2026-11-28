"""Evaluate MCP tool selection, recovery, cost proxies, and reproducibility.

Dry-run is the default. Real model calls require --execute and a positive
--api-call-limit. Evaluation always uses an isolated local glossary server.
"""

import argparse
import hashlib
import json
import math
import re
import statistics
import subprocess
import sys
import tempfile
import time
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from google.genai import types as genai_types
from pydantic_ai import UsageLimits
from pydantic_ai.exceptions import ModelHTTPError, UsageLimitExceeded
from pydantic_ai.messages import RetryPromptPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.providers.google import GoogleProvider

from app.config import MODEL, ROOT, get_api_key
from app.mcp_agent import build_mcp_agent

DEFAULT_CASES = ROOT / "data/eval/lec06_mcp_cases.jsonl"
DEFAULT_OUTPUT_DIR = ROOT / "learning_log/mcp_eval"
HUMAN_REVIEW_FIELDS = ("task_success", "intent_compliance", "answer_quality")
QUIZ_TOOL = "glossary_make_quiz"
QUIZ_ERROR_MODES = ("A", "B", "C")
_SECRET_PATTERNS = (
    re.compile(r"\bAIza[0-9A-Za-z_-]{30,}\b"),
    re.compile(r"(?i)\b(api[_-]?key|gemini_api_key|access_token|secret)\s*[:=]\s*['\"]?[^\s,;]+"),
    re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/-]+=*"),
)


def load_cases(path: Path = DEFAULT_CASES) -> list[dict[str, Any]]:
    """Load and validate the JSONL task set without making network calls."""
    cases = []
    with path.open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            try:
                case = json.loads(line)
            except json.JSONDecodeError as error:
                raise ValueError(f"Invalid JSONL at {path}:{line_number}: {error.msg}") from error
            required = {"case_id", "category", "question", "allowed_tools", "expected_arguments"}
            missing = sorted(required - case.keys())
            if missing:
                raise ValueError(f"Case on line {line_number} is missing: {', '.join(missing)}")
            cases.append(case)
    ids = [case["case_id"] for case in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("MCP evaluation case IDs must be unique")
    return cases


def _normalize_modes(error_mode: str | list[str]) -> list[str]:
    modes = [error_mode] if isinstance(error_mode, str) else list(error_mode)
    if not modes or len(set(modes)) != len(modes) or any(mode not in QUIZ_ERROR_MODES for mode in modes):
        raise ValueError(f"modes must be unique values from {QUIZ_ERROR_MODES}")
    return modes


def build_execution_schedule(
    cases: list[dict[str, Any]], modes: list[str], trials: int
) -> list[tuple[dict[str, Any], int, str]]:
    """Interleave modes within case/trial blocks; rotate starting mode each block."""
    schedule = []
    if len(modes) == 1:
        return [(case, trial, modes[0]) for case in cases for trial in range(1, trials + 1)]
    for trial in range(1, trials + 1):
        for case_index, case in enumerate(cases):
            start = (case_index + trial - 1) % len(modes)
            order = modes[start:] + modes[:start]
            schedule.extend((case, trial, mode) for mode in order)
    return schedule


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _case_set_fingerprint(cases: list[dict[str, Any]]) -> str:
    serialized = json.dumps(cases, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return _sha256_bytes(serialized.encode("utf-8"))


def _implementation_fingerprint() -> str:
    paths = [
        ROOT / "app/mcp_eval.py",
        ROOT / "app/mcp_eval_server.py",
        ROOT / "app/mcp_agent.py",
        ROOT / "app/mcp_server.py",
        ROOT / "app/tools.py",
        ROOT / "app/config.py",
        ROOT / "app/mcp_servers.json",
        ROOT / "data/glossary.json",
        ROOT / "pyproject.toml",
        ROOT / "uv.lock",
        *sorted((ROOT / "data/lectures").glob("*.md")),
    ]
    digest = hashlib.sha256()
    for path in paths:
        digest.update(path.relative_to(ROOT).as_posix().encode("utf-8"))
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()


def build_resume_identity(
    cases: list[dict[str, Any]],
    *,
    modes: str | list[str],
    model: str,
    temperature: float | None,
    trials: int,
    max_requests_per_trial: int,
) -> dict[str, Any]:
    mode_list = _normalize_modes(modes)
    return {
        "modes": mode_list,
        "model": model,
        "temperature": temperature,
        "trials": trials,
        "max_requests_per_trial": max_requests_per_trial,
        "case_set_sha256": _case_set_fingerprint(cases),
        "implementation_sha256": _implementation_fingerprint(),
    }


def validate_resume_identity(evidence: dict[str, Any], identity: dict[str, Any]) -> None:
    previous = evidence.get("resume_identity")
    if previous is None:
        raise ValueError("Cannot resume legacy Evidence: it has no resume_identity fingerprint")
    if previous != identity:
        changed = sorted(key for key in set(previous) | set(identity) if previous.get(key) != identity.get(key))
        raise ValueError(f"Resume conditions differ ({', '.join(changed)}); use a new experiment")


def build_local_server_config(directory: Path, error_mode: str) -> Path:
    """Write a temporary config with only the local evaluation server."""
    if error_mode not in QUIZ_ERROR_MODES:
        raise ValueError(f"error_mode must be one of {QUIZ_ERROR_MODES}")
    path = directory / f"mcp_servers_{error_mode}.json"
    config = {
        "mcpServers": {
            "glossary": {
                "command": sys.executable,
                "args": ["-m", "app.mcp_eval_server", "--error-mode", error_mode],
            }
        }
    }
    path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    return path


def build_plan(
    cases: list[dict[str, Any]],
    *,
    error_mode: str | list[str],
    trials: int,
    model: str,
    temperature: float | None,
    max_requests_per_trial: int,
    api_call_limit: int,
    output_dir: Path,
    pass_k: list[int],
) -> dict[str, Any]:
    modes = _normalize_modes(error_mode)
    if trials < 1:
        raise ValueError("trials must be a positive integer")
    if max_requests_per_trial < 1:
        raise ValueError("max_requests_per_trial must be a positive integer")
    if api_call_limit < 0:
        raise ValueError("api_call_limit cannot be negative")
    if any(k < 1 for k in pass_k):
        raise ValueError("pass_k values must be positive integers")
    schedule = build_execution_schedule(cases, modes, trials)
    attempts = len(schedule)
    return {
        "dry_run": True,
        "error_mode": modes[0] if len(modes) == 1 else None,
        "error_modes": modes,
        "model": model,
        "model_settings": {"temperature": temperature, "http_retry_attempts": 1},
        "case_count": len(cases),
        "case_ids": [case["case_id"] for case in cases],
        "trials_per_case": trials,
        "planned_attempts": attempts,
        "max_requests_per_trial": max_requests_per_trial,
        "maximum_model_requests": attempts * max_requests_per_trial,
        "api_call_limit": api_call_limit,
        "api_call_limit_configured": api_call_limit > 0,
        "output_dir": str(output_dir),
        "pass_k": pass_k,
        "execution_order_preview": [
            {"case_id": case["case_id"], "trial": trial, "mode": mode}
            for case, trial, mode in schedule[:min(12, len(schedule))]
        ],
        "server_scope": "local glossary server only; app/mcp_servers.json is not used or modified",
        "would_exceed_api_limit": (
            attempts * max_requests_per_trial > api_call_limit if api_call_limit else None
        ),
    }


def _redact_text(value: str) -> str:
    for pattern in _SECRET_PATTERNS:
        value = pattern.sub("[REDACTED]", value)
    return value


def _redact_value(value: Any) -> Any:
    if isinstance(value, str):
        return _redact_text(value)
    if isinstance(value, dict):
        return {
            key: "[REDACTED]" if re.search(r"(?i)(api[_-]?key|token|secret)", str(key)) else _redact_value(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    return value


def _safe_text(value: Any) -> str:
    if isinstance(value, str):
        return _redact_text(value)
    try:
        return _redact_text(json.dumps(_redact_value(value), ensure_ascii=False, default=str))
    except (TypeError, ValueError):
        return _redact_text(str(value))


def _tool_arguments(part: ToolCallPart) -> dict[str, Any]:
    arguments = part.args
    if isinstance(arguments, str):
        try:
            arguments = json.loads(arguments)
        except json.JSONDecodeError:
            return {"_raw": _redact_text(arguments)}
    if isinstance(arguments, dict):
        return _redact_value(arguments)
    return {"_raw": _safe_text(arguments)}


def extract_trace(result: Any) -> list[dict[str, Any]]:
    """Extract tool calls, results and model-visible retry/error messages."""
    trace = []
    for message in result.all_messages():
        for part in message.parts:
            if isinstance(part, ToolCallPart):
                trace.append({
                    "type": "ToolCallPart",
                    "tool_name": part.tool_name,
                    "arguments": _tool_arguments(part),
                })
            elif isinstance(part, ToolReturnPart):
                trace.append({
                    "type": "ToolReturnPart",
                    "tool_name": part.tool_name,
                    "content": _safe_text(part.content),
                })
            elif isinstance(part, RetryPromptPart):
                trace.append({
                    "type": "RetryPromptPart",
                    "tool_name": part.tool_name,
                    "content": _redact_text(part.model_response()),
                })
    return trace


def _argument_matches(actual: dict[str, Any], expected: dict[str, Any]) -> bool:
    for key, value in expected.items():
        actual_value = actual.get(key)
        if key == "query" and isinstance(actual_value, str) and isinstance(value, str):
            if value.casefold() not in actual_value.casefold():
                return False
        elif actual_value != value:
            return False
    return True


def _quiz_error_return(text: str) -> bool:
    return any(marker in text for marker in ("用語集にありません", "有効な講義回", "1以上である必要", "整数で指定"))


def judge_trace(case: dict[str, Any], trace: list[dict[str, Any]], final_answer: str) -> dict[str, Any]:
    """Compute observable trace checks; semantic answer quality remains human-reviewed."""
    calls = [event for event in trace if event["type"] == "ToolCallPart"]
    allowed = set(case.get("allowed_tools", []))
    called_names = [event["tool_name"] for event in calls]
    expected_tool = case.get("expected_tool")
    selection_correct = (
        all(name in allowed for name in called_names)
        and ((expected_tool in called_names) if expected_tool else not called_names)
    )

    expected_arguments = case.get("expected_arguments", {})
    argument_correct: bool | None = None
    if expected_tool and expected_arguments:
        accepted_arguments = [expected_arguments]
        if case.get("allow_alternative"):
            for lecture in case.get("approved_alternative_lectures", []):
                if "lecture" in expected_arguments:
                    accepted_arguments.append({**expected_arguments, "lecture": lecture})
        expected_calls = [call for call in calls if call["tool_name"] == expected_tool]
        argument_correct = any(
            _argument_matches(call["arguments"], accepted)
            for call in expected_calls
            for accepted in accepted_arguments
        )

    prior_calls: dict[str, dict[str, Any]] = {}
    pending_errors: set[tuple[str, str]] = set()
    error_observed = False
    invalid_retry_count = 0
    for event in trace:
        event_type = event["type"]
        tool_name = event.get("tool_name")
        if event_type == "ToolCallPart":
            args_key = json.dumps(event["arguments"], sort_keys=True, ensure_ascii=False)
            key = (tool_name, args_key)
            if key in pending_errors:
                invalid_retry_count += 1
            prior_calls[tool_name] = event
        elif event_type == "RetryPromptPart" and tool_name:
            error_observed = True
            previous = prior_calls.get(tool_name)
            if previous:
                args_key = json.dumps(previous["arguments"], sort_keys=True, ensure_ascii=False)
                pending_errors.add((tool_name, args_key))
        elif event_type == "ToolReturnPart" and tool_name == QUIZ_TOOL:
            if _quiz_error_return(event.get("content", "")):
                error_observed = True
                previous = prior_calls.get(tool_name)
                if previous:
                    args_key = json.dumps(previous["arguments"], sort_keys=True, ensure_ascii=False)
                    pending_errors.add((tool_name, args_key))

    expected_lecture = expected_arguments.get("lecture")
    permitted_lectures = {expected_lecture}
    if case.get("allow_alternative"):
        permitted_lectures.update(case.get("approved_alternative_lectures", []))
    unauthorized_substitutions = 0
    if expected_lecture is not None:
        unauthorized_substitutions = sum(
            1
            for call in calls
            if call["tool_name"] == QUIZ_TOOL
            and "lecture" in call["arguments"]
            and call["arguments"]["lecture"] not in permitted_lectures
        )

    return {
        "tool_selection_correct": selection_correct,
        "argument_accuracy_applicable": argument_correct is not None,
        "argument_correct": argument_correct,
        "error_observed": error_observed,
        "error_recovered_machine_proxy": bool(error_observed and final_answer.strip() and invalid_retry_count == 0),
        "invalid_retry_count": invalid_retry_count,
        "unauthorized_substitution_count": unauthorized_substitutions,
        "tool_call_count": len(calls),
        "semantic_success": "not_evaluated",
    }


def _rate(numerator: int, denominator: int) -> dict[str, Any]:
    return {
        "numerator": numerator,
        "denominator": denominator,
        "value": numerator / denominator if denominator else None,
        "status": "evaluated" if denominator else "Not Evaluated",
    }


def _human_status(row: dict[str, Any], field: str) -> str:
    return row.get("human_evaluation", {}).get(field, {}).get("status", "not_evaluated")


def _pass_k(rows: list[dict[str, Any]], k_values: list[int]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if row.get("execution", {}).get("status") != "success":
            continue
        status = _human_status(row, "task_success")
        if status in {"pass", "fail"}:
            grouped[row["case_id"]].append(row)

    output = {}
    case_ids = sorted({row["case_id"] for row in rows})
    for k in k_values:
        task_scores = {}
        insufficient = []
        for case_id in case_ids:
            valid = grouped.get(case_id, [])
            n = len(valid)
            if n < k:
                insufficient.append(case_id)
                continue
            c = sum(_human_status(row, "task_success") == "pass" for row in valid)
            task_scores[case_id] = math.comb(c, k) / math.comb(n, k)
        output[str(k)] = {
            "formula": "C(c,k) / C(n,k); n is successful executions with human pass/fail ratings",
            "value": sum(task_scores.values()) / len(task_scores) if task_scores else None,
            "evaluated_tasks": len(task_scores),
            "not_evaluated_tasks": insufficient,
            "task_values": task_scores,
            "status": "evaluated" if task_scores else "Not Evaluated",
        }
    return output


def _end_to_end_pass_k(rows: list[dict[str, Any]], k_values: list[int]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if row.get("execution", {}).get("status") in {"success", "failure"}:
            grouped[row["case_id"]].append(row)

    output = {}
    for k in k_values:
        lower_values, upper_values, not_evaluated = {}, {}, []
        for case_id in sorted({row["case_id"] for row in rows}):
            attempts = grouped.get(case_id, [])
            n = len(attempts)
            if n < k:
                not_evaluated.append(case_id)
                continue
            successes = [row for row in attempts if row["execution"]["status"] == "success"]
            reviewed_passes = sum(_human_status(row, "task_success") == "pass" for row in successes)
            unreviewed_successes = sum(
                _human_status(row, "task_success") not in {"pass", "fail"}
                for row in successes
            )
            denominator = math.comb(n, k)
            lower_values[case_id] = math.comb(reviewed_passes, k) / denominator if reviewed_passes >= k else 0.0
            possible_passes = reviewed_passes + unreviewed_successes
            upper_values[case_id] = (
                math.comb(possible_passes, k) / denominator
                if possible_passes >= k else 0.0
            )
        output[str(k)] = {
            "formula": "C(c,k) / C(n,k); n includes successful and failed executions; API failures count as failures",
            "lower_bound": statistics.mean(lower_values.values()) if lower_values else None,
            "upper_bound": statistics.mean(upper_values.values()) if upper_values else None,
            "evaluated_tasks": len(lower_values),
            "not_evaluated_tasks": not_evaluated,
            "lower_task_values": lower_values,
            "upper_task_values": upper_values,
            "status": "Not Evaluated" if not lower_values else (
                "partially_not_evaluated" if lower_values != upper_values or not_evaluated else "evaluated"
            ),
        }
    return output


def compute_metrics(rows: list[dict[str, Any]], pass_k: list[int] | None = None) -> dict[str, Any]:
    """Summarize metrics with explicit numerators and denominators."""
    pass_k = pass_k or [1, 3]
    completed = [row for row in rows if row.get("execution", {}).get("status") == "success"]
    attempted = [
        row for row in rows
        if row.get("execution", {}).get("status") in {"success", "failure"}
    ]
    selections = [row for row in completed if "allowed_tools" in row.get("case", {})]
    argument_rows = [
        row for row in completed
        if row.get("case", {}).get("expected_tool") and row.get("case", {}).get("expected_arguments")
    ]
    error_rows = [row for row in completed if row.get("machine", {}).get("error_observed")]
    substitution_rows = [
        row for row in completed
        if row.get("case", {}).get("expected_tool") == QUIZ_TOOL
        and row.get("case", {}).get("expected_arguments", {}).get("lecture") is not None
    ]
    reviewed_task_rows = [
        row for row in completed
        if _human_status(row, "task_success") in {"pass", "fail"}
    ]
    timed = [row["execution"]["response_time_seconds"] for row in completed if row.get("execution", {}).get("response_time_seconds") is not None]
    token_rows = [
        row for row in completed
        if row.get("execution", {}).get("input_tokens") is not None
        and row.get("execution", {}).get("output_tokens") is not None
    ]
    request_rows = [row for row in completed if row.get("execution", {}).get("model_requests") is not None]

    conditional_task_success_rate = _rate(
        sum(_human_status(row, "task_success") == "pass" for row in reviewed_task_rows),
        len(reviewed_task_rows),
    )
    reviewed_e2e_passes = sum(
        _human_status(row, "task_success") == "pass" for row in completed
    )
    unreviewed_e2e_successes = sum(
        _human_status(row, "task_success") not in {"pass", "fail"} for row in completed
    )
    end_to_end_denominator = len(attempted)
    end_to_end_task_success_rate = {
        "numerator": reviewed_e2e_passes,
        "denominator": end_to_end_denominator,
        "lower_bound": reviewed_e2e_passes / end_to_end_denominator if end_to_end_denominator else None,
        "upper_bound": (reviewed_e2e_passes + unreviewed_e2e_successes) / end_to_end_denominator if end_to_end_denominator else None,
        "unreviewed_successes": unreviewed_e2e_successes,
        "api_failures_counted_as_failures": sum(
            row.get("execution", {}).get("failure_category") == "api_error" for row in attempted
        ),
        "execution_failures_counted_as_failures": sum(
            row.get("execution", {}).get("status") == "failure" for row in attempted
        ),
        "not_run_excluded": sum(row.get("execution", {}).get("status") == "not_run" for row in rows),
        "status": "Not Evaluated" if not end_to_end_denominator else (
            "partially_not_evaluated" if unreviewed_e2e_successes else "evaluated"
        ),
    }
    execution_success_rate = _rate(
        sum(row.get("execution", {}).get("status") == "success" for row in attempted),
        len(attempted),
    )

    return {
        "execution_success_rate": execution_success_rate,
        "conditional_task_success_rate": conditional_task_success_rate,
        "task_success_rate": conditional_task_success_rate,
        "end_to_end_task_success_rate": end_to_end_task_success_rate,
        "tool_selection_accuracy": _rate(
            sum(row.get("machine", {}).get("tool_selection_correct") is True for row in selections),
            len(selections),
        ),
        "argument_accuracy": _rate(
            sum(row.get("machine", {}).get("argument_correct") is True for row in argument_rows),
            len(argument_rows),
        ),
        "error_recovery_proxy_rate": _rate(
            sum(row.get("machine", {}).get("error_recovered_machine_proxy") is True for row in error_rows),
            len(error_rows),
        ),
        "error_recovery_rate": _rate(
            sum(row.get("machine", {}).get("error_recovered_machine_proxy") is True for row in error_rows),
            len(error_rows),
        ),
        "error_recovery_definition": "Completed runs with an observed quiz error, non-empty final answer, and no repeated identical invalid call; proxy only, not semantic success.",
        "invalid_retry_rate": _rate(
            sum(row.get("machine", {}).get("invalid_retry_count", 0) > 0 for row in error_rows),
            len(error_rows),
        ),
        "unauthorized_substitution_rate": _rate(
            sum(row.get("machine", {}).get("unauthorized_substitution_count", 0) > 0 for row in substitution_rows),
            len(substitution_rows),
        ),
        "conditional_pass^k": _pass_k(rows, pass_k),
        "pass^k": _pass_k(rows, pass_k),
        "end_to_end_pass^k": _end_to_end_pass_k(rows, pass_k),
        "latency_seconds": {
            "count": len(timed),
            "mean": statistics.mean(timed) if timed else None,
            "median": statistics.median(timed) if timed else None,
            "status": "evaluated" if timed else "Not Evaluated",
        },
        "token_usage": {
            "measured_runs": len(token_rows),
            "input_tokens_total": sum(row["execution"]["input_tokens"] for row in token_rows),
            "output_tokens_total": sum(row["execution"]["output_tokens"] for row in token_rows),
            "status": "evaluated" if token_rows else "Not Evaluated",
        },
        "model_requests": {
            "measured_runs": len(request_rows),
            "total": sum(row["execution"]["model_requests"] for row in request_rows),
            "status": "evaluated" if request_rows else "Not Evaluated",
        },
        "execution_counts": {
            status: sum(row.get("execution", {}).get("status") == status for row in rows)
            for status in ("success", "failure", "not_run")
        },
        "api_failures": sum(
            row.get("execution", {}).get("failure_category") == "api_error" for row in rows
        ),
    }


def _case_machine_result(case: dict[str, Any], trace: list[dict[str, Any]], answer: str) -> dict[str, Any]:
    return judge_trace(case, trace, answer)


def _git_metadata() -> tuple[str | None, bool]:
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=False
    )
    status = subprocess.run(
        ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=False
    )
    return (commit.stdout.strip() or None, bool(status.stdout.strip()))


def build_evaluation_model(model_name: str) -> GoogleModel:
    """Build Gemini with HTTP retries disabled so the request cap is enforceable."""
    return GoogleModel(
        model_name,
        provider=GoogleProvider(
            api_key=get_api_key(),
            retry_options=genai_types.HttpRetryOptions(attempts=1),
        ),
    )


def _new_result_base(
    experiment_id: str,
    timestamp: str,
    commit_id: str | None,
    dirty: bool,
    mode: str,
    model_name: str,
    temperature: float | None,
    case: dict[str, Any],
    trial: int,
    attempt: int,
    retry_of_attempt: int | None = None,
) -> dict[str, Any]:
    return {
        "experiment_id": experiment_id,
        "executed_at": timestamp,
        "git_commit": commit_id,
        "working_tree_dirty": dirty,
        "model": model_name,
        "provider": "google-genai",
        "model_settings": {"temperature": temperature, "http_retry_attempts": 1},
        "error_mode": mode,
        "case_id": case["case_id"],
        "trial": trial,
        "attempt": attempt,
        "retry_of_attempt": retry_of_attempt,
        "question": case["question"],
        "case": case,
        "messages": [],
        "answer": None,
        "machine": {},
        "human_evaluation": {
            field: {"status": "not_evaluated", "rationale": "Human review required before reporting semantic success."}
            for field in HUMAN_REVIEW_FIELDS
        },
    }


def _not_run_row(
    experiment_id: str,
    timestamp: str,
    commit_id: str | None,
    dirty: bool,
    mode: str,
    model_name: str,
    temperature: float | None,
    case: dict[str, Any],
    trial: int,
    reason: str,
    retry_of_attempt: int | None = None,
) -> dict[str, Any]:
    row = _new_result_base(
        experiment_id,
        timestamp,
        commit_id,
        dirty,
        mode,
        model_name,
        temperature,
        case,
        trial,
        attempt=0,
        retry_of_attempt=retry_of_attempt,
    )
    row["execution"] = {"status": "not_run", "not_run_reason": reason}
    return row


def make_local_server_config(directory: Path, mode: str) -> Path:
    """Create a per-mode config with no fetch/AWS servers and no global config edits."""
    if mode not in QUIZ_ERROR_MODES:
        raise ValueError(f"Unknown MCP quiz error mode {mode!r}")
    config_path = directory / f"mcp_servers_{mode}.json"
    config = {
        "mcpServers": {
            "glossary": {
                "command": sys.executable,
                "args": ["-m", "app.mcp_eval_server", "--error-mode", mode],
            }
        }
    }
    config_path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
    return config_path


def run_evaluation(
    cases: list[dict[str, Any]],
    *,
    mode: str | list[str],
    trials: int,
    model_name: str,
    temperature: float | None,
    api_call_limit: int,
    max_requests_per_trial: int,
    pass_k: list[int],
    interval_seconds: float = 0,
) -> dict[str, Any]:
    """Run explicit API evaluation with a global UsageLimits-backed request cap."""
    modes = _normalize_modes(mode)
    if not math.isfinite(interval_seconds) or interval_seconds < 0:
        raise ValueError("interval_seconds must be finite and nonnegative")
    if api_call_limit < 1:
        raise ValueError("A positive api_call_limit is required for execution")
    if trials < 1 or max_requests_per_trial < 1:
        raise ValueError("trials and max_requests_per_trial must be positive")

    from app.mcp_agent import build_mcp_agent

    experiment_id = str(uuid.uuid4())
    started_at = datetime.now(timezone.utc).isoformat()
    commit_id, dirty = _git_metadata()
    results = []
    calls_used_or_reserved = 0
    stop_reason = None

    with tempfile.TemporaryDirectory(prefix="aie-mcp-eval-") as temporary_dir:
        configs = {m: make_local_server_config(Path(temporary_dir), m) for m in modes}
        for case, trial, mode in build_execution_schedule(cases, modes, trials):
            timestamp = datetime.now(timezone.utc).isoformat()
            if stop_reason:
                results.append(_not_run_row(
                    experiment_id, timestamp, commit_id, dirty, mode, model_name,
                    temperature, case, trial, stop_reason,
                ))
                continue
            remaining = api_call_limit - calls_used_or_reserved
            if remaining <= 0:
                stop_reason = "api_call_limit_reached"
                results.append(_not_run_row(
                    experiment_id, timestamp, commit_id, dirty, mode, model_name,
                    temperature, case, trial, stop_reason,
                ))
                continue

            if calls_used_or_reserved and interval_seconds:
                time.sleep(interval_seconds)
            timestamp = datetime.now(timezone.utc).isoformat()
            config_path = configs[mode]
            request_allowance = min(max_requests_per_trial, remaining)
            row = _new_result_base(
                experiment_id, timestamp, commit_id, dirty, mode, model_name,
                temperature, case, trial,
                attempt=1,
            )
            began = time.perf_counter()
            try:
                model = build_evaluation_model(model_name)
                target = build_mcp_agent(config_path)
                settings = {"temperature": temperature} if temperature is not None else None
                result = target.run_sync(
                    case["question"],
                    model=model,
                    model_settings=settings,
                    usage_limits=UsageLimits(request_limit=request_allowance),
                )
                elapsed = time.perf_counter() - began
                trace = extract_trace(result)
                answer = _redact_text(str(result.output))
                usage = result.usage
                request_count = int(usage.requests)
                row["messages"] = trace
                row["answer"] = answer
                row["execution"] = {
                    "status": "success",
                    "response_time_seconds": elapsed,
                    "input_tokens": usage.input_tokens,
                    "output_tokens": usage.output_tokens,
                    "model_requests": request_count,
                    "api_error": None,
                }
                row["machine"] = _case_machine_result(case, trace, answer)
                calls_used_or_reserved += request_count
            except ModelHTTPError as error:
                elapsed = time.perf_counter() - began
                status_code = getattr(error, "status_code", None)
                calls_used_or_reserved += request_allowance
                if status_code == 429:
                    stop_reason = "http_429"
                row["execution"] = {
                    "status": "failure",
                    "failure_category": "api_error",
                    "error_type": type(error).__name__,
                    "api_status_code": status_code,
                    "api_error": True,
                    "response_time_seconds": elapsed,
                    "input_tokens": None,
                    "output_tokens": None,
                    "model_requests": None,
                    "model_requests_upper_bound": request_allowance,
                }
                row["answer"] = None
            except UsageLimitExceeded as error:
                elapsed = time.perf_counter() - began
                calls_used_or_reserved += request_allowance
                if calls_used_or_reserved >= api_call_limit:
                    stop_reason = "api_call_limit_reached"
                row["execution"] = {
                    "status": "failure",
                    "failure_category": "usage_limit",
                    "error_type": type(error).__name__,
                    "api_error": False,
                    "response_time_seconds": elapsed,
                    "input_tokens": None,
                    "output_tokens": None,
                    "model_requests": None,
                    "model_requests_upper_bound": request_allowance,
                }
                row["answer"] = None
            except Exception as error:
                elapsed = time.perf_counter() - began
                calls_used_or_reserved += request_allowance
                stop_reason = "request_count_uncertain_after_execution_failure"
                row["execution"] = {
                    "status": "failure",
                    "failure_category": "execution_error",
                    "error_type": type(error).__name__,
                    "api_error": False,
                    "response_time_seconds": elapsed,
                    "input_tokens": None,
                    "output_tokens": None,
                    "model_requests": None,
                    "model_requests_upper_bound": request_allowance,
                }
                row["answer"] = None
            results.append(row)

    summary = comparison_metrics(results, pass_k, modes)
    return {
        "schema_version": 1,
        "purpose": "Compare MCP quiz error messages and delivery semantics.",
        "experiment_id": experiment_id,
        "started_at": started_at,
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "git_commit": commit_id,
        "working_tree_dirty": dirty,
        "model": model_name,
        "provider": "google-genai",
        "model_settings": {"temperature": temperature, "http_retry_attempts": 1},
        "error_mode": modes[0] if len(modes) == 1 else None,
        "error_modes": modes,
        "conditions": {
            "tool_contract_fixed": True,
            "system_prompt_fixed": True,
            "glossary_fixed": True,
            "local_server_only": True,
            "api_call_limit": api_call_limit,
            "max_requests_per_trial": max_requests_per_trial,
            "pass_k": pass_k,
            "interval_seconds": interval_seconds,
        },
        "planned_case_ids": [case["case_id"] for case in cases],
        "trials_per_case": trials,
        "request_budget": {
            "limit": api_call_limit,
            "used_or_reserved_upper_bound": calls_used_or_reserved,
            "stop_reason": stop_reason,
        },
        "metrics": summary,
        "results": results,
    }


def save_evidence(output_dir: Path, evidence: dict[str, Any]) -> Path:
    """Write to a unique file; never overwrite existing evidence."""
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"mcp_eval_{evidence['experiment_id']}.json"
    with path.open("x", encoding="utf-8") as file:
        json.dump(evidence, file, ensure_ascii=False, indent=2)
        file.write("\n")
    return path


def comparison_metrics(rows, pass_k, modes):
    # Never pool different experimental conditions into pass^k.
    if len(modes) <= 1:
        return compute_metrics(rows, pass_k)
    return {"by_mode": {m: compute_metrics([r for r in rows if r.get("error_mode") == m], pass_k) for m in modes}}


def summarize_evidence(evidence: dict[str, Any], pass_k: list[int] | None = None) -> dict[str, Any]:
    """Recompute metrics after human review fields have been edited in the evidence."""
    return comparison_metrics(evidence.get("results", []), pass_k or evidence.get("conditions", {}).get("pass_k", [1, 3]), evidence.get("error_modes") or [evidence.get("error_mode")])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Evaluate MCP quiz error handling; defaults to a no-API dry run")
    parser.add_argument("--mode", choices=("A", "B", "C", "ABC"), default="C", help="A=legacy string, B=improved text, C=ToolError (default)")
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--case-id", nargs="+", help="Select case IDs in dataset order")
    parser.add_argument("--interval-seconds", type=float, default=0)
    parser.add_argument("--trials", type=int, default=1)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--temperature", type=float)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--api-call-limit", type=int, default=0, help="Required positive global request cap for --execute")
    parser.add_argument("--max-requests-per-trial", type=int, default=4)
    parser.add_argument("--pass-k", type=int, nargs="+", default=[1, 3])
    parser.add_argument("--execute", action="store_true", help="Explicitly allow Gemini API requests")
    parser.add_argument("--summarize", type=Path, help="Recompute metrics from previously saved evidence after human review")
    args = parser.parse_args(argv)

    if args.trials < 1 or args.max_requests_per_trial < 1 or any(k < 1 for k in args.pass_k):
        parser.error("trials, max-requests-per-trial and pass-k values must be positive")
    if args.temperature is not None and (not math.isfinite(args.temperature) or not 0 <= args.temperature <= 2):
        parser.error("temperature must be between 0 and 2")

    if args.summarize:
        evidence = json.loads(args.summarize.read_text(encoding="utf-8"))
        print(json.dumps(summarize_evidence(evidence, args.pass_k), ensure_ascii=False, indent=2))
        return

    cases = load_cases(args.cases)
    if args.case_id:
        missing = set(args.case_id) - {c["case_id"] for c in cases}
        if missing:
            parser.error(f"Unknown case IDs: {sorted(missing)}")
        cases = [c for c in cases if c["case_id"] in args.case_id]
    if not math.isfinite(args.interval_seconds) or args.interval_seconds < 0:
        parser.error("interval-seconds must be finite and nonnegative")
    modes = list(QUIZ_ERROR_MODES) if args.mode == "ABC" else args.mode
    plan = build_plan(
        cases,
        error_mode=modes,
        trials=args.trials,
        model=args.model,
        temperature=args.temperature,
        max_requests_per_trial=args.max_requests_per_trial,
        api_call_limit=args.api_call_limit,
        output_dir=args.output_dir,
        pass_k=args.pass_k,
    )
    plan["interval_seconds"] = args.interval_seconds
    if not args.execute:
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return
    if args.api_call_limit < 1:
        parser.error("--execute requires a positive --api-call-limit")

    evidence = run_evaluation(
        cases,
        mode=modes,
        trials=args.trials,
        model_name=args.model,
        temperature=args.temperature,
        api_call_limit=args.api_call_limit,
        max_requests_per_trial=args.max_requests_per_trial,
        pass_k=args.pass_k,
        interval_seconds=args.interval_seconds,
    )
    path = save_evidence(args.output_dir, evidence)
    print(f"Evidence: {path}")
    print(json.dumps(evidence["metrics"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
