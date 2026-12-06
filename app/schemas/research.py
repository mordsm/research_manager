from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


class ClaimType(StrEnum):
    DIRECT_EVIDENCE = "DIRECT_EVIDENCE"
    INDIRECT_EVIDENCE = "INDIRECT_EVIDENCE"
    INFERENCE = "INFERENCE"
    HYPOTHESIS = "HYPOTHESIS"
    SPECULATION = "SPECULATION"


class EvidenceStrength(StrEnum):
    HIGH = "HIGH"
    MODERATE = "MODERATE"
    LOW = "LOW"
    VERY_LOW = "VERY_LOW"
    INSUFFICIENT = "INSUFFICIENT"


class HypothesisStatus(StrEnum):
    ACTIVE = "ACTIVE"
    WEAKENED = "WEAKENED"
    SUPPORTED = "SUPPORTED"
    REJECTED = "REJECTED"
    UNTESTED = "UNTESTED"


class SupervisorDecision(StrEnum):
    CONTINUE = "CONTINUE"
    OPEN_NEW_BRANCH = "OPEN_NEW_BRANCH"
    STOP = "STOP"
    REQUEST_HUMAN = "REQUEST_HUMAN"


class ResearchMode(StrEnum):
    EVIDENCE_REVIEW = "EVIDENCE_REVIEW"
    IDEA_EXPLORATION = "IDEA_EXPLORATION"
    MARKET_RESEARCH = "MARKET_RESEARCH"
    AUTOIMMUNE_COURSE = "AUTOIMMUNE_COURSE"


class BranchStatus(StrEnum):
    PROPOSED = "PROPOSED"
    ACTIVE = "ACTIVE"
    SHALLOW = "SHALLOW"
    DEEP = "DEEP"
    PAUSED = "PAUSED"
    COMPLETED = "COMPLETED"
    REJECTED = "REJECTED"


class Hypothesis(BaseModel):
    hypothesis_id: str = Field(default_factory=lambda: new_id("hypothesis"))
    statement: str
    origin: str = "planner"
    direct_evidence: list[str] = Field(default_factory=list)
    indirect_evidence: list[str] = Field(default_factory=list)
    supporting_claims: list[str] = Field(default_factory=list)
    contradicting_claims: list[str] = Field(default_factory=list)
    mechanistic_plausibility: str = "UNKNOWN"
    assumptions: list[str] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)
    falsification_conditions: list[str] = Field(default_factory=list)
    proposed_test: str = "UNKNOWN"
    proposed_experiment: str = "UNKNOWN"
    confidence: int = Field(default=0, ge=0, le=100)
    status: HypothesisStatus = HypothesisStatus.UNTESTED


class ResearchPlan(BaseModel):
    primary_question: str
    secondary_questions: list[str] = Field(default_factory=list)
    hypotheses: list[Hypothesis] = Field(default_factory=list)
    search_domains: list[str] = Field(default_factory=list)
    inclusion_criteria: list[str] = Field(default_factory=list)
    exclusion_criteria: list[str] = Field(default_factory=list)
    evidence_quality_criteria: list[str] = Field(default_factory=list)
    branch_candidates: list[str] = Field(default_factory=list)
    stop_policy: dict[str, Any] = Field(default_factory=lambda: {"max_iterations": 3})


class ResearchBranch(BaseModel):
    branch_id: str = Field(default_factory=lambda: new_id("branch"))
    title: str
    description: str = "UNKNOWN"
    origin: str = "planner"
    parent_branch_id: str | None = None
    hypothesis_ids: list[str] = Field(default_factory=list)
    priority_score: int = Field(default=0, ge=0, le=100)
    expected_information_gain: str = "UNKNOWN"
    estimated_cost: str = "UNKNOWN"
    evidence_availability: str = "UNKNOWN"
    status: BranchStatus = BranchStatus.PROPOSED
    sources_checked: list[str] = Field(default_factory=list)
    findings: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)
    promotion_reason: str = "UNKNOWN"
    stop_reason: str | None = None


