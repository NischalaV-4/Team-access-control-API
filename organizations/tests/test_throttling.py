from django.core.cache import cache
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import User
from organizations.models import Organization
from organizations.models import OrganizationMembership


class InvitationThrottlingTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="alice",
            email="alice@example.com",
            password="StrongPassword123!"
        )
        self.organization = Organization.objects.create(
            name="Acme"
        )
        self.membership = OrganizationMembership.objects.create(
            user=self.user,
            organization=self.organization,
            role="OWNER"
        )
        self.client.force_authenticate(user=self.user)
        self.url = reverse(
            'invitation-list-create',
            kwargs={
                'organization_id': self.organization.id
            }
        )

    def test_invitation_requests_are_throttled(self):
        for i in range(5):
            data = {
                'email': f'user{i}@example.com',
                'role': 'MEMBER'
            }
            response = self.client.post(
                self.url,
                data,
                format='json'
            )
            self.assertNotEqual(response.status_code,status.HTTP_429_TOO_MANY_REQUESTS)
        data = {
            'email': 'sixth@example.com',
            'role': 'MEMBER'
        }
        response = self.client.post(
            self.url,
            data,
            format='json'
        )
        self.assertEqual(response.status_code,status.HTTP_429_TOO_MANY_REQUESTS)