from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, authenticate, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q, Count
from django.http import Http404

from apps.accounts.models import User, UserProfile, StudentProfile
from apps.courses.models import Course, CourseCategory, CourseReview
from apps.library.models import Book, BookCategory
from apps.institutes.models import Institute, Branch
from apps.certificates.models import Certificate
from apps.accounts.services import log_audit_action

def home_view(request):
    featured_courses = Course.objects.filter(is_published=True, is_featured=True)[:6]
    recent_courses = Course.objects.filter(is_published=True)[:8]
    categories = CourseCategory.objects.filter(is_active=True)[:8]
    featured_books = Book.objects.filter(is_for_sale=True, is_featured=True)[:4]
    institutes = Institute.objects.filter(is_active=True)[:3]
    branches = Branch.objects.filter(is_active=True)[:4]

    context = {
        'featured_courses': featured_courses,
        'recent_courses': recent_courses,
        'categories': categories,
        'featured_books': featured_books,
        'institutes': institutes,
        'branches': branches,
        'students_count': User.objects.filter(role='STUDENT', is_active=True).count(),
        'courses_count': Course.objects.filter(is_published=True).count(),
        'institutes_count': Institute.objects.filter(is_active=True).count(),
        'certificates_count': Certificate.objects.count(),
    }
    return render(request, 'public/home.html', context)


def course_catalog_view(request):
    query = request.GET.get('q', '').strip()
    category_slug = request.GET.get('category', '').strip()
    mode = request.GET.get('mode', '').strip()
    level = request.GET.get('level', '').strip()
    price_filter = request.GET.get('price', '').strip()

    courses = Course.objects.filter(is_published=True).select_related('category', 'instructor')

    if query:
        courses = courses.filter(
            Q(title__icontains=query) |
            Q(short_description__icontains=query) |
            Q(description__icontains=query)
        )
    if category_slug:
        courses = courses.filter(category__slug=category_slug)
    if mode:
        courses = courses.filter(delivery_mode=mode)
    if level:
        courses = courses.filter(level=level)
    if price_filter == 'free':
        courses = courses.filter(Q(is_free=True) | Q(price=0))
    elif price_filter == 'paid':
        courses = courses.filter(is_free=False, price__gt=0)

    categories = CourseCategory.objects.filter(is_active=True)

    context = {
        'courses': courses,
        'categories': categories,
        'selected_category': category_slug,
        'selected_mode': mode,
        'selected_level': level,
        'selected_price': price_filter,
        'search_query': query,
    }
    return render(request, 'public/course_catalog.html', context)


def course_detail_view(request, slug):
    course = get_object_or_404(Course.objects.select_related('category', 'instructor', 'institute'), slug=slug)
    sections = course.sections.prefetch_related('lessons').all()
    reviews = course.reviews.filter(is_approved=True).select_related('user')
    is_enrolled = False

    if request.user.is_authenticated:
        is_enrolled = course.enrollments.filter(user=request.user, status='ACTIVE').exists()

    context = {
        'course': course,
        'sections': sections,
        'reviews': reviews,
        'is_enrolled': is_enrolled,
    }
    return render(request, 'public/course_detail.html', context)


def book_store_view(request):
    category_slug = request.GET.get('category', '').strip()
    query = request.GET.get('q', '').strip()

    books = Book.objects.all().select_related('category')
    if query:
        books = books.filter(Q(title__icontains=query) | Q(author__icontains=query) | Q(subject__icontains=query))
    if category_slug:
        books = books.filter(category__slug=category_slug)

    categories = BookCategory.objects.all()

    context = {
        'books': books,
        'categories': categories,
        'selected_category': category_slug,
        'search_query': query,
    }
    return render(request, 'public/book_store.html', context)


def offline_centers_view(request):
    institutes = Institute.objects.filter(is_active=True).prefetch_related('branches__classrooms')
    branches = Branch.objects.filter(is_active=True).select_related('institute', 'branch_admin').prefetch_related('classrooms')

    context = {
        'institutes': institutes,
        'branches': branches,
    }
    return render(request, 'public/offline_centers.html', context)


def certificate_verification_view(request, uuid_str=None):
    certificate = None
    searched = False
    query = uuid_str or request.GET.get('cert_id', '').strip()

    if query:
        searched = True
        try:
            # Check by UUID first
            certificate = Certificate.objects.filter(verification_uuid=query).select_related('student', 'course', 'issued_by').first()
            if not certificate:
                certificate = Certificate.objects.filter(certificate_number__iexact=query).select_related('student', 'course', 'issued_by').first()
        except Exception:
            certificate = Certificate.objects.filter(certificate_number__iexact=query).select_related('student', 'course', 'issued_by').first()

    context = {
        'certificate': certificate,
        'searched': searched,
        'query': query or '',
    }
    return render(request, 'public/verify_certificate.html', context)


