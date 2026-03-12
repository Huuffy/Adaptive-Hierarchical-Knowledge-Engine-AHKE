"""
Curiosity Engine - Adaptive Teaching Engine

Tree-based adaptive teaching:
- DFS traversal with subtree pruning for known concepts
- Assessment before teaching (probe -> evaluate -> teach if needed)
- Dynamic node expansion for deeper exploration
- Review queue for partial/unknown concepts
- Rich markdown content with natural conversational tone
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from app.core.llm_client import LLMClient
from app.core.graph_builder import HierarchyTree

logger = logging.getLogger(__name__)

# -- Prompt Templates --------------------------------------------------------

ASSESS_SYSTEM = """You are a knowledgeable technical mentor.
Ask a clear, thought-provoking question to gauge understanding.
Be direct and professional. No emojis."""

ASSESS_PROMPT = """Ask a clear question to assess understanding of this concept.

Concept: {concept_name}
Definition: {concept_definition}
Branch context: {breadcrumb}
Topic: {topic}
Difficulty level: {difficulty_level}
Question number in session: {question_number}

{difficulty_guidance}

Write ONLY the question (2-4 sentences max). The question should be answerable
in a detailed paragraph."""

# Difficulty-specific guidance injected into ASSESS_PROMPT
DIFFICULTY_GUIDANCE = {
    1: (
        "This is a BEGINNER concept. Ask a simple, foundational question.\n"
        "Use formats like: 'What is X?', 'Can you define X in simple terms?', "
        "'What is the purpose of X?', 'Why is X important?'\n"
        "Do NOT ask scenario-based or complex questions. Keep it straightforward."
    ),
    2: (
        "This is an INTERMEDIATE concept. Ask a question that tests understanding of how it works.\n"
        "Use formats like: 'How does X work?', 'Explain the process of X', "
        "'What are the key differences between X and Y?', 'Walk me through how X is used.'\n"
        "Moderate complexity -- more than a definition but not a full scenario."
    ),
    3: (
        "This is an ADVANCED concept. Ask a deeper, scenario-based or analytical question.\n"
        "Use formats like: 'Given this scenario, how would you apply X?', "
        "'Compare and contrast X with Y in terms of trade-offs', "
        "'What would happen if X fails in production?'\n"
        "Test practical application and critical thinking."
    ),
}

TEACH_SYSTEM = """You are a senior engineer and mentor teaching someone a technical concept.
Your explanations should be clear, thorough, and build real understanding.
Use markdown formatting with headers, bold, code blocks, and bullet points.
Be thorough and precise. No emojis."""

TEACH_PROMPT = """The learner does not understand this concept. Teach it thoroughly.

Concept: {concept_name}
Definition: {concept_definition}
Broader topic: {topic}
Branch context: {breadcrumb}
{gaps_section}

Write a comprehensive explanation using markdown (500-800 words):

## Explanation
Clear, detailed explanation covering how it works, why it matters, and when to use it.

