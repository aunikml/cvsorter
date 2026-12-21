from django.contrib import admin

from apps.accounts.models import UserRoleProfile


@admin.register(UserRoleProfile)
class UserRoleProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "department", "updated_at")
    list_filter = ("role", "department")
    search_fields = ("user__username", "user__email", "department")
