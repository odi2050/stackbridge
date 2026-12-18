from django.contrib import admin
from .models import ImportEvent

@admin.register(ImportEvent)
class ImportEventAdmin(admin.ModelAdmin):
    list_display = ("title", "owner", "status", "version", "book_id", "page_id", "created_at")
    list_filter = ("status", "version", "created_at")
    search_fields = ("title", "owner__username", "page_id")
    readonly_fields = ("owner", "document", "title", "book_id", "page_id", "version", "status", "created_at")
    def has_add_permission(self, request):
        return False
    def has_change_permission(self, request, obj=None):
        return False
    def has_delete_permission(self, request, obj=None):
        return False

admin.site.site_header = "StackBridge"
admin.site.site_title = "StackBridge"
admin.site.index_title = "Comptes et droits"
admin.site.site_url = "/"
