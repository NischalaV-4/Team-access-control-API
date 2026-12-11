import secrets

from django.db.migrations import serializer
from django.shortcuts import render
from django.db import transaction
from django.shortcuts import get_object_or_404
from datetime import timedelta
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework import generics, permissions
from rest_framework.exceptions import ValidationError
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated

from .models import Organization, OrganizationMembership,Team ,TeamMembership,Invitation,hash_invitation_token,EventType,AuditLog
from .serializers import(
     OrganizationSerializer,MembershipSerializer,TeamSerializer,TeamMembershipSerializer,
     AddTeamMembershipSerializer,InvitationCreateSerializer,InvitationListSerializer,InvitationDetailSerializer,AuditLogSerializer)

from .permissions import HasOrganizationPermission,IsOrganizationAdmin
from .services.audit import record_audit_event
from .pagination import AuditLogPagination
from rest_framework.throttling import ScopedRateThrottle
import uuid

# Create your views here.
class OrganizationListCreateView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):
        #returns the organizations user belongs to
        organizations = Organization.objects.filter(
            memberships__user=request.user
        ).distinct()
        serializer = OrganizationSerializer(organizations,many=True)
        return Response(serializer.data,status=status.HTTP_200_OK)

    def post(self, request):
        serializer = OrganizationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            #here the creation of organization and membership creation both operations take place in same transaction
            organization = serializer.save()
            OrganizationMembership.objects.create(user=request.user,organization=organization,role=OrganizationMembership.ROLE_OWNER)
            record_audit_event(user=request.user,
            event_type=EventType.ORGANIZATION_CREATED,
            organization=organization,
            metadata={
                "organization_name": organization.name
            }
        )
        return Response(OrganizationSerializer(organization).data,status=status.HTTP_201_CREATED)


class OrganizationDetailView(APIView):
    #returns only authorized organization
    permission_classes = [IsAuthenticated]
    def get(self, request, pk):
        organization = get_object_or_404(
            Organization.objects.filter(
                memberships__user=request.user
            ),
            pk=pk
        )
        serializer = OrganizationSerializer(organization)
        return Response(serializer.data,status=status.HTTP_200_OK)
    def patch(self, request, pk):
        organization = get_object_or_404(Organization,pk=pk)
        serializer = OrganizationSerializer(organization,data=request.data,partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data,status=status.HTTP_200_OK)
    def delete(self, request, pk):
        organization = get_object_or_404(Organization,pk=pk)
        organization.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

class OrganizationMembers(APIView):
    permission_classes = [IsAuthenticated,HasOrganizationPermission]
    required_permission = "users.read"    
    def get(self,request,org_id):
        organization = get_object_or_404(Organization,id=org_id)
        memberships = OrganizationMembership.objects.filter(
            organization = organization
        ).select_related('user')
        serializer = MembershipSerializer(memberships,many=True)
        return Response(serializer.data)


class OrganizationMemberdetailView(APIView):
    permission_classes = [IsAuthenticated,HasOrganizationPermission]
    required_permission = "users.update"
    def patch(self,request,org_id,user_id):
        organization = get_object_or_404(Organization,id=org_id)
        with transaction.atomic():
            membership = get_object_or_404(OrganizationMembership.objects.select_for_update(),organization=organization,user_id=user_id)
            # here select_for_update() is used because it locks the selected database row until the transaction finishes
            requested_role = request.data.get("role")
            if not isinstance(requested_role, str) or not requested_role.strip():
                return Response(
                    {"message": "Role is required."},
                    status=status.HTTP_400_BAD_REQUEST
                )        
            new_role = requested_role.strip().upper()
            allowed_roles = dict(OrganizationMembership.MEMBERSHIP_CHOICES).keys()
            if new_role not in allowed_roles:
                return Response({"message":"The requested role does not exist in defined organization roles"},status = status.HTTP_400_BAD_REQUEST)
            old_role = membership.role

            # Update only if the role actually changed
            if old_role != new_role:

                membership.role = new_role
                membership.save(update_fields=["role"])
                record_audit_event(
                    user=request.user,
                    event_type=EventType.ROLE_CHANGED,
                    organization=organization,
                    metadata={
                        "target_user_id": str(membership.user_id),
                        "old_role": old_role,
                        "new_role": new_role
                    }
                )
            return Response({"message":"Role updated successfully!"},status=status.HTTP_200_OK)

    def delete(self,request,org_id,user_id):
        organization = get_object_or_404(Organization,id=org_id)
        membership = get_object_or_404(OrganizationMembership,organization = organization,user_id = user_id)

        # Capture details before deleting membership
        removed_user_id = membership.user_id
        removed_role = membership.role

        # Create audit record
        record_audit_event(
            user=request.user,
            event_type=EventType.MEMBER_REMOVED,
            organization=organization,
            metadata={
                "removed_user_id": str(removed_user_id),
                "removed_role": removed_role
            }
        )

        membership.delete()
        return Response(
            status=status.HTTP_200_OK
        )


