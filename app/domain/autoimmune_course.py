from __future__ import annotations

import re
from typing import Any

from app.schemas.research import EvidenceStrength, ResearchState, StudyRecord


PRIMARY_QUESTION = (
    "Is there human evidence that a non-pharmacological intervention meaningfully and durably "
    "changes the course of Sjögren's disease, or of another autoimmune disease? "
    "Start with Sjögren's and expand only when the findings justify it."
)

SECONDARY_QUESTIONS = [
    "Was symptom relief found, including dryness, fatigue, pain, and function?",
    "Was the change a durable shift in disease course, a short-term change in disease activity, a laboratory marker, or symptom relief?",
    "For Sjögren's, what happened to systemic activity (ESSDAI), symptoms (ESSPRI), and gland function?",
    "Which completed trials have no public results, and which papers were corrected or retracted?",
    "When a finding comes from another autoimmune disease, what still has to be shown directly in Sjögren's?",
]

SEARCH_DOMAINS = [
    "PubMed",
    "Europe PMC",
    "Cochrane Library",
    "ClinicalTrials.gov",
]

INCLUSION_CRITERIA = [
    "Human study of a non-pharmacological intervention",
    "Population, study type, sample size, comparator, intervention form, concomitant treatment, outcome, follow-up, and reported adverse events are recorded or explicitly marked unknown",
    "Traceable PMID, DOI, NCT ID, or official registry URL",
    "Each fasting type is recorded separately: intermittent fasting, fasting-mimicking diet, and water fasting",
    "Vagus-nerve evidence is recorded separately for an implant, external ear stimulation, and a behavioral practice",
    "An isolated or concentrated substance is not treated as evidence about the food it came from",
]

EXCLUSION_CRITERIA = [
    "Drug-only trials as evidence for a non-drug intervention",
    "Animal, in-vitro, or personal testimony treated as direct evidence of a change in disease course",
    "A second paper from the same trial counted as an independent study",
    "Unverified anecdotes used as proof that the disease course changed",
]

QUALITY_CRITERIA = [
    "Prefer controlled human studies and systematic reviews",
    "Label observational studies, case reports, animal studies, and personal testimony by type",
    "Keep durable disease-course change, short-term activity change, laboratory markers, and symptom relief apart",
    "A finding from another disease needs a reason to check it in Sjögren's and still needs direct Sjögren's evidence",
    "Funding is recorded when known and marked unknown when it is not",
    "Retraction and correction status is marked unknown until it is checked",
]

BRANCHES = [
    (
        "Diet, food avoidance, and separate fasting types",
        "Search food choice, food avoidance, intermittent fasting, fasting-mimicking diet, and water fasting as separate interventions. Record what each study actually did.",
    ),
    (
        "Exercise, behavioral interventions, and medical hypnosis",
        "Record the outcomes that were measured and how long follow-up lasted.",
    ),
    (
        "Food components, supplements, and isolated natural substances",
        "Record whether the intervention was a food, a food component, a supplement, or an isolated or concentrated substance. Do not transfer an isolate result to the source food.",
    ),
    (
        "Vagus nerve stimulation by modality",
        "Keep implanted stimulation, external ear stimulation, and behavioral practices that are only proposed to affect the nerve separate.",
    ),
    (
        "Case reports, observations, and checked personal or folk claims",
        "Use these to form hypotheses and to find studies. State their limits, and do not treat them as a change in disease course.",
    ),
    (
        "Transfer from other autoimmune diseases",
        "If a non-drug finding appears in another autoimmune disease, state why it is worth checking in Sjögren's and what direct evidence is still missing.",
    ),
]

HYPOTHESES = [
    "A dietary pattern, a specific food avoidance, or one named fasting method durably changes the course of Sjögren's disease in humans.",
    "Exercise, a behavioral intervention, or medical hypnosis durably changes the course of Sjögren's disease in humans.",
    "A food component, supplement, or isolated natural substance durably changes the course of Sjögren's disease in humans, without assuming the same result for the source food.",
    "Implanted vagus stimulation, external ear stimulation, or a behavioral vagus practice durably changes the course of Sjögren's disease, and those three modalities are not interchangeable.",
    "A non-pharmacological intervention can relieve dryness, fatigue, pain, or function without changing the disease course.",
]

