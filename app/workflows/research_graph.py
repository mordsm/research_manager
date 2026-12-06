from __future__ import annotations

from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from app.config import get_settings
from app.domain.autoimmune_course import (
    ALTERNATIVE_EXPLANATIONS,
    BRANCHES,
    COCHRANE_QUERY,
    COCHRANE_SEARCH_URL,
    EXCLUSION_CRITERIA,
    HYPOTHESES,
    INCLUSION_CRITERIA,
    PRIMARY_QUESTION,
    QUALITY_CRITERIA,
    SEARCH_DOMAINS,
    SECONDARY_QUESTIONS,
    annotate_autoimmune_course_source,
    autoimmune_findings_table,
    autoimmune_hypothesis_lines,
    autoimmune_open_questions,
    autoimmune_search_log,
    autoimmune_short_answer,
    course_queries_for_iteration,
    question_requests_autoimmune_course,
    uses_autoimmune_course_profile,
    verified_course_studies,
)
from app.live_search import live_medical_search, search_autoimmune_course
from app.medical_sources import COMPLEMENTARY_MEDICINE_DOMAINS, source_focus_lines, source_names
from app.mock_search import mocked_autoimmune_course_search, mocked_market_search, mocked_search
from app.schemas.research import (
    ClaimType,
    BranchStatus,
    CriticReview,
    EvidenceClaim,
    EvidenceStrength,
    EvidenceSynthesis,
    Hypothesis,
    HypothesisStatus,
    ResearchBranch,
    ResearchEvent,
    ResearchMode,
    ResearchPlan,
    SearchCoverageRecord,
    ResearchState,
    StudyRecord,
    SupervisorDecision,
)


MOCK_SOURCE_PREFIXES = ("pubmed_mock", "clinicaltrials_mock", "nccih_mock")


class GraphState(TypedDict):
    research: dict


def _load(graph_state: GraphState) -> ResearchState:
    return ResearchState.model_validate(graph_state["research"])


def _dump(state: ResearchState) -> GraphState:
    return {"research": state.model_dump(mode="json")}


def log_event(
    state: ResearchState,
    agent: str,
    action: str,
    input_summary: str,
    output_summary: str,
    tool_used: str = "NONE",
    cost: float = 0.0,
    confidence_change: str = "UNKNOWN",
    branch_id: str | None = None,
) -> None:
    state.event_log.append(
        ResearchEvent(
            agent=agent,
            action=action,
            input_summary=input_summary,
            output_summary=output_summary,
            tool_used=tool_used,
            cost=cost,
            confidence_change=confidence_change,
            branch_id=branch_id,
        )
    )


def make_branches(titles: list[str], hypothesis_ids: list[str], active_count: int = 3) -> tuple[list[ResearchBranch], list[ResearchBranch], list[ResearchBranch]]:
    branches = [
        ResearchBranch(
            branch_id=f"B{i + 1}",
            title=title,
            description=f"Investigate {title} for the current research question.",
            hypothesis_ids=hypothesis_ids,
            priority_score=max(20, 90 - (i * 10)),
            expected_information_gain="HIGH" if i < active_count else "MODERATE",
            estimated_cost="LOW" if i < active_count else "MEDIUM",
            evidence_availability="UNKNOWN_UNTIL_EXECUTOR_SEARCH",
            status=BranchStatus.ACTIVE if i < active_count else BranchStatus.PROPOSED,
            promotion_reason="Initial planner priority" if i < active_count else "Backlog candidate",
        )
        for i, title in enumerate(titles)
    ]
    return branches, branches[:active_count], branches[active_count:]


def most_connected_branches(state: ResearchState, limit: int = 3) -> list[ResearchBranch]:
    branches = [*state.active_branches, *state.completed_branches, *state.unexplored_branches]
    return sorted(
        branches,
        key=lambda branch: (len(set(branch.sources_checked)), branch.priority_score),
        reverse=True,
    )[:limit]


def most_connected_issue_titles(state: ResearchState, limit: int = 3) -> list[str]:
    titles = [branch.title for branch in most_connected_branches(state, limit)]
    if titles:
        return titles
    return [hypothesis.statement for hypothesis in state.active_hypotheses[:limit]]


def plan_autoimmune_course(state: ResearchState) -> GraphState:
    state.mode = ResearchMode.AUTOIMMUNE_COURSE
    state.primary_question = PRIMARY_QUESTION
    hypotheses = [
        Hypothesis(
            hypothesis_id=f"H{index}",
            statement=statement,
            origin="autoimmune_course_profile",
            assumptions=["A symptom change, a laboratory change, or a short-term activity change is not a durable change in disease course."],
            unknowns=["Full text, funding, negative studies, and retraction status are not established until they are checked."],
            falsification_conditions=[
                "A well-conducted human study shows no durable course change.",
                "The apparent change is explained by natural fluctuation, a concomitant drug, another lifestyle change, or group differences.",
            ],
            proposed_test="Search PubMed first, then Europe PMC, ClinicalTrials.gov, and a recorded Cochrane query. Keep each intervention form separate.",
            proposed_experiment="A controlled human study in Sjögren's disease with ESSDAI, ESSPRI, gland function, follow-up long enough to judge course, and a pre-registered analysis.",
            confidence=0,
            status=HypothesisStatus.UNTESTED,
        )
        for index, statement in enumerate(HYPOTHESES, start=1)
    ]
    user_request = state.original_user_request.strip()
    if user_request and user_request != PRIMARY_QUESTION and not question_requests_autoimmune_course(user_request):
        hypotheses.append(
            Hypothesis(
                hypothesis_id=f"H{len(hypotheses) + 1}",
                statement=f"User hypothesis to test in the literature: {user_request}",
                origin="user",
                assumptions=["The user hypothesis has no privileged status over competing explanations."],
                unknowns=["The literature may not contain a direct test."],
                falsification_conditions=["Direct contradictory human evidence outweighs the supporting evidence."],
                proposed_test="Reformulate the hypothesis as a literature question and search for supporting and contradicting human studies.",
                confidence=0,
                status=HypothesisStatus.UNTESTED,
            )
        )
    state.research_plan = ResearchPlan(
        primary_question=PRIMARY_QUESTION,
        secondary_questions=SECONDARY_QUESTIONS,
        hypotheses=hypotheses,
        search_domains=SEARCH_DOMAINS,
        inclusion_criteria=INCLUSION_CRITERIA,
        exclusion_criteria=EXCLUSION_CRITERIA,
        evidence_quality_criteria=QUALITY_CRITERIA,
        branch_candidates=[title for title, _description in BRANCHES],
        stop_policy={"max_iterations": get_settings().max_iterations},
    )
    state.active_hypotheses = hypotheses
    branches, active, unexplored = make_branches(
        [title for title, _description in BRANCHES],
        [item.hypothesis_id for item in hypotheses],
    )
    for branch, (_title, description) in zip(branches, BRANCHES, strict=True):
        branch.description = description
    state.candidate_branches = branches
    state.active_branches = active
    state.unexplored_branches = unexplored
    log_event(
        state,
        "Research Planner",
        "PLAN_RESEARCH",
        state.original_user_request,
        f"Created the autoimmune course profile with {len(branches)} branches. Fasting types and vagus modalities stay separate.",
    )
    return _dump(state)


