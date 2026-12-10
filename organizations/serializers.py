from rest_framework import serializers

from accounts.models import User

from .models import Organization,OrganizationMembership,Team,TeamMembership,Invitation,AuditLog,EventType


class OrganizationSerializer(serializers.ModelSerializer):

    class Meta:
        model = Organization

        fields = ['id','name','created_at',]
        read_only_fields = ['id','created_at',]

class MembershipSerializer(serializers.ModelSerializer):
    user_id = serializers.IntegerField(source='user.id',read_only = True)
    username = serializers.CharField(source = 'user.username',read_only=True)
    class Meta:
        model = OrganizationMembership
        fields = ['id','user_id','username','role']

class TeamSerializer(serializers.ModelSerializer):
    class Meta:
        model= Team
        fields = ['id','name','description','created_at']
        read_only_fields = ['id','created_at']

    def validate_name(self,value):
        value=value.strip()
        if not value:
            raise serializers.ValidationError("Team name cannot be empty.")

        organization =  self.context.get("organization")
        if organization is None:
            raise serializers.ValidationError("Organization context is required")

        existing_teams = Team.objects.filter(
            organization = organization,
            name__iexact = value,
            )
        # During PATCH, exclude the current team(because we are modifying the current instance)
        if self.instance:
            existing_teams = existing_teams.exclude(
                    pk=self.instance.pk
                )

        if existing_teams.exists():
            raise serializers.ValidationError("A team with this name already exists in this organization.")
            
        return value

class TeamMembershipSerializer(serializers.ModelSerializer):
    user_id = serializers.UUIDField(source = "organization_membership.user.id",read_only=True)
    username = serializers.CharField(source = "organization_membership.user.username",read_only=True)
    email = serializers.EmailField(source = "organization_membership.user.email",read_only=True)
    role = serializers.CharField(source = "organization_membership.get_role_display",read_only=True)
    class Meta:
        model = TeamMembership
        fields = ['id','user_id','username','email','role','team_id']

class AddTeamMembershipSerializer(serializers.Serializer):
    #validating the user_id field to ensure that the user is a member of the organization before adding them to the team will be 
    # done in the view, as we need access to the organization context to perform this validation.
    user_id = serializers.UUIDField()

class InvitationCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Invitation
        fields = ["email"]
    def validate_email(self,value):
        return value.strip().lower()

class InvitationListSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(source="organization.name",read_only=True)
    invited_by_email = serializers.EmailField(source="invited_by.email",read_only=True)
    class Meta:
        model = Invitation
        fields = ["id","organization","organization_name","email","invited_by_email","role","status","expires_at","created_at","accepted_at"]

class InvitationDetailSerializer(serializers.ModelSerializer):
    organization_name = serializers.CharField(source="organization.name",read_only=True)

    class Meta:
        model = Invitation
        fields = ["organization_name","email","role","status","expires_at"]

class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = ['id','user','organization','event_type','metadata','created_at']
        read_only_fields = fields