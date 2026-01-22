#!/usr/bin/env python3
"""Simple LangChain demo showcasing streaming output and prompt templates."""

from langchain_ollama import ChatOllama
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import HumanMessage

MODEL_NAME = "glm-4.7-flash"


def main():
    """Run a streaming Q&A demo with prompt templates."""
    llm = ChatOllama(model=MODEL_NAME)

    # Demonstrate prompt templates - a key LangChain feature
    prompt = ChatPromptTemplate.from_messages([
        ("system", "You are a {persona}. Respond in that style. {extra_instructions}"),
        MessagesPlaceholder(variable_name="history"),
        ("human", "{input}"),
    ])

    # Create a chain by piping prompt into LLM
    chain = prompt | llm

    print(f"Simple LangChain Demo (using {MODEL_NAME})")
    print("This demo shows: prompt templates, chain composition, and streaming.\n")

    # Let user pick a persona to demonstrate template variables
    print("Available personas: pirate, scientist, poet, chef")
    persona = input("Choose a persona: ").strip().lower()
    if persona not in ("pirate", "scientist", "poet", "chef"):
        persona = "helpful assistant"

    extra_instructions = {
        "pirate": "Use pirate slang like 'arr' and 'matey'.",
        "scientist": "Be precise and cite scientific concepts.",
        "poet": "Respond with poetic flair and occasional rhymes.",
        "chef": "Relate everything to cooking and food metaphors.",
    }.get(persona, "Be helpful and concise.")

    print(f"\nYou're chatting with a {persona}!")
    print("Type 'quit' or 'exit' to stop.\n")

    history = []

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

        # Stream the response - shows tokens as they arrive
        print("Assistant: ", end="", flush=True)

        full_response = ""
        for chunk in chain.stream({
            "persona": persona,
            "extra_instructions": extra_instructions,
            "history": history,
            "input": user_input,
        }):
            print(chunk.content, end="", flush=True)
            full_response += chunk.content

        print("\n")

        # Update history for context (limited memory within session)
        history.append(HumanMessage(content=user_input))
        history.append(("assistant", full_response))

        # Keep history manageable
        if len(history) > 10:
            history = history[-10:]


if __name__ == "__main__":
    main()
