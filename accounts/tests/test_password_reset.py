from django.urls import reverse
from django.contrib.auth import get_user_model
from django.core import mail
from django.utils import timezone
from django.test import TestCase, override_settings
from datetime import timedelta
import hashlib
from accounts.models import PasswordReset

User = get_user_model()

#The locmem email backend stores sent emails in mail.outbox, so we can inspect them during tests.
@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")

class PasswordResetTests(TestCase):

    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser",
            email="test@example.com",
            password="OldPassword@123"
        )
        self.request_url = reverse("password-reset-request")
        self.confirm_url = reverse("password-reset-confirm")

    def get_token_from_email(self):
        #to get raw token from email
        email_body = mail.outbox[-1].body
        token = email_body.split("token=")[1].split()[0]
        return token

    def test_password_reset_request(self):
        # checking the reset flow - the request succeeds - email is sent - the email goes to correct user - a reset record is created in database
        response = self.client.post(
            self.request_url,
            {"email": "test@example.com"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to,["test@example.com"])
        self.assertEqual(PasswordReset.objects.count(), 1)

    def test_unknown_email(self):
        response = self.client.post(
            self.request_url,
            {"email": "unknown@example.com"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(PasswordReset.objects.count(), 0)

    def test_token_is_stored_as_hash(self):
        self.client.post(
            self.request_url,
            {"email": "test@example.com"}
        )
        token = self.get_token_from_email()
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        reset_record = PasswordReset.objects.first()
        self.assertEqual(reset_record.token_hash, token_hash)
        self.assertNotEqual(reset_record.token_hash, token)

    def test_latest_request_revokes_previous_token(self):
        self.client.post(
            self.request_url,
            {"email": "test@example.com"}
        )
        first_record = PasswordReset.objects.first()
        self.client.post(
            self.request_url,
            {"email": "test@example.com"}
        )
        first_record.refresh_from_db()
        self.assertIsNotNone(first_record.revoked_at)
        self.assertEqual(PasswordReset.objects.count(), 2)

    def test_password_reset_success(self):
        self.client.post(
            self.request_url,
            {"email": "test@example.com"}
        )
        token = self.get_token_from_email()
        response = self.client.post(
            self.confirm_url,
            {
                "token": token,
                "new_password": "NewPassword@123",
                "confirm_password": "NewPassword@123"
            }
       )
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("NewPassword@123"))
        reset_record = PasswordReset.objects.first()
        self.assertIsNotNone(reset_record.used_at)

    def test_used_token_cannot_be_reused(self):
        self.client.post(
            self.request_url,
            {"email": "test@example.com"}
        )
        token = self.get_token_from_email()
        data = {
            "token": token,
            "new_password": "NewPassword@123",
            "confirm_password": "NewPassword@123"
        }
        first_response = self.client.post(self.confirm_url, data)
        second_response = self.client.post(self.confirm_url, data)
        self.assertEqual(first_response.status_code, 200)
        self.assertEqual(second_response.status_code, 400)

    def test_expired_token_is_rejected(self):
        self.client.post(
            self.request_url,
            {"email": "test@example.com"}
        )
        token = self.get_token_from_email()
        reset_record = PasswordReset.objects.first()
        reset_record.expires_at = timezone.now() - timedelta(minutes=5)
        reset_record.save()
        response = self.client.post(
            self.confirm_url,
            {
                "token": token,
                "new_password": "NewPassword@123",
                "confirm_password": "NewPassword@123"
            }
        )
        self.assertEqual(response.status_code, 400)

    def test_passwords_do_not_match(self):
        self.client.post(
            self.request_url,
            {"email": "test@example.com"}
        )
        token = self.get_token_from_email()
        response = self.client.post(
            self.confirm_url,
            {
                "token": token,
                "new_password": "NewPassword@123",
                "confirm_password": "DifferentPassword@123"
            }
        )
        self.assertEqual(response.status_code, 400)

    def test_old_password_no_longer_works(self):
        self.client.post(
            self.request_url,
            {"email": "test@example.com"}
        )
        token = self.get_token_from_email()
        self.client.post(
            self.confirm_url,
            {
                "token": token,
                "new_password": "NewPassword@123",
                "confirm_password": "NewPassword@123"
            }
        )
        self.user.refresh_from_db()
        self.assertFalse(self.user.check_password("OldPassword@123"))
        self.assertTrue(self.user.check_password("NewPassword@123"))