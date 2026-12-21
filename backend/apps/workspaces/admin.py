from django.contrib import admin

from apps.workspaces.models import RecruitmentWorkspace


@admin.register(RecruitmentWorkspace)
class RecruitmentWorkspaceAdmin(admin.ModelAdmin):
    list_display = (
        "workspace_name",
        "reference_number",
        "job_title",
        "department",
        "status",
        "is_deleted",
        "created_at",
    )
    list_filter = ("status", "department", "is_deleted")
    search_fields = ("workspace_name", "job_title", "reference_number")
