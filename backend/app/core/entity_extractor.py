"""
Curiosity Engine - Entity Extractor (Stage 4 + 5)

Uses Ollama/Mistral to extract structured concepts and relationships
from text chunks. Supports hierarchy-aware extraction and consolidation.
"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass, field

from app.core.llm_client import LLMClient
from app.core.chunker import Chunk

logger = logging.getLogger(__name__)

EXTRACTION_SYSTEM = """You are a curriculum designer and knowledge extraction engine.
Given text about a topic, extract ONLY genuine technical/educational concepts organized in a LEARNING HIERARCHY.

Rules:
- Identify the main subtopics (direct children of the root topic)
- For each subtopic, identify sub-concepts (grandchildren)
- Go up to 4 levels deep
- Every concept MUST have a parent field indicating its parent concept
- Set parent to null if the concept is a direct child of the root topic
- Concepts should be ordered from foundational to advanced within each branch
- difficulty must be a number: 1=beginner, 2=intermediate, 3=advanced
- Be thorough: extract every subtopic, technique, algorithm, tool, library, and real-world application you can find
- IGNORE website artifacts: navigation links, cookie policies, ads, download buttons, social media links, company names, pricing, "tech support", "sign up", etc. Only extract actual educational/technical concepts."""

EXTRACTION_PROMPT = """Extract ONLY genuine technical/educational concepts from this text into a learning hierarchy.
The root topic is: {topic}

Text:
---
{chunk_text}
---

Extract the most important concepts -- aim for 5-10 per chunk. Focus on core concepts,
key techniques, and fundamental building blocks. Skip minor details -- the tree
expands dynamically when the learner needs to go deeper.

IMPORTANT: Do NOT extract website UI elements, navigation items, cookie notices, company names,
pricing info, download links, social media references, or anything that is NOT a genuine
technical/educational concept related to "{topic}".

Respond with ONLY valid JSON:
{{
  "concepts": [
    {{
      "name": "concept name",
      "definition": "1-2 sentence definition",
      "difficulty": 1,
      "type": "THEORY",
      "parent": "parent concept name or null if direct child of root"
    }}
  ],
  "relationships": [
    {{
      "source": "concept A name",
      "target": "concept B name",
      "relation": "REQUIRES|PART_OF|RELATED_TO|EXAMPLE_OF|IMPLEMENTS|ALTERNATIVE_TO"
    }}
  ]
}}

difficulty: 1=beginner, 2=intermediate, 3=advanced
type: THEORY|TOOL|PRACTICE|PRINCIPLE|EXAMPLE"""

CONSOLIDATION_SYSTEM = """You are a curriculum architect. Organize concepts into a learning tree.
Remove junk (cookies, ads, navigation, company names). Keep only real technical concepts.
Respond with ONLY valid JSON."""

CONSOLIDATION_PROMPT = """Organize these concepts about "{topic}" into a clean hierarchy of 25-35 concepts.

Raw concepts:
{concept_list}

Rules: root="{topic}", parent=null for top-level, max 3 levels deep, difficulty 1-3.
Remove website junk. Add missing fundamentals. Sort beginner to advanced.

