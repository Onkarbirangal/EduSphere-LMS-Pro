import uuid
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from decimal import Decimal

from apps.accounts.services import teacher_required
from apps.courses.models import Course, CourseSection, Lesson, CourseCategory
from apps.batches.models import Batch, BatchStudent
from apps.live_classes.models import LiveClass
from apps.examinations.models import Examination, Question, ExamAttempt
from apps.assignments.models import Assignment, AssignmentSubmission
from apps.attendance.models import AttendanceRecord
from apps.materials.models import StudyMaterial, MaterialCategory

@login_required
@teacher_required
def teacher_dashboard_view(request):
    courses = Course.objects.filter(instructor=request.user)
    courses_count = courses.count()
    
    total_students = BatchStudent.objects.filter(batch__course__in=courses).count()
    upcoming_lectures = LiveClass.objects.filter(
        instructor=request.user,
        scheduled_at__gte=timezone.now()
    ).order_by('scheduled_at')[:4]

    pending_submissions = AssignmentSubmission.objects.filter(
        assignment__instructor=request.user,
        status=AssignmentSubmission.Status.SUBMITTED
    ).count()

    context = {
        'active_menu': 'teacher_dashboard',
        'courses': courses,
        'courses_count': courses_count,
        'total_students': total_students,
        'upcoming_lectures': upcoming_lectures,
        'pending_submissions': pending_submissions,
    }
    return render(request, 'teacher/dashboard.html', context)


@login_required
@teacher_required
def teacher_courses_view(request):
    courses = Course.objects.filter(instructor=request.user).prefetch_related('sections__lessons')
    categories = CourseCategory.objects.all()

    if request.method == 'POST' and 'create_course' in request.POST:
        title = request.POST.get('title')
        category_id = request.POST.get('category')
        short_desc = request.POST.get('short_description')
        desc = request.POST.get('description')
        mode = request.POST.get('delivery_mode', 'ONLINE')
        price = Decimal(request.POST.get('price', '0.00'))
        
        course = Course.objects.create(
            title=title,
            category_id=category_id,
            instructor=request.user,
            short_description=short_desc,
            description=desc,
            delivery_mode=mode,
            price=price,
            is_published=True,
            is_approved=True
        )
        messages.success(request, f"Course '{course.title}' created successfully! Now add sections and lessons.")
        return redirect('teacher_courses')

    context = {
        'active_menu': 'teacher_courses',
        'courses': courses,
        'categories': categories,
    }
    return render(request, 'teacher/courses.html', context)


@login_required
@teacher_required
def teacher_course_manage_view(request, course_id):
    course = get_object_or_404(Course, id=course_id, instructor=request.user)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add_section':
            title = request.POST.get('title')
            order = course.sections.count() + 1
            CourseSection.objects.create(course=course, title=title, order=order)
            messages.success(request, f"Section '{title}' added.")
        elif action == 'add_lesson':
            section_id = request.POST.get('section_id')
            title = request.POST.get('title')
            lesson_type = request.POST.get('lesson_type', 'VIDEO')
            video_url = request.POST.get('video_url', '')
            duration = int(request.POST.get('duration_minutes', '15'))
            is_preview = 'is_preview' in request.POST
            
            section = get_object_or_404(CourseSection, id=section_id, course=course)
            order = section.lessons.count() + 1
            
            Lesson.objects.create(
                section=section,
                title=title,
                lesson_type=lesson_type,
                video_url=video_url,
                duration_minutes=duration,
                is_preview_allowed=is_preview,
                order=order
            )
            messages.success(request, f"Lesson '{title}' added to section '{section.title}'.")
        return redirect('teacher_course_manage', course_id=course.id)

    sections = course.sections.prefetch_related('lessons').all()
    context = {
        'active_menu': 'teacher_courses',
        'course': course,
        'sections': sections,
    }
    return render(request, 'teacher/course_manage.html', context)


@login_required
@teacher_required
def teacher_live_classes_view(request):
    live_classes = LiveClass.objects.filter(instructor=request.user).order_by('-scheduled_at')
    courses = Course.objects.filter(instructor=request.user)
    batches = Batch.objects.filter(teachers__teacher=request.user)

    if request.method == 'POST' and 'schedule_class' in request.POST:
        title = request.POST.get('title')
        course_id = request.POST.get('course_id')
        batch_id = request.POST.get('batch_id')
        scheduled_at = request.POST.get('scheduled_at')
        duration = int(request.POST.get('duration_minutes', '60'))
        
        room_name = f"edusphere-{uuid.uuid4().hex[:10]}"
        LiveClass.objects.create(
            title=title,
            course_id=course_id,
            batch_id=batch_id if batch_id else None,
            instructor=request.user,
            scheduled_at=scheduled_at,
            duration_minutes=duration,
            room_name=room_name,
            status=LiveClass.Status.SCHEDULED
        )
        messages.success(request, f"Live lecture '{title}' scheduled successfully!")
        return redirect('teacher_live_classes')

    context = {
        'active_menu': 'teacher_live',
        'live_classes': live_classes,
        'courses': courses,
        'batches': batches,
    }
    return render(request, 'teacher/live_classes.html', context)


