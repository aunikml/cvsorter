from django.contrib import admin

from apps.candidates.models import Candidate, CandidateProfile


@admin.register(Candidate)
class CandidateAdmin(admin.ModelAdmin):
    list_display = ("full_name", "email", "location", "status", "updated_at")
    search_fields = ("full_name", "email", "location")
    list_filter = ("status",)


@admin.register(CandidateProfile)
class CandidateProfileAdmin(admin.ModelAdmin):
    list_display = ("candidate", "total_experience", "updated_at")
    search_fields = ("candidate__full_name",)
