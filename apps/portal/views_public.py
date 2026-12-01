from django.shortcuts import render, redirect
from django.contrib import messages
from django.db import connection
from django.db.models import Count
from django.http import JsonResponse, HttpResponse
from django.utils.html import escape

from apps.accounts.models import User, TeacherProfile
from apps.courses.models import Course, LearningPath, CourseBundle, CourseReview
from apps.institutes.models import Institute, Branch
from apps.placement.models import PlacementCompany, JobListing
from apps.communication.models import Notification
from apps.campus_ops.models import BlogPost, DemoRequest, InstituteOnboardingRequest


def about_view(request):
    stats = {
        'students_count': User.objects.filter(role=User.Roles.STUDENT).count(),
        'faculty_count': User.objects.filter(role__in=[User.Roles.TEACHER, User.Roles.ASSISTANT_TEACHER]).count(),
        'courses_count': Course.objects.filter(is_published=True).count(),
        'institutes_count': Institute.objects.filter(is_active=True).count(),
    }
    return render(request, 'public/about.html', {'stats': stats})


def programs_view(request):
    learning_paths = LearningPath.objects.prefetch_related('courses').filter(is_published=True)
    bundles = CourseBundle.objects.prefetch_related('courses').filter(is_published=True)
    featured_courses = Course.objects.filter(is_published=True).select_related('category', 'instructor')[:9]
    return render(request, 'public/programs.html', {
        'learning_paths': learning_paths,
        'bundles': bundles,
        'featured_courses': featured_courses,
    })


def institutes_directory_view(request):
    institutes = Institute.objects.filter(is_active=True).prefetch_related('branches', 'config')
    return render(request, 'public/institutes.html', {'institutes': institutes})


def faculty_directory_view(request):
    faculty_members = User.objects.filter(
        role__in=[User.Roles.TEACHER, User.Roles.ASSISTANT_TEACHER], is_active=True
    ).select_related('teacher_profile', 'institute').annotate(course_count=Count('courses_taught'))
    return render(request, 'public/faculty.html', {'faculty_members': faculty_members})


def pricing_view(request):
    plans = [
        {'code': 'FREE', 'name': 'Starter Sandbox', 'price': '₹0', 'cycle': '/month', 'users': '50 Users', 'courses': '5 Courses', 'storage': '1 GB Storage', 'highlights': ['Core LMS & Attendance', 'Online Exams', 'Razorpay Ready']},
        {'code': 'STARTER', 'name': 'Coaching Institute', 'price': '₹2,499', 'cycle': '/month', 'users': '250 Users', 'courses': '25 Courses', 'storage': '5 GB Storage', 'highlights': ['LiveKit Classrooms', 'Parent Portal & PTMs', 'QR Certificates & ID Cards']},
        {'code': 'PROFESSIONAL', 'name': 'College & Academy Pro', 'price': '₹4,999', 'cycle': '/month', 'users': '1,000 Users', 'courses': '100 Courses', 'storage': '20 GB Storage', 'highlights': ['Native HLS VOD Studio', 'AI Smart Learning Hub', 'Full Campus ERP & HR']},
        {'code': 'ENTERPRISE', 'name': 'University Multi-Branch', 'price': '₹14,999', 'cycle': '/month', 'users': '10,000+ Users', 'courses': '1,000 Courses', 'storage': '100 GB+ S3 Vault', 'highlights': ['Custom Domain & Branding', 'Dedicated LiveKit Egress', 'SLA & Priority Support']},
    ]
    return render(request, 'public/pricing.html', {'plans': plans})


def blog_view(request):
    posts = BlogPost.objects.filter(is_published=True).select_related('author')[:15]
    testimonials = CourseReview.objects.filter(is_approved=True).select_related('user', 'course').order_by('-rating')[:6]
    placement_companies = PlacementCompany.objects.filter(is_verified_partner=True)[:8]
    open_jobs_count = JobListing.objects.filter(is_open=True).count()
    return render(request, 'public/blog.html', {
        'posts': posts,
        'testimonials': testimonials,
        'placement_companies': placement_companies,
        'open_jobs_count': open_jobs_count,
    })


