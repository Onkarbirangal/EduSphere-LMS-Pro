import os
import secrets
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.mail import send_mail
from django.conf import settings
from django.utils import timezone

from apps.accounts.models import User, UserVerificationToken
from apps.accounts.services import log_audit_action, record_user_login


def validate_uploaded_file(uploaded_file, allowed_exts=None, max_mb=15):
    """Validates uploaded file extension and size safely server-side."""
    if not uploaded_file:
        return False, "No file provided."
    allowed = allowed_exts or {'.pdf', '.png', '.jpg', '.jpeg', '.webp', '.doc', '.docx', '.txt', '.mp4', '.webm'}
    ext = os.path.splitext(uploaded_file.name or '')[1].lower()
    if ext not in allowed:
        return False, f"File extension '{ext or 'none'}' is not permitted."
    max_bytes = max_mb * 1024 * 1024
    if getattr(uploaded_file, 'size', 0) > max_bytes:
        return False, f"File exceeds maximum allowed size ({max_mb} MB)."
    return True, None


@login_required
def send_verification_email_view(request):
    user = request.user
    if not user.email:
        messages.warning(request, "Please add an email address to your profile before verifying.")
        return redirect('profile')
    token_str = secrets.token_urlsafe(24)
    UserVerificationToken.objects.create(
        user=user,
        token_type=UserVerificationToken.TokenType.EMAIL_VERIFY,
        token=token_str,
        expires_at=timezone.now() + timezone.timedelta(hours=24),
    )
    verify_link = request.build_absolute_uri(f"/verify-email/{token_str}/")
    send_mail(
        subject="Verify your EduSphere LMS Pro email",
        message=f"Hello {user.get_full_name() or user.username},\n\nConfirm your email address by visiting:\n{verify_link}\n",
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=True,
    )
    messages.success(request, f"Verification email dispatched to {user.email}.")
    return redirect('privacy_center')


def verify_email_token_view(request, token):
    tok = UserVerificationToken.objects.select_related('user').filter(
        token=token,
        token_type=UserVerificationToken.TokenType.EMAIL_VERIFY,
        is_used=False,
        expires_at__gte=timezone.now(),
    ).first()
    if not tok:
        messages.error(request, "Verification link is invalid or expired.")
        return redirect('login')
    tok.is_used = True
    tok.save(update_fields=['is_used'])
    tok.user.is_verified = True
    tok.user.save(update_fields=['is_verified'])
    log_audit_action(tok.user, 'EMAIL_VERIFIED', 'User', tok.user.id, 'Email verified via token', request)
    messages.success(request, "Your email address has been verified!")
    return redirect('portal_dispatch' if request.user.is_authenticated else 'login')


def forgot_password_view(request):
    if request.method == 'POST':
        identifier = (request.POST.get('identifier') or '').strip()
        user = User.objects.filter(email__iexact=identifier).first() or User.objects.filter(username=identifier).first()
        if user and user.email:
            token_str = secrets.token_urlsafe(24)
            UserVerificationToken.objects.create(
                user=user,
                token_type=UserVerificationToken.TokenType.PASSWORD_RESET,
                token=token_str,
                expires_at=timezone.now() + timezone.timedelta(hours=2),
            )
            reset_link = request.build_absolute_uri(f"/reset-password/{token_str}/")
            send_mail(
                subject="EduSphere LMS Pro Password Reset",
                message=f"Reset your password within 2 hours using this link:\n{reset_link}\n",
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=True,
            )
        # Always show generic confirmation to avoid account enumeration
        messages.success(request, "If an account matched that username or email, a password reset link has been sent.")
        return redirect('forgot_password')
    return render(request, 'public/forgot_password.html')


def reset_password_confirm_view(request, token):
    tok = UserVerificationToken.objects.select_related('user').filter(
        token=token,
        token_type=UserVerificationToken.TokenType.PASSWORD_RESET,
        is_used=False,
        expires_at__gte=timezone.now(),
    ).first()
    if not tok:
        messages.error(request, "Password reset link is invalid or has expired.")
        return redirect('forgot_password')

    if request.method == 'POST':
        pw1 = request.POST.get('password', '')
        pw2 = request.POST.get('confirm_password', '')
        if len(pw1) < 6 or pw1 != pw2:
            messages.error(request, "Passwords must match and be at least 6 characters long.")
        else:
            tok.user.set_password(pw1)
            tok.user.save(update_fields=['password'])
            tok.is_used = True
            tok.save(update_fields=['is_used'])
            log_audit_action(tok.user, 'PASSWORD_RESET', 'User', tok.user.id, 'Password reset completed', request)
            messages.success(request, "Password updated successfully. Please sign in.")
            return redirect('login')
    return render(request, 'public/reset_password.html', {'token': token})


def verify_2fa_view(request):
    pending_uid = request.session.get('pending_2fa_user_id')
    if not pending_uid:
        return redirect('login')
    user = get_object_or_404(User, id=pending_uid)
    if request.method == 'POST':
        code = (request.POST.get('otp_code') or '').strip()
        tok = UserVerificationToken.objects.filter(
            user=user,
            token_type=UserVerificationToken.TokenType.TWO_FACTOR_OTP,
            otp_code=code,
            is_used=False,
            expires_at__gte=timezone.now(),
        ).first()
        if tok:
            tok.is_used = True
            tok.save(update_fields=['is_used'])
            request.session.pop('pending_2fa_user_id', None)
            login(request, user)
            record_user_login(user, request, status='SUCCESS')
            log_audit_action(user, 'LOGIN_2FA', 'User', user.id, 'Completed 2FA OTP login', request)
            return redirect(user.get_dashboard_url())
        messages.error(request, "Invalid or expired verification code.")
    return render(request, 'public/verify_2fa.html', {'pending_user': user})
