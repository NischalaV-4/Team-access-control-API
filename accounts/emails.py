from django.conf import settings
from django.core.mail import send_mail

def send_password_reset_email(user,token):
    reset_link = f"{settings.PASSWORD_RESET_URL}?token={token}"
    subject = "Password Reset Request"
    message = f"""
    Hello {user.username},

    We received a request to reset your password.

    Click the link below to reset it:

    {reset_link}

    This link expires in 15 minutes.

    If you did not request this, you can ignore this email.
    """
    send_mail(subject=subject,message=message,from_email=settings.DEFAULT_FROM_EMAIL,recipient_list=[user.email],fail_silently=False)