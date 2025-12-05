"""
llm_client.py
Defensive wrapper for google-genai (Gemini) that supports multiple SDK shapes.
Provides:
 - GeminiClient.generate(prompt, temperature, max_output_tokens) -> str
 - GeminiClient.embed_texts(list[str]) -> List[List[float]]
"""
import os
from typing import List, Optional, Any
from dataclasses import dataclass
import traceback

try:
    from google import genai
except Exception as e:
    raise ImportError("google-genai SDK is required. Install `google-genai`. Error: " + str(e))

@dataclass
class LLMConfig:
    model: str
    embedding_model: str

class GeminiClient:
    def __init__(self,
                 api_key: Optional[str] = None,
                 model: str = "gemini-1.5-pro",
                 embedding_model: str = "text-embedding-004"):
        api_key = api_key or os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY is required (set env or pass to GeminiClient)")

        # Defensive client creation
        self.client = genai.Client(api_key=api_key)
        self.config = LLMConfig(model=model, embedding_model=embedding_model)

    def generate(self, prompt: str, temperature: float = 0.2, max_output_tokens: int = 1024) -> str:
        """
        Generate plain text. Try multiple call shapes to be compatible across SDK versions.
        """
        def _parse_resp(resp: Any) -> Optional[str]:
            if resp is None:
                return None
            if hasattr(resp, "text") and resp.text:
                return resp.text
            # output field (various shapes)
            out = getattr(resp, "output", None)
            if out:
                try:
                    if isinstance(out, list) and len(out) > 0:
                        first = out[0]
                        content = getattr(first, "content", None) or (first.get("content") if isinstance(first, dict) else None)
                        if content and isinstance(content, list) and len(content) > 0:
                            item0 = content[0]
                            if hasattr(item0, "text") and item0.text:
                                return item0.text
                            if isinstance(item0, dict) and "text" in item0:
                                return item0["text"]
                except Exception:
                    pass
            candidates = getattr(resp, "candidates", None)
            if candidates:
                try:
                    c0 = candidates[0]
                    if hasattr(c0, "content") and c0.content:
                        return c0.content
                    if isinstance(c0, dict) and "content" in c0:
                        return c0["content"]
                    msg = getattr(c0, "message", None) or (c0.get("message") if isinstance(c0, dict) else None)
                    if msg and isinstance(msg, dict) and "content" in msg:
                        cont = msg["content"]
                        if isinstance(cont, list) and cont and isinstance(cont[0], dict) and "text" in cont[0]:
                            return cont[0]["text"]
                except Exception:
                    pass
            try:
                s = str(resp)
                if s and len(s) > 0:
                    return s
            except Exception:
                pass
            return None

        last_exc = None

        # Try: models.generate_content with generation_config
        try:
            resp = self.client.models.generate_content(
                model=self.config.model,
                contents=prompt,
                generation_config={"temperature": temperature, "max_output_tokens": max_output_tokens}
            )
            parsed = _parse_resp(resp)
            if parsed is not None:
                return parsed
        except TypeError as e:
            last_exc = e
        except Exception as e:
            last_exc = e

        # Try without generation_config
        try:
            resp = self.client.models.generate_content(
                model=self.config.model,
                contents=prompt
            )
            parsed = _parse_resp(resp)
            if parsed is not None:
                return parsed
        except Exception as e:
            last_exc = e

        # Try client.models.generate(...) style
        try:
            resp = getattr(self.client.models, "generate", None)
            if callable(resp):
                out = resp(
                    model=self.config.model,
                    prompt=prompt,
                    temperature=temperature,
                    max_output_tokens=max_output_tokens
                )
                parsed = _parse_resp(out)
                if parsed is not None:
                    return parsed
        except Exception as e:
            last_exc = e

        # Try messages style
        try:
            messages = [{"role": "user", "content": [{"type": "text", "text": prompt}]}]
            resp = self.client.models.generate_content(
                model=self.config.model,
                contents=messages
            )
            parsed = _parse_resp(resp)
            if parsed is not None:
                return parsed
        except Exception as e:
            last_exc = e

        tb = traceback.format_exc()
        raise RuntimeError(f"Failed to generate text. Last exception: {repr(last_exc)}\nTrace:\n{tb}")

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """
        Return List[List[float]] embeddings for given texts.
        Defensive parsing of multiple SDK response shapes.
        """
        if not texts:
            return []

        resp = self.client.models.embed_content(
            model=self.config.embedding_model,
            contents=texts
        )

        vectors: List[List[float]] = []
        data = getattr(resp, "data", None)
        if data:
            for item in data:
                vec = None
                if hasattr(item, "embedding"):
                    vec = item.embedding
                elif hasattr(item, "values"):
                    vec = item.values
                elif isinstance(item, dict) and ("embedding" in item or "values" in item):
                    vec = item.get("embedding") or item.get("values")
                else:
                    try:
                        vec = list(item)
                    except Exception:
                        vec = None
                if vec is None:
                    raise RuntimeError(f"Unable to extract embedding from: {item}")
                if hasattr(vec, "values"):
                    vec = vec.values
                vectors.append([float(x) for x in vec])
            return vectors

        # resp is list/tuple
        if isinstance(resp, (list, tuple)):
            if resp and all(isinstance(x, (int, float)) for x in resp):
                return [[float(x) for x in resp]]
            out = []
            for r in resp:
                v = getattr(r, "values", r)
                out.append([float(x) for x in list(v)])
            return out

        if hasattr(resp, "embedding"):
            single = getattr(resp, "embedding")
            if hasattr(single, "values"):
                single = single.values
            return [[float(x) for x in single]]

        if hasattr(resp, "embeddings"):
            emb = getattr(resp, "embeddings")
            out = []
            for e in emb:
                v = getattr(e, "values", e)
                out.append([float(x) for x in list(v)])
            return out

        raise RuntimeError("Unable to parse embeddings response shape from google-genai SDK.")
