from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.db.models import Q

from apps.accounts.services import student_required
from apps.courses.models import Course
from apps.batches.models import Batch, BatchStudent
from apps.examinations.models import Examination
from apps.assignments.models import Assignment
from apps.payments.models import FeeInstallment
from apps.scheduling.models import ClassSession, Task

@login_required
def student_schedule_view(request):
    """
    Personalized Student Timetable & Study Goals Planner.
    """
    user = request.user
    today = timezone.now().date()
    now = timezone.now()

    enrolled_courses = Course.objects.filter(enrollments__user=user)
    enrolled_batches = Batch.objects.filter(students__student=user)

    # Class sessions for student's batches
    my_sessions = ClassSession.objects.filter(
        batch__in=enrolled_batches
    ).select_related('course', 'batch', 'teacher', 'classroom').order_by('session_date', 'start_time')

    today_classes = my_sessions.filter(session_date=today)
    upcoming_classes = my_sessions.filter(session_date__gt=today)

    # Upcoming examinations
    upcoming_exams = Examination.objects.filter(
        course__in=enrolled_courses,
        is_published=True,
        start_time__gte=now
    ).order_by('start_time')[:4]

    # Assignment deadlines
    upcoming_assignments = Assignment.objects.filter(
        course__in=enrolled_courses,
        is_published=True,
        due_date__gte=now
    ).exclude(submissions__student=user).order_by('due_date')[:4]

    # Tuition Fee Deadlines
    pending_fee_installments = FeeInstallment.objects.filter(
        student=user,
        status__in=[FeeInstallment.Status.PENDING, FeeInstallment.Status.OVERDUE]
    ).order_by('due_date')[:3]

    # Personal Study Tasks
    study_tasks = Task.objects.filter(assigned_to=user).order_by('due_date')

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'add_study_task':
            title = request.POST.get('title')
            due_date = request.POST.get('due_date')
            priority = request.POST.get('priority', 'MEDIUM')
            course_id = request.POST.get('course_id')

            course = Course.objects.filter(id=course_id).first() if course_id else None

            Task.objects.create(
                title=title,
                category=Task.Category.PERSONAL_STUDY,
                priority=priority,
                due_date=due_date,
                assigned_to=user,
                created_by=user,
                course=course,
                status=Task.Status.NOT_STARTED
            )
            messages.success(request, f"Personal study goal '{title}' added to your timetable!")
            return redirect('student_schedule')

        elif action == 'toggle_task_status':
            task_id = request.POST.get('task_id')
            task = get_object_or_404(Task, id=task_id, assigned_to=user)
            if task.status == Task.Status.COMPLETED:
                task.status = Task.Status.IN_PROGRESS
                task.progress_percentage = 50
            else:
                task.status = Task.Status.COMPLETED
                task.progress_percentage = 100
                task.completed_at = timezone.now()
            task.save()
            return redirect('student_schedule')

    context = {
        'active_menu': 'student_schedule',
        'today': today,
        'today_classes': today_classes,
        'upcoming_classes': upcoming_classes,
        'upcoming_exams': upcoming_exams,
        'upcoming_assignments': upcoming_assignments,
        'pending_fee_installments': pending_fee_installments,
        'study_tasks': study_tasks,
        'enrolled_courses': enrolled_courses,
    }
    return render(request, 'scheduling/student_schedule.html', context)
