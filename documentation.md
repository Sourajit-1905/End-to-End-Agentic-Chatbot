
# Phase 1: Simple Chatbot Workflow

A simple chatbot workflow consisting of three nodes:

`Start Node` → `ChatNode` → `End`

- Created a virtual environment named `myenv` using PowerShell:

  ```powershell
  python -m venv myenv
  ```

- Activated the virtual environment:

  ```powershell
  .\myenv\Scripts\Activate.ps1
  ```

- Installed the required modules and dependencies.
- Imported the necessary libraries and modules.
- Created a basic question-answering chatbot using an LLM.

## Problem

- The chatbot does not retain memory of previous sessions or questions.

## Solution

- LangGraph provides a built-in persistence mechanism that allows the chatbot to maintain conversation history.



# Phase 2: Adding Persistence to the Chatbot

## Description

Persistence in LangGraph allows the graph to remember its state across multiple turns and survive pauses or crashes by saving a snapshot of the state after every step.

## How Persistence Works

- Without persistence, every call to `chatbot.invoke(...)` starts from an empty `ChatState`.
- With a checkpointer attached, LangGraph saves and reloads the state using a `thread_id`.

## Key Concepts

### 1. Checkpointer

A checkpointer is the storage layer that saves a snapshot (called a **checkpoint**) of the `ChatState` after each node executes.

### 2. Thread ID

A `thread_id` is a unique identifier for a conversation.

- Calls with the same `thread_id` share conversation memory.
- Calls with a different `thread_id` start a completely separate conversation.

## Advantages of Persistence

- **Multi-turn Memory:** Retains previous conversation history.
- **Human-in-the-Loop (HITL):** Allows execution to pause for human approval.
- **Fault Recovery:** Resumes execution after errors or interruptions.
- **Time Travel:** Allows inspection and rewinding of previous states.

## Implementation

Pass a checkpointer when compiling the graph, and pass a configuration containing the `thread_id` on every `invoke()` call.

## Choosing a Checkpointer

| Checkpointer | Where It Stores Data | Best For |
|---|---|---|
| `MemorySaver` | RAM (lost on restart) | Notebooks and quick testing |
| `SqliteSaver` | Local `.db` file | Local scripts and small applications |
| `PostgresSaver` | PostgreSQL database | Production applications with multiple users |

## Problem

- The chatbot currently does not have a user interface (UI).

## Solution

- Build an interactive user interface using **Streamlit**.

# Phase 3: Building a Chatbot UI Using Streamlit
