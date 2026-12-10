from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import User
from organizations.models import (
    Organization,
    OrganizationMembership,
    AuditLog,
    EventType,
)

"""
Tests the API endpoint.

- OWNER can access audit logs.
- ADMIN can access audit logs.
- MEMBER cannot access audit logs.
- Filtering works.
- Pagination works.
- Ordering works.
- Organization isolation works.
- POST, PUT, PATCH and DELETE are rejected.

"""

class AuditLogAPITests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner",email="owner@example.com",password="password123")
        self.member = User.objects.create_user(username="member",email="member@example.com",password="password123")
        self.organization = Organization.objects.create(name="Test Organization")
        OrganizationMembership.objects.create(user=self.owner,organization=self.organization,role="O")
        OrganizationMembership.objects.create(user=self.member,organization=self.organization,role="M")
        self.url = reverse("organization-audit-logs",kwargs={
                "organization_id": self.organization.id
            }
        )
        AuditLog.objects.create(organization=self.organization,user=self.owner,event_type=EventType.USER_LOGIN,metadata={})
        AuditLog.objects.create(organization=self.organization,user=self.owner,event_type=EventType.ROLE_CHANGED,metadata={})

    def authenticate(self, user):
        self.client.force_authenticate(user=user)

    def test_owner_can_access_audit_logs(self):
        self.authenticate(self.owner)
        response = self.client.get(self.url)
        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK
        )

    def test_member_cannot_access_audit_logs(self):
        self.authenticate(self.member)
        response = self.client.get(self.url)
        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN
        )

    def test_unauthenticated_user_cannot_access(self):
        response = self.client.get(self.url)
        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED
        )

    def test_filter_by_event_type(self):
        self.authenticate(self.owner)
        response = self.client.get(
            self.url,
            {"event_type": "USER_LOGIN"}
        )
        self.assertEqual(response.status_code, 200)
        for record in response.data["results"]:
            self.assertEqual(record["event_type"],"USER_LOGIN")

    def test_pagination(self):
        self.authenticate(self.owner)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("count", response.data)
        self.assertIn("next", response.data)
        self.assertIn("previous", response.data)
        self.assertIn("results", response.data)

    def test_ordering(self):
        self.authenticate(self.owner)
        response = self.client.get(self.url,{"ordering": "created_at"})
        self.assertEqual(response.status_code, 200)
        timestamps = [
            record["created_at"]
            for record in response.data["results"]
        ]
        self.assertEqual(
            timestamps,
            sorted(timestamps)
        )

    def test_invalid_ordering(self):
        self.authenticate(self.owner)
        response = self.client.get(self.url,{"ordering": "password"})
        self.assertEqual(response.status_code, 400)

    def test_post_not_allowed(self):
        self.authenticate(self.owner)
        response = self.client.post(self.url, {})
        self.assertEqual(
            response.status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED
        )