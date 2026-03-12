"""
Curiosity Engine - Pydantic Schemas

Request/response models for the API layer.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ── Enums ─────────────────────────────────────────────────────────

class DifficultyLevel(int, Enum):
    BEGINNER = 1
    INTERMEDIATE = 2
    ADVANCED = 3


class ConceptType(str, Enum):
    THEORY = "THEORY"
    TOOL = "TOOL"
    PRACTICE = "PRACTICE"
    PRINCIPLE = "PRINCIPLE"
    EXAMPLE = "EXAMPLE"


class RelationType(str, Enum):
    REQUIRES = "REQUIRES"
    PART_OF = "PART_OF"
    RELATED_TO = "RELATED_TO"
    EXAMPLE_OF = "EXAMPLE_OF"
    IMPLEMENTS = "IMPLEMENTS"
    ALTERNATIVE_TO = "ALTERNATIVE_TO"


class MasteryLevel(str, Enum):
    NOT_COVERED = "not_covered"
    UNKNOWN = "unknown"
    PARTIAL = "partial"
    MASTERED = "mastered"
    SKIPPED = "skipped"


class PipelineStage(str, Enum):
    SCRAPING = "scraping"
    PREPROCESSING = "preprocessing"
    CHUNKING = "chunking"
    EXTRACTING = "extracting"
    CONSOLIDATING = "consolidating"
    BUILDING_GRAPH = "building_graph"
    PLANNING = "planning"
    READY = "ready"
    FAILED = "failed"


class MessageRole(str, Enum):
    USER = "user"
    SYSTEM = "system"
    ASSISTANT = "assistant"


# ── Chat & Session ───────────────────────────────────────────────

class TopicRequest(BaseModel):
    """User's initial topic request."""
    topic: str = Field(..., min_length=2, max_length=200, description="Topic to learn, e.g. 'DevOps'")


class ChatMessage(BaseModel):
    """A single chat message."""
    id: Optional[str] = None
    role: MessageRole
    content: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    metadata: Optional[dict] = None


class UserAnswer(BaseModel):
    """User's answer to a question (50+ chars enforced)."""
    session_id: str
    answer: str = Field(..., min_length=50, description="User must write at least 50 characters")


class IDontKnowRequest(BaseModel):
    """User clicks 'I Don't Know'."""
    session_id: str


class IKnowThisRequest(BaseModel):
    """User clicks 'I Already Know This'."""
    session_id: str


class JumpToNodeRequest(BaseModel):
    """User clicks on a node in the 3D graph to jump to it."""
    session_id: str
    node_id: str


class SessionStatus(BaseModel):
    """Current session/pipeline status."""
    session_id: str
    topic: str
    stage: PipelineStage
    progress_pct: float = 0.0
    message: str = ""
    stats: Optional[dict] = None


# ── Knowledge Graph ──────────────────────────────────────────────

class ExtractedConcept(BaseModel):
    """A concept extracted by the LLM from a text chunk."""
    name: str
    definition: str
    difficulty: DifficultyLevel = DifficultyLevel.BEGINNER
    type: ConceptType = ConceptType.THEORY


class ExtractedRelationship(BaseModel):
    """A relationship between two concepts extracted by the LLM."""
    source: str
    target: str
    relation: RelationType


class ExtractionResult(BaseModel):
    """LLM extraction output for a single chunk."""
    concepts: list[ExtractedConcept] = []
    relationships: list[ExtractedRelationship] = []


class KnowledgeNode(BaseModel):
    """A node in the knowledge graph (for frontend visualization)."""
    id: str
    name: str
    definition: str
    difficulty: int
    type: ConceptType
    depth_level: int = 0
    mastery: MasteryLevel = MasteryLevel.NOT_COVERED


class KnowledgeEdge(BaseModel):
    """An edge in the knowledge graph (for frontend visualization)."""
    source: str
    target: str
    relation: RelationType


class KnowledgeGraphData(BaseModel):
    """Full graph data for 3D visualization."""
    nodes: list[KnowledgeNode] = []
    edges: list[KnowledgeEdge] = []


# ── Hierarchy ────────────────────────────────────────────────────

class HierarchyNodeResponse(BaseModel):
    """A node in the hierarchy tree for frontend rendering."""
    id: str
    name: str
    definition: str
    difficulty: int
    concept_type: str
    depth: int
    mastery: MasteryLevel
    parent_id: Optional[str] = None
    children_ids: list[str] = []
    times_assessed: int = 0
    last_score: float = 0.0


class HierarchyTreeResponse(BaseModel):
    """Nested tree for frontend rendering."""
    node: HierarchyNodeResponse
    children: list["HierarchyTreeResponse"] = []


class ProgressResponse(BaseModel):
    """Detailed progress stats for a session."""
    total: int = 0
    mastered: int = 0
    partial: int = 0
    unknown: int = 0
    skipped: int = 0
    not_covered: int = 0
    pct_complete: float = 0.0
    current_node_id: Optional[str] = None
    current_branch: list[str] = []


# ── Teaching ─────────────────────────────────────────────────────

class AnswerEvaluation(BaseModel):
    """LLM evaluation of a user's answer."""
    score: float = Field(..., ge=0, le=1.0, description="Understanding score 0-1")
    known_aspects: list[str] = []
    unknown_aspects: list[str] = []
    feedback: str = ""


class TeachingPlanNode(BaseModel):
    """A single node in the ordered teaching plan."""
    concept_id: str
    concept_name: str
    depth_level: int
    mastery: MasteryLevel = MasteryLevel.NOT_COVERED
    children: list[str] = []


class TeachingPlan(BaseModel):
    """Ordered teaching plan generated from the knowledge graph."""
    topic: str
    total_concepts: int
    covered_concepts: int = 0
    plan: list[TeachingPlanNode] = []


# ── API Responses ────────────────────────────────────────────────

class ChatResponse(BaseModel):
    """Response to a chat message."""
    messages: list[ChatMessage]
    session_id: str
    current_concept: Optional[str] = None
    current_node_id: Optional[str] = None
    current_branch: list[str] = []
    is_question: bool = False
    requires_answer: bool = False


class StartSessionResponse(BaseModel):
    """Response when starting a new learning session."""
    session_id: str
    topic: str
    status: PipelineStage
    message: str