def planner(graph_state: GraphState) -> GraphState:
    state = _load(graph_state)
    if state.research_plan:
        return _dump(state)

    primary_question = state.original_user_request.strip()
    if state.mode == ResearchMode.AUTOIMMUNE_COURSE or question_requests_autoimmune_course(primary_question):
        return plan_autoimmune_course(state)

    if state.mode == ResearchMode.MARKET_RESEARCH:
        state.primary_question = primary_question
        hypothesis = Hypothesis(
            hypothesis_id="H1",
            statement=f"Commercial readiness can be assessed for: {primary_question}",
            origin="market_research_planner",
            assumptions=["Phase 1 market research uses internal/mock source categories unless live market connectors are explicitly added."],
            unknowns=["External buyer interviews, real competitor pricing capture, and conversion data are not yet available."],
            falsification_conditions=["Target users do not report urgent pain, alternatives are clearly superior, or beta users do not activate."],
            proposed_test="Run customer-discovery interviews, competitor/pricing scan, and a small beta readiness review.",
            proposed_experiment="Test a narrow offer with 5-10 beta users and measure activation, retention, and willingness-to-pay signals.",
            confidence=15,
            status=HypothesisStatus.ACTIVE,
        )
        state.research_plan = ResearchPlan(
            primary_question=primary_question,
            secondary_questions=[
                "Who has the urgent problem?",
                "What alternatives are they already using?",
                "What pricing and packaging anchors exist?",
                "What proof is needed before someone pays or joins a beta?",
                "What must be true before selling safely?",
            ],
            hypotheses=[hypothesis],
            search_domains=[
                "customer discovery",
                "competitor and pricing scan",
                "beta readiness",
                "positioning",
                "activation and retention evidence",
            ],
            inclusion_criteria=[
                "Direct evidence from target users or internal product usage",
                "Traceable competitor, pricing, or positioning evidence",
                "Evidence that changes go/no-go, pricing, beta, or positioning decisions",
            ],
            exclusion_criteria=[
                "Generic wellness claims without buyer or product decision relevance",
                "Untraceable anecdotes",
                "Evidence that does not affect O1 commercial readiness",
            ],
            evidence_quality_criteria=["Directness to buyer", "recency", "source traceability", "decision impact", "risk coverage"],
            branch_candidates=["customer segment branch", "competitor branch", "pricing branch", "beta readiness branch", "positioning branch"],
            stop_policy={"max_iterations": get_settings().max_iterations},
        )
        state.active_hypotheses = [hypothesis]
        branches, active, unexplored = make_branches(
            ["customer segment branch", "competitor branch", "pricing branch", "beta readiness branch", "positioning branch"],
            [hypothesis.hypothesis_id],
        )
        state.candidate_branches = branches
        state.active_branches = active
        state.unexplored_branches = unexplored
        log_event(
            state,
            "Research Planner",
            "PLAN_RESEARCH",
            primary_question,
            f"Created market research plan with {len(state.research_plan.search_domains)} search domains and {len(branches)} branch candidates.",
        )
        return _dump(state)

    hypothesis = Hypothesis(
        hypothesis_id="H1",
        statement=f"The available evidence can answer: {primary_question}",
        origin="planner",
        assumptions=["Phase 1 uses mocked medical-source search results only when live search is disabled."],
        unknowns=["Full systematic review coverage is unavailable in Phase 1."],
        falsification_conditions=["High-quality contradictory evidence outweighs supporting evidence."],
        proposed_test="Search live biomedical databases and compare direct, indirect, and contradictory evidence.",
        proposed_experiment="Run deeper source-specific branches for causes, triggers, mechanisms, and treatments.",
        confidence=10,
        status=HypothesisStatus.ACTIVE,
    )
    state.primary_question = primary_question
    state.research_plan = ResearchPlan(
        primary_question=primary_question,
        secondary_questions=[
            "What published evidence exists in PubMed?",
            "What registered or completed trials exist in ClinicalTrials.gov?",
            "What mechanisms, triggers, or treatment clues are directly relevant to the user question?",
            "What safety concerns, contraindications, or evidence gaps remain?",
        ],
        hypotheses=[hypothesis],
        search_domains=source_names() + COMPLEMENTARY_MEDICINE_DOMAINS,
        inclusion_criteria=[
            "Material to the illness, treatment, or outcome question",
            "Traceable PMID, NCT ID, DOI, URL, or source ID",
            "Human clinical relevance when available",
            "Safety, adverse-event, and contraindication information when available",
        ],
        exclusion_criteria=[
            "Duplicate source IDs",
            "Untraceable claims",
            "Treatment claims without identifiable evidence",
            "Content that presents medical advice without research support",
        ],
        evidence_quality_criteria=["Directness", "study design", "risk of bias", "sample size", "clinical significance", "safety reporting", "citation verification"],
        branch_candidates=["published literature branch", "clinical trials branch", "mechanism branch", "trigger branch", "treatment/control branch", "safety branch"],
        stop_policy={"max_iterations": get_settings().max_iterations},
    )
    state.active_hypotheses = [hypothesis]
    branches, active, unexplored = make_branches(
        ["published literature branch", "clinical trials branch", "mechanism branch", "trigger branch", "treatment/control branch", "safety branch"],
        [hypothesis.hypothesis_id],
    )
    state.candidate_branches = branches
    state.active_branches = active
    state.unexplored_branches = unexplored
    log_event(
        state,
        "Research Planner",
        "PLAN_RESEARCH",
        primary_question,
        f"Created plan with {len(state.research_plan.search_domains)} search domains and {len(branches)} branch candidates.",
    )
    return _dump(state)