JSON format:
{{"concepts":[{{"name":"...","definition":"...","difficulty":1,"type":"THEORY","parent":"parent or null"}}]}}"""


@dataclass
class ExtractedConcept:
    name: str
    definition: str
    difficulty: str | int = "beginner"
    concept_type: str = "THEORY"
    source_chunk_id: str = ""
    parent: str | None = None


@dataclass
class ExtractedRelationship:
    source: str
    target: str
    relation: str = "RELATED_TO"


@dataclass
class ExtractionOutput:
    concepts: list[ExtractedConcept] = field(default_factory=list)
    relationships: list[ExtractedRelationship] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


# Patterns that indicate scraped website junk, not real concepts
_JUNK_PATTERNS = [
    re.compile(r"(?i)^cookie"),
    re.compile(r"(?i)^privacy\s*policy"),
    re.compile(r"(?i)^terms\s*(of|and)\s*(service|use)"),
    re.compile(r"(?i)^sign\s*(up|in)"),
    re.compile(r"(?i)^log\s*(in|out)"),
    re.compile(r"(?i)^download"),
    re.compile(r"(?i)^subscribe"),
    re.compile(r"(?i)^pricing"),
    re.compile(r"(?i)^contact\s*us"),
    re.compile(r"(?i)^tech\s*support"),
    re.compile(r"(?i)^customer\s*support"),
    re.compile(r"(?i)^faq$"),
    re.compile(r"(?i)^about\s*us"),
    re.compile(r"(?i)^social\s*media"),
    re.compile(r"(?i)^newsletter"),
    re.compile(r"(?i)^explanatory\s*video"),
    re.compile(r"(?i)^solution\s*code"),
    re.compile(r"(?i)^source\s*code"),
    re.compile(r"(?i)^downloadable"),
    re.compile(r"(?i)facebook.*polic"),
    re.compile(r"(?i)google.*polic"),
    re.compile(r"(?i)^projectpro"),
    re.compile(r"(?i)^copyright"),
    re.compile(r"(?i)^disclaimer"),
    re.compile(r"(?i)^advertisement"),
    re.compile(r"(?i)^sponsored"),
    re.compile(r"(?i)^related\s*articles?$"),
    re.compile(r"(?i)^see\s*also$"),
    re.compile(r"(?i)^references?$"),
    re.compile(r"(?i)^external\s*links?$"),
]


def _is_junk_concept(name: str) -> bool:
    """Check if a concept name looks like scraped website junk."""
    name = name.strip()
    if len(name) < 2 or len(name) > 100:
        return True
    for pattern in _JUNK_PATTERNS:
        if pattern.search(name):
            return True
    return False


class EntityExtractor:
    """Uses LLM to extract concepts and relationships from text chunks."""

    # Serialize LLM calls -- Ollama on typical hardware can only handle one at a time.
    # Concurrent requests cause "connection refused" when Ollama restarts its runner.
    MAX_CONCURRENT = 1

    def __init__(self, llm_client: LLMClient):
        self.llm = llm_client
        self._semaphore = asyncio.Semaphore(self.MAX_CONCURRENT)

    async def extract_from_chunk(self, chunk: Chunk, topic: str = "") -> ExtractionOutput:
        """Extract entities from a single chunk (respects concurrency limit)."""
        async with self._semaphore:
            return await self._extract_from_chunk_inner(chunk, topic)

    async def _extract_from_chunk_inner(self, chunk: Chunk, topic: str = "") -> ExtractionOutput:
        """Inner extraction logic for a single chunk."""
        output = ExtractionOutput()

        try:
            prompt = EXTRACTION_PROMPT.format(
                chunk_text=chunk.text,
                topic=topic,
            )
            result = await self.llm.generate_json(
                prompt=prompt,
                system=EXTRACTION_SYSTEM,
                temperature=0.2,
            )

            for c in result.get("concepts", []):
                output.concepts.append(ExtractedConcept(
                    name=c.get("name", "").strip(),
                    definition=c.get("definition", "").strip(),
                    difficulty=c.get("difficulty", 1),
                    concept_type=c.get("type", "THEORY"),
                    source_chunk_id=chunk.chunk_id,
                    parent=c.get("parent"),
                ))

            for r in result.get("relationships", []):
                output.relationships.append(ExtractedRelationship(
                    source=r.get("source", "").strip(),
                    target=r.get("target", "").strip(),
                    relation=r.get("relation", "RELATED_TO"),
                ))

            logger.debug(
                f"Extracted {len(output.concepts)} concepts, "
                f"{len(output.relationships)} relationships from chunk {chunk.chunk_id}"
            )

        except Exception as e:
            err = f"Extraction failed for chunk {chunk.chunk_id}: {e}"
            output.errors.append(err)
            logger.warning(err)

        return output

    async def extract_from_chunks(
        self, chunks: list[Chunk], topic: str = "",
        progress_callback=None,
    ) -> ExtractionOutput:
        """Extract entities from chunks sequentially, merging results.

        progress_callback: optional async callable(chunks_done, total_chunks, concepts_so_far)
            called after each chunk so the pipeline can update frontend progress.
        """
        merged = ExtractionOutput()

        # Process up to 10 chunks for a lean initial tree.
        # Each takes ~1-2 min on local Ollama (serial), so ~10-20 min total.
        # The hierarchy expands dynamically during teaching when learners need deeper coverage.
        max_chunks = min(len(chunks), 10)
        selected = chunks[:max_chunks]

        logger.info(
            f"Extracting from {len(selected)} chunks sequentially "
            f"(Ollama processes one at a time)..."
        )

        success_count = 0
        fail_count = 0
        for i, chunk in enumerate(selected):
            logger.info(f"Extracting chunk {i + 1}/{len(selected)}...")
            try:
                result = await self._extract_from_chunk_inner(chunk, topic)
                if result.errors:
                    fail_count += len(result.errors)
                if result.concepts:
                    success_count += 1
                merged.concepts.extend(result.concepts)
                merged.relationships.extend(result.relationships)
                merged.errors.extend(result.errors)
            except Exception as e:
                merged.errors.append(str(e))
                fail_count += 1
                logger.warning(f"Chunk {i + 1} failed: {e}")

            # Report progress to pipeline so frontend can show live updates
            if progress_callback:
                try:
                    await progress_callback(i + 1, len(selected), len(merged.concepts))
                except Exception:
                    pass

        logger.info(
            f"Extraction done: {success_count}/{len(selected)} chunks succeeded, "
            f"{fail_count} failures, {len(merged.concepts)} raw concepts"
        )

        # Deduplicate concepts by name (case-insensitive)
        seen_names: dict[str, ExtractedConcept] = {}
        for c in merged.concepts:
            key = c.name.lower().strip()
            if key and key not in seen_names:
                seen_names[key] = c
            elif key in seen_names:
                existing = seen_names[key]
                if len(c.definition) > len(existing.definition):
                    seen_names[key] = c
        merged.concepts = list(seen_names.values())

        # Deduplicate relationships
        seen_rels: set[tuple[str, str, str]] = set()
        unique_rels = []
        for r in merged.relationships:
            key = (r.source.lower(), r.target.lower(), r.relation)
            if key not in seen_rels:
                seen_rels.add(key)
                unique_rels.append(r)
        merged.relationships = unique_rels

        logger.info(
            f"Total: {len(merged.concepts)} unique concepts, "
            f"{len(merged.relationships)} unique relationships"
        )

        return merged

    async def consolidate_hierarchy(self, topic: str, extraction: ExtractionOutput) -> ExtractionOutput:
        """Use LLM to organize extracted concepts into a clean hierarchy.

        Filters out website junk before consolidation, then runs a second
        expansion pass if the result has fewer than 20 concepts.
        """
        if not extraction.concepts:
            return extraction

        # Pre-filter: remove obvious website junk before sending to LLM
        before_count = len(extraction.concepts)
        extraction.concepts = [
            c for c in extraction.concepts if not _is_junk_concept(c.name)
        ]
        filtered_count = before_count - len(extraction.concepts)
        if filtered_count > 0:
            logger.info(f"Filtered out {filtered_count} junk concepts before consolidation")

        if not extraction.concepts:
            return extraction

        # Keep concept list compact to fit within Mistral's 4096 context
        concept_list = "\n".join(
            f"- {c.name} (d={c.difficulty})"
            for c in extraction.concepts
        )

        try:
            prompt = CONSOLIDATION_PROMPT.format(
                topic=topic,
                concept_list=concept_list,
            )
            result = await self.llm.generate_json(
                prompt=prompt,
                system=CONSOLIDATION_SYSTEM,
                temperature=0.2,
            )

            consolidated = self._parse_consolidation_result(result)

            if not consolidated.concepts:
                logger.warning("Consolidation returned empty, using raw extraction")
                return extraction

            logger.info(
                f"Consolidation pass 1: {len(extraction.concepts)} raw -> {len(consolidated.concepts)} concepts"
            )

            # If we got fewer than 20 concepts, run a second expansion pass
            if len(consolidated.concepts) < 20:
                logger.info(
                    f"Only {len(consolidated.concepts)} concepts -- running expansion pass to reach 25+"
                )
                expanded = await self._expand_consolidation(topic, consolidated)
                if len(expanded.concepts) > len(consolidated.concepts):
                    logger.info(
                        f"Expansion pass: {len(consolidated.concepts)} -> {len(expanded.concepts)} concepts"
                    )
                    return expanded

            return consolidated

        except Exception as e:
            logger.warning(f"Consolidation failed, using raw extraction: {e}")
            return extraction

    def _parse_consolidation_result(self, result: dict) -> ExtractionOutput:
        """Parse consolidation JSON result into ExtractionOutput."""
        output = ExtractionOutput()
        for c in result.get("concepts", []):
            output.concepts.append(ExtractedConcept(
                name=c.get("name", "").strip(),
                definition=c.get("definition", "").strip(),
                difficulty=c.get("difficulty", 1),
                concept_type=c.get("type", "THEORY"),
                parent=c.get("parent"),
            ))
        for p in result.get("prerequisites", []):
            output.relationships.append(ExtractedRelationship(
                source=p.get("concept", "").strip(),
                target=p.get("requires", "").strip(),
                relation="REQUIRES",
            ))
        return output

    async def _expand_consolidation(self, topic: str, current: ExtractionOutput) -> ExtractionOutput:
        """Second pass: ask LLM to add more concepts to reach 25+ total."""
        existing_names = ", ".join(c.name for c in current.concepts)

        expand_prompt = f"""I have {len(current.concepts)} concepts about "{topic}": {existing_names}

Add more to reach 25-30 total. Include missing fundamentals, key techniques, and tools.
Root="{topic}", parent=null for top-level, max 3 levels, difficulty 1-3.

JSON: {{"concepts":[{{"name":"...","definition":"...","difficulty":1,"type":"THEORY","parent":"parent or null"}}]}}"""

        try:
            result = await self.llm.generate_json(
                prompt=expand_prompt,
                system=CONSOLIDATION_SYSTEM,
                temperature=0.3,
            )
            expanded = self._parse_consolidation_result(result)

            if len(expanded.concepts) > len(current.concepts):
                return expanded
            else:
                # Merge: keep current + add any new ones from expansion
                existing_keys = {c.name.lower().strip() for c in current.concepts}
                for c in expanded.concepts:
                    if c.name.lower().strip() not in existing_keys:
                        current.concepts.append(c)
                        existing_keys.add(c.name.lower().strip())
                return current

        except Exception as e:
            logger.warning(f"Expansion pass failed: {e}")
            return current
