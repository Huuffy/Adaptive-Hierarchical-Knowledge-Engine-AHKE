"""
Curiosity Engine - Graph API Routes

Provides knowledge hierarchy data for the frontend tree visualization.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException

from app.api.dependencies import get_hierarchy_tree, get_teaching_engine

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/hierarchy/{session_id}")
async def get_hierarchy(session_id: str):
    """Get the full hierarchy tree as nested JSON for the frontend tree panel."""
    tree = get_hierarchy_tree()
    engine = get_teaching_engine()
    state = engine.get_current_state(session_id)
    current_node_id = state.get("node_id") if not isinstance(state.get("error"), str) else None

    result = tree.to_frontend_tree(session_id, current_node_id)
    if not result:
        return {"id": "", "name": "", "children": []}
    return result


@router.get("/nodes/{session_id}")
async def get_graph_nodes(session_id: str):
    """Get all nodes and edges (flat list, backward-compatible)."""
    tree = get_hierarchy_tree()
    try:
        data = await tree.get_graph_data(session_id)
    except Exception as e:
        logger.error(f"Failed to get graph data: {e}")
        return {"nodes": [], "edges": []}
    return data


@router.get("/progress/{session_id}")
async def get_graph_progress(session_id: str):
    """Get mastery progress stats for a session."""
    tree = get_hierarchy_tree()
    engine = get_teaching_engine()

    progress = tree.compute_progress(session_id)
    state = engine.get_current_state(session_id)

    progress["current_node_id"] = state.get("node_id")
    progress["current_branch"] = state.get("current_branch", [])

    return progress
