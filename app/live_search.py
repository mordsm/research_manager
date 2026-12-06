from __future__ import annotations

import json
import re
import subprocess
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen


PUBMED_ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PUBMED_ESUMMARY_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
PUBMED_EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
CLINICALTRIALS_URL = "https://clinicaltrials.gov/api/v2/studies"
EUROPE_PMC_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"

SYNONYM_REPLACEMENTS = {
    "specificly": "specifically",
    "sjogren": "Sjogren syndrome",
    "sjogren's": "Sjogren syndrome",
    "dietand": "diet and",
}

CAUSE_TERMS = "risk factors OR etiology OR environmental exposure OR diet OR lifestyle"
HEBREW_QUERY_HINTS = {
    "\u05d0\u05d5\u05d8\u05d5\u05d0\u05d9\u05de": "autoimmune diseases",
    "\u05e1\u05d9\u05d5\u05d2\u05e8\u05df": "Sjogren syndrome",
    "\u05e9\u05d2\u05e8\u05df": "Sjogren syndrome",
    "\u05e1\u05d9\u05d1\u05d5\u05ea": CAUSE_TERMS,
    "\u05d2\u05d5\u05e8\u05de\u05d9\u05dd": CAUSE_TERMS,
    "\u05de\u05d7\u05e7\u05e8\u05d9\u05dd": "review",
}

def live_medical_search(question: str, max_results: int = 5, timeout: float = 12.0) -> list[dict[str, Any]]:
    errors: list[str] = []
    results: list[dict[str, Any]] = []
    for query in build_query_variants(question):
        if len(results) >= max_results * 2:
            break
        try:
            results.extend(search_pubmed(query, max_results=max_results, timeout=timeout))
        except Exception as exc:
            errors.append(f"PubMed failed for {query!r}: {exc}")
        try:
            results.extend(search_clinical_trials(query, max_results=max_results, timeout=timeout))
        except Exception as exc:
            errors.append(f"ClinicalTrials.gov failed for {query!r}: {exc}")

    deduped = dedupe_results(results)
    if errors and not deduped:
        raise RuntimeError("; ".join(errors))
    return deduped[: max_results * 2]


def normalize_query(question: str) -> str:
    normalized = question.strip()
    for typo, replacement in SYNONYM_REPLACEMENTS.items():
        normalized = re.sub(rf"\b{re.escape(typo)}\b", replacement, normalized, flags=re.IGNORECASE)
    normalized = normalized.replace("+", " ")
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized


def build_query_variants(question: str) -> list[str]:
    normalized = normalize_query(question)
    variants = [normalized]
    lower = normalized.lower()
    inferred_terms = [term for hint, term in HEBREW_QUERY_HINTS.items() if hint in normalized]
    if inferred_terms:
        variants.append(" ".join(dict.fromkeys(inferred_terms)))
    if "autoimmune diseases" in inferred_terms and "Sjogren syndrome" in inferred_terms:
        variants.append(f"Sjogren syndrome autoimmune diseases ({CAUSE_TERMS})")
    if "autoimmune" in lower:
        variants.append(f"autoimmune diseases ({CAUSE_TERMS})")
        variants.append("autoimmune diseases environmental triggers infection smoking pollution")
        variants.append("autoimmune diseases inflammation cytokines treatment disease activity")
    if "sjogren" in lower:
        variants.append(f"Sjogren syndrome ({CAUSE_TERMS})")
        variants.append("Sjogren syndrome diet lifestyle environmental exposure")
        variants.append("Sjogren syndrome environmental triggers infection smoking pollution")
        variants.append("Sjogren syndrome inflammation cytokines treatment disease activity")
    if "cancer" in lower or "tumor" in lower or "tumour" in lower:
        variants.append("cancer inflammation anti-inflammatory treatment tumor microenvironment")
        variants.append("chronic inflammation cancer prevention treatment clinical review")
    if "parkinson" in lower:
        variants.append(f"Parkinson disease ({CAUSE_TERMS})")
    return list(dict.fromkeys(variants))