class OrganizationTeamListCreateView(APIView):
    permission_classes = [IsAuthenticated,HasOrganizationPermission,]
    required_permission = {
        "GET": "teams.read",
        "POST": "teams.write",
    }
    def get(self, request, org_id):
        organization = get_object_or_404(Organization,pk=org_id)
        teams = Team.objects.filter(organization=organization).order_by("created_at")
        serializer = TeamSerializer(
            teams,
            many=True,
            context={"request": request,"organization": organization,},
        )
        return Response(serializer.data,status=status.HTTP_200_OK,)

    def post(self, request, org_id):
        organization = get_object_or_404(Organization,pk=org_id)
        serializer = TeamSerializer(
            data=request.data,
            context={"request": request,"organization": organization},
        )
        serializer.is_valid(raise_exception=True)
        team = serializer.save(organization=organization)
        return Response(TeamSerializer(
                team,
                context={"request": request,"organization": organization},
            ).data,status=status.HTTP_201_CREATED)

class TeamDetailView(APIView):
    permission_classes = [IsAuthenticated,HasOrganizationPermission,]
    required_permission = {
        "GET": "teams.read",
        "PATCH": "teams.write",
        "DELETE": "teams.write",
    }

    def get(self, request, team_id):
        team = get_object_or_404(Team,pk=team_id,)
        serializer = TeamSerializer(
            team,
            context={"request": request,"organization": team.organization,},
        )
        return Response(serializer.data,status=status.HTTP_200_OK,)

    def patch(self, request, team_id):
        team = get_object_or_404(Team,pk=team_id)
        serializer = TeamSerializer(team,data=request.data,partial=True,
            context={"request": request,"organization": team.organization,
            }
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data,status=status.HTTP_200_OK)

    def delete(self, request, team_id):
        team = get_object_or_404(Team,pk=team_id)
        team.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

class TeamMembershipList(APIView):
    permission_classes = [IsAuthenticated,HasOrganizationPermission]
    required_permission = {
        "GET":"teams.read",
        "POST":"teams.write",
        "DELETE":"teams.write"
    }
    def get(self,request,team_id):
        #find the team
        # get all the memberships for that team
        # serialize the memberships and return the response
        team = get_object_or_404(Team,id=team_id)
        memberships = TeamMembership.objects.filter(team = team).select_related('organization_membership__user')
        serializer = TeamMembershipSerializer(memberships,many=True)
        return Response(serializer.data,status=status.HTTP_200_OK)

    def post(self,request,team_id):
        #get the team id from the url
        #validate the request data using AddTeamMembershipSerializer
        #validate the user's organization membership and role
        #create a new TeamMembership object and return the serialized data
        team = get_object_or_404(Team,id=team_id)
        serializer = AddTeamMembershipSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership_id = serializer.validated_data["user_id"]
        organization_membership = get_object_or_404(OrganizationMembership,id=membership_id,organization = team.organization)
        membership , created = TeamMembership.objects.get_or_create(
            organization_membership = organization_membership,
            team = team
        )

        #Handle the duplicate membership case
        if not created:
            return Response({"message":"User is already member of the team."},status=status.HTTP_409_CONFLICT)

        #return the response as created serialized data
        response_serializer = TeamMembershipSerializer(membership)
        return Response(response_serializer.data,status=status.HTTP_201_CREATED)

    def delete(self,request,team_id,user_id):
        #find the team
        team = get_object_or_404(Team,id=team_id)
        #find the team_membership by using the foreign key relationship between TeamMembership and OrganizationMembership and the user_id
        membership = get_object_or_404(TeamMembership,team=team,organization_membership__user_id=user_id,organization_membership__organization=team.organization)
        #delete the membership
        membership.delete()
        return Response({"message": "Team member removed successfully."},status=status.HTTP_200_OK)

