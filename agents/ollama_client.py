"""
Ollama client — calls local Ollama server, zero cost, no API key.
Falls back gracefully to rule-based logic if Ollama is not running.
"""
import httpx
import json
import os
import logging
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL    = os.getenv("OLLAMA_MODEL", "llama3")
OLLAMA_TIMEOUT  = float(os.getenv("OLLAMA_TIMEOUT", "60"))


async def check_ollama_available() -> bool:
    """Check if Ollama is running and the model is available."""
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(f"{OLLAMA_BASE_URL}/api/tags")
            if r.status_code == 200:
                models = r.json().get("models", [])
                available = [m["name"].split(":")[0] for m in models]
                if OLLAMA_MODEL.split(":")[0] in available:
                    return True
                logger.warning(
                    f"Ollama running but model '{OLLAMA_MODEL}' not found. "
                    f"Available: {available}. Run: ollama pull {OLLAMA_MODEL}"
                )
                return False
    except Exception:
        pass
    return False


async def call_ollama(prompt: str, system: str = "", max_tokens: int = 512) -> str:
    """
    Call Ollama's generate endpoint.
    Returns empty string on any failure (triggers rule-based fallback).
    """
    payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "system": system or "You are a medical AI assistant. Be concise and accurate.",
        "stream": False,
        "options": {
            "num_predict": max_tokens,
            "temperature": 0.2,
            "top_p": 0.9,
        },
    }
    try:
        async with httpx.AsyncClient(timeout=OLLAMA_TIMEOUT) as client:
            r = await client.post(f"{OLLAMA_BASE_URL}/api/generate", json=payload)
            r.raise_for_status()
            return r.json().get("response", "").strip()
    except httpx.ConnectError:
        logger.warning("Ollama not reachable — using rule-based fallback")
        return ""
    except httpx.TimeoutException:
        logger.warning(f"Ollama timed out after {OLLAMA_TIMEOUT}s — using fallback")
        return ""
    except Exception as e:
        logger.warning(f"Ollama error: {e} — using fallback")
        return ""


async def call_llm_json(prompt: str, system: str = "", max_tokens: int = 300) -> dict:
    """Call Ollama and parse JSON response. Returns {} on failure."""
    system_with_json = (system or "") + "\nIMPORTANT: Respond ONLY with valid JSON. No markdown, no explanation, no backticks."
    text = await call_ollama(prompt, system=system_with_json, max_tokens=max_tokens)
    if not text:
        return {}
    # Strip markdown fences if model added them
    text = text.strip()
    if text.startswith("```"):
        text = "\n".join(text.split("\n")[1:])
        text = text.rstrip("`").strip()
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else {}
    except json.JSONDecodeError:
        # Try to extract JSON object from surrounding text
        import re
        match = re.search(r'\{.*\}', text, re.DOTALL)
        if match:
            try:
                parsed = json.loads(match.group())
                return parsed if isinstance(parsed, dict) else {}
            except Exception:
                pass
        logger.debug(f"Could not parse Ollama JSON response: {text[:100]}")
        return {}


async def call_llm_text(prompt: str, system: str = "", max_tokens: int = 400) -> str:
    """Call Ollama for free-text response. Returns '' on failure."""
    return await call_ollama(prompt, system=system, max_tokens=max_tokens)
