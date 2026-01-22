#!/usr/bin/env python3
"""Short-term memory demo: Conversation history with LangChain and LangGraph."""

from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import START, MessagesState, StateGraph

MODEL_NAME = "glm-4.7-flash"


def create_chat_graph():
    """Create a LangGraph with memory for conversation history."""
    llm = ChatOllama(model=MODEL_NAME)

    def call_model(state: MessagesState):
        """Call the model with the current message state."""
        system_message = SystemMessage(
            content=(
                "You are a helpful assistant with memory of the conversation. "
                "Reference previous parts of the conversation when relevant."
            )
        )
        messages = [system_message] + state["messages"]
        response = llm.invoke(messages)
        return {"messages": [response]}

    # Build the graph
    graph_builder = StateGraph(MessagesState)
    graph_builder.add_node("model", call_model)
    graph_builder.add_edge(START, "model")

    # Add memory saver for conversation persistence
    memory = MemorySaver()
    graph = graph_builder.compile(checkpointer=memory)

    return graph


def main():
    """Run the short-term memory demo."""
    graph = create_chat_graph()

    print(f"Short-term Memory Demo (using {MODEL_NAME})")
    print("The assistant remembers the conversation history.")
    print("Type 'quit' or 'exit' to stop.\n")

    # Use a thread_id to maintain conversation state
    config = {"configurable": {"thread_id": "demo-session-1"}}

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

        # Invoke the graph with the new message
        result = graph.invoke(
            {"messages": [HumanMessage(content=user_input)]}, config=config
        )

        # Get the last message (assistant's response)
        assistant_message = result["messages"][-1]
        print(f"Assistant: {assistant_message.content}\n")


if __name__ == "__main__":
    main()
