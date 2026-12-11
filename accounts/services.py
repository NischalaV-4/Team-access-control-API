from django.utils import timezone
from datetime import timedelta
from django.db import transaction
from .models import PasswordReset
import secrets
import hashlib

def create_password_reset_token(user):
    token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(token.encode()).hexdigest()

    #calculate expiration time
    expires_at = timezone.now() + timedelta(minutes=15)

    with transaction.atomic():
        #revoking the expired tokens and making sure only the latest request is active
        PasswordReset.objects.filter(user=user,used_at__isnull = True,revoked_at__isnull = True,expires_at__gt = timezone.now()).update(
            revoked_at=timezone.now()
        )
        PasswordReset.objects.create(user=user,token_hash=token_hash,expires_at=timezone.now() + timedelta(minutes=15))
        return token

def get_valid_password_reset_token(raw_token):
    token_hash = hashlib.sha256(raw_token.encode()).hexdigest()
    reset_record = PasswordReset.objects.filter(
        token_hash=token_hash,
        used_at__isnull=True,
        revoked_at__isnull=True,
        expires_at__gt=timezone.now()
    ).select_related("user").first()
    return reset_record

