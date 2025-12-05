"""
codegen_agent.py

Produces a project as a file map using the LLM. The LLM is instructed to return files in a strict,
machine-parsable marker format:

--FILE: <relative/path/to/file.ext>
<file contents>
--END_FILE--

Multiple files follow one after the other.

The CodeGenAgent.generate_project(...) returns a dict: { "relative/path": "file contents", ... }
"""
import re
from typing import Dict, Any, Optional
from llm_client import GeminiClient
from rag_memory import RAGMemory
from utils import extract_code_from_response

FILE_BLOCK_RE = re.compile(r"--FILE:\s*(?P<path>.+?)\s*\n(?P<content>.*?)(?=\n--END_FILE--)", re.DOTALL | re.IGNORECASE)

class CodeGenAgent:
    def __init__(self, llm: GeminiClient, rag: Optional[RAGMemory] = None):
        self.llm = llm
        self.rag = rag

    def _build_project_prompt(self, user_prompt: str, project_name: str, extra_instructions: str = "") -> str:
        rag_ctx = ""
        if self.rag:
            ctx = self.rag.search(user_prompt, n_results=3)
            if ctx:
                rag_ctx = "\n\n# Relevant memory/context\n" + "\n\n".join(ctx)

        prompt = f"""
You are an expert developer. Produce a complete project for the user's request below.
Return the project as a sequence of file blocks using EXACTLY the following format (no extra text):

--FILE: <relative/path/to/file.ext>
<file contents>
--END_FILE--

Return ALL files required to run the project. For any binary or image files include a placeholder comment and instructions (do not embed binary). The project should be runnable following standard commands for its ecosystem.
Do NOT include explanatory text, only the file blocks.

User request:
\"\"\"{user_prompt}\"\"\"

Project name: {project_name}

{extra_instructions}

{rag_ctx}

Make files concise but complete. Use modern best practices.
"""
        return prompt

    def generate_project(self, user_prompt: str, project_name: str, extra_instructions: str = "") -> Dict[str, str]:
        """
        Ask the LLM to produce a file-map for the project. Parse the returned file blocks and
        return a dict mapping relative paths => file contents.
        """
        prompt = self._build_project_prompt(user_prompt, project_name, extra_instructions)
        raw = self.llm.generate(prompt, temperature=0.1, max_output_tokens=2048)

        # Prefer to extract fenced code or blocks, but we require the --FILE blocks
        # If LLM returns extra chatter, we ignore it and parse blocks.
        matches = FILE_BLOCK_RE.finditer(raw)
        files = {}
        for m in matches:
            path = m.group("path").strip()
            content = m.group("content").rstrip()
            # strip any leading/trailing code fences inside content
            if content.startswith("```"):
                # remove surrounding ```lang\n and final ```
                content = content.split("\n", 1)[1]
                content = content.rsplit("```", 1)[0]
            files[path] = content
        # If we found nothing, attempt to heuristically extract any single code block as a fallback
        if not files:
            fallback = extract_code_from_response(raw)
            # put into a default file if it's likely a single file
            if fallback and len(fallback.splitlines()) > 3:
                files[f"{project_name}/README_extracted.txt"] = fallback
        return files
