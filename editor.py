"""Editing assistant: reads a draft and style rules, saves feedback to a new file."""

import argparse
import asyncio
import sys
from datetime import datetime
from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

# The system prompt file sits next to this script.
SYSTEM_PROMPT_FILE = Path(__file__).with_name("system_prompt.md")


def read_arguments():
    parser = argparse.ArgumentParser(description="Review a Markdown draft.")
    parser.add_argument("draft", type=Path, help="Markdown draft to review")
    parser.add_argument("rules", type=Path, help="Style rules file")
    parser.add_argument("--type", required=True, help="how-to, tutorial, concept, etc.")
    parser.add_argument("--goal", required=True, help="What the reader should be able to do")
    return parser.parse_args()


async def get_feedback(system_prompt, message):
    options = ClaudeAgentOptions(
        system_prompt=system_prompt,
        tools=[],                # No built-in tools, so it cannot touch files
        strict_mcp_config=True,  # No outside MCP servers or connectors
        setting_sources=[],      # Ignore local Claude Code settings
        max_turns=1,             # One reply
    )
    feedback = None
    # Let the loop finish on its own. The docs advise against "break" here.
    async for item in query(prompt=message, options=options):
        if isinstance(item, ResultMessage):
            if item.is_error:
                raise RuntimeError(item.result or item.subtype)
            feedback = item.result
    if not feedback:
        raise RuntimeError("No feedback came back.")
    return feedback


def main():
    args = read_arguments()

    # Read only. Nothing here writes to the draft.
    draft = args.draft.read_text(encoding="utf-8")
    rules = args.rules.read_text(encoding="utf-8")
    system_prompt = SYSTEM_PROMPT_FILE.read_text(encoding="utf-8")

    message = (
        f"Content type: {args.type}\n"
        f"Goal: {args.goal}\n\n"
        f"<style_rules>\n{rules}\n</style_rules>\n\n"
        f"<draft>\n{draft}\n</draft>"
    )

    try:
        feedback = asyncio.run(get_feedback(system_prompt, message))
    except Exception as error:
        sys.exit(f"Review failed: {error}")

    # A timestamp gives each review its own file.
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    output = args.draft.with_name(f"{args.draft.stem}.feedback-{stamp}.md")

    # "x" mode fails if the file exists, so nothing gets overwritten.
    with output.open("x", encoding="utf-8") as file:
        file.write(feedback + "\n")

    print(f"Saved feedback to {output}")


if __name__ == "__main__":
    main()
