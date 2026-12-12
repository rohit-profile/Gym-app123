from django.contrib import admin

from .models import Member


@admin.register(Member)
class MemberAdmin(admin.ModelAdmin):
    list_display = ["member_id", "full_name", "mobile", "status", "is_deleted"]
    search_fields = ["member_id", "full_name", "mobile"]
    exclude = ["user"]

    def has_delete_permission(self, request, obj=None):
        return False
