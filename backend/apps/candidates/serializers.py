"""Serializers for Candidate and CandidateProfile resources."""

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.candidates.models import Candidate, CandidateProfile


class CandidateProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = CandidateProfile
        fields = [
            "id",
            "education",
            "professional_experience",
            "technical_skills",
            "certifications",
            "total_experience",
            "extracted_metadata",
            "created_at",
            "updated_at",
        ]


class CandidateListSerializer(serializers.ModelSerializer):
    document_count = serializers.IntegerField(read_only=True, default=0)
    latest_processing_status = serializers.CharField(
        read_only=True, allow_null=True, default=None
    )
    technical_skills = serializers.SerializerMethodField()

    class Meta:
        model = Candidate
        fields = [
            "id",
            "full_name",
            "email",
            "phone",
            "location",
            "professional_summary",
            "status",
            "document_count",
            "latest_processing_status",
            "technical_skills",
            "created_at",
            "updated_at",
        ]

    def get_technical_skills(self, obj: Candidate) -> list[str]:
        latest_profile = obj.profiles.first()
        if not latest_profile:
            return []
        return list(latest_profile.technical_skills or [])[:12]


class CandidateDetailSerializer(serializers.ModelSerializer):
    latest_profile = serializers.SerializerMethodField()
    document_count = serializers.SerializerMethodField()

    class Meta:
        model = Candidate
        fields = [
            "id",
            "full_name",
            "email",
            "phone",
            "location",
            "professional_summary",
            "status",
            "document_count",
            "latest_profile",
            "created_at",
            "updated_at",
        ]

    @extend_schema_field(CandidateProfileSerializer(allow_null=True))
    def get_latest_profile(self, obj: Candidate):
        latest_profile = obj.profiles.first()
        if not latest_profile:
            return None
        return CandidateProfileSerializer(latest_profile).data

    def get_document_count(self, obj: Candidate) -> int:
        return obj.documents.count()
