"""
orchestrator.py

Updated orchestrator that:
- Uses CodeGenAgent.generate_project(...) to get a file map
- Saves files under generated/<project_name>/
- Attempts to run verification commands (npm install/build etc.) if detected
- If verification fails, calls DebuggerAgent to return patched files
- After attempts (success or exhausted), returns final textual bundle, run instructions, and logs
"""
import os
import shutil
import subprocess
import tempfile
import uuid
import json
from typing import Dict, List, Any, Tuple

from llm_client import GeminiClient
from rag_memory import RAGMemory
from codegen_agent import CodeGenAgent
from utils import print_code
from rich.console import Console

console = Console()

# DebuggerAgent uses the same marker format as CodeGenAgent: --FILE: path ... --END_FILE--
import re
FILE_BLOCK_RE = re.compile(r"--FILE:\s*(?P<path>.+?)\s*\n(?P<content>.*?)(?=\n--END_FILE--)", re.DOTALL | re.IGNORECASE)


class DebuggerAgent:
    def __init__(self, llm: GeminiClient):
        self.llm = llm

    def request_fixes(self, user_prompt: str, failing_command: str, stdout: str, stderr: str, current_files: Dict[str,str]) -> Dict[str,str]:
        """
        Ask the LLM to return corrected files (in --FILE blocks) to fix the failing command.
        Provide the failing stdout/stderr and the list of current files.
        """
        files_list = "\n".join(f"- {p}" for p in current_files.keys())
        prompt = f"""
You are a debugging assistant. The user asked: {user_prompt}

The orchestrator tried to run:
{failing_command}
It produced stdout:
{stdout}
and stderr:
{stderr}

Here are the current project files:
{files_list}

Return only the **updated file blocks** needed to fix the problem using the same exact marker format:

--FILE: <relative/path/to/file.ext>
<file contents>
--END_FILE--

Only return files that should be changed. Do NOT return anything else.
"""
        raw = self.llm.generate(prompt, temperature=0.0, max_output_tokens=2048)
        # parse blocks
        files = {}
        for m in FILE_BLOCK_RE.finditer(raw):
            path = m.group("path").strip()
            content = m.group("content").rstrip()
            if content.startswith("```"):
                content = content.split("\n", 1)[1].rsplit("```", 1)[0]
            files[path] = content
        return files


