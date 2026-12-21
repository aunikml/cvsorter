"""Service layer for Candidate management, safe email-based deduplication, and profiles."""

import logging
from decimal import Decimal
from typing import Any

from django.db.models import Count, OuterRef, Q, Subquery

from apps.candidates.models import Candidate, CandidateProfile
from apps.documents.models import Document

logger = logging.getLogger(__name__)


class CandidateService:
    """Encapsulates candidate lookup, email-based deduplication, and profile updates."""

    @staticmethod
    def resolve_or_create_candidate(
        full_name: str,
        email: str | None = None,
        phone: str = "",
        location: str = "",
        professional_summary: str = "",
    ) -> tuple[Candidate, bool]:
        """
        Resolve an existing candidate ONLY by validated normalized email.
        Never assumes that two documents with identical names represent the same person.

        Returns:
            tuple[Candidate, bool]: (candidate instance, ambiguous_name_match flag for manual review)
        """
        normalized_email = email.strip().lower() if email and email.strip() else None
        cleaned_name = (full_name or "").strip() or "Unnamed Candidate"

        if normalized_email:
            existing = Candidate.objects.filter(email__iexact=normalized_email).first()
            if existing:
                updated_fields: list[str] = []
                if cleaned_name != "Unnamed Candidate" and existing.full_name == "Unnamed Candidate":
                    existing.full_name = cleaned_name[:255]
                    updated_fields.append("full_name")
                if phone and not existing.phone:
                    existing.phone = phone.strip()[:64]
                    updated_fields.append("phone")
                if location and not existing.location:
                    existing.location = location.strip()[:255]
                    updated_fields.append("location")
                if professional_summary and not existing.professional_summary:
                    existing.professional_summary = professional_summary.strip()
                    updated_fields.append("professional_summary")
                if updated_fields:
                    updated_fields.append("updated_at")
                    existing.save(update_fields=updated_fields)
                return existing, False

        # Flag ambiguous identical names without merging records automatically
        ambiguous_name_match = False
        if cleaned_name != "Unnamed Candidate":
            ambiguous_name_match = Candidate.objects.filter(
                full_name__iexact=cleaned_name
            ).exists()

        candidate = Candidate.objects.create(
            full_name=cleaned_name[:255],
            email=normalized_email,
            phone=(phone or "").strip()[:64],
            location=(location or "").strip()[:255],
            professional_summary=(professional_summary or "").strip(),
        )
        return candidate, ambiguous_name_match

    @staticmethod
    def create_profile_snapshot(
        candidate: Candidate,
        profile_data: dict[str, Any],
    ) -> CandidateProfile:
        """Persist extracted structured profile fields for a candidate."""
        total_exp = profile_data.get("total_experience")
        total_exp_decimal = None
        if total_exp is not None:
            try:
                total_exp_decimal = Decimal(str(total_exp))
            except Exception:
                total_exp_decimal = None

        return CandidateProfile.objects.create(
            candidate=candidate,
            education=profile_data.get("education") or [],
            professional_experience=profile_data.get("professional_experience") or [],
            technical_skills=profile_data.get("technical_skills") or [],
            certifications=profile_data.get("certifications") or [],
            total_experience=total_exp_decimal,
            extracted_metadata=profile_data.get("extracted_metadata") or {},
        )

    @staticmethod
    def get_filtered_queryset(
        search_query: str | None = None,
        processing_status: str | None = None,
        candidate_status: str | None = None,
        workspace_id: str | None = None,
    ):
        """Return annotated Candidate queryset filtered by search, status, and workspace."""
        active_docs = Document.objects.filter(candidate=OuterRef("pk"), is_deleted=False)
        if workspace_id:
            active_docs = active_docs.filter(workspace_id=workspace_id)

        latest_doc_status = Subquery(
            active_docs.order_by("-uploaded_at").values("processing_status")[:1]
        )

        doc_filter = Q(documents__is_deleted=False)
        if workspace_id:
            doc_filter &= Q(documents__workspace_id=workspace_id)

        qs = Candidate.objects.annotate(
            document_count=Count("documents", filter=doc_filter, distinct=True),
            latest_processing_status=latest_doc_status,
        ).prefetch_related("profiles")

        if workspace_id:
            qs = qs.filter(documents__workspace_id=workspace_id, documents__is_deleted=False).distinct()

        if search_query:
            q = search_query.strip()
            qs = qs.filter(
                Q(full_name__icontains=q)
                | Q(email__icontains=q)
                | Q(location__icontains=q)
            )

        if processing_status:
            qs = qs.filter(
                documents__processing_status=processing_status,
                documents__is_deleted=False,
            ).distinct()

        if candidate_status:
            qs = qs.filter(status=candidate_status)

        return qs