def executor(graph_state: GraphState) -> GraphState:
    state = _load(graph_state)
    next_iteration = state.iteration_count + 1
    results = []
    unavailable_databases: list[str] = []
    executed_queries = [state.primary_question]
    reason_query_modified = "Live search may expand disease, cause, trigger, inflammation, and registry terms." if state.live_search else "Mock search uses the original normalized question."
    profile = uses_autoimmune_course_profile(state.mode, state.original_user_request)
    if profile and state.live_search:
        executed_queries = course_queries_for_iteration(next_iteration)
        try:
            results, executed_queries, errors = search_autoimmune_course(executed_queries)
            for error in errors:
                state.inaccessible_sources.append({"source_id": "autoimmune_course_search", "reason": error})
        except Exception as exc:
            state.inaccessible_sources.append({"source_id": "autoimmune_course_search", "reason": str(exc)})
            unavailable_databases = ["PubMed", "Europe PMC", "ClinicalTrials.gov"]
        reason_query_modified = "Fasting types and vagus modalities are searched as separate queries. This cycle ran one slice of the planned query list."
    elif state.live_search:
        try:
            results = live_medical_search(state.primary_question)
        except Exception as exc:
            state.inaccessible_sources.append({"source_id": "live_medical_search", "reason": str(exc)})
            unavailable_databases = ["PubMed", "ClinicalTrials.gov"]
    if profile and not state.live_search:
        results = mocked_autoimmune_course_search(state.primary_question, next_iteration)
        unavailable_databases = ["Europe PMC", "Cochrane Library"]
        reason_query_modified = "Live search is off, so this cycle used workflow fixtures. Europe PMC and Cochrane Library were not queried."
        executed_queries = course_queries_for_iteration(next_iteration)
    elif not results and not state.live_search and state.mode == ResearchMode.MARKET_RESEARCH:
        results = mocked_market_search(state.primary_question, next_iteration)
    elif not results and not state.live_search:
        results = mocked_search(state.primary_question, next_iteration)
    elif not results:
        state.unknowns.append("Live search returned no usable results; no mock fallback was used.")

    known_source_ids = {source["source_id"] for source in state.discovered_sources}
    for result in results:
        if result["source_id"] not in known_source_ids:
            state.discovered_sources.append(result)
            state.screened_sources.append(result["source_id"])
    databases = sorted({result.get("database", "UNKNOWN") for result in results}) or (["Live medical search"] if state.live_search else ["Mock medical source adapters"])
    state.search_coverage.append(
        SearchCoverageRecord(
            source=", ".join(databases),
            query=" || ".join(executed_queries),
            result_count=len(results),
            filters={
                "mode": state.mode,
                "live_search": state.live_search,
                "iteration": next_iteration,
                "phase": "Phase 1 first-pass retrieval",
                "executed_queries": executed_queries,
            },
            pagination_or_depth="2 records per query; Europe PMC on the first query of the slice" if profile and state.live_search else "max 10 live records across query variants" if state.live_search else "2 workflow fixtures per executor cycle" if profile else "3 deterministic mock records per executor cycle",
            relevant_result_ids=[result["source_id"] for result in results],
            reason_query_modified=reason_query_modified,
            unavailable_databases=unavailable_databases,
            abstract_only_documents=[result["source_id"] for result in results if result.get("database") in {"PubMed", "Europe PMC"} and not result.get("fulltext_available")],
        )
    )
    if profile and not any(record.source == "Cochrane Library" for record in state.search_coverage):
        state.search_coverage.append(
            SearchCoverageRecord(
                source="Cochrane Library",
                query=COCHRANE_QUERY,
                result_count=0,
                filters={"search_url": COCHRANE_SEARCH_URL},
                pagination_or_depth="not executed",
                reason_query_modified="No open Cochrane search API is configured, so this source was not searched.",
                unavailable_databases=["Cochrane Library"],
            )
        )
    state.advance_log.append(
        f"Advance {next_iteration}: searched {', '.join(databases)} and retrieved {len(results)} candidate records."
    )
    for branch in state.active_branches:
        branch.sources_checked.extend(result["source_id"] for result in results if result["source_id"] not in branch.sources_checked)
    state.search_budget_used += 1.0
    log_event(
        state,
        "Research Executor",
        "EXECUTE_SEARCH",
        state.primary_question,
        f"Retrieved {len(results)} records from {', '.join(databases)}.",
        tool_used="live_medical_search" if state.live_search else "mock_source_adapters",
        cost=1.0,
    )
    return _dump(state)


def evidence_analyst(graph_state: GraphState) -> GraphState:
    state = _load(graph_state)
    included_source_ids = {study.source_id for study in state.included_studies}
    for source in state.discovered_sources:
        if source["source_id"] in included_source_ids:
            continue
        is_mock = source["source_id"].startswith(MOCK_SOURCE_PREFIXES)
        if uses_autoimmune_course_profile(state.mode, state.original_user_request):
            annotated = annotate_autoimmune_course_source(source)
            state.included_studies.append(
                StudyRecord(
                    source_id=source["source_id"],
                    citation=source["citation"],
                    authors=source.get("authors", []),
                    year=source.get("year", "UNKNOWN"),
                    journal=source.get("journal", "UNKNOWN"),
                    **annotated,
                )
            )
            continue
        state.included_studies.append(
            StudyRecord(
                source_id=source["source_id"],
                citation=source["citation"],
                authors=source.get("authors", []),
                year=source.get("year", "UNKNOWN"),
                journal=source.get("journal", "UNKNOWN"),
                study_type=source.get("study_type", "UNKNOWN"),
                primary_outcomes=[source["result"]],
                directness=source["directness"],
                major_limitations=["Mocked source adapter; citation not externally verified yet."] if is_mock else [],
                evidence_weight=EvidenceStrength.LOW,
                fulltext_available=False,
                citation_verified=not is_mock,
            )
        )
    log_event(
        state,
        "Evidence Analyst",
        "ANALYZE_EVIDENCE",
        f"{len(state.discovered_sources)} discovered sources.",
        f"{len(state.included_studies)} included study records available.",
        confidence_change="Evidence classified by directness and source traceability.",
    )
    return _dump(state)


