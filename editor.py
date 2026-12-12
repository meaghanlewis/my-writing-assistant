"""Review Markdown drafts and convert DOCX files to Markdown."""

import argparse
import asyncio
import sys
from datetime import datetime
from pathlib import Path

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query
import mammoth
from markdownify import markdownify

# The system prompt file sits next to this script.
SYSTEM_PROMPT_FILE = Path(__file__).with_name("system_prompt.md")
STYLE_RULES_FILE = Path(__file__).with_name("style_rules.md")


def read_arguments():
    parser = argparse.ArgumentParser(
        description="Review a Markdown draft or convert a DOCX file to Markdown."
    )
    parser.add_argument("draft", nargs="?", type=Path, help="Markdown draft to review")
    parser.add_argument("--type", help="how-to, tutorial, concept, etc.")
    parser.add_argument("--goal", help="What the reader should be able to do")
    parser.add_argument(
        "--convert-docx",
        type=Path,
        metavar="PATH",
        help="Convert a DOCX file to Markdown in the current directory",
    )
    args = parser.parse_args()

    if args.convert_docx is not None:
        if args.draft is not None or args.type is not None or args.goal is not None:
            parser.error("--convert-docx cannot be combined with review arguments")
        return args

    if args.draft is None:
        draft = input("Path to Markdown file: ").strip()
        args.draft = Path(draft).expanduser() if draft else None
        if args.draft is None:
            parser.error("a Markdown draft path is required")

    if args.type is None:
        args.type = input("Content type (optional): ").strip() or "Not specified"

    if args.goal is None:
        args.goal = input("Goal (optional): ").strip() or "Not specified"

    return args


def convert_docx_to_markdown(source):
    if source.suffix.lower() != ".docx":
        sys.exit(f"Input must be a DOCX file: {source}")
    if not source.is_file():
        sys.exit(f"DOCX file not found: {source}")

    try:
        with source.open("rb") as docx_file:
            html = mammoth.convert_to_html(docx_file).value
    except OSError as error:
        sys.exit(f"Could not read DOCX file: {error}")

    markdown = markdownify(html, heading_style="ATX").strip()
    output = Path.cwd() / f"{source.stem}.md"
    try:
        with output.open("x", encoding="utf-8") as file:
            file.write(markdown + "\n")
    except FileExistsError:
        sys.exit(f"Markdown file already exists: {output}")
    except OSError as error:
        sys.exit(f"Could not write Markdown file: {error}")

    print(f"Saved Markdown to {output}")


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

    if args.convert_docx is not None:
        convert_docx_to_markdown(args.convert_docx.expanduser())
        return

    # Read only. Nothing here writes to the draft.
    if not args.draft.is_file():
        sys.exit(f"Draft file not found: {args.draft}")
    if args.draft.suffix.lower() != ".md":
        sys.exit(f"Draft must be a Markdown file: {args.draft}")

    draft = args.draft.read_text(encoding="utf-8")
    rules = STYLE_RULES_FILE.read_text(encoding="utf-8")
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