class InvitationSendView(APIView):
    # we first check whether the inviter is authenticated and verify if they belong to the organization and have the required permission to send invitations.
    permission_classes = [IsAuthenticated,HasOrganizationPermission]
    required_permission = "users.invite"
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'invitation'

    def post(self,request,org_id):
        #find the organization
        organization = get_object_or_404(Organization,id=org_id)

        #validate email of the invitee
        serializer = InvitationCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]

        # Mark old pending invitations as expired
        Invitation.objects.filter(organization=organization,email=email,status=Invitation.STATUS_PENDING,expires_at__lte=timezone.now()).update(
            status=Invitation.STATUS_EXPIRED
        )
        #check whether the invitee is already a member of the organization
        if OrganizationMembership.objects.filter(organization = organization,user__email = email).exists():
            return Response({"message":"User already exists in this organization."},status = status.HTTP_400_BAD_REQUEST)

        #check if the invitee has other invitation that are pending for the same organization
        if Invitation.objects.filter(organization=organization , email=email,status=Invitation.STATUS_PENDING).exists():
            return Response({"message":"An invitation has already been sent to this email for this organization."},status=status.HTTP_400_BAD_REQUEST)

        #generate a unique invitation token
        raw_token = secrets.token_urlsafe(32)
        token_hash = hash_invitation_token(raw_token)

        #calculate expiration time for the invitation (24 hours from now)
        expiration_time = timezone.now() + timedelta(hours=24)

        #create and save invitation record in the database
        with transaction.atomic():
            invite = Invitation.objects.create(
                organization=organization,
                email=email,
                invited_by=request.user,
                token_hash=token_hash,
                role=OrganizationMembership.ROLE_MEMBER,
                expires_at=expiration_time
            )
         # Send raw_token through your email service.
        # Never store or return it in invitation listings.
            record_audit_event(
                user=request.user,
                event_type=EventType.MEMBER_INVITED,
                organization=organization,
                metadata={"invited_email": email,"invitation_id": str(invite.id),"assigned_role": invite.role}
            )
            return Response(
                {
                 "message": "Invitation created successfully.",
                "invitation_id": str(invite.id),
                "invitation_token": raw_token,
                "expires_at": invite.expires_at
                },
                status=status.HTTP_201_CREATED
            )


class MyInvitationsListView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
    # Get the email of the authenticated user
        email = request.user.email
        # Find invitations sent to this user's email
        invitations = Invitation.objects.filter(email__iexact=email).select_related(
            "organization",
            "invited_by"
        ).order_by("-created_at")

        # Check and update expired pending invitations
        invitations.filter(status=Invitation.STATUS_PENDING,expires_at__lte=timezone.now()).update(status=Invitation.STATUS_EXPIRED)

        # Serialize the invitation records
        serializer = InvitationListSerializer(invitations,many=True)
        return Response(serializer.data,status=status.HTTP_200_OK)

class InvitationDetailView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self,request,token):
        token_hash = hash_invitation_token(token)
        invitation = get_object_or_404(Invitation,token_hash=token_hash)
        if invitation.status != Invitation.STATUS_PENDING:
            return Response({"message": "Invitation is no longer valid."},status=status.HTTP_400_BAD_REQUEST)
        
        if invitation.expires_at <= timezone.now():
            invitation.status = Invitation.STATUS_EXPIRED
            invitation.save(update_fields=["status"])
            return Response({"message": "Invitation has expired."},status=status.HTTP_400_BAD_REQUEST)
        serializer = InvitationDetailSerializer(invitation)
        return Response(
            serializer.data,
            status=status.HTTP_200_OK
        )


class InvitationAcceptView(APIView):
    permission_classes = [IsAuthenticated]
    #an invitation represents the possibility of membership. Only after acceptance should the actual organization membership be created.
    def post(self,request,token):
        #get the token from the url and find the invitation
        token_hash = hash_invitation_token(token)
        #transaction.atomic() ensures membership creation and invitation acceptance happen together.
        with transaction.atomic():
            invitation = get_object_or_404(Invitation,token_hash=token_hash)

            #check whether the invitation is still valid and not expired
            if invitation.status != Invitation.STATUS_PENDING:
                return Response({"message":"This invitation is no longer valid."},status=status.HTTP_400_BAD_REQUEST)
            if invitation.expires_at<=timezone.now():
                invitation.status = Invitation.STATUS_EXPIRED
                invitation.save(update_fields=["status"])
                return Response({"message":"This invitation has expired."},status=status.HTTP_400_BAD_REQUEST)

            #compare the authenticated user's email with the invitation email to verify that the invitation is being accepted by the intended recipient
            if invitation.email.lower() != request.user.email.lower():
                return Response({"message":"This invitation is not intended for your email address."},status=status.HTTP_403_FORBIDDEN)
        
            #check if the user is already member of the organization
            if OrganizationMembership.objects.filter(organization=invitation.organization,user=request.user).exists():
                return Response({"message":"You are already a member of this organization."},status=status.HTTP_400_BAD_REQUEST)

            #create a new membership record for the user in the organization with a default role of "member"
            membership = OrganizationMembership.objects.create(user=request.user,organization=invitation.organization,role=OrganizationMembership.ROLE_MEMBER)

            #update the invitation status to "accepted"
            invitation.status = Invitation.STATUS_ACCEPTED
            invitation.accepted_at=timezone.now()
            invitation.save(update_fields=["status","accepted_at"])
            record_audit_event(
                user=request.user,
                event_type=EventType.MEMBER_JOINED,
                organization=invitation.organization,
                metadata={
                    "membership_id": str(membership.id),
                    "joined_role": membership.role
                    }
                )   
        return Response({"message":"You have successfully joined the organization."},status=status.HTTP_200_OK)