def contact_demo_view(request):
    if request.method == 'POST':
        full_name = (request.POST.get('full_name') or '').strip()
        email = (request.POST.get('email') or '').strip()
        phone = (request.POST.get('phone') or '').strip()
        org = (request.POST.get('organization_name') or 'Independent Educator').strip()
        if not full_name or not email or not phone:
            messages.warning(request, "Name, email, and phone number are required.")
        else:
            DemoRequest.objects.create(
                full_name=full_name,
                email=email,
                phone=phone,
                organization_name=org,
                student_volume=request.POST.get('student_volume', '100-500 Students'),
                request_type=request.POST.get('request_type', 'DEMO'),
                message=(request.POST.get('message') or '').strip(),
            )
            messages.success(request, "Thank you! Your inquiry / demo request has been logged cleanly.")
            return redirect('contact_demo')
    return render(request, 'public/contact.html')


def register_institute_view(request):
    if request.method == 'POST':
        inst_name = (request.POST.get('institute_name') or '').strip()
        inst_code = (request.POST.get('institute_code') or '').strip().upper()
        admin_name = (request.POST.get('admin_name') or '').strip()
        admin_email = (request.POST.get('admin_email') or '').strip()
        admin_phone = (request.POST.get('admin_phone') or '').strip()
        if not inst_name or not inst_code or not admin_email:
            messages.warning(request, "Institute name, code, and admin email are required.")
        else:
            req_obj = InstituteOnboardingRequest.objects.create(
                institute_name=inst_name,
                institute_code=inst_code,
                admin_name=admin_name or 'Institute Admin',
                admin_email=admin_email,
                admin_phone=admin_phone or '0000000000',
                city=request.POST.get('city', 'Pune'),
                desired_plan=request.POST.get('desired_plan', 'PROFESSIONAL'),
                affiliation_details=request.POST.get('affiliation_details', ''),
            )
            for admin_user in User.objects.filter(role__in=[User.Roles.SUPER_ADMIN, User.Roles.SAAS_ADMIN]):
                Notification.objects.create(
                    user=admin_user,
                    title="New Institute Onboarding Request",
                    message=f"{inst_name} ({inst_code}) applied for {req_obj.desired_plan}.",
                    link_url="/control-center/"
                )
            messages.success(request, f"Onboarding application for '{inst_name}' submitted for verification.")
            return redirect('register_institute')
    return render(request, 'public/register_institute.html')


def legal_privacy_view(request):
    return render(request, 'public/legal.html', {
        'doc_title': 'Privacy Policy & Data Protection',
        'doc_type': 'privacy',
    })


def legal_terms_view(request):
    return render(request, 'public/legal.html', {
        'doc_title': 'Terms of Service & Acceptable Use',
        'doc_type': 'terms',
    })


def health_check_view(request):
    """Public health check endpoint for load balancers and uptime monitors."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return JsonResponse({'status': 'ok', 'database': 'connected'})
    except Exception as exc:
        return JsonResponse({'status': 'error', 'database': str(exc)}, status=503)


def robots_txt_view(request):
    base = request.build_absolute_uri('/').rstrip('/')
    content = "\n".join([
        "User-agent: *",
        "Allow: /",
        "Disallow: /django-admin/",
        "Disallow: /api/",
        "Disallow: /streaming/media/",
        "Disallow: /streaming/download/",
        f"Sitemap: {base}/sitemap.xml",
    ])
    return HttpResponse(content, content_type="text/plain; charset=utf-8")


def sitemap_xml_view(request):
    base = request.build_absolute_uri('/').rstrip('/')
    static_paths = ['/', '/about/', '/programs/', '/courses/', '/institutes/', '/faculty/', '/pricing/', '/blog/', '/contact/', '/offline-centers/', '/legal/privacy/', '/legal/terms/']
    urls = [f"<url><loc>{escape(base + p)}</loc></url>" for p in static_paths]
    for c in Course.objects.filter(is_published=True).only('slug')[:200]:
        urls.append(f"<url><loc>{escape(base)}/courses/{escape(c.slug)}/</loc></url>")
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(urls) + "\n</urlset>"
    return HttpResponse(xml, content_type="application/xml; charset=utf-8")
