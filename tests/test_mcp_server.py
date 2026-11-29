"""第6回: MCP サーバーとクライアントの配線テスト（LLM も API キーも使わない）。

app/mcp_servers.json の glossary サーバーを実際に起動し（stdio）、TestModel で
「ツールが MCP 経由で公開され、呼ばれ、結果が戻るか」を確かめる。
"""

import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError
from pydantic_ai.messages import ModelResponse, RetryPromptPart, TextPart, ToolCallPart, ToolReturnPart
from pydantic_ai.models.test import TestModel

from app.mcp_agent import (
    INSTRUCTIONS,
    MCP_CONFIG,
    ConfigError,
    build_mcp_agent,
    describe_servers,
    read_config,
)
from app import tools

GLOSSARY_TOOL = "glossary_search_glossary"  # 設定ファイルのサーバー名 "glossary" が前に付く
SUMMARY_TOOL = "glossary_get_lecture_summary"
QUIZ_TOOL = "glossary_make_quiz"


def test_agent_instructions_only_allow_explicit_quiz_alternatives():
    assert "特定の代替回を明示的に許可した場合に限り" in INSTRUCTIONS
    assert "同じ入力でmake_quizを繰り返さない" in INSTRUCTIONS
    assert "許可されていない回は選ばない" in INSTRUCTIONS


def _glossary_only_config(tmp_path):
    """設定のうち glossary サーバーだけを使う（演習で足した fetch などの外部サーバーは起動しない）。"""
    config = json.loads(MCP_CONFIG.read_text(encoding="utf-8"))
    assert "glossary" in config["mcpServers"], "app/mcp_servers.json に glossary サーバーが必要"
    path = tmp_path / "mcp_servers.json"
    path.write_text(
        json.dumps({"mcpServers": {"glossary": config["mcpServers"]["glossary"]}}), encoding="utf-8"
    )
    return path


def _parts(result, kind):
    return [p for m in result.all_messages() for p in m.parts if isinstance(p, kind)]


def test_glossary_server_exposes_search_tool(tmp_path):
    model = TestModel(call_tools=[])
    build_mcp_agent(_glossary_only_config(tmp_path)).run_sync("ツール一覧", model=model)

    offered = {t.name for t in model.last_model_request_parameters.function_tools}
    assert GLOSSARY_TOOL in offered  # 宿題でツールを足しても壊れないよう「含む」で判定
    assert SUMMARY_TOOL in offered
    assert QUIZ_TOOL in offered
    assert "glossary_save_learning_log" not in offered


def test_glossary_result_comes_back_through_mcp(tmp_path):
    model = TestModel(call_tools=[GLOSSARY_TOOL])
    result = build_mcp_agent(_glossary_only_config(tmp_path)).run_sync("LoRAとは？", model=model)

    assert [p.tool_name for p in _parts(result, ToolCallPart)] == [GLOSSARY_TOOL]
    returns = _parts(result, ToolReturnPart)
    assert returns and returns[0].tool_name == GLOSSARY_TOOL
    assert str(returns[0].content).strip()  # 検索結果（または「見つかりませんでした」）が戻っている
    assert result.output


def test_lecture_summary_result_comes_back_through_mcp(tmp_path):
    class SummaryTestModel(TestModel):
        def gen_tool_args(self, tool_def):
            if tool_def.name == SUMMARY_TOOL:
                return {"lecture": 2}
            return super().gen_tool_args(tool_def)

    model = SummaryTestModel(call_tools=[SUMMARY_TOOL])
    result = build_mcp_agent(_glossary_only_config(tmp_path)).run_sync(
        "第2回の要点を教えて", model=model
    )

    returns = _parts(result, ToolReturnPart)
    assert returns and returns[0].tool_name == SUMMARY_TOOL
    assert str(returns[0].content).strip() == tools.get_lecture_summary(2).strip()


@pytest.mark.parametrize("lecture", [0, -2, 99])
def test_missing_summary_lecture_returns_available_lecture_guide(tmp_path, lecture):
    class SummaryTestModel(TestModel):
        def gen_tool_args(self, tool_def):
            if tool_def.name == SUMMARY_TOOL:
                return {"lecture": lecture}
            return super().gen_tool_args(tool_def)

    result = build_mcp_agent(_glossary_only_config(tmp_path)).run_sync(
        f"第{lecture}回の要点を教えて", model=SummaryTestModel(call_tools=[SUMMARY_TOOL])
    )

    returns = _parts(result, ToolReturnPart)
    assert returns and returns[0].tool_name == SUMMARY_TOOL
    message = str(returns[0].content)
    assert f"第{lecture}回" in message
    assert "用意されている回" in message
    assert "01, 02, 03, 04, 06" in message