ALTERNATIVE_EXPLANATIONS = [
    "Natural fluctuation in the disease",
    "A drug treatment given at the same time",
    "Another lifestyle change that was not the intervention under study",
    "Differences between the groups being compared",
]

COURSE_QUERIES = [
    "Sjogren syndrome (diet OR nutrition OR food avoidance)",
    "Sjogren syndrome intermittent fasting",
    "Sjogren syndrome fasting-mimicking diet",
    "Sjogren syndrome (water fast OR water fasting)",
    "Sjogren syndrome (exercise OR physical activity OR hypnosis)",
    "Sjogren syndrome (supplement OR vitamin OR probiotic OR herbal OR extract)",
    "Sjogren syndrome (vagus nerve stimulation OR vagus nerve implant)",
    "Sjogren syndrome (transcutaneous vagus OR auricular vagus)",
    "Sjogren syndrome (ESSDAI OR ESSPRI OR salivary flow OR lacrimal)",
]

COCHRANE_QUERY = "Sjogren syndrome non-pharmacological OR diet OR exercise OR vagus OR fasting OR supplement"
COCHRANE_SEARCH_URL = "https://www.cochranelibrary.com/en/search?searchBy=1&q=Sjogren%20syndrome"

OPEN_QUESTIONS = [
    "Which non-drug interventions have controlled human studies in Sjögren's that report ESSDAI, ESSPRI, and gland function, with follow-up long enough to judge a durable change in course?",
    "Do intermittent fasting, a fasting-mimicking diet, and water fasting each have their own human data, or were different fasting methods combined?",
    "Which isolated-substance results are being asked to stand in for a food, and which foods have been studied directly?",
    "Do implanted vagus stimulation, external ear stimulation, and behavioral practices show different effects?",
    "Which completed trials have no posted results, and which relevant papers have a correction, expression of concern, or retraction?",
    "For any promising finding in another autoimmune disease, what direct Sjögren's study is still missing?",
]


def question_requests_autoimmune_course(question: str) -> bool:
    lowered = question.lower()
    mentions_disease = any(
        token in lowered or token in question
        for token in ("sjogren", "sjögren", "שיוגרן", "סיוגרן", "autoimmune", "אוטואימ")
    )
    mentions_course = any(
        token in lowered or token in question
        for token in (
            "disease course",
            "disease-modifying",
            "non-pharmac",
            "nonpharmac",
            "non pharmacological",
            "מהלך",
            "לא־תרופת",
            "לא-תרופת",
            "לא תרופת",
        )
    )
    return mentions_disease and mentions_course


def uses_autoimmune_course_profile(mode: str, question: str) -> bool:
    return mode == "AUTOIMMUNE_COURSE" or question_requests_autoimmune_course(question)


def course_queries_for_iteration(iteration: int) -> list[str]:
    size = 3
    start = ((max(iteration, 1) - 1) * size) % len(COURSE_QUERIES)
    return [COURSE_QUERIES[(start + offset) % len(COURSE_QUERIES)] for offset in range(size)]


def _blob(source: dict[str, Any]) -> str:
    parts = [
        str(source.get("title", "")),
        str(source.get("citation", "")),
        str(source.get("abstract", "")),
        str(source.get("result", "")),
        str(source.get("intervention", "")),
        str(source.get("study_type", "")),
    ]
    return " ".join(parts).lower()


def _first_match(pattern: str, text: str) -> str | None:
    found = re.search(pattern, text, flags=re.IGNORECASE)
    return found.group(0) if found else None


def _disease(text: str, source: dict[str, Any]) -> str:
    if source.get("disease"):
        return str(source["disease"])
    if "sjogren" in text or "sjögren" in text:
        return "Sjögren's disease"
    if "rheumatoid" in text:
        return "rheumatoid arthritis"
    if "lupus" in text or "sle" in text:
        return "systemic lupus erythematosus"
    if "multiple sclerosis" in text:
        return "multiple sclerosis"
    if "autoimmune" in text:
        return "another autoimmune disease"
    return "UNKNOWN"


