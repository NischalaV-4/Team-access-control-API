from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase
from rest_framework import status
from organizations.models import Organization, OrganizationMembership
from projects.models import Project

User = get_user_model()


class ProjectAuthorizationTests(APITestCase):
    def setUp(self):
        # Users
        self.alice = User.objects.create_user(username="alice",email="alice@example.com",password="TestPass123!")
        self.bob = User.objects.create_user(username="bob",email="bob@example.com",password="TestPass123!")
        self.carol = User.objects.create_user(username="carol",email="carol@example.com",password="TestPass123!")

        # Organizations
        self.acme = Organization.objects.create(name="Acme")
        self.globex = Organization.objects.create(name="Globex")

        # Memberships
        self.alice_membership = OrganizationMembership.objects.create(user=self.alice,organization=self.acme,role="O")
        self.bob_membership = OrganizationMembership.objects.create(user=self.bob,organization=self.acme,role="M")
        self.carol_membership = OrganizationMembership.objects.create(user=self.carol,organization=self.globex,role="O")

        # Projects
        self.alice_project = Project.objects.create(name="Backend API",description="Authentication system",organization=self.acme,created_by=self.alice)
        self.bob_project = Project.objects.create(name="IAM Dashboard",description="Access control dashboard",organization=self.acme,created_by=self.bob)
        self.carol_project = Project.objects.create(name="Satellite Tracker",description="Satellite tracking system",organization=self.globex,created_by=self.carol)

        #admin control
        self.david = User.objects.create_user(username="david",email="david@example.com",password="TestPass123!")
        self.david_membership = OrganizationMembership.objects.create(user=self.david,organization=self.acme,role="A")

    def project_detail_url(self, project):
        return reverse(
            "project-detail",
            kwargs={
                "organization_id": self.acme.id,
                "pk": project.id
            }
        )

    def project_list_url(self, organization):
        return reverse(
            "project-list-create",
            kwargs={
                "organization_id": organization.id
            }
        )

    
    def test_member_can_list_organization_projects(self):
        self.client.force_authenticate(user=self.bob)
        response = self.client.get(self.project_list_url(self.acme))
        self.assertEqual(response.status_code,status.HTTP_200_OK)
        self.assertEqual(len(response.data), 2)

    def test_member_can_create_project(self):
        self.client.force_authenticate(user=self.bob)
        response = self.client.post(
            self.project_list_url(self.acme),
            {
                "name": "New Project",
                "description": "Testing project creation"
            },format="json"
        )
        self.assertEqual(response.status_code,status.HTTP_201_CREATED)
        project = Project.objects.get(name="New Project")
        self.assertEqual(project.organization, self.acme)
        self.assertEqual(project.created_by, self.bob)

    def test_user_cannot_create_project_in_another_organization(self):
        self.client.force_authenticate(user=self.bob)
        response = self.client.post(
            self.project_list_url(self.globex),
            {
                "name": "Unauthorized Project",
                "description": "Should not be created"
            },format="json")
        self.assertNotEqual(response.status_code,status.HTTP_201_CREATED)
        self.assertFalse(Project.objects.filter(name="Unauthorized Project").exists())

    #test resource ownership
    def test_project_owner_can_retrieve_project(self):
        self.client.force_authenticate(user=self.alice)
        response = self.client.get(
            self.project_detail_url(self.alice_project)
        )
        self.assertEqual(response.status_code,status.HTTP_200_OK)

    def test_project_owner_can_update_project(self):
        self.client.force_authenticate(user=self.alice)
        response = self.client.patch(
            self.project_detail_url(self.alice_project),
            {
                "name": "Updated Backend API"
            },format="json")
        self.assertEqual(response.status_code,status.HTTP_200_OK)
        self.alice_project.refresh_from_db()
        self.assertEqual(self.alice_project.name,"Updated Backend API")

    def test_member_cannot_update_another_members_project(self):
        self.client.force_authenticate(user=self.bob)
        response = self.client.patch(
            self.project_detail_url(self.alice_project),
            {
                "name": "Unauthorized Modification"
            },format="json")
        self.assertEqual(response.status_code,status.HTTP_403_FORBIDDEN)
        self.alice_project.refresh_from_db()
        self.assertEqual(self.alice_project.name,"Backend API")

    def test_member_can_update_own_project(self):
        # this test is different from the other test_project_owner_can_update_project(self) test
        #because this test ensures that the original creater of the project who can be member or owner of the organization can create project 
        self.client.force_authenticate(user=self.bob)
        response = self.client.patch(
            self.project_detail_url(self.bob_project),
            {
                "name": "Bob's Updated Project"
            },format="json")
        self.assertEqual(response.status_code,status.HTTP_200_OK)
        self.bob_project.refresh_from_db()
        self.assertEqual(self.bob_project.name,"Bob's Updated Project")

    #admin tests

    def test_organization_admin_can_update_any_project(self):
        self.client.force_authenticate(user=self.david)
        response = self.client.patch(
            self.project_detail_url(self.alice_project),
            {
                "name": "Admin Updated Project"
            },
            format="json"
        )
        self.assertEqual(response.status_code,status.HTTP_200_OK)
        

    def test_organization_owner_can_delete_another_members_project(self):
        self.client.force_authenticate(user=self.alice)
        response = self.client.delete(self.project_detail_url(self.bob_project))
        self.assertEqual(response.status_code,status.HTTP_204_NO_CONTENT)
        self.assertFalse(Project.objects.filter(id=self.bob_project.id).exists())

    #test unauthenticated access
    def test_unauthenticated_user_cannot_list_projects(self):
        response = self.client.get(self.project_list_url(self.acme))
        self.assertEqual(response.status_code,status.HTTP_401_UNAUTHORIZED)
    
    def test_user_cannot_retrieve_another_organizations_project(self):
        self.client.force_authenticate(user=self.carol)
        # Carol belongs to Globex.
        # Alice's project belongs to Acme.
        response = self.client.get(
        reverse("project-detail",kwargs={"organization_id": self.globex.id,"pk": self.alice_project.id}))
        self.assertEqual(response.status_code,status.HTTP_404_NOT_FOUND)

    def test_project_list_does_not_expose_other_organization_projects(self):
        self.client.force_authenticate(user=self.bob)
        # Bob requests the projects belonging to Acme.
        response = self.client.get(self.project_list_url(self.acme))
        self.assertEqual(response.status_code,status.HTTP_200_OK)
        project_ids = [
        project["id"] for project in response.data
    ]
    # Carol's Globex project must not appear in Acme's project list.
        self.assertNotIn(str(self.carol_project.id),project_ids)