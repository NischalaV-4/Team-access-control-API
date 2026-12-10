from django.contrib import admin
from .models import Organization, OrganizationMembership


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):

    list_display = ('id','name','created_at',)
    search_fields = ('name',)

@admin.register(OrganizationMembership)
class OrganizationMembershipAdmin(admin.ModelAdmin):

    list_display = ('id','user','organization','role','created_at',)

    list_filter = ('role',)

    search_fields = ('user__username','organization__name',)



from django.contrib import admin
from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):

    list_display = (
        "event_type",
        "user",
        "organization",
        "created_at"
    )

    list_filter = (
        "event_type",
        "created_at"
    )

    search_fields = (
        "user__email",
        "event_type"
    )

    readonly_fields = (
        "id",
        "user",
        "organization",
        "event_type",
        "metadata",
        "created_at"
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

