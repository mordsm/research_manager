from app.domain.autoimmune_course import annotate_autoimmune_course_source
from app.schemas.research import ResearchMode, ResearchState
from app.workflows.research_graph import run_research_graph


def test_autoimmune_course_profile_keeps_fasting_and_vagus_tracks_separate():
    state = ResearchState(
        original_user_request="האם קיימות ראיות שבני אדם להתערבות לא-תרופתית שמשנה את מהלך מחלת שיוגרן?",
        mode=ResearchMode.AUTOIMMUNE_COURSE,
        live_search=False,
    )

    result = run_research_graph(state)

    assert result.mode == ResearchMode.AUTOIMMUNE_COURSE
    assert "durably changes the course of Sjögren's disease" in result.primary_question
    titles = [branch.title for branch in result.candidate_branches]
    assert "Diet, food avoidance, and separate fasting types" in titles
    assert "Vagus nerve stimulation by modality" in titles
    assert any("intermittent fasting" in branch.description for branch in result.candidate_branches)
    assert any("external ear stimulation" in branch.description for branch in result.candidate_branches)
    assert result.final_report is not None
    assert result.final_report.startswith("# Final Research Report\n\n## Short Answer")
    assert "No verified human evidence in this run" in result.final_report
    assert "| Disease | Intervention | Study type and sample size | Outcome and follow-up | Limitations | Verified source |" in result.final_report
    assert "## What Was Searched" in result.final_report
    assert "Cochrane Library" in result.final_report
    assert "not searched" in result.final_report.lower() or "were not queried" in result.final_report
    assert "## Open Questions" in result.final_report
    assert "fasting-mimicking diet, and water fasting" in result.final_report
    assert "rheumatoid arthritis is not Sjögren's disease" in result.final_report
    assert "15-year-old" not in result.final_report


def test_isolated_substance_and_vagus_modality_are_not_generalized():
    isolated = annotate_autoimmune_course_source(
        {
            "source_id": "pubmed_100",
            "title": "Omega-3 capsules in Sjogren syndrome",
            "citation": "Omega-3 capsules in Sjogren syndrome. 2020. PMID:100",
            "abstract": "Patients received isolated omega-3 capsules for 8 weeks. ESSPRI improved.",
            "study_type": "randomized controlled trial",
            "database": "PubMed",
            "url": "https://pubmed.ncbi.nlm.nih.gov/100/",
            "pmid": "100",
            "year": 2020,
        }
    )
    combined_fasting = annotate_autoimmune_course_source(
        {
            "source_id": "pubmed_101",
            "title": "Intermittent fasting and a fasting-mimicking diet in Sjogren syndrome",
            "citation": "Combined fasting methods. PMID:101",
            "abstract": "The protocol mixed intermittent fasting and a fasting-mimicking diet.",
            "study_type": "randomized controlled trial",
            "database": "PubMed",
            "url": "https://pubmed.ncbi.nlm.nih.gov/101/",
            "pmid": "101",
        }
    )
    behavioral = annotate_autoimmune_course_source(
        {
            "source_id": "pubmed_102",
            "title": "Slow breathing practice proposed to stimulate the vagus nerve in Sjogren syndrome",
            "citation": "Breathing practice. PMID:102",
            "abstract": "A behavioral breathing practice was proposed to affect vagus nerve activity.",
            "study_type": "observational study",
            "database": "PubMed",
            "url": "https://pubmed.ncbi.nlm.nih.gov/102/",
            "pmid": "102",
        }
    )

    assert isolated["intervention_form"] == "isolated_or_concentrated"
    assert isolated["outcome_class"] == "symptom_relief"
    assert any("food it came from" in item for item in isolated["major_limitations"])
    assert any("separately" in item for item in combined_fasting["major_limitations"])
    noninvasive = annotate_autoimmune_course_source(
        {
            "source_id": "pubmed_37032583",
            "title": "The Effects of Noninvasive Vagus Nerve Stimulation on Fatigue in Participants With Primary Sjogren's Syndrome.",
            "citation": "Noninvasive vagus nerve stimulation. PMID:37032583",
            "abstract": "Participants used active or sham noninvasive vagus nerve stimulation devices.",
            "study_type": "randomized controlled trial",
            "database": "PubMed",
            "url": "https://pubmed.ncbi.nlm.nih.gov/37032583/",
            "pmid": "37032583",
        }
    )

    assert behavioral["intervention_form"] == "behavioral_vagus_practice"
    assert noninvasive["intervention_form"] == "noninvasive_vagus_stimulation"
    assert any("not evidence about an implanted stimulator" in item for item in behavioral["major_limitations"])


def test_sjogren_inflammation_question_stays_on_the_general_report():
    state = ResearchState(original_user_request="Will stopping inflammation help with Sjogren syndrome?", live_search=False)

    result = run_research_graph(state)

    assert result.mode == ResearchMode.EVIDENCE_REVIEW
    assert "## Short Answer" not in result.final_report
    assert "About stopping inflammation" in result.final_report
