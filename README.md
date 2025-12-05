# 🚀 Scriptsmith Multi-Agent Code Generation System

A fully automated **multi-agent, RAG-powered, self-debugging project generator** built with:

- **Google Gemini LLM**
- **Python 3.12+**
- **AutoGen-style agent collaboration**
- **ChromaDB**
- **RAG (Retrieval Augmented Generation)**
- **Subprocess execution for validating generated code**

This system can generate full applications — React apps, Python scripts, API servers, automations — simply by describing what you want.

Example:

"create a fastapi backend with jwt authentication"


The system will:
1. **Plan the project**
2. **Generate all files**
3. **Execute build/test commands**
4. **Debug errors automatically**
5. **Save the final project**
6. **Explain how to run it**
7. **Store context in vector memory (ChromaDB)**

---

## 📘 Table of Contents

- [Features](#features)
- [Architecture](#architecture)
- [Folder Structure](#folder-structure)
- [Technologies Used](#technologies-used)
- [How the Multi-Agent System Works](#how-the-multi-agent-system-works)
- [How AutoGen Is Implemented](#how-autogen-is-implemented)
- [How RAG Works](#how-rag-works)
- [How ChromaDB Is Used](#how-chromadb-is-used)
- [Setup Instructions](#setup-instructions)
- [Running the System](#running-the-system)
- [Example Usage](#example-usage)
- [Troubleshooting](#troubleshooting)

---

## ⭐ Features

- Multi-agent workflow  
- Automated planning, coding, and debugging  
- Executes generated commands (`npm`, `python`, builds, etc.)  
- Saves entire project structure automatically  
- Provides detailed run instructions  
- Persistent memory using ChromaDB  
- RAG improves generation consistency  
- Works with any tech stack (Python, JS, React, FastAPI, etc.)  
- Full terminal-based chatbot interface  

---

## 🏗️ Architecture

    ┌───────────────────────────────────────────────┐
    │                User (Terminal)                │
    └───────────────────────┬───────────────────────┘
                            │
                            ▼
                 ┌──────────────────────┐
                 │     Orchestrator     │
                 └───────┬───────┬──────┘
                  plan    │       │ debug loop
                          │       ▼
                          │   ┌───────────────┐
        retrieve context  │   │ DebuggerAgent │
           ┌──────────────┘   └───────────────┘
           ▼
  ┌───────────────────┐
  │    RAG Memory     │  ← stored in ChromaDB
  └───────────────────┘
           ▲
           │ context injection
           ▼
  ┌───────────────────┐
  │   CodeGenAgent    │ ← Gemini LLM generates code
  └───────────────────┘
           │ save files
           ▼
┌──────────────────────────────┐
│   generated/<project_name>/  │
└──────────────────────────────┘
           │ execute commands
           ▼
┌──────────────────────────────┐
│    Subprocess Runner         │
└──────────────────────────────┘



---

## 📂 Folder Structure

Scriptsmith/
│
├── main.py # Terminal chatbot entrypoint
├── orchestrator.py # Controls agent workflow
│
├── agents/
│ ├── codegen_agent.py # Generates source code
│ ├── debugger_agent.py # Fixes code errors
│ └── planner_agent.py # (optional) Creates project plans
│
├── rag_memory.py # RAG interface over ChromaDB
├── llm_client.py # Gemini API client + embeddings
│
├── chroma_db/ # Persistent vector memory
│
├── generated/ # Output projects
│ ├── example-react-app/
│ └── sum-numbers/
│
└── README.md



---

## 🧪 Technologies Used

| Technology | Purpose |
|-----------|---------|
| **Google Gemini API** | LLM-based code generation + debugging |
| **Python 3.12** | Runtime |
| **ChromaDB** | Vector memory database |
| **RAG (Retrieval Augmented Generation)** | Improves generation with memory |
| **AutoGen-style multi-agent patterns** | Agent collaboration |
| **Subprocess Execution** | Validates generated code |
| **dotenv** | Securely loads environment variables |

---

## 🤖 How the Multi-Agent System Works

### **1. User submits a prompt**
Example:
   "generate a react landing page for a restaurant"


### **2. Planner decides what files/commands are needed**
Creates a structured plan the CodeGenAgent will follow.

### **3. RAG injects relevant memory**
- previous similar projects  
- user preferences  
- architecture patterns  

### **4. CodeGenAgent generates all project files**
Produces:
- components  
- scripts  
- configs  
- documentation  

### **5. Orchestrator saves the files**
Stored in:
generated/<project-name>/


### **6. Subprocess executor runs validation commands**
Examples:
- `python main.py`
- `pip install -r requirements.txt`
- `npm install`

Errors are captured for debugging.

### **7. DebuggerAgent fixes problems**
Applies targeted patches:
--FILE: main.py
<fixed code>


### **8. Final result returned to user**

---

## 🔧 How AutoGen Is Implemented

This project **does not rely on the autogen package**, but implements the same architecture:

### AutoGen Concept → This Project
| Feature | Implementation |
|--------|----------------|
| Multiple agents | Planner, CodeGenAgent, DebuggerAgent |
| Orchestrator | Controls agent workflow |
| Self-healing code | Debugger loops until code runs |
| Tool execution | Subprocess |
| Context memory | ChromaDB |
| Structured file generation | `--FILE: path` format |

This is a **true AutoGen-style agentic system.**

---

## 🧵 How RAG Works

RAG = Retrieval Augmented Generation.

### In this system:
1. User prompt is embedded using Gemini embeddings.  
2. ChromaDB is searched for similar prior tasks.  
3. Retrieved context is injected into the LLM prompt.  
4. CodeGen produces smarter, more consistent results.

Benefits:
- Reduces repeating mistakes  
- Maintains long-term memory  
- Produces consistent architectures  
- Enables project refinement  

---

## 💾 How ChromaDB Is Used

ChromaDB is your **persistent vector memory**.

The system stores:

- user prompts  
- generated project bundles  
- debug logs  
- metadata  

Example memory entry:
```json
{
  "project": "react-restaurant-landing",
  "type": "project_bundle",
  "content": "<all source code files here>"
}

RAG retrieves these entries automatically during generation.