"""
Curiosity Engine - Ollama/Mistral LLM Client

Async wrapper around the Ollama API for all LLM interactions:
- Concept extraction from text chunks
- Question generation for teaching
- Answer evaluation
- Teaching content generation
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import AsyncIterator, Optional

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

# Retry settings for Ollama connection failures
MAX_RETRIES = 3
RETRY_BASE_DELAY = 5.0  # seconds, doubles each retry


class LLMClient:
    """Async client for Ollama API (Mistral model)."""

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 300.0,
    ):
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.model = model or settings.ollama_model
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=self.timeout,
                limits=httpx.Limits(
                    max_connections=2,
                    max_keepalive_connections=1,
                ),
            )
        return self._client

    async def close(self):
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    # ── Core Generation ──────────────────────────────────────────

    # Ollama inference options optimized for 4GB VRAM + 16GB RAM (10 cores).
    # num_ctx=4096: full context window for quality -- no information loss.
    # num_gpu=99: offload as many model layers as possible to GPU.
    # num_thread=10: use all physical cores for CPU-bound layers (logical=16, physical=10).
    _OLLAMA_OPTIONS = {
        "num_ctx": 4096,
        "num_gpu": 99,
        "num_thread": 10,
    }

    async def generate(self, prompt: str, system: str = "", temperature: float = 0.7) -> str:
        """Generate a complete response from the LLM with automatic retry."""
        payload = {
            "model": self.model,
            "prompt": prompt,
            "system": system,
            "stream": False,
            "options": {**self._OLLAMA_OPTIONS, "temperature": temperature},
        }

        last_error = None
        for attempt in range(MAX_RETRIES):
            try:
                client = await self._get_client()
                resp = await client.post(f"{self.base_url}/api/generate", json=payload)
                resp.raise_for_status()
                return resp.json().get("response", "")
            except httpx.TimeoutException as e:
                last_error = e
                logger.warning(
                    f"LLM request timed out (attempt {attempt + 1}/{MAX_RETRIES}). "
                    f"Retrying in {RETRY_BASE_DELAY * (2 ** attempt):.0f}s..."
                )
            except (httpx.ConnectError, httpx.RemoteProtocolError, ConnectionError) as e:
                last_error = e
                logger.warning(
                    f"LLM connection failed (attempt {attempt + 1}/{MAX_RETRIES}): {e}. "
                    f"Retrying in {RETRY_BASE_DELAY * (2 ** attempt):.0f}s..."
                )
                # Force recreate the client on connection errors
                if self._client and not self._client.is_closed:
                    await self._client.aclose()
                self._client = None
            except httpx.HTTPStatusError as e:
                if e.response.status_code >= 500:
                    last_error = e
                    logger.warning(
                        f"Ollama returned {e.response.status_code} (attempt {attempt + 1}/{MAX_RETRIES}). "
                        f"Retrying in {RETRY_BASE_DELAY * (2 ** attempt):.0f}s..."
                    )
                else:
                    logger.error(f"LLM generation failed: {e}")
                    raise
            except httpx.HTTPError as e:
                last_error = e
                logger.warning(
                    f"LLM HTTP error (attempt {attempt + 1}/{MAX_RETRIES}): {e}. "
                    f"Retrying in {RETRY_BASE_DELAY * (2 ** attempt):.0f}s..."
                )

            if attempt < MAX_RETRIES - 1:
                delay = RETRY_BASE_DELAY * (2 ** attempt)
                await asyncio.sleep(delay)

        logger.error(f"LLM generation failed after {MAX_RETRIES} attempts: {last_error}")
        raise last_error

    async def generate_stream(self, prompt: str, system: str = "", temperature: float = 0.7) -> AsyncIterator[str]:
        """Stream response tokens from the LLM."""
        client = await self._get_client()
        payload = {
            "model": self.model,
            "prompt": prompt,
            "system": system,
            "stream": True,
            "options": {**self._OLLAMA_OPTIONS, "temperature": temperature},
        }
        try:
            async with client.stream("POST", f"{self.base_url}/api/generate", json=payload) as resp:
                resp.raise_for_status()
                async for line in resp.aiter_lines():
                    if line.strip():
                        data = json.loads(line)
                        token = data.get("response", "")
                        if token:
                            yield token
                        if data.get("done", False):
                            break
        except httpx.HTTPError as e:
            logger.error(f"LLM streaming failed: {e}")
            raise

    async def generate_json(self, prompt: str, system: str = "", temperature: float = 0.3) -> dict:
        """Generate a JSON response from the LLM. Lower temperature for structured output."""
        raw = await self.generate(prompt, system=system, temperature=temperature)

        # Try to extract JSON from the response
        raw = raw.strip()

        # Handle markdown code blocks
        if raw.startswith("```json"):
            raw = raw[7:]
        elif raw.startswith("```"):
            raw = raw[3:]
        if raw.endswith("```"):
            raw = raw[:-3]

        raw = raw.strip()

        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            # Try to find JSON object in the response
            start = raw.find("{")
            end = raw.rfind("}") + 1
            if start != -1 and end > start:
                try:
                    return json.loads(raw[start:end])
                except json.JSONDecodeError:
                    pass

            # Try to find JSON array
            start = raw.find("[")
            end = raw.rfind("]") + 1
            if start != -1 and end > start:
                try:
                    return json.loads(raw[start:end])
                except json.JSONDecodeError:
                    pass

            logger.warning(f"Failed to parse LLM JSON response: {raw[:200]}...")
            return {}

    # ── Health Check ─────────────────────────────────────────────

    async def is_available(self) -> bool:
        """Check if Ollama is running and the model is available."""
        try:
            client = await self._get_client()
            resp = await client.get(f"{self.base_url}/api/tags")
            resp.raise_for_status()
            models = [m["name"] for m in resp.json().get("models", [])]
            # Check if our model (or any variant like "mistral:latest") is available
            return any(self.model in m for m in models)
        except Exception:
            return False


# Singleton
llm_client = LLMClient()
