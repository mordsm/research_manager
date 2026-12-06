from __future__ import annotations

from typing import Any

from app.medical_sources import COMPLEMENTARY_MEDICINE_DOMAINS


def mocked_market_search(question: str, iteration: int) -> list[dict[str, Any]]:
    normalized = " ".join(question.split())
    return [
        {
            "source_id": f"market_mock_{iteration}_customer_problem",
            "database": "Internal Customer Discovery",
            "title": f"Customer problem evidence candidate for {normalized}",
            "citation": f"Internal Customer Discovery Mock {iteration}",
            "authors": ["Research Manager Market Mock"],
            "year": 2026,
            "study_type": "customer discovery synthesis",
            "abstract": f"Mocked customer discovery notes about pain, urgency, alternatives, and buying triggers for {normalized}.",
            "directness": "DIRECT",
            "result": "maps user pain, target segment, urgency, existing alternatives, and willingness-to-try signals",
            "url": "internal://customer-discovery",
        },
        {
            "source_id": f"market_mock_{iteration}_competitor_pricing",
            "database": "Competitor And Pricing Scan",
            "title": f"Pricing and competitor evidence candidate for {normalized}",
            "citation": f"Competitor Pricing Mock {iteration}",
            "authors": ["Research Manager Market Mock"],
            "year": 2026,
            "study_type": "pricing and positioning scan",
            "abstract": f"Mocked competitor/pricing scan about adjacent mental training, coaching, habit, and wellness products for {normalized}.",
            "directness": "INDIRECT",
            "result": "identifies pricing anchors, packaging expectations, differentiation risks, and proof requirements",
            "url": "internal://competitor-pricing-scan",
        },
        {
            "source_id": f"market_mock_{iteration}_beta_readiness",
            "database": "Beta Readiness Evidence",
            "title": f"Beta readiness evidence candidate for {normalized}",
            "citation": f"Beta Readiness Mock {iteration}",
            "authors": ["Research Manager Market Mock"],
            "year": 2026,
            "study_type": "beta readiness assessment",
            "abstract": f"Mocked beta readiness review covering onboarding, activation, retention, testimonials, risk, and support load for {normalized}.",
            "directness": "DIRECT",
            "result": "checks whether the offer can be tested with a small external beta cohort before broader selling",
            "url": "internal://beta-readiness",
        },
    ]


def mocked_search(question: str, iteration: int) -> list[dict[str, Any]]:
    normalized = " ".join(question.split())
    return [
        {
            "source_id": f"pubmed_mock_{iteration}_review",
            "database": "PubMed",
            "title": f"Published evidence candidate for {normalized}",
            "citation": f"PubMed Mock Review {iteration}",
            "authors": ["Research Manager Medical Mock"],
            "year": 2026,
            "study_type": "systematic review",
            "abstract": f"Mocked PubMed result summarizing published evidence about {normalized}.",
            "directness": "DIRECT",
            "result": "summarizes published benefits, harms, and uncertainty",
            "url": "https://pubmed.ncbi.nlm.nih.gov/",
        },
        {
            "source_id": f"clinicaltrials_mock_{iteration}_trial",
            "database": "ClinicalTrials.gov",
            "title": f"Registered trial candidate for {normalized}",
            "citation": f"ClinicalTrials.gov Mock Trial {iteration}",
            "authors": ["Research Manager Medical Mock"],
            "year": 2025,
            "study_type": "registered clinical trial",
            "abstract": f"Mocked clinical trial registry result testing {normalized}.",
            "directness": "INDIRECT",
            "result": "identifies investigational status, eligibility, and outcome measures",
            "url": "https://clinicaltrials.gov/",
        },
        {
            "source_id": f"nccih_mock_{iteration}_integrative",
            "database": "NCCIH",
            "title": f"Complementary and integrative intervention candidate for {normalized}",
            "citation": f"NCCIH Mock Integrative Health Evidence {iteration}",
            "authors": ["Research Manager Medical Mock"],
            "year": 2026,
            "study_type": "complementary medicine evidence scan",
            "abstract": f"Mocked NCCIH-style result covering {', '.join(COMPLEMENTARY_MEDICINE_DOMAINS)} for {normalized}.",
            "directness": "INDIRECT",
            "result": "maps exercise, yoga, mind-body, nutrition, supplements, and related alternatives for evidence review",
            "url": "https://www.nccih.nih.gov/research",
        },
    ]


def mocked_autoimmune_course_search(question: str, iteration: int) -> list[dict[str, Any]]:
    del question
    return [
        {
            "source_id": f"pubmed_mock_{iteration}_sjogren_diet_case",
            "database": "PubMed",
            "title": "Workflow fixture: single-patient diet note in Sjogren syndrome",
            "citation": f"Workflow fixture {iteration}. Not a verified study.",
            "authors": ["Research Manager Fixture"],
            "year": "UNKNOWN",
            "journal": "UNKNOWN",
            "study_type": "case report",
            "population": "one person with Sjögren's disease",
            "sample_size": 1,
            "intervention": "unspecified diet change",
            "comparator": "none",
            "abstract": "One patient with Sjogren syndrome reported less dryness after a diet change. Follow-up was not stated.",
            "directness": "INDIRECT",
            "result": "symptom note only",
            "url": "",
            "disease": "Sjögren's disease",
            "outcome_class": "symptom_relief",
            "intervention_form": "whole_diet_or_food",
        },
        {
            "source_id": f"pubmed_mock_{iteration}_ra_exercise",
            "database": "PubMed",
            "title": "Workflow fixture: supervised exercise in rheumatoid arthritis",
            "citation": f"Workflow fixture {iteration}, other autoimmune disease. Not a verified study.",
            "authors": ["Research Manager Fixture"],
            "year": "UNKNOWN",
            "journal": "UNKNOWN",
            "study_type": "randomized controlled trial",
            "population": "people with rheumatoid arthritis",
            "sample_size": "UNKNOWN",
            "intervention": "supervised exercise",
            "comparator": "UNKNOWN",
            "abstract": "Workflow fixture about rheumatoid arthritis, not Sjogren syndrome. Supervised exercise was tied to a short-term activity change.",
            "directness": "INDIRECT",
            "result": "short-term activity change in another disease",
            "url": "",
            "disease": "rheumatoid arthritis",
            "outcome_class": "short_term_activity",
            "intervention_form": "exercise",
        },
    ]
