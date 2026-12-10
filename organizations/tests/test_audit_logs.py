from django.test import TestCase
from django.contrib.auth import get_user_model
from organizations.models import (
    AuditLog,
    Organization,
    EventType
)
from organizations.services.audit import record_audit_event

User = get_user_model()
"""
Tests the AuditLog model and its behaviour.

- Audit log gets created correctly.
- Audit records cannot be updated.
- Audit records cannot be deleted.
- Queryset update/delete restrictions work.
- Required fields and relationships behave correctly.

"""

class AuditLogTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="alice",
            email="alice@example.com",
            password="TestPassword123!"
        )
        self.organization = Organization.objects.create(
            name="Acme"
        )

    #test audit creation
    def test_audit_log_is_created(self):
        log = record_audit_event(
            user=self.user,
            event_type=EventType.ORGANIZATION_CREATED,
            organization=self.organization,
            metadata={
                "organization_name": "Acme"
            }
        )
        self.assertTrue(
            AuditLog.objects.filter(id=log.id).exists()
        )
        self.assertEqual(
            log.user,
            self.user
        )
        self.assertEqual(
            log.organization,
            self.organization
        )
        self.assertEqual(
            log.event_type,
            EventType.ORGANIZATION_CREATED
        )
        self.assertEqual(
            log.metadata["organization_name"],
            "Acme"
        )

    def test_metadata_defaults_to_empty_dictionary(self):
        log = record_audit_event(
            user=self.user,
            event_type=EventType.USER_LOGIN
        )
        self.assertEqual(log.metadata, {})

    def test_organization_can_be_null(self):

        log = record_audit_event(
            user=self.user,
            event_type=EventType.USER_LOGIN
        )

        self.assertIsNone(log.organization)

    #test immutability
    def test_existing_audit_log_cannot_be_updated(self):
        log = record_audit_event(
            user=self.user,
            event_type = EventType.USER_LOGIN
        )
        log.metadata = {"changed":True}
        with self.assertRaises(TypeError):
            log.save()

    def test_existing_audit_log_cannot_be_deleted(self):
        log = record_audit_event(
            user=self.user,
            event_type=EventType.USER_LOGIN
        )
        with self.assertRaises(TypeError):
            log.delete()

    def test_queryset_update_is_blocked(self):
        record_audit_event(
            user=self.user,
            event_type=EventType.USER_LOGIN
        )
        with self.assertRaises(TypeError):
            AuditLog.objects.all().update(
                event_type=EventType.ROLE_CHANGED
            )

    def test_queryset_delete_is_blocked(self):
        record_audit_event(
            user=self.user,
            event_type=EventType.USER_LOGIN
        )
        with self.assertRaises(TypeError):
            AuditLog.objects.all().delete()

    #test that deleted users don't delete their history

    def test_audit_log_survives_user_deletion(self):
        log = record_audit_event(
            user=self.user,
            event_type=EventType.USER_LOGIN
        )
        log_id = log.id
        self.user.delete()
        saved_log = AuditLog.objects.get(id=log_id)
        self.assertIsNone(saved_log.user)
