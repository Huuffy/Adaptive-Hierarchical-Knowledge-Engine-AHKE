<div align="center">

  <h1 align="center">Curiosity Engine: Adaptive Hierarchical Knowledge Engine</h1>

  <p align="center">
    <a href="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=600&size=20&duration=3000&pause=1000&color=06B6D4&center=true&vCenter=true&width=500&lines=AI-Powered+Socratic+Teaching+Engine;Scrapes+the+Web%2C+Builds+Knowledge+Trees;Assess+First%2C+Then+Teach+What+You+Don't+Know">
      <img src="https://readme-typing-svg.demolab.com?font=Fira+Code&weight=600&size=20&duration=3000&pause=1000&color=06B6D4&center=true&vCenter=true&width=500&lines=AI-Powered+Socratic+Teaching+Engine;Scrapes+the+Web%2C+Builds+Knowledge+Trees;Assess+First%2C+Then+Teach+What+You+Don't+Know" alt="Typing SVG" />
    </a>
  </p>

  <p align="center">
    A full-stack adaptive learning platform that turns any topic into a personalized Socratic tutoring session — powered entirely by a local LLM, no cloud keys required.
    <br />
    <br />
    <a href="https://adaptive-hierarchical-knowledge-eng.vercel.app/"><strong>Explore the live demo »</strong></a>
    <br />
    <br />
    <a href="https://github.com/Huuffy/miniproject/issues">Report Bug</a>
    ·
    <a href="https://github.com/Huuffy/miniproject/issues">Request Feature</a>
  </p>
</div>

---

<!-- ABOUT THE PROJECT -->
## 🌟 About The Project

**Curiosity Engine** is not just another chatbot — it is a deeply technical, adaptive knowledge system built to answer the question: *"How do I actually learn something deeply, not just skim it?"*

The system takes any topic the user types, scrapes Wikipedia, GeeksForGeeks, W3Schools, and the web in real time, then uses a local LLM (Ollama / phi4-mini) to extract concepts and consolidate them into a clean, hierarchical knowledge tree. It then conducts a fully adaptive Socratic teaching session — probing what you already know before teaching anything, skipping entire subtrees you've mastered, diving deep into knowledge gaps, and revisiting partial understanding through a review queue. No cloud API keys, no database, no external dependencies.

### 🎯 Purpose
- **Assess-First Pedagogy:** The engine never teaches what you already know. It probes first, then adapts — only explaining concepts the user demonstrably doesn't understand.
- **Hierarchical Understanding:** Concepts are organized into a 3–4 level parent-child tree and traversed depth-first, building from fundamentals to advanced topics in order.
- **Fully Local AI:** Runs entirely on-device via Ollama (phi4-mini 3.8B). No API keys, no latency from cloud calls, no data leaving your machine.

### 🚧 Project Status: Complete & Deployed

The full 7-stage pipeline is implemented and live:

| Stage | Status | Description |
| :--- | :---: | :--- |
| **Web Scraping** | ✅ **Done** | Async multi-source scraping — Wikipedia, GeeksForGeeks, W3Schools, DuckDuckGo fallback |
| **Preprocessing** | ✅ **Done** | HTML → clean text via BeautifulSoup + trafilatura |
| **Chunking** | ✅ **Done** | Semantic text chunking with token limits |
| **Concept Extraction** | ✅ **Done** | Parallel LLM extraction of hierarchical concepts + relationships |
| **Consolidation** | ✅ **Done** | Single LLM pass organizes raw concepts into clean 3–4 level hierarchy |
| **Tree Building** | ✅ **Done** | `HierarchyTree` builds parent-child tree with DFS depth computation |
| **Adaptive Teaching** | ✅ **Done** | DFS traversal with assess-first, subtree skipping, and review queue |

## 🛠️ Built With

**Backend:**
* [![FastAPI][FastAPI]][FastAPI-url] - Async REST API framework
* [![Python][Python]][Python-url] - Core pipeline and LLM orchestration
* [![Ollama][Ollama]][Ollama-url] - Local LLM inference (phi4-mini 3.8B, fully on-device)

**Frontend:**
* [![React][React]][React-url] - Three-panel adaptive UI
* [![TypeScript][TypeScript]][TypeScript-url] - Typed frontend with Vite 7

<!-- GETTING STARTED -->
## 🚀 Getting Started

To run Curiosity Engine locally, you need both the backend and frontend running concurrently.

### Prerequisites

Ollama must be installed and running with `phi4-mini` pulled.

```sh
ollama pull phi4-mini
```

### Installation

1. Clone the repo
   ```sh
   git clone https://github.com/Huuffy/miniproject.git
   ```
2. Navigate into the directory
   ```sh
   cd miniproject
   ```
3. Set up and start the backend
   ```sh
   cd backend
   python -m venv venv
   source venv/bin/activate        # Windows: .\venv\Scripts\activate
   pip install -r requirements.txt
   uvicorn app.main:app --reload
   ```
4. In a new terminal, start the frontend
   ```sh
   cd frontend
   npm install
   npm run dev
   ```
5. Open [http://localhost:5173](http://localhost:5173) in your browser.

## 🤝 Contact / Connect

Viraj Bhatia — [LinkedIn](https://www.linkedin.com/in/viraj--bhatia/)

<!-- MARKDOWN LINKS & IMAGES -->
[FastAPI]: https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white
[FastAPI-url]: https://fastapi.tiangolo.com/
[Python]: https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white
[Python-url]: https://python.org/
[Ollama]: https://img.shields.io/badge/Ollama-Local%20AI-white?style=for-the-badge
[Ollama-url]: https://ollama.ai/
[React]: https://img.shields.io/badge/React-61DAFB?style=for-the-badge&logo=react&logoColor=black
[React-url]: https://react.dev/
[TypeScript]: https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white
[TypeScript-url]: https://www.typescriptlang.org/

<div align="center">

![footer](https://capsule-render.vercel.app/api?type=waving&color=06B6D4&height=100&section=footer)

</div>
