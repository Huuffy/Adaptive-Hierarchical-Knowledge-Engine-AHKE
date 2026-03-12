"""
Curiosity Engine - Chat API Routes

Handles the main teaching conversation flow:
- Starting a new learning session  (triggers pipeline)
- Sending messages / answers       (evaluates via adaptive teaching engine)
- "I don't know" button            (triggers concept teaching)
- "I already know this" button     (skips subtree)
- Jump to node                     (3D graph click -> jump teaching to node)
- Session status polling            (pipeline progress)
- Chat history retrieval
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException

from app.api.dependencies import get_pipeline, get_teaching_engine, get_hierarchy_tree
from app.core.pipeline import PipelineOrchestrator
from app.models.schemas import (
    ChatMessage,
    ChatResponse,
    IDontKnowRequest,
    IKnowThisRequest,
    JumpToNodeRequest,
    MessageRole,
    PipelineStage,
    SessionStatus,
    StartSessionResponse,
    TopicRequest,
    UserAnswer,
)

logger = logging.getLogger(__name__)
router = APIRouter()

# In-memory session store
_sessions: dict[str, dict] = {}


@router.post("/start", response_model=StartSessionResponse)
async def start_session(request: TopicRequest):
    """Start a new learning session for a topic."""
    session_id = str(uuid.uuid4())
    topic = request.topic.strip()

    _sessions[session_id] = {
        "topic": topic,
        "stage": PipelineStage.SCRAPING,
        "messages": [],
        "current_concept": None,
        "current_node_id": None,
        "current_branch": [],
        "progress_pct": 0.0,
    }

    logger.info(f"Starting session {session_id} for topic: {topic}")

    pipeline = get_pipeline()
    asyncio.create_task(_run_pipeline(session_id, topic, pipeline))

    return StartSessionResponse(
        session_id=session_id,
        topic=topic,
        status=PipelineStage.SCRAPING,
        message=f"Learning session started for '{topic}'",
    )


async def _run_pipeline(session_id: str, topic: str, pipeline: PipelineOrchestrator):
    """Run the pipeline and start adaptive teaching when done."""
    try:
        state = await pipeline.run(session_id, topic)

        if state.stage == PipelineStage.READY:
            engine = get_teaching_engine()
            result = await engine.start_session(session_id, topic)

            session = _sessions.get(session_id, {})
            session["stage"] = PipelineStage.READY

            # Huuffy welcome + first question
            concepts_count = state.stats.get("concepts_extracted", 0) if state.stats else 0
            pages_count = state.stats.get("pages_scraped", 0) if state.stats else 0

            welcome = (
                f"Hi, I'm **Huuffy** -- your AI learning mentor.\n\n"
                f"I just analyzed **{pages_count} sources** and built a roadmap with "
                f"**{concepts_count} concepts** for **{topic}**.\n\n"
                f"I'll assess your knowledge on each concept -- if you know it, we skip ahead. "
                f"If not, I'll teach you everything you need to know.\n\n"
                f"Let's get started."
            )
            session.setdefault("messages", []).append(
                ChatMessage(role=MessageRole.ASSISTANT, content=welcome)
            )

            if result.get("question"):
                session["messages"].append(
                    ChatMessage(
                        role=MessageRole.ASSISTANT,
                        content=result["question"],
                    )
                )
                session["current_concept"] = result.get("concept")
                session["current_node_id"] = result.get("node_id")
                session["current_branch"] = result.get("current_branch", [])
            elif result.get("message"):
                session["messages"].append(
                    ChatMessage(
                        role=MessageRole.ASSISTANT,
                        content=result["message"],
                    )
                )

        elif state.stage == PipelineStage.FAILED:
            session = _sessions.get(session_id, {})
            session["stage"] = PipelineStage.FAILED
            session.setdefault("messages", []).append(
                ChatMessage(
                    role=MessageRole.ASSISTANT,
                    content=f"**Error:** {state.error or 'Pipeline failed. Please try again.'}",
                )
            )

    except Exception as e:
        logger.error(f"Pipeline background task failed: {e}", exc_info=True)
        session = _sessions.get(session_id, {})
        session["stage"] = PipelineStage.FAILED
        session.setdefault("messages", []).append(
            ChatMessage(
                role=MessageRole.ASSISTANT,
                content=f"**Error:** {e}",
            )
        )


@router.post("/message", response_model=ChatResponse)
async def send_message(request: UserAnswer):
    """User sends an answer. The adaptive engine evaluates and decides next step."""
    session = _sessions.get(request.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    user_msg = ChatMessage(role=MessageRole.USER, content=request.answer)
    session["messages"].append(user_msg)

    engine = get_teaching_engine()
    result = await engine.handle_answer(request.session_id, request.answer)

    response_messages = [user_msg]
    requires_answer = False

    if "error" in result:
        reply = ChatMessage(role=MessageRole.ASSISTANT, content=result["error"])
        session["messages"].append(reply)
        response_messages.append(reply)
    else:
        feedback = result.get("feedback", "")

        # Show feedback naturally -- no bolded labels like "Mastered!" or "Needs Work"
        if feedback:
            feedback_msg = ChatMessage(
                role=MessageRole.ASSISTANT,
                content=feedback,
            )
            session["messages"].append(feedback_msg)
            response_messages.append(feedback_msg)

        # Teaching content (for partial/unknown)
        teaching = result.get("teaching")
        if teaching:
            teach_msg = ChatMessage(
                role=MessageRole.ASSISTANT,
                content=teaching,
            )
            session["messages"].append(teach_msg)
            response_messages.append(teach_msg)

        # Next question or completion
        next_data = result.get("next", {})
        if next_data.get("is_complete"):
            done_msg = ChatMessage(
                role=MessageRole.ASSISTANT,
                content=next_data.get("message", "Session complete!"),
            )
            session["messages"].append(done_msg)
            response_messages.append(done_msg)
        elif next_data.get("question"):
            q_msg = ChatMessage(
                role=MessageRole.ASSISTANT,
                content=next_data["question"],
            )
            session["messages"].append(q_msg)
            response_messages.append(q_msg)
            session["current_concept"] = next_data.get("concept")
            session["current_node_id"] = next_data.get("node_id")
            session["current_branch"] = next_data.get("current_branch", [])
            requires_answer = True

    return ChatResponse(
        messages=response_messages,
        session_id=request.session_id,
        current_concept=session.get("current_concept"),
        current_node_id=session.get("current_node_id"),
        current_branch=session.get("current_branch", []),
        is_question=requires_answer,
        requires_answer=requires_answer,
    )


@router.post("/idk", response_model=ChatResponse)
async def i_dont_know(request: IDontKnowRequest):
    """User clicks 'I Don't Know' -- triggers full teaching mode."""
    session = _sessions.get(request.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    engine = get_teaching_engine()
    result = await engine.handle_idk(request.session_id)

    response_messages = []
    requires_answer = False

    if "error" in result:
        reply = ChatMessage(role=MessageRole.ASSISTANT, content=result["error"])
        session["messages"].append(reply)
        response_messages.append(reply)
    else:
        explanation = result.get("explanation", "")
        # No "Let me teach you: X" preamble -- just show the content naturally
        if explanation:
            teach_msg = ChatMessage(
                role=MessageRole.ASSISTANT,
                content=explanation,
            )
            session["messages"].append(teach_msg)
            response_messages.append(teach_msg)

        next_data = result.get("next", {})
        if next_data.get("is_complete"):
            done_msg = ChatMessage(
                role=MessageRole.ASSISTANT,
                content=next_data.get("message", "Session complete!"),
            )
            session["messages"].append(done_msg)
            response_messages.append(done_msg)
        elif next_data.get("question"):
            q_msg = ChatMessage(
                role=MessageRole.ASSISTANT,
                content=next_data["question"],
            )
            session["messages"].append(q_msg)
            response_messages.append(q_msg)
            session["current_concept"] = next_data.get("concept")
            session["current_node_id"] = next_data.get("node_id")
            session["current_branch"] = next_data.get("current_branch", [])
            requires_answer = True

    return ChatResponse(
        messages=response_messages,
        session_id=request.session_id,
        current_concept=session.get("current_concept"),
        current_node_id=session.get("current_node_id"),
        current_branch=session.get("current_branch", []),
        is_question=requires_answer,
        requires_answer=requires_answer,
    )


@router.post("/iknow", response_model=ChatResponse)
async def i_know_this(request: IKnowThisRequest):
    """User clicks 'I Already Know This' -- skips concept and its subtree."""
    session = _sessions.get(request.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    engine = get_teaching_engine()
    result = await engine.handle_i_know_this(request.session_id)

    response_messages = []
    requires_answer = False

    if "error" in result:
        reply = ChatMessage(role=MessageRole.ASSISTANT, content=result["error"])
        session["messages"].append(reply)
        response_messages.append(reply)
    else:
        # Combine skip feedback and next question into a natural flow
        feedback = result.get("feedback", "")
        next_data = result.get("next", {})

        if next_data.get("is_complete"):
            # Session done after skipping
            combined = feedback
            if next_data.get("message"):
                combined += "\n\n---\n\n" + next_data["message"]
            done_msg = ChatMessage(role=MessageRole.ASSISTANT, content=combined)
            session["messages"].append(done_msg)
            response_messages.append(done_msg)
        elif next_data.get("question"):
            # Combine skip message with next question so there's no dead message
            combined = feedback + "\n\n---\n\n" + next_data["question"]
            q_msg = ChatMessage(role=MessageRole.ASSISTANT, content=combined)
            session["messages"].append(q_msg)
            response_messages.append(q_msg)
            session["current_concept"] = next_data.get("concept")
            session["current_node_id"] = next_data.get("node_id")
            session["current_branch"] = next_data.get("current_branch", [])
            requires_answer = True
        else:
            # Just the skip feedback
            skip_msg = ChatMessage(role=MessageRole.ASSISTANT, content=feedback)
            session["messages"].append(skip_msg)
            response_messages.append(skip_msg)

    return ChatResponse(
        messages=response_messages,
        session_id=request.session_id,
        current_concept=session.get("current_concept"),
        current_node_id=session.get("current_node_id"),
        current_branch=session.get("current_branch", []),
        is_question=requires_answer,
        requires_answer=requires_answer,
    )


@router.post("/jump", response_model=ChatResponse)
async def jump_to_node(request: JumpToNodeRequest):
    """User clicks a node in the 3D graph to jump teaching to that concept."""
    session = _sessions.get(request.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    engine = get_teaching_engine()
    result = await engine.jump_to_node(request.session_id, request.node_id)

    response_messages = []
    requires_answer = False

    if "error" in result:
        reply = ChatMessage(role=MessageRole.ASSISTANT, content=result["error"])
        session["messages"].append(reply)
        response_messages.append(reply)
    elif result.get("question"):
        q_msg = ChatMessage(
            role=MessageRole.ASSISTANT,
            content=result["question"],
        )
        session["messages"].append(q_msg)
        response_messages.append(q_msg)
        session["current_concept"] = result.get("concept")
        session["current_node_id"] = result.get("node_id")
        session["current_branch"] = result.get("current_branch", [])
        requires_answer = True

    return ChatResponse(
        messages=response_messages,
        session_id=request.session_id,
        current_concept=session.get("current_concept"),
        current_node_id=session.get("current_node_id"),
        current_branch=session.get("current_branch", []),
        is_question=requires_answer,
        requires_answer=requires_answer,
    )


@router.get("/status/{session_id}", response_model=SessionStatus)
async def get_status(session_id: str):
    """Poll the current pipeline/session status."""
    pipeline_state = PipelineOrchestrator.get_state(session_id)
    if pipeline_state:
        if pipeline_state.stage == PipelineStage.READY:
            session = _sessions.get(session_id)
            if not session or not session.get("messages"):
                return SessionStatus(
                    session_id=session_id,
                    topic=pipeline_state.topic,
                    stage=PipelineStage.PLANNING,
                    progress_pct=99.0,
                    message="Preparing your first lesson... (almost there)",
                )

        return SessionStatus(
            session_id=session_id,
            topic=pipeline_state.topic,
            stage=pipeline_state.stage,
            progress_pct=pipeline_state.progress_pct,
            message=pipeline_state.message,
            stats=pipeline_state.stats,
        )

    session = _sessions.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    return SessionStatus(
        session_id=session_id,
        topic=session["topic"],
        stage=session.get("stage", PipelineStage.READY),
        progress_pct=session.get("progress_pct", 100.0),
        message=f"Stage: {session.get('stage', PipelineStage.READY).value}",
    )


@router.get("/history/{session_id}")
async def get_history(session_id: str):
    """Get full chat history for a session."""
    session = _sessions.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    return {"session_id": session_id, "messages": session["messages"]}


@router.get("/current/{session_id}")
async def get_current(session_id: str):
    """Get current teaching state (node, branch, phase)."""
    engine = get_teaching_engine()
    state = engine.get_current_state(session_id)
    if "error" in state:
        raise HTTPException(status_code=404, detail=state["error"])
    return state
