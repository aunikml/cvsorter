"""
Comprehensive tests for Phase 3 Recruitment AI Assistant & CV Sorting Engine.

Covers all 12 conversational scenarios, JD analysis caching, deterministic weighted
ranking, result-limit reuse (10..30), workspace data isolation, and RBAC enforcement.
"""

from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.test import APITestCase

from apps.accounts.models import UserRole
from apps.candidates.models import Candidate, CandidateProfile
from apps.documents.models import Document, FileType, ProcessingStatus, StageStatus
from apps.embeddings.models import CVChunk
from apps.processing.models import CVContent
from apps.recruitment_ai.models import RankedCandidate, SearchResultSet
from apps.recruitment_ai.services.gemini_client import GeminiCallResult
from apps.recruitment_ai.services.ranking_engine import (
    RankingEngineService,
    RankingValidationError,
)
from apps.workspaces.models import RecruitmentWorkspace

User = get_user_model()


@override_settings(REQUIRE_API_AUTH=True, GEMINI_API_KEY="")
class Phase3RecruitmentAITests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="ai_admin", password="Password123!", is_staff=True
        )
        self.admin.role_profile.role = UserRole.ADMIN
        self.admin.role_profile.save()

        self.recruiter = User.objects.create_user(
            username="ai_recruiter", password="Password123!"
        )
        self.recruiter.role_profile.role = UserRole.RECRUITER
        self.recruiter.role_profile.save()

        self.reviewer = User.objects.create_user(
            username="ai_reviewer", password="Password123!"
        )
        self.reviewer.role_profile.role = UserRole.REVIEWER
        self.reviewer.role_profile.save()

        self.workspace_a = RecruitmentWorkspace.objects.create(
            workspace_name="Programme Manager Intake",
            job_title="Programme Manager",
            department="Education",
            job_description=(
                "Lead multi-year international development programmes, manage teams, "
                "oversee budgets, and drive B2B stakeholder partnerships. "
                "Requires 5+ years experience and a Master's or Bachelor's degree."
            ),
            status="active",
            created_by=self.admin,
        )

        self.workspace_b = RecruitmentWorkspace.objects.create(
            workspace_name="Isolated Workspace B",
            job_title="Software Architect",
            department="Engineering",
            job_description="Design distributed systems.",
            status="active",
            created_by=self.admin,
        )

        # Create 32 candidates in workspace A (testing limits 10, 20, 30) with multiple chunks each
        self.candidates_a = []
        for i in range(1, 33):
            is_sales = i % 2 == 0
            is_intl = i % 3 == 0
            years = 7 if i <= 15 else 3
            cand = Candidate.objects.create(
                full_name=f"Candidate {i:02d}",
                email=f"cand{i:02d}@example.com",
                professional_summary=(
                    f"{years} years experience in programme management"
                    + (", B2B sales experience" if is_sales else "")
                    + (", international development projects" if is_intl else "")
                ),
            )
            CandidateProfile.objects.create(
                candidate=cand,
                education=["Master of Business Administration" if i <= 20 else "Bachelor of Arts"],
                professional_experience=[
                    f"Senior Manager ({2025 - years}-2025): Led programme delivery"
                    + (" and enterprise sales" if is_sales else "")
                ],
                technical_skills=["Project Management", "Budgeting"]
                + (["Sales Strategy"] if is_sales else [])
                + (["International Development"] if is_intl else []),
            )
            doc = Document.objects.create(
                candidate=cand,
                workspace=self.workspace_a,
                original_filename=f"candidate_{i:02d}.pdf",
                stored_file=f"cvs/2026/12/cand_{i:02d}.pdf",
                file_type=FileType.PDF,
                file_hash=f"{i:064d}",
                file_size=1024,
                processing_status=ProcessingStatus.COMPLETED,
                markdown_status=StageStatus.COMPLETED,
                vectorization_status=StageStatus.COMPLETED,
            )
            CVContent.objects.create(
                document=doc,
                extracted_text=cand.professional_summary,
                markdown_content=(
                    f"# {cand.full_name}\n\n"
                    f"## Professional Summary\n{cand.professional_summary}\n\n"
                    f"## Professional Experience\nSenior Manager ({2025 - years}-2025)\n"
                    + ("Managed regional sales pipelines.\n" if is_sales else "")
                    + ("Directed international development grants.\n" if is_intl else "")
                    + "\n## Education\nMaster of Business Administration\n"
                ),
                page_count=2,
            )
            # Multiple chunks per candidate to ensure chunk aggregation never duplicates candidates
            for chunk_idx in range(2):
                CVChunk.objects.create(
                    document=doc,
                    candidate=cand,
                    workspace=self.workspace_a,
                    chunk_index=chunk_idx,
                    section_name="Professional Experience" if chunk_idx == 0 else "Education",
                    content=f"Chunk {chunk_idx} for {cand.full_name}",
                    content_hash=f"{i:063d}{chunk_idx}",
                )
            self.candidates_a.append(cand)

        # Create a candidate exclusively in workspace B to verify strict workspace isolation
        self.cand_b = Candidate.objects.create(
            full_name="Workspace B Secret Candidate",
            email="secretb@example.com",
        )
        doc_b = Document.objects.create(
            candidate=self.cand_b,
            workspace=self.workspace_b,
            original_filename="secret_b.pdf",
            stored_file="cvs/2026/12/secret_b.pdf",
            file_type=FileType.PDF,
            file_hash="b" * 64,
            file_size=1024,
            processing_status=ProcessingStatus.COMPLETED,
            markdown_status=StageStatus.COMPLETED,
        )
        CVContent.objects.create(
            document=doc_b,
            extracted_text="Distributed systems architect",
            markdown_content="# Workspace B Secret Candidate\n\n## Professional Experience\nDistributed systems",
            page_count=1,
        )

    def test_unauthenticated_and_rbac_enforcement(self):
        # Unauthenticated blocked
        self.assertEqual(
            self.client.post(
                f"/api/recruitment-ai/workspaces/{self.workspace_a.id}/analyze-jd/"
            ).status_code,
            401,
        )

        # Reviewer cannot mutate JD weights or send search messages, but can read
        self.client.force_authenticate(user=self.reviewer)
        self.assertEqual(
            self.client.get(
                f"/api/recruitment-ai/workspaces/{self.workspace_a.id}/analyze-jd/"
            ).status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                f"/api/recruitment-ai/workspaces/{self.workspace_a.id}/conversations/"
            ).status_code,
            403,
        )

    def test_weight_validation_enforces_exact_100(self):
        with self.assertRaises(RankingValidationError):
            RankingEngineService.validate_weights(
                [{"criterion": "A", "weight": 60}, {"criterion": "B", "weight": 30}]
            )

        self.client.force_authenticate(user=self.recruiter)
        bad_resp = self.client.post(
            f"/api/recruitment-ai/workspaces/{self.workspace_a.id}/analyze-jd/",
            {
                "evaluation_criteria": [
                    {"criterion": "Experience", "weight": 50},
                    {"criterion": "Skills", "weight": 20},
                ]
            },
            format="json",
        )
        self.assertEqual(bad_resp.status_code, 400)

    def test_all_12_recruiter_conversations_and_workspace_isolation(self):
        self.client.force_authenticate(user=self.recruiter)

        # Analyze JD (cached)
        jd_resp = self.client.post(
            f"/api/recruitment-ai/workspaces/{self.workspace_a.id}/analyze-jd/",
            {},
            format="json",
        )
        self.assertEqual(jd_resp.status_code, 200)
        self.assertEqual(
            sum(c["weight"] for c in jd_resp.data["evaluation_criteria"]),
            100,
        )

        # Create conversation
        conv_resp = self.client.post(
            f"/api/recruitment-ai/workspaces/{self.workspace_a.id}/conversations/",
            {"title": "Programme Manager Screening"},
            format="json",
        )
        self.assertEqual(conv_resp.status_code, 201)
        conv_id = conv_resp.data["id"]

        def send(msg):
            resp = self.client.post(
                f"/api/recruitment-ai/conversations/{conv_id}/message/",
                {"message": msg},
                format="json",
            )
            self.assertEqual(resp.status_code, 200, resp.data)
            return resp.data

        # 1. "Show me the best 10 candidates for this position."
        r1 = send("Show me the best 10 candidates for this position.")
        self.assertEqual(r1["intent"]["intent"], "INITIAL_CANDIDATE_SEARCH")
        self.assertEqual(len(r1["result_set"]["ranked_candidates"]), 10)
        rs1_id = r1["result_set"]["id"]
        # Assistant message must link to its result set for inline conversation result blocks
        self.assertEqual(
            r1["assistant_message"]["structured_intent"].get("result_set_id"),
            rs1_id,
        )

        # Verify workspace isolation & no duplicate candidates
        names_1 = [c["candidate_name"] for c in r1["result_set"]["ranked_candidates"]]
        self.assertNotIn("Workspace B Secret Candidate", names_1)
        self.assertEqual(len(names_1), len(set(names_1)))

        # Verify scores are deterministic & reproducible on rerun
        session_id = r1["result_set"]["search_session"]
        rerun_resp = self.client.post(
            f"/api/recruitment-ai/search-sessions/{session_id}/rerun/"
        )
        self.assertEqual(rerun_resp.status_code, 200)
        self.assertEqual(
            [c["overall_score"] for c in rerun_resp.data["ranked_candidates"]],
            [c["overall_score"] for c in r1["result_set"]["ranked_candidates"]],
        )

        # 2. "Show me 20 instead."
        r2 = send("Show me 20 instead.")
        self.assertEqual(r2["intent"]["intent"], "CHANGE_RESULT_LIMIT")
        self.assertEqual(len(r2["result_set"]["ranked_candidates"]), 20)

        # 3. "Find candidates with sales experience as well."
        r3 = send("Find candidates with sales experience as well.")
        self.assertEqual(r3["intent"]["intent"], "ADDITIONAL_CRITERION_SEARCH")
        self.assertNotEqual(r3["result_set"]["id"], rs1_id)
        self.assertEqual(r3["result_set"]["search_type"], "additional_criterion")

        # 4. "Prioritize international development experience."
        r4 = send("Prioritize international development experience.")
        self.assertEqual(r4["intent"]["intent"], "ADDITIONAL_CRITERION_SEARCH")
        self.assertEqual(r4["result_set"]["search_type"], "additional_criterion")

        # 5. "Only include candidates with at least five years of relevant experience."
        r5 = send("Only include candidates with at least five years of relevant experience.")
        self.assertEqual(r5["intent"]["intent"], "REFINE_RANKING")
        for cand in r5["result_set"]["ranked_candidates"]:
            if cand["estimated_experience_years"] is not None:
                self.assertGreaterEqual(cand["estimated_experience_years"], 5.0)

        # 6. "Compare the top five."
        r6 = send("Compare the top five.")
        self.assertEqual(r6["intent"]["intent"], "CANDIDATE_COMPARISON")
        self.assertEqual(len(r6["comparison"]), 5)

        # Also test direct compare endpoint
        top_ids = [c["candidate"] for c in r5["result_set"]["ranked_candidates"][:3]]
        cmp_resp = self.client.post(
            "/api/recruitment-ai/candidates/compare/",
            {"candidate_ids": top_ids, "result_set_id": r5["result_set"]["id"]},
            format="json",
        )
        self.assertEqual(cmp_resp.status_code, 200)
        self.assertEqual(len(cmp_resp.data["candidates"]), 3)

        # 7. "Why is candidate A ranked higher than candidate B?"
        r7 = send("Why is Candidate 01 ranked higher than Candidate 16?")
        self.assertEqual(r7["intent"]["intent"], "CANDIDATE_EXPLANATION")
        self.assertTrue(bool(r7["assistant_message"]["content"]))

        # 8. "Remove the sales criterion."
        r8 = send("Remove the sales criterion.")
        self.assertEqual(r8["intent"]["intent"], "REMOVE_SEARCH_CRITERIA")

        # 9. "Go back to the original JD ranking."
        r9 = send("Go back to the original JD ranking.")
        self.assertEqual(r9["intent"]["intent"], "RESET_SEARCH")
        self.assertEqual(r9["result_set"]["search_type"], "jd_baseline")

        # 10. "Start a new search."
        r10 = send("Start a new search.")
        self.assertEqual(r10["intent"]["intent"], "RESET_SEARCH")

        # 11. "Show me the best 30 candidates."
        r11 = send("Show me the best 30 candidates.")
        self.assertEqual(r11["intent"]["intent"], "CHANGE_RESULT_LIMIT")
        self.assertEqual(len(r11["result_set"]["ranked_candidates"]), 30)

        # 12. "What qualifications are missing from the top candidates?"
        r12 = send("What qualifications are missing from the top candidates?")
        self.assertEqual(r12["intent"]["intent"], "CANDIDATE_EXPLANATION")
        self.assertTrue(bool(r12["assistant_message"]["content"]))

        # Verify distinct result sets preserved & candidate assessment endpoint works
        results_list = self.client.get(
            f"/api/recruitment-ai/conversations/{conv_id}/results/"
        )
        self.assertEqual(results_list.status_code, 200)
        self.assertGreaterEqual(len(results_list.data), 6)

        top_cand_id = r11["result_set"]["ranked_candidates"][0]["candidate"]
        assess_resp = self.client.get(
            f"/api/recruitment-ai/candidates/{top_cand_id}/assessment/?result_set_id={r11['result_set']['id']}"
        )
        self.assertEqual(assess_resp.status_code, 200)
        self.assertIn("criterion_scores", assess_resp.data)

    @override_settings(GEMINI_API_KEY="mock-key")
    @patch("apps.recruitment_ai.services.gemini_client.GeminiClientService.generate_json")
    @patch("apps.recruitment_ai.services.gemini_client.GeminiClientService.generate_text")
    def test_mocked_gemini_jd_intent_and_evaluation_flow(self, mock_text, mock_json):
        self.client.force_authenticate(user=self.recruiter)

        def json_side_effect(prompt, **kwargs):
            if "Extract a structured evaluation framework" in prompt or "Workspace Metadata" in prompt:
                return GeminiCallResult(
                    text="{}",
                    parsed_json={
                        "position_title": "Programme Manager",
                        "department": "Education",
                        "role_summary": "Lead education programmes.",
                        "evaluation_criteria": [
                            {"criterion": "Programme Experience", "weight": 50, "importance": "essential"},
                            {"criterion": "Leadership", "weight": 50, "importance": "important"},
                        ],
                    },
                    model_name="gemini-2.5-flash",
                    prompt_tokens=100,
                    output_tokens=80,
                    total_tokens=180,
                    estimated_cost_usd=0.000063,
                    usage_dict={"total_tokens": 180, "estimated_cost_usd": 0.000063},
                )
            if "Supported intents" in prompt:
                return GeminiCallResult(
                    text="{}",
                    parsed_json={
                        "intent": "INITIAL_CANDIDATE_SEARCH",
                        "criterion": None,
                        "result_limit": 10,
                        "preserve_context": True,
                        "create_separate_result_set": True,
                    },
                    model_name="gemini-2.5-flash",
                    prompt_tokens=120,
                    output_tokens=40,
                    total_tokens=160,
                    estimated_cost_usd=0.000042,
                    usage_dict={"total_tokens": 160, "estimated_cost_usd": 0.000042},
                )
            return GeminiCallResult(
                text="{}",
                parsed_json={
                    "candidate_id": "mock",
                    "criteria": [
                        {
                            "name": "Programme Experience",
                            "weight": 50,
                            "score": 88,
                            "evidence": [{"text": "Led programme delivery", "section": "Experience", "page": 1}],
                            "confidence": "high",
                            "assessment": "Strong evidence",
                        },
                        {
                            "name": "Leadership",
                            "weight": 50,
                            "score": 76,
                            "evidence": [{"text": "Senior Manager", "section": "Experience", "page": 1}],
                            "confidence": "medium",
                            "assessment": "Moderate evidence",
                        },
                    ],
                    "strengths": ["Strong programme management track record"],
                    "gaps": ["Verify exact budget size"],
                    "verification_required": ["Confirm team headcount managed"],
                    "estimated_experience_years": 7.0,
                    "relevant_qualifications": "MBA",
                },
                model_name="gemini-2.5-flash",
                prompt_tokens=300,
                output_tokens=150,
                total_tokens=450,
                estimated_cost_usd=0.000135,
                usage_dict={"total_tokens": 450, "estimated_cost_usd": 0.000135},
            )

        mock_json.side_effect = json_side_effect
        mock_text.return_value = GeminiCallResult(
            text="Here are the top 10 candidates evaluated against your Programme Manager JD.",
            model_name="gemini-2.5-flash",
            usage_dict={"total_tokens": 90, "estimated_cost_usd": 0.00002},
        )

        conv_resp = self.client.post(
            f"/api/recruitment-ai/workspaces/{self.workspace_a.id}/conversations/",
            {"title": "Mocked Gemini Run"},
            format="json",
        )
        conv_id = conv_resp.data["id"]

        msg_resp = self.client.post(
            f"/api/recruitment-ai/conversations/{conv_id}/message/",
            {"message": "Show me the best 10 candidates for this position."},
            format="json",
        )
        self.assertEqual(msg_resp.status_code, 200)
        top_cand = msg_resp.data["result_set"]["ranked_candidates"][0]
        # Deterministic weighted score: (88 * 50 + 76 * 50) / 100 = 82.00
        self.assertEqual(float(top_cand["overall_score"]), 82.0)
        self.assertGreater(len(top_cand["evidence"]), 0)

    @override_settings(GEMINI_API_KEY="mock-key")
    @patch("apps.recruitment_ai.services.gemini_client.GeminiClientService.generate_json")
    @patch("apps.recruitment_ai.services.gemini_client.GeminiClientService.generate_text")
    def test_cohort_summary_and_interactive_candidate_jd_fit_and_ask(
        self, mock_text, mock_json
    ):
        self.client.force_authenticate(user=self.recruiter)

        # 1. GET cohort summary immediately returns deterministic mix metrics
        cohort_get = self.client.get(
            f"/api/recruitment-ai/workspaces/{self.workspace_a.id}/cohort-summary/"
        )
        self.assertEqual(cohort_get.status_code, 200)
        self.assertEqual(cohort_get.data["unique_candidates"], 32)
        self.assertTrue(len(cohort_get.data["degree_mix"]) >= 1)
        self.assertIn("summary_narrative", cohort_get.data)

        # 2. POST cohort summary with mocked Gemini enrichment extracts full degree names, orgs & alma maters
        def json_side_effect(prompt, **kwargs):
            if "Extract accurate, full-name structured cohort metadata" in prompt:
                return GeminiCallResult(
                    text="{}",
                    parsed_json={
                        "highest_degree_level": "Master's / MBA",
                        "degrees": ["Master of Science in Development Studies"],
                        "fields_of_study": ["Development Studies"],
                        "alma_maters": ["University of Dhaka"],
                        "organizations": ["BRAC"],
                        "years_of_experience": 7.5,
                    },
                    model_name="gemini-2.5-flash",
                )
            if "Normalize and merge alias variants" in prompt:
                return GeminiCallResult(
                    text="{}",
                    parsed_json={
                        "degree_aliases": {
                            "M.Sc. in Development Studies": "Master of Science in Development Studies",
                        },
                        "field_aliases": {},
                        "alma_mater_aliases": {},
                        "organization_aliases": {},
                        "cohort_narrative": "32 unique candidates averaging 7.5 years of experience, led by Master of Science in Development Studies holders.",
                    },
                    model_name="gemini-2.5-flash",
                )
            if "Analyze how this candidate's professional experience" in prompt:
                return GeminiCallResult(
                    text="{}",
                    parsed_json={
                        "fit_headline": "Strong fit in education programme delivery.",
                        "experience_fit": {
                            "summary": "Managed multi-year education initiatives at BRAC.",
                            "matching_roles": [
                                {
                                    "role_or_org": "Programme Specialist at BRAC",
                                    "duration": "2019-2025",
                                    "jd_alignment": "Directly aligns with donor coordination.",
                                    "cv_quote": "Managed multi-year education initiatives",
                                    "cv_section": "Professional Experience",
                                }
                            ],
                            "experience_gaps": ["Verify exact annual grant budget"],
                        },
                        "education_fit": {
                            "summary": "M.Sc. in Development Studies matches JD baseline.",
                            "matching_credentials": [
                                {
                                    "credential": "M.Sc. in Development Studies",
                                    "institution": "University of Dhaka",
                                    "jd_alignment": "Supports strategic monitoring & evaluation.",
                                    "cv_quote": "M.Sc.",
                                    "cv_section": "Education",
                                }
                            ],
                            "education_gaps": [],
                        },
                        "interview_focus": ["Walk through stakeholder escalation handling."],
                        "highlighted_terms": ["education", "monitoring", "stakeholder"],
                    },
                    model_name="gemini-2.5-flash",
                    usage_dict={"total_tokens": 210, "estimated_cost_usd": 0.00005},
                )
            return GeminiCallResult(text="{}", parsed_json={}, model_name="gemini-2.5-flash")

        mock_json.side_effect = json_side_effect
        mock_text.return_value = GeminiCallResult(
            text="The candidate led donor coordination across 3 regions for 6+ years.",
            model_name="gemini-2.5-flash",
            usage_dict={"total_tokens": 65},
        )

        cohort_post = self.client.post(
            f"/api/recruitment-ai/workspaces/{self.workspace_a.id}/cohort-summary/",
            {},
            format="json",
        )
        self.assertEqual(cohort_post.status_code, 200)
        self.assertEqual(cohort_post.data["ai_enriched_count"], 32)
        self.assertIn("vector_chunks_analyzed", cohort_post.data)
        self.assertGreater(cohort_post.data["vector_chunks_analyzed"], 0)
        self.assertTrue(
            any(
                x["label"] == "Master of Science in Development Studies"
                for x in cohort_post.data["degree_mix"]
            )
        )
        self.assertTrue(any(x["label"] == "BRAC" for x in cohort_post.data["organization_mix"]))
        self.assertTrue(
            any(x["label"] == "University of Dhaka" for x in cohort_post.data["alma_mater_mix"])
        )

        # 3. Interactive Candidate JD Fit & Ask
        cand = self.candidates_a[0]
        fit_resp = self.client.get(
            f"/api/recruitment-ai/candidates/{cand.id}/jd-fit/?workspace_id={self.workspace_a.id}"
        )
        self.assertEqual(fit_resp.status_code, 200)
        self.assertEqual(
            fit_resp.data["fit_analysis"]["fit_headline"],
            "Strong fit in education programme delivery.",
        )
        self.assertIn("experience_fit", fit_resp.data["fit_analysis"])
        self.assertIn("education_fit", fit_resp.data["fit_analysis"])
        self.assertTrue(len(fit_resp.data["cv_sections"]) >= 1)

        ask_resp = self.client.post(
            f"/api/recruitment-ai/candidates/{cand.id}/ask/",
            {
                "workspace_id": str(self.workspace_a.id),
                "question": "Did they handle donor coordination?",
                "history": [],
            },
            format="json",
        )
        self.assertEqual(ask_resp.status_code, 200)
        self.assertIn("donor coordination", ask_resp.data["answer"])

        # Reviewers (read-only) cannot trigger ask or POST enrich
        self.client.force_authenticate(user=self.reviewer)
        self.assertEqual(
            self.client.post(
                f"/api/recruitment-ai/candidates/{cand.id}/ask/",
                {"workspace_id": str(self.workspace_a.id), "question": "Hi"},
                format="json",
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                f"/api/recruitment-ai/candidates/{cand.id}/jd-fit/?workspace_id={self.workspace_a.id}"
            ).status_code,
            200,
        )
