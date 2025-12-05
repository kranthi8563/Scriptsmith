"""
main.py

CLI entrypoint that:
- Detects follow-up "how to run / execute" style prompts and answers from existing generated projects
- Otherwise calls orchestrator.generate_execute_and_return(...) to produce a new project
"""
import os
from dotenv import load_dotenv
load_dotenv()

from llm_client import GeminiClient
from rag_memory import RAGMemory
from orchestrator import Orchestrator
from rich.prompt import Prompt
from rich.console import Console
from pathlib import Path
import textwrap
import re
import json

console = Console()

# heuristics for "run / how to use" follow-ups
RUN_INTENT_PATTERNS = [
    r"\bhow (do i|to|can i|should i)\b.*\brun\b",
    r"\bhow (do i|to|can i|should i)\b.*\bexecute\b",
    r"\brun in (my )?terminal\b",
    r"\bhow to (run|execute)\b",
    r"\bhow to use\b",
    r"\bexecute the above\b",
    r"\brun the above\b",
    r"\bhow do I run\b",
    r"\bexamples? (to )?run\b",
]

def is_run_intent(text: str) -> bool:
    t = text.lower()
    for p in RUN_INTENT_PATTERNS:
        if re.search(p, t):
            return True
    return False

def detect_project_dir(project_name: str) -> str | None:
    """Return absolute path of generated/<project_name> if it exists, else None."""
    if not project_name:
        return None
    candidate = Path("generated") / project_name
    if candidate.exists() and candidate.is_dir():
        return str(candidate.resolve())
    # tolerant: try sanitize spaces -> hyphens
    alt = Path("generated") / project_name.replace(" ", "-")
    if alt.exists() and alt.is_dir():
        return str(alt.resolve())
    return None

def list_project_files(project_dir: str) -> list:
    p = Path(project_dir)
    files = []
    for f in p.rglob("*"):
        if f.is_file():
            rel = str(f.relative_to(p))
            files.append(rel)
    return files

def read_file_snippet(project_dir: str, relpath: str, max_chars: int = 4000) -> str:
    p = Path(project_dir) / relpath
    if not p.exists():
        return ""
    txt = p.read_text(encoding="utf-8")
    if len(txt) > max_chars:
        return txt[:max_chars] + "\n\n... (truncated)"
    return txt

def compose_run_instructions(project_dir: str) -> list:
    """
    Return a list of plain text run instructions depending on project contents.
    """
    inst = []
    p = Path(project_dir)
    # Node / React / JS project
    if (p / "package.json").exists():
        inst.append("1) Ensure Node.js (>=16) and npm are installed. Check with `node -v` and `npm -v`.")
        inst.append(f"2) In terminal: cd {os.path.relpath(project_dir)}")
        inst.append("3) Install dependencies: `npm install`")
        inst.append("4) Start dev server: `npm start`")
        inst.append("5) Or build for production: `npm run build`")
        return inst

    # Python single-file project (common)
    # find a .py at top level; if exactly one, show how to run it
    py_files = [f for f in p.iterdir() if f.is_file() and f.suffix == ".py"]
    if py_files:
        # choose most likely main file (named main.py, app.py, or only file)
        mainfile = None
        for name in ("main.py", "app.py", "run.py", "index.py"):
            candidate = p / name
            if candidate.exists():
                mainfile = name
                break
        if not mainfile:
            # pick the largest or first python file
            mainfile = py_files[0].name
        inst.append("1) Ensure you have Python 3.8+ installed. Check with `python --version` or `python3 --version`.")
        inst.append(f"2) In terminal: cd {os.path.relpath(project_dir)}")
        inst.append(f"3) Run: `python {mainfile}`  (or `python3 {mainfile}` on some systems)")
        inst.append("4) If the project includes requirements.txt, run `python -m pip install -r requirements.txt` before step 3.")
        return inst

    # fallback
    inst.append(f"Open the folder: {project_dir} and inspect files. I couldn't detect a standard runtime (package.json or .py).")
    return inst

