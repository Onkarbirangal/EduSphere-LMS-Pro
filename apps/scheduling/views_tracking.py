import json
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.db.models import Sum, Count, Avg, Q
from django.http import JsonResponse

from apps.accounts.services import superadmin_required, teacher_required, student_required
from apps.accounts.models import User
from apps.courses.models import Course
from apps.batches.models import Batch, BatchStudent
from apps.institutes.models import Branch, Classroom, AcademicYear
from apps.enrollments.models import Enrollment
from apps.examinations.models import Examination, ExamAttempt
from apps.assignments.models import Assignment, AssignmentSubmission
from apps.attendance.models import AttendanceRecord
from apps.payments.models import FeeInstallment, PaymentOrder
from apps.scheduling.models import (
    ClassSession, ClassReschedule, ScheduleConflict, Task,
    LeaveRequest, CalendarEvent, ActivityLog
)
from apps.scheduling.services import SchedulingEngine, SchedulingConflictDetector, AuditTrackingService

@login_required
@superadmin_required
def admin_tracking_dashboard_view(request):
    """
    Centralized Tracking Dashboard with deep filters and operational monitoring.
    """
    today = timezone.now().date()
    now = timezone.now()

    # Filters
    period = request.GET.get('period', 'all')
    branch_id = request.GET.get('branch_id', '')
    course_id = request.GET.get('course_id', '')
    teacher_id = request.GET.get('teacher_id', '')
    batch_id = request.GET.get('batch_id', '')
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')

    sessions_qs = ClassSession.objects.all().select_related('course', 'batch', 'teacher', 'classroom', 'branch')

    # Date filter
    if period == 'today':
        sessions_qs = sessions_qs.filter(session_date=today)
    elif period == 'week':
        sessions_qs = sessions_qs.filter(session_date__gte=today - timezone.timedelta(days=7), session_date__lte=today + timezone.timedelta(days=7))
    elif period == 'month':
        sessions_qs = sessions_qs.filter(session_date__gte=today - timezone.timedelta(days=30), session_date__lte=today + timezone.timedelta(days=30))
    elif date_from and date_to:
        sessions_qs = sessions_qs.filter(session_date__gte=date_from, session_date__lte=date_to)

    if branch_id:
        sessions_qs = sessions_qs.filter(branch_id=branch_id)
    if course_id:
        sessions_qs = sessions_qs.filter(course_id=course_id)
    if teacher_id:
        sessions_qs = sessions_qs.filter(teacher_id=teacher_id)
    if batch_id:
        sessions_qs = sessions_qs.filter(batch_id=batch_id)

    # Metrics
    total_classes = sessions_qs.count()
    today_classes = sessions_qs.filter(session_date=today).count()
    completed_classes = sessions_qs.filter(status=ClassSession.Status.COMPLETED).count()
    cancelled_classes = sessions_qs.filter(status=ClassSession.Status.CANCELLED).count()
    rescheduled_classes = sessions_qs.filter(status=ClassSession.Status.RESCHEDULED).count()
    upcoming_classes = sessions_qs.filter(session_date__gte=today, status=ClassSession.Status.SCHEDULED).count()

    active_teachers = User.objects.filter(role__in=[User.Roles.TEACHER, User.Roles.ASSISTANT_TEACHER], is_active=True).count()
    active_students = User.objects.filter(role=User.Roles.STUDENT, is_active=True).count()

    pending_assignments = Assignment.objects.filter(is_published=True, due_date__gte=now).count()
    upcoming_exams = Examination.objects.filter(is_published=True, start_time__gte=now).count()

    # Attendance %
    att_total = AttendanceRecord.objects.count()
    att_present = AttendanceRecord.objects.filter(status=AttendanceRecord.Status.PRESENT).count()
    attendance_rate = round((att_present / att_total * 100), 1) if att_total > 0 else 91.5

    # Course completion
    avg_completion = Enrollment.objects.filter(status='ACTIVE').aggregate(avg=Avg('completion_percentage'))['avg'] or 58.0

    # Tasks
    pending_tasks = Task.objects.filter(status__in=[Task.Status.NOT_STARTED, Task.Status.IN_PROGRESS]).count()
    overdue_tasks = Task.objects.filter(status=Task.Status.OVERDUE).count()

    # Pending fees
    pending_fees = FeeInstallment.objects.filter(status__in=[FeeInstallment.Status.PENDING, FeeInstallment.Status.OVERDUE]).aggregate(s=Sum('amount_due'))['s'] or Decimal('0.00')

    # Unresolved Conflicts & Pending Reschedules
    unresolved_conflicts = ScheduleConflict.objects.filter(is_resolved=False).select_related('session_a', 'session_b', 'teacher', 'classroom')[:5]
    pending_reschedules = ClassReschedule.objects.filter(status=ClassReschedule.Status.PENDING).select_related('class_session', 'requested_by')[:5]

    # Dropdown Filter choices
    branches = Branch.objects.all()
    courses = Course.objects.all()
    teachers = User.objects.filter(role__in=[User.Roles.TEACHER, User.Roles.ASSISTANT_TEACHER])
    batches = Batch.objects.all()

    context = {
        'active_menu': 'admin_tracking',
        'total_classes': total_classes,
        'today_classes': today_classes,
        'upcoming_classes': upcoming_classes,
        'completed_classes': completed_classes,
        'cancelled_classes': cancelled_classes,
        'rescheduled_classes': rescheduled_classes,
        'active_teachers': active_teachers,
        'active_students': active_students,
        'pending_assignments': pending_assignments,
        'upcoming_exams': upcoming_exams,
        'attendance_rate': attendance_rate,
        'avg_completion': round(float(avg_completion), 1),
        'pending_tasks': pending_tasks,
        'overdue_tasks': overdue_tasks,
        'pending_fees': pending_fees,
        'unresolved_conflicts': unresolved_conflicts,
        'pending_reschedules': pending_reschedules,
        'branches': branches,
        'courses': courses,
        'teachers': teachers,
        'batches': batches,
        'selected_period': period,
        'selected_branch': branch_id,
        'selected_course': course_id,
        'selected_teacher': teacher_id,
        'selected_batch': batch_id,
    }
    return render(request, 'scheduling/admin_tracking.html', context)