def critic(graph_state: GraphState) -> GraphState:
    state = _load(graph_state)
    critical_issues = []
    bias_risks = ["Publication bias and selective reporting are not yet assessed.", "Full-text methods and conflicts of interest are mostly unavailable in Phase 1."]
    connected_issues = most_connected_issue_titles(state)
    recommended_followup = [
        f"Test the most connected issue '{issue}' with targeted full-text screening, negative-study search, and retraction/correction checks."
        for issue in connected_issues
    ]
    if any(study.source_id.startswith(MOCK_SOURCE_PREFIXES) for study in state.included_studies):
        if "Mock medical evidence cannot establish real-world treatment safety or effectiveness." not in state.contradictions:
            state.contradictions.append("Mock medical evidence cannot establish real-world treatment safety or effectiveness.")
        critical_issues.append("Mock evidence is useful for workflow testing only; it cannot support real medical conclusions.")
        bias_risks.append("Mock adapters can create an artificial sense of source coverage.")
    if "Phase 1 is a first-pass synthesis, not a full systematic review." not in state.unknowns:
        state.unknowns.append("Phase 1 is a first-pass synthesis, not a full systematic review.")
    if uses_autoimmune_course_profile(state.mode, state.original_user_request):
        alternative_explanations = ALTERNATIVE_EXPLANATIONS
        critical_issues.append("A change in symptoms, a laboratory marker, gland function, or a short-term activity score is not evidence that the disease course changed.")
        critical_issues.append("An isolated substance, one fasting type, or one vagus modality does not establish the same result for the others.")
    else:
        alternative_explanations = ["The same observations may be explained by confounding, population differences, incomplete source retrieval, or non-causal association."]
    state.critic_reviews.append(
        CriticReview(
            critical_issues=critical_issues or ["No direct contradiction was identified in the currently screened Phase 1 sources."],
            counter_evidence=state.contradictions.copy(),
            alternative_explanations=alternative_explanations,
            bias_risks=bias_risks,
            confidence_reduction=20 if critical_issues else 10,
            recommended_followup=recommended_followup,
        )
    )
    log_event(
        state,
        "Research Critic",
        "CRITIQUE",
        f"{len(state.claims)} current claims and {len(state.included_studies)} included studies.",
        f"Recorded {len(state.critic_reviews[-1].critical_issues)} critical issues and {len(recommended_followup)} follow-up items.",
        confidence_change=f"-{state.critic_reviews[-1].confidence_reduction}",
    )
    return _dump(state)


def explore_idea(state: ResearchState) -> None:
    if state.mode != ResearchMode.IDEA_EXPLORATION:
        return
    state.explored_idea = state.explored_idea or state.primary_question
    if not state.mechanism_map:
        state.mechanism_map = [
            "Identify biological mechanisms that could connect the idea to the illness or outcome.",
            "Separate direct evidence from indirect mechanism evidence.",
            "Track whether each mechanism is human clinical evidence, animal evidence, cellular evidence, or hypothesis only.",
        ]
    if not state.bridge_inferences:
        state.bridge_inferences.append(
            {
                "inference_id": "BI1",
                "idea": state.explored_idea,
                "text": "This is a bridge inference: it may connect findings across sources, but it is not treated as proven direct evidence.",
                "direct_evidence": [study.study_id for study in state.included_studies if study.directness == "DIRECT"],
                "indirect_evidence": [study.study_id for study in state.included_studies if study.directness != "DIRECT"],
                "confidence": "LOW_UNTIL_LIVE_SOURCES_AND_DIRECT_STUDIES_ARE_VERIFIED",
                "source_ids": [study.source_id for study in state.included_studies],
            }
        )
    if not state.falsification_tests and len(state.search_coverage) >= state.required_advances_before_tests:
        state.falsification_tests = [
            f"For '{issue}', look for direct studies, negative findings, simpler explanations, and human-relevant replication."
            for issue in most_connected_issue_titles(state)
        ]


def synthesizer(graph_state: GraphState) -> GraphState:
    state = _load(graph_state)
    explore_idea(state)
    source_ids = [study.source_id for study in state.included_studies]
    direct_count = sum(1 for study in state.included_studies if study.directness == "DIRECT")
    indirect_count = max(0, len(state.included_studies) - direct_count)
    has_mock_sources = any(source_id.startswith(MOCK_SOURCE_PREFIXES) for source_id in source_ids)
    profile = uses_autoimmune_course_profile(state.mode, state.original_user_request)
    verified_course = verified_course_studies(state) if profile else []
    if profile and verified_course:
        claim_text = (
            f"Verified records in this run label a durable course change in Sjögren's disease for: "
            f"{', '.join(study.intervention for study in verified_course)}. Full text, funding, and retraction status are still unchecked."
        )
        claim_strength = EvidenceStrength.LOW
        claim_confidence = 25
    elif profile:
        claim_text = (
            "No verified human evidence in this run shows that a non-pharmacological intervention "
            "meaningfully and durably changes the course of Sjögren's disease."
        )
        claim_strength = EvidenceStrength.INSUFFICIENT
        claim_confidence = 10 if source_ids else 0
    elif state.mode == ResearchMode.MARKET_RESEARCH:
        claim_text = f"Market research profile provides a first-pass synthesis for: {state.primary_question}"
        claim_strength = EvidenceStrength.LOW if source_ids else EvidenceStrength.INSUFFICIENT
        claim_confidence = 30 if source_ids else 0
    elif state.mode == ResearchMode.IDEA_EXPLORATION:
        claim_text = f"Idea exploration provides a first-pass synthesis for: {state.primary_question}"
        claim_strength = EvidenceStrength.LOW if source_ids else EvidenceStrength.INSUFFICIENT
        claim_confidence = 30 if source_ids else 0
    elif has_mock_sources:
        claim_text = f"Phase 1 medical-source mock evidence provides a first-pass synthesis for: {state.primary_question}"
        claim_strength = EvidenceStrength.LOW if source_ids else EvidenceStrength.INSUFFICIENT
        claim_confidence = 30 if source_ids else 0
    else:
        claim_text = f"Live medical-source evidence provides a first-pass synthesis for: {state.primary_question}"
        claim_strength = EvidenceStrength.LOW if source_ids else EvidenceStrength.INSUFFICIENT
        claim_confidence = 30 if source_ids else 0

    claim = EvidenceClaim(
        claim_id="C1",
        text=claim_text,
        claim_type=ClaimType.INFERENCE,
        supporting_studies=[study.study_id for study in verified_course] if profile else [study.study_id for study in state.included_studies if study.directness == "DIRECT"],
        contradicting_studies=[study.study_id for study in state.included_studies if study.study_id not in {item.study_id for item in verified_course}] if profile else [study.study_id for study in state.included_studies if study.directness != "DIRECT"],
        direct_evidence_count=len(verified_course) if profile else direct_count,
        indirect_evidence_count=max(0, len(state.included_studies) - len(verified_course)) if profile else indirect_count,
        evidence_strength=claim_strength,
        confidence_score=claim_confidence,
        assumptions=["A symptom change, laboratory marker, or short-term activity change is not a durable disease-course change."] if profile else ["Executor uses mocked market-source adapters."] if state.mode == ResearchMode.MARKET_RESEARCH else ["Executor uses mocked medical-source adapters."] if has_mock_sources else ["Live source metadata and PubMed abstracts were retrieved; full evidence extraction is still limited."],
        unknowns=state.unknowns,
        alternative_explanations=ALTERNATIVE_EXPLANATIONS if profile else ["The picture may change with deeper source screening and full-text review."],
        traceability={"source_ids": source_ids},
        review_status="CRITIC_REVIEWED",
    )
    state.claims = [claim]
    state.syntheses.append(
        EvidenceSynthesis(
            agreement_map=[f"{len(state.included_studies)} included records are traceable to screened source IDs."],
            contradiction_map=state.contradictions.copy(),
            evidence_hierarchy=[f"{study.study_type}: {study.citation}" for study in state.included_studies],
            direct_evidence_summary=f"{direct_count} included records were labeled DIRECT by the source adapter.",
            indirect_evidence_summary=f"{indirect_count} included records were labeled indirect, registry, mechanism, or complementary evidence.",
            hypothesis_map=[hypothesis.statement for hypothesis in state.active_hypotheses],
            uncertainty_map=state.unknowns.copy(),
            unresolved_questions=["Would full-text extraction, negative-study search, and retraction checks change the claim confidence?"],
            confidence_estimate=claim.confidence_score,
            research_gaps=["Formal risk-of-bias assessment", "Full-text extraction", "Retraction/correction check", "Source-specific contradiction search"],
        )
    )
    state.current_conclusion = claim.text
    state.current_confidence = float(claim.confidence_score)
    log_event(
        state,
        "Evidence Synthesizer",
        "SYNTHESIZE",
        f"{direct_count} direct and {indirect_count} indirect records.",
        f"Updated claim {claim.claim_id} with confidence score {claim.confidence_score}.",
        confidence_change=f"{claim.confidence_score}",
    )
    return _dump(state)


