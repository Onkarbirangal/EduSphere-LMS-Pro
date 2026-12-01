from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from django.db.models import Sum, Count, Avg, Q
from decimal import Decimal

from apps.accounts.services import superadmin_required, librarian_required, log_audit_action
from apps.accounts.models import User, UserProfile, StudentProfile, TeacherProfile
from apps.courses.models import Course, CourseCategory, CourseSection, Lesson
from apps.batches.models import Batch, BatchStudent
from apps.institutes.models import Institute, Branch, Classroom, AcademicYear
from apps.enrollments.models import Enrollment
from apps.live_classes.models import LiveClass, LectureRecording
from apps.examinations.models import Examination, Question, ExamAttempt
from apps.attendance.models import AttendanceRecord
from apps.library.models import Book, LibraryIssue, BookOrder
from apps.payments.models import PaymentOrder, Invoice, FeeInstallment, Refund
from apps.certificates.models import Certificate
from apps.analytics.services import AnalyticsService

@login_required
@superadmin_required
def admin_dashboard_view(request):
    stats = AnalyticsService.get_superadmin_dashboard_stats()
    recent_enrollments = Enrollment.objects.select_related('user', 'course').order_by('-enrollment_date')[:5]
    recent_payments = PaymentOrder.objects.select_related('user').order_by('-created_at')[:5]
    upcoming_classes = LiveClass.objects.select_related('course', 'instructor').filter(
        scheduled_at__gte=timezone.now()
    ).order_by('scheduled_at')[:4]

    context = {
        'active_menu': 'admin_dashboard',
        'stats': stats,
        'recent_enrollments': recent_enrollments,
        'recent_payments': recent_payments,
        'upcoming_classes': upcoming_classes,
    }
    return render(request, 'admin/dashboard.html', context)


@login_required
@superadmin_required
def admin_users_view(request):
    role_filter = request.GET.get('role', '')
    query = request.GET.get('q', '')

    users = User.objects.all().order_by('-date_joined')
    if role_filter:
        users = users.filter(role=role_filter)
    if query:
        users = users.filter(Q(username__icontains=query) | Q(first_name__icontains=query) | Q(email__icontains=query))

    if request.method == 'POST' and 'toggle_status' in request.POST:
        user_id = request.POST.get('user_id')
        target_user = get_object_or_404(User, id=user_id)
        target_user.is_active = not target_user.is_active
        target_user.save()
        log_audit_action(request.user, 'TOGGLE_USER_STATUS', 'User', target_user.id, f"Set active={target_user.is_active}", request)
        messages.success(request, f"User {target_user.username} status updated.")
        return redirect('admin_users')

    context = {
        'active_menu': 'user_management',
        'users': users,
        'roles': User.Roles.choices,
        'selected_role': role_filter,
        'query': query,
    }
    return render(request, 'admin/users.html', context)


@login_required
@superadmin_required
def admin_courses_view(request):
    courses = Course.objects.all().select_related('category', 'instructor')
    categories = CourseCategory.objects.all()

    if request.method == 'POST':
        action = request.POST.get('action')
        course_id = request.POST.get('course_id')
        course = get_object_or_404(Course, id=course_id)

        if action == 'toggle_featured':
            course.is_featured = not course.is_featured
            course.save()
            messages.success(request, f"Course '{course.title}' featured status updated.")
        elif action == 'toggle_published':
            course.is_published = not course.is_published
            course.save()
            messages.success(request, f"Course '{course.title}' published status updated.")
        elif action == 'approve':
            course.is_approved = True
            course.save()
            messages.success(request, f"Course '{course.title}' approved successfully.")
        return redirect('admin_courses')

    context = {
        'active_menu': 'course_management',
        'courses': courses,
        'categories': categories,
    }
    return render(request, 'admin/courses.html', context)


@login_required
@superadmin_required
def admin_institutes_view(request):
    institutes = Institute.objects.all().prefetch_related('branches__classrooms')
    branches = Branch.objects.all().select_related('institute', 'branch_admin')
    classrooms = Classroom.objects.all().select_related('branch')

    context = {
        'active_menu': 'institutes_management',
        'institutes': institutes,
        'branches': branches,
        'classrooms': classrooms,
    }
    return render(request, 'admin/institutes.html', context)


