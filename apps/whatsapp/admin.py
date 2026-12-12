from django.contrib import admin

from .models import MessageLog, MessageTemplate

admin.site.register(MessageTemplate)


@admin.register(MessageLog)
class MessageLogAdmin(admin.ModelAdmin):
    list_display = ["created_at", "member", "kind", "status"]

    def has_change_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False
