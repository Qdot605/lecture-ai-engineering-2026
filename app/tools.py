"""第3回: エージェントに持たせるツール。

ここに書いた関数の docstring と型ヒントが、そのままモデルへの「ツールの説明文」になる。
説明文を書き換えると、モデルがツールを使うかどうか・どんな引数で呼ぶかが変わる。
"""

import json
import random
from datetime import datetime
from functools import cache
from pathlib import Path

from app.config import api_error_message

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
LEARNING_LOG_PATH = Path(__file__).resolve().parent.parent / "learning_log" / "agent_learning_log.md"
MAX_RESULTS = 3


@cache
def load_glossary() -> list[dict]:
    with open(DATA_DIR / "glossary.json", encoding="utf-8") as f:
        return json.load(f)["terms"]


def save_learning_log(topic: str, content: str) -> str:
    """学習テーマと内容を Markdown の学習記録に追記する。

    学習したことや気づきを記録として残したいときに使う。
    topic は学習テーマ、content は学習内容を表す。保存前にユーザーの承認が必要。
    """
    if not topic.strip() or not content.strip():
        return "学習テーマと学習内容の両方を入力してください。空の記録は保存しません。"

    timestamp = datetime.now().astimezone().isoformat(timespec="seconds")
    entry = (
        f"## {timestamp}\n\n"
        f"### 学習テーマ\n{topic.strip()}\n\n"
        f"### 学習内容\n{content.strip()}\n\n"
        "---\n\n"
    )
    LEARNING_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with LEARNING_LOG_PATH.open("a", encoding="utf-8") as log_file:
        log_file.write(entry)
    return "学習記録を learning_log/agent_learning_log.md に追記しました。"


def make_quiz(lecture: int) -> str:
    """指定した回の用語から1つを選び、確認問題と答えを返す。

    lectureは用語集に登録された講義回。戻り値はquestionとanswerを含むJSON文字列。
    対象の用語がない場合は、その旨を示す文字列を返す。
    """
    terms = [entry for entry in load_glossary() if entry["lecture"] == lecture]
    if not terms:
        return f"第{lecture}回の用語が用語集にありません。"
    term = random.choice(terms)
    return json.dumps(
        {
            "question": f"「{term['term']}」の意味は？",
            "answer": term["definition"],
        },
        ensure_ascii=False,
    )


def _available_quiz_lectures() -> list[int]:
    return sorted({
        entry["lecture"]
        for entry in load_glossary()
        if type(entry.get("lecture")) is int and entry["lecture"] > 0
    })


def _mcp_quiz_error_message(lecture: object, available: list[int]) -> str:
    available_text = ", ".join(str(value) for value in available) or "なし（用語集に講義回がありません）"
    input_text = repr(lecture)
    if len(input_text) > 80:
        input_text = input_text[:77] + "..."
    if type(lecture) is not int:
        return (
            f"講義回は整数で指定してください。入力値: {input_text}。"
            f"有効な講義回: {available_text}。整数の講義回を指定してください。"
        )
    if lecture < 1:
        return (
            f"講義回は1以上である必要があります。入力値: {lecture}。"
            f"有効な講義回: {available_text}。一覧の回を指定してください。"
        )
    return (
        f"講義回 {lecture} は用語集にありません。入力値: {lecture}。"
        f"有効な講義回: {available_text}。回を勝手に置き換えず、利用者に確認してください。"
    )


def make_quiz_mcp(lecture: int) -> str:
    """MCP用の確認問題生成。lectureは用語集にある正の整数です。

    成功時はquestionとanswerを含むJSON文字列を返します。型・範囲・存在しない回は
    MCP tool errorとして原因、入力値、有効な講義回と修正方法をモデルへ返します。
    """
    from mcp.server.mcpserver.exceptions import ToolError

    available = _available_quiz_lectures()
    if type(lecture) is not int:
        raise ToolError(_mcp_quiz_error_message(lecture, available))
    if lecture < 1 or lecture not in available:
        raise ToolError(_mcp_quiz_error_message(lecture, available))
    return make_quiz(lecture)


def _normalize(text: str) -> str:
    return text.casefold().replace(" ", "").replace("　", "")


def _names(entry: dict) -> list[str]:
    return [_normalize(entry["term"]), _normalize(entry["id"])] + [
        _normalize(a) for a in entry["aliases"]
    ]