class InvitationRevokeView(APIView):
    permission_classes = [IsAuthenticated,HasOrganizationPermission]
    required_permission = "users.invite"
    def post(self,request,org_id,invitation_id):
        organization = get_object_or_404(Organization,id=org_id)
        invitation = get_object_or_404(Invitation,id=invitation_id,organization=organization)

        if invitation.status != Invitation.STATUS_PENDING:
            return Response({"message":"This invitation is no longer valid."},status=status.HTTP_400_BAD_REQUEST)

        invitation.status = Invitation.STATUS_REVOKED
        invitation.save(update_fields=["status"])
        return Response({"message":"Invitation has been revoked successfully."},status=status.HTTP_200_OK)

class InvitationDeclineView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self,request,token):
        token_hash = hash_invitation_token(token)
        with transaction.atomic():
            #get the invitation by token hash
            invitation = get_object_or_404(Invitation,token_hash=token_hash)
            if invitation.status != Invitation.STATUS_PENDING:
                return Response({"message":"This invitation is no longer valid."},status=status.HTTP_400_BAD_REQUEST)

            if invitation.expires_at <= timezone.now():
                invitation.status = Invitation.STATUS_EXPIRED
                invitation.save(update_fields=["status"])
                return Response({"message":"This invitation has expired."},status=status.HTTP_400_BAD_REQUEST)

            if invitation.email.lower() != request.user.email.lower():
                return Response({"message":"This invitation is not intended for your email address."},status=status.HTTP_403_FORBIDDEN)
            invitation.status = Invitation.STATUS_DECLINED
            invitation.save(update_fields=["status"])
            return Response({"message":"Invitation has been declined successfully."},status=status.HTTP_200_OK)

class AuditLogListAPIView(generics.ListAPIView):
    serializer_class = AuditLogSerializer
    permission_classes = [
        permissions.IsAuthenticated,
        IsOrganizationAdmin
        ]
    pagination_class = AuditLogPagination

    def get_queryset(self):
        organization_id = self.kwargs["organization_id"]
        # Step 1: Organization-level restriction
        queryset = AuditLog.objects.filter(
            organization_id=organization_id
        )

        # Step 2: Filter by event type
        event_type = self.request.query_params.get("event_type")
        if event_type:
           queryset = queryset.filter(
            event_type=event_type)

        # Step 3: Filter by user
        user_id = self.request.query_params.get("user_id")
        if user_id:
            queryset = queryset.filter(user_id=user_id)

        # Step 4: Filter by start date
        start_date = self.request.query_params.get("start_date")
        if start_date:
            parsed_start = parse_date(start_date)

            if parsed_start is None:
                raise ValidationError({"start_date": "Invalid date. Use YYYY-MM-DD."})
            queryset = queryset.filter(
            created_at__date__gte=parsed_start
            )

        # Step 5: Filter by end date
        end_date = self.request.query_params.get("end_date")
        if end_date:
            parsed_end = parse_date(end_date)
            if parsed_end is None:
                raise ValidationError({"end_date": "Invalid date. Use YYYY-MM-DD."})

            if start_date and parsed_start > parsed_end:
                raise ValidationError({"end_date": "End date cannot be before start date."})
            queryset = queryset.filter(created_at__date__lte=parsed_end)

        # Step 6: Ordering
        ordering = self.request.query_params.get("ordering","-created_at")
        allowed_ordering = ["created_at","-created_at"]
        if ordering not in allowed_ordering:
            raise ValidationError({"ordering": "Allowed values: created_at, -created_at."})
        queryset = queryset.order_by(ordering, "id")
        return queryset