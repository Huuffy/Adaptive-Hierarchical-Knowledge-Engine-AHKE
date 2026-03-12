"""
Curiosity Engine - Hierarchy Tree Builder

Builds a rooted tree of concepts per session. Replaces the flat BFS graph
with a proper parent-child hierarchy for adaptive traversal.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from app.core.entity_extractor import ExtractionOutput

logger = logging.getLogger(__name__)


DIFFICULTY_MAP = {
    "beginner": 1, "intermediate": 2, "advanced": 3,
    "1": 1, "2": 2, "3": 3,
}


def _normalize_difficulty(raw) -> int:
    if isinstance(raw, int) and 1 <= raw <= 3:
        return raw
    return DIFFICULTY_MAP.get(str(raw).lower().strip(), 1)


@dataclass
class HierarchyNode:
    """A concept node in the hierarchy tree."""
    id: str
    name: str
    definition: str = ""
    difficulty: int = 1
    concept_type: str = "THEORY"
    depth: int = 0
    mastery: str = "not_covered"
    is_root: bool = False
    parent_id: str | None = None
    children_ids: list[str] = field(default_factory=list)
    prerequisite_ids: list[str] = field(default_factory=list)
    times_assessed: int = 0
    last_score: float = 0.0


class HierarchyTree:
    """
    Rooted tree of concepts per session.
    Stores tree structure + cross-branch prerequisite edges.
    """

    def __init__(self):
        self._trees: dict[str, dict[str, HierarchyNode]] = {}
        self._root_ids: dict[str, str] = {}

    def _ensure_session(self, session_id: str):
        if session_id not in self._trees:
            self._trees[session_id] = {}

    def get_root(self, session_id: str) -> HierarchyNode | None:
        rid = self._root_ids.get(session_id)
        if rid:
            return self._trees.get(session_id, {}).get(rid)
        return None

    def get_node(self, session_id: str, node_id: str) -> HierarchyNode | None:
        return self._trees.get(session_id, {}).get(node_id)

    def get_children(self, session_id: str, node_id: str) -> list[HierarchyNode]:
        nodes = self._trees.get(session_id, {})
        node = nodes.get(node_id)
        if not node:
            return []
        return [nodes[cid] for cid in node.children_ids if cid in nodes]

    def get_subtree(self, session_id: str, node_id: str) -> list[HierarchyNode]:
        """Get all descendants of a node (DFS)."""
        nodes = self._trees.get(session_id, {})
        result = []
        stack = [node_id]
        while stack:
            nid = stack.pop()
            node = nodes.get(nid)
            if node:
                result.append(node)
                stack.extend(reversed(node.children_ids))
        return result

    def get_path_to_root(self, session_id: str, node_id: str) -> list[str]:
        """Return list of node names from root to the given node."""
        nodes = self._trees.get(session_id, {})
        path = []
        current = nodes.get(node_id)
        while current:
            path.append(current.name)
            if current.parent_id:
                current = nodes.get(current.parent_id)
            else:
                break
        path.reverse()
        return path

    async def build_from_extraction(
        self, topic: str, extraction: ExtractionOutput, session_id: str
    ) -> dict:
        """Build the hierarchy tree from extraction results."""
        self._ensure_session(session_id)
        nodes = self._trees[session_id]

        # 1. Create root node
        root_id = topic.lower().strip()
        nodes[root_id] = HierarchyNode(
            id=root_id,
            name=topic,
            definition=f"The main topic: {topic}",
            difficulty=1,
            concept_type="THEORY",
            depth=0,
            is_root=True,
        )
        self._root_ids[session_id] = root_id

        # 2. Create concept nodes
        for concept in extraction.concepts:
            if not concept.name.strip():
                continue
            cid = concept.name.lower().strip()
            if cid == root_id:
                continue
            if cid not in nodes:
                nodes[cid] = HierarchyNode(
                    id=cid,
                    name=concept.name.strip(),
                    definition=concept.definition,
                    difficulty=_normalize_difficulty(concept.difficulty),
                    concept_type=concept.concept_type,
                    depth=-1,
                    mastery="not_covered",
                )
            else:
                if len(concept.definition) > len(nodes[cid].definition):
                    nodes[cid].definition = concept.definition

        # 3. Wire parent-child from extraction parent field
        for concept in extraction.concepts:
            cid = concept.name.lower().strip()
            if cid == root_id or cid not in nodes:
                continue
            parent_name = getattr(concept, "parent", None)
            if parent_name:
                pid = parent_name.lower().strip()
                if pid in nodes and pid != cid:
                    if nodes[cid].parent_id is None:
                        nodes[cid].parent_id = pid
                        if cid not in nodes[pid].children_ids:
                            nodes[pid].children_ids.append(cid)

        # 4. Wire parent-child from relationships (PART_OF, EXAMPLE_OF, IMPLEMENTS)
        parent_relations = {"PART_OF", "EXAMPLE_OF", "IMPLEMENTS"}
        for rel in extraction.relationships:
            src = rel.source.lower().strip()
            tgt = rel.target.lower().strip()
            if not src or not tgt or src not in nodes or tgt not in nodes:
                continue
            if rel.relation in parent_relations:
                child_id, parent_id_r = src, tgt
                if nodes[child_id].parent_id is None and child_id != root_id:
                    nodes[child_id].parent_id = parent_id_r
                    if child_id not in nodes[parent_id_r].children_ids:
                        nodes[parent_id_r].children_ids.append(child_id)
            elif rel.relation == "REQUIRES":
                if src in nodes and tgt in nodes:
                    if tgt not in nodes[src].prerequisite_ids:
                        nodes[src].prerequisite_ids.append(tgt)

        # 5. Attach orphans to root
        for nid, node in nodes.items():
            if not node.is_root and node.parent_id is None:
                node.parent_id = root_id
                if nid not in nodes[root_id].children_ids:
                    nodes[root_id].children_ids.append(nid)

        # 6. Compute depth via DFS from root
        self._compute_depth(session_id)

        # 7. Sort children at each level by difficulty ascending
        for node in nodes.values():
            node.children_ids.sort(
                key=lambda cid: nodes[cid].difficulty if cid in nodes else 999
            )

        total = len(nodes) - 1  # exclude root
        logger.info(f"Hierarchy built: {total} concepts + root for '{topic}'")
        return {
            "nodes_created": total,
            "edges_created": sum(len(n.children_ids) for n in nodes.values()),
            "errors": [],
        }

    def _compute_depth(self, session_id: str):
        """DFS from root to assign depth levels (directed parent->child)."""
        nodes = self._trees.get(session_id, {})
        root_id = self._root_ids.get(session_id)
        if not root_id or root_id not in nodes:
            return

        nodes[root_id].depth = 0
        stack = [root_id]
        visited = {root_id}

        while stack:
            nid = stack.pop()
            for cid in nodes[nid].children_ids:
                if cid in nodes and cid not in visited:
                    visited.add(cid)
                    nodes[cid].depth = nodes[nid].depth + 1
                    stack.append(cid)

        # Unvisited nodes get max depth
        for nid, node in nodes.items():
            if node.depth == -1:
                node.depth = 10

    async def update_mastery(
        self, session_id: str, node_id: str, mastery: str, score: float = 0.0
    ):
        """Update mastery level and score for a concept."""
        nodes = self._trees.get(session_id, {})
        # Support both node_id and concept_name lookup
        nid = node_id.lower().strip()
        if nid in nodes:
            nodes[nid].mastery = mastery
            nodes[nid].last_score = score
            nodes[nid].times_assessed += 1

    def add_children(self, session_id: str, parent_id: str, children_data: list[dict]) -> list[str]:
        """Add child nodes to an existing parent node dynamically.

        children_data: list of dicts with keys: name, definition, difficulty, concept_type
        Returns list of newly created node IDs.
        """
        nodes = self._trees.get(session_id, {})
        parent = nodes.get(parent_id)
        if not parent:
            return []

        new_ids = []
        for child in children_data:
            name = child.get("name", "").strip()
            if not name:
                continue
            cid = name.lower().strip()
            if cid in nodes:
                continue  # already exists

            node = HierarchyNode(
                id=cid,
                name=name,
                definition=child.get("definition", ""),
                difficulty=_normalize_difficulty(child.get("difficulty", parent.difficulty)),
                concept_type=child.get("concept_type", "THEORY"),
                depth=parent.depth + 1,
                mastery="not_covered",
                parent_id=parent_id,
            )
            nodes[cid] = node
            if cid not in parent.children_ids:
                parent.children_ids.append(cid)
            new_ids.append(cid)

        # Sort children by difficulty
        parent.children_ids.sort(
            key=lambda c: nodes[c].difficulty if c in nodes else 999
        )

        if new_ids:
            logger.info(f"Dynamically added {len(new_ids)} children to '{parent.name}'")
        return new_ids

    def mark_subtree_skipped(self, session_id: str, node_id: str):
        """Recursively mark all descendants as 'skipped'."""
        nodes = self._trees.get(session_id, {})
        node = nodes.get(node_id)
        if not node:
            return
        for cid in node.children_ids:
            child = nodes.get(cid)
            if child and child.mastery == "not_covered":
                child.mastery = "skipped"
                self.mark_subtree_skipped(session_id, cid)

    def compute_progress(self, session_id: str) -> dict:
        """Return mastery counts and completion percentage."""
        nodes = self._trees.get(session_id, {})
        counts = {
            "total": 0, "mastered": 0, "partial": 0,
            "unknown": 0, "skipped": 0, "not_covered": 0,
        }
        for node in nodes.values():
            if node.is_root:
                continue
            counts["total"] += 1
            m = node.mastery
            if m in counts:
                counts[m] += 1

        total = counts["total"]
        covered = counts["mastered"] + counts["skipped"]
        counts["pct_complete"] = round((covered / total * 100) if total > 0 else 0, 1)
        return counts

    def to_frontend_tree(self, session_id: str, current_node_id: str | None = None) -> dict | None:
        """Return nested JSON tree for frontend rendering."""
        root = self.get_root(session_id)
        if not root:
            return None
        return self._node_to_dict(session_id, root.id, current_node_id)

    def _node_to_dict(self, session_id: str, node_id: str, current_node_id: str | None) -> dict:
        nodes = self._trees.get(session_id, {})
        node = nodes.get(node_id)
        if not node:
            return {}
        return {
            "id": node.id,
            "name": node.name,
            "definition": node.definition,
            "difficulty": node.difficulty,
            "concept_type": node.concept_type,
            "depth": node.depth,
            "mastery": node.mastery,
            "parent_id": node.parent_id,
            "children_ids": node.children_ids,
            "times_assessed": node.times_assessed,
            "last_score": node.last_score,
            "is_current": node.id == current_node_id,
            "children": [
                self._node_to_dict(session_id, cid, current_node_id)
                for cid in node.children_ids
                if cid in nodes
            ],
        }

    def to_flat_list(self, session_id: str) -> list[dict]:
        """Return flat list with parent_id for API compatibility."""
        nodes = self._trees.get(session_id, {})
        return [
            {
                "id": n.id,
                "name": n.name,
                "definition": n.definition,
                "difficulty": n.difficulty,
                "type": n.concept_type,
                "depth_level": n.depth,
                "mastery": n.mastery,
                "parent_id": n.parent_id,
                "children_ids": n.children_ids,
            }
            for n in sorted(nodes.values(), key=lambda x: x.depth)
        ]

    async def get_graph_data(self, session_id: str) -> dict:
        """Backward-compatible: return nodes/edges for old API."""
        nodes = self._trees.get(session_id, {})
        edges = []
        for node in nodes.values():
            for cid in node.children_ids:
                edges.append({"source": node.id, "target": cid, "relation": "PART_OF"})
            for pid in node.prerequisite_ids:
                edges.append({"source": node.id, "target": pid, "relation": "REQUIRES"})
        return {
            "nodes": [
                {
                    "id": n.id,
                    "name": n.name,
                    "definition": n.definition,
                    "difficulty": n.difficulty,
                    "type": n.concept_type,
                    "depth_level": n.depth,
                    "mastery": n.mastery,
                }
                for n in sorted(nodes.values(), key=lambda x: x.depth)
            ],
            "edges": edges,
        }

    async def get_teaching_order(self, session_id: str) -> list[dict]:
        """Get concepts ordered for teaching (tree order, skip mastered/root)."""
        nodes = self._trees.get(session_id, {})
        result = []
        for n in sorted(nodes.values(), key=lambda x: (x.depth, x.difficulty)):
            if n.is_root or n.mastery == "mastered":
                continue
            result.append({
                "name": n.name,
                "id": n.id,
                "definition": n.definition,
                "difficulty": n.difficulty,
                "depth_level": n.depth,
                "mastery": n.mastery,
                "type": n.concept_type,
            })
        return result
