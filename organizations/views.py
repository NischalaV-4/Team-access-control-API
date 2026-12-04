from django.shortcuts import render
from django.db import transaction
from django.shortcuts import get_object_or_404

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework.permissions import IsAuthenticated

from .models import Organization, OrganizationMembership,Team ,TeamMembership
from .serializers import OrganizationSerializer,MembershipSerializer,TeamSerializer,TeamMembershipSerializer,AddTeamMembershipSerializer

from .permissions import HasOrganizationPermission

# Create your views here.
class OrganizationListCreateView(APIView):

    permission_classes = [IsAuthenticated]

    def get(self, request):
        organizations = Organization.objects.filter(
            memberships__user=request.user
        ).distinct()
        serializer = OrganizationSerializer(organizations,many=True)
        return Response(serializer.data,status=status.HTTP_200_OK)

    def post(self, request):
        serializer = OrganizationSerializer(
            data=request.data
        )
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            #here the creation of organization and membership creation both operations take place in same transaction
            organization = serializer.save()

            OrganizationMembership.objects.create(
                user=request.user,
                organization=organization,
                role=OrganizationMembership.ROLE_OWNER
            )

        return Response(OrganizationSerializer(organization).data,status=status.HTTP_201_CREATED)


class OrganizationDetailView(APIView):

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
        organization = get_object_or_404(
            Organization,
            id=org_id
        )
        membership = get_object_or_404(
            OrganizationMembership,organization=organization,user_id=user_id
            )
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
        
        membership.role = new_role
        membership.save(updated_fields=["role"])
        return Response({"message":"Role updated successfully!"},status=status.HTTP_200_OK)

    def delete(self,request,org_id,user_id):
        organization = get_object_or_404(Organization,id=org_id)
        membership = get_object_or_404(OrganizationMembership,organization = organization,user_id = user_id)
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
        
        
