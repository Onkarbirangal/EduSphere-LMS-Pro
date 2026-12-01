from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.http import Http404

from apps.accounts.services import student_required
from apps.courses.models import Course, Lesson, CourseSection
from apps.enrollments.models import Enrollment, LearningProgress
from apps.live_classes.models import LiveClass, LiveClassParticipant, LectureRecording
from apps.examinations.models import Examination, ExamAttempt, Question, StudentAnswer, ExamResult
from apps.assignments.models import Assignment, AssignmentSubmission
from apps.materials.models import StudyMaterial
from apps.attendance.models import AttendanceRecord
from apps.certificates.models import Certificate
from apps.certificates.services import CertificateService
from apps.payments.models import PaymentOrder, Invoice

@login_required
def student_dashboard_view(request):
    user = request.user
    enrollments = Enrollment.objects.filter(user=user, status=Enrollment.Status.ACTIVE).select_related('course')
    upcoming_classes = LiveClass.objects.filter(
        course__in=[e.course for e in enrollments],
        scheduled_at__gte=timezone.now()
    ).order_by('scheduled_at')[:3]

    upcoming_exams = Examination.objects.filter(
        course__in=[e.course for e in enrollments],
        is_published=True
    ).order_by('start_time')[:3]

    pending_assignments = Assignment.objects.filter(
        course__in=[e.course for e in enrollments],
        is_published=True
    ).exclude(submissions__student=user)[:3]

    total_att = AttendanceRecord.objects.filter(user=user).count()
    present_att = AttendanceRecord.objects.filter(user=user, status=AttendanceRecord.Status.PRESENT).count()
    attendance_rate = round((present_att / total_att * 100), 1) if total_att > 0 else 100.0

    from apps.streaming.models import VideoProgress
    continue_watching = VideoProgress.objects.filter(
        user=user, is_completed=False
    ).select_related('video_asset', 'video_asset__course').order_by('-last_watched_at')[:3]

    recent_payments = PaymentOrder.objects.filter(user=user).order_by('-created_at')[:3]
    avg_progress = round(sum(float(e.completion_percentage) for e in enrollments) / len(enrollments), 1) if enrollments else 0.0

    context = {
        'active_menu': 'student_dashboard',
        'enrollments': enrollments,
        'upcoming_classes': upcoming_classes,
        'upcoming_exams': upcoming_exams,
        'pending_assignments': pending_assignments,
        'attendance_rate': attendance_rate,
        'continue_watching': continue_watching,
        'recent_payments': recent_payments,
        'avg_progress': avg_progress,
    }
    return render(request, 'student/dashboard.html', context)


@login_required
def student_my_courses_view(request):
    enrollments = Enrollment.objects.filter(user=request.user).select_related('course', 'batch')
    context = {
        'active_menu': 'student_courses',
        'enrollments': enrollments,
    }
    return render(request, 'student/my_courses.html', context)


@login_required
def student_course_player_view(request, slug, lesson_id=None):
    course = get_object_or_404(Course, slug=slug)
    enrollment = get_object_or_404(Enrollment, user=request.user, course=course)

    sections = course.sections.prefetch_related('lessons').all()
    all_lessons = Lesson.objects.filter(section__course=course, is_published=True)

    if not all_lessons.exists():
        messages.warning(request, "This course currently has no published lessons.")
        return redirect('student_my_courses')

    current_lesson = None
    if lesson_id:
        current_lesson = get_object_or_404(Lesson, id=lesson_id, section__course=course)
    else:
        # Resume last unfinished or first lesson
        progress = LearningProgress.objects.filter(enrollment=enrollment, is_completed=False).select_related('lesson').first()
        if progress:
            current_lesson = progress.lesson
        else:
            current_lesson = all_lessons.first()

    # Track lesson progress
    user_progress, _ = LearningProgress.objects.get_or_create(
        enrollment=enrollment,
        lesson=current_lesson
    )

    if request.method == 'POST' and 'mark_completed' in request.POST:
        user_progress.is_completed = True
        user_progress.completed_at = timezone.now()
        user_progress.save()
        enrollment.recalculate_progress()
        messages.success(request, f"Lesson '{current_lesson.title}' marked as completed!")

        # Find next lesson
        lesson_list = list(all_lessons)
        idx = lesson_list.index(current_lesson)
        if idx + 1 < len(lesson_list):
            next_lesson = lesson_list[idx + 1]
            return redirect('student_course_player_lesson', slug=course.slug, lesson_id=next_lesson.id)
        else:
            messages.success(request, "Congratulations! You have completed all lessons in this course.")
            return redirect('student_course_player', slug=course.slug)

    # Completed lessons set for UI checkmarks
    completed_lesson_ids = set(
        LearningProgress.objects.filter(enrollment=enrollment, is_completed=True).values_list('lesson_id', flat=True)
    )

    can_claim_cert, _ = CertificateService.can_issue_certificate(request.user, course)

    # Native EduSphere VideoAsset + signed token integration
    from apps.streaming.models import VideoAsset
    from apps.streaming.services import SignedMediaService
    video_asset = VideoAsset.objects.filter(lesson=current_lesson).first() or VideoAsset.objects.filter(course=course, title__icontains=current_lesson.title[:30]).first()
    playback_token = SignedMediaService.issue_playback_token(request.user, video_asset, request=request) if video_asset else ''

    context = {
        'course': course,
        'enrollment': enrollment,
        'sections': sections,
        'current_lesson': current_lesson,
        'completed_lesson_ids': completed_lesson_ids,
        'can_claim_cert': can_claim_cert,
        'video_asset': video_asset,
        'playback_token': playback_token,
        'start_at': user_progress.last_video_position,
    }
    return render(request, 'student/course_player.html', context)