def print_bundle_excerpt(project_dir: str, max_files: int = 4):
    files = list_project_files(project_dir)
    if not files:
        console.print("No files found in project folder.")
        return
    console.print(f"Files ({len(files)}): {', '.join(files[:max_files])}" + (" ..." if len(files) > max_files else ""))
    # show the most likely runnable file snippet
    # prefer main.py, index.js, package.json
    prefer = ["main.py", "sum.py", "app.py", "index.js", "src/App.js", "package.json", "README.md"]
    chosen = None
    for p in prefer:
        if p in files:
            chosen = p
            break
    if not chosen:
        chosen = files[0]
    snippet = read_file_snippet(project_dir, chosen)
    console.rule(f"Snippet: {chosen}")
    console.print(snippet)
    console.rule()

def main():
    model = os.getenv("GEMINI_MODEL", "gemini-1.5-pro")
    embedding_model = os.getenv("EMBEDDING_MODEL", "text-embedding-004")

    # instantiate clients
    client = GeminiClient(model=model, embedding_model=embedding_model)
    memory = RAGMemory()
    orchestrator = Orchestrator(client, memory)

    console.print("[bold cyan]AutoGen-style Project Generator[/bold cyan]")
    console.print("You can request a project (e.g. 'create a React landing page for a restaurant') OR ask follow-ups like 'how to run this in terminal'.")
    console.print("When asking a follow-up, provide the project name (or leave blank to use previously generated project if available).")
    console.print("Type 'exit' to quit.\n")

    last_project = None  # remember last project name used in this session

    while True:
        try:
            user_prompt = Prompt.ask("[bold blue]Project request / question[/bold blue]")
            if not user_prompt or user_prompt.strip().lower() in ("exit", "quit"):
                break

            # ask for project name but allow blank
            project_name = Prompt.ask("Project folder name (short, e.g. scriptsmith-landing-page). Leave blank to use last project", default="").strip()
            if not project_name:
                project_name = last_project

            # If this looks like a 'how to run' or 'how to use' follow-up, answer from existing project if possible
            if is_run_intent(user_prompt):
                if not project_name:
                    console.print("[yellow]No project name provided and no previous project in this session. I need a project folder name to explain how to run it.[/yellow]")
                    continue
                project_dir = detect_project_dir(project_name)
                if not project_dir:
                    console.print(f"[red]Project '{project_name}' not found under ./generated/. If you meant a new project, I can generate it. Otherwise, provide the correct project name.[/red]")
                    continue
                console.print(f"[green]Found project at {project_dir}. Here are run instructions and an excerpt:[/green]\n")
                run_instructions = compose_run_instructions(project_dir)
                console.rule("[bold]Run Instructions[/bold]")
                for line in run_instructions:
                    console.print(line)
                console.print()
                print_bundle_excerpt(project_dir)
                # do not call codegen; continue loop
                last_project = project_name
                continue

            # Otherwise treat it as a new project request
            console.print("[yellow]Planner & CodeGen are working...[/yellow]")
            res = orchestrator.generate_execute_and_return(user_prompt, project_name or "my-project")
            # print result (reuse the helper from previous main.py)
            console.rule("[bold green]Generation Result[/bold green]")
            console.print(f"Project: [bold]{res.get('project_name')}[/bold]")
            console.print(f"Saved to: {res.get('project_dir')}")
            console.print(f"Verification success: {res.get('success')}")
            console.print()
            if res.get("verification_outputs"):
                console.rule("[bold]Verification Outputs[/bold]")
                for vo in res["verification_outputs"]:
                    console.print(f"Command: {vo.get('cmd')}")
                    console.print(f"Return code: {vo.get('rc')}")
                    if vo.get("stdout"):
                        console.print("[bold]Stdout:[/bold]")
                        console.print(vo.get("stdout")[:4000])
                    if vo.get("stderr"):
                        console.print("[bold]Stderr:[/bold]")
                        console.print(vo.get("stderr")[:4000])
                    console.print()
            if res.get("run_instructions"):
                console.rule("[bold]Run Instructions[/bold]")
                for line in res["run_instructions"]:
                    console.print(line)
                console.print()
            console.rule("[bold]Project Bundle (all files) [/bold]")
            console.print(res.get("bundle_text", "")[:20000])
            console.rule("[bold]Log[/bold]")
            for entry in res.get("log", []):
                console.print(entry)
            last_project = res.get("project_name")
            console.print("\nYou can now ask for another project or refine this one.\n")

        except KeyboardInterrupt:
            console.print("\nExiting.")
            break
        except Exception as e:
            console.print(f"[red]Unhandled error:[/red] {e}")

if __name__ == "__main__":
    main()
