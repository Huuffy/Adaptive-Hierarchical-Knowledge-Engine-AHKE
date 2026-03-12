"""
Curiosity Engine - Pipeline Orchestrator

Orchestrates the 7-stage data ingestion pipeline:
  1. Scrape -> 2. Preprocess -> 3. Chunk -> 4. Extract -> 5. Consolidate -> 6. Build Tree -> 7. Ready
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from app.core.scraper import WebScraper
from app.core.preprocessor import Preprocessor
from app.core.chunker import SemanticChunker
from app.core.entity_extractor import EntityExtractor
from app.core.graph_builder import HierarchyTree
from app.core.llm_client import LLMClient
from app.models.schemas import PipelineStage

logger = logging.getLogger(__name__)


@dataclass
class PipelineState:
    """Tracks the current state of a pipeline run."""
    session_id: str
    topic: str
    stage: PipelineStage = PipelineStage.SCRAPING
    progress_pct: float = 0.0
    message: str = "Starting pipeline..."
    error: str | None = None
    stats: dict = field(default_factory=dict)


class PipelineOrchestrator:
    """
    Runs the full pipeline for a topic.
    Updates state at each stage for frontend polling.
    """

    _states: dict[str, PipelineState] = {}

    def __init__(
        self,
        llm_client: LLMClient,
        graph_builder: HierarchyTree,
        max_pages: int = 10,
        max_tokens_per_chunk: int = 1500,
    ):
        self.scraper = WebScraper(max_pages=max_pages)
        self.preprocessor = Preprocessor()
        self.chunker = SemanticChunker(max_tokens=max_tokens_per_chunk)
        self.extractor = EntityExtractor(llm_client)
        self.graph_builder = graph_builder

    async def run(self, session_id: str, topic: str) -> PipelineState:
        """Run the full pipeline for a topic."""
        state = PipelineState(session_id=session_id, topic=topic)
        self._states[session_id] = state

        try:
            # -- Stage 1: Scrape --
            state.stage = PipelineStage.SCRAPING
            state.message = f"Scanning thousands of learning sources for '{topic}'..."
            state.progress_pct = 0.0
            state.stats = {"pages_scraped": 0, "concepts_extracted": 0, "chunks_created": 0}
            logger.info(f"[{session_id}] Stage 1: Scraping '{topic}'")

            scrape_result = await self.scraper.scrape_topic(topic, redis_client=None)
            if not scrape_result.pages:
                state.stage = PipelineStage.FAILED
                state.error = "No pages found for this topic. Try a different search term."
                state.message = state.error
                return state

            state.progress_pct = 15.0
            state.stats["pages_scraped"] = len(scrape_result.pages)
            state.message = f"Analyzed {len(scrape_result.pages)} high-quality sources"

            # -- Stage 2: Preprocess --
            state.stage = PipelineStage.PREPROCESSING
            state.message = "Extracting and cleaning content from web pages..."
            logger.info(f"[{session_id}] Stage 2: Preprocessing {len(scrape_result.pages)} pages")

            pages_data = [
                {"url": p.url, "html": p.html, "title": p.title}
                for p in scrape_result.pages
            ]
            clean_docs = self.preprocessor.process_batch(pages_data)
            if not clean_docs:
                state.stage = PipelineStage.FAILED
                state.error = "Could not extract meaningful content. Try a more specific topic."
                state.message = state.error
                return state

            state.progress_pct = 30.0
            state.stats["documents_cleaned"] = len(clean_docs)
            state.message = f"Processed {len(clean_docs)} documents"

            # -- Stage 3: Chunk --
            state.stage = PipelineStage.CHUNKING
            state.message = "Breaking content into knowledge chunks..."
            logger.info(f"[{session_id}] Stage 3: Chunking {len(clean_docs)} documents")

            chunks = self.chunker.chunk_documents(clean_docs)
            if not chunks:
                state.stage = PipelineStage.FAILED
                state.error = "No content chunks generated."
                state.message = state.error
                return state

            state.progress_pct = 45.0
            state.stats["chunks_created"] = len(chunks)
            state.message = f"Created {len(chunks)} knowledge chunks"

            # -- Stage 4: Extract (sequential, one chunk at a time) --
            state.stage = PipelineStage.EXTRACTING
            state.message = "AI is reading and analyzing each chunk deeply..."
            logger.info(f"[{session_id}] Stage 4: Extracting from {len(chunks)} chunks")

            # Live progress callback: updates state so frontend polling shows real-time progress
            async def _extraction_progress(done: int, total: int, concepts_so_far: int):
                # Map extraction progress to 45%-60% of overall pipeline
                pct = 45.0 + (done / total) * 15.0
                state.progress_pct = round(pct, 1)
                state.stats["chunks_processed"] = done
                state.stats["chunks_total"] = total
                state.stats["raw_concepts"] = concepts_so_far
                state.message = f"Analyzing chunk {done}/{total} -- {concepts_so_far} concepts found so far"

            extraction = await self.extractor.extract_from_chunks(
                chunks, topic, progress_callback=_extraction_progress
            )

            if not extraction.concepts:
                error_detail = ""
                if extraction.errors:
                    error_detail = f" Errors: {extraction.errors[0]}"
                state.stage = PipelineStage.FAILED
                state.error = (
                    f"AI could not extract concepts from {len(chunks)} chunks. "
                    f"Make sure Ollama is running with 'mistral' model pulled.{error_detail}"
                )
                state.message = state.error
                logger.error(f"[{session_id}] Extraction failed: {extraction.errors}")
                return state

            state.progress_pct = 60.0
            state.stats["raw_concepts"] = len(extraction.concepts)
            state.message = f"Discovered {len(extraction.concepts)} raw concepts"

            # -- Stage 5: Consolidate (may run 2 passes if < 50 concepts) --
            state.stage = PipelineStage.CONSOLIDATING
            state.message = "AI is organizing concepts into your personalized learning hierarchy..."
            logger.info(f"[{session_id}] Stage 5: Consolidating hierarchy")

            extraction = await self.extractor.consolidate_hierarchy(topic, extraction)

            state.progress_pct = 80.0
            state.stats["concepts_extracted"] = len(extraction.concepts)
            state.stats["relationships_found"] = len(extraction.relationships)
            state.message = f"Built hierarchy with {len(extraction.concepts)} concepts"

            # -- Stage 6: Build Tree --
            state.stage = PipelineStage.BUILDING_GRAPH
            state.message = "Building your knowledge tree..."
            logger.info(f"[{session_id}] Stage 6: Building hierarchy tree")

            graph_stats = await self.graph_builder.build_from_extraction(topic, extraction, session_id)

            state.progress_pct = 95.0
            state.stats["graph_nodes"] = graph_stats["nodes_created"]
            state.stats["graph_edges"] = graph_stats["edges_created"]

            # -- Stage 7: Ready --
            state.stage = PipelineStage.PLANNING
            state.message = "Creating your personalized learning roadmap..."
            logger.info(f"[{session_id}] Stage 7: Planning teaching order")

            teaching_order = await self.graph_builder.get_teaching_order(session_id)

            state.stage = PipelineStage.READY
            state.progress_pct = 100.0
            state.stats["teaching_concepts"] = len(teaching_order)
            state.message = f"Ready! {len(extraction.concepts)} concepts to master."

            logger.info(f"[{session_id}] Pipeline complete: {state.stats}")

        except Exception as e:
            state.stage = PipelineStage.FAILED
            state.error = str(e)
            state.message = f"Pipeline failed: {e}"
            logger.error(f"[{session_id}] Pipeline error: {e}", exc_info=True)

        return state

    @classmethod
    def get_state(cls, session_id: str) -> PipelineState | None:
        return cls._states.get(session_id)