@login_required
@superadmin_required
def admin_batches_view(request):
    batches = Batch.objects.all().select_related('course', 'branch', 'classroom').prefetch_related('students', 'teachers')
    courses = Course.objects.filter(is_published=True)
    branches = Branch.objects.all()

    context = {
        'active_menu': 'batch_management',
        'batches': batches,
        'courses': courses,
        'branches': branches,
    }
    return render(request, 'admin/batches.html', context)


@login_required
@superadmin_required
def admin_live_classes_view(request):
    live_classes = LiveClass.objects.all().select_related('course', 'instructor', 'batch').order_by('-scheduled_at')
    recordings = LectureRecording.objects.all().select_related('course')

    context = {
        'active_menu': 'live_classes',
        'live_classes': live_classes,
        'recordings': recordings,
    }
    return render(request, 'admin/live_classes.html', context)


@login_required
@superadmin_required
def admin_examinations_view(request):
    examinations = Examination.objects.all().select_related('course', 'created_by')
    attempts = ExamAttempt.objects.all().select_related('examination', 'student').order_by('-started_at')[:10]

    context = {
        'active_menu': 'examinations',
        'examinations': examinations,
        'attempts': attempts,
    }
    return render(request, 'admin/examinations.html', context)


@login_required
@superadmin_required
def admin_attendance_view(request):
    records = AttendanceRecord.objects.all().select_related('user', 'batch', 'course', 'branch')[:25]
    total_records = AttendanceRecord.objects.count()
    present_count = AttendanceRecord.objects.filter(status=AttendanceRecord.Status.PRESENT).count()
    attendance_rate = round((present_count / total_records * 100), 1) if total_records > 0 else 0

    context = {
        'active_menu': 'attendance',
        'records': records,
        'total_records': total_records,
        'attendance_rate': attendance_rate,
    }
    return render(request, 'admin/attendance.html', context)


@login_required
@librarian_required
def admin_library_view(request):
    books = Book.objects.all().select_related('category')
    issues = LibraryIssue.objects.all().select_related('book', 'user').order_by('-issue_date')[:10]
    orders = BookOrder.objects.all().select_related('user').order_by('-created_at')[:10]

    context = {
        'active_menu': 'library',
        'books': books,
        'issues': issues,
        'orders': orders,
    }
    return render(request, 'admin/library.html', context)


@login_required
@superadmin_required
def admin_payments_view(request):
    payments = PaymentOrder.objects.all().select_related('user', 'course').order_by('-created_at')
    invoices = Invoice.objects.all().select_related('user', 'payment').order_by('-issued_date')[:15]
    fee_installments = FeeInstallment.objects.all().select_related('student', 'fee_structure')[:15]
    refunds = Refund.objects.all().select_related('payment')

    total_revenue = PaymentOrder.objects.filter(status=PaymentOrder.Status.SUCCESS).aggregate(s=Sum('amount'))['s'] or 0

    context = {
        'active_menu': 'payments',
        'payments': payments,
        'invoices': invoices,
        'fee_installments': fee_installments,
        'refunds': refunds,
        'total_revenue': total_revenue,
    }
    return render(request, 'admin/payments.html', context)


@login_required
@superadmin_required
def admin_certificates_view(request):
    certificates = Certificate.objects.all().select_related('student', 'course', 'issued_by').order_by('-issue_date')

    context = {
        'active_menu': 'certificates',
        'certificates': certificates,
    }
    return render(request, 'admin/certificates.html', context)


@login_required
@superadmin_required
def admin_analytics_view(request):
    stats = AnalyticsService.get_superadmin_dashboard_stats()

    # Monthly revenue points for Chart.js
    monthly_labels = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    monthly_data = [45000, 52000, 68000, 74000, 89000, 95000, 112000, 128000, 140000, 155000, 168000, 185000]

    # Category breakdown
    category_counts = Course.objects.values('category__name').annotate(c=Count('id'))

    context = {
        'active_menu': 'analytics',
        'stats': stats,
        'monthly_labels': monthly_labels,
        'monthly_data': monthly_data,
        'category_counts': category_counts,
    }
    return render(request, 'admin/analytics.html', context)


@login_required
@superadmin_required
def export_students_excel(request):
    buffer = AnalyticsService.export_students_to_excel()
    response = HttpResponse(buffer.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = 'attachment; filename="edusphere_students_directory.xlsx"'
    return response


@login_required
@superadmin_required
def export_revenue_excel(request):
    buffer = AnalyticsService.export_revenue_to_excel()
    response = HttpResponse(buffer.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = 'attachment; filename="edusphere_revenue_ledger.xlsx"'
    return response
