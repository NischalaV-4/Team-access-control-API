from django.urls import path

from .views import (
    InvitationDeclineView,
    InvitationDetailView,
    InvitationRevokeView,
    InvitationSendView,
    MyInvitationsListView,
    InvitationAcceptView,
    OrganizationListCreateView,
    OrganizationDetailView,
    OrganizationMembers,
    OrganizationMemberdetailView,
    OrganizationTeamListCreateView,
    TeamMembershipList,
    AuditLogListAPIView
)


urlpatterns = [
    path('',OrganizationListCreateView.as_view(),name='organization-list-create'),
    path('<uuid:pk>/',OrganizationDetailView.as_view(),name='organization-detail'),
    path('<uuid:org_id>/members/',OrganizationMembers.as_view(),name='organization-members'),
    path('<uuid:org_id>/members/<int:user_id>',OrganizationMemberdetailView.as_view(),name='organization-member-detail'),
    path('<uuid:org_id>/teams/',OrganizationTeamListCreateView.as_view(),name="organization-team-list-create",),
    path('teams/<uuid:team_id>/members/', TeamMembershipList.as_view(),name='team-members'),
    path('teams/<uuid:team_id>/members/<uuid:user_id>/',TeamMembershipList.as_view(),name='remove-team-member'),
    path('organizations/<uuid:org_id>/invitations/',InvitationSendView.as_view(),name='send-invitation'),
    path('invitations/',MyInvitationsListView.as_view(),name="list-invitations"),
    path('invitations/<str:token>/',InvitationDetailView.as_view(),name="invitation-detail"),
    path('invitations/<uuid:token>/accept/',InvitationAcceptView.as_view(),name="accept-invitation"),
    path('invitations/<str:token>/decline/',InvitationDeclineView.as_view(),name="decline-invitation"),
    path("organizations/<uuid:org_id>/invitations/<uuid:invitation_id>/revoke/",InvitationRevokeView.as_view(),name="revoke-invitation"),
    path('organizations/<uuid:organization_id>/audit-logs/',AuditLogListAPIView.as_view(),name="organization-audit-logs",)
]