def test_quiz_result_comes_back_through_mcp(tmp_path):
    class QuizTestModel(TestModel):
        def gen_tool_args(self, tool_def):
            if tool_def.name == QUIZ_TOOL:
                return {"lecture": 2}
            return super().gen_tool_args(tool_def)

    model = QuizTestModel(call_tools=[QUIZ_TOOL])
    result = build_mcp_agent(_glossary_only_config(tmp_path)).run_sync(
        "第2回の確認問題を出して", model=model
    )

    returns = _parts(result, ToolReturnPart)
    assert returns and returns[0].tool_name == QUIZ_TOOL
    quiz = json.loads(returns[0].content)
    assert quiz["question"].endswith("の意味は？")
    selected_term = quiz["question"][1:-len("」の意味は？")]
    assert any(
        entry["lecture"] == 2
        and entry["term"] == selected_term
        and entry["definition"] == quiz["answer"]
        for entry in tools.load_glossary()
    )


def test_mcp_quiz_uses_glossary_lectures_dynamically(monkeypatch):
    entries = [
        {"lecture": 17, "term": "Temporary term", "definition": "Temporary definition"},
        {"lecture": 0, "term": "Invalid zero", "definition": "Ignored"},
        {"lecture": "18", "term": "Invalid type", "definition": "Ignored"},
    ]
    monkeypatch.setattr(tools, "load_glossary", lambda: entries)

    assert tools._available_quiz_lectures() == [17]
    assert json.loads(tools.make_quiz_mcp(17)) == {
        "question": "「Temporary term」の意味は？",
        "answer": "Temporary definition",
    }
    with pytest.raises(ToolError) as error:
        tools.make_quiz_mcp(2)
    assert "2" in str(error.value)
    assert "17" in str(error.value)


@pytest.mark.parametrize(
    ("lecture", "expected"),
    [
        (0, "1以上"),
        (-2, "1以上"),
        (99, "用語集にありません"),
        ("two", "整数で指定"),
    ],
)
def test_mcp_quiz_adapter_rejects_invalid_values_with_guidance(lecture, expected):
    with pytest.raises(ToolError) as error:
        tools.make_quiz_mcp(lecture)

    message = str(error.value)
    assert expected in message
    assert repr(lecture) in message
    assert "有効な講義回" in message
    assert "1, 2, 3, 4, 6" in message


def _quiz_error_test_model(lecture, model_errors):
    class ErrorAwareQuizTestModel(TestModel):
        def gen_tool_args(self, tool_def):
            if tool_def.name == QUIZ_TOOL:
                return {"lecture": lecture}
            return super().gen_tool_args(tool_def)

        def _request(self, messages, model_settings, model_request_parameters):
            retry_parts = [
                part
                for message in messages
                for part in message.parts
                if isinstance(part, RetryPromptPart) and part.tool_name == QUIZ_TOOL
            ]
            if retry_parts:
                model_errors.extend(part.model_response() for part in retry_parts)
                return ModelResponse(
                    parts=[TextPart("MCP error received; ask the user to choose a valid lecture.")],
                    model_name=self._model_name,
                )
            return super()._request(messages, model_settings, model_request_parameters)

    return ErrorAwareQuizTestModel(call_tools=[QUIZ_TOOL])


@pytest.mark.parametrize("lecture", [0, -2, 99, "two"])
def test_mcp_tool_error_reaches_model_without_repeating_invalid_quiz(tmp_path, lecture):
    model_errors = []
    model = _quiz_error_test_model(lecture, model_errors)
    result = build_mcp_agent(_glossary_only_config(tmp_path)).run_sync(
        f"第{lecture}回の確認問題を出して", model=model
    )

    quiz_calls = [part for part in _parts(result, ToolCallPart) if part.tool_name == QUIZ_TOOL]
    retry_parts = [part for part in _parts(result, RetryPromptPart) if part.tool_name == QUIZ_TOOL]
    assert len(quiz_calls) == 1
    assert len(retry_parts) == 1
    assert len(model_errors) == 1
    assert str(lecture) in model_errors[0]
    if isinstance(lecture, str):
        assert "integer" in model_errors[0].lower()
    else:
        assert "有効な講義回" in model_errors[0]
    assert "MCP error received" in result.output


def test_describe_servers_tells_command_from_url(tmp_path):
    """コマンドで起動するサーバーと、URL で接続するサーバーを、表示で見分けられる。"""
    path = tmp_path / "mcp_servers.json"
    path.write_text(
        json.dumps(
            {
                "mcpServers": {
                    "glossary": {"command": "uv", "args": ["run", "python", "-m", "app.mcp_server"]},
                    "aws": {"url": "https://knowledge-mcp.global.api.aws"},
                }
            }
        ),
        encoding="utf-8",
    )
    assert describe_servers(path) == [
        "[server] glossary: コマンドで起動（uv run python -m app.mcp_server）",
        "[server] aws: URL に接続（https://knowledge-mcp.global.api.aws）",
    ]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('{"mcpServers": {"a": {"command": "uv"} "b": {"url": "https://example.com"}}}', "JSON の書き方の誤り"),
        ('{"servers": {}}', '"mcpServers" がありません'),
        ('{"mcpServers": {"a": {"args": []}}}', '"command" も "url" もありません'),
    ],
)
def test_config_mistakes_are_reported_in_words(tmp_path, text, expected):
    """設定ファイルの書き間違いは、どこをどう直すかが分かる言葉で知らせる。"""
    path = tmp_path / "mcp_servers.json"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ConfigError, match=expected):
        read_config(path)
