import json
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import HttpResponse, Http404
from django.db.models import Sum, Count

from apps.accounts.services import superadmin_required, teacher_required, log_audit_action
from apps.courses.models import Course, CourseSection, Lesson
from apps.institutes.models import Institute
from apps.ai_assistant.models import (
    AIProviderConfig, AIConversation, AIUsageLog,
    AIKnowledgeDocument, AIPromptTemplate, AIStudioDraft,
    CodingSandboxSubmission, VoicePracticeSession
)
from apps.ai_assistant.rag_and_agents import (
    RAGKnowledgeEngine, AIMultiAgentRouter, AICodingLabService, AIVoiceCoachService
)


# ==========================================
# 1. AI SUPER ADMIN CONTROL CENTER (/ai-admin/)
# ==========================================
@login_required
@superadmin_required
def ai_super_admin_view(request):
    cfg = AIProviderConfig.objects.filter(institute__isnull=True).first()
    if not cfg:
        cfg = AIProviderConfig.objects.create(provider=AIProviderConfig.Provider.OPENAI_COMPATIBLE)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'update_provider_config':
            cfg.provider = request.POST.get('provider', cfg.provider)
            cfg.model_name = (request.POST.get('model_name') or cfg.model_name).strip()
            cfg.endpoint_url = (request.POST.get('endpoint_url') or '').strip() or None
            cfg.env_key_name = (request.POST.get('env_key_name') or 'AI_API_KEY').strip()
            cfg.daily_user_quota = int(request.POST.get('daily_user_quota') or 25)
            cfg.monthly_cost_cap_usd = Decimal(request.POST.get('monthly_cost_cap_usd') or '50.00')
            cfg.prompt_version = (request.POST.get('prompt_version') or 'v7.0').strip()
            cfg.allow_student_tutor = 'allow_student_tutor' in request.POST
            cfg.allow_teacher_generator = 'allow_teacher_generator' in request.POST
            cfg.safety_filter_enabled = 'safety_filter_enabled' in request.POST
            cfg.allow_rag_external_providers = 'allow_rag_external_providers' in request.POST
            cfg.is_active = 'is_active' in request.POST
            cfg.save()
            log_audit_action(request.user, 'AI_CONFIG_UPDATED', 'AIProviderConfig', cfg.id, f"Model={cfg.model_name}", request)
            messages.success(request, "Saved AI Control Center configuration.")
        elif action == 'create_prompt_version':
            AIPromptTemplate.objects.filter(agent_type=request.POST.get('agent_type'), is_active=True).update(is_active=False)
            AIPromptTemplate.objects.create(
                agent_type=request.POST.get('agent_type', 'STUDENT'),
                version_tag=request.POST.get('version_tag', 'v7.1'),
                system_prompt=request.POST.get('system_prompt', ''),
                created_by=request.user,
            )
            messages.success(request, "Published new active AI prompt template version.")
        return redirect('ai_super_admin')

    totals = AIUsageLog.objects.aggregate(
        total_tokens=Sum('total_tokens'),
        total_cost=Sum('estimated_cost_usd'),
        total_requests=Count('id')
    )
    by_agent = AIUsageLog.objects.values('agent_type').annotate(reqs=Count('id'), toks=Sum('total_tokens')).order_by('-reqs')[:10]
    by_user = AIUsageLog.objects.values('user__username', 'user__role').annotate(reqs=Count('id'), toks=Sum('total_tokens')).order_by('-toks')[:10]
    recent_errors = AIUsageLog.objects.filter(status=AIUsageLog.Status.FAILED)[:10]
    feedback_logs = AIUsageLog.objects.filter(feedback_rating__isnull=False).select_related('user')[:15]

    return render(request, 'ai_v7/ai_admin.html', {
        'active_menu': 'ai_super_admin',
        'cfg': cfg,
        'providers': AIProviderConfig.Provider.choices,
        'totals': totals,
        'by_agent': by_agent,
        'by_user': by_user,
        'recent_errors': recent_errors,
        'feedback_logs': feedback_logs,
        'prompts': AIPromptTemplate.objects.all()[:15],
        'agent_choices': [(k, v['label']) for k, v in AIMultiAgentRouter.AGENTS.items()],
    })


