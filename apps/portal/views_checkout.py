from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.views.decorators.csrf import csrf_exempt
from django.http import HttpResponse, JsonResponse
from django.conf import settings

from apps.courses.models import Course
from apps.enrollments.models import Enrollment
from apps.payments.models import PaymentOrder, Invoice
from apps.payments.services import RazorpayService
from apps.accounts.models import User, StudentProfile

@login_required
def checkout_course_view(request, slug):
    course = get_object_or_404(Course, slug=slug)

    # If course is free or 0 price
    if course.is_free or course.price == 0:
        enrollment, created = Enrollment.objects.get_or_create(
            user=request.user,
            course=course,
            defaults={'status': Enrollment.Status.ACTIVE}
        )
        messages.success(request, f"Free enrollment successful! You have joined '{course.title}'.")
        return redirect('student_course_player', slug=course.slug)

    # Check if already enrolled
    if Enrollment.objects.filter(user=request.user, course=course, status=Enrollment.Status.ACTIVE).exists():
        messages.info(request, "You are already enrolled in this course.")
        return redirect('student_course_player', slug=course.slug)

    effective_price = course.effective_price
    payment_order = RazorpayService.create_order(
        user=request.user,
        amount=effective_price,
        purpose=PaymentOrder.Purpose.COURSE_PURCHASE,
        course=course,
        notes={'course_title': course.title}
    )

    amount_paisa = int(effective_price * 100)

    context = {
        'course': course,
        'payment_order': payment_order,
        'effective_price': effective_price,
        'amount_paisa': amount_paisa,
        'razorpay_key_id': getattr(settings, 'RAZORPAY_KEY_ID', ''),
    }
    return render(request, 'public/checkout.html', context)


@csrf_exempt
def verify_payment_view(request):
    if request.method != 'POST':
        return redirect('home')

    order_id = request.POST.get('order_id')
    razorpay_payment_id = request.POST.get('razorpay_payment_id')
    razorpay_signature = request.POST.get('razorpay_signature')

    payment_order = get_object_or_404(PaymentOrder, order_id=order_id)
    success, msg = RazorpayService.verify_payment(
        payment_order=payment_order,
        razorpay_payment_id=razorpay_payment_id,
        razorpay_signature=razorpay_signature
    )

    if success:
        messages.success(request, f"Payment of ₹{payment_order.amount} was confirmed! Access granted.")
        if payment_order.course:
            return redirect('student_course_player', slug=payment_order.course.slug)
        return redirect('student_payments')
    else:
        messages.error(request, f"Payment verification failed: {msg}")
        return redirect('home')


@login_required
def download_invoice_view(request, invoice_number):
    invoice = get_object_or_404(Invoice.objects.select_related('payment', 'user'), invoice_number=invoice_number)
    
    # Permission check: superadmin or the owner user
    if not (request.user.is_superadmin or request.user == invoice.user):
        messages.error(request, "Access denied.")
        return redirect('home')

    context = {
        'invoice': invoice,
    }
    return render(request, 'public/invoice_detail.html', context)


@login_required
def parent_dashboard_view(request):
    from django.db.models import Q, Avg
    from apps.accounts.models import ParentStudentRelationship
    from apps.attendance.models import AttendanceRecord
    from apps.examinations.models import ExamAttempt
    from apps.assignments.models import AssignmentSubmission
    from apps.payments.models import FeeInstallment
    from apps.live_classes.models import LiveClass

    child_students = User.objects.filter(
        Q(student_profile__parent_user=request.user) |
        Q(student_parent_links__parent=request.user, student_parent_links__is_verified=True)
    ).distinct().select_related('student_profile')

    selected_id = request.GET.get('student_id')
    selected_student = child_students.filter(id=selected_id).first() if selected_id else child_students.first()

    child_metrics = {}
    if selected_student:
        total_att = AttendanceRecord.objects.filter(user=selected_student).count()
        pres_att = AttendanceRecord.objects.filter(user=selected_student, status=AttendanceRecord.Status.PRESENT).count()
        att_pct = round((pres_att / total_att * 100), 1) if total_att else 100.0
        enrollments = Enrollment.objects.filter(user=selected_student).select_related('course')
        exam_attempts = ExamAttempt.objects.filter(student=selected_student).select_related('examination').order_by('-started_at')[:5]
        submissions = AssignmentSubmission.objects.filter(student=selected_student).select_related('assignment')[:5]
        fees = FeeInstallment.objects.filter(student=selected_student).order_by('due_date')[:5]
        upcoming_classes = LiveClass.objects.filter(course__in=[e.course for e in enrollments]).order_by('scheduled_at')[:4]

        child_metrics = {
            'attendance_pct': att_pct,
            'enrollments': enrollments,
            'exam_attempts': exam_attempts,
            'submissions': submissions,
            'fees': fees,
            'upcoming_classes': upcoming_classes,
            'avg_score': round(float(exam_attempts.aggregate(a=Avg('percentage'))['a'] or 0), 1),
        }

    context = {
        'active_menu': 'parent_dashboard',
        'child_students': child_students,
        'selected_student': selected_student,
        'child_metrics': child_metrics,
    }
    return render(request, 'parent/dashboard.html', context)
