"""PubMed search and abstract fetching via NCBI E-utilities."""

import os
import time
import xml.etree.ElementTree as ET
from typing import List, Dict, Any

import requests

EUTILS_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
TIMEOUT = 30


def _base_params() -> dict:
    params = {"tool": "research_assistant"}
    email = os.getenv("NCBI_EMAIL")
    api_key = os.getenv("NCBI_API_KEY")
    if email:
        params["email"] = email
    if api_key:
        params["api_key"] = api_key
    return params


def search_pubmed(query: str, max_results: int = 5) -> List[str]:
    """Return a list of PMIDs for a query."""
    if not query.strip():
        return []

    params = {
        **_base_params(),
        "db": "pubmed",
        "term": query,
        "retmax": str(max_results),
        "retmode": "json",
        "sort": "relevance",
    }

    # Be nice to NCBI
    time.sleep(0.4)

    resp = requests.get(f"{EUTILS_BASE}/esearch.fcgi", params=params, timeout=TIMEOUT)
    resp.raise_for_status()
    data = resp.json()
    return data.get("esearchresult", {}).get("idlist", [])


def _text(element) -> str:
    if element is None:
        return ""
    return " ".join("".join(element.itertext()).split())


def _parse_article(article: ET.Element) -> Dict[str, str]:
    pmid = _text(article.find(".//PMID"))
    title = _text(article.find(".//ArticleTitle")) or "Untitled"
    journal = _text(article.find(".//Journal/Title")) or "Unknown journal"

    # Abstract (handles structured abstracts)
    abstract_parts = []
    for abs_elem in article.findall(".//Abstract/AbstractText"):
        text = _text(abs_elem)
        if text:
            label = abs_elem.attrib.get("Label") or abs_elem.attrib.get("NlmCategory")
            abstract_parts.append(f"{label}: {text}" if label else text)
    abstract = "\n".join(abstract_parts) or "No abstract available."

    # Year
    year = _text(article.find(".//PubDate/Year"))
    if not year:
        medline = _text(article.find(".//PubDate/MedlineDate"))
        year = medline[:4] if medline else ""

    return {
        "pmid": pmid,
        "title": title,
        "year": year or "n.d.",
        "journal": journal,
        "abstract": abstract,
        "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else "",
    }


def fetch_abstracts(pmids: List[str]) -> List[Dict[str, str]]:
    """Fetch title, abstract, year, etc. for a list of PMIDs."""
    if not pmids:
        return []

    params = {
        **_base_params(),
        "db": "pubmed",
        "id": ",".join(pmids),
        "retmode": "xml",
    }

    time.sleep(0.4)

    resp = requests.get(f"{EUTILS_BASE}/efetch.fcgi", params=params, timeout=TIMEOUT)
    resp.raise_for_status()
    root = ET.fromstring(resp.content)

    studies = [_parse_article(art) for art in root.findall(".//PubmedArticle")]

    # Preserve original PMID order
    by_pmid = {s["pmid"]: s for s in studies}
    return [by_pmid[pmid] for pmid in pmids if pmid in by_pmid]