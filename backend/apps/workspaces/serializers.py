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
            "expanded_job_description",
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

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Job description is mandatory when creating a workspace.
        if self.instance is None and "job_description" in self.fields:
            self.fields["job_description"].required = True
            self.fields["job_description"].allow_blank = False

    @staticmethod
    def validate_job_description(value):
        cleaned = (value or "").strip()
        if not cleaned:
            raise serializers.ValidationError("Job description is required.")
        return cleaned

    @staticmethod
    def validate_expanded_job_description(value):
        cleaned = (value or "").strip()
        if not cleaned:
            raise serializers.ValidationError("Expanded job description cannot be blank.")
        return cleaned
