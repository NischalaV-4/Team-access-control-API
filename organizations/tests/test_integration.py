from datetime import timedelta
from uuid import uuid4
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from accounts.models import User
from organizations.models import (
    Organization,
    OrganizationMembership,
    Team,
    TeamMembership,
    Invitation,
    hash_invitation_token,
)


class ApplicationIntegrationTests(APITestCase):
    def setUp(self):
        self.alice = User.objects.create_user(
            username="alice",
            email="alice@gmail.com",
            password="testpassword123"
        )
        self.bob = User.objects.create_user(
            username="bob",
            email="bob@gmail.com",
            password="testpassword123"
        )

    # --------------------------------------------------
    # HELPER METHODS
    # --------------------------------------------------

    def create_organization(self, owner=None, name="ClimaCore"):
        """
        Creates an organization directly in the database
        and assigns its owner.
        """
        if owner is None:
            owner = self.alice

        organization = Organization.objects.create(name=name)
        OrganizationMembership.objects.create(
            user=owner,
            organization=organization,
            role=OrganizationMembership.ROLE_OWNER
        )
        return organization

    def create_invitation(self, organization, invited_by=None,
                          email=None, role=None, status_value=None,
                          accepted_at=None, expires_at=None):
        """
        Creates an invitation directly in the database.
        Returns both the invitation and raw token.
        """
        if invited_by is None:
            invited_by = self.alice
        if email is None:
            email = self.bob.email
        if role is None:
            role = OrganizationMembership.ROLE_MEMBER
        if status_value is None:
            status_value = Invitation.STATUS_PENDING
        if expires_at is None:
            expires_at = timezone.now() + timedelta(hours=24)
        raw_token = str(uuid4())
        invitation = Invitation.objects.create(
            organization=organization,
            email=email,
            invited_by=invited_by,
            token_hash=hash_invitation_token(raw_token),
            role=role,
            status=status_value,
            expires_at=expires_at,
            accepted_at=accepted_at
        )
        return invitation, raw_token

    # --------------------------------------------------
    # 1. ORGANIZATION AND MEMBERSHIP INTEGRATION
    # --------------------------------------------------

    def test_creating_organization_assigns_owner(self):
        self.client.force_authenticate(user=self.alice)
        url = reverse("organization-list-create")
        response = self.client.post(
            url,
            {"name": "ClimaCore"},
            format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        organization = Organization.objects.get(name="ClimaCore")
        self.assertTrue(
            OrganizationMembership.objects.filter(
                user=self.alice,
                organization=organization,
                role=OrganizationMembership.ROLE_OWNER
            ).exists()
        )

    def test_organization_creation_without_authentication(self):
        url = reverse("organization-list-create")
        response = self.client.post(
            url,
            {"name": "ClimaCore"},
            format="json"
        )
        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED
        )

    def test_user_can_belong_to_multiple_organizations(self):
        organization1 = self.create_organization(
            owner=self.alice,
            name="Organization One"
        )
        organization2 = Organization.objects.create(
            name="Organization Two"
        )
        OrganizationMembership.objects.create(
            user=self.alice,
            organization=organization2,
            role=OrganizationMembership.ROLE_ADMIN
        )
        memberships = OrganizationMembership.objects.filter(
            user=self.alice
        )
        self.assertEqual(memberships.count(), 2)
        self.assertTrue(
            memberships.filter(organization=organization1).exists()
        )
        self.assertTrue(
            memberships.filter(organization=organization2).exists()
        )

    # --------------------------------------------------
    # 2. INVITATION INTEGRATION
    # --------------------------------------------------

    def test_owner_can_invite_user(self):
        organization = self.create_organization()
        self.client.force_authenticate(user=self.alice)
        url = reverse(
            "send-invitation",
            kwargs={"org_id": organization.id}
        )
        response = self.client.post(
            url,
            {"email": self.bob.email},
            format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        invitation = Invitation.objects.get(
            organization=organization,
            email=self.bob.email
        )
        self.assertEqual(
            invitation.status,
            Invitation.STATUS_PENDING
        )
        self.assertEqual(invitation.invited_by, self.alice)
        self.assertTrue(invitation.token_hash)

    def test_invitation_acceptance_creates_membership(self):
        organization = self.create_organization()
        invitation, raw_token = self.create_invitation(organization)
        self.client.force_authenticate(user=self.bob)
        url = reverse(
            "accept-invitation",
            kwargs={"token": raw_token}
        )
        response = self.client.post(url, {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(
            OrganizationMembership.objects.filter(
                user=self.bob,
                organization=organization,
                role=OrganizationMembership.ROLE_MEMBER
            ).exists()
        )
        invitation.refresh_from_db()
        self.assertEqual(
            invitation.status,
            Invitation.STATUS_ACCEPTED
        )
        self.assertIsNotNone(invitation.accepted_at)

    def test_accepted_invitation_cannot_be_reused(self):
        organization = self.create_organization()
        invitation, raw_token = self.create_invitation(
            organization=organization,
            status_value=Invitation.STATUS_ACCEPTED,
            accepted_at=timezone.now()
        )
        self.client.force_authenticate(user=self.bob)
        url = reverse(
            "accept-invitation",
            kwargs={"token": raw_token}
        )
        response = self.client.post(url, {}, format="json")
        self.assertNotEqual(
            response.status_code,
            status.HTTP_200_OK
        )
        self.assertEqual(
            OrganizationMembership.objects.filter(
                user=self.bob,
                organization=organization
            ).count(),
            0
        )

    # --------------------------------------------------
    # 3. TEAM AND TEAM MEMBERSHIP INTEGRATION
    # --------------------------------------------------

    def test_owner_can_create_team(self):
        organization = self.create_organization()
        self.client.force_authenticate(user=self.alice)
        url = reverse(
            "organization-team-list-create",
            kwargs={"org_id": organization.id}
        )
        response = self.client.post(
            url,
            {"name": "Backend"},
            format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(
            Team.objects.filter(
                organization=organization,
                name="Backend"
            ).exists()
        )

    def test_organization_member_can_join_team(self):
        organization = self.create_organization()
        team = Team.objects.create(
            organization=organization,
            name="Backend"
        )
        bob_membership = OrganizationMembership.objects.create(
            user=self.bob,
            organization=organization,
            role=OrganizationMembership.ROLE_MEMBER
        )
        self.client.force_authenticate(user=self.alice)
        url = reverse(
            "team-members",
            kwargs={"team_id": team.id}
        )
        response = self.client.post(
            url,
            {"user_id": str(bob_membership.id)},
            format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(
            TeamMembership.objects.filter(
                team=team,
                organization_membership=bob_membership
            ).exists()
        )

    def test_duplicate_team_membership_is_prevented(self):
        organization = self.create_organization()
        team = Team.objects.create(
            organization=organization,
            name="Backend"
        )
        bob_membership = OrganizationMembership.objects.create(
            user=self.bob,
            organization=organization,
            role=OrganizationMembership.ROLE_MEMBER
        )
        TeamMembership.objects.create(
            team=team,
            organization_membership=bob_membership
        )
        self.client.force_authenticate(user=self.alice)
        url = reverse(
            "team-members",
            kwargs={"team_id": team.id}
        )
        response = self.client.post(
            url,
            {"user_id": str(bob_membership.id)},
            format="json"
        )
        self.assertIn(
            response.status_code,
            [status.HTTP_400_BAD_REQUEST,
             status.HTTP_409_CONFLICT]
        )
        self.assertEqual(
            TeamMembership.objects.filter(
                team=team,
                organization_membership=bob_membership
            ).count(),
            1
        )

    # --------------------------------------------------
    # 4. ROLE AND AUTHORIZATION INTEGRATION
    # --------------------------------------------------

    def test_member_cannot_create_team(self):
        organization = self.create_organization()
        OrganizationMembership.objects.create(
            user=self.bob,
            organization=organization,
            role=OrganizationMembership.ROLE_MEMBER
        )
        self.client.force_authenticate(user=self.bob)
        url = reverse(
            "organization-team-list-create",
            kwargs={"org_id": organization.id}
        )
        response = self.client.post(
            url,
            {"name": "Unauthorized Team"},
            format="json"
        )
        self.assertIn(
            response.status_code,
            [status.HTTP_403_FORBIDDEN,
             status.HTTP_401_UNAUTHORIZED]
        )
        self.assertFalse(
            Team.objects.filter(
                organization=organization,
                name="Unauthorized Team"
            ).exists()
        )

    def test_member_cannot_invite_users(self):
        organization = self.create_organization()
        OrganizationMembership.objects.create(
            user=self.bob,
            organization=organization,
            role=OrganizationMembership.ROLE_MEMBER
        )
        self.client.force_authenticate(user=self.bob)
        url = reverse(
            "send-invitation",
            kwargs={"org_id": organization.id}
        )
        response = self.client.post(
            url,
            {"email": "charlie@gmail.com"},
            format="json"
        )
        self.assertIn(
            response.status_code,
            [status.HTTP_403_FORBIDDEN,
             status.HTTP_401_UNAUTHORIZED]
        )
        self.assertFalse(
            Invitation.objects.filter(
                organization=organization,
                email="charlie@gmail.com"
            ).exists()
        )

    def test_viewer_cannot_create_team(self):
        organization = self.create_organization()
        OrganizationMembership.objects.create(
            user=self.bob,
            organization=organization,
            role=OrganizationMembership.ROLE_VIEWER
        )
        self.client.force_authenticate(user=self.bob)
        url = reverse(
            "organization-team-list-create",
            kwargs={"org_id": organization.id}
        )
        response = self.client.post(
            url,
            {"name": "Viewer Team"},
            format="json"
        )
        self.assertIn(
            response.status_code,
            [status.HTTP_403_FORBIDDEN,
             status.HTTP_401_UNAUTHORIZED]
        )
        self.assertFalse(
            Team.objects.filter(
                organization=organization,
                name="Viewer Team"
            ).exists()
        )

    # --------------------------------------------------
    # 5. COMPLETE WORKFLOW INTEGRATION
    # --------------------------------------------------

    def test_complete_organization_team_workflow(self):

        # STEP 1: Alice creates an organization.
        self.client.force_authenticate(user=self.alice)
        organization_url = reverse("organization-list-create")
        response = self.client.post(
            organization_url,
            {"name": "ClimaCore"},
            format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        organization = Organization.objects.get(name="ClimaCore")

        # STEP 2: Alice becomes OWNER.
        self.assertTrue(
            OrganizationMembership.objects.filter(
                user=self.alice,
                organization=organization,
                role=OrganizationMembership.ROLE_OWNER
            ).exists()
        )

        # STEP 3: Alice invites Bob.
        invitation, raw_token = self.create_invitation(
            organization=organization
        )

        # STEP 4: Bob accepts the invitation.
        self.client.force_authenticate(user=self.bob)
        accept_url = reverse(
            "accept-invitation",
            kwargs={"token": raw_token}
        )
        response = self.client.post(
            accept_url,
            {},
            format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        invitation.refresh_from_db()
        self.assertEqual(
            invitation.status,
            Invitation.STATUS_ACCEPTED
        )

        # STEP 5: Verify Bob became an organization member.
        bob_membership = OrganizationMembership.objects.get(
            user=self.bob,
            organization=organization
        )
        self.assertEqual(
            bob_membership.role,
            OrganizationMembership.ROLE_MEMBER
        )

        # STEP 6: Alice creates the Backend team.
        self.client.force_authenticate(user=self.alice)
        team_url = reverse(
            "organization-team-list-create",
            kwargs={"org_id": organization.id}
        )
        response = self.client.post(
            team_url,
            {"name": "Backend"},
            format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        team = Team.objects.get(
            organization=organization,
            name="Backend"
        )

        # STEP 7: Alice adds Bob to the Backend team.
        team_members_url = reverse(
            "team-members",
            kwargs={"team_id": team.id}
        )
        response = self.client.post(
            team_members_url,
            {"user_id": str(bob_membership.id)},
            format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(
            TeamMembership.objects.filter(
                team=team,
                organization_membership=bob_membership
            ).exists()
        )

        # STEP 8: Bob cannot create another team as a MEMBER.
        self.client.force_authenticate(user=self.bob)
        response = self.client.post(
            team_url,
            {"name": "Unauthorized Team"},
            format="json"
        )
        self.assertIn(
            response.status_code,
            [status.HTTP_403_FORBIDDEN,
             status.HTTP_401_UNAUTHORIZED]
        )
        self.assertFalse(
            Team.objects.filter(
                organization=organization,
                name="Unauthorized Team"
            ).exists()
        )