@login_required
@teacher_required
def teacher_exams_view(request):
    courses = Course.objects.filter(instructor=request.user)
    examinations = Examination.objects.filter(course__in=courses).order_by('-start_time')
    attempts = ExamAttempt.objects.filter(examination__course__in=courses).select_related('student', 'examination')[:10]

    context = {
        'active_menu': 'teacher_exams',
        'examinations': examinations,
        'attempts': attempts,
        'courses': courses,
    }
    return render(request, 'teacher/exams.html', context)


@login_required
@teacher_required
def teacher_assignments_view(request):
    assignments = Assignment.objects.filter(instructor=request.user).prefetch_related('submissions')
    submissions = AssignmentSubmission.objects.filter(assignment__instructor=request.user).select_related('student', 'assignment')

    if request.method == 'POST' and 'grade_submission' in request.POST:
        sub_id = request.POST.get('submission_id')
        marks = Decimal(request.POST.get('marks_obtained', '0.00'))
        feedback = request.POST.get('feedback', '')
        
        submission = get_object_or_404(AssignmentSubmission, id=sub_id, assignment__instructor=request.user)
        submission.marks_obtained = marks
        submission.feedback = feedback
        submission.status = AssignmentSubmission.Status.GRADED
        submission.evaluated_by = request.user
        submission.evaluated_at = timezone.now()
        submission.save()
        messages.success(request, f"Submission for {submission.student.username} graded successfully.")
        return redirect('teacher_assignments')

    context = {
        'active_menu': 'teacher_assignments',
        'assignments': assignments,
        'submissions': submissions,
    }
    return render(request, 'teacher/assignments.html', context)


@login_required
@teacher_required
def teacher_attendance_view(request):
    batches = Batch.objects.filter(teachers__teacher=request.user)
    today = timezone.now().date()
    records = AttendanceRecord.objects.filter(date=today, marked_by=request.user)

    if request.method == 'POST' and 'mark_attendance' in request.POST:
        batch_id = request.POST.get('batch_id')
        batch = get_object_or_404(Batch, id=batch_id)
        
        for student_entry in batch.students.filter(is_active=True):
            status_val = request.POST.get(f"status_{student_entry.student.id}", "PRESENT")
            AttendanceRecord.objects.update_or_create(
                user=student_entry.student,
                date=today,
                batch=batch,
                defaults={
                    'status': status_val,
                    'mode': AttendanceRecord.Mode.OFFLINE if batch.mode == Batch.Mode.OFFLINE else AttendanceRecord.Mode.ONLINE,
                    'marked_by': request.user
                }
            )
        messages.success(request, f"Attendance for batch {batch.name} recorded for {today}.")
        return redirect('teacher_attendance')

    context = {
        'active_menu': 'teacher_attendance',
        'batches': batches,
        'today': today,
        'records': records,
    }
    return render(request, 'teacher/attendance.html', context)


@login_required
@teacher_required
def teacher_materials_view(request):
    materials = StudyMaterial.objects.filter(uploaded_by=request.user)
    courses = Course.objects.filter(instructor=request.user)
    categories = MaterialCategory.objects.all()

    if request.method == 'POST' and 'upload_material' in request.POST:
        title = request.POST.get('title')
        course_id = request.POST.get('course_id')
        category_id = request.POST.get('category_id')
        file_type = request.POST.get('file_type', 'PDF')
        desc = request.POST.get('description')
        uploaded_file = request.FILES.get('file')

        StudyMaterial.objects.create(
            title=title,
            course_id=course_id,
            category_id=category_id if category_id else None,
            file_type=file_type,
            description=desc,
            file=uploaded_file,
            uploaded_by=request.user,
            is_approved=True
        )
        messages.success(request, f"Study Material '{title}' uploaded successfully.")
        return redirect('teacher_materials')

    context = {
        'active_menu': 'teacher_materials',
        'materials': materials,
        'courses': courses,
        'categories': categories,
    }
    return render(request, 'teacher/materials.html', context)
