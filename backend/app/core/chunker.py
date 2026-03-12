"""
Curiosity Engine - Semantic Chunker (Stage 3)

Splits cleaned documents into semantically coherent chunks:
- Chunks by heading boundaries (not naive fixed-size)
- Max ~1500 tokens per chunk (estimated via word count ÷ 0.75)
- Overlapping context window between chunks
"""

from __future__ import annotations

import hashlib
import logging
from dataclasses import dataclass, field

from app.core.preprocessor import CleanDocument, Section

logger = logging.getLogger(__name__)

# Approximate: 1 token ≈ 0.75 words for English text
WORDS_PER_TOKEN = 0.75


@dataclass
class Chunk:
    """A semantically coherent text chunk."""
    chunk_id: str
    text: str
    heading_context: str  # parent heading for context
    source_url: str
    word_count: int = 0
    estimated_tokens: int = 0

    def __post_init__(self):
        self.word_count = len(self.text.split())
        self.estimated_tokens = int(self.word_count / WORDS_PER_TOKEN)


class SemanticChunker:
    """Splits documents into semantic chunks respecting heading boundaries."""

    def __init__(self, max_tokens: int = 1500, overlap_tokens: int = 100):
        self.max_tokens = max_tokens
        self.overlap_tokens = overlap_tokens
        self.max_words = int(max_tokens * WORDS_PER_TOKEN)
        self.overlap_words = int(overlap_tokens * WORDS_PER_TOKEN)

    def chunk_document(self, doc: CleanDocument) -> list[Chunk]:
        """
        Chunk a document by heading sections.
        Sections smaller than max_tokens are kept whole.
        Larger sections are split with overlap.
        """
        chunks: list[Chunk] = []
        chunk_idx = 0

        for section in doc.sections:
            section_words = section.content.split()

            if len(section_words) <= self.max_words:
                # Section fits in one chunk
                chunk = self._make_chunk(
                    text=section.content,
                    heading=section.heading,
                    url=doc.url,
                    idx=chunk_idx,
                )
                chunks.append(chunk)
                chunk_idx += 1
            else:
                # Split large section with overlap
                sub_chunks = self._split_with_overlap(
                    section.content, section.heading, doc.url, chunk_idx
                )
                chunks.extend(sub_chunks)
                chunk_idx += len(sub_chunks)

        # If no sections were found, chunk the full text
        if not chunks and doc.full_text:
            sub_chunks = self._split_with_overlap(
                doc.full_text, doc.title or "Content", doc.url, 0
            )
            chunks.extend(sub_chunks)

        logger.debug(f"Chunked {doc.url}: {len(chunks)} chunks from {doc.word_count} words")
        return chunks

    def chunk_documents(self, docs: list[CleanDocument]) -> list[Chunk]:
        """Chunk multiple documents."""
        all_chunks = []
        for doc in docs:
            all_chunks.extend(self.chunk_document(doc))
        return all_chunks

    def _split_with_overlap(
        self, text: str, heading: str, url: str, start_idx: int
    ) -> list[Chunk]:
        """Split text into overlapping chunks."""
        words = text.split()
        chunks = []
        pos = 0
        idx = start_idx

        while pos < len(words):
            end = min(pos + self.max_words, len(words))
            chunk_text = " ".join(words[pos:end])

            chunk = self._make_chunk(
                text=chunk_text,
                heading=heading,
                url=url,
                idx=idx,
            )
            chunks.append(chunk)
            idx += 1

            # Move forward, leaving overlap
            pos += self.max_words - self.overlap_words
            if pos >= len(words):
                break

        return chunks

    def _make_chunk(self, text: str, heading: str, url: str, idx: int) -> Chunk:
        """Create a chunk with a unique ID."""
        content = f"[Section: {heading}]\n\n{text}"
        chunk_id = hashlib.md5(f"{url}:{idx}:{text[:100]}".encode()).hexdigest()[:12]

        return Chunk(
            chunk_id=chunk_id,
            text=content,
            heading_context=heading,
            source_url=url,
        )
