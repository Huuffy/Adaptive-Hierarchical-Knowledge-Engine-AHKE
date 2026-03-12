"""
Curiosity Engine - Progress API Routes

Retrieves user learning progress and session statistics.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException

from app.api.dependencies import get_teaching_engine, get_hierarchy_tree

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/{session_id}")
async def get_progress(session_id: str):
    """Get learning progress for a session."""
    engine = get_teaching_engine()
    progress = engine.get_progress(session_id)

    if "error" in progress:
        raise HTTPException(status_code=404, detail=progress["error"])

    return progress


@router.get("/{session_id}/stats")
async def get_stats(session_id: str):
    """Get detailed statistics for a session including graph metrics."""
    engine = get_teaching_engine()
    progress = engine.get_progress(session_id)

    if "error" in progress:
        raise HTTPException(status_code=404, detail=progress["error"])

    tree = get_hierarchy_tree()
    try:
        data = await tree.get_graph_data(session_id)
    except Exception:
        data = {"nodes": [], "edges": []}

    difficulty_breakdown = {1: 0, 2: 0, 3: 0}
    for node in data.get("nodes", []):
        d = node.get("difficulty", 1)
        if d in difficulty_breakdown:
            difficulty_breakdown[d] += 1

    return {
        **progress,
        "graph_stats": {
            "total_nodes": len(data.get("nodes", [])),
            "total_edges": len(data.get("edges", [])),
            "difficulty_breakdown": difficulty_breakdown,
        },
    }