class Orchestrator:
    def __init__(self, llm: GeminiClient, memory: RAGMemory):
        self.llm = llm
        self.memory = memory
        self.codegen = CodeGenAgent(llm, rag=memory)
        self.debugger = DebuggerAgent(llm)

        # how many debug iterations when verification fails
        self.max_debug_attempts = int(os.getenv("MAX_DEBUG_ATTEMPTS", "3"))

    # ------------------ filesystem helpers ------------------
    def _save_files(self, project_dir: str, files: Dict[str,str]) -> None:
        # project_dir is the directory where files are written
        for relpath, content in files.items():
            # ensure path inside project_dir
            safe_path = os.path.normpath(os.path.join(project_dir, relpath))
            abs_project = os.path.abspath(project_dir)
            if not os.path.abspath(safe_path).startswith(abs_project):
                # Prevent path traversal
                raise RuntimeError(f"Invalid path: {relpath}")
            os.makedirs(os.path.dirname(safe_path), exist_ok=True)
            with open(safe_path, "w", encoding="utf-8") as f:
                f.write(content)

    def _collect_text_bundle(self, files: Dict[str,str]) -> str:
        """Return a single textual bundle showing all files (path + contents)."""
        parts = []
        for path, content in files.items():
            parts.append(f"--- FILE: {path} ---\n{content}\n")
        return "\n".join(parts)

    # ------------------ detection of verification commands ------------------
    def _detect_commands_for_project(self, project_dir: str) -> List[Tuple[str,str]]:
        """
        Return a list of (cwd, command) tuples to try for verification.
        For JS/React projects: if package.json exists, run npm install && npm run build (if package.json has 'build' script).
        For Python projects: if requirements.txt exists, we can try pip install -r requirements.txt (optional).
        """
        cmds = []
        pkg = os.path.join(project_dir, "package.json")
        if os.path.exists(pkg):
            cmds.append( (project_dir, "npm install") )
            # check if package.json has build script
            try:
                with open(pkg, "r", encoding="utf-8") as f:
                    pj = json.load(f)
                scripts = pj.get("scripts", {})
                if "build" in scripts:
                    cmds.append( (project_dir, "npm run build") )
            except Exception:
                pass
        # python: optional verification (we won't auto-install for safety)
        req = os.path.join(project_dir, "requirements.txt")
        if os.path.exists(req):
            cmds.append( (project_dir, f"python -m pip install -r {req}") )
        return cmds

    def _run_command(self, cwd: str, cmd: str, timeout: int = 60) -> Tuple[int, str, str]:
        """
        Run a shell command using subprocess.run, returning (rc, stdout, stderr).
        Use shell=True for convenience (commands like 'npm install').
        """
        try:
            proc = subprocess.run(cmd, cwd=cwd, shell=True, capture_output=True, text=True, timeout=timeout)
            return proc.returncode, proc.stdout, proc.stderr
        except subprocess.TimeoutExpired as e:
            return -1, e.stdout or "", (e.stderr or "") + f"\nTimeout after {timeout}s"
        except FileNotFoundError as e:
            return -2, "", str(e)

    # ------------------ main flow ------------------
    def generate_execute_and_return(self, user_prompt: str, project_name: str, extra_instructions: str = "") -> Dict[str,Any]:
        """
        The end-to-end flow the user requested:
        - CodeGen -> generate project files
        - Save files under generated/<project_name>/
        - Attempt verification commands (npm install/build etc.)
        - If failures, request fixes from DebuggerAgent (up to max_debug_attempts)
        - Return final textual bundle, run instructions, and logs
        """
        request_id = f"req-{uuid.uuid4().hex}"
        results_log = []
        # 1) Generate project file map
        files = self.codegen.generate_project(user_prompt, project_name, extra_instructions)
        if not files:
            return {"success": False, "error": "CodeGen returned no files", "log": []}

        # 2) Prepare project dir
        out_root = os.path.abspath("generated")
        project_dir = os.path.join(out_root, project_name)
        # remove existing folder (but be careful), create fresh directory
        if os.path.exists(project_dir):
            shutil.rmtree(project_dir)
        os.makedirs(project_dir, exist_ok=True)

        # 3) Save initial files
        self._save_files(project_dir, files)
        results_log.append({"action":"save_initial_files", "count": len(files)})

        # 4) Detect verification commands
        commands = self._detect_commands_for_project(project_dir)
        results_log.append({"action":"detect_commands", "commands": [c for _,c in commands]})
        debug_attempt = 0
        verify_success = True
        verification_outputs = []

        for cwd, cmd in commands:
            # run each command; if any fails we attempt debugging loop
            rc, out, err = self._run_command(cwd, cmd, timeout=300)
            verification_outputs.append({"cmd":cmd, "rc":rc, "stdout": out, "stderr": err})
            results_log.append({"action":"run_command", "cmd":cmd, "rc":rc})
            if rc != 0:
                verify_success = False
                # debug loop for this failing command
                while debug_attempt < self.max_debug_attempts and rc != 0:
                    debug_attempt += 1
                    # ask debugger for updated files
                    patched = self.debugger.request_fixes(user_prompt, cmd, out, err, files)
                    if not patched:
                        # debugger returned nothing usable
                        results_log.append({"action":"debug_no_patches", "attempt": debug_attempt})
                        break
                    # apply patches to files dict and to disk
                    for pth, content in patched.items():
                        files[pth] = content
                    self._save_files(project_dir, patched)
                    results_log.append({"action":"applied_patches", "attempt": debug_attempt, "patched_files": list(patched.keys())})
                    # retry the failing command
                    rc, out, err = self._run_command(cwd, cmd, timeout=300)
                    verification_outputs.append({"cmd":cmd, "rc":rc, "stdout": out, "stderr": err})
                    results_log.append({"action":"re_run_command", "cmd":cmd, "rc":rc, "attempt": debug_attempt})
                    if rc == 0:
                        break
                # after debug loop, if still failing mark failure
                if rc != 0:
                    results_log.append({"action":"command_failed", "cmd":cmd, "final_rc": rc})
                    # continue to next commands but keep verify_success False
        # End for commands

        # 5) Prepare final textual bundle to return to user
        bundle_text = self._collect_text_bundle(files)

        # 6) Prepare run instructions (detect common case)
        run_instructions = []
        if os.path.exists(os.path.join(project_dir, "package.json")):
            run_instructions.append("Install Node.js (>=16) and npm.")
            run_instructions.append(f"cd {os.path.relpath(project_dir)}")
            run_instructions.append("npm install")
            run_instructions.append("npm start  # or npm run build for production")
        elif os.path.exists(os.path.join(project_dir, "requirements.txt")):
            run_instructions.append("python -m venv venv && venv\\Scripts\\activate (Windows) or source venv/bin/activate (Unix)")
            run_instructions.append("python -m pip install -r requirements.txt")
            run_instructions.append("python main.py")

        # 7) Save final snapshot (optional)
        try:
            self.memory.add_entry(f"project-{request_id}", bundle_text, {"type":"project_bundle", "project":project_name})
        except Exception:
            # memory writing must not break the flow
            pass

        return {
            "success": verify_success,
            "project_name": project_name,
            "project_dir": project_dir,
            "files": files,
            "bundle_text": bundle_text,
            "verification_outputs": verification_outputs,
            "log": results_log,
            "run_instructions": run_instructions
        }