# ==========================================
# 2. AI KNOWLEDGE BASE & RAG ENGINE (/ai-knowledge/)
# ==========================================
@login_required
def ai_knowledge_view(request):
    user = request.user
    inst = getattr(request, 'active_institute', None) or user.institute or Institute.objects.first()
    can_manage = user.is_superadmin or user.is_teacher_user or user.is_admin_or_staff

    if request.method == 'POST' and can_manage and inst:
        action = request.POST.get('action')
        if action == 'upload_knowledge_doc':
            title = (request.POST.get('title') or '').strip()
            raw_text = (request.POST.get('raw_text') or '').strip()
            up_file = request.FILES.get('document_file')
            if not title or (not raw_text and not up_file):
                messages.warning(request, "Provide a title and either text content or an uploaded document.")
            else:
                doc = AIKnowledgeDocument.objects.create(
                    institute=inst,
                    course_id=request.POST.get('course_id') or None,
                    uploaded_by=user,
                    title=title,
                    doc_category=request.POST.get('doc_category', 'Syllabus / Notes'),
                    scope=request.POST.get('scope', AIKnowledgeDocument.Scope.INSTITUTE),
                    document_file=up_file,
                )
                extracted = RAGKnowledgeEngine.extract_text_from_file(up_file, raw_text)
                cnt = RAGKnowledgeEngine.index_document(doc, extracted)
                messages.success(request, f"Indexed '{doc.title}' into {cnt} semantic vector chunk(s).")
        elif action == 'reindex_doc':
            doc = get_object_or_404(AIKnowledgeDocument, id=request.POST.get('doc_id'), institute=inst)
            doc.version_number += 1
            doc.save(update_fields=['version_number'])
            cnt = RAGKnowledgeEngine.index_document(doc)
            messages.success(request, f"Re-indexed '{doc.title}' v{doc.version_number} ({cnt} chunks).")
        elif action == 'delete_doc':
            doc = get_object_or_404(AIKnowledgeDocument, id=request.POST.get('doc_id'), institute=inst)
            doc.delete()
            messages.info(request, "Knowledge document and associated vector chunks removed.")
        return redirect('ai_knowledge')

    query = (request.GET.get('q') or '').strip()
    search_hits = RAGKnowledgeEngine.retrieve(user, query, top_k=5) if query else []

    docs = AIKnowledgeDocument.objects.filter(institute=inst).select_related('course', 'uploaded_by') if inst else AIKnowledgeDocument.objects.none()
    if not can_manage:
        docs = docs.exclude(scope=AIKnowledgeDocument.Scope.STAFF_ONLY)

    return render(request, 'ai_v7/ai_knowledge.html', {
        'active_menu': 'ai_knowledge',
        'docs': docs[:40],
        'courses': Course.objects.filter(is_published=True),
        'scopes': AIKnowledgeDocument.Scope.choices,
        'can_manage': can_manage,
        'query': query,
        'search_hits': search_hits,
    })


# ==========================================
# 3. 10-AGENT WORKSPACE & FEEDBACK (/ai-agents/)
# ==========================================
@login_required
def ai_agents_workspace_view(request):
    user = request.user
    allowed_agents = {
        k: v for k, v in AIMultiAgentRouter.AGENTS.items()
        if AIMultiAgentRouter.user_can_use_agent(user, k)
    }
    selected_agent = (request.GET.get('agent') or request.POST.get('agent_type') or 'STUDENT').upper()
    if selected_agent not in allowed_agents:
        selected_agent = 'STUDENT'

    last_citations = request.session.pop('v7_last_citations', [])
    last_usage_id = request.session.pop('v7_last_usage_id', None)

    if request.method == 'POST':
        action = request.POST.get('action', 'run_agent')
        if action == 'rate_feedback':
            usage = get_object_or_404(AIUsageLog, id=request.POST.get('usage_id'), user=user)
            usage.feedback_rating = int(request.POST.get('rating') or 5)
            usage.feedback_comment = request.POST.get('comment', '')
            usage.save(update_fields=['feedback_rating', 'feedback_comment'])
            messages.success(request, "AI response feedback logged.")
            return redirect(f"/ai-agents/?agent={selected_agent}")

        prompt = (request.POST.get('prompt') or '').strip()
        language = request.POST.get('language', 'en')
        course = Course.objects.filter(id=request.POST.get('course_id')).first() if request.POST.get('course_id') else None
        cid = request.POST.get('conversation_id')
        conv = AIConversation.objects.filter(id=cid, user=user).first() if cid else None
        if prompt:
            conv_obj, data_or_err, citations = AIMultiAgentRouter.run_agent(
                user, selected_agent, prompt, language=language, course=course, conversation=conv
            )
            if conv_obj:
                request.session['v7_last_citations'] = citations
                request.session['v7_last_usage_id'] = data_or_err['usage_id']
                return redirect(f"/ai-agents/?agent={selected_agent}&conv={conv_obj.id}")
            messages.error(request, str(data_or_err))
            return redirect(f"/ai-agents/?agent={selected_agent}")

    conversations = AIConversation.objects.filter(user=user)[:12]
    active_conv = AIConversation.objects.filter(id=request.GET.get('conv'), user=user).first() or conversations.first()
    return render(request, 'ai_v7/ai_agents.html', {
        'active_menu': 'ai_agents',
        'allowed_agents': allowed_agents,
        'selected_agent': selected_agent,
        'conversations': conversations,
        'active_conv': active_conv,
        'courses': Course.objects.filter(is_published=True),
        'last_citations': last_citations,
        'last_usage_id': last_usage_id,
    })


