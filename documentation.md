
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