def _intervention_form(text: str, source: dict[str, Any]) -> str:
    if source.get("intervention_form"):
        return str(source["intervention_form"])
    if any(token in text for token in ("noninvasive", "non-invasive", "non invasive")):
        if any(token in text for token in ("auricular", "external ear", "tavns")):
            return "external_auricular_vagus"
        return "noninvasive_vagus_stimulation"
    if re.search(r"(?<!non)invasive|\bimplant", text):
        return "implanted_vagus_stimulation"
    if any(token in text for token in ("auricular", "transcutaneous", "tavns", "external ear")):
        return "external_auricular_vagus"
    if "vagus" in text and any(token in text for token in ("breath", "breathing", "meditation", "yoga", "behavioral", "behavioural")):
        return "behavioral_vagus_practice"
    if "water fast" in text:
        return "water_fasting"
    if "fasting-mimicking" in text or "fasting mimicking" in text:
        return "fasting_mimicking_diet"
    if "intermittent fasting" in text:
        return "intermittent_fasting"
    if any(token in text for token in ("hypnosis", "hypnotherapy")):
        return "medical_hypnosis"
    if any(token in text for token in ("exercise", "physical activity", "training program")):
        return "exercise"
    if any(token in text for token in ("capsule", "extract", "isolated", "supplement", "concentrate", "concentrated", "omega-3", "tablet")):
        return "isolated_or_concentrated"
    if any(token in text for token in ("diet", "nutrition", "food", "meal")):
        return "whole_diet_or_food"
    return "UNKNOWN"


def _outcome_class(text: str, source: dict[str, Any]) -> str:
    if source.get("outcome_class"):
        return str(source["outcome_class"])
    if any(token in text for token in ("esspri", "dryness", "fatigue", "pain score", "quality of life", "symptom")):
        if not any(token in text for token in ("essdai", "remission", "flare", "organ damage", "disease course")):
            return "symptom_relief"
    if any(token in text for token in ("cytokine", "biomarker", "antibody", "c-reactive", "esr", "crp", "laboratory")):
        return "laboratory_marker"
    if any(token in text for token in ("salivary flow", "lacrimal", "schirmer", "gland function")):
        return "gland_function"
    if any(token in text for token in ("essdai", "disease activity", "short-term", "short term", "weeks")):
        return "short_term_activity"
    if any(token in text for token in ("remission", "flare", "organ damage", "disease course", "disease progression", "durable")):
        return "sustained_disease_course"
    return "UNKNOWN"


def _sample_size(text: str, source: dict[str, Any]) -> int | str:
    if source.get("sample_size") not in (None, "", "UNKNOWN"):
        return source["sample_size"]
    found = re.search(r"\b(?:n\s*=\s*|sample of\s+|(\d+)\s+patients)\s*(\d+)?", text, flags=re.IGNORECASE)
    if not found:
        return "UNKNOWN"
    number = found.group(2) or found.group(1)
    return int(number) if number and number.isdigit() else "UNKNOWN"


def _follow_up(text: str, source: dict[str, Any]) -> str:
    if source.get("follow_up") not in (None, "", "UNKNOWN"):
        return str(source["follow_up"])
    found = _first_match(r"\b\d+\s*(?:-|\s)?(?:day|week|month|year)s?\b", text)
    return found or "UNKNOWN"


def _identifier(source: dict[str, Any]) -> str:
    if source.get("source_identifier"):
        return str(source["source_identifier"])
    if source.get("pmid"):
        return f"PMID:{source['pmid']}"
    source_id = str(source.get("source_id", ""))
    pmid = re.search(r"pubmed_(\d+)", source_id)
    if pmid and "mock" not in source_id:
        return f"PMID:{pmid.group(1)}"
    nct = re.search(r"(NCT\d+)", source_id, flags=re.IGNORECASE)
    if nct:
        return nct.group(1).upper()
    doi = source.get("doi")
    if doi:
        return f"DOI:{doi}"
    return "UNKNOWN"


def _is_mock(source: dict[str, Any]) -> bool:
    return str(source.get("source_id", "")).startswith(("pubmed_mock", "clinicaltrials_mock", "nccih_mock"))