def login_view(request):
    if request.user.is_authenticated:
        return redirect('portal_dispatch')

    if request.method == 'POST':
        import secrets
        from django.core.cache import cache
        from django.core.mail import send_mail
        from django.conf import settings
        from django.utils import timezone
        from apps.accounts.models import UserVerificationToken
        from apps.accounts.services import get_client_ip, record_user_login

        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        client_ip = get_client_ip(request) or 'unknown'
        throttle_key = f"login_fail:{client_ip}:{username.lower()}"
        failures = cache.get(throttle_key, 0)
        if failures >= 5:
            messages.error(request, "Too many failed login attempts. Please wait 5 minutes or reset your password.")
            return render(request, 'public/login.html', status=429)

        user = authenticate(request, username=username, password=password)

        if user is not None:
            if not user.is_active or getattr(user, 'is_suspended', False):
                messages.error(request, "This account is disabled or suspended. Please contact administration.")
                return render(request, 'public/login.html')

            cache.delete(throttle_key)
            if getattr(user, 'two_factor_enabled', False):
                otp = f"{secrets.randbelow(900000) + 100000}"
                UserVerificationToken.objects.create(
                    user=user,
                    token_type=UserVerificationToken.TokenType.TWO_FACTOR_OTP,
                    token=secrets.token_urlsafe(18),
                    otp_code=otp,
                    expires_at=timezone.now() + timezone.timedelta(minutes=10),
                )
                if user.email:
                    send_mail(
                        subject="EduSphere 2FA Verification Code",
                        message=f"Your verification code is: {otp} (valid 10 minutes).",
                        from_email=settings.DEFAULT_FROM_EMAIL,
                        recipient_list=[user.email],
                        fail_silently=True,
                    )
                request.session['pending_2fa_user_id'] = user.id
                return redirect('verify_2fa')

            login(request, user)
            record_user_login(user, request, status='SUCCESS')
            log_audit_action(user, 'LOGIN', 'User', user.id, 'User logged in successfully', request)
            messages.success(request, f"Welcome back, {user.first_name or user.username}!")
            return redirect('portal_dispatch')
        else:
            cache.set(throttle_key, failures + 1, timeout=300)
            matched_u = User.objects.filter(username=username).first()
            if matched_u:
                record_user_login(matched_u, request, status='FAILED')
            messages.error(request, "Invalid username or password. Please try again.")

    return render(request, 'public/login.html')


def register_view(request):
    if request.user.is_authenticated:
        return redirect('portal_dispatch')

    if request.method == 'POST':
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip()
        phone = request.POST.get('phone', '').strip()
        role = request.POST.get('role', 'STUDENT').strip()
        password = request.POST.get('password', '').strip()
        confirm_password = request.POST.get('confirm_password', '').strip()

        if password != confirm_password:
            messages.error(request, "Passwords do not match.")
            return render(request, 'public/register.html')

        if User.objects.filter(username=username).exists():
            messages.error(request, "This username is already taken. Please choose another.")
            return render(request, 'public/register.html')

        if email and User.objects.filter(email=email).exists():
            messages.error(request, "An account with this email already exists.")
            return render(request, 'public/register.html')

        # Limit self-registration to STUDENT or TEACHER
        if role not in [User.Roles.STUDENT, User.Roles.TEACHER]:
            role = User.Roles.STUDENT

        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name,
            phone=phone,
            role=role,
            is_active=True
        )

        UserProfile.objects.create(user=user)
        if role == User.Roles.STUDENT:
            StudentProfile.objects.create(
                user=user,
                roll_number=f"STU-{user.id:04d}",
                registration_number=f"REG-2026-{user.id:04d}"
            )

        log_audit_action(user, 'REGISTER', 'User', user.id, f"User registered with role {role}", request)
        login(request, user)
        messages.success(request, "Registration successful! Welcome to EduSphere LMS Pro.")
        return redirect('portal_dispatch')

    return render(request, 'public/register.html')


def logout_view(request):
    if request.user.is_authenticated:
        log_audit_action(request.user, 'LOGOUT', 'User', request.user.id, 'User logged out', request)
        logout(request)
        messages.info(request, "You have been logged out successfully.")
    return redirect('home')


@login_required
def portal_dispatch(request):
    return redirect(request.user.get_dashboard_url())


@login_required
def profile_view(request):
    user = request.user
    profile, _ = UserProfile.objects.get_or_create(user=user)

    if request.method == 'POST':
        user.first_name = request.POST.get('first_name', user.first_name).strip()
        user.last_name = request.POST.get('last_name', user.last_name).strip()
        user.email = request.POST.get('email', user.email).strip()
        user.phone = request.POST.get('phone', user.phone).strip()
        user.bio = request.POST.get('bio', user.bio).strip()
        
        if 'avatar' in request.FILES:
            user.avatar = request.FILES['avatar']
        user.save()

        profile.address = request.POST.get('address', profile.address).strip()
        profile.city = request.POST.get('city', profile.city).strip()
        profile.state = request.POST.get('state', profile.state).strip()
        profile.postal_code = request.POST.get('postal_code', profile.postal_code).strip()
        profile.emergency_contact = request.POST.get('emergency_contact', profile.emergency_contact).strip()
        profile.language_preference = request.POST.get('language_preference', profile.language_preference)
        profile.save()

        messages.success(request, "Profile updated successfully.")
        return redirect('profile')

    context = {
        'user': user,
        'profile': profile,
    }
    return render(request, 'public/profile.html', context)
