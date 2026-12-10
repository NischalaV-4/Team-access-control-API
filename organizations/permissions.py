from .models import OrganizationMembership,Organization,Team
from rest_framework.permissions import BasePermission


ROLE_PERMISSIONS = {
    OrganizationMembership.ROLE_OWNER: {
        "users.read",
        "users.invite",
        "users.update",
        "projects.read",
        "projects.write",
        "billing.read",
        "teams.read",
        "teams.write",
        "audit_logs.read"
    },

    OrganizationMembership.ROLE_ADMIN: {
        "users.read",
        "users.invite",
        "users.update",
        "projects.read",
        "projects.write",
        "teams.read",
        "teams.write",
        "audit_logs.read"
    },

    OrganizationMembership.ROLE_MEMBER: {
        "projects.read",
        "projects.write",
        "teams.read",
    },

    OrganizationMembership.ROLE_VIEWER: {
        "projects.read",
        "teams.read",
    },
}

#reusable membership lookup function to check if a membership has a specific permission
def get_membership(user, organization_id):
    """
    Retrieve the OrganizationMembership for a user in a specific organization.
    Returns None if the user is not a member of the organization.
    """
    if user is None or not user.is_authenticated:
        return None
    if organization_id is None:
        return None
    return OrganizationMembership.objects.filter(organization_id=organization_id, user=user).first()

def role_has_permission(membership, permission):
    """
    Check whether a membership's role grants a permission.
    """
    if membership is None:
        return False
    allowed_permissions = ROLE_PERMISSIONS.get(membership.role,set())
    return permission in allowed_permissions

#identify the organization from the request
def get_organization_id(view):
    """
    Identify the organization associated with the request.

    Supports:
    - Organization-scoped URLs containing org_id
    - Team-scoped URLs containing team_id
    - URLs containing both org_id and team_id

    If both IDs exist, verify that the team belongs
    to the specified organization.
    """
    organization_id = view.kwargs.get("org_id")
    team_id = view.kwargs.get("team_id")

    # Both IDs are available.
    if organization_id is not None and team_id is not None:

        team_belongs_to_org = Team.objects.filter(pk=team_id,organization_id=organization_id,).exists()
        if not team_belongs_to_org:
            return None
        return organization_id

    # Organization ID is directly available.
    if organization_id is not None:
        return organization_id

    # Only team ID is available.
    if team_id is not None:
        try:
            team = Team.objects.only("organization_id").get(pk=team_id)
            return team.organization_id
        except Team.DoesNotExist:
            return None
    return None

class IsOrganizationMember(BasePermission):
    """
    Allow access only if the authenticated user
    belongs to the requested organization.
    """
    def has_permission(self, request, view):
        if not request.user or not request.user.is_authenticated:
            return False
        organization_id = get_organization_id(view)
        if organization_id is None:
            return False
        membership = get_membership(request.user,organization_id,)
        if membership is None:
            return False
        return True

class HasOrganizationPermission(BasePermission):
    """
    Allow access only if the authenticated user belongs
    to the organization and their role grants the
    permission required by the view.
    """
    def has_permission(self, request, view):
        user = request.user
        if not user or not user.is_authenticated:
            return False

        # Identify the permission required for the current request method.
        required_permission = getattr(
            view,
            "required_permission",
            None,
        )
        #Different HTTP methods can require different permissions.
        if isinstance(required_permission, dict):
            required_permission = required_permission.get(
                request.method
            )

        # Deny if the HTTP method has no configured permission.
        if not required_permission:
            return False

        organization_id =  get_organization_id(view)
        if organization_id is None:
            return False
        
        membership = OrganizationMembership.objects.filter(
            user=user,
            organization_id=organization_id,
        ).first()

        if membership is None:
            return False

        allowed_permissions = ROLE_PERMISSIONS.get(
            membership.role,
            set(),
        )

        return role_has_permission(membership,required_permission,)

class IsOrganizationAdmin(BasePermission):
    def has_permission(self, request, view):
        organization_id = view.kwargs.get("organization_id")
        return OrganizationMembership.objects.filter(user=request.user,
                                                     organization_id = organization_id,
                                                     role__in = ["A","O"]).exists()