def search_glossary(query: str) -> str:
    """講座の用語集から用語を検索し、定義と、どの回で扱うかを返す。

    AIエンジニアリングの用語や、この講座（AIE2026）に固有の言葉について
    答える前に使うこと。query には調べたい用語を1つだけ入れる（例: "LoRA"）。
    """
    q = _normalize(query)
    if not q:
        return "検索語が空です。調べたい用語を1つ指定してください。"
    glossary = load_glossary()

    exact = [e for e in glossary if q in _names(e)]
    # 「r」のような短い別名が何にでも当たらないよう、名前側が短いものは除く
    partial = [
        e for e in glossary
        if e not in exact and any(q in n or (len(n) >= 3 and n in q) for n in _names(e))
    ]
    in_definition = [
        e for e in glossary
        if e not in exact and e not in partial and q in _normalize(e["definition"])
    ]
    hits = (exact + partial + in_definition)[:MAX_RESULTS]

    if not hits:
        return f"用語集に「{query}」は見つかりませんでした。"
    return json.dumps(
        [
            {
                "term": e["term"],
                "lecture": e["lecture"],
                "definition": e["definition"],
                "related": e["related"],
            }
            for e in hits
        ],
        ensure_ascii=False,
    )


def get_lecture_summary(lecture: int) -> str:
    """正の整数で指定された回の講義要点を返す。

    戻り値は要点本文です。対象ファイルがない場合は、入力回と利用可能なファイルを
    示す案内文を返します。回の内容や関係を質問された場合に使用します。
    """
    path = DATA_DIR / "lectures" / f"{lecture:02d}.md"
    if not path.exists():
        available = sorted(p.stem for p in (DATA_DIR / "lectures").glob("*.md"))
        return f"第{lecture}回の要点はまだありません。用意されている回: {', '.join(available)}"
    return path.read_text(encoding="utf-8")


def search_materials(query: str) -> str:
    """第1〜3回の本講義資料を検索し、関連ページの本文・タイトル・ページ番号を返す。

    queryに調べたい内容を指定する。
    """
    from google.genai.errors import APIError
    import sqlite3
    from app.retrieval import search

    try:
        return json.dumps({"results": search(query)}, ensure_ascii=False)
    except (ValueError, FileNotFoundError, sqlite3.Error) as e:
        return json.dumps({"error": str(e), "results": []}, ensure_ascii=False)
    except APIError as e:
        return json.dumps({"error": api_error_message(e.code), "results": []}, ensure_ascii=False)


def browse_tree(node_id: str | None = None) -> str:
    """目次とページの先頭文を返す。ページIDを指定すると全文を返す。

    最初はnode_idを省略する。続いて返されたIDを指定して目次をたどる。
    """
    from app.retrieval import browse_tree as browse

    try:
        return json.dumps(browse(node_id), ensure_ascii=False)
    except (ValueError, OSError) as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)


def search_graph(query: str) -> str:
    """資料を検索し、前後ページ・共通用語をたどって関連ページの本文と引用情報を返す。

    queryに調べたい内容を指定する。
    """
    import sqlite3
    from google.genai.errors import APIError
    from app.retrieval import search_graph as search

    try:
        return json.dumps(search(query), ensure_ascii=False)
    except (ValueError, OSError, sqlite3.Error) as e:
        return json.dumps({"error": str(e)}, ensure_ascii=False)
    except APIError as e:
        return json.dumps({"error": api_error_message(e.code)}, ensure_ascii=False)


def _search_graph_adaptive(query: str, question: str) -> str:
    import sqlite3
    from google.genai.errors import APIError
    from app.retrieval import search_graph_adaptive as search

    try:
        return json.dumps(search(query, question=question), ensure_ascii=False)
    except (ValueError, OSError, sqlite3.Error) as e:
        return json.dumps({"error": str(e), "results": []}, ensure_ascii=False)
    except APIError as e:
        return json.dumps({"error": api_error_message(e.code), "results": []}, ensure_ascii=False)


def search_graph_adaptive(query: str) -> str:
    """短い検索クエリから関連ページを探し、元のクエリの論点ごとに根拠を判定する。

    通常の直接呼び出しではqueryを検索と判定の両方に使う。CLIでは元質問を別途束縛する。
    """
    return _search_graph_adaptive(query, query)


def bind_search_graph_adaptive_question(question: str | None):
    """Agent tool用に元質問を固定し、LLMが生成するqueryを検索専用にする。"""
    def search_graph_adaptive(query: str) -> str:
        """元質問の根拠充足性を保ったまま、queryでベクトル検索する。"""
        return _search_graph_adaptive(query, question or query)

    return search_graph_adaptive
