import hashlib
from django.contrib.auth import authenticate,get_user_model
from django.contrib.auth.password_validation import validate_password
from django.shortcuts import get_object_or_404
from django.db import transaction
from django.utils import timezone
from rest_framework import generics
from .models import User,PasswordReset,hash_token
from .serializers import RegisterSerializer,PasswordResetRequestSerializer,PasswordResetConfirmSerializer
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework.permissions import AllowAny,IsAuthenticated
from rest_framework.exceptions import ValidationError
from rest_framework_simplejwt.token_blacklist.models import(
    OutstandingToken,BlacklistedToken,
)

from organizations.models import EventType
from organizations.services.audit import record_audit_event
from .services import create_password_reset_token,get_valid_password_reset_token
from .emails import send_password_reset_email
from rest_framework.throttling import AnonRateThrottle,ScopedRateThrottle


User = get_user_model()


class RegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]
    throttle_classes = [AnonRateThrottle]

class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [AnonRateThrottle]
    def post(self,request):
        username = request.data.get("username")
        password = request.data.get("password")

        if not username or not password:
            return Response(
                {"error": "Username and password are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        user = authenticate(request,username=username,password=password,)
        if user is None:
            return Response(
                {"error":"Invalid credentials."},
                status = status.HTTP_401_UNAUTHORIZED,
            )
        refresh = RefreshToken.for_user(user)
        record_audit_event(
            user=user,
            event_type=EventType.USER_LOGIN,
            organization=None,
            metadata={
                "authentication_method": "password"
                }
            )
        return Response(
            {
            "access":str(refresh.access_token),
            "refresh":str(refresh),
            },
            status = status.HTTP_200_OK,
        )

class ProtectedView(APIView):
    #just to verify if the login works or not
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response(
            {
                "message": "You are authenticated!",
                "user_id": request.user.pk,
            },
            status=status.HTTP_200_OK,
        )

class LogoutView(APIView):
    permission_classes=[IsAuthenticated]

    def post(self,request):
        refresh_token=request.data.get("refresh")
        if not refresh_token:
            return Response(
                {"message":"Refresh Token is required"},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
            return Response(
                {"message":"logged out successfully"},
                status=status.HTTP_205_RESET_CONTENT,
            )
        except:
            return Response(
                {"message":"Invalid or revoked refresh token"},
                status = status.HTTP_400_BAD_REQUEST,
            )

class SessionListView(APIView):
    permission_classes=[IsAuthenticated]
    def get(self,request):
        tokens = OutstandingToken.objects.filter(
            user = request.user
        ).order_by("_created_at")

        sessions = []

        for token in tokens:
            revoked = BlacklistedToken.objects.filter(
                token=token
            ).exists()

            sessions.append({
                "id":token.id,
                "created_at":token.created_at,
                "expires_at":token.expires_at,
                "revoked":revoked,
            })
        return Response({"sessions":sessions})

class SessionRevokeView(APIView):
    permission_classes=[IsAuthenticated]

    def delete(self,request,session_id):
        try:
            session = get_object_or_404(OutstandingToken,id=session_id,user=request.user)
            token = RefreshToken(session.token)
            with transaction.atomic():
                token.blacklist()
                record_audit_event(
                    user=request.user,
                    event_type=EventType.SESSION_REVOKED,
                    organization=None,
                    metadata={
                        "session_id": str(session_id),
                        "revoked_user_id": str(request.user.id)
                        }
                    )
        except TokenError:
            if not BlacklistedToken.objects.filter(token=session).exists:
                return Response(
                    {"message":"Unable to revoke session"},
                    status = status.HTTP_400_BAD_REQUEST,
                )

        return Response(
            {"message":"Session revoked successfully."},
            status = status.HTTP_200_OK,
        )

class PasswordResetRequestView(APIView):
    #this is a public endpoint . SO no need to be authenticated user 
    permission_classes=[AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'password_reset'
    def post(self,request):
        #validate incoming data
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        #extract email address
        email = serializer.validated_data["email"]

        #find the user
        user = User.objects.filter(email__iexact=email).first()

        #generate token and send email if the user exists
        if user:
            token = create_password_reset_token(user)
            send_password_reset_email(user,token)
        return Response({
           "detail": "If an account exists for this email, password reset instructions will be sent."
            },status=status.HTTP_200_OK)

class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    def post(self,request):
        # validate the incoming data
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        token = serializer.validated_data["token"]
        new_password = serializer.validated_data["new_password"]

        #hash the token and find the corresponding record
        token_hash = hash_token(token)

        # database transaction
        with transaction.atomic():
            reset_record = PasswordReset.objects.select_for_update().filter(token_hash = token_hash).select_related("user").first()

            #check the token validity
            if reset_record is None or reset_record.used_at is not None or reset_record.revoked_at is not None or reset_record.expires_at<=timezone.now():
                raise ValidationError({
                    "token":"Invalid or expired password reset token"
                })        
            user = reset_record.user

            #validate the password against user attributes
            #this method validates if the password is in correct format and is not to easy
            # needs the user object to check whether the new password is too similar to their existing user information.
            validate_password(new_password,user=user)

            #update password
            user.set_password(new_password)
            user.save(update_fields=["password"])

            #mark the token as used
            reset_record.used_at = timezone.now()
            reset_record.save(update_fields=["used_at"])

            # 8. Revoke other outstanding tokens
            PasswordReset.objects.filter(user=user,used_at__isnull=True,
                revoked_at__isnull=True
            ).exclude(pk=reset_record.pk).update(revoked_at=timezone.now())

        return Response(
            {
                "detail": "Password has been reset successfully."
            },status=status.HTTP_200_OK)