def annotate_autoimmune_course_source(source: dict[str, Any]) -> dict[str, Any]:
    text = _blob(source)
    mock = _is_mock(source)
    disease = _disease(text, source)
    form = _intervention_form(text, source)
    outcome = _outcome_class(text, source)
    follow_up = _follow_up(text, source)
    identifier = "not verified" if mock else _identifier(source)
    url = str(source.get("url") or "UNKNOWN")
    limitations = list(source.get("major_limitations", []))
    if mock:
        limitations.append("Workflow fixture only. This is not a verified study and cannot support a conclusion about disease course.")
    if identifier == "UNKNOWN":
        limitations.append("No PMID, DOI, or trial id was captured.")
    if form == "isolated_or_concentrated":
        limitations.append("This result is about an isolated or concentrated substance. It does not establish the same result for the food it came from.")
    if form == "behavioral_vagus_practice":
        limitations.append("A behavioral practice proposed to affect the vagus nerve is not evidence about an implanted stimulator or external ear stimulation.")
    if form == "external_auricular_vagus":
        limitations.append("External ear stimulation is not evidence about an implanted vagus stimulator.")
    if form == "implanted_vagus_stimulation":
        limitations.append("An implanted stimulator is not evidence about external ear stimulation or a behavioral practice.")
    fasting_hits = [name for name in ("intermittent fasting", "fasting-mimicking", "fasting mimicking", "water fast") if name in text]
    if len(fasting_hits) > 1:
        limitations.append("More than one fasting method appears in the same record. Each fasting type has to be judged separately, using what the study actually did.")
    if outcome in {"symptom_relief", "laboratory_marker", "short_term_activity", "gland_function"}:
        limitations.append("This outcome is not, by itself, a durable change in the disease course.")
    if "adverse" not in text:
        limitations.append("Reported adverse events were not extracted.")
    if not any(token in text for token in ("funded by", "supported by", "funding", "sponsor")):
        limitations.append("Funding was not identified. The funder is unknown.")
    limitations.append("Retraction and correction status was not checked in this pass.")
    transfer = str(source.get("transfer_note") or "")
    if disease not in {"Sjögren's disease", "UNKNOWN"}:
        transfer = (
            f"{disease} is not Sjögren's disease. The finding can guide a search in Sjögren's, "
            "and it still needs direct human evidence in Sjögren's before it answers the primary question."
        )
    verified = (not mock) and identifier not in {"UNKNOWN", "not verified"} and url.startswith("http")
    basis = "workflow_fixture" if mock else "registry" if "clinicaltrials" in str(source.get("database", "")).lower() or str(source.get("source_id", "")).startswith("clinicaltrials_") else "full_text" if source.get("fulltext_available") else "abstract_only"
    if basis == "abstract_only":
        limitations.append("The record was read from an abstract or summary, not from the full text.")
    study_type = str(source.get("study_type") or "UNKNOWN")
    lowered_type = study_type.lower()
    if any(token in lowered_type for token in ("systematic review", "meta-analysis")) and not mock and disease == "Sjögren's disease":
        weight = EvidenceStrength.MODERATE
        directness = "DIRECT"
    elif "random" in lowered_type and not mock and disease == "Sjögren's disease":
        weight = EvidenceStrength.LOW
        directness = "DIRECT"
    else:
        weight = EvidenceStrength.VERY_LOW if mock or "case" in lowered_type else EvidenceStrength.LOW
        directness = "INDIRECT"
    if outcome != "sustained_disease_course":
        directness = "INDIRECT"
        if weight == EvidenceStrength.MODERATE:
            weight = EvidenceStrength.LOW
    intervention = str(source.get("intervention") or form.replace("_", " "))
    outcome_text = str(source.get("result") or outcome.replace("_", " "))
    if follow_up != "UNKNOWN":
        outcome_text = f"{outcome_text}; follow-up {follow_up}"
    return {
        "study_type": study_type,
        "population": str(source.get("population") or "UNKNOWN"),
        "sample_size": _sample_size(text, source),
        "intervention": intervention,
        "comparator": str(source.get("comparator") or "UNKNOWN"),
        "duration": follow_up,
        "primary_outcomes": [outcome_text],
        "effect_size": "UNKNOWN",
        "funding": str(source.get("funding") or "UNKNOWN"),
        "directness": directness,
        "major_limitations": list(dict.fromkeys(limitations)),
        "evidence_weight": weight,
        "fulltext_available": bool(source.get("fulltext_available", False)),
        "citation_verified": verified,
        "disease": disease,
        "outcome_class": outcome,
        "follow_up": follow_up,
        "concomitant_treatment": str(source.get("concomitant_treatment") or "UNKNOWN"),
        "adverse_events": "not extracted" if "adverse" not in text else str(source.get("adverse_events") or "mentioned, not extracted"),
        "verified_url": url if verified else "UNKNOWN",
        "source_identifier": identifier,
        "evidence_basis": basis,
        "intervention_form": form,
        "transfer_note": transfer,
    }


