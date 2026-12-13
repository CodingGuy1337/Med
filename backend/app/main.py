"""
FastAPI backend for the health/science research assistant.

Flow:
1. User sends a question.
2. We decide whether we need a new PubMed search or can answer from existing papers.
3. If new search → generate queries → (later) fetch papers.
4. Answer the question using the available evidence, noting different viewpoints.
5. Store the papers so follow-up questions can use them.
"""

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from openai import OpenAI
import os
from dotenv import load_dotenv
import json
from typing import List, Dict, Any
from app.pubmed import search_pubmed, fetch_abstracts

# Load environment variables from .env
load_dotenv()

app = FastAPI(title="Research Assistant API")

# Allow the Next.js frontend (running on localhost:3000) to call us
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Grok client (OpenAI-compatible)
client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)

# ---------------------------------------------------------------------------
# In-memory session store
# In a real app you would use a database or Redis.
# For the MVP we keep the latest papers and a short conversation history.
# ---------------------------------------------------------------------------
session: Dict[str, Any] = {
    "papers": [],          # list of paper dicts from the last search
    "history": [],         # list of {"role": "user"/"assistant", "content": "..."}
}


# ---------------------------------------------------------------------------
# Request model
# ---------------------------------------------------------------------------
class Question(BaseModel):
    question: str


# ---------------------------------------------------------------------------
# Helper: ask Grok to generate PubMed queries
# ---------------------------------------------------------------------------
def generate_pubmed_queries(user_question: str) -> List[str]:
    """Turn a natural-language question into 1-3 PubMed keyword queries."""
    prompt = f"""Convert the following health/science question into 1-3 concise PubMed search queries.
Use keywords and standard biomedical terms. Expand abbreviations. Drop filler words.
Return ONLY a JSON list of strings.

Question: {user_question}"""

    resp = client.chat.completions.create(
        model=os.getenv("OPENAI_MODEL", "grok-4.3"),
        messages=[{"role": "user", "content": prompt}],
        temperature=0.2,
    )
    text = resp.choices[0].message.content.strip()
    try:
        queries = json.loads(text)
        if isinstance(queries, list):
            return [q for q in queries if isinstance(q, str)][:3]
    except json.JSONDecodeError:
        pass
    return [user_question]  # fallback


# ---------------------------------------------------------------------------
# Helper: decide if we need a new search or can answer from existing papers
# ---------------------------------------------------------------------------
def needs_new_search(user_question: str, papers: List[Dict]) -> bool:
    """
    Ask Grok whether the current papers are sufficient to answer the question.
    Returns True if a new PubMed search should be run.
    """
    if not papers:
        return True  # no papers yet → must search

    paper_summaries = "\n".join(
        f"- {p.get('title', 'Untitled')} ({p.get('year', '')})" for p in papers[:8]
    )

    prompt = f"""You are helping decide whether existing research papers are enough.

Existing papers:
{paper_summaries}

New user question: {user_question}

Can the question be answered reasonably well from the papers above?
Reply with ONLY valid JSON: {{"new_search": true}} or {{"new_search": false}}"""

    resp = client.chat.completions.create(
        model=os.getenv("OPENAI_MODEL", "grok-4.3"),
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,
        response_format={"type": "json_object"},
    )
    try:
        decision = json.loads(resp.choices[0].message.content)
        return decision.get("new_search", True)
    except Exception:
        return True  # default to searching if unsure


# ---------------------------------------------------------------------------
# Helper: generate the final answer using available papers
# ---------------------------------------------------------------------------
def answer_with_evidence(user_question: str, papers: List[Dict]) -> str:
    """
    Ask Grok to answer the question using the retrieved papers.
    It should mention different findings / schools of thought when they exist.
    """
    if not papers:
        return "I don't have any research papers loaded yet. Ask a health or science question to get started."

    # Build a compact context from the papers
    context_parts = []
    for i, p in enumerate(papers[:6], 1):
        context_parts.append(
            f"Paper {i}: {p.get('title', 'Untitled')} ({p.get('year', 'n.d.')})\n"
            f"Abstract: {p.get('abstract', 'No abstract')[:800]}"
        )
    context = "\n\n".join(context_parts)

    prompt = f"""You are a careful research assistant. Answer the user's question using the papers below.

Papers:
{context}

User question: {user_question}

Instructions:
- Base your answer on the evidence in the papers.
- If the papers show different findings or schools of thought, mention them.
- Be clear and use plain English.
- Cite papers by number (e.g. Paper 1, Paper 2) when you refer to them.
- If the papers don't contain enough information, say so."""

    resp = client.chat.completions.create(
        model=os.getenv("OPENAI_MODEL", "grok-4.3"),
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
    )
    return resp.choices[0].message.content.strip()


# ---------------------------------------------------------------------------
# Main endpoint
# ---------------------------------------------------------------------------
@app.post("/analyze")
async def analyze(q: Question):
    """
    Main chat endpoint.

    1. Decide if we need a fresh PubMed search.
    2. (Placeholder) If yes, generate queries. Real PubMed fetch comes next.
    3. Answer using whatever papers we currently have.
    4. Save the turn in history.
    """
    try:
        user_question = q.question.strip()
        if not user_question:
            raise HTTPException(status_code=400, detail="Question cannot be empty")

        # Decide whether a new search is required
        do_search = needs_new_search(user_question, session["papers"])

        generated_queries = []
        if do_search:
            print("=== NEW SEARCH TRIGGERED ===")
            generated_queries = generate_pubmed_queries(user_question)
            print("Generated queries:", generated_queries)

            all_pmids = []
            for query in generated_queries:
                try:
                    pmids = search_pubmed(query, max_results=5)
                    print(f"Query '{query}' returned PMIDs: {pmids}")
                    all_pmids.extend(pmids)
                except Exception as e:
                    print(f"Search error for '{query}': {e}")

            unique_pmids = list(dict.fromkeys(all_pmids))[:8]
            print("Unique PMIDs to fetch:", unique_pmids)

            if unique_pmids:
                try:
                    papers = fetch_abstracts(unique_pmids)
                    print(f"Successfully fetched {len(papers)} papers")
                    session["papers"] = papers
                except Exception as e:
                    print(f"Fetch error: {e}")
                    session["papers"] = []
            else:
                print("No PMIDs found — papers list cleared")
                session["papers"] = []
        # Generate the answer (will be limited until papers are actually fetched)
        answer = answer_with_evidence(user_question, session["papers"])

        # Store the exchange
        session["history"].append({"role": "user", "content": user_question})
        session["history"].append({"role": "assistant", "content": answer})

        return {
            "answer": answer,
            "did_new_search": do_search,
            "generated_queries": generated_queries,
            "papers_loaded": len(session["papers"]),
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))