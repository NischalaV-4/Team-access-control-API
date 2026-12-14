from rest_framework import permissions
from .models import Project
from organizations.models import Organization,OrganizationMembership

class IsProjectOwnerOrOrgAdmin(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
         # Read access is handled by HasOrganizationPermission.
        if request.method in permissions.SAFE_METHODS:
            return True

        # Check whether the user is the creator of this project.
        is_project_owner = obj.created_by == request.user

        # Check whether the user is an organization OWNER or ADMIN.
        is_org_admin = OrganizationMembership.objects.filter(
            user=request.user,
            organization=obj.organization,
            role__in=["O", "A"]
        ).exists()
        return is_project_owner or is_org_admin