def verified_course_studies(state: ResearchState) -> list[StudyRecord]:
    return [
        study
        for study in state.included_studies
        if study.citation_verified
        and study.directness == "DIRECT"
        and study.outcome_class == "sustained_disease_course"
        and study.disease == "Sjögren's disease"
    ]


def autoimmune_short_answer(state: ResearchState) -> str:
    verified = verified_course_studies(state)
    if not verified:
        return (
            "No verified human evidence in this run shows that a non-pharmacological intervention "
            "meaningfully and durably changes the course of Sjögren's disease. "
            "The disease in question for that conclusion is Sjögren's disease, and the confidence is insufficient. "
            "Symptom changes, laboratory markers, short-term activity scores, and findings from other diseases are not counted as that kind of change. "
            "This is a research summary, not treatment advice."
        )
    names = ", ".join(sorted({study.intervention for study in verified}))
    return (
        f"This run found {len(verified)} verified human record(s) in Sjögren's disease that were labeled as a durable course change, "
        f"for: {names}. Confidence stays limited until full text, funding, negative studies, and retraction status are checked. "
        "This is a research summary, not treatment advice."
    )


def _cell(value: object) -> str:
    return str(value).replace("|", "/").replace("\n", " ").strip() or "UNKNOWN"


def autoimmune_findings_table(state: ResearchState) -> str:
    header = (
        "| Disease | Intervention | Study type and sample size | Outcome and follow-up | Limitations | Verified source |\n"
        "| --- | --- | --- | --- | --- | --- |"
    )
    if not state.included_studies:
        return header + "\n| UNKNOWN | none retrieved | none | none | No usable records were retrieved. | none |"
    rows = []
    for study in state.included_studies:
        limitations = list(study.major_limitations)
        if study.transfer_note:
            limitations.insert(0, study.transfer_note)
        if study.citation_verified:
            source = f"{study.citation} {study.source_identifier} {study.verified_url}".strip()
        else:
            source = f"Not verified. {study.citation} {study.source_identifier}".strip()
        outcome = "; ".join(study.primary_outcomes) or study.outcome_class
        if study.follow_up and study.follow_up not in outcome:
            outcome = f"{outcome}; follow-up {study.follow_up}"
        rows.append(
            "| "
            + " | ".join(
                [
                    _cell(study.disease),
                    _cell(f"{study.intervention} ({study.intervention_form})"),
                    _cell(f"{study.study_type}; n={study.sample_size}"),
                    _cell(outcome),
                    _cell("; ".join(limitations) or "UNKNOWN"),
                    _cell(source),
                ]
            )
            + " |"
        )
    return header + "\n" + "\n".join(rows)


def autoimmune_search_log(state: ResearchState) -> str:
    if not state.search_coverage:
        return "- No search was recorded."
    lines = []
    for record in state.search_coverage:
        when = record.search_date.date().isoformat()
        lines.append(
            f"- {when} | {record.source} | results: {record.result_count} | query: {record.query} | {record.reason_query_modified}"
        )
        if record.unavailable_databases:
            lines.append(f"- Not searched in this pass: {', '.join(record.unavailable_databases)}.")
    lines.append("- Retraction, correction, and unpublished completed-trial checks were not completed in this pass.")
    return "\n".join(lines)


def autoimmune_open_questions(state: ResearchState) -> str:
    lines = [f"- {item}" for item in OPEN_QUESTIONS]
    for study in state.included_studies:
        if study.transfer_note:
            lines.append(f"- Direct Sjögren's evidence is still required for: {study.intervention}.")
            break
    return "\n".join(lines)


def autoimmune_hypothesis_lines(state: ResearchState) -> str:
    hypotheses = state.active_hypotheses
    if not hypotheses:
        return "- No hypotheses were recorded."
    return "\n".join(
        f"- {item.hypothesis_id}: {item.statement} | status: {item.status} | confidence: {item.confidence}"
        for item in hypotheses
    )
