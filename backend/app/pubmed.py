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

    time.sleep(0.4)

    resp = requests.get(f"{EUTILS_BASE}/esearch.fcgi", params=params, timeout=TIMEOUT)
    resp.raise_for_status()
    data = resp.json()
    return data.get("esearchresult", {}).get("idlist", [])


def check_pmc_availability(pmids: List[str]) -> Dict[str, bool]:
    """
    Check which PMIDs have free full text in PubMed Central.
    Returns a dict of pmid -> has_pmc_fulltext.
    """
    if not pmids:
        return {}

    params = {
        **_base_params(),
        "dbfrom": "pubmed",
        "db": "pmc",
        "id": ",".join(pmids),
        "retmode": "json",
    }

    time.sleep(0.4)

    try:
        resp = requests.get(f"{EUTILS_BASE}/elink.fcgi", params=params, timeout=TIMEOUT)
        resp.raise_for_status()
        data = resp.json()

        result = {pmid: False for pmid in pmids}
        linksets = data.get("linksets", [])
        for linkset in linksets:
            pmid = str(linkset.get("ids", [""])[0]) if linkset.get("ids") else ""
            links = linkset.get("linksetdbs", [])
            if links and any(link.get("linkname") == "pubmed_pmc" for link in links):
                if pmid in result:
                    result[pmid] = True
        return result
    except Exception:
        return {pmid: False for pmid in pmids}


def _text(element) -> str:
    if element is None:
        return ""
    return " ".join("".join(element.itertext()).split())


def _parse_article(article: ET.Element) -> Dict[str, str]:
    pmid = _text(article.find(".//PMID"))
    title = _text(article.find(".//ArticleTitle")) or "Untitled"
    journal = _text(article.find(".//Journal/Title")) or "Unknown journal"

    abstract_parts = []
    for abs_elem in article.findall(".//Abstract/AbstractText"):
        text = _text(abs_elem)
        if text:
            label = abs_elem.attrib.get("Label") or abs_elem.attrib.get("NlmCategory")
            abstract_parts.append(f"{label}: {text}" if label else text)
    abstract = "\n".join(abstract_parts) or "No abstract available."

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
        "has_pmc": False,
    }


def fetch_abstracts(pmids: List[str]) -> List[Dict[str, str]]:
    """Fetch title, abstract, year, etc. for a list of PMIDs, plus PMC availability."""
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

    # Check which have PMC full text
    pmc_status = check_pmc_availability(pmids)
    for study in studies:
        study["has_pmc"] = pmc_status.get(study["pmid"], False)

    by_pmid = {s["pmid"]: s for s in studies}
    return [by_pmid[pmid] for pmid in pmids if pmid in by_pmid]