class StudyRecord(BaseModel):
    study_id: str = Field(default_factory=lambda: new_id("study"))
    source_id: str
    citation: str
    authors: list[str] = Field(default_factory=list)
    year: int | str = "UNKNOWN"
    journal: str = "UNKNOWN"
    country: str = "UNKNOWN"
    study_type: str = "UNKNOWN"
    population: str = "UNKNOWN"
    sample_size: int | str = "UNKNOWN"
    intervention: str = "UNKNOWN"
    comparator: str = "UNKNOWN"
    duration: str = "UNKNOWN"
    primary_outcomes: list[str] = Field(default_factory=list)
    secondary_outcomes: list[str] = Field(default_factory=list)
    effect_size: str = "UNKNOWN"
    confidence_interval: str = "UNKNOWN"
    p_value: str = "UNKNOWN"
    clinical_significance: str = "UNKNOWN"
    statistical_significance: str = "UNKNOWN"
    randomization: str = "UNKNOWN"
    blinding: str = "UNKNOWN"
    attrition: str = "UNKNOWN"
    confounders: list[str] = Field(default_factory=list)
    risk_of_bias: str = "UNKNOWN"
    funding: str = "UNKNOWN"
    conflicts_of_interest: str = "UNKNOWN"
    replication_status: str = "UNKNOWN"
    directness: str = "UNKNOWN"
    major_limitations: list[str] = Field(default_factory=list)
    evidence_weight: EvidenceStrength = EvidenceStrength.LOW
    fulltext_available: bool = False
    citation_verified: bool = False
    disease: str = "UNKNOWN"
    outcome_class: str = "UNKNOWN"
    follow_up: str = "UNKNOWN"
    concomitant_treatment: str = "UNKNOWN"
    adverse_events: str = "UNKNOWN"
    verified_url: str = "UNKNOWN"
    source_identifier: str = "UNKNOWN"
    evidence_basis: str = "UNKNOWN"
    intervention_form: str = "UNKNOWN"
    transfer_note: str = ""


class EvidenceClaim(BaseModel):
    claim_id: str = Field(default_factory=lambda: new_id("claim"))
    text: str
    claim_type: ClaimType
    status: str = "ACTIVE"
    supporting_studies: list[str] = Field(default_factory=list)
    contradicting_studies: list[str] = Field(default_factory=list)
    direct_evidence_count: int = 0
    indirect_evidence_count: int = 0
    evidence_strength: EvidenceStrength = EvidenceStrength.INSUFFICIENT
    confidence_score: int = Field(default=0, ge=0, le=100)
    assumptions: list[str] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)
    alternative_explanations: list[str] = Field(default_factory=list)
    traceability: dict[str, list[str]] = Field(default_factory=lambda: {"source_ids": []})
    review_status: str = "UNREVIEWED"


class SearchCoverageRecord(BaseModel):
    coverage_id: str = Field(default_factory=lambda: new_id("coverage"))
    source: str
    query: str
    search_date: datetime = Field(default_factory=now_utc)
    result_count: int = 0
    filters: dict[str, Any] = Field(default_factory=dict)
    pagination_or_depth: str = "UNKNOWN"
    relevant_result_ids: list[str] = Field(default_factory=list)
    reason_query_modified: str = "UNKNOWN"
    unavailable_databases: list[str] = Field(default_factory=list)
    paywalled_documents: list[str] = Field(default_factory=list)
    abstract_only_documents: list[str] = Field(default_factory=list)
    missing_supplements: list[str] = Field(default_factory=list)
    unavailable_datasets: list[str] = Field(default_factory=list)


class CriticReview(BaseModel):
    review_id: str = Field(default_factory=lambda: new_id("critic"))
    critical_issues: list[str] = Field(default_factory=list)
    counter_evidence: list[str] = Field(default_factory=list)
    alternative_explanations: list[str] = Field(default_factory=list)
    bias_risks: list[str] = Field(default_factory=list)
    confidence_reduction: int = Field(default=0, ge=0, le=100)
    recommended_followup: list[str] = Field(default_factory=list)


