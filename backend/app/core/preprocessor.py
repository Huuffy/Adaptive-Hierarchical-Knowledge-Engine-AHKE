"""
Curiosity Engine - Preprocessor (Stage 2)

Cleans raw HTML into structured text:
- Strips navigation, ads, boilerplate using trafilatura
- Extracts heading hierarchy, paragraphs, code blocks
- Normalizes unicode and encoding
"""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass, field

import trafilatura
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)


@dataclass
class Section:
    """A section of content with heading hierarchy."""
    heading: str
    level: int  # h1=1, h2=2, etc.
    content: str
    code_blocks: list[str] = field(default_factory=list)


@dataclass
class CleanDocument:
    """Cleaned and structured document."""
    url: str
    title: str
    full_text: str
    sections: list[Section] = field(default_factory=list)
    doc_hash: str = ""
    word_count: int = 0

    def __post_init__(self):
        self.doc_hash = hashlib.md5(self.full_text.encode()).hexdigest()[:12]
        self.word_count = len(self.full_text.split())


class Preprocessor:
    """Cleans raw HTML into structured text documents."""

    def process(self, url: str, html: str, title: str = "") -> CleanDocument | None:
        """
        Clean a raw HTML page into a structured document.
        Returns None if content is too short to be useful.
        """
        # 1. Use trafilatura for main content extraction (removes boilerplate)
        extracted = trafilatura.extract(
            html,
            include_comments=False,
            include_tables=True,
            no_fallback=False,
            favor_recall=True,
        )

        if not extracted or len(extracted) < 200:
            # Fallback to BeautifulSoup
            extracted = self._fallback_extract(html)

        if not extracted or len(extracted) < 200:
            logger.debug(f"Skipping {url} — too little content after cleaning")
            return None

        # 2. Normalize text
        text = self._normalize_text(extracted)

        # 3. Extract sections from original HTML
        sections = self._extract_sections(html)

        # 4. Extract code blocks
        code_blocks = self._extract_code_blocks(html)
        if code_blocks:
            for section in sections:
                # attach code blocks to their nearest section
                pass  # code blocks are embedded in sections via HTML parsing

        doc = CleanDocument(
            url=url,
            title=title or self._extract_title(html),
            full_text=text,
            sections=sections if sections else [Section(heading="Main", level=1, content=text)],
        )

        logger.debug(f"Preprocessed {url}: {doc.word_count} words, {len(doc.sections)} sections")
        return doc

    def process_batch(self, pages: list[dict]) -> list[CleanDocument]:
        """Process multiple pages."""
        docs = []
        for page in pages:
            doc = self.process(
                url=page.get("url", ""),
                html=page.get("html", ""),
                title=page.get("title", ""),
            )
            if doc:
                docs.append(doc)
        return docs

    def _fallback_extract(self, html: str) -> str:
        """Fallback extraction using BeautifulSoup."""
        soup = BeautifulSoup(html, "html.parser")

        # Remove script, style, nav, footer, header elements
        for tag in soup.find_all(["script", "style", "nav", "footer", "header", "aside", "iframe"]):
            tag.decompose()

        # Get text from main content areas
        main = soup.find("main") or soup.find("article") or soup.find(class_=re.compile(r"content|article|post|entry"))
        if main:
            return main.get_text(separator="\n", strip=True)
        return soup.get_text(separator="\n", strip=True)

    def _normalize_text(self, text: str) -> str:
        """Normalize unicode, fix encoding, clean whitespace."""
        # Fix common encoding issues
        text = text.replace("\u00a0", " ")  # non-breaking space
        text = text.replace("\u200b", "")   # zero-width space
        text = text.replace("\r\n", "\n")

        # Collapse multiple newlines
        text = re.sub(r"\n{3,}", "\n\n", text)

        # Collapse multiple spaces
        text = re.sub(r"[ \t]{2,}", " ", text)

        return text.strip()

    def _extract_sections(self, html: str) -> list[Section]:
        """Extract heading-based sections from HTML."""
        soup = BeautifulSoup(html, "html.parser")

        # Remove noise
        for tag in soup.find_all(["script", "style", "nav", "footer", "header", "aside"]):
            tag.decompose()

        sections = []
        current_heading = "Introduction"
        current_level = 1
        current_content: list[str] = []
        current_code: list[str] = []

        for element in soup.find_all(["h1", "h2", "h3", "h4", "p", "li", "pre", "code"]):
            tag = element.name

            if tag in ("h1", "h2", "h3", "h4"):
                # Save previous section
                if current_content:
                    sections.append(Section(
                        heading=current_heading,
                        level=current_level,
                        content="\n".join(current_content),
                        code_blocks=current_code,
                    ))
                current_heading = element.get_text(strip=True)
                current_level = int(tag[1])
                current_content = []
                current_code = []
            elif tag == "pre" or (tag == "code" and element.parent and element.parent.name == "pre"):
                code = element.get_text(strip=True)
                if code:
                    current_code.append(code)
                    current_content.append(f"[CODE]: {code}")
            elif tag in ("p", "li"):
                text = element.get_text(strip=True)
                if text and len(text) > 10:
                    current_content.append(text)

        # Don't forget last section
        if current_content:
            sections.append(Section(
                heading=current_heading,
                level=current_level,
                content="\n".join(current_content),
                code_blocks=current_code,
            ))

        return sections

    def _extract_code_blocks(self, html: str) -> list[str]:
        """Extract standalone code blocks."""
        soup = BeautifulSoup(html, "html.parser")
        blocks = []
        for pre in soup.find_all("pre"):
            code = pre.get_text(strip=True)
            if code and len(code) > 20:
                blocks.append(code)
        return blocks

    def _extract_title(self, html: str) -> str:
        soup = BeautifulSoup(html, "html.parser")
        if soup.title:
            return soup.title.string.strip() if soup.title.string else ""
        h1 = soup.find("h1")
        return h1.get_text(strip=True) if h1 else ""