@login_required
@superadmin_required
def admin_class_sessions_view(request):
    """
    Class session scheduling with conflict prevention, substitute assignment, and cancellation.
    """
    sessions = ClassSession.objects.all().select_related('course', 'batch', 'teacher', 'substitute_teacher', 'classroom', 'branch')
    courses = Course.objects.filter(is_published=True)
    batches = Batch.objects.filter(is_active=True)
    teachers = User.objects.filter(role__in=[User.Roles.TEACHER, User.Roles.ASSISTANT_TEACHER], is_active=True)
    classrooms = Classroom.objects.filter(is_active=True)
    branches = Branch.objects.filter(is_active=True)

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'schedule_session':
            title = request.POST.get('title')
            course_id = request.POST.get('course_id')
            batch_id = request.POST.get('batch_id')
            teacher_id = request.POST.get('teacher_id')
            classroom_id = request.POST.get('classroom_id')
            branch_id = request.POST.get('branch_id')
            mode = request.POST.get('mode', 'ONLINE')
            session_date = request.POST.get('session_date')
            start_time = request.POST.get('start_time')
            end_time = request.POST.get('end_time')

            course = get_object_or_404(Course, id=course_id)
            batch = get_object_or_404(Batch, id=batch_id)
            teacher = get_object_or_404(User, id=teacher_id)
            classroom = Classroom.objects.filter(id=classroom_id).first() if classroom_id else None
            branch = Branch.objects.filter(id=branch_id).first() if branch_id else None

            s_date = timezone.datetime.strptime(session_date, "%Y-%m-%d").date()
            s_time = timezone.datetime.strptime(start_time, "%H:%M").time()
            e_time = timezone.datetime.strptime(end_time, "%H:%M").time()

            success, conflicts, new_session = SchedulingEngine.schedule_session(
                title=title,
                course=course,
                batch=batch,
                teacher=teacher,
                session_date=s_date,
                start_time=s_time,
                end_time=e_time,
                mode=mode,
                classroom=classroom,
                branch=branch,
                created_by=request.user
            )

            if success:
                messages.success(request, f"Class Session '{title}' scheduled successfully without conflicts!")
            else:
                desc = conflicts[0]['description'] if conflicts else "Unknown schedule conflict"
                messages.error(request, f"Cannot Schedule Due to Conflict: {desc}")

            return redirect('admin_class_sessions')

        elif action == 'reschedule':
            session_id = request.POST.get('session_id')
            new_date = request.POST.get('new_date')
            new_start = request.POST.get('new_start_time')
            new_end = request.POST.get('new_end_time')
            new_classroom_id = request.POST.get('new_classroom_id')
            reason = request.POST.get('reason', 'Administrative rescheduling')

            session = get_object_or_404(ClassSession, id=session_id)
            new_classroom = Classroom.objects.filter(id=new_classroom_id).first() if new_classroom_id else None
            d_val = timezone.datetime.strptime(new_date, "%Y-%m-%d").date()
            st_val = timezone.datetime.strptime(new_start, "%H:%M").time()
            et_val = timezone.datetime.strptime(new_end, "%H:%M").time()

            ok, conflicts = SchedulingEngine.reschedule_session(
                class_session=session,
                new_date=d_val,
                new_start_time=st_val,
                new_end_time=et_val,
                new_classroom=new_classroom,
                requested_by=request.user,
                reason=reason
            )
            if ok:
                messages.success(request, f"Session '{session.title}' rescheduled to {new_date}.")
            else:
                messages.error(request, f"Reschedule failed: {conflicts[0]['description']}")
            return redirect('admin_class_sessions')

        elif action == 'cancel_session':
            session_id = request.POST.get('session_id')
            reason = request.POST.get('reason', 'Cancelled by administration')
            session = get_object_or_404(ClassSession, id=session_id)
            session.status = ClassSession.Status.CANCELLED
            session.cancelled_reason = reason
            session.save()
            messages.info(request, f"Session '{session.title}' was marked as cancelled.")
            return redirect('admin_class_sessions')

        elif action == 'assign_substitute':
            session_id = request.POST.get('session_id')
            substitute_id = request.POST.get('substitute_teacher_id')
            session = get_object_or_404(ClassSession, id=session_id)
            substitute = get_object_or_404(User, id=substitute_id)
            session.substitute_teacher = substitute
            session.save()
            messages.success(request, f"Assigned {substitute.get_full_name() or substitute.username} as substitute teacher.")
            return redirect('admin_class_sessions')

    context = {
        'active_menu': 'class_sessions',
        'sessions': sessions,
        'courses': courses,
        'batches': batches,
        'teachers': teachers,
        'classrooms': classrooms,
        'branches': branches,
    }
    return render(request, 'scheduling/admin_sessions.html', context)


