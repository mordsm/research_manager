from __future__ import annotations

from app.schemas.research import BranchStatus, ResearchState, SupervisorDecision
from app.workflows.research_graph import run_research_graph


def test_graph_execution_creates_plan_studies_claims_and_report():
    state = ResearchState(original_user_request="Does intervention X improve outcome Y?")

    result = run_research_graph(state)

    assert result.research_plan is not None
    assert result.primary_question == "Does intervention X improve outcome Y?"
    assert len(result.included_studies) >= 2
    assert len(result.claims) == 1
    assert result.supervisor_decision == SupervisorDecision.STOP
    assert result.final_report is not None


def test_supervisor_stops_after_configured_iterations():
    state = ResearchState(original_user_request="What evidence exists for X?")

    result = run_research_graph(state)

    assert result.iteration_count == 3
    assert result.supervisor_decision == SupervisorDecision.STOP
    assert result.stopping_reason == "RESOURCE_LIMIT"
    assert result.required_advances_before_tests == 3
    assert len(result.advance_log) == 3
    assert all(item.startswith("Advance ") for item in result.advance_log)


def test_claim_evidence_traceability():
    state = ResearchState(original_user_request="Can X cause Y?")

    result = run_research_graph(state)
    study_source_ids = {study.source_id for study in result.included_studies}
    claim = result.claims[0]

    assert claim.traceability["source_ids"]
    assert set(claim.traceability["source_ids"]).issubset(study_source_ids)
    assert claim.supporting_studies or claim.contradicting_studies


def test_search_coverage_records_query_counts_and_result_ids():
    state = ResearchState(original_user_request="Can X cause Y?")

    result = run_research_graph(state)

    assert result.search_coverage
    coverage = result.search_coverage[0]
    assert coverage.query == "Can X cause Y?"
    assert coverage.result_count > 0
    assert coverage.relevant_result_ids
    assert coverage.pagination_or_depth != "UNKNOWN"


def test_technical_report_includes_search_coverage():
    state = ResearchState(original_user_request="Can X cause Y?", show_technical_details=True)

    result = run_research_graph(state)

    assert result.final_report is not None
    assert "## Advance Tracking" in result.final_report
    assert "Advances completed: 3" in result.final_report
    assert "Advances required before tests: 3" in result.final_report
    assert "## Search Coverage" in result.final_report
    assert "query: Can X cause Y?" in result.final_report
    assert "## Branch Decisions" in result.final_report
    assert "## Critic Review" in result.final_report
    assert "## Evidence Synthesis" in result.final_report



def test_medical_research_sources_and_complementary_domains_are_planned():
    state = ResearchState(original_user_request="What new treatments may help chronic migraine?")

    result = run_research_graph(state)

    assert result.research_plan is not None
    assert "PubMed" in result.research_plan.search_domains
    assert "ClinicalTrials.gov" in result.research_plan.search_domains
    assert "NCCIH" in result.research_plan.search_domains
    assert "exercise and supervised physical activity" in result.research_plan.search_domains
    assert "yoga and breathwork" in result.research_plan.search_domains


def test_medical_research_report_hides_optional_sections_by_default():
    state = ResearchState(original_user_request="What alternative treatments may help insomnia?")

    result = run_research_graph(state)

    assert result.final_report is not None
    assert "## Simple Answer" in result.final_report
    assert "## What The Sources Say" in result.final_report
    assert "## Search Sources" not in result.final_report
    assert "## Complementary Medicine Domains" not in result.final_report
    assert "## Limitations" not in result.final_report
    assert "## References" not in result.final_report


def test_medical_research_report_includes_requested_optional_sections():
    state = ResearchState(
        original_user_request="What alternative treatments may help insomnia?",
        show_search_sources=True,
        show_complementary_domains=True,
        show_limitations=True,
        show_references=True,
    )

    result = run_research_graph(state)

    assert result.final_report is not None
    assert "PubMed" in result.final_report
    assert "ClinicalTrials.gov" in result.final_report
    assert "NCCIH" in result.final_report
    assert "yoga and breathwork" in result.final_report
    assert "not diagnosis or treatment advice" in result.final_report
    assert "## References" in result.final_report