def build_self_check(state: ResearchState) -> dict[str, str]:
    strongest_support = "INSUFFICIENT"
    strongest_against = "INSUFFICIENT"
    if state.included_studies:
        direct = [study for study in state.included_studies if study.directness == "DIRECT"]
        indirect = [study for study in state.included_studies if study.directness != "DIRECT"]
        strongest_support = f"{len(direct)} direct study records and {len(indirect)} indirect records are traceable to source IDs."
        strongest_against = "; ".join(state.contradictions) or "No explicit counter-evidence found in Phase 1; negative-study search remains incomplete."
    return {
        "strongest_supporting_evidence": strongest_support,
        "strongest_evidence_against": strongest_against,
        "evidence_that_could_change_conclusion": "Full-text extraction, negative-study search, trial registry comparison, and retraction/correction checks.",
        "important_sources_not_searched": "Any unavailable databases listed in search coverage, paywalled full texts, Cochrane full reviews, specialty journals beyond configured connectors, and citation networks.",
        "inaccessible_sources": ", ".join(item.get("source_id", "UNKNOWN") for item in state.inaccessible_sources) or "None recorded.",
        "negative_evidence_search": "Critic requested targeted negative-study and counter-evidence follow-up; Phase 1 does not claim exhaustive negative evidence capture.",
        "causation_check": "Claims are labeled as inference unless direct evidence is available; registry and observational items are not treated as causal proof.",
        "mechanistic_reasoning_check": "Mechanism and bridge inferences are separated from direct evidence.",
        "population_generalization_check": "Population transferability remains an uncertainty unless extracted from full text.",
        "single_study_dominance_check": "No final claim is allowed without traceability to all supporting and contradicting source IDs.",
        "alternative_explanations": "; ".join({item for claim in state.claims for item in claim.alternative_explanations}) or "UNKNOWN",
        "why_stopping_now": state.stopping_reason or "UNKNOWN",
        "next_investigation": "; ".join(state.recommended_future_work) or "UNKNOWN",
    }


def supervisor(graph_state: GraphState) -> GraphState:
    state = _load(graph_state)
    state.iteration_count += 1
    max_iterations = 3
    if state.research_plan:
        max_iterations = int(state.research_plan.stop_policy.get("max_iterations", max_iterations))
    if not state.claims:
        state.supervisor_decision = SupervisorDecision.REQUEST_HUMAN
        state.stopping_reason = "NO_TRACEABLE_CLAIMS"
    elif state.iteration_count >= max_iterations:
        state.supervisor_decision = SupervisorDecision.STOP
        state.stopping_reason = "RESOURCE_LIMIT"
        state.stopping_evidence = [
            f"Iteration limit reached: {state.iteration_count}/{max_iterations}.",
            f"Traceable claims available: {len(state.claims)}.",
            f"Included study records: {len(state.included_studies)}.",
        ]
        state.remaining_uncertainty = sorted(set(state.unknowns + [item for review in state.critic_reviews for item in review.critical_issues]))
        connected_issues = most_connected_issue_titles(state)
        state.recommended_future_work = [
            f"{issue}: run targeted tests on direct evidence, counter-evidence, bias, and traceability."
            for issue in connected_issues
        ]
        for branch in state.active_branches:
            branch.status = BranchStatus.COMPLETED
            branch.stop_reason = state.stopping_reason
            if branch not in state.completed_branches:
                state.completed_branches.append(branch)
        state.active_branches = []
        state.self_check = build_self_check(state)
        log_event(
            state,
            "Research Supervisor",
            "STOP_RESEARCH",
            f"Iteration {state.iteration_count} of {max_iterations}.",
            f"Stopped with reason {state.stopping_reason}; {len(state.remaining_uncertainty)} uncertainty items remain.",
            confidence_change="Confidence stabilized within Phase 1 resource limit.",
        )
        state.final_report = generate_final_report(state)
    else:
        state.supervisor_decision = SupervisorDecision.CONTINUE
        log_event(
            state,
            "Research Supervisor",
            "CONTINUE_CURRENT_BRANCH",
            f"Iteration {state.iteration_count} of {max_iterations}.",
            "Continuing because resource limit has not been reached.",
        )
    return _dump(state)


def route_after_supervisor(graph_state: GraphState) -> Literal["executor", "__end__"]:
    state = _load(graph_state)
    if state.supervisor_decision == SupervisorDecision.CONTINUE:
        return "executor"
    return "__end__"


def question_topic(question: str) -> str:
    lower = question.lower()
    if "cancer" in lower or "tumor" in lower or "tumour" in lower or "סרטן" in question:
        return "cancer"
    if "sjogren" in lower or "sjögren" in lower or "סיוגרן" in question:
        return "sjogren"
    if "autoimmune" in lower or "אוטואימ" in question:
        return "autoimmune"
    return "general"


def question_mentions_any(question: str, words: tuple[str, ...]) -> bool:
    lower = question.lower()
    return any(word in lower or word in question for word in words)


def asks_about_outside_triggers(question: str) -> bool:
    return question_mentions_any(
        question,
        (
            "outside trigger", "external trigger", "environment", "environmental", "infection", "virus", "viral",
            "smoking", "pollution", "exposure", "diet", "lifestyle", "trigger", "triggers",
            "גורמים חיצוניים", "טריגרים", "סביבה", "זיהום", "וירוס",
        ),
    )