@login_required
def student_live_classes_view(request):
    user_courses = Course.objects.filter(enrollments__user=request.user)
    upcoming_classes = LiveClass.objects.filter(course__in=user_courses).order_by('scheduled_at')
    recordings = LectureRecording.objects.filter(course__in=user_courses).order_by('-created_at')

    context = {
        'active_menu': 'student_live',
        'upcoming_classes': upcoming_classes,
        'recordings': recordings,
    }
    return render(request, 'student/live_classes.html', context)


@login_required
def student_live_room_view(request, room_name):
    from apps.live_classes.models import LivePoll, LivePollVote, LiveQNA, RecordingConsentLog, ClassFeedback
    from apps.live_classes.services import LiveClassroomProviderService

    live_class = get_object_or_404(LiveClass, room_name=room_name)
    allowed, role_label = LiveClassroomProviderService.can_user_join_class(request.user, live_class)
    if not allowed:
        messages.error(request, "You must be enrolled in this course to join the live classroom.")
        return redirect('student_live_classes')

    is_host = (request.user == live_class.instructor or request.user.is_superadmin)
    room_token = LiveClassroomProviderService.generate_room_token(request.user, live_class, is_host=is_host)

    # Mark participation
    LiveClassParticipant.objects.get_or_create(
        live_class=live_class,
        user=request.user,
        defaults={'is_host': is_host}
    )

    # Automatically mark online attendance
    AttendanceRecord.objects.get_or_create(
        user=request.user,
        date=timezone.now().date(),
        live_class=live_class,
        defaults={
            'mode': AttendanceRecord.Mode.ONLINE,
            'status': AttendanceRecord.Status.PRESENT,
            'verification_method': AttendanceRecord.VerificationMethod.SYSTEM_AUTO,
            'check_in_time': timezone.now().time(),
            'marked_by': live_class.instructor
        }
    )

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'give_consent':
            RecordingConsentLog.objects.update_or_create(live_class=live_class, user=request.user, defaults={'consented': True})
            messages.success(request, "Recording consent recorded.")
        elif action == 'create_poll' and is_host:
            opts = [o.strip() for o in (request.POST.get('options') or '').split(',') if o.strip()]
            if request.POST.get('question') and opts:
                LivePoll.objects.create(live_class=live_class, created_by=request.user, question=request.POST.get('question'), options_json=opts)
                messages.success(request, "Live poll launched!")
        elif action == 'vote_poll':
            poll = get_object_or_404(LivePoll, id=request.POST.get('poll_id'), live_class=live_class)
            LivePollVote.objects.update_or_create(poll=poll, user=request.user, defaults={'selected_option_index': int(request.POST.get('option_idx', 0))})
            messages.success(request, "Vote recorded!")
        elif action == 'ask_qna':
            q_txt = (request.POST.get('question_text') or '').strip()
            if q_txt:
                LiveQNA.objects.create(live_class=live_class, user=request.user, question_text=q_txt)
                messages.success(request, "Question posted to Q&A!")
        elif action == 'submit_feedback':
            ClassFeedback.objects.update_or_create(
                live_class=live_class, student=request.user,
                defaults={'rating': int(request.POST.get('rating', 5)), 'comment': request.POST.get('comment', '')}
            )
            messages.success(request, "Thank you for your session feedback!")
        return redirect('student_live_room', room_name=room_name)

    polls = live_class.polls.filter(is_active=True).prefetch_related('votes')
    qna_items = live_class.qna_items.select_related('user').all()[:20]
    consent_logged = RecordingConsentLog.objects.filter(live_class=live_class, user=request.user).exists()

    context = {
        'live_class': live_class,
        'room_name': room_name,
        'user_name': request.user.get_full_name() or request.user.username,
        'is_host': is_host,
        'room_token': room_token,
        'polls': polls,
        'qna_items': qna_items,
        'consent_logged': consent_logged,
    }
    return render(request, 'student/live_room.html', context)


