#!/usr/bin/env python3
"""Tool demo: Agent with web fetching and calculation tools.

This demo shows how LangChain agents autonomously decide when to use tools
and can chain multiple tool calls together to solve complex tasks.
"""

import trafilatura
from langchain_ollama import ChatOllama
from langchain.agents import create_agent
from langchain_core.tools import tool
from langgraph.checkpoint.memory import MemorySaver

MODEL_NAME = "glm-4.7-flash"


@tool
def fetch_webpage(url: str) -> str:
    """Fetch and extract the main content from a webpage.

    Use this tool when the user asks about a webpage, wants a summary
    of a URL, or needs information from a website.

    Args:
        url: The URL of the webpage to fetch.

    Returns:
        The main text content of the webpage.
    """
    print(f"  [Tool] Fetching: {url}")
    downloaded = trafilatura.fetch_url(url)
    if downloaded is None:
        return f"Failed to fetch the webpage at {url}"

    content = trafilatura.extract(downloaded)
    if content is None:
        return f"Could not extract content from {url}"

    # Truncate if too long to fit in context
    if len(content) > 4000:
        content = content[:4000] + "\n\n[Content truncated...]"

    return content


@tool
def calculate(expression: str) -> str:
    """Evaluate a mathematical expression.

    Use this for any math calculations the user needs.

    Args:
        expression: A mathematical expression (e.g., "2 + 2 * 3", "100 / 4").

    Returns:
        The result of the calculation.
    """
    print(f"  [Tool] Calculating: {expression}")
    try:
        allowed_chars = set("0123456789+-*/.() ")
        if not all(c in allowed_chars for c in expression):
            return "Error: Invalid characters in expression"
        result = eval(expression)  # noqa: S307
        return str(result)
    except Exception as e:
        return f"Error: {e}"


@tool
def get_word_count(text: str) -> str:
    """Count the words in a piece of text.

    Args:
        text: The text to count words in.

    Returns:
        The word count.
    """
    print("  [Tool] Counting words...")
    count = len(text.split())
    return f"{count} words"


def main():
    """Run the tool demo with an autonomous agent."""
    llm = ChatOllama(model=MODEL_NAME)
    memory = MemorySaver()

    # Create an agent that autonomously decides when to use tools
    agent = create_agent(
        model=llm,
        tools=[fetch_webpage, calculate, get_word_count],
        system_prompt=(
            "You are a helpful assistant with access to tools. "
            "Use tools when needed to answer questions accurately. "
            "You can fetch web pages, do calculations, and count words. "
            "When you use a tool, explain what you're doing and why."
        ),
        checkpointer=memory,
    )

    print(f"Tool Demo: Autonomous Agent (using {MODEL_NAME})")
    print("The agent decides when to use tools on its own.")
    print("\nAvailable tools: fetch_webpage, calculate, get_word_count")
    print("Try: 'Summarize https://example.com' or 'What is 15% of 250?'\n")
    print("Type 'quit' or 'exit' to stop.\n")

    config = {"configurable": {"thread_id": "tool-demo-1"}}

    while True:
        try:
            user_input = input("You: ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nGoodbye!")
            break

        if not user_input:
            continue

        if user_input.lower() in ("quit", "exit"):
            print("Goodbye!")
            break

        # The agent will autonomously decide which tools to use
        print("Agent is thinking...")
        result = agent.invoke(
            {"messages": [{"role": "user", "content": user_input}]},
            config=config,
        )

        # Get the final response
        assistant_message = result["messages"][-1]
        print(f"\nAssistant: {assistant_message.content}\n")


if __name__ == "__main__":
    main()