def asks_about_inflammation_control(question: str) -> bool:
    return question_mentions_any(
        question,
        (
            "stop inflammation", "stopping inflammation", "reduce inflammation", "lower inflammation",
            "anti-inflammatory", "fight inflammation", "inflammation as a way", "inflammation",
            "דלקת", "להוריד דלקת", "עצירת דלקת", "נוגד דלקת",
        ),
    )


def plain_source_note(study: StudyRecord, question: str) -> str:
    title = study.citation.split(". ", 1)[0].strip()
    text = " ".join([title, *study.primary_outcomes]).lower()
    if study.source_id.startswith("market_mock_"):
        if "customer_problem" in study.source_id:
            return f"- {title}: This is the most direct commercial-readiness input. It should clarify who feels the problem, how urgent it is, and whether they would try the product."
        if "competitor_pricing" in study.source_id:
            return f"- {title}: This is useful for pricing and positioning, but it is indirect until real competitor pages, offers, and buyer reactions are captured."
        if "beta_readiness" in study.source_id:
            return f"- {title}: This is directly useful for deciding whether Mental Trainer is ready for a small external beta."
    topic = question_topic(question)
    if study.source_id.startswith("clinicaltrials_"):
        return f"- {title}: This is a registered clinical study. It tells us what researchers are testing, but it is not proof that the idea works."
    if topic == "cancer":
        if any(word in text for word in ("inflammation", "inflammatory", "anti-inflammatory", "cytokine", "tumor microenvironment", "microenvironment")):
            return f"- {title}: This is relevant to your cancer question because it connects inflammation with cancer biology or treatment strategy."
        return f"- {title}: This is cancer-related, but from the title/abstract alone it is not a strong answer about stopping inflammation."
    if topic == "sjogren":
        is_sjogren = "sjogren" in text or "sjögren" in text
        if not is_sjogren:
            return f"- {title}: This is background about autoimmune/inflammatory disease, but it is not specifically about Sjogren's. I would not use it as a main answer."
        if "case report" in text:
            return f"- {title}: This is one patient story. It can show what Sjogren's can look like, but it cannot tell us the main cause of the disease."
        if any(word in text for word in ("therapy", "therapies", "treatment", "topical", "efficacy", "safety")):
            return f"- {title}: This is mainly about treatment, not causes. It may help answer how to manage Sjogren's, but not why it starts."
        if any(word in text for word in ("genetic", "gene", "mendelian", "hla", "variant")):
            return f"- {title}: This is directly relevant to causes. It suggests inherited biology may change a person's risk for Sjogren's."
        if any(word in text for word in ("growth factor", "egf", "tgf", "vegf", "cytokine", "interferon", "immune", "inflammation")):
            return f"- {title}: This is relevant to causes or disease activity. It points to immune signaling and inflammation as part of Sjogren's."
    if any(word in text for word in ("environment", "infection", "virus", "exposure", "smoking")):
        return f"- {title}: This is relevant to possible triggers, but it does not prove one trigger by itself."
    return f"- {title}: This source is related, but it is not a clear main answer to the question."


def source_insight_lines(state: ResearchState) -> list[str]:
    live_studies = [study for study in state.included_studies if not study.source_id.startswith(MOCK_SOURCE_PREFIXES)]
    studies = live_studies or state.included_studies

    def priority(study: StudyRecord) -> int:
        text = " ".join([study.citation, *study.primary_outcomes]).lower()
        if question_topic(state.primary_question) == "cancer" and any(word in text for word in ("inflammation", "inflammatory", "anti-inflammatory", "cytokine", "tumor", "cancer")):
            return 0
        if any(word in text for word in ("genetic", "gene", "mendelian", "growth factor", "cytokine", "interferon", "immune", "inflammation")):
            return 0
        if any(word in text for word in ("case report", "therapy", "treatment", "trial", "efficacy", "safety")):
            return 2
        return 1

    return [plain_source_note(study, state.primary_question) for study in sorted(studies, key=priority)[:5]]


CAUSE_THEME_KEYWORDS = {
    "genetics": ("genetic", "gene", "hla", "variant", "hereditary", "mendelian"),
    "immune system confusion": ("autoimmune", "immune", "autoantibod", "b cell", "t cell", "cytokine", "interferon"),
    "inflammation": ("inflammation", "inflammatory", "growth factor", "tgf", "egf", "vegf"),
    "glands and dry-eye/dry-mouth damage": ("ocular", "salivary", "lacrimal", "dry eye", "dry mouth", "gland"),
    "infection or environmental triggers": ("infection", "virus", "viral", "environment", "exposure", "smoking", "pollution"),
    "hormones and sex differences": ("female", "women", "estrogen", "sex", "hormone"),
}


def detected_cause_themes(state: ResearchState) -> list[str]:
    text = " ".join(" ".join([study.citation, *study.primary_outcomes]).lower() for study in state.included_studies)
    return [theme for theme, keywords in CAUSE_THEME_KEYWORDS.items() if any(keyword in text for keyword in keywords)]


