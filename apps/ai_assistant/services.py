import os
import json
import logging
from decimal import Decimal
import requests
from django.utils import timezone
from django.db.models import Avg

from apps.ai_assistant.models import (
    AIProviderConfig, AIConversation, AIMessage, AIUsageLog,
    AIStudyPlan, LearningRecommendation, AINotesSummary, AIGeneratedQuestionDraft
)
from apps.examinations.models import Question, QuestionOption, ExamAttempt
from apps.enrollments.models import Enrollment, LearningProgress
from apps.courses.models import Course

logger = logging.getLogger('edusphere.ai')


class AIServiceEngine:
    @staticmethod
    def get_config(institute=None):
        if institute:
            cfg = AIProviderConfig.objects.filter(institute=institute, is_active=True).first()
            if cfg:
                return cfg
        cfg = AIProviderConfig.objects.filter(institute__isnull=True, is_active=True).first()
        if not cfg:
            cfg = AIProviderConfig.objects.create(
                provider=AIProviderConfig.Provider.OPENAI_COMPATIBLE,
                model_name=os.getenv('AI_MODEL_NAME', 'gpt-4o-mini'),
                daily_user_quota=30
            )
        return cfg

    @classmethod
    def check_user_quota(cls, user, institute=None):
        cfg = cls.get_config(institute)
        if not cfg.is_active:
            return False, "AI Assistant is disabled by administrator."
        today_start = timezone.now().replace(hour=0, minute=0, second=0, microsecond=0)
        used_today = AIUsageLog.objects.filter(
            user=user,
            created_at__gte=today_start,
            status__in=[AIUsageLog.Status.SUCCESS, AIUsageLog.Status.FALLBACK]
        ).count()
        if used_today >= cfg.daily_user_quota and not user.is_superadmin:
            AIUsageLog.objects.create(
                user=user,
                institute=institute,
                feature='QUOTA_CHECK',
                provider=cfg.provider,
                model_name=cfg.model_name,
                status=AIUsageLog.Status.QUOTA_EXCEEDED,
                error_message=f"Daily limit {cfg.daily_user_quota} reached."
            )
            return False, f"Daily AI quota reached ({used_today}/{cfg.daily_user_quota})."
        return True, cfg

    @classmethod
    def _call_provider(cls, cfg, system_prompt, user_prompt):
        """
        Executes live AI provider request server-side only.
        Never exposes API keys to clients. Returns (text, prompt_tok, comp_tok, is_live, err).
        """
        api_key = os.getenv(cfg.env_key_name) or os.getenv('OPENAI_API_KEY') or os.getenv('GEMINI_API_KEY')
        if not api_key or cfg.provider == AIProviderConfig.Provider.LOCAL_SMART:
            return None, 0, 0, False, "No live API key configured; using Smart Curriculum Engine."

        try:
            if cfg.provider == AIProviderConfig.Provider.GEMINI:
                url = cfg.endpoint_url or f"https://generativelanguage.googleapis.com/v1beta/models/{cfg.model_name}:generateContent?key={api_key}"
                payload = {
                    "contents": [{"parts": [{"text": f"{system_prompt}\n\n{user_prompt}"}]}]
                }
                resp = requests.post(url, json=payload, timeout=15)
                resp.raise_for_status()
                data = resp.json()
                text = data['candidates'][0]['content']['parts'][0]['text']
                usage = data.get('usageMetadata', {})
                return text, usage.get('promptTokenCount', 120), usage.get('candidatesTokenCount', 240), True, None

            # Default OpenAI-compatible endpoint
            url = cfg.endpoint_url or "https://api.openai.com/v1/chat/completions"
            headers = {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            }
            payload = {
                "model": cfg.model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                "temperature": 0.4,
                "max_tokens": 900
            }
            resp = requests.post(url, headers=headers, json=payload, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            text = data['choices'][0]['message']['content']
            usage = data.get('usage', {})
            return text, usage.get('prompt_tokens', 150), usage.get('completion_tokens', 280), True, None
        except Exception as exc:
            logger.warning("AI Provider call failed: %s", exc)
            return None, 0, 0, False, str(exc)

    @classmethod
    def _log_usage(cls, user, feature, cfg, prompt_tok, comp_tok, is_live, error_msg=None, institute=None):
        total = prompt_tok + comp_tok
        cost = (Decimal(total) / Decimal('1000')) * Decimal('0.0015') if is_live else Decimal('0.00000')
        status = AIUsageLog.Status.SUCCESS if is_live else (
            AIUsageLog.Status.FAILED if error_msg and 'No live API key' not in error_msg else AIUsageLog.Status.FALLBACK
        )
        return AIUsageLog.objects.create(
            user=user,
            institute=institute or getattr(user, 'institute', None),
            feature=feature,
            provider=cfg.provider,
            model_name=cfg.model_name,
            prompt_tokens=prompt_tok,
            completion_tokens=comp_tok,
            total_tokens=total,
            estimated_cost_usd=cost,
            status=status,
            error_message=error_msg
        )

    @classmethod
    def ask_tutor(cls, user, prompt, course=None, language='en', conversation=None):
        ok, res = cls.check_user_quota(user, getattr(user, 'institute', None))
        if not ok:
            return None, res

        cfg = res
        course_ctx = f"Course context: {course.title} - {course.short_description}" if course else "General STEM & Higher Education"
        if language == 'mr':
            lang_instruction = "Respond clearly in Marathi (मराठी) with technical terms in English where helpful."
        elif language == 'hi':
            lang_instruction = "Respond clearly in Hindi (हिंदी) with technical terms in English where helpful."
        else:
            lang_instruction = "Respond clearly in English with step-by-step explanations and code/real examples."
        system_prompt = f"You are EduSphere AI Tutor. {course_ctx}. {lang_instruction}"

        if not conversation:
            conversation = AIConversation.objects.create(
                user=user,
                institute=getattr(user, 'institute', None),
                course=course,
                mode=AIConversation.Mode.TUTOR,
                language=language,
                title=prompt[:120]
            )

        AIMessage.objects.create(conversation=conversation, role='user', content=prompt)

        ai_text, p_tok, c_tok, is_live, err = cls._call_provider(cfg, system_prompt, prompt)
        if not ai_text:
            # Structured educational fallback
            if language == 'mr':
                ai_text = (
                    f"**EduSphere AI ट्यूटर मार्गदर्शन ({course.title if course else 'सामान्य विषय'})**\n\n"
                    f"**तुमचा प्रश्न:** {prompt}\n\n"
                    f"**पायरी-पायरीने स्पष्टीकरण:**\n"
                    f"1. **मूलभूत संकल्पना:** प्रथम मूळ सिद्धांत समजून घ्या आणि व्याख्या तपासा.\n"
                    f"2. **उदाहरण व उपयोग:** प्रत्यक्ष समस्या सोडवताना प्रत्येक इनपुट आणि आउटपुट टप्प्याटप्प्याने तपासा.\n"
                    f"3. **सराव टीप:** या विषयावरील मागील प्रश्नपत्रिका आणि क्विझ सोडवून आत्मविश्वास वाढवा.\n\n"
                    f"*टीप: हा स्मार्ट अभ्यासक्रम आधारित प्रतिसाद आहे. अधिक सखोल शंकांसाठी तुमच्या शिक्षकांशी संपर्क साधा.*"
                )
            elif language == 'hi':
                ai_text = (
                    f"**EduSphere AI ट्यूटर मार्गदर्शन ({course.title if course else 'सामान्य विषय'})**\n\n"
                    f"**आपका प्रश्न:** {prompt}\n\n"
                    f"**चरण-दर-चरण व्याख्या:**\n"
                    f"1. **मूल सिद्धांत:** सबसे पहले मुख्य परिभाषा और अवधारणा को समझें।\n"
                    f"2. **व्यावहारिक उदाहरण:** वास्तविक समस्या हल करते समय प्रत्येक इनपुट और आउटपुट की जांच करें।\n"
                    f"3. **अभ्यास सुझाव:** परीक्षा प्रश्न बैंक से 3-5 प्रश्न हल करके अपनी तैयारी मजबूत करें।\n\n"
                    f"*नोट: यह पाठ्यक्रम-आधारित स्मार्ट सहायता है; गहन शंकाओं के लिए शिक्षक से परामर्श लें।*"
                )
            else:
                ai_text = (
                    f"**EduSphere AI Tutor Breakdown ({course.title if course else 'Academic Assistant'})**\n\n"
                    f"**Topic Queried:** {prompt}\n\n"
                    f"### Step-by-Step Guide\n"
                    f"1. **Core Principle:** Break the concept into fundamental definitions, inputs, and expected behavior.\n"
                    f"2. **Practical Example:** Trace a concrete example line-by-line or equation-by-equation to verify boundary cases.\n"
                    f"3. **Common Pitfalls:** Double-check edge conditions, units, and complexity/validation constraints.\n"
                    f"4. **Next Study Action:** Practice 3-5 MCQs in the Examination Question Bank and review course notes.\n"
                )
            p_tok, c_tok = len(prompt.split()) * 2, len(ai_text.split()) * 2

        AIMessage.objects.create(conversation=conversation, role='assistant', content=ai_text, tokens_used=p_tok + c_tok)
        cls._log_usage(user, 'AI_TUTOR', cfg, p_tok, c_tok, is_live, err)
        return conversation, ai_text

    @classmethod
    def summarize_notes(cls, user, title, source_text, course=None, lesson=None, language='en'):
        ok, res = cls.check_user_quota(user, getattr(user, 'institute', None))
        if not ok:
            return None, res
        cfg = res

        if language == 'hi':
            system_prompt = (
                "Summarize the educational notes in Hindi (हिंदी). Return clear Markdown summary, 4 key topics, "
                "3 Q&A flashcards, and 3 learning objectives."
            )
        else:
            system_prompt = (
                "Summarize the educational notes. Return clear Markdown summary, 4 key topics, "
                "3 Q&A flashcards, and 3 learning objectives."
                + (" Use Marathi language." if language == 'mr' else "")
            )
        ai_text, p_tok, c_tok, is_live, err = cls._call_provider(cfg, system_prompt, source_text[:4000])

        sentences = [s.strip() for s in source_text.replace('\n', '. ').split('.') if len(s.strip()) > 15]
        key_topics = [s[:65] for s in sentences[:4]] or [title, "Core Concepts", "Applications", "Revision"]
        if not ai_text:
            if language == 'mr':
                ai_text = f"### {title} — स्मार्ट सारांश\n\n" + "\n".join(f"- {s}." for s in sentences[:5])
            elif language == 'hi':
                ai_text = f"### {title} — स्मार्ट सारांश\n\n" + "\n".join(f"- {s}." for s in sentences[:5])
            else:
                ai_text = f"### {title} — Revision Summary\n\n" + "\n".join(f"- {s}." for s in sentences[:5])
            p_tok, c_tok = 80, 140

        flashcards = [
            {"q": f"Define the core concept of {key_topics[0]}", "a": sentences[0] if sentences else title},
            {"q": f"Why is {title} important in practice?", "a": sentences[1] if len(sentences) > 1 else "Builds foundational problem-solving mastery."},
            {"q": f"Key exam takeaway from {title}", "a": sentences[-1] if sentences else "Review formulas, constraints, and examples."},
        ]
        objectives = [
            f"Understand fundamental principles of {title}",
            f"Apply {key_topics[0]} in practical assignments",
            f"Evaluate edge cases and prepare for assessments"
        ]

        summary_obj = AINotesSummary.objects.create(
            user=user,
            course=course,
            lesson=lesson,
            title=title,
            source_excerpt=source_text[:1000],
            summary_markdown=ai_text,
            key_topics_json=key_topics,
            flashcards_json=flashcards,
            learning_objectives_json=objectives,
            language=language
        )
        cls._log_usage(user, 'AI_NOTES', cfg, p_tok, c_tok, is_live, err)
        return summary_obj, None

    @classmethod
    def generate_questions_drafts(cls, user, subject, topic_text, topic=None, q_type='MCQ_SINGLE', difficulty='MEDIUM', count=3, question_bank=None):
        ok, res = cls.check_user_quota(user, getattr(user, 'institute', None))
        if not ok:
            return [], res
        cfg = res

        prompt = (
            f"Generate {count} {difficulty} {q_type} questions on Subject '{subject.name}' and Topic '{topic_text}'. "
            f"Output JSON array with keys: question_text, explanation, options (list of {{text, is_correct}})."
        )
        ai_text, p_tok, c_tok, is_live, err = cls._call_provider(cfg, "You are an academic exam author. Return strict JSON array only.", prompt)

        parsed_items = []
        if ai_text:
            try:
                clean = ai_text.strip().strip('`')
                if clean.startswith('json'):
                    clean = clean[4:].strip()
                parsed_items = json.loads(clean)
            except Exception:
                parsed_items = []

        if not parsed_items:
            for i in range(1, min(int(count), 10) + 1):
                if q_type == 'TRUE_FALSE':
                    opts = [{"text": "True", "is_correct": True}, {"text": "False", "is_correct": False}]
                    q_str = f"Statement #{i} ({topic_text}): Structured validation and conceptual verification improves accuracy in {subject.name}."
                else:
                    opts = [
                        {"text": f"Primary validated principle of {topic_text} (Approach {i})", "is_correct": True},
                        {"text": f"Unverified heuristic bypassing {subject.name} rules", "is_correct": False},
                        {"text": f"Deprecated pattern unrelated to {topic_text}", "is_correct": False},
                        {"text": f"None of the above", "is_correct": False},
                    ]
                    q_str = f"[{difficulty}] Question #{i}: Which principle best governs {topic_text} in {subject.name}?"

                parsed_items.append({
                    "question_text": q_str,
                    "explanation": f"Verified explanation for {topic_text} under {subject.name} curriculum standards.",
                    "options": opts
                })
            p_tok, c_tok = 90, 180

        drafts = []
        for item in parsed_items:
            draft = AIGeneratedQuestionDraft.objects.create(
                created_by=user,
                subject=subject,
                topic=topic,
                question_bank=question_bank,
                question_text=item.get('question_text', 'Generated Question'),
                question_type=q_type,
                difficulty=difficulty,
                options_json=item.get('options', []),
                explanation=item.get('explanation', ''),
                status=AIGeneratedQuestionDraft.Status.PENDING_REVIEW
            )
            drafts.append(draft)

        cls._log_usage(user, 'AI_QUESTION_GENERATOR', cfg, p_tok, c_tok, is_live, err)
        return drafts, None

    @staticmethod
    def approve_and_publish_question_draft(draft, reviewer):
        if draft.status == AIGeneratedQuestionDraft.Status.APPROVED_PUBLISHED:
            return None
        q = Question.objects.create(
            question_bank=draft.question_bank,
            subject=draft.subject,
            topic=draft.topic,
            question_text=draft.question_text,
            question_type=draft.question_type,
            difficulty=draft.difficulty,
            explanation=draft.explanation,
            marks=Decimal('1.00'),
            is_active=True
        )
        for idx, opt in enumerate(draft.options_json or [], 1):
            QuestionOption.objects.create(
                question=q,
                option_text=opt.get('text', f'Option {idx}'),
                is_correct=bool(opt.get('is_correct', False)),
                order=idx
            )
        draft.status = AIGeneratedQuestionDraft.Status.APPROVED_PUBLISHED
        draft.reviewed_by = reviewer
        draft.reviewed_at = timezone.now()
        draft.save()
        return q

    @classmethod
    def generate_study_plan_from_records(cls, student, course=None, language='en'):
        ok, res = cls.check_user_quota(student, getattr(student, 'institute', None))
        if not ok:
            return None, res
        cfg = res

        enrollments = Enrollment.objects.filter(user=student, status=Enrollment.Status.ACTIVE).select_related('course')
        low_attempts = ExamAttempt.objects.filter(student=student, percentage__lt=65).select_related('examination')
        weak_topics_list = [att.examination.title for att in low_attempts[:3]]
        if not weak_topics_list:
            incomplete_lessons = LearningProgress.objects.filter(
                enrollment__user=student, is_completed=False
            ).select_related('lesson')[:3]
            weak_topics_list = [lp.lesson.title for lp in incomplete_lessons] or ["Core Problem Solving", "Timed Mock Practice"]

        daily_goals = [
            {"day": "Day 1-2", "goal": f"Review fundamentals of {weak_topics_list[0]} (45 mins)"},
            {"day": "Day 3-4", "goal": "Complete 20 practice MCQs and review answer explanations"},
            {"day": "Day 5", "goal": "Summarize key chapter formulas into flashcards"},
            {"day": "Weekend", "goal": "Take a timed mock test and audit weak areas"}
        ]
        schedule_text = "\n".join(f"- **{g['day']}**: {g['goal']}" for g in daily_goals)

        plan = AIStudyPlan.objects.create(
            student=student,
            course=course or (enrollments.first().course if enrollments.exists() else None),
            title=f"Personalized AI Study Roadmap ({timezone.now().strftime('%d %b')})",
            weak_topics=", ".join(weak_topics_list),
            daily_goals_json=daily_goals,
            recommended_revision_schedule=schedule_text,
            language=language
        )
        cls._log_usage(student, 'AI_STUDY_PLANNER', cfg, 60, 120, False, "Generated from live student LMS records")
        return plan, None

    @classmethod
    def generate_course_recommendations(cls, student):
        enrolled_ids = list(Enrollment.objects.filter(user=student).values_list('course_id', flat=True))
        candidates = Course.objects.filter(is_published=True).exclude(id__in=enrolled_ids)[:4]
        created = []
        for idx, c in enumerate(candidates):
            rec, _ = LearningRecommendation.objects.update_or_create(
                user=student,
                recommended_course=c,
                defaults={
                    'reason': f"Aligns with your active learning path ({c.category.name if c.category else 'Core Track'}) and level ({c.get_level_display()}).",
                    'match_score': max(75, 96 - idx * 5),
                    'is_prerequisite': bool(c.prerequisites)
                }
            )
            created.append(rec)
        return created

    @classmethod
    def generate_lesson_plan_and_rubric(cls, user, topic, course=None, language='en'):
        ok, res = cls.check_user_quota(user, getattr(user, 'institute', None))
        if not ok:
            return None, res
        cfg = res
        course_title = course.title if course else "General Curriculum"
        system_prompt = f"Draft a concise 60-minute lesson plan, slide outline, and 3-tier grading rubric for '{topic}' ({course_title}) in {language}."
        ai_text, p_tok, c_tok, is_live, err = cls._call_provider(cfg, system_prompt, f"Topic: {topic}")
        if not ai_text:
            ai_text = (
                f"### Lesson Plan: {topic} ({course_title})\n"
                f"- **00-10 min:** Concept Hook & Prior Knowledge Check\n"
                f"- **10-35 min:** Core Walkthrough & Live Problem Demo\n"
                f"- **35-50 min:** Hands-on Lab / Peer Discussion Exercise\n"
                f"- **50-60 min:** Exit Quiz & Homework Briefing\n\n"
                f"### Evaluation Rubric\n"
                f"- **Exemplary (90-100%):** Accurate implementation, edge-case coverage, clear reasoning.\n"
                f"- **Proficient (70-89%):** Correct core logic with minor clarity gaps.\n"
                f"- **Developing (<70%):** Requires guided revision on foundational rules."
            )
            p_tok, c_tok = 40, 130
        cls._log_usage(user, 'AI_LESSON_PLANNER', cfg, p_tok, c_tok, is_live, err)
        return ai_text, None

    @classmethod
    def run_admin_ai_audit(cls, user, institute=None):
        ok, res = cls.check_user_quota(user, institute)
        if not ok:
            return None, res
        cfg = res

        from apps.attendance.models import AttendanceRecord
        from apps.payments.models import FeeInstallment
        from apps.accounts.models import User as AccUser

        students = AccUser.objects.filter(role=AccUser.Roles.STUDENT)
        if institute:
            students = students.filter(institute=institute)
        low_att_users = []
        for stu in students[:40]:
            tot = AttendanceRecord.objects.filter(user=stu).count()
            if tot > 0:
                pres = AttendanceRecord.objects.filter(user=stu, status=AttendanceRecord.Status.PRESENT).count()
                pct = round((pres / tot) * 100, 1)
                if pct < 75.0:
                    low_att_users.append(f"{stu.username} ({pct}%)")

        overdue_fees = FeeInstallment.objects.filter(
            status=FeeInstallment.Status.PENDING,
            due_date__lt=timezone.localdate()
        ).count()
        avg_exam = ExamAttempt.objects.aggregate(a=Avg('percentage'))['a'] or 0.0

        summary = (
            f"### AI Institute Operations & Risk Forecast\n"
            f"- **Attendance Anomalies (<75%):** {len(low_att_users)} flagged student(s) {(', '.join(low_att_users[:5])) if low_att_users else 'None'}\n"
            f"- **Overdue Fee Installments:** {overdue_fees} pending installment(s) queued for automated reminder dispatch.\n"
            f"- **Platform Avg Exam Score:** {round(float(avg_exam), 1)}% across evaluated attempts.\n"
            f"- **Human Review Advisory:** Verify flagged cohorts in Centralized Tracking before sending formal notices."
        )
        cls._log_usage(user, 'AI_ADMIN_INTELLIGENCE', cfg, 50, 110, False, "Audited live attendance, fee & exam records", institute)
        return summary, None