def dedupe_results(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    deduped: list[dict[str, Any]] = []
    for result in results:
        keys = {result["source_id"]}
        if result.get("pmid"):
            keys.add(f"pmid:{result['pmid']}")
        if result.get("nct_id"):
            keys.add(f"nct:{result['nct_id']}")
        if keys & seen:
            continue
        seen.update(keys)
        deduped.append(result)
    return deduped


def search_autoimmune_course(
    queries: list[str],
    per_query: int = 2,
    timeout: float = 12.0,
) -> tuple[list[dict[str, Any]], list[str], list[str]]:
    errors: list[str] = []
    results: list[dict[str, Any]] = []
    executed: list[str] = []
    for index, query in enumerate(queries):
        executed.append(query)
        searchers = [search_pubmed, search_clinical_trials]
        if index == 0:
            searchers.append(search_europe_pmc)
        for searcher in searchers:
            try:
                results.extend(searcher(query, max_results=per_query, timeout=timeout))
            except Exception as exc:
                errors.append(f"{searcher.__name__} failed for {query!r}: {exc}")
    deduped = dedupe_results(results)
    if errors and not deduped:
        raise RuntimeError("; ".join(errors))
    return deduped, executed, errors


def _get_json(url: str, timeout: float) -> dict[str, Any]:
    completed = subprocess.run(
        ["curl.exe", "-L", "-sS", "--max-time", str(int(timeout)), "-A", "research-manager/0.1", url],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return json.loads(completed.stdout)


def _get_text(url: str, timeout: float) -> str:
    completed = subprocess.run(
        ["curl.exe", "-L", "-sS", "--max-time", str(int(timeout)), "-A", "research-manager/0.1", url],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return completed.stdout

def fetch_pubmed_abstracts(pmids: list[str], timeout: float) -> dict[str, str]:
    if not pmids:
        return {}
    params = urlencode({"db": "pubmed", "id": ",".join(pmids), "retmode": "xml"})
    xml_text = _get_text(f"{PUBMED_EFETCH_URL}?{params}", timeout)
    root = ET.fromstring(xml_text)
    abstracts: dict[str, str] = {}
    for article in root.findall(".//PubmedArticle"):
        pmid_el = article.find(".//MedlineCitation/PMID")
        if pmid_el is None or not pmid_el.text:
            continue
        parts = ["".join(node.itertext()).strip() for node in article.findall(".//Abstract/AbstractText")]
        abstract = " ".join(part for part in parts if part)
        if abstract:
            abstracts[pmid_el.text] = re.sub(r"\s+", " ", abstract)
    return abstracts

def summarize_pubmed_record(title: str, abstract: str) -> str:
    text = abstract.strip() or title.strip()
    if not text:
        return "live PubMed record retrieved, but no summary text was available"
    return text[:360].rstrip() + ("..." if len(text) > 360 else "")

def search_pubmed(question: str, max_results: int, timeout: float) -> list[dict[str, Any]]:
    search_params = urlencode({"db": "pubmed", "term": question, "retmode": "json", "retmax": max_results})
    search_payload = _get_json(f"{PUBMED_ESEARCH_URL}?{search_params}", timeout)
    pmids = search_payload.get("esearchresult", {}).get("idlist", [])
    if not pmids:
        return []

    summary_params = urlencode({"db": "pubmed", "id": ",".join(pmids), "retmode": "json"})
    summary_payload = _get_json(f"{PUBMED_ESUMMARY_URL}?{summary_params}", timeout)
    summaries = summary_payload.get("result", {})
    abstracts = fetch_pubmed_abstracts(pmids, timeout)

    records: list[dict[str, Any]] = []
    for pmid in pmids:
        item = summaries.get(pmid, {})
        title = item.get("title") or "Untitled PubMed record"
        authors = [author.get("name", "UNKNOWN") for author in item.get("authors", [])[:6]]
        pubdate = item.get("pubdate", "UNKNOWN")
        year = pubdate[:4] if pubdate else "UNKNOWN"
        journal = item.get("fulljournalname") or item.get("source") or "UNKNOWN"
        records.append(
            {
                "source_id": f"pubmed_{pmid}",
                "database": "PubMed",
                "title": title,
                "citation": f"{title} {journal}. {pubdate}. PMID:{pmid}",
                "authors": authors,
                "year": year,
                "journal": journal,
                "study_type": item.get("pubtype", ["PubMed record"])[0],
                "abstract": abstracts.get(pmid, "PubMed summary metadata was retrieved live, but no abstract was available."),
                "directness": "DIRECT",
                "result": summarize_pubmed_record(title, abstracts.get(pmid, "")),
                "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                "pmid": pmid,
                "fulltext_available": False,
            }
        )
    return records


def search_europe_pmc(question: str, max_results: int, timeout: float) -> list[dict[str, Any]]:
    params = urlencode({"query": question, "format": "json", "pageSize": max_results, "resultType": "core"})
    payload = _get_json(f"{EUROPE_PMC_URL}?{params}", timeout)
    hits = payload.get("resultList", {}).get("result", [])
    if isinstance(hits, dict):
        hits = [hits]
    records: list[dict[str, Any]] = []
    for hit in hits:
        pmid = str(hit.get("pmid") or "")
        record_id = pmid or str(hit.get("id") or "UNKNOWN")
        title = hit.get("title") or "Untitled Europe PMC record"
        year = str(hit.get("pubYear") or "UNKNOWN")
        doi = hit.get("doi") or ""
        open_access = str(hit.get("isOpenAccess", "")).upper() == "Y"
        journal = "UNKNOWN"
        journal_info = hit.get("journalInfo") or {}
        if isinstance(journal_info, dict):
            journal_title = (journal_info.get("journal") or {}).get("title")
            if journal_title:
                journal = journal_title
        abstract = hit.get("abstractText") or "Europe PMC metadata was retrieved, but no abstract was available."
        records.append(
            {
                "source_id": f"europepmc_{record_id}",
                "database": "Europe PMC",
                "title": title,
                "citation": f"{title} {journal}. {year}. {('PMID:' + pmid) if pmid else ('DOI:' + doi if doi else record_id)}",
                "authors": [hit.get("authorString", "UNKNOWN")],
                "year": year,
                "journal": journal,
                "study_type": hit.get("pubType") or "Europe PMC record",
                "abstract": re.sub(r"\s+", " ", abstract)[:1200],
                "directness": "INDIRECT",
                "result": summarize_pubmed_record(title, abstract if isinstance(abstract, str) else ""),
                "url": f"https://europepmc.org/article/MED/{pmid}" if pmid else f"https://europepmc.org/search?query={record_id}",
                "pmid": pmid,
                "doi": doi,
                "fulltext_available": open_access,
            }
        )
    return records


def search_clinical_trials(question: str, max_results: int, timeout: float) -> list[dict[str, Any]]:
    params = urlencode({"query.term": question, "pageSize": max_results, "format": "json"})
    payload = _get_json(f"{CLINICALTRIALS_URL}?{params}", timeout)
    records: list[dict[str, Any]] = []
    for study in payload.get("studies", []):
        protocol = study.get("protocolSection", {})
        identification = protocol.get("identificationModule", {})
        status = protocol.get("statusModule", {})
        design = protocol.get("designModule", {})
        conditions = protocol.get("conditionsModule", {})
        nct_id = identification.get("nctId", "UNKNOWN")
        title = identification.get("briefTitle") or identification.get("officialTitle") or "Untitled clinical trial"
        phase_list = design.get("phases", [])
        records.append(
            {
                "source_id": f"clinicaltrials_{nct_id}",
                "database": "ClinicalTrials.gov",
                "title": title,
                "citation": f"{title}. ClinicalTrials.gov {nct_id}.",
                "authors": ["ClinicalTrials.gov registry"],
                "year": status.get("startDateStruct", {}).get("date", "UNKNOWN")[:4],
                "study_type": design.get("studyType", "registered clinical trial"),
                "abstract": "; ".join(conditions.get("conditions", [])) or "Live clinical trial registry metadata was retrieved.",
                "directness": "INDIRECT",
                "result": f"registry status: {status.get('overallStatus', 'UNKNOWN')}; phase: {', '.join(phase_list) if phase_list else 'UNKNOWN'}",
                "url": f"https://clinicaltrials.gov/study/{nct_id}",
                "nct_id": nct_id,
                "fulltext_available": False,
            }
        )
    return records
