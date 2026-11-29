"""Evaluation-only local MCP server for comparing quiz error behaviors.

The production server always uses mode C through ``tools.make_quiz_mcp``. This
module is launched only by app.mcp_eval and never changes mcp_servers.json.
"""

import argparse
import inspect

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from app import tools

SERVER_INSTRUCTIONS = "AIE2026用語集、講義要点、確認クイズを提供する。"
SDK_TOOL_ERROR_PREFIX = "Error executing tool make_quiz: "


def build_server(error_mode: str) -> MCPServer:
    """Build an isolated server whose only variable is quiz error delivery."""
    if error_mode not in {"A", "B", "C"}:
        raise ValueError(f"Unknown quiz error mode: {error_mode}")

    server = MCPServer("aie2026-glossary", instructions=SERVER_INSTRUCTIONS)
    server.tool()(tools.search_glossary)
    server.tool()(tools.get_lecture_summary)

    quiz_description = inspect.cleandoc(tools.make_quiz_mcp.__doc__ or "")

    @server.tool(name="make_quiz", description=quiz_description)
    def make_quiz(lecture: int) -> str:
        if error_mode == "A":
            return tools.make_quiz(lecture)

        available = tools._available_quiz_lectures()
        invalid = type(lecture) is not int or lecture < 1 or lecture not in available
        if not invalid:
            return tools.make_quiz(lecture)

        message = tools._mcp_quiz_error_message(lecture, available)
        if error_mode == "B":
            # MCP SDK 2.3.0 adds this prefix when ToolError is delivered as isError.
            return SDK_TOOL_ERROR_PREFIX + message
        raise ToolError(message)

    return server


def main() -> None:
    parser = argparse.ArgumentParser(description="Isolated MCP error-mode server for lec06 evaluation")
    parser.add_argument("--error-mode", choices=("A", "B", "C"), required=True)
    parser.add_argument("--http", action="store_true")
    args = parser.parse_args()

    server = build_server(args.error_mode)
    if args.http:
        server.run(transport="streamable-http")
    else:
        server.run()


if __name__ == "__main__":
    main()