def short_conclusion_lines(state: ResearchState) -> list[str]:
    studies = [study for study in state.included_studies if not study.source_id.startswith(MOCK_SOURCE_PREFIXES)] or state.included_studies
    source_ids = [study.source_id for study in studies]
    if state.mode == ResearchMode.MARKET_RESEARCH:
        direct_count = sum(1 for study in studies if study.directness == "DIRECT")
        indirect_count = max(0, len(studies) - direct_count)
        return [
            "- Simple answer: Mental Trainer commercial readiness should be decided from buyer pain, beta activation, pricing anchors, and proof requirements, not from general product optimism.",
            f"- This first pass found {direct_count} direct market-readiness evidence items and {indirect_count} indirect items in the configured mock/internal source categories.",
            "- The strongest next move is a narrow beta-readiness test: define one target user, one painful job-to-be-done, one paid or commitment-based offer, and 5-10 external beta users.",
            "- Pricing should stay provisional until competitor anchors and user willingness-to-pay are captured. Treat any price as a testable hypothesis.",
            "- The current evidence is enough to plan the beta research workflow, but not enough to claim the product is sale-ready.",
        ]
    has_pubmed = any(source_id.startswith("pubmed_") for source_id in source_ids)
    has_trials = any(source_id.startswith("clinicaltrials_") for source_id in source_ids)
    topic = question_topic(state.primary_question)
    if not source_ids:
        return ["- I could not find usable live sources for this run, so I cannot make a research-based summary yet."]

    joined = " ".join(" ".join([study.citation, *study.primary_outcomes]).lower() for study in studies)
    cause_relevant = [study for study in studies if any(word in " ".join([study.citation, *study.primary_outcomes]).lower() for word in ("genetic", "gene", "etiology", "cause", "immune", "inflammation", "environment", "infection", "growth factor", "cytokine", "interferon", "cancer", "tumor", "tumour"))]
    treatment_like = [study for study in studies if any(word in " ".join([study.citation, *study.primary_outcomes]).lower() for word in ("therapy", "treatment", "trial", "efficacy", "safety", "topical", "anti-inflammatory"))]

    if topic == "cancer":
        lines = ["- Simple answer: reducing inflammation can help in some parts of cancer prevention or treatment, but it is not a general cure for cancer."]
        lines.append("- Why: long-term inflammation can help damaged cells survive, grow, and attract blood vessels. That can make some cancers more likely to start or progress.")
        if asks_about_inflammation_control(state.primary_question):
            lines.append("- So yes, inflammation is a real cancer target. But the useful question is which inflammation pathway, in which cancer, and at what stage. Blocking the wrong part of inflammation could do nothing or even weaken the immune system's ability to fight the tumor.")
        lines.append("- Bottom line for a 15-year-old: inflammation can act like fuel around some cancers, but cancer is not just fire. You cannot fight all cancer just by 'turning off inflammation'.")
    elif topic == "sjogren":
        lines = ["- The most likely answer is: Sjogren's is not caused by one simple thing. It looks like the immune system starts attacking moisture-making glands by mistake."]
        lines.append("- For Sjogren's specifically: the body seems to target glands that make tears and saliva. That explains dry eyes and dry mouth, and the same immune problem can sometimes affect other organs.")
        if asks_about_inflammation_control(state.primary_question):
            lines.append("- About stopping inflammation: yes, reducing harmful inflammation can help control symptoms and protect organs in Sjogren's. But it is not the same as curing Sjogren's, because the deeper immune-system mistake can remain.")
            lines.append("- In simple words: calming inflammation may reduce damage and symptoms, but it may not turn off the disease at its root.")
        lines.append("- Bottom line for a 15-year-old: your immune system is like a security system. In Sjogren's, it seems to mistake parts of your own body for a threat.")
    elif topic == "autoimmune":
        lines = ["- Simple answer: autoimmune diseases usually happen when the immune system attacks the body by mistake."]
        lines.append("- The answer is usually not one cause. It is usually a mix of genes, immune-system misfiring, inflammation, and possible outside triggers.")
    else:
        lines = ["- Simple answer: inflammation can be helpful or harmful. It helps fight danger, but long-lasting inflammation can damage tissue and support disease."]
        if asks_about_inflammation_control(state.primary_question):
            lines.append("- Reducing harmful inflammation can be useful, but whether it helps depends completely on the disease and the exact inflammation pathway.")

    themes = detected_cause_themes(state)
    if themes and topic != "cancer":
        lines.append(f"- The strongest cause-related ideas in the sources are: {', '.join(themes[:5])}.")
    if topic == "cancer" and "inflammation" in joined:
        lines.append("- The retrieved sources do connect cancer with inflammation, but this first pass does not yet prove that an anti-inflammatory approach improves survival for a specific cancer.")
    if asks_about_outside_triggers(state.primary_question):
        lines.append("- About outside triggers: possible, but usually not one proven trigger. Researchers often look at infections, environmental exposures, smoking/pollution, stress, diet, and hormones. These may help start or worsen disease in some people, but they are not a simple confirmed cause for everyone.")
    if cause_relevant:
        lines.append(f"- {len(cause_relevant)} of the retrieved sources look directly useful for this question.")
    if treatment_like:
        lines.append(f"- {len(treatment_like)} sources look more about treatment or clinical studies, so I would read them as treatment clues, not proof of cause.")
    if has_trials:
        lines.append("- Clinical-trial records should be read as 'what researchers are testing', not as proof that the idea works.")
    elif has_pubmed:
        lines.append("- The PubMed papers are the main sources to read first, because they are closer to biology and mechanisms.")
    return lines


