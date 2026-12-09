from rest_framework import status
from rest_framework.test import APITestCase
from django.contrib.auth import get_user_model
from django.urls import reverse

from organizations.models import Organization, OrganizationMembership,Team,TeamMembership

User = get_user_model()

class TenantIsolationTests(APITestCase):

    def setUp(self):

        # Create four users
        self.alice = User.objects.create_user(username="alice",email="alice@example.com",password="testpassword123")
        self.charlie = User.objects.create_user(username="charlie",email="charlie@example.com",password="testpassword123")
        self.bob = User.objects.create_user(username="bob",email="bob@example.com",password="testpassword123")
        self.david = User.objects.create_user(username="david",email="david@example.com",password="testpassword123")

        # Create two organizations
        self.org_a = Organization.objects.create(name="ClimaCore")
        self.org_b = Organization.objects.create(name="SpaceTech")

        # Create organization memberships
        self.alice_membership = OrganizationMembership.objects.create(user=self.alice,organization=self.org_a,role=OrganizationMembership.ROLE_OWNER)
        self.charlie_membership = OrganizationMembership.objects.create(user=self.charlie,organization=self.org_a,role=OrganizationMembership.ROLE_MEMBER)
        self.bob_membership = OrganizationMembership.objects.create(user=self.bob,organization=self.org_b,role=OrganizationMembership.ROLE_OWNER)
        self.david_membership = OrganizationMembership.objects.create(user=self.david,organization=self.org_b,role=OrganizationMembership.ROLE_MEMBER)

        # Create teams
        self.team_a = Team.objects.create(name="Backend Team",description="Backend development",organization=self.org_a)
        self.team_b = Team.objects.create(name="Research Team",description="Research activities",organization=self.org_b)

        # Add members to their respective teams
        self.team_membership_a = TeamMembership.objects.create(team=self.team_a,organization_membership=self.charlie_membership)
        self.team_membership_b = TeamMembership.objects.create(team=self.team_b,organization_membership=self.david_membership)

    def test_user_cannot_access_another_organizations_teams(self):
        #Authenticate alice
        self.client.force_authenticate(user=self.alice)

        #construct url
        url = reverse("organization-team-list-create",kwargs={"org_id":self.org_b.id})

        #send a get request
        response = self.client.get(url)

        #verify the response
        self.assertEqual(response.status_code,status.HTTP_403_FORBIDDEN)

    def user_can_access_own_organization_teams(self):
        self.client.force_authenticate(user=self.alice)
        url = reverse("organization-team-list-create",kwargs={"org_id":self.org_a})
        response = self.client.get(url)
        self.assertEqual(response.status_code,status.HTTP_200_OK)

    def test_user_cannot_access_another_organizations_members(self):
        self.client.force_authenticate(user=self.alice)
        url = reverse("organization-members",kwargs={"org_id": self.org_b.id})
        response = self.client.get(url)
        self.assertEqual(response.status_code,status.HTTP_403_FORBIDDEN)

    def test_user_cannot_view_another_organizations_team(self):
        self.client.force_authenticate(user=self.alice)
        url = reverse("team-detail",kwargs={"team_id": self.team_b.id})
        response = self.client.get(url)
        self.assertEqual(response.status_code,status.HTTP_403_FORBIDDEN)

    def test_user_cannot_update_another_organizations_team(self):
        self.client.force_authenticate(user=self.alice)
        url = reverse("team-detail",kwargs={"team_id": self.team_b.id})
        response = self.client.patch(url,{"name": "Hacked Team"},format="json")
        self.assertEqual(response.status_code,status.HTTP_403_FORBIDDEN)
        self.team_b.refresh_from_db()
        self.assertEqual(self.team_b.name,"Research Team")

    def test_user_cannot_delete_another_organizations_team(self):
        self.client.force_authenticate(user=self.alice)
        url = reverse("team-detail",kwargs={"team_id": self.team_b.id})
        response = self.client.delete(url)
        self.assertEqual(response.status_code,status.HTTP_403_FORBIDDEN)
        self.assertTrue(Team.objects.filter(id=self.team_b.id).exists())

    def test_user_cannot_access_another_organizations_team_members(self):
        self.client.force_authenticate(user=self.alice)
        url = reverse("team-members",kwargs={"team_id": self.team_b.id})
        response = self.client.get(url)
        self.assertEqual(response.status_code,status.HTTP_403_FORBIDDEN)
