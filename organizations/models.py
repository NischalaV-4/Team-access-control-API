import hashlib

from django.db import models
from django.conf import settings
from uuid import uuid4
from django.core.exceptions import ValidationError

# Create your models here.
class Organization(models.Model):
    id = models.UUIDField(primary_key=True,default=uuid4)
    name = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

class OrganizationMembership(models.Model):
    ROLE_ADMIN = 'A'
    ROLE_OWNER='O'
    ROLE_MEMBER = 'M'
    ROLE_VIEWER = 'V'
    MEMBERSHIP_CHOICES = [
        (ROLE_ADMIN,'admin'),
        (ROLE_OWNER,'owner'),
        (ROLE_MEMBER,'member'),
        (ROLE_VIEWER,'viewer')
    ]
    id = models.UUIDField(primary_key=True,default=uuid4,editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE, related_name='organization_memberships')
    organization = models.ForeignKey(Organization,on_delete=models.CASCADE, related_name='memberships')
    role = models.CharField(max_length=1,choices=MEMBERSHIP_CHOICES)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
        models.UniqueConstraint(
            #this ensures that the combination of user and organization is unique
            fields=['user', 'organization'],
            name='unique_user_organization_membership'
        )
        ]
    def __str__(self):
        return f"{self.user} - {self.organization} ({self.get_role_display()})"


class Team(models.Model):
    id = models.UUIDField(primary_key=True,default=uuid4,editable=False)
    organization = models.ForeignKey(Organization,on_delete=models.CASCADE, related_name='teams')
    name=models.CharField(max_length=25)
    description = models.CharField(max_length=250,blank=True,default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints =[
            models.UniqueConstraint(
            fields = ['organization','name'],
            name='unique_teams_organization_level'
            )
        ]

class TeamMembership(models.Model):
    # to check if the user is a member of the organization before adding them to the team, we can use a foreign key to the OrganizationMembership model 
    # instead of directly referencing the User model. This way, we can ensure that only users who are members of the organization can be added to the team.
    # we should go with organizationmembership and team . because organizationmembership model already contains user and organization through foreign keys.
    # this way it minimizes the "removed from the org but still on the team" problem
    id = models.UUIDField(primary_key=True,default=uuid4,editable=False)
    organization_membership = models.ForeignKey(OrganizationMembership,on_delete=models.CASCADE, related_name='team_memberships')
    team = models.ForeignKey(Team,on_delete=models.CASCADE, related_name='memberships')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
        models.UniqueConstraint(
            fields = ['organization_membership', 'team'],
            name='unique_team_membership'
        )
        ]
    def __str__(self):
        return f"{self.organization_membership.user} - {self.team.name} ({self.organization_membership.get_role_display()})"

    def clean(self):
        if (self.organization_membership_id and self.team_id and self.organization_membership.organization_id!= self.team.organization_id
        ):
            raise ValidationError(
            "User must belong to the same organization as the team."
        )

class Invitation(models.Model):
    STATUS_PENDING = 'P'
    STATUS_ACCEPTED = 'A'
    STATUS_DECLINED = 'D'
    STATUS_REVOKED = 'R'
    STATUS_EXPIRED = 'E'
    STATUS_CHOICES = [
        (STATUS_PENDING, 'pending'),
        (STATUS_ACCEPTED, 'accepted'),
        (STATUS_DECLINED, 'declined'),
        (STATUS_REVOKED, 'revoked'),
        (STATUS_EXPIRED, 'expired'),
    ]
    id = models.UUIDField(primary_key=True,default=uuid4,editable=False)
    organization = models.ForeignKey(Organization,on_delete = models.CASCADE, related_name='invitations')
    email = models.EmailField()
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.CASCADE, related_name='sent_invitations')
    token_hash = models.CharField(max_length=100, unique=True)
    role = models.CharField(max_length=1,choices=OrganizationMembership.MEMBERSHIP_CHOICES)
    status = models.CharField(max_length=1,choices=STATUS_CHOICES,default=STATUS_PENDING)
    expires_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "email"],
                condition=models.Q(status="P"),
                name="unique_pending_org_invitation"
            )
        ]

    def __str__(self):
        return f"{self.email} - {self.organization}"
def hash_invitation_token(token):
    return hashlib.sha256(str(token).encode()).hexdigest() #.encode is a string function. 'token' is UUID not string

class EventType(models.TextChoices):
    USER_LOGIN = "USER_LOGIN", "User Login"
    ORGANIZATION_CREATED = (
        "ORGANIZATION_CREATED", "Organization Created"
    )
    MEMBER_INVITED = "MEMBER_INVITED", "Member Invited"
    MEMBER_JOINED = "MEMBER_JOINED", "Member Joined"
    ROLE_CHANGED = "ROLE_CHANGED", "Role Changed"
    MEMBER_REMOVED = "MEMBER_REMOVED", "Member Removed"
    SESSION_REVOKED = "SESSION_REVOKED", "Session Revoked"


#creating own queryset for auditlog model, for customizing it's behaviour
class AuditLogQuerySet(models.QuerySet):

    def update(self, **kwargs):
        raise TypeError("Audit logs cannot be modified.")

    def delete(self):
        raise TypeError("Audit logs cannot be deleted.")


class AuditLog(models.Model):
    id=models.UUIDField(primary_key=True,default=uuid4,editable=False) 
    user = models.ForeignKey(settings.AUTH_USER_MODEL,on_delete=models.SET_NULL,null=True,blank=True,related_name="audit_logs")
    organization = models.ForeignKey(Organization,on_delete=models.SET_NULL,null=True,blank=True,related_name="audit_logs")
    event_type = models.CharField(max_length=50,choices=EventType.choices)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    # by default, django models have a manager called objects
    # the manager is an interface through which you access database records
    objects  = AuditLogQuerySet.as_manager()
    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "-created_at"]),
            models.Index(fields=["user", "-created_at"]),
            models.Index(fields=["event_type"]),
        ]
    def save(self, *args, **kwargs):
        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise TypeError("Audit logs cannot be modified.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise TypeError("Audit logs cannot be deleted.")
    
    def __str__(self):
        return f"{self.event_type} - {self.created_at}"