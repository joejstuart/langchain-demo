#!/usr/bin/env python3
"""Context Engineering demo: Middleware for dynamic prompts and context control.

This demo showcases LangChain's middleware system for context engineering:
- Dynamic system prompts based on conversation state
- Before/after model hooks for logging
- Wrapping model calls to modify behavior
- Runtime context injection

Requires: LangChain 1.0+
"""

from dataclasses import dataclass
from typing import Any, Callable

from langchain_ollama import ChatOllama
from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentState,
    ModelRequest,
    before_model,
    after_model,
    dynamic_prompt,
    wrap_model_call,
)
from langchain.agents.middleware.types import ModelResponse
from langchain_core.tools import tool
from langgraph.checkpoint.memory import MemorySaver
from langgraph.runtime import Runtime

MODEL_NAME = "glm-4.7-flash"


# --- Runtime Context Schema ---
@dataclass
class UserContext:
    """Runtime context passed to the agent."""

    user_name: str
    expertise_level: str = "beginner"  # beginner, intermediate, expert


# --- Tools ---
@tool
def get_current_time() -> str:
    """Get the current date and time."""
    from datetime import datetime

    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@tool
def calculate(expression: str) -> str:
    """Evaluate a mathematical expression.

    Args:
        expression: A mathematical expression to evaluate (e.g., "2 + 2 * 3").
    """
    try:
        # Only allow safe math operations
        allowed_chars = set("0123456789+-*/.() ")
        if not all(c in allowed_chars for c in expression):
            return "Error: Invalid characters in expression"
        result = eval(expression)  # noqa: S307
        return str(result)
    except Exception as e:
        return f"Error: {e}"


# --- Middleware: Dynamic System Prompt ---
@dynamic_prompt
def expertise_based_prompt(request: ModelRequest) -> str:
    """Generate a system prompt based on user's expertise level."""
    user_name = request.runtime.context.user_name
    expertise = request.runtime.context.expertise_level
    message_count = len(request.messages)

    base_prompt = f"You are a helpful assistant. Address the user as {user_name}."

    # Adjust verbosity based on expertise
    if expertise == "beginner":
        base_prompt += (
            "\nProvide detailed explanations with examples. "
            "Avoid technical jargon when possible."
        )
    elif expertise == "expert":
        base_prompt += (
            "\nBe concise and technical. "
            "Skip basic explanations and focus on the key points."
        )
    else:  # intermediate
        base_prompt += "\nProvide balanced explanations with some technical detail."

    # Adapt based on conversation length
    if message_count > 10:
        base_prompt += "\nThis is a longer conversation - be extra concise."

    return base_prompt


# --- Middleware: Before Model Hook ---
@before_model
def log_before_model(state: AgentState, runtime: Runtime[UserContext]) -> dict[str, Any] | None:
    """Log information before each model call."""
    user_name = runtime.context.user_name
    message_count = len(state["messages"])
    print(f"[Before Model] User: {user_name}, Messages: {message_count}")
    return None


# --- Middleware: After Model Hook ---
@after_model
def log_after_model(state: AgentState, runtime: Runtime[UserContext]) -> dict[str, Any] | None:
    """Log information after each model response."""
    print("[After Model] Response generated successfully")
    return None


# --- Middleware: Wrap Model Call ---
@wrap_model_call
def add_context_reminder(
    request: ModelRequest,
    handler: Callable[[ModelRequest], ModelResponse],
) -> ModelResponse:
    """Add a context reminder to long conversations."""
    message_count = len(request.messages)

    if message_count > 5:
        # Inject a context message for longer conversations
        context_note = {
            "role": "user",
            "content": (
                "[System Note: This is message {} in the conversation. "
                "Stay focused on the user's original goals.]"
            ).format(message_count),
        }
        messages = list(request.messages) + [context_note]
        request = request.override(messages=messages)

    return handler(request)


def create_context_agent():
    """Create an agent with context engineering middleware."""
    llm = ChatOllama(model=MODEL_NAME)
    memory = MemorySaver()

    agent = create_agent(
        model=llm,
        tools=[get_current_time, calculate],
        middleware=[
            expertise_based_prompt,
            log_before_model,
            log_after_model,
            add_context_reminder,
        ],
        context_schema=UserContext,
        checkpointer=memory,
    )

    return agent


def main():
    """Run the context engineering demo."""
    print(f"Context Engineering Demo (using {MODEL_NAME})")
    print("This demo shows middleware for dynamic prompts and context control.\n")

    # Get user context
    user_name = input("Enter your name: ").strip() or "User"
    print("\nExpertise levels: beginner, intermediate, expert")
    expertise = input("Enter your expertise level: ").strip().lower()
    if expertise not in ("beginner", "intermediate", "expert"):
        expertise = "beginner"

    print(f"\nWelcome, {user_name}! (Expertise: {expertise})")
    print("Type 'quit' or 'exit' to stop.\n")

    agent = create_context_agent()
    config = {"configurable": {"thread_id": "context-demo-1"}}
    context = UserContext(user_name=user_name, expertise_level=expertise)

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

        # Invoke the agent with user context
        result = agent.invoke(
            {"messages": [{"role": "user", "content": user_input}]},
            config=config,
            context=context,
        )

        # Get the assistant's response
        assistant_message = result["messages"][-1]
        print(f"Assistant: {assistant_message.content}\n")


if __name__ == "__main__":
    main()