## Code Example
If applicable, provide a practical code example in a relevant language using ```language blocks.

## Common Follow-up Questions
List 3-4 deeper questions someone might ask about this topic.

## Key Points to Understand
Bullet list of what differentiates a strong understanding from a surface-level one.

## Common Mistakes to Avoid
Pitfalls people commonly fall into when working with this concept.

Use markdown headers (##), bold, code blocks, and bullet points."""

TEACH_PARTIAL_PROMPT = """The learner has partial understanding of this concept. Fill in the gaps.

Concept: {concept_name}
Definition: {concept_definition}
Topic: {topic}
What they understood: {known_aspects}
What they missed: {unknown_aspects}

Write a focused explanation targeting ONLY the gaps (300-500 words). Structure it as:

## Filling the Gaps
Address specifically what they missed and why it matters.

## Code Example
If relevant, show a code example that illustrates the missed aspects.

## How to Think About This
A concise framework for how to approach this concept correctly.

Use markdown formatting. Be direct and practical."""

REVIEW_SYSTEM = """You are a senior engineer and mentor.
The learner previously struggled with this concept. Help them understand it better.
Be encouraging but direct. No emojis."""

REVIEW_PROMPT = """The learner previously struggled with this concept.
Help them build a stronger understanding.

Concept: {concept_name}
Definition: {concept_definition}
Topic: {topic}
Previous score: {score}

Write a fresh, focused coaching session (200-400 words):
- Use a different angle or analogy than a typical first explanation
- Give a concise code example if applicable
- Provide a clear "elevator pitch" answer they can memorize
- End with a quick verification question

Use markdown formatting."""

EVAL_SYSTEM = """You are a knowledgeable technical mentor evaluating a learner's answer.
Be fair and constructive. Evaluate based on conceptual accuracy and depth. No emojis."""

EVAL_PROMPT = """Evaluate this answer about the concept "{concept_name}".

Concept definition: {concept_definition}
Question asked: {question}
Answer given: {answer}

Assess the understanding shown. What was explained well? What was missing or inaccurate?

Respond ONLY with valid JSON:
{{
  "mastery": "mastered|partial|unknown",
  "feedback": "2-3 sentence constructive feedback. What they got right, what was missing, and what a thorough answer would include.",
  "score": 0.0,
  "known_aspects": ["things they clearly understand"],
  "unknown_aspects": ["things they missed or got wrong"]
}}

Mastery levels:
- "mastered" (score >= 0.7): Answer demonstrates solid understanding
- "partial" (score 0.3-0.7): Shows some understanding but has significant gaps
- "unknown" (score < 0.3): Does not understand or gave an irrelevant answer

Score must be a float between 0.0 and 1.0."""

SUMMARY_SYSTEM = """You are a learning mentor summarizing a study session.
Be encouraging and specific about strengths and areas to improve. No emojis."""

SUMMARY_PROMPT = """Generate a brief learning session summary.

Topic: {topic}
Concepts mastered: {mastered}
Concepts partial: {partial}
Concepts unknown: {unknown}
Concepts skipped (already knew): {skipped}
Total concepts: {total}

Write a brief, actionable summary (3-5 sentences) using markdown.
Mention specific strengths and suggest areas for further study."""

EXPAND_SYSTEM = """You are a curriculum designer. Generate sub-concepts for a topic
that are important for building deep understanding.
Respond with ONLY valid JSON."""

EXPAND_PROMPT = """The learner needs to go deeper on this concept.

Concept: {concept_name}
Definition: {concept_definition}
Topic: {topic}

Generate 3-5 important sub-concepts worth exploring further.
Each should be specific and testable.

Respond with ONLY valid JSON:
{{
  "children": [
    {{
      "name": "sub-concept name",
      "definition": "1-2 sentence definition",
      "difficulty": 2,
      "concept_type": "THEORY"
    }}
  ]
}}

difficulty: 1=beginner, 2=intermediate, 3=advanced
concept_type: THEORY|TOOL|PRACTICE|PRINCIPLE|EXAMPLE"""


@dataclass
class AdaptiveState:
    """Tracks the adaptive teaching session state."""
    session_id: str
    topic: str
    current_node_id: str | None = None
    current_question: str = ""
    phase: str = "exploring"  # exploring | teaching | review | complete
    visit_stack: list[str] = field(default_factory=list)
    visited: set[str] = field(default_factory=set)
    review_queue: list[str] = field(default_factory=list)
    current_branch: list[str] = field(default_factory=list)
    questions_asked: int = 0
    concepts_taught: int = 0
    is_complete: bool = False


class AdaptiveTeachingEngine:
    """
    Adaptive teaching engine that traverses the hierarchy tree,
    assessing before teaching and adapting based on user responses.
    """

    _sessions: dict[str, AdaptiveState] = {}

    def __init__(self, llm_client: LLMClient, hierarchy_tree: HierarchyTree):
        self.llm = llm_client
        self.tree = hierarchy_tree

    async def start_session(self, session_id: str, topic: str) -> dict:
        """Initialize a teaching session after the pipeline finishes."""
        root = self.tree.get_root(session_id)
        if not root:
            return {
                "message": "No concepts found to teach. The pipeline may have failed.",
                "is_complete": True,
                "requires_answer": False,
            }

        # Build initial visit stack: root's children (sorted by difficulty)
        children_ids = list(root.children_ids)

        state = AdaptiveState(
            session_id=session_id,
            topic=topic,
            visit_stack=children_ids,
            visited={root.id},
        )
        self._sessions[session_id] = state

        if not children_ids:
            return {
                "message": "No concepts found to teach.",
                "is_complete": True,
                "requires_answer": False,
            }

        # Generate first assessment
        result = await self._decide_next_step(state)
        progress = self.tree.compute_progress(session_id)
        result["progress"] = progress
        result["teaching_plan"] = await self.tree.get_teaching_order(session_id)
        return result

    async def handle_answer(self, session_id: str, answer: str) -> dict:
        """Evaluate user's answer and adapt the teaching path."""
        state = self._sessions.get(session_id)
        if not state:
            return {"error": "Session not found. Please start a new session."}

        node = self.tree.get_node(session_id, state.current_node_id) if state.current_node_id else None
        if not node:
            return await self._decide_next_step(state)

        # Evaluate the answer
        try:
            prompt = EVAL_PROMPT.format(
                concept_name=node.name,
                concept_definition=node.definition,
                question=state.current_question,
                answer=answer,
            )
            eval_result = await self.llm.generate_json(
                prompt=prompt, system=EVAL_SYSTEM, temperature=0.3
            )
            mastery = eval_result.get("mastery", "unknown")
            feedback = eval_result.get("feedback", "Thank you for your answer.")
            score = float(eval_result.get("score", 0.0))
            known = eval_result.get("known_aspects", [])
            unknown_aspects = eval_result.get("unknown_aspects", [])

            # Clamp mastery to valid values
            if mastery not in ("mastered", "partial", "unknown"):
                mastery = "partial" if score >= 0.3 else "unknown"

        except Exception as e:
            logger.warning(f"Eval LLM failed: {e}")
            mastery = "partial"
            feedback = "I had trouble evaluating your answer, but let's keep going."
            score = 0.5
            known = []
            unknown_aspects = []

        # Update mastery in tree
        await self.tree.update_mastery(session_id, node.id, mastery, score)
        state.visited.add(node.id)

        response: dict = {
            "mastery": mastery,
            "feedback": feedback,
            "score": score,
            "concept": node.name,
            "node_id": node.id,
        }

        if mastery == "mastered":
            # User knows it -- skip subtree, move on
            self.tree.mark_subtree_skipped(session_id, node.id)
            next_step = await self._decide_next_step(state)
            response["next"] = next_step

        elif mastery == "partial":
            # Teach the gaps, then explore children
            state.concepts_taught += 1
            self._push_children(state, node.id)
            if node.id not in state.review_queue:
                state.review_queue.append(node.id)

            # Generate targeted teaching
            try:
                teach_prompt = TEACH_PARTIAL_PROMPT.format(
                    concept_name=node.name,
                    concept_definition=node.definition,
                    topic=state.topic,
                    known_aspects=", ".join(known) if known else "some basics",
                    unknown_aspects=", ".join(unknown_aspects) if unknown_aspects else "deeper understanding",
                )
                teaching = await self.llm.generate(
                    prompt=teach_prompt, system=TEACH_SYSTEM, temperature=0.7
                )
                response["teaching"] = teaching
            except Exception as e:
                logger.warning(f"Teach LLM failed: {e}")
                response["teaching"] = f"**{node.name}**: {node.definition}"

            next_step = await self._decide_next_step(state)
            response["next"] = next_step

        else:  # unknown
            # Teach fully, explore children, dynamically expand if leaf
            state.concepts_taught += 1
            if node.id not in state.review_queue:
                state.review_queue.append(node.id)

            # Dynamic expansion: if leaf node, generate sub-concepts
            children = self.tree.get_children(session_id, node.id)
            if not children:
                await self._expand_node(session_id, node.id)

            self._push_children(state, node.id)

            try:
                breadcrumb = " > ".join(self.tree.get_path_to_root(session_id, node.id))
                teach_prompt = TEACH_PROMPT.format(
                    concept_name=node.name,
                    concept_definition=node.definition,
                    topic=state.topic,
                    breadcrumb=breadcrumb,
                    gaps_section="The learner has no prior knowledge of this concept.",
                )
                teaching = await self.llm.generate(
                    prompt=teach_prompt, system=TEACH_SYSTEM, temperature=0.7
                )
                response["teaching"] = teaching
            except Exception as e:
                logger.warning(f"Teach LLM failed: {e}")
                response["teaching"] = f"**{node.name}**: {node.definition}"

            next_step = await self._decide_next_step(state)
            response["next"] = next_step

        response["progress"] = self.tree.compute_progress(session_id)
        response["current_branch"] = state.current_branch
        return response

    async def handle_idk(self, session_id: str) -> dict:
        """Handle 'I don't know' -- teach the concept fully then move on."""
        state = self._sessions.get(session_id)
        if not state:
            return {"error": "Session not found."}

        node = self.tree.get_node(session_id, state.current_node_id) if state.current_node_id else None
        if not node:
            return await self._decide_next_step(state)

        # Mark as unknown
        await self.tree.update_mastery(session_id, node.id, "unknown", 0.0)
        state.visited.add(node.id)
        state.concepts_taught += 1

        if node.id not in state.review_queue:
            state.review_queue.append(node.id)

        # Dynamic expansion: if leaf node, generate sub-concepts
        children = self.tree.get_children(session_id, node.id)
        if not children:
            await self._expand_node(session_id, node.id)

        # Push children for exploration
        self._push_children(state, node.id)

        # Generate full teaching
        try:
            breadcrumb = " > ".join(self.tree.get_path_to_root(session_id, node.id))
            teach_prompt = TEACH_PROMPT.format(
                concept_name=node.name,
                concept_definition=node.definition,
                topic=state.topic,
                breadcrumb=breadcrumb,
                gaps_section="The learner said they don't know this concept at all.",
            )
            explanation = await self.llm.generate(
                prompt=teach_prompt, system=TEACH_SYSTEM, temperature=0.7
            )
        except Exception as e:
            logger.warning(f"Teach LLM failed: {e}")
            explanation = f"**{node.name}**: {node.definition}"

        response: dict = {
            "mastery": "unknown",
            "explanation": explanation,
            "concept": node.name,
            "node_id": node.id,
        }

        next_step = await self._decide_next_step(state)
        response["next"] = next_step
        response["progress"] = self.tree.compute_progress(session_id)
        response["current_branch"] = state.current_branch
        return response

    async def handle_i_know_this(self, session_id: str) -> dict:
        """Handle 'I Already Know This' -- skip entire subtree."""
        state = self._sessions.get(session_id)
        if not state:
            return {"error": "Session not found."}

        node = self.tree.get_node(session_id, state.current_node_id) if state.current_node_id else None
        if not node:
            return await self._decide_next_step(state)

        # Mark node + subtree as skipped
        await self.tree.update_mastery(session_id, node.id, "skipped", 1.0)
        self.tree.mark_subtree_skipped(session_id, node.id)
        state.visited.add(node.id)

        response: dict = {
            "mastery": "skipped",
            "feedback": f"Got it, skipping **{node.name}** and its sub-concepts.",
            "concept": node.name,
            "node_id": node.id,
        }

        next_step = await self._decide_next_step(state)
        response["next"] = next_step
        response["progress"] = self.tree.compute_progress(session_id)
        response["current_branch"] = state.current_branch
        return response

    async def jump_to_node(self, session_id: str, node_id: str) -> dict:
        """Jump to a specific node in the tree and generate an assessment for it."""
        state = self._sessions.get(session_id)
        if not state:
            return {"error": "Session not found."}

        node = self.tree.get_node(session_id, node_id)
        if not node:
            return {"error": f"Node '{node_id}' not found."}

        # Set up state to assess this node
        state.current_node_id = node_id
        state.current_branch = self.tree.get_path_to_root(session_id, node_id)
        state.phase = "exploring"

        # Generate assessment question scaled to difficulty
        difficulty = getattr(node, "difficulty", 1) or 1
        difficulty = max(1, min(3, difficulty))
        guidance = DIFFICULTY_GUIDANCE.get(difficulty, DIFFICULTY_GUIDANCE[1])

        try:
            breadcrumb = " > ".join(state.current_branch)
            assess_prompt = ASSESS_PROMPT.format(
                concept_name=node.name,
                concept_definition=node.definition,
                breadcrumb=breadcrumb,
                topic=state.topic,
                difficulty_level=["", "Beginner", "Intermediate", "Advanced"][difficulty],
                question_number=state.questions_asked + 1,
                difficulty_guidance=guidance,
            )
            question = await self.llm.generate(
                prompt=assess_prompt, system=ASSESS_SYSTEM, temperature=0.7
            )
        except Exception as e:
            logger.warning(f"Assessment generation failed: {e}")
            question = f"Can you explain what **{node.name}** means and why it matters in practice?"

        state.current_question = question
        state.questions_asked += 1

        return {
            "is_complete": False,
            "question": f"## {node.name}\n\n{question}",
            "concept": node.name,
            "node_id": node_id,
            "current_branch": state.current_branch,
            "phase": state.phase,
            "requires_answer": True,
            "progress": self.tree.compute_progress(session_id),
        }

    async def _expand_node(self, session_id: str, node_id: str):
        """Dynamically generate sub-concepts for a leaf node the user got wrong."""
        node = self.tree.get_node(session_id, node_id)
        if not node:
            return

        state = self._sessions.get(session_id)
        topic = state.topic if state else ""

        try:
            prompt = EXPAND_PROMPT.format(
                concept_name=node.name,
                concept_definition=node.definition,
                topic=topic,
            )
            result = await self.llm.generate_json(
                prompt=prompt, system=EXPAND_SYSTEM, temperature=0.3
            )
            children_data = result.get("children", [])
            if children_data:
                self.tree.add_children(session_id, node_id, children_data)
                logger.info(f"Expanded node '{node.name}' with {len(children_data)} sub-concepts")
        except Exception as e:
            logger.warning(f"Node expansion failed for '{node.name}': {e}")

    async def _decide_next_step(self, state: AdaptiveState) -> dict:
        """Core algorithm: pick the next concept to assess/teach."""
        session_id = state.session_id

        # Check review queue when main stack is empty
        if not state.visit_stack and state.review_queue:
            state.phase = "review"
            # Cap review queue at 10
            state.review_queue = state.review_queue[:10]
            node_id = state.review_queue.pop(0)
            node = self.tree.get_node(session_id, node_id)
            if not node or node.mastery in ("mastered", "skipped"):
                return await self._decide_next_step(state)

            state.current_node_id = node_id
            state.current_branch = self.tree.get_path_to_root(session_id, node_id)

            try:
                review_prompt = REVIEW_PROMPT.format(
                    concept_name=node.name,
                    concept_definition=node.definition,
                    topic=state.topic,
                    score=node.last_score,
                )
                question = await self.llm.generate(
                    prompt=review_prompt, system=REVIEW_SYSTEM, temperature=0.7
                )
            except Exception as e:
                logger.warning(f"Review generation failed: {e}")
                question = f"Let's revisit **{node.name}**. Can you explain it in your own words?"

            state.current_question = question
            state.questions_asked += 1

            breadcrumb = " > ".join(state.current_branch)
            return {
                "is_complete": False,
                "question": f"### Review: {node.name}\n\n{question}",
                "concept": node.name,
                "node_id": node_id,
                "current_branch": state.current_branch,
                "phase": "review",
                "requires_answer": True,
                "progress_msg": f"Reviewing: {node.name} ({breadcrumb})",
            }

        # Both empty -- session complete
        if not state.visit_stack and not state.review_queue:
            state.phase = "complete"
            state.is_complete = True

            progress = self.tree.compute_progress(session_id)
            try:
                summary_prompt = SUMMARY_PROMPT.format(
                    topic=state.topic,
                    mastered=progress["mastered"],
                    partial=progress["partial"],
                    unknown=progress["unknown"],
                    skipped=progress["skipped"],
                    total=progress["total"],
                )
                summary = await self.llm.generate(
                    prompt=summary_prompt, system=SUMMARY_SYSTEM, temperature=0.7
                )
            except Exception:
                summary = ""

            return {
                "is_complete": True,
                "message": (
                    f"## Session Complete\n\n"
                    f"**{state.topic}** -- here's how you did:\n\n"
                    f"- Mastered: **{progress['mastered']}** concepts\n"
                    f"- Partial: **{progress['partial']}** concepts\n"
                    f"- Needs work: **{progress['unknown']}** concepts\n"
                    f"- Skipped (already knew): **{progress['skipped']}** concepts\n"
                    f"- Total: **{progress['total']}** concepts\n\n"
                    f"{summary}"
                ),
                "requires_answer": False,
                "progress": progress,
            }

        # Pop next from stack
        node_id = state.visit_stack.pop(0)
        node = self.tree.get_node(session_id, node_id)

        if not node or node.id in state.visited or node.mastery in ("mastered", "skipped"):
            # Skip already visited or mastered nodes
            return await self._decide_next_step(state)

        state.current_node_id = node_id
        state.current_branch = self.tree.get_path_to_root(session_id, node_id)
        state.phase = "exploring"

        # Generate assessment question scaled to difficulty level
        difficulty = getattr(node, "difficulty", 1) or 1
        difficulty = max(1, min(3, difficulty))
        guidance = DIFFICULTY_GUIDANCE.get(difficulty, DIFFICULTY_GUIDANCE[1])

        try:
            breadcrumb = " > ".join(state.current_branch)
            assess_prompt = ASSESS_PROMPT.format(
                concept_name=node.name,
                concept_definition=node.definition,
                breadcrumb=breadcrumb,
                topic=state.topic,
                difficulty_level=["", "Beginner", "Intermediate", "Advanced"][difficulty],
                question_number=state.questions_asked + 1,
                difficulty_guidance=guidance,
            )
            question = await self.llm.generate(
                prompt=assess_prompt, system=ASSESS_SYSTEM, temperature=0.7
            )
        except Exception as e:
            logger.warning(f"Assessment generation failed: {e}")
            if difficulty == 1:
                question = f"What is **{node.name}**? Can you define it in simple terms?"
            elif difficulty == 2:
                question = f"How does **{node.name}** work? Explain the key mechanism."
            else:
                question = f"Can you explain what **{node.name}** means and why it matters in practice?"

        state.current_question = question
        state.questions_asked += 1

        breadcrumb = " > ".join(state.current_branch)
        return {
            "is_complete": False,
            "question": f"## {node.name}\n\n{question}",
            "concept": node.name,
            "node_id": node_id,
            "current_branch": state.current_branch,
            "phase": state.phase,
            "requires_answer": True,
            "progress_msg": f"Assessing: {node.name} ({breadcrumb})",
        }

    def _push_children(self, state: AdaptiveState, node_id: str):
        """Push children to the front of the visit stack (DFS order)."""
        node = self.tree.get_node(state.session_id, node_id)
        if not node:
            return
        children = [
            cid for cid in node.children_ids
            if cid not in state.visited
        ]
        # Insert at front for depth-first
        state.visit_stack = children + state.visit_stack

    def get_progress(self, session_id: str) -> dict:
        """Get current teaching progress."""
        state = self._sessions.get(session_id)
        if not state:
            return {"error": "Session not found"}

        progress = self.tree.compute_progress(session_id)
        return {
            "session_id": session_id,
            "topic": state.topic,
            "current_node_id": state.current_node_id,
            "current_branch": state.current_branch,
            "phase": state.phase,
            "questions_asked": state.questions_asked,
            "concepts_taught": state.concepts_taught,
            "is_complete": state.is_complete,
            **progress,
        }

    def get_current_state(self, session_id: str) -> dict:
        """Get current node and branch info."""
        state = self._sessions.get(session_id)
        if not state:
            return {"error": "Session not found"}
        return {
            "node_id": state.current_node_id,
            "current_branch": state.current_branch,
            "phase": state.phase,
            "is_complete": state.is_complete,
        }
