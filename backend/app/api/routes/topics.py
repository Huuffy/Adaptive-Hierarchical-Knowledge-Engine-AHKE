"""
Curiosity Engine - Topics API Routes

Handles topic searching and teaching plan retrieval.
"""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException

from app.api.dependencies import get_teaching_engine, get_graph_builder
from app.models.schemas import TopicRequest

logger = logging.getLogger(__name__)
router = APIRouter()


@router.post("/search")
async def search_topic(request: TopicRequest):
    """Preview search results for a topic (before starting a session)."""
    topic = request.topic.strip()
    if not topic:
        raise HTTPException(status_code=400, detail="Topic cannot be empty")

    return {
        "topic": topic,
        "message": f"Ready to research '{topic}'. Start a session to begin.",
        "estimated_time": "30-60 seconds",
    }


@router.get("/plan/{session_id}")
async def get_teaching_plan(session_id: str):
    """Get the generated teaching plan (ordered concept list)."""
    graph = get_graph_builder()

    try:
        concepts = await graph.get_teaching_order(session_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get plan: {e}")

    if not concepts:
        raise HTTPException(
            status_code=404,
            detail="No teaching plan found. The pipeline may not have completed.",
        )

    # Get full graph data for stats
    graph_data = await graph.get_graph_data(session_id)

    total = len(graph_data["nodes"])
    covered = sum(1 for n in graph_data["nodes"] if n["mastery"] != "not_covered")

    return {
        "topic": concepts[0].get("name", "Unknown") if concepts else "Unknown",
        "total_concepts": total,
        "covered_concepts": covered,
        "plan": [
            {
                "concept_id": c["id"],
                "concept_name": c["name"],
                "depth_level": c.get("depth_level", 0),
                "mastery": c.get("mastery", "not_covered"),
                "difficulty": c.get("difficulty", "beginner"),
            }
            for c in concepts
        ],
    }
