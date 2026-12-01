from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Sum

from apps.accounts.services import teacher_required, superadmin_required
from apps.ai_assistant.models import (
    AIConversation, AIUsageLog, AIStudyPlan, LearningRecommendation,
    AINotesSummary, AIGeneratedQuestionDraft, AIProviderConfig
)
from apps.ai_assistant.services import AIServiceEngine
from apps.courses.models import Course, Lesson
from apps.examinations.models import Subject, QuestionBank
from apps.gamification.services import GamificationService


@login_required
def ai_hub_view(request):
    user = request.user
    courses = Course.objects.filter(is_published=True)
    subjects = Subject.objects.all()
    banks = QuestionBank.objects.all()
    conversations = AIConversation.objects.filter(user=user)[:10]
    active_conv = conversations.first()
    conv_id = request.GET.get('conv')
    if conv_id:
        active_conv = AIConversation.objects.filter(id=conv_id, user=user).first() or active_conv

    summaries = AINotesSummary.objects.filter(user=user)[:5]
    study_plans = AIStudyPlan.objects.filter(student=user, is_active=True)[:3]
    recommendations = LearningRecommendation.objects.filter(user=user, is_dismissed=False).select_related('recommended_course')[:4]
    drafts = AIGeneratedQuestionDraft.objects.all()[:15] if (user.is_teacher_user or user.is_superadmin) else []
    lesson_plan_output = request.session.pop('ai_lesson_plan_output', None)
    admin_audit_output = request.session.pop('ai_admin_audit_output', None)
    recent_usage_logs = AIUsageLog.objects.filter(user=user).order_by('-created_at')[:10]

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'ask_tutor':
            prompt = (request.POST.get('prompt') or '').strip()
            course_id = request.POST.get('course_id')
            language = request.POST.get('language', 'en')
            cid = request.POST.get('conversation_id')
            course = Course.objects.filter(id=course_id).first() if course_id else None
            conv = AIConversation.objects.filter(id=cid, user=user).first() if cid else None
            if prompt:
                conv_obj, reply = AIServiceEngine.ask_tutor(user, prompt, course=course, language=language, conversation=conv)
                if conv_obj:
                    GamificationService.log_activity(user, 'AI_STUDY', f"AI Tutor query: {prompt[:50]}", course=course, duration_minutes=10)
                    messages.success(request, "AI Tutor generated a response.")
                    return redirect(f"/ai-hub/?conv={conv_obj.id}")
                else:
                    messages.warning(request, reply)

        elif action == 'summarize_notes':
            title = (request.POST.get('notes_title') or 'Study Notes Summary').strip()
            source_text = (request.POST.get('source_text') or '').strip()
            course_id = request.POST.get('course_id')
            language = request.POST.get('language', 'en')
            course = Course.objects.filter(id=course_id).first() if course_id else None
            if len(source_text) < 15:
                messages.warning(request, "Please paste at least 15 characters of study notes.")
            else:
                summary_obj, err = AIServiceEngine.summarize_notes(user, title, source_text, course=course, language=language)
                if summary_obj:
                    messages.success(request, f"Generated revision summary, flashcards & key topics for '{title}'.")
                else:
                    messages.warning(request, err)
            return redirect('ai_hub')

        elif action == 'generate_study_plan':
            language = request.POST.get('language', 'en')
            plan, err = AIServiceEngine.generate_study_plan_from_records(user, language=language)
            AIServiceEngine.generate_course_recommendations(user)
            if plan:
                messages.success(request, "Personalized AI Study Roadmap & Course Recommendations generated from your LMS records!")
            else:
                messages.warning(request, err)
            return redirect('ai_hub')

        elif action == 'generate_questions' and (user.is_teacher_user or user.is_superadmin):
            subject_id = request.POST.get('subject_id')
            topic_text = request.POST.get('topic_text', 'Core Concepts')
            q_type = request.POST.get('question_type', 'MCQ_SINGLE')
            difficulty = request.POST.get('difficulty', 'MEDIUM')
            count = int(request.POST.get('count', '3'))
            bank_id = request.POST.get('question_bank_id')
            subject = get_object_or_404(Subject, id=subject_id)
            bank = QuestionBank.objects.filter(id=bank_id).first() if bank_id else None
            drafts_created, err = AIServiceEngine.generate_questions_drafts(
                user, subject, topic_text, q_type=q_type, difficulty=difficulty, count=count, question_bank=bank
            )
            if drafts_created:
                messages.success(request, f"Generated {len(drafts_created)} AI question draft(s) queued for teacher review.")
            else:
                messages.warning(request, err)
            return redirect('ai_hub')

        elif action == 'approve_draft' and (user.is_teacher_user or user.is_superadmin):
            draft_id = request.POST.get('draft_id')
            draft = get_object_or_404(AIGeneratedQuestionDraft, id=draft_id)
            q = AIServiceEngine.approve_and_publish_question_draft(draft, user)
            if q:
                messages.success(request, f"Question #{q.id} approved and published to the Question Bank!")
            return redirect('ai_hub')

        elif action == 'reject_draft' and (user.is_teacher_user or user.is_superadmin):
            draft_id = request.POST.get('draft_id')
            draft = get_object_or_404(AIGeneratedQuestionDraft, id=draft_id)
            draft.status = AIGeneratedQuestionDraft.Status.REJECTED
            draft.reviewed_by = user
            draft.save()
            messages.info(request, "Question draft rejected.")
            return redirect('ai_hub')

        elif action == 'generate_lesson_plan' and (user.is_teacher_user or user.is_superadmin):
            topic = (request.POST.get('lesson_topic') or 'Core Concepts').strip()
            course = Course.objects.filter(id=request.POST.get('course_id')).first() if request.POST.get('course_id') else None
            lang = request.POST.get('language', 'en')
            out, err = AIServiceEngine.generate_lesson_plan_and_rubric(user, topic, course=course, language=lang)
            if out:
                request.session['ai_lesson_plan_output'] = out
                messages.success(request, f"Generated lesson plan & grading rubric for '{topic}'.")
            else:
                messages.warning(request, err)
            return redirect('ai_hub')

        elif action == 'run_admin_audit' and (user.is_superadmin or user.is_admin_or_staff):
            out, err = AIServiceEngine.run_admin_ai_audit(user, getattr(request, 'active_institute', None))
            if out:
                request.session['ai_admin_audit_output'] = out
                messages.success(request, "Completed AI attendance, fee & exam risk forecast audit.")
            else:
                messages.warning(request, err)
            return redirect('ai_hub')

    context = {
        'active_menu': 'ai_hub',
        'courses': courses,
        'subjects': subjects,
        'banks': banks,
        'conversations': conversations,
        'active_conv': active_conv,
        'summaries': summaries,
        'study_plans': study_plans,
        'recommendations': recommendations,
        'drafts': drafts,
        'lesson_plan_output': lesson_plan_output,
        'admin_audit_output': admin_audit_output,
        'recent_usage_logs': recent_usage_logs,
        'is_educator': user.is_teacher_user or user.is_superadmin,
        'is_admin_staff': user.is_superadmin or user.is_admin_or_staff,
    }
    return render(request, 'enterprise/ai_hub.html', context)