def test_idea_exploration_mode_creates_bridge_inference_and_falsification_tests():
    from app.schemas.research import ResearchMode

    state = ResearchState(
        original_user_request="Could gut inflammation connect autoimmune disease and Parkinson's?",
        mode=ResearchMode.IDEA_EXPLORATION,
    )

    result = run_research_graph(state)

    assert result.mode == ResearchMode.IDEA_EXPLORATION
    assert result.explored_idea == "Could gut inflammation connect autoimmune disease and Parkinson's?"
    assert result.mechanism_map
    assert result.bridge_inferences
    assert result.falsification_tests
    assert len(result.falsification_tests) <= 3
    assert result.final_report is not None
    assert "## Idea Exploration" in result.final_report
    assert "## Bridge Inferences" in result.final_report
    assert "## Falsification Tests" in result.final_report


def test_cancer_inflammation_answer_does_not_use_sjogren_template():
    state = ResearchState(original_user_request="Stopping inflammation as a way to fight cancer")

    result = run_research_graph(state)

    assert result.final_report is not None
    assert "general cure for cancer" in result.final_report
    assert "Sjogren" not in result.final_report


def test_sjogren_inflammation_question_answers_inflammation_control():
    state = ResearchState(original_user_request="Will stopping inflammation help with Sjogren syndrome?")

    result = run_research_graph(state)

    assert result.final_report is not None
    assert "About stopping inflammation" in result.final_report
    assert "not the same as curing Sjogren" in result.final_report


def test_market_research_mode_uses_market_sources_and_report_language():
    from app.schemas.research import ResearchMode

    state = ResearchState(
        original_user_request="What evidence and market research should shape Mental Trainer commercial readiness?",
        mode=ResearchMode.MARKET_RESEARCH,
        show_technical_details=True,
    )

    result = run_research_graph(state)

    assert result.research_plan is not None
    assert "customer discovery" in result.research_plan.search_domains
    assert "competitor and pricing scan" in result.research_plan.search_domains
    assert "beta readiness" in result.research_plan.search_domains
    assert result.final_report is not None
    assert "Mental Trainer commercial readiness" in result.final_report
    assert "beta-readiness test" in result.final_report
    assert "Pricing should stay provisional" in result.final_report
    assert "inflammation can be helpful or harmful" not in result.final_report
    assert "PubMed abstracts" not in result.final_report
    assert all(study.source_id.startswith("market_mock_") for study in result.included_studies)


def test_branch_critic_synthesis_and_stopping_metadata_are_recorded():
    state = ResearchState(original_user_request="Can X cause Y?", show_technical_details=True)

    result = run_research_graph(state)

    assert result.candidate_branches
    assert result.completed_branches
    assert all(branch.status == BranchStatus.COMPLETED for branch in result.completed_branches)
    assert result.unexplored_branches
    assert result.critic_reviews
    assert result.critic_reviews[-1].critical_issues
    assert result.syntheses
    assert result.syntheses[-1].direct_evidence_summary != "UNKNOWN"
    assert result.stopping_evidence
    assert result.remaining_uncertainty
    assert result.recommended_future_work
    assert len(result.recommended_future_work) <= 3
    assert all("targeted tests" in item for item in result.recommended_future_work)


def test_event_log_records_workflow_actions_for_reproducibility():
    state = ResearchState(original_user_request="Can X cause Y?")

    result = run_research_graph(state)

    actions = [event.action for event in result.event_log]
    assert "PLAN_RESEARCH" in actions
    assert "EXECUTE_SEARCH" in actions
    assert "ANALYZE_EVIDENCE" in actions
    assert "CRITIQUE" in actions
    assert "SYNTHESIZE" in actions
    assert "STOP_RESEARCH" in actions
    assert result.self_check["strongest_supporting_evidence"] != "INSUFFICIENT"


def test_default_report_includes_definition_of_done_sections():
    state = ResearchState(original_user_request="Can X cause Y?")

    result = run_research_graph(state)

    assert result.final_report is not None
    assert "## Direct Evidence" in result.final_report
    assert "## Indirect Evidence" in result.final_report
    assert "## Major Claims" in result.final_report
    assert "## Unknowns" in result.final_report
    assert "## Inaccessible Evidence" in result.final_report
    assert "## Unexplored Research Branches" in result.final_report
    assert "## Recommended Next Research Steps" in result.final_report
