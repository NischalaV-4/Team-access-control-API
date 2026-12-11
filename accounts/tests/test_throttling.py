from django.test import override_settings
from django.core.cache import cache
from django.urls import reverse

from rest_framework.test import APITestCase
from rest_framework import status


@override_settings(
    REST_FRAMEWORK={
        'DEFAULT_THROTTLE_RATES': {
            'anon': '5/min',
            'password_reset': '3/hour',
            'invitation': '5/hour',
        }
    }
)
class ThrottlingTests(APITestCase):
    def setUp(self):
        cache.clear()
    def test_registration_throttling(self):
        url = reverse('register')
        data = {
            'username': 'testuser',
            'email': 'test@example.com',
            'password': 'StrongPassword123!'
        }
        # First five requests should not be throttled.
        for _ in range(5):
            response = self.client.post(url, data)
            self.assertNotEqual(response.status_code,status.HTTP_429_TOO_MANY_REQUESTS)

        # Sixth request should be throttled.
        response = self.client.post(url, data)
        self.assertEqual(response.status_code,status.HTTP_429_TOO_MANY_REQUESTS)

    def test_password_reset_throttling(self):
        url = reverse('password-reset-request')
        data = {
            'email': 'test@example.com'
        }
        for _ in range(3):
            response = self.client.post(url, data)
            self.assertNotEqual(response.status_code,status.HTTP_429_TOO_MANY_REQUESTS)
        response = self.client.post(url, data)
        self.assertEqual(response.status_code,status.HTTP_429_TOO_MANY_REQUESTS)