@login_required
def ai_export_conversation_view(request, conv_id):
    conv = get_object_or_404(AIConversation, id=conv_id, user=request.user)
    payload = {
        'id': conv.id,
        'title': conv.title,
        'agent_type': conv.agent_type,
        'language': conv.language,
        'messages': [{'role': m.role, 'content': m.content, 'created_at': str(m.created_at)} for m in conv.messages.all()],
    }
    resp = HttpResponse(json.dumps(payload, indent=2), content_type='application/json')
    resp['Content-Disposition'] = f'attachment; filename="ai_conversation_{conv.id}.json"'
    return resp


# ==========================================
# 4. AI SMART CONTENT STUDIO (/ai-studio/)
# ==========================================
@login_required
@teacher_required
def ai_studio_view(request):
    user = request.user
    inst = getattr(request, 'active_institute', None) or user.institute
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'create_draft':
            ctype = request.POST.get('content_type', AIStudioDraft.ContentType.LESSON_PLAN)
            title = (request.POST.get('title') or 'Smart Lesson Module').strip()
            course = Course.objects.filter(id=request.POST.get('course_id')).first() if request.POST.get('course_id') else None
            body = (
                f"## {title} ({ctype})\n"
                f"- **Learning Objectives:** Define core theory, analyze edge cases, build practical solution.\n"
                f"- **Lecture Breakdown:** 15m Concept + 25m Live Walkthrough + 20m Interactive Lab.\n"
                f"- **Practice Exercise & Assessment:** 5 Conceptual MCQs + 1 Applied Mini-Project.\n"
                f"\n*(Draft status: Pending Teacher Verification & Approval before student publishing.)*"
            )
            AIStudioDraft.objects.create(
                institute=inst, course=course, created_by=user, content_type=ctype, title=title, body_markdown=body
            )
            messages.success(request, f"Created AI Studio draft '{title}' (pending approval).")
        elif action == 'approve_publish':
            draft = get_object_or_404(AIStudioDraft, id=request.POST.get('draft_id'))
            if request.POST.get('body_markdown'):
                draft.body_markdown = request.POST.get('body_markdown')
            draft.status = AIStudioDraft.Status.PUBLISHED
            draft.approved_by = user
            draft.version_number += 1
            draft.save()
            # Publish as a Lesson if attached to a course
            if draft.course:
                sec = draft.course.sections.first() or CourseSection.objects.create(course=draft.course, title='AI Studio Modules', order=99)
                Lesson.objects.create(
                    section=sec, title=draft.title, content=draft.body_markdown, order=sec.lessons.count() + 1, is_published=True
                )
            messages.success(request, f"Approved & published '{draft.title}' v{draft.version_number}.")
        return redirect('ai_studio')

    return render(request, 'ai_v7/ai_studio.html', {
        'active_menu': 'ai_studio',
        'drafts': AIStudioDraft.objects.select_related('course', 'approved_by').all()[:30],
        'courses': Course.objects.filter(is_published=True),
        'content_types': AIStudioDraft.ContentType.choices,
    })


# ==========================================
# 5. AI CODING LAB & VOICE PRACTICE (/ai-coding-lab/, /ai-voice/)
# ==========================================
@login_required
def ai_coding_lab_view(request):
    if request.method == 'POST':
        lang = request.POST.get('language', CodingSandboxSubmission.Language.PYTHON)
        title = request.POST.get('problem_title', 'Sandbox Exercise')
        code = request.POST.get('source_code', '')
        sub = AICodingLabService.evaluate_submission(request.user, lang, title, code)
        if sub.passed_sandbox:
            messages.success(request, "Sandbox run completed successfully.")
        else:
            messages.warning(request, "Sandbox detected an error or blocked call; review output below.")
        return redirect('ai_coding_lab')

    return render(request, 'ai_v7/ai_coding_lab.html', {
        'active_menu': 'ai_coding_lab',
        'languages': CodingSandboxSubmission.Language.choices,
        'submissions': CodingSandboxSubmission.objects.filter(user=request.user)[:15],
    })


@login_required
def ai_voice_center_view(request):
    if request.method == 'POST':
        lang = request.POST.get('language', 'en')
        mode = request.POST.get('practice_mode', 'Speaking & Pronunciation')
        transcript = request.POST.get('spoken_transcript', '')
        consent = 'recording_consent' in request.POST
        sess, err = AIVoiceCoachService.evaluate_practice(request.user, lang, mode, transcript, consent)
        if sess:
            messages.success(request, f"Voice session analyzed (Score: {sess.fluency_score}/100).")
        else:
            messages.error(request, err)
        return redirect('ai_voice_center')

    return render(request, 'ai_v7/ai_voice.html', {
        'active_menu': 'ai_voice',
        'sessions': VoicePracticeSession.objects.filter(user=request.user)[:15],
    })
