"""
executor.py
Executes generated python code safely.

- run_python_code(code, timeout, allow_input=False) -> (exit_code, stdout, stderr)
- run_interactive_code(code) -> exit_code (stdin attached)
"""
import subprocess
import tempfile
import os
import sys
import uuid
from typing import Tuple

# Guard disables input() to avoid hangs in automated execution.
_INPUT_GUARD = r'''
# --- injected guard: disable input() to prevent blocking ---
import builtins
def _disabled_input(*args, **kwargs):
    raise RuntimeError("input() is disabled in generated code executed by the agent.")
builtins.input = _disabled_input
# --- end guard ---
'''

def run_python_code(code: str, timeout: int = 20, allow_input: bool = False) -> Tuple[int, str, str]:
    tmpdir = tempfile.gettempdir()
    fname = os.path.join(tmpdir, f"agent_exec_{uuid.uuid4().hex}.py")
    final_code = code if allow_input else (_INPUT_GUARD + "\n\n" + code)

    with open(fname, "w", encoding="utf-8") as f:
        f.write(final_code)

    try:
        proc = subprocess.run([sys.executable, "-u", fname],
                              capture_output=True,
                              text=True,
                              timeout=timeout,
                              check=False)
        return proc.returncode, proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as e:
        stdout = e.stdout or ""
        stderr = (e.stderr or "") + f"\nTimeout after {timeout} seconds"
        return -1, stdout, stderr
    except Exception as e:
        return -2, "", f"Executor error: {e}"
    finally:
        try:
            os.remove(fname)
        except Exception:
            pass

def run_interactive_code(code: str, filename_hint: str = "agent_interactive") -> int:
    tmpdir = tempfile.gettempdir()
    fname = os.path.join(tmpdir, f"{filename_hint}_{uuid.uuid4().hex}.py")
    with open(fname, "w", encoding="utf-8") as f:
        f.write(code)
    try:
        rc = subprocess.call([sys.executable, fname])
        return rc
    finally:
        try:
            os.remove(fname)
        except Exception:
            pass
