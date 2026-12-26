"""Optional local-LLM (Ollama) helpers with a hard grounding guard.

The LLM is only ever used to *re-organise or re-phrase* text/data that the system already holds.
Every LLM answer is checked against its source: any number, or too many unseen words, and the
answer is discarded in favour of the deterministic rule-based output. If Ollama is not running,
callers silently get the rule-based result and the API says so (`source: "rule-based"`).
"""
import os, re, time
from agents.ollama_client import call_llm_json, call_ollama, check_ollama_available

_cache = {"at": 0.0, "ok": False}

async def llm_available() -> bool:
    if os.getenv("MEDIFLOW_AI_USE_LLM", "true").lower() != "true": return False
    if time.time() - _cache["at"] < 30: return _cache["ok"]
    _cache["ok"] = await check_ollama_available(); _cache["at"] = time.time()
    return _cache["ok"]

_NUM = re.compile(r"\d+(?:[.,/]\d+)*")
_WORD = re.compile(r"[a-zA-Z]{5,}")

def numbers_in(text: str) -> set:
    return {n.replace(",", ".") for n in _NUM.findall(text or "")}

def grounded(output: str, source: str, min_ratio: float = 0.9) -> bool:
    """True only if every number in `output` occurs in `source` and >= min_ratio of its longer words do too."""
    if not numbers_in(output) <= numbers_in(source): return False
    src_words = {w.lower() for w in _WORD.findall(source or "")}
    out_words = [w.lower() for w in _WORD.findall(output or "")]
    if not out_words: return True
    return sum(1 for w in out_words if w in src_words) / len(out_words) >= min_ratio

async def llm_text(prompt: str, system: str, max_tokens: int = 400) -> str:
    if not await llm_available(): return ""
    return await call_ollama(prompt, system=system, max_tokens=max_tokens)

async def llm_json(prompt: str, system: str, max_tokens: int = 500) -> dict:
    if not await llm_available(): return {}
    return await call_llm_json(prompt, system=system, max_tokens=max_tokens)
