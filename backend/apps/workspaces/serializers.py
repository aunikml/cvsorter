"""Serializers for RecruitmentWorkspace CRUD and dashboard metrics."""

from rest_framework import serializers

from apps.workspaces.models import RecruitmentWorkspace


class RecruitmentWorkspaceSerializer(serializers.ModelSerializer):
    created_by_username = serializers.CharField(
        source="created_by.username", read_only=True, allow_null=True
    )
    total_cvs = serializers.IntegerField(read_only=True, default=0)
    processed_cvs = serializers.IntegerField(read_only=True, default=0)
    pending_cvs = serializers.IntegerField(read_only=True, default=0)
    failed_cvs = serializers.IntegerField(read_only=True, default=0)
    duplicate_cvs = serializers.IntegerField(read_only=True, default=0)
    total_candidates = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = RecruitmentWorkspace
        fields = [
            "id",
            "workspace_name",
            "job_title",
            "department",
            "job_description",
            "description",
            "reference_number",
            "status",
            "created_by",
            "created_by_username",
            "total_cvs",
            "processed_cvs",
            "pending_cvs",
            "failed_cvs",
            "duplicate_cvs",
            "total_candidates",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "reference_number", "created_by", "created_at", "updated_at"]
