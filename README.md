# GraphRAG QA — Multi-hop Reasoning Question Answering

Knowledge graph-powered multi-hop question answering system over Wikidata, with vector retrieval baseline for comparison.

## 🎯 Features

- **Multi-hop reasoning**: Traverse Wikidata knowledge graph to answer complex questions requiring 2-3 hops
- **Vector baseline**: Traditional RAG with sentence-transformers + FAISS for comparison
- **Beautiful UI**: Dark-themed glassmorphic interface with animated reasoning path visualization
- **Real-time streaming**: Typewriter effect for answers, animated graph traversal
- **Evaluation suite**: Automated accuracy and latency benchmarking

## 🏗️ Architecture

```
┌─────────────┐      ┌──────────────────┐      ┌─────────────┐
│   Next.js   │─────▶│  FastAPI Backend │─────▶│  Wikidata   │
│   Frontend  │      │  (GraphRAG +     │      │   SPARQL    │
│             │      │   Vector RAG)    │      │  Endpoint   │
└─────────────┘      └──────────────────┘      └─────────────┘
```

### Backend (FastAPI)
- `app/services/wikidata.py` — Wikidata SPARQL query wrapper
- `app/services/reasoning.py` — Multi-hop reasoning engine (BFS + LLM-guided traversal)
- `app/services/vector_retrieval.py` — Vector RAG baseline (sentence-transformers + FAISS)
- `app/api/query.py` — GraphRAG endpoint
- `app/api/baseline.py` — Vector RAG endpoint

### Frontend (Next.js 16)
- Single-page UI with search box, mode toggle (GraphRAG / Vector RAG)
- Animated reasoning path visualization
- Glassmorphic design with gradient orbs and noise texture

## 🚀 Quick Start

### Prerequisites
- Docker & Docker Compose
- OpenAI-compatible API endpoint (for LLM reasoning)

### 1. Clone & Configure

```bash
git clone https://github.com/qd-maker/graph-rag-qa.git
cd graph-rag-qa

# Backend config
cp .env.example .env
# Edit .env and set:
#   OPENAI_API_BASE=https://api.openai.com/v1
#   OPENAI_API_KEY=your_key
#   REASONING_MODEL=gpt-4o-mini

# Frontend config (optional, for local dev)
cd frontend
cp .env.local.example .env.local
```

### 2. Run with Docker Compose

```bash
docker-compose up --build
```

- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- API docs: http://localhost:8000/docs

### 3. Local Development

**Backend:**
```bash
pip install -r requirements.txt
uvicorn app.main:app --reload
```

**Frontend:**
```bash
cd frontend
npm install
npm run dev
```

## 📊 Evaluation

Run the evaluation script to compare GraphRAG vs Vector RAG:

```bash
pip install httpx
python eval.py --api http://localhost:8000 --output results.json
```

Metrics:
- Success rate
- Keyword accuracy (answer contains expected entities)
- Average latency
- Win/loss/tie counts

## 🧪 Example Questions

- "Who is the CEO of Tesla and where did they go to university?"
- "What country is the Eiffel Tower in and what is its capital?"
- "Who founded Apple and what city were they born in?"
- "What language is spoken in the country where the Amazon river originates?"

## 🛠️ Tech Stack

**Backend:**
- FastAPI 0.116
- SPARQLWrapper 2.0 (Wikidata queries)
- sentence-transformers 3.4 (embeddings)
- FAISS 1.11 (vector search)
- networkx 3.4 (graph traversal)
- httpx 0.28 (LLM API calls)

**Frontend:**
- Next.js 16.2 (App Router)
- TypeScript
- Tailwind CSS
- Framer Motion (animations)
- Lucide React (icons)

## 📁 Project Structure

```
graph-rag-qa/
├── app/
│   ├── api/
│   │   ├── health.py          # Health check endpoint
│   │   ├── query.py           # GraphRAG endpoint
│   │   └── baseline.py        # Vector RAG endpoint
│   ├── models/                # Pydantic models
│   ├── services/
│   │   ├── wikidata.py        # Wikidata SPARQL wrapper
│   │   ├── reasoning.py       # Multi-hop reasoning engine
│   │   └── vector_retrieval.py # Vector RAG service
│   ├── utils/                 # Config, logging
│   └── main.py                # FastAPI app
├── frontend/
│   ├── app/
│   │   ├── page.tsx           # Main UI component
│   │   ├── layout.tsx         # Root layout
│   │   └── globals.css        # Styles (glassmorphic theme)
│   ├── Dockerfile
│   └── next.config.js
├── eval.py                    # Evaluation script
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
└── README.md
```

## 🎨 UI Design

- **Visual style**: Deep space black background with animated gradient orbs (blue → purple → cyan)
- **Glass cards**: Backdrop blur + semi-transparent borders
- **Reasoning path**: Horizontal timeline with animated node connections
- **Typewriter effect**: Answer text streams in character by character
- **Mode toggle**: Switch between GraphRAG and Vector RAG in real-time

## 🔧 API Endpoints

### POST /api/query
GraphRAG multi-hop reasoning.

**Request:**
```json
{
  "question": "Who is the CEO of Tesla and where did they go to university?"
}
```

**Response:**
```json
{
  "question": "...",
  "answer": "Elon Musk is the CEO of Tesla. He attended the University of Pennsylvania.",
  "steps": [
    {
      "entity_id": "Q478214",
      "entity_label": "Tesla, Inc.",
      "relation": "chief executive officer",
      "next_entity_id": "Q317521",
      "next_entity_label": "Elon Musk"
    },
    {
      "entity_id": "Q317521",
      "entity_label": "Elon Musk",
      "relation": "educated at",
      "next_entity_id": "Q49117",
      "next_entity_label": "University of Pennsylvania"
    }
  ],
  "success": true,
  "hops_count": 2
}
```

### POST /api/baseline/query
Vector RAG baseline.

**Request:**
```json
{
  "question": "Who is the CEO of Tesla?"
}
```

**Response:**
```json
{
  "question": "...",
  "answer": "Elon Musk",
  "retrieved_entities": [
    {
      "entity_id": "Q478214",
      "label": "Tesla, Inc.",
      "description": "American electric vehicle manufacturer",
      "score": 0.89
    }
  ],
  "success": true
}
```

## 📝 License

MIT

## 🙏 Acknowledgments

- Wikidata for the public knowledge graph
- Anthropic for Claude (used in reasoning steps)
- Next.js team for the excellent framework
