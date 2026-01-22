# LangChain Demos

A collection of LangChain demos using Ollama with the `glm-4.7-flash` model.

## Prerequisites

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) package manager
- [Ollama](https://ollama.ai/) running locally
- The `glm-4.7-flash` model pulled in Ollama:
  ```bash
  ollama pull glm-4.7-flash
  ```

## Installation

```bash
uv sync
```

## Demos

### 1. Simple Demo (`simple_demo.py`)

Showcases **prompt templates**, **chain composition**, and **streaming output**.

**Features:**
- `ChatPromptTemplate` with variable substitution
- Chain composition using the `|` pipe operator
- Real-time streaming output (tokens appear as generated)
- Selectable personas that modify the system prompt

**Usage:**
```bash
uv run python simple_demo.py
```

---

### 2. Tool Demo (`tool_demo.py`)

Demonstrates **autonomous tool use** with `create_agent`.

**Features:**
- Agent autonomously decides when to use tools
- Multiple tools: `fetch_webpage`, `calculate`, `get_word_count`
- Agent can chain tool calls to solve complex tasks
- Conversation memory across turns

**Usage:**
```bash
uv run python tool_demo.py
```

---

### 3. Short-term Memory Demo (`memory_demo.py`)

Demonstrates **conversation memory** using LangGraph checkpointer.

**Features:**
- `MemorySaver` checkpointer persists conversation state
- Thread-based session management
- Assistant remembers and references previous messages
- Shows how state flows through a LangGraph

**Usage:**
```bash
uv run python memory_demo.py
```

---

### 4. Context Engineering Demo (`context_engineering_demo.py`)

Showcases **LangChain 1.0 middleware** for context engineering.

**Features:**
- `@dynamic_prompt` - System prompts adapt based on user expertise level
- `@before_model` / `@after_model` - Lifecycle hooks for logging
- `@wrap_model_call` - Intercept and modify model requests
- Runtime context injection via `context_schema`
- Tools: `get_current_time`, `calculate`

**Usage:**
```bash
uv run python context_engineering_demo.py
```

---

## Project Structure

```
langchain-demo/
├── pyproject.toml              # Project dependencies (uv)
├── README.md                   # This file
├── demo.md                     # Demo requirements
├── context_engineering.md      # Context engineering reference
├── simple_demo.py              # Prompt templates, chains, streaming
├── tool_demo.py                # Autonomous agent with tools
├── memory_demo.py              # Conversation memory
└── context_engineering_demo.py # Middleware and context control
```

## Requirements

| Package | Version | Purpose |
|---------|---------|---------|
| langchain | >= 1.0.0 | Core LangChain framework |
| langchain-ollama | >= 0.3.0 | Ollama integration |
| langgraph | >= 0.3.0 | Graph-based agents, memory |
| trafilatura | >= 2.0.0 | Web content extraction |
