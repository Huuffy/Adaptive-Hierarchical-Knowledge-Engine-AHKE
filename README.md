#  Adaptive Hierarchical Knowledge Engine (AHKE)

**Full-stack adaptive learning system that performs automated web scraping, NLP-based entity extraction, and   hierarchical concept graph construction using local LLM inference (Ollama/Mistral 7B). Implements depth-first tree   traversal with subtree pruning for Socratic knowledge assessment, dynamic node expansion based on real-time mastery   evaluation, and a review queue for spaced reinforcement. Built with FastAPI, React 19, TypeScript, and WebSocket-style    polling architecture. Zero external database — all session state managed in-memory.**

## 🌟 Vision
The **Curiosity Engine** is not just a summarizer—it is a comprehensive **Teaching System**. It dynamically researches any topic in real-time, builds a massive knowledge graph (targeting 50-200+ concepts), and guides you through a personalized learning journey.

Unlike simple chatbots, it understands the **hierarchy of knowledge**. It knows that to understand *Linear Regression*, you first need to grasp *Variables*, *Slope*, and *Error Minimization*. It builds this map for you and walks you through it, step-by-step.

## 🚀 Key Capabilities

### 1. Real-Time Knowledge Graph (The "Brain")
*   **Dynamic Research**: Scrapes live data from Wikipedia, GeeksforGeeks, and technical docs.
*   **Deep Extraction**: Uses LLMs (Ollama/Mistral) to mine hundreds of concepts and their relationships (`REQUIRES`, `PART_OF`, `RELATED_TO`).
*   **Hierarchical Structure**: Organizes knowledge into a dependency tree, ensuring you learn foundations before advanced topics.

### 2. Adaptive Teaching Engine
*   **Explain-First Pedagogy**: The AI acts as a professor. It explains a concept in depth *before* testing your understanding.
*   **Socratic Verification**: After teaching, it asks conceptual questions to ensure mastery.
*   **Deep Dive Mode**: If you say "I Don't Know", it enters a dedicated teaching loop with analogies and examples.
*   **Long-Form Validation**: Requires detailed answers (50+ characters) to encourage critical thinking, not just multiple-choice guessing.

### 3. High-Performance Architecture
*   **Frontend**: React + TypeScript (Vite). Features a glassmorphism UI, particle network visualizations, and real-time pipeline status.
*   **Backend**: FastAPI (Python). Orchestrates a 5-stage data pipeline:
    1.  **Scraping** (Async Web Crawling)
    2.  **Preprocessing** (HTML Cleaning)
    3.  **Chunking** (Semantic Segmentation)
    4.  **Extraction** (LLM Concept Mining)
    5.  **Graph Building** (NetworkX-style In-Memory Graph)
*   **Local AI**: Powered by **Ollama (Mistral 7B)**, keeping all data private and local.
*   **Zero-Dependency**: No external databases required (uses sophisticated in-memory structures).

## 🛠️ Getting Started

### Prerequisites
*   **Node.js** (v18+)
*   **Python** (v3.10+)
*   **Ollama** (running `mistral:7b`)

### Installation
1.  **Backend**:
    ```bash
    cd backend
    pip install -r requirements.txt
    uvicorn app.main:app --reload
    ```
2.  **Frontend**:
    ```bash
    cd frontend
    npm install
    npm run dev
    ```

## 🔮 Roadmap
*   **Visual Learning Path**: Interactive tree view of the generated curriculum.
*   **Multi-Modal**: Support for diagram generation and image search.
*   **Persistence**: Save your learning graphs to disk (SQLite/DuckDB).

---
*Built for deep learners who want to master complex topics, not just skim them.*
