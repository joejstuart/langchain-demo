#!/usr/bin/env python3
"""Ollama Agent with LangChain that reads instructions from a markdown file.

This script creates an agent with tools to execute Python code, run bash commands,
and read/write files. It reads instructions from a markdown file and executes them.

Features:
- Context engineering with ToolRuntime for state tracking
- SummarizationMiddleware for long conversations
- Dynamic system prompts based on conversation progress
- Detailed tool descriptions for better model reasoning
- Checkpointer for persisting state across instruction steps
- Step-by-step instruction processing with maintained context
"""

import logging
import re
import subprocess
import sys
import time
import uuid
from datetime import datetime
from io import StringIO
from pathlib import Path
from typing import Annotated

from langchain.agents import create_agent, AgentState
from langchain.agents.middleware import (
    SummarizationMiddleware,
    dynamic_prompt,
    ModelRequest,
)
from langchain.tools import tool, ToolRuntime
from langchain_core.messages import ToolMessage
from langchain_core.tools import InjectedToolCallId
from langchain_ollama import ChatOllama
from langgraph.checkpoint.memory import MemorySaver
from langgraph.types import Command


# =============================================================================
# CUSTOM STATE SCHEMA
# =============================================================================


class CustomAgentState(AgentState):
    """Extended agent state to track tool usage across instructions."""
    files_written: list[str] = []
    files_read: list[str] = []
    bash_commands: list[dict] = []
    python_executions: list[dict] = []


# =============================================================================
# LOGGING SETUP
# =============================================================================

LOG_FILE = "agent_debug.log"

# Create logger
logger = logging.getLogger("agent")
logger.setLevel(logging.DEBUG)

# File handler - detailed logs
file_handler = logging.FileHandler(LOG_FILE, mode="w")
file_handler.setLevel(logging.DEBUG)
file_handler.setFormatter(logging.Formatter(
    "%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%H:%M:%S"
))
logger.addHandler(file_handler)

# Console handler - minimal logs
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.INFO)
console_handler.setFormatter(logging.Formatter("  [LOG] %(message)s"))
logger.addHandler(console_handler)

logger.info(f"Logging to {LOG_FILE}")

MODEL_NAME = "glm-4.7-flash"

# Track file writes to avoid duplicates (module-level for print feedback)
_file_write_cache: dict[str, str] = {}


def _print_result(result: str, max_lines: int = 20) -> None:
    """Print tool result with optional truncation."""
    lines = result.split("\n")
    if len(lines) > max_lines:
        print("\n".join(lines[:max_lines]))
        print(f"    ... ({len(lines) - max_lines} more lines)")
    else:
        print(result)


# =============================================================================
# TOOLS WITH ENHANCED DESCRIPTIONS AND STATE TRACKING
# =============================================================================


