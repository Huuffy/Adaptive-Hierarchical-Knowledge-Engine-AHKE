"""
Curiosity Engine - Shared API Dependencies

Provides singleton instances of core services to route handlers.
"""

from __future__ import annotations

import logging

from app.config import settings
from app.core.llm_client import LLMClient
from app.core.graph_builder import HierarchyTree
from app.core.teaching_engine import AdaptiveTeachingEngine
from app.core.pipeline import PipelineOrchestrator

logger = logging.getLogger(__name__)


# ── LLM ──────────────────────────────────────────────────────

_llm_client: LLMClient | None = None


def get_llm_client() -> LLMClient:
    global _llm_client
    if _llm_client is None:
        _llm_client = LLMClient()
    return _llm_client


async def close_llm():
    global _llm_client
    if _llm_client:
        await _llm_client.close()
        _llm_client = None


# ── Hierarchy Tree ────────────────────────────────────────────

_hierarchy_tree: HierarchyTree | None = None


def get_hierarchy_tree() -> HierarchyTree:
    global _hierarchy_tree
    if _hierarchy_tree is None:
        _hierarchy_tree = HierarchyTree()
    return _hierarchy_tree


# Backward-compatible alias
def get_graph_builder() -> HierarchyTree:
    return get_hierarchy_tree()


# ── Teaching Engine ──────────────────────────────────────────

_teaching_engine: AdaptiveTeachingEngine | None = None


def get_teaching_engine() -> AdaptiveTeachingEngine:
    global _teaching_engine
    if _teaching_engine is None:
        _teaching_engine = AdaptiveTeachingEngine(
            llm_client=get_llm_client(),
            hierarchy_tree=get_hierarchy_tree(),
        )
    return _teaching_engine


# ── Pipeline ─────────────────────────────────────────────────

_pipeline: PipelineOrchestrator | None = None


def get_pipeline() -> PipelineOrchestrator:
    global _pipeline
    if _pipeline is None:
        _pipeline = PipelineOrchestrator(
            llm_client=get_llm_client(),
            graph_builder=get_hierarchy_tree(),
            max_pages=settings.max_scrape_pages,
            max_tokens_per_chunk=settings.chunk_max_tokens,
        )
    return _pipeline