@login_required
def student_exams_view(request):
    user_courses = Course.objects.filter(enrollments__user=request.user)
    examinations = Examination.objects.filter(course__in=user_courses, is_published=True).order_by('-start_time')
    past_attempts = ExamAttempt.objects.filter(student=request.user).select_related('examination').order_by('-started_at')

    context = {
        'active_menu': 'student_exams',
        'examinations': examinations,
        'past_attempts': past_attempts,
    }
    return render(request, 'student/exams.html', context)


@login_required
def student_take_exam_view(request, exam_id):
    import random
    examination = get_object_or_404(Examination, id=exam_id, is_published=True)

    # Reuse active IN_PROGRESS attempt on reload; otherwise enforce max_attempts
    attempt = ExamAttempt.objects.filter(
        examination=examination, student=request.user, status=ExamAttempt.Status.IN_PROGRESS
    ).first()
    if not attempt:
        attempts_count = ExamAttempt.objects.filter(examination=examination, student=request.user).count()
        if attempts_count >= examination.max_attempts:
            messages.error(request, "You have reached the maximum allowed attempts for this examination.")
            return redirect('student_exams')
        attempt = ExamAttempt.objects.create(
            examination=examination,
            student=request.user,
            attempt_number=attempts_count + 1
        )

    exam_questions = list(examination.exam_questions.select_related('question').prefetch_related('question__options'))
    if examination.randomize_questions and request.method != 'POST':
        random.shuffle(exam_questions)
    for eq in exam_questions:
        opts = list(eq.question.options.all())
        if examination.randomize_options and request.method != 'POST':
            random.shuffle(opts)
        eq.shuffled_options = opts

    if request.method == 'POST':
        for eq in exam_questions:
            q = eq.question
            ans, _ = StudentAnswer.objects.get_or_create(attempt=attempt, question=q)
            ans.selected_options.clear()

            if q.question_type in [Question.QuestionType.MCQ_SINGLE, Question.QuestionType.TRUE_FALSE]:
                selected_opt_id = request.POST.get(f"question_{q.id}")
                if selected_opt_id:
                    ans.selected_options.add(selected_opt_id)
            elif q.question_type == Question.QuestionType.MCQ_MULTIPLE:
                selected_ids = request.POST.getlist(f"question_{q.id}")
                if selected_ids:
                    ans.selected_options.add(*selected_ids)
            else:
                text_val = request.POST.get(f"question_{q.id}", "").strip()
                ans.text_answer = text_val
                ans.save()

        attempt.submitted_at = timezone.now()
        attempt.time_spent_seconds = max(1, int((attempt.submitted_at - attempt.started_at).total_seconds()))
        attempt.calculate_results()
        messages.success(request, "Your examination answers were submitted and evaluated!")
        return redirect('student_exam_result', attempt_id=attempt.id)

    saved_answers = {
        a.question_id: {
            'opt_ids': set(a.selected_options.values_list('id', flat=True)),
            'text': a.text_answer or ''
        }
        for a in attempt.answers.prefetch_related('selected_options').all()
    }
    elapsed_sec = int((timezone.now() - attempt.started_at).total_seconds())
    remaining_minutes = max(1, examination.duration_minutes - (elapsed_sec // 60))

    context = {
        'examination': examination,
        'attempt': attempt,
        'exam_questions': exam_questions,
        'saved_answers': saved_answers,
        'remaining_minutes': remaining_minutes,
    }
    return render(request, 'student/take_exam.html', context)


@login_required
def exam_autosave_api(request):
    import json
    from django.http import JsonResponse
    if request.method != 'POST':
        return JsonResponse({'error': 'POST required'}, status=405)
    try:
        data = json.loads(request.body.decode('utf-8') or '{}')
    except Exception:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)

    attempt = get_object_or_404(
        ExamAttempt,
        id=data.get('attempt_id'),
        student=request.user,
        status=ExamAttempt.Status.IN_PROGRESS
    )
    if data.get('tab_switch'):
        attempt.suspicious_tab_switches += 1
        attempt.save(update_fields=['suspicious_tab_switches'])

    q_id = data.get('question_id')
    if q_id:
        q = get_object_or_404(Question, id=q_id)
        ans, _ = StudentAnswer.objects.get_or_create(attempt=attempt, question=q)
        if 'option_ids' in data:
            ans.selected_options.clear()
            valid_ids = [int(x) for x in data.get('option_ids', []) if str(x).isdigit()]
            if valid_ids:
                ans.selected_options.add(*valid_ids)
        if 'text_answer' in data:
            ans.text_answer = str(data.get('text_answer') or '')
            ans.save()

    return JsonResponse({'status': 'saved', 'tab_switches': attempt.suspicious_tab_switches})


@login_required
def student_exam_result_view(request, attempt_id):
    attempt = get_object_or_404(ExamAttempt.objects.select_related('examination', 'student'), id=attempt_id, student=request.user)
    answers = attempt.answers.select_related('question').prefetch_related('selected_options', 'question__options')

    context = {
        'attempt': attempt,
        'answers': answers,
    }
    return render(request, 'student/exam_result.html', context)


@login_required
def student_assignments_view(request):
    user_courses = Course.objects.filter(enrollments__user=request.user)
    assignments = Assignment.objects.filter(course__in=user_courses, is_published=True).order_by('-due_date')
    submissions = AssignmentSubmission.objects.filter(student=request.user).select_related('assignment')
    submitted_assignment_ids = set(submissions.values_list('assignment_id', flat=True))

    if request.method == 'POST' and 'submit_assignment' in request.POST:
        assignment_id = request.POST.get('assignment_id')
        assignment = get_object_or_404(Assignment, id=assignment_id)
        uploaded_file = request.FILES.get('submitted_file')
        text_content = request.POST.get('text_content', '')

        is_late = timezone.now() > assignment.due_date

        AssignmentSubmission.objects.update_or_create(
            assignment=assignment,
            student=request.user,
            defaults={
                'submitted_file': uploaded_file,
                'text_content': text_content,
                'is_late': is_late,
                'status': AssignmentSubmission.Status.SUBMITTED
            }
        )
        messages.success(request, f"Assignment '{assignment.title}' submitted successfully!")
        return redirect('student_assignments')

    context = {
        'active_menu': 'student_assignments',
        'assignments': assignments,
        'submissions': submissions,
        'submitted_assignment_ids': submitted_assignment_ids,
    }
    return render(request, 'student/assignments.html', context)


@login_required
def student_materials_view(request):
    user_courses = Course.objects.filter(enrollments__user=request.user)
    materials = StudyMaterial.objects.filter(course__in=user_courses, is_approved=True).select_related('course', 'category')

    context = {
        'active_menu': 'student_materials',
        'materials': materials,
    }
    return render(request, 'student/materials.html', context)


@login_required
def student_attendance_view(request):
    records = AttendanceRecord.objects.filter(user=request.user).select_related('course', 'batch', 'live_class').order_by('-date')
    total_count = records.count()
    present_count = records.filter(status=AttendanceRecord.Status.PRESENT).count()
    attendance_rate = round((present_count / total_count * 100), 1) if total_count > 0 else 100.0

    context = {
        'active_menu': 'student_attendance',
        'records': records,
        'total_count': total_count,
        'present_count': present_count,
        'attendance_rate': attendance_rate,
    }
    return render(request, 'student/attendance.html', context)


@login_required
def student_certificates_view(request):
    certificates = Certificate.objects.filter(student=request.user).select_related('course')
    user_courses = Course.objects.filter(enrollments__user=request.user)

    if request.method == 'POST' and 'claim_certificate' in request.POST:
        course_id = request.POST.get('course_id')
        course = get_object_or_404(Course, id=course_id)
        
        can_issue, msg = CertificateService.can_issue_certificate(request.user, course)
        if can_issue:
            cert = CertificateService.issue_course_certificate(request.user, course)
            messages.success(request, f"Certificate #{cert.certificate_number} has been generated successfully!")
            return redirect('student_certificates')
        else:
            messages.error(request, msg)

    context = {
        'active_menu': 'student_certificates',
        'certificates': certificates,
        'user_courses': user_courses,
    }
    return render(request, 'student/certificates.html', context)


@login_required
def student_payments_view(request):
    payments = PaymentOrder.objects.filter(user=request.user).order_by('-created_at')
    invoices = Invoice.objects.filter(user=request.user).select_related('payment')

    context = {
        'active_menu': 'student_payments',
        'payments': payments,
        'invoices': invoices,
    }
    return render(request, 'student/payments.html', context)
