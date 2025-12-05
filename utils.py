"""
utils.py
Helpers for extracting code from LLM responses, printing, etc.
"""
import re
from rich.console import Console
from rich.syntax import Syntax

console = Console()

def print_code(code: str, title: str = "Code"):
    console.rule(title)
    syntax = Syntax(code, "python", line_numbers=True)
    console.print(syntax)
    console.rule()

def extract_code_from_response(text: str) -> str:
    """
    Extract likely Python code from model response.
    Preference: fenced code blocks -> <CODE_START> markers -> heuristic extraction.
    """
    if not isinstance(text, str):
        return ""

    # 1) fenced code blocks
    fences = re.findall(r"```(?:[a-zA-Z0-9\-\_]+)?\n(.*?)```", text, flags=re.DOTALL)
    if fences:
        return fences[0].strip()

    # 2) <CODE_START> ... <CODE_END>
    m = re.search(r"<CODE_START>(.*?)<CODE_END>", text, flags=re.DOTALL)
    if m:
        return m.group(1).strip()

    # 3) Heuristic contiguous code-like lines
    lines = text.splitlines()
    best_block = []
    current = []
    code_line_patterns = (
        r'^\s*(import|from)\s+',
        r'^\s*(def|class)\s+',
        r'^\s*if\s+.*:\s*$',
        r'^\s*for\s+.*:\s*$',
        r'^\s*while\s+.*:\s*$',
        r'.*=\s*.*',
        r'^\s*print\(',
    )
    pat = re.compile("|".join(code_line_patterns))
    for ln in lines:
        if pat.search(ln):
            current.append(ln)
        else:
            if len(current) > len(best_block):
                best_block = current
            current = []
    if len(current) > len(best_block):
        best_block = current
    if best_block and len(best_block) >= 2:
        return "\n".join(best_block).strip()

    return text.strip()
