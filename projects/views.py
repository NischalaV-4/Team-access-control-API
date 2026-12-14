from django.shortcuts import get_object_or_404, render
from rest_framework.views import APIView, Response
from rest_framework.permissions import IsAuthenticated
from rest_framework import status

from projects.permissions import IsProjectOwnerOrOrgAdmin
from .serializers import ProjectSerializer
from .models import Project
from organizations.models import Organization,OrganizationMembership
from organizations.permissions import HasOrganizationPermission

# Create your views here.
class ProjectListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated,HasOrganizationPermission]
    required_permission = {
        "GET": "projects.read",
        "POST": "projects.write",
    }
    def get_organization_membership(self, request, organization_id):
        return get_object_or_404(OrganizationMembership,user=request.user,organization_id=organization_id)
    
    def get(self,request,organization_id):
        membership = self.get_organization_membership(request,organization_id)
        projects = Project.objects.filter(organization=membership.organization)
        serializer = ProjectSerializer    (projects,many=True)
        return Response(serializer.data,status=status.HTTP_200_OK)

    def post(self,request,organization_id):
        membership=self.get_organization_membership(request,organization_id)
        serializer =ProjectSerializer(data = request.data)
        serializer.is_valid(raise_exception = True)
        serializer.save(
            organization = membership.organization,
            created_by=request.user
        )
        return Response(serializer.data,status=status.HTTP_201_CREATED)

class ProjectDetailAPIView(APIView):
    permission_classes = [
        IsAuthenticated,
        HasOrganizationPermission,
        IsProjectOwnerOrOrgAdmin,
    ]
    required_permission = {
        "GET": "projects.read",
        "PUT": "projects.write",
        "PATCH": "projects.write",
        "DELETE": "projects.write",
    }
    def get_object(self, request, organization_id, pk):
        project = get_object_or_404(Project.objects.filter(organization_id=organization_id),pk=pk)
        self.check_object_permissions(request, project)
        return project

    def get(self, request, organization_id, pk):
        project = self.get_object(request, organization_id, pk)
        serializer = ProjectSerializer(project)
        return Response(serializer.data)

    def put(self, request, organization_id, pk):
        project = self.get_object(request, organization_id, pk)
        serializer = ProjectSerializer(project,data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def patch(self, request, organization_id, pk):
        project = self.get_object(request, organization_id, pk)
        serializer = ProjectSerializer(project,data=request.data,partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, organization_id, pk):
        project = self.get_object(request, organization_id, pk)
        project.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)