def generate_final_report(state: ResearchState) -> str:
    profile = uses_autoimmune_course_profile(state.mode, state.original_user_request)
    sections = ["# Final Research Report"]
    if profile:
        sections.append("## Short Answer\n\n" + autoimmune_short_answer(state))
        sections.append("## Findings\n\n" + autoimmune_findings_table(state))
    sections.append("## Research Question\n\n" + state.primary_question)
    if profile and state.original_user_request.strip() != state.primary_question.strip():
        sections.append("## Original Request\n\n" + state.original_user_request.strip())
    if state.show_technical_details:
        sections.append("## Research Method\n\nPhase 1 LangGraph orchestration with live search when enabled. Mock sources are used only when live search is disabled. Workflow: planner -> executor -> evidence_analyst -> critic -> synthesizer -> supervisor.")
        advance_lines = [
            f"- Advances completed: {state.iteration_count}",
            f"- Advances required before tests: {state.required_advances_before_tests}",
            f"- Test focus policy: {state.test_focus_policy}",
            *[f"- {item}" for item in state.advance_log],
        ]
        sections.append("## Advance Tracking\n\n" + "\n".join(advance_lines))
        coverage_lines = "\n".join(
            "- "
            + f"{record.source} | query: {record.query} | date: {record.search_date.date().isoformat()} | "
            + f"results: {record.result_count} | ids: {', '.join(record.relevant_result_ids) or 'none'}"
            for record in state.search_coverage
        )
        sections.append("## Search Coverage\n\n" + (coverage_lines or "- No search coverage records available."))
    if state.show_search_sources:
        sections.append("## Search Sources\n\n" + chr(10).join("- " + line for line in source_focus_lines()))
    if state.show_complementary_domains:
        sections.append("## Complementary Medicine Domains\n\n" + chr(10).join("- " + domain for domain in COMPLEMENTARY_MEDICINE_DOMAINS))
    if state.mode == ResearchMode.IDEA_EXPLORATION:
        mechanism_lines = "\n".join(f"- {item}" for item in state.mechanism_map)
        bridge_lines = "\n".join(f"- {item.get('inference_id', 'BI')}: {item.get('text', '')} | confidence: {item.get('confidence', 'UNKNOWN')}" for item in state.bridge_inferences)
        falsification_lines = "\n".join(f"- {item}" for item in state.falsification_tests)
        sections.append("## Idea Exploration\n\n" + f"Explored idea: {state.explored_idea or state.primary_question}\n\n" + "## Mechanism Map\n\n" + f"{mechanism_lines or '- No mechanism map generated.'}\n\n" + "## Bridge Inferences\n\n" + f"{bridge_lines or '- No bridge inferences generated.'}\n\n" + "## Falsification Tests\n\n" + f"{falsification_lines or '- No falsification tests generated.'}")
    if profile:
        sections.append("## What Was Searched\n\n" + autoimmune_search_log(state))
    else:
        sections.append("## Simple Answer\n\n" + "\n".join(short_conclusion_lines(state)))
    sections.append("## What The Sources Say\n\n" + ("\n".join(source_insight_lines(state)) or "- No source notes available."))
    direct_lines = "\n".join(
        f"- {study.study_id}: {study.citation} ({study.source_id})"
        for study in state.included_studies
        if study.directness == "DIRECT"
    )
    indirect_lines = "\n".join(
        f"- {study.study_id}: {study.citation} ({study.source_id}; directness: {study.directness})"
        for study in state.included_studies
        if study.directness != "DIRECT"
    )
    sections.append("## Direct Evidence\n\n" + (direct_lines or "- No direct evidence records were included in this run."))
    sections.append("## Indirect Evidence\n\n" + (indirect_lines or "- No indirect evidence records were included in this run."))
    claim_lines = "\n".join(
        f"- {claim.claim_id}: {claim.text} | type: {claim.claim_type} | strength: {claim.evidence_strength} | confidence: {claim.confidence_score} | sources: {', '.join(claim.traceability.get('source_ids', []))}"
        for claim in state.claims
    )
    sections.append("## Major Claims\n\n" + (claim_lines or "- No claims were ready for reporting."))
    if state.contradictions:
        sections.append("## Contradictory Evidence\n\n" + "\n".join(f"- {item}" for item in state.contradictions))
    if state.show_technical_details:
        branch_lines = "\n".join(f"- {branch.branch_id}: {branch.title} | status: {branch.status} | stop: {branch.stop_reason or 'not stopped'}" for branch in [*state.completed_branches, *state.active_branches, *state.unexplored_branches])
        sections.append("## Branch Decisions\n\n" + (branch_lines or "- No branch decisions recorded."))
        critic_lines = "\n".join(f"- {review.review_id}: issues: {'; '.join(review.critical_issues)} | confidence reduction: {review.confidence_reduction}" for review in state.critic_reviews)
        sections.append("## Critic Review\n\n" + (critic_lines or "- No critic review recorded."))
        synthesis_lines = "\n".join(f"- {synthesis.synthesis_id}: direct: {synthesis.direct_evidence_summary} indirect: {synthesis.indirect_evidence_summary}" for synthesis in state.syntheses)
        sections.append("## Evidence Synthesis\n\n" + (synthesis_lines or "- No synthesis recorded."))
        event_lines = "\n".join(
            f"- {event.timestamp.date().isoformat()} | {event.agent} | {event.action} | {event.output_summary}"
            for event in state.event_log
        )
        sections.append("## Action Log\n\n" + (event_lines or "- No action log entries recorded."))
    if state.show_limitations:
        if state.mode == ResearchMode.MARKET_RESEARCH:
            sections.append("## Limitations\n\n- This is a first-pass market research synthesis, not a validated go-to-market decision.\n- Mock/internal market-source categories do not replace real customer interviews, competitor screenshots, pricing pages, conversion data, or beta usage metrics.\n- Willingness-to-pay and activation evidence must be tested with actual target users before treating the product as sale-ready.\n- This is research organization support, not a launch approval.")
        else:
            sections.append("## Limitations\n\n- This is a first-pass research synthesis, not a full systematic review.\n- PubMed abstracts can omit important methods, limitations, conflicts of interest, and negative findings from the full text.\n- ClinicalTrials.gov registry data can describe planned or completed studies, but does not by itself establish effectiveness or causality.\n- This is research organization support, not diagnosis or treatment advice.")
    unknown_lines = "\n".join(f"- {item}" for item in sorted(set(state.unknowns))) or "- No unknowns recorded."
    inaccessible_lines = "\n".join(f"- {item.get('source_id', 'UNKNOWN')}: {item.get('reason', 'UNKNOWN')}" for item in state.inaccessible_sources) or "- No inaccessible sources recorded."
    sections.append("## Unknowns\n\n" + unknown_lines)
    sections.append("## Inaccessible Evidence\n\n" + inaccessible_lines)
    if state.show_technical_details:
        stopping_lines = [state.stopping_reason or "UNKNOWN", "", *[f"- {item}" for item in state.stopping_evidence]]
        if state.remaining_uncertainty:
            stopping_lines.extend(["", "Remaining uncertainty:", *[f"- {item}" for item in state.remaining_uncertainty]])
        if state.recommended_future_work:
            stopping_lines.extend(["", "Recommended future work:", *[f"- {item}" for item in state.recommended_future_work]])
        sections.append("## Why Research Stopped\n\n" + "\n".join(stopping_lines))
        self_check_lines = "\n".join(f"- {key}: {value}" for key, value in state.self_check.items())
        sections.append("## Research Self-Check\n\n" + (self_check_lines or "- Self-check not generated."))
    next_step_lines = "\n".join(f"- {item}" for item in state.recommended_future_work) or "- No recommended next research steps recorded."
    unexplored_lines = "\n".join(f"- {branch.branch_id}: {branch.title} | expected information gain: {branch.expected_information_gain}" for branch in state.unexplored_branches) or "- No unexplored branches remain in the current state."
    sections.append("## Unexplored Research Branches\n\n" + unexplored_lines)
    sections.append("## Recommended Next Research Steps\n\n" + next_step_lines)
    if state.show_references:
        reference_lines = "\n".join(f"- {study.study_id}: {study.citation} ({study.source_id})" for study in state.included_studies)
        sections.append("## References\n\n" + reference_lines)
    if profile:
        sections.append("## Open Questions\n\n" + autoimmune_open_questions(state))
        sections.append("## Hypotheses To Test Next\n\n" + autoimmune_hypothesis_lines(state))
    return "\n\n".join(sections).strip() + "\n"


def build_research_graph():
    graph = StateGraph(GraphState)
    graph.add_node("planner", planner)
    graph.add_node("executor", executor)
    graph.add_node("evidence_analyst", evidence_analyst)
    graph.add_node("critic", critic)
    graph.add_node("synthesizer", synthesizer)
    graph.add_node("supervisor", supervisor)
    graph.add_edge(START, "planner")
    graph.add_edge("planner", "executor")
    graph.add_edge("executor", "evidence_analyst")
    graph.add_edge("evidence_analyst", "critic")
    graph.add_edge("critic", "synthesizer")
    graph.add_edge("synthesizer", "supervisor")
    graph.add_conditional_edges("supervisor", route_after_supervisor, {"executor": "executor", "__end__": END})
    return graph.compile()


def run_research_graph(state: ResearchState) -> ResearchState:
    result = build_research_graph().invoke({"research": state.model_dump(mode="json")})
    return ResearchState.model_validate(result["research"])