@tool
def run_python(
    code: str,
    runtime: ToolRuntime,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """Execute Python code and return the output.

    Use this tool when you need to:
    - Run Python scripts or code snippets
    - Test Python code you've written
    - Perform calculations or data processing
    - Import and use Python libraries

    The code runs in a fresh namespace with access to builtins.
    Output printed to stdout will be captured and returned.

    Args:
        code: The Python code to execute. Can be multi-line.
              Example: "print('Hello')" or "for i in range(5): print(i)"

    Returns:
        The stdout output from executing the code, or an error message
        if the code raised an exception.
    """
    logger.debug(f"TOOL run_python called, code length: {len(code)}")
    start_time = time.time()
    print(f"  [Tool] Running Python code...")
    old_stdout = sys.stdout
    sys.stdout = captured_output = StringIO()
    try:
        exec(code, {"__builtins__": __builtins__})  # noqa: S102
        output = captured_output.getvalue()
        result = output if output else "Code executed successfully (no output)"
        success = True
    except Exception as e:
        result = f"Error: {type(e).__name__}: {e}"
        success = False
    finally:
        sys.stdout = old_stdout

    elapsed = time.time() - start_time
    logger.debug(f"TOOL run_python completed in {elapsed:.2f}s, success={success}")

    print(f"  [Result]")
    _print_result(f"    {result}")

    # Track execution in state
    executions = runtime.state.get("python_executions", [])
    executions.append({"code_snippet": code[:100], "success": success})

    return Command(
        update={
            "python_executions": executions,
            "messages": [ToolMessage(content=result, tool_call_id=tool_call_id)],
        },
    )


@tool
def run_bash(
    command: str,
    runtime: ToolRuntime,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """Execute a bash command and return the output.

    Use this tool when you need to:
    - Run shell commands (ls, cat, grep, etc.)
    - Execute scripts or programs
    - Check system information
    - Run linters, formatters, or build tools (opa check, npm, etc.)
    - Install packages or manage files via command line

    The command runs in a shell with a 60-second timeout.
    Both stdout and stderr are captured and returned.

    Args:
        command: The bash command to execute.
                 Example: "ls -la" or "python script.py" or "opa check policy.rego"

    Returns:
        The combined stdout and stderr output, or an error message
        if the command timed out or failed to execute.
    """
    logger.debug(f"TOOL run_bash called: {command}")
    start_time = time.time()
    print(f"  [Tool] Running bash: {command}")
    try:
        proc = subprocess.run(
            command,
            shell=True,  # noqa: S602
            capture_output=True,
            text=True,
            timeout=60,
        )
        output = proc.stdout + proc.stderr
        result = output.strip() if output.strip() else "Command executed successfully (no output)"
        success = proc.returncode == 0
    except subprocess.TimeoutExpired:
        result = "Error: Command timed out after 60 seconds"
        success = False
    except Exception as e:
        result = f"Error: {type(e).__name__}: {e}"
        success = False

    elapsed = time.time() - start_time
    logger.debug(f"TOOL run_bash completed in {elapsed:.2f}s, success={success}, output_len={len(result)}")

    print(f"  [Result]")
    _print_result("\n".join(f"    {line}" for line in result.split("\n")))

    # Track command in state
    commands = runtime.state.get("bash_commands", [])
    commands.append({"command": command, "success": success})

    return Command(
        update={
            "bash_commands": commands,
            "messages": [ToolMessage(content=result, tool_call_id=tool_call_id)],
        },
    )


@tool
def read_file(
    file_path: str,
    runtime: ToolRuntime,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """Read the contents of a file.

    Use this tool when you need to:
    - Read configuration files, documentation, or source code
    - Check the current contents of a file before modifying it
    - Load data or instructions from a file
    - Verify a file was written correctly

    Args:
        file_path: The path to the file to read. Can be absolute or relative.
                   Example: "config.json" or "/etc/hosts" or "./src/main.py"

    Returns:
        The complete contents of the file as a string, or an error message
        if the file doesn't exist or can't be read.
    """
    logger.debug(f"TOOL read_file called: {file_path}")
    start_time = time.time()
    print(f"  [Tool] Reading file: {file_path}")
    try:
        path = Path(file_path)
        if not path.exists():
            result = f"Error: File not found: {file_path}"
            success = False
        else:
            result = path.read_text()
            success = True
    except Exception as e:
        result = f"Error: {type(e).__name__}: {e}"
        success = False

    elapsed = time.time() - start_time
    logger.debug(f"TOOL read_file completed in {elapsed:.2f}s, success={success}, size={len(result)} chars")
    print(f"  [Result] ({len(result)} chars)")

    # Track file read in state
    files_read = runtime.state.get("files_read", [])
    if file_path not in files_read and success:
        files_read.append(file_path)

    return Command(
        update={
            "files_read": files_read,
            "messages": [ToolMessage(content=result, tool_call_id=tool_call_id)],
        },
    )


@tool
def write_file(
    file_path: str,
    content: str,
    runtime: ToolRuntime,
    tool_call_id: Annotated[str, InjectedToolCallId],
) -> Command:
    """Write content to a file, creating it if it doesn't exist.

    Use this tool when you need to:
    - Create new files (scripts, configs, documentation)
    - Update or overwrite existing files
    - Save generated code or data
    - Fix issues in files by writing corrected content

    Parent directories will be created automatically if they don't exist.
    The file will be overwritten if it already exists.

    Args:
        file_path: The path where the file should be written.
                   Example: "hello.py" or "src/utils/helper.py"
        content: The complete content to write to the file.
                 This should be the entire file contents, not a patch.

    Returns:
        A confirmation message with the number of characters written,
        or an error message if the write failed.
    """
    logger.debug(f"TOOL write_file called: {file_path}, content_len={len(content)}")
    start_time = time.time()

    # Skip duplicate writes
    if _file_write_cache.get(file_path) == content:
        logger.debug(f"TOOL write_file skipped duplicate: {file_path}")
        print(f"  [Tool] Skipping duplicate write: {file_path}")
        result = f"File {file_path} already has this content (skipped)"
        return Command(
            update={
                "messages": [ToolMessage(content=result, tool_call_id=tool_call_id)],
            },
        )

    print(f"  [Tool] Writing file: {file_path}")
    print(f"  [Content]")
    _print_result("\n".join(f"    {line}" for line in content.split("\n")))

    try:
        path = Path(file_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        _file_write_cache[file_path] = content
        result = f"Successfully wrote {len(content)} characters to {file_path}"
        success = True
    except Exception as e:
        result = f"Error: {type(e).__name__}: {e}"
        success = False

    elapsed = time.time() - start_time
    logger.debug(f"TOOL write_file completed in {elapsed:.2f}s, success={success}")
    print(f"  [Result] {result}")

    # Track file write in state
    files_written = runtime.state.get("files_written", [])
    if file_path not in files_written and success:
        files_written.append(file_path)

    return Command(
        update={
            "files_written": files_written,
            "messages": [ToolMessage(content=result, tool_call_id=tool_call_id)],
        },
    )


# =============================================================================
# MIDDLEWARE FOR DYNAMIC CONTEXT
# =============================================================================


@dynamic_prompt
def adaptive_system_prompt(request: ModelRequest) -> str:
    """Generate system prompt based on conversation state."""
    message_count = len(request.messages)
    state = request.state
    logger.debug(f"MIDDLEWARE adaptive_system_prompt called, messages={message_count}")

    # Base prompt - emphasize completing the FULL task
    base = (
        "You are an autonomous agent that can write and execute code, run bash commands, "
        "and read/write files. You MUST complete ALL parts of the user's instruction.\n\n"
        "IMPORTANT: When asked to reference/read files AND perform an action (like writing code), "
        "read the reference materials, then use that knowledge to complete the requested action.\n\n"
    )

    # Add context about what's been done
    files_written = state.get("files_written", [])
    files_read = state.get("files_read", [])
    bash_commands = state.get("bash_commands", [])

    context_parts = []

    if files_written:
        context_parts.append(f"Files you have created/modified: {', '.join(files_written)}")

    if files_read:
        context_parts.append(f"Files you have read: {', '.join(files_read)}")

    if bash_commands:
        recent_cmds = [c["command"] for c in bash_commands[-3:]]
        context_parts.append(f"Recent commands: {', '.join(recent_cmds)}")

    if context_parts:
        base += "\n\nContext from this session:\n" + "\n".join(f"- {p}" for p in context_parts)

    # Adjust based on conversation length
    if message_count > 10:
        base += "\n\nThis is a long conversation. Be concise and focus on completing remaining tasks."
    elif message_count > 5:
        base += "\n\nYou're making progress. Continue working through the tasks efficiently."

    return base


# =============================================================================
# INSTRUCTION PARSING
# =============================================================================


def parse_instructions(content: str) -> list[str]:
    """Parse markdown content into individual instructions.

    Supports:
    - Numbered lists: "1. Do something"
    - Bullet lists: "- Do something" or "* Do something"
    - Indented sub-items are grouped with their parent instruction
    - If no list found, returns the entire content as a single instruction

    Example:
        * Write a deny rule with requirements
          * Input is [1,2,3,4]
          * Deny if 3 is found

        This becomes ONE instruction with the full text including sub-items.
    """
    lines = content.split("\n")
    instructions = []
    current_instruction = []
    in_instruction = False

    for line in lines:
        # Check if this is a top-level list item (no leading whitespace)
        is_top_level_numbered = re.match(r"^\d+\.\s+", line)
        is_top_level_bullet = re.match(r"^[-*]\s+", line)

        if is_top_level_numbered or is_top_level_bullet:
            # Save previous instruction if exists
            if current_instruction:
                instructions.append("\n".join(current_instruction).strip())
            # Start new instruction
            current_instruction = [line]
            in_instruction = True
        elif in_instruction:
            # Check if this is an indented continuation (sub-item or wrapped text)
            if line.startswith("  ") or line.startswith("\t") or line.strip() == "":
                # Indented line or blank line - part of current instruction
                current_instruction.append(line)
            elif line.strip() == "":
                # Blank line might end the instruction
                current_instruction.append(line)
            else:
                # Non-indented, non-list line - might be end of list
                # Check if it looks like content vs a new section
                if re.match(r"^#+\s", line):  # Markdown header
                    if current_instruction:
                        instructions.append("\n".join(current_instruction).strip())
                    current_instruction = []
                    in_instruction = False
                else:
                    # Treat as continuation
                    current_instruction.append(line)

    # Don't forget the last instruction
    if current_instruction:
        instructions.append("\n".join(current_instruction).strip())

    # If no instructions found, return entire content
    if not instructions:
        return [content.strip()]

    # Clean up instructions - remove the leading bullet/number for cleaner display
    # but keep the full text for the agent
    return [inst for inst in instructions if inst]


# =============================================================================
# TEMPLATE SUBSTITUTION
# =============================================================================


def substitute_placeholders(instruction: str, state: dict) -> str:
    """Replace placeholders in instruction with values from state.

    Supported placeholders:
    - <RULE> or <LAST_RULE> - the last .rego file written
    - <LAST_FILE> - the last file written (any type)
    - <FILES_WRITTEN> - comma-separated list of all files written
    - <LAST_TEST> - the last _test.rego file written
    """
    files_written = state.get("files_written", [])
    logger.debug(f"substitute_placeholders: files_written={files_written}")

    # Find specific file types
    rego_files = [f for f in files_written if f.endswith(".rego") and not f.endswith("_test.rego")]
    test_files = [f for f in files_written if f.endswith("_test.rego")]

    substitutions = {
        "<RULE>": rego_files[-1] if rego_files else "<no rule file found>",
        "<LAST_RULE>": rego_files[-1] if rego_files else "<no rule file found>",
        "<LAST_FILE>": files_written[-1] if files_written else "<no file found>",
        "<FILES_WRITTEN>": ", ".join(files_written) if files_written else "<no files>",
        "<LAST_TEST>": test_files[-1] if test_files else "<no test file found>",
    }

    result = instruction
    for placeholder, value in substitutions.items():
        result = result.replace(placeholder, value)

    return result


# =============================================================================
# MAIN
# =============================================================================


def read_markdown_file(file_path: str) -> str:
    """Read instructions from a markdown file."""
    path = Path(file_path)
    if not path.exists():
        print(f"Error: File not found: {file_path}")
        sys.exit(1)
    return path.read_text()


def main():
    """Run the agent with instructions from a markdown file."""
    _file_write_cache.clear()

    if len(sys.argv) < 2:
        print("Usage: python demo.py <instructions.md>")
        print("\nExample:")
        print("  python demo.py instructions.md")
        sys.exit(1)

    instructions_file = sys.argv[1]
    print(f"Reading instructions from: {instructions_file}")
    content = read_markdown_file(instructions_file)

    # Parse into individual instructions
    instructions = parse_instructions(content)
    print(f"Found {len(instructions)} instruction(s)")

    print(f"\nInitializing agent with model: {MODEL_NAME}")
    logger.info(f"Initializing ChatOllama with model={MODEL_NAME}")
    # Use recommended parameters for tool-calling from Z.ai docs
    llm = ChatOllama(model=MODEL_NAME, temperature=0.7, top_p=1.0)
    logger.info("ChatOllama initialized")

    # Create checkpointer for persisting state across instructions
    checkpointer = MemorySaver()

    # Create agent with middleware for context engineering
    agent = create_agent(
        model=llm,
        tools=[run_python, run_bash, read_file, write_file],
        state_schema=CustomAgentState,  # Custom state for tracking across steps
        middleware=[
            # Dynamic system prompt based on state
            adaptive_system_prompt,
            # Summarize long conversations to avoid context overflow
            SummarizationMiddleware(
                model=llm,
                trigger=("messages", 20),  # Trigger after 20 messages
                keep=("messages", 10),     # Keep last 10 messages
            ),
        ],
        checkpointer=checkpointer,
    )
    logger.info("Agent created with middleware and checkpointer")

    # Use a unique thread_id for this session
    thread_id = str(uuid.uuid4())
    config = {"configurable": {"thread_id": thread_id}}

    print("\n" + "=" * 60)
    print("INSTRUCTIONS:")
    print("=" * 60)
    for i, instruction in enumerate(instructions, 1):
        print(f"  {i}. {instruction[:80]}{'...' if len(instruction) > 80 else ''}")
    print("=" * 60)

    # Process each instruction one at a time
    result = None
    for i, instruction in enumerate(instructions, 1):
        # Get current state for placeholder substitution
        try:
            snapshot = agent.get_state(config)
            current_state = snapshot.values if snapshot else {}
            logger.debug(f"Step {i} - State retrieved: {list(current_state.keys())}")
            logger.debug(f"Step {i} - files_written: {current_state.get('files_written', [])}")
        except Exception as e:
            logger.warning(f"Step {i} - Failed to get state: {e}")
            current_state = {}

        # Substitute placeholders like <RULE> with actual values from state
        processed_instruction = substitute_placeholders(instruction, current_state)

        # Show if substitution happened
        if processed_instruction != instruction:
            print(f"\n{'─' * 60}")
            print(f"STEP {i}/{len(instructions)}: (with substitutions)")
            print(f"  {processed_instruction[:80]}{'...' if len(processed_instruction) > 80 else ''}")
            print("─" * 60)
        else:
            print(f"\n{'─' * 60}")
            print(f"STEP {i}/{len(instructions)}: {instruction[:60]}{'...' if len(instruction) > 60 else ''}")
            print("─" * 60)

        logger.info(f"INVOKE START - Step {i}/{len(instructions)}")
        logger.debug(f"Instruction: {processed_instruction[:200]}...")
        invoke_start = time.time()

        result = agent.invoke(
            {"messages": [{"role": "user", "content": processed_instruction}]},
            config=config,
        )

        invoke_elapsed = time.time() - invoke_start
        logger.info(f"INVOKE END - Step {i}/{len(instructions)} completed in {invoke_elapsed:.2f}s")
        logger.debug(f"Result messages: {len(result.get('messages', []))}")

        # Show agent's response for this step (last AI message)
        last_ai_content = None
        for msg in result["messages"]:
            msg_type = type(msg).__name__
            if msg_type == "AIMessage" and msg.content:
                last_ai_content = msg.content

        if last_ai_content:
            print(f"\n  Agent: {last_ai_content[:200]}{'...' if len(last_ai_content) > 200 else ''}")

    # Show final session summary
    print("\n" + "=" * 60)
    print("SESSION SUMMARY:")
    print("=" * 60)

    # Get state from checkpointer (not from result directly)
    try:
        snapshot = agent.get_state(config)
        state = snapshot.values if snapshot else {}
    except Exception:
        # Fallback to result if get_state fails
        state = result.get("state", {}) if result else {}

    files_written = state.get("files_written", [])
    files_read = state.get("files_read", [])
    bash_commands = state.get("bash_commands", [])
    python_executions = state.get("python_executions", [])

    if files_written:
        print(f"  Files created/modified: {', '.join(files_written)}")
    if files_read:
        print(f"  Files read: {', '.join(files_read)}")
    if bash_commands:
        successful = sum(1 for c in bash_commands if c["success"])
        print(f"  Bash commands: {len(bash_commands)} total, {successful} successful")
    if python_executions:
        successful = sum(1 for e in python_executions if e["success"])
        print(f"  Python executions: {len(python_executions)} total, {successful} successful")

    if not any([files_written, files_read, bash_commands, python_executions]):
        print("  No tools were used.")

    print(f"\n  Thread ID: {thread_id}")
    print("  (Context was maintained across all instructions)")


if __name__ == "__main__":
    main()