class EvidenceSynthesis(BaseModel):
    synthesis_id: str = Field(default_factory=lambda: new_id("synthesis"))
    agreement_map: list[str] = Field(default_factory=list)
    contradiction_map: list[str] = Field(default_factory=list)
    evidence_hierarchy: list[str] = Field(default_factory=list)
    direct_evidence_summary: str = "UNKNOWN"
    indirect_evidence_summary: str = "UNKNOWN"
    hypothesis_map: list[str] = Field(default_factory=list)
    uncertainty_map: list[str] = Field(default_factory=list)
    unresolved_questions: list[str] = Field(default_factory=list)
    confidence_estimate: int = Field(default=0, ge=0, le=100)
    research_gaps: list[str] = Field(default_factory=list)


class ResearchEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: new_id("event"))
    timestamp: datetime = Field(default_factory=now_utc)
    agent: str
    action: str
    input_summary: str = "UNKNOWN"
    output_summary: str = "UNKNOWN"
    tool_used: str = "NONE"
    cost: float = 0.0
    duration: str = "UNKNOWN"
    confidence_change: str = "UNKNOWN"
    branch_id: str | None = None


class ResearchState(BaseModel):
    research_id: str = Field(default_factory=lambda: new_id("research"))
    original_user_request: str
    live_search: bool = False
    mode: ResearchMode = ResearchMode.EVIDENCE_REVIEW
    show_search_sources: bool = False
    show_complementary_domains: bool = False
    show_limitations: bool = False
    show_references: bool = False
    show_technical_details: bool = False
    explored_idea: str | None = None
    mechanism_map: list[str] = Field(default_factory=list)
    bridge_inferences: list[dict[str, Any]] = Field(default_factory=list)
    falsification_tests: list[str] = Field(default_factory=list)
    primary_question: str = ""
    research_plan: ResearchPlan | None = None
    active_hypotheses: list[Hypothesis] = Field(default_factory=list)
    rejected_hypotheses: list[Hypothesis] = Field(default_factory=list)
    candidate_branches: list[ResearchBranch] = Field(default_factory=list)
    active_branches: list[ResearchBranch] = Field(default_factory=list)
    completed_branches: list[ResearchBranch] = Field(default_factory=list)
    unexplored_branches: list[ResearchBranch] = Field(default_factory=list)
    discovered_sources: list[dict[str, Any]] = Field(default_factory=list)
    search_coverage: list[SearchCoverageRecord] = Field(default_factory=list)
    screened_sources: list[str] = Field(default_factory=list)
    included_studies: list[StudyRecord] = Field(default_factory=list)
    excluded_studies: list[dict[str, str]] = Field(default_factory=list)
    inaccessible_sources: list[dict[str, str]] = Field(default_factory=list)
    claims: list[EvidenceClaim] = Field(default_factory=list)
    contradictions: list[str] = Field(default_factory=list)
    critic_reviews: list[CriticReview] = Field(default_factory=list)
    syntheses: list[EvidenceSynthesis] = Field(default_factory=list)
    current_conclusion: str | None = None
    current_confidence: float = 0.0
    unknowns: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    iteration_count: int = 0
    required_advances_before_tests: int = 3
    test_focus_policy: str = "Generate tests only after 3 advances and only for the most connected issues."
    advance_log: list[str] = Field(default_factory=list)
    search_budget_used: float = 0.0
    stopping_reason: str | None = None
    stopping_evidence: list[str] = Field(default_factory=list)
    remaining_uncertainty: list[str] = Field(default_factory=list)
    recommended_future_work: list[str] = Field(default_factory=list)
    event_log: list[ResearchEvent] = Field(default_factory=list)
    self_check: dict[str, str] = Field(default_factory=dict)
    specialist_agent_proposals: list[dict[str, Any]] = Field(default_factory=list)
    supervisor_decision: SupervisorDecision | None = None
    final_report: str | None = None
    created_at: datetime = Field(default_factory=now_utc)
    updated_at: datetime = Field(default_factory=now_utc)


class ResearchCreateRequest(BaseModel):
    question: str
    live_search: bool = True
    mode: ResearchMode = ResearchMode.EVIDENCE_REVIEW
    show_search_sources: bool = False
    show_complementary_domains: bool = False
    show_limitations: bool = False
    show_references: bool = False
    show_technical_details: bool = False








