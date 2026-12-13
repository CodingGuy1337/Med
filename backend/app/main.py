"""
FastAPI backend for the health/science research assistant.

Flow:
1. User sends a question.
2. We decide whether we need a new PubMed search or can answer from existing papers.
3. If new search → generate queries → fetch papers (with PMC availability).
4. Answer the question, then quote and cite supporting research.
5. Suggest an opposing-view query or better research direction.
6. Store the papers so follow-up questions can use them.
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

load_dotenv()

app = FastAPI(title="Research Assistant API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_BASE_URL"),
)

session: Dict[str, Any] = {
    "papers": [],
    "history": [],
}


class Question(BaseModel):
    question: str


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
    return [user_question]


def needs_new_search(user_question: str, papers: List[Dict]) -> bool:
    """Ask Grok whether the current papers are sufficient."""
    if not papers:
        return True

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
        return True


def suggest_opposing_or_better(user_question: str, papers: List[Dict]) -> Dict[str, str]:
    """
    Generate a suggestion for opposing research or a better direction.
    Returns {"type": "opposing"|"better_direction", "suggestion": "...", "query": "..."}
    """
    if not papers:
        return {
            "type": "better_direction",
            "suggestion": "Try rephrasing with more specific terms or a clearer population/outcome.",
            "query": user_question,
        }

    titles = "\n".join(f"- {p.get('title', '')}" for p in papers[:5])

    prompt = f"""The user asked: "{user_question}"

We found these papers:
{titles}

Suggest ONE of the following:
1. An "opposing" PubMed query that would surface contrasting or null findings, OR
2. A "better_direction" if the original question was too vague or off-target.

Return ONLY valid JSON:
{{
  "type": "opposing" or "better_direction",
  "suggestion": "One sentence explaining the suggestion",
  "query": "A ready-to-use PubMed search query"
}}"""

    resp = client.chat.completions.create(
        model=os.getenv("OPENAI_MODEL", "grok-4.3"),
        messages=[{"role": "user", "content": prompt}],
        temperature=0.4,
        response_format={"type": "json_object"},
    )
    try:
        return json.loads(resp.choices[0].message.content)
    except Exception:
        return {
            "type": "opposing",
            "suggestion": "Search for studies that found no effect or opposite results.",
            "query": f"{user_question} null OR no effect OR opposite",
        }


def answer_with_evidence(user_question: str, papers: List[Dict]) -> str:
    """
    Answer the user's question first, then quote and cite supporting research.
    """
    if not papers:
        return "I don't have any research papers loaded yet. Ask a health or science question to get started."

    context_parts = []
    for i, p in enumerate(papers[:6], 1):
        pmc_note = " [PMC full text available]" if p.get("has_pmc") else ""
        context_parts.append(
            f"[{i}] {p.get('title', 'Untitled')} ({p.get('year', 'n.d.')}){pmc_note}\n"
            f"Journal: {p.get('journal', '')}\n"
            f"PMID: {p.get('pmid', '')}\n"
            f"Abstract: {p.get('abstract', 'No abstract')[:900]}"
        )
    context = "\n\n".join(context_parts)

    prompt = f"""You are a careful research assistant. Answer the user's question using the papers below.

Research papers:
{context}

User question: {user_question}

Instructions:
1. First, directly answer the question in plain English (2-5 sentences). Mention different findings if the papers disagree.
2. Then, under a "Supporting evidence" heading, quote or closely paraphrase key statements from the abstracts and cite them.
   - Use the format: "[quote or paraphrase]" — [1] or [2], etc.
   - Include the most relevant data or conclusions.
3. End with a short "Sources" list:
   [1] Title. Journal. Year. PMID: xxxxx
   [2] ...

Be accurate. Do not invent numbers or findings that are not in the abstracts."""

    resp = client.chat.completions.create(
        model=os.getenv("OPENAI_MODEL", "grok-4.3"),
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
    )
    return resp.choices[0].message.content.strip()


@app.post("/analyze")
async def analyze(q: Question):
    try:
        user_question = q.question.strip()
        if not user_question:
            raise HTTPException(status_code=400, detail="Question cannot be empty")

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
                    pmc_count = sum(1 for p in papers if p.get("has_pmc"))
                    print(f"Papers with PMC full text: {pmc_count}")
                    session["papers"] = papers
                except Exception as e:
                    print(f"Fetch error: {e}")
                    session["papers"] = []
            else:
                print("No PMIDs found")
                session["papers"] = []

        answer = answer_with_evidence(user_question, session["papers"])

        # New: suggest opposing research or better direction
        suggestion = suggest_opposing_or_better(user_question, session["papers"])

        session["history"].append({"role": "user", "content": user_question})
        session["history"].append({"role": "assistant", "content": answer})

        return {
            "answer": answer,
            "did_new_search": do_search,
            "generated_queries": generated_queries,
            "papers_loaded": len(session["papers"]),
            "pmc_available": sum(1 for p in session["papers"] if p.get("has_pmc")),
            "suggestion": suggestion,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))