@login_required
@teacher_required
def teacher_schedule_dashboard_view(request):
    """
    Teacher's personal schedule, timetable, topic completion logging, and leave requests.
    """
    today = timezone.now().date()
    teacher = request.user

    my_sessions = ClassSession.objects.filter(
        Q(teacher=teacher) | Q(substitute_teacher=teacher)
    ).select_related('course', 'batch', 'classroom').order_by('session_date', 'start_time')

    today_sessions = my_sessions.filter(session_date=today)
    upcoming_sessions = my_sessions.filter(session_date__gt=today)

    my_tasks = Task.objects.filter(assigned_to=teacher).order_by('due_date')
    my_leaves = LeaveRequest.objects.filter(user=teacher)

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'log_completion':
            session_id = request.POST.get('session_id')
            topics = request.POST.get('topics_covered')
            notes = request.POST.get('teacher_notes')
            session = get_object_or_404(ClassSession, id=session_id, teacher=teacher)
            session.status = ClassSession.Status.COMPLETED
            session.topics_covered = topics
            session.teacher_notes = notes
            session.save()
            messages.success(request, f"Class completion and topics logged for '{session.title}'.")
            return redirect('teacher_schedule')

        elif action == 'request_leave':
            leave_type = request.POST.get('leave_type')
            start_date = request.POST.get('start_date')
            end_date = request.POST.get('end_date')
            reason = request.POST.get('reason')

            LeaveRequest.objects.create(
                user=teacher,
                leave_type=leave_type,
                start_date=start_date,
                end_date=end_date,
                reason=reason
            )
            messages.success(request, "Leave request submitted to administration.")
            return redirect('teacher_schedule')

    context = {
        'active_menu': 'teacher_schedule',
        'today': today,
        'today_sessions': today_sessions,
        'upcoming_sessions': upcoming_sessions,
        'my_sessions': my_sessions,
        'my_tasks': my_tasks,
        'my_leaves': my_leaves,
    }
    return render(request, 'scheduling/teacher_schedule.html', context)


@login_required
@superadmin_required
def admin_conflicts_view(request):
    """
    Lists all detected schedule conflicts and provides resolution controls.
    """
    conflicts = ScheduleConflict.objects.all().select_related('session_a', 'session_b', 'teacher', 'classroom', 'batch').order_by('-created_at')

    if request.method == 'POST' and 'resolve_conflict' in request.POST:
        conflict_id = request.POST.get('conflict_id')
        res_notes = request.POST.get('resolution_notes')
        conf = get_object_or_404(ScheduleConflict, id=conflict_id)
        conf.is_resolved = True
        conf.resolved_by = request.user
        conf.resolution_notes = res_notes
        conf.save()
        messages.success(request, f"Conflict #{conf.id} marked as resolved.")
        return redirect('admin_conflicts')

    context = {
        'active_menu': 'conflicts',
        'conflicts': conflicts,
    }
    return render(request, 'scheduling/admin_conflicts.html', context)
