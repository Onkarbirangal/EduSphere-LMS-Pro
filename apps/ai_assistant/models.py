from django.db import models
from django.conf import settings
from apps.institutes.models import Institute
from apps.courses.models import Course, Lesson
from apps.examinations.models import Subject, Topic, QuestionBank

class AIProviderConfig(models.Model):
    class Provider(models.TextChoices):
        OPENAI_COMPATIBLE = 'OPENAI_COMPATIBLE', 'OpenAI / Compatible Endpoint'
        GEMINI = 'GEMINI', 'Google Gemini API'
        LOCAL_SMART = 'LOCAL_SMART', 'Built-in Offline Curriculum Engine'

    institute = models.OneToOneField(Institute, on_delete=models.CASCADE, null=True, blank=True, related_name='ai_config')
    provider = models.CharField(max_length=30, choices=Provider.choices, default=Provider.OPENAI_COMPATIBLE)
    model_name = models.CharField(max_length=100, default='gpt-4o-mini')
    endpoint_url = models.URLField(blank=True, null=True)
    # API keys come exclusively from server env vars (AI_API_KEY / OPENAI_API_KEY), never stored plain or exposed to browsers
    env_key_name = models.CharField(max_length=80, default='AI_API_KEY', help_text="Server environment variable key name")
    daily_user_quota = models.PositiveIntegerField(default=25)
    monthly_cost_cap_usd = models.DecimalField(max_digits=8, decimal_places=2, default=50.00)
    allow_student_tutor = models.BooleanField(default=True)
    allow_teacher_generator = models.BooleanField(default=True)
    safety_filter_enabled = models.BooleanField(default=True)
    allow_rag_external_providers = models.BooleanField(default=False, help_text="Authorize sending RAG excerpts to external LLM APIs")
    prompt_version = models.CharField(max_length=30, default='v7.0')
    voice_provider_mode = models.CharField(max_length=40, default='WEB_SPEECH_API')
    is_active = models.BooleanField(default=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"AI Config ({self.get_provider_display()} - {self.model_name})"


class AIConversation(models.Model):
    class Mode(models.TextChoices):
        TUTOR = 'TUTOR', 'AI Tutor'
        NOTES = 'NOTES', 'AI Notes & Flashcards'
        STUDY_PLAN = 'STUDY_PLAN', 'AI Study Planner'
        TEACHER_COPILOT = 'TEACHER_COPILOT', 'AI Teacher Assistant'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ai_conversations')
    institute = models.ForeignKey(Institute, on_delete=models.SET_NULL, null=True, blank=True)
    course = models.ForeignKey(Course, on_delete=models.SET_NULL, null=True, blank=True)
    mode = models.CharField(max_length=25, choices=Mode.choices, default=Mode.TUTOR)
    agent_type = models.CharField(max_length=30, default='STUDENT')
    language = models.CharField(max_length=10, choices=[('en', 'English'), ('mr', 'Marathi'), ('hi', 'Hindi')], default='en')
    title = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return f"[{self.mode}] {self.title} ({self.user.username})"


class AIMessage(models.Model):
    conversation = models.ForeignKey(AIConversation, on_delete=models.CASCADE, related_name='messages')
    role = models.CharField(max_length=15, choices=[('user', 'User'), ('assistant', 'AI Assistant')])
    content = models.TextField()
    tokens_used = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f"{self.role}: {self.content[:50]}"


class AIUsageLog(models.Model):
    class Status(models.TextChoices):
        SUCCESS = 'SUCCESS', 'Success (Live API)'
        FALLBACK = 'FALLBACK', 'Success (Curriculum Fallback)'
        FAILED = 'FAILED', 'API Failure'
        QUOTA_EXCEEDED = 'QUOTA_EXCEEDED', 'Quota Exceeded'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ai_usage_logs')
    institute = models.ForeignKey(Institute, on_delete=models.SET_NULL, null=True, blank=True)
    feature = models.CharField(max_length=50)
    provider = models.CharField(max_length=40, default='OPENAI_COMPATIBLE')
    model_name = models.CharField(max_length=100, default='gpt-4o-mini')
    prompt_tokens = models.PositiveIntegerField(default=0)
    completion_tokens = models.PositiveIntegerField(default=0)
    total_tokens = models.PositiveIntegerField(default=0)
    estimated_cost_usd = models.DecimalField(max_digits=8, decimal_places=5, default=0.00000)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SUCCESS)
    agent_type = models.CharField(max_length=30, default='STUDENT')
    feedback_rating = models.PositiveSmallIntegerField(blank=True, null=True, help_text="1=Negative, 5=Helpful")
    feedback_comment = models.CharField(max_length=255, blank=True, default='')
    source_citations_json = models.JSONField(default=list, blank=True)
    error_message = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} - {self.feature} ({self.total_tokens} tok, {self.status})"


class AIStudyPlan(models.Model):
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ai_study_plans')
    course = models.ForeignKey(Course, on_delete=models.SET_NULL, null=True, blank=True)
    title = models.CharField(max_length=255)
    weak_topics = models.TextField(help_text="Identified weak areas from exams & lesson progress")
    daily_goals_json = models.JSONField(default=list)
    recommended_revision_schedule = models.TextField()
    language = models.CharField(max_length=10, default='en')
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Study Plan for {self.student.username}: {self.title}"


class LearningRecommendation(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ai_recommendations')
    recommended_course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name='ai_recommendations')
    reason = models.TextField()
    match_score = models.PositiveIntegerField(default=85)
    is_prerequisite = models.BooleanField(default=False)
    is_dismissed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-match_score', '-created_at']

    def __str__(self):
        return f"Recommend {self.recommended_course.title} to {self.user.username} ({self.match_score}%)"


class AINotesSummary(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ai_notes_summaries')
    course = models.ForeignKey(Course, on_delete=models.SET_NULL, null=True, blank=True)
    lesson = models.ForeignKey(Lesson, on_delete=models.SET_NULL, null=True, blank=True)
    title = models.CharField(max_length=255)
    source_excerpt = models.TextField()
    summary_markdown = models.TextField()
    key_topics_json = models.JSONField(default=list)
    flashcards_json = models.JSONField(default=list)
    learning_objectives_json = models.JSONField(default=list)
    language = models.CharField(max_length=10, default='en')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"AI Notes: {self.title}"


class AIGeneratedQuestionDraft(models.Model):
    class Status(models.TextChoices):
        PENDING_REVIEW = 'PENDING_REVIEW', 'Pending Teacher Review'
        APPROVED_PUBLISHED = 'APPROVED_PUBLISHED', 'Approved & Published to Bank'
        REJECTED = 'REJECTED', 'Rejected'

    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ai_question_drafts')
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE)
    topic = models.ForeignKey(Topic, on_delete=models.SET_NULL, null=True, blank=True)
    question_bank = models.ForeignKey(QuestionBank, on_delete=models.SET_NULL, null=True, blank=True)

    question_text = models.TextField()
    question_type = models.CharField(max_length=20, default='MCQ_SINGLE')
    difficulty = models.CharField(max_length=15, default='MEDIUM')
    options_json = models.JSONField(default=list, help_text="List of {text, is_correct}")
    explanation = models.TextField(blank=True, null=True)

    status = models.CharField(max_length=25, choices=Status.choices, default=Status.PENDING_REVIEW)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_ai_questions')
    reviewed_at = models.DateTimeField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"[{self.get_status_display()}] {self.question_text[:60]}"


# ==========================================
# V7.0 RAG KNOWLEDGE BASE & VECTOR CHUNKS
# ==========================================
class AIKnowledgeDocument(models.Model):
    class Scope(models.TextChoices):
        INSTITUTE = 'INSTITUTE', 'Institute-Wide Authorized'
        COURSE = 'COURSE', 'Course-Specific Enrolled'
        STAFF_ONLY = 'STAFF_ONLY', 'Faculty & Admin Only'

    institute = models.ForeignKey(Institute, on_delete=models.CASCADE, related_name='ai_knowledge_docs')
    course = models.ForeignKey(Course, on_delete=models.SET_NULL, null=True, blank=True, related_name='ai_knowledge_docs')
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    title = models.CharField(max_length=220)
    doc_category = models.CharField(max_length=80, default='Syllabus / Notes')
    scope = models.CharField(max_length=20, choices=Scope.choices, default=Scope.INSTITUTE)
    document_file = models.FileField(upload_to='ai_knowledge/docs/', blank=True, null=True)
    extracted_text = models.TextField(blank=True, default='')
    version_number = models.PositiveIntegerField(default=1)
    chunk_count = models.PositiveIntegerField(default=0)
    is_indexed = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return f"{self.title} v{self.version_number} ({self.institute.code})"


class AIKnowledgeChunk(models.Model):
    document = models.ForeignKey(AIKnowledgeDocument, on_delete=models.CASCADE, related_name='chunks')
    institute = models.ForeignKey(Institute, on_delete=models.CASCADE)
    chunk_index = models.PositiveIntegerField(default=0)
    chunk_text = models.TextField()
    vector_json = models.JSONField(default=dict, help_text="Normalized term-frequency semantic vector")

    class Meta:
        ordering = ['document', 'chunk_index']

    def __str__(self):
        return f"{self.document.title} [Chunk #{self.chunk_index}]"


# ==========================================
# V7.0 PROMPT VERSIONS, CONTENT STUDIO, CODING LAB & VOICE
# ==========================================
class AIPromptTemplate(models.Model):
    agent_type = models.CharField(max_length=30, default='STUDENT')
    version_tag = models.CharField(max_length=30, default='v7.0')
    system_prompt = models.TextField()
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.agent_type} Prompt ({self.version_tag})"


class AIStudioDraft(models.Model):
    class ContentType(models.TextChoices):
        COURSE_OUTLINE = 'COURSE_OUTLINE', 'Course Outline'
        LESSON_PLAN = 'LESSON_PLAN', 'Complete Lesson Plan'
        PRESENTATION = 'PRESENTATION', 'Slide Presentation Script'
        STUDY_GUIDE = 'STUDY_GUIDE', 'Revision Study Guide'
        LAB_EXERCISE = 'LAB_EXERCISE', 'Practical / Lab Exercise'

    class Status(models.TextChoices):
        DRAFT = 'DRAFT', 'Draft (Human Review Required)'
        APPROVED = 'APPROVED', 'Approved by Teacher'
        PUBLISHED = 'PUBLISHED', 'Published to Course'

    institute = models.ForeignKey(Institute, on_delete=models.SET_NULL, null=True, blank=True)
    course = models.ForeignKey(Course, on_delete=models.SET_NULL, null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='ai_studio_drafts')
    content_type = models.CharField(max_length=25, choices=ContentType.choices, default=ContentType.LESSON_PLAN)
    title = models.CharField(max_length=220)
    body_markdown = models.TextField()
    version_number = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_ai_studio_drafts')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']


class CodingSandboxSubmission(models.Model):
    class Language(models.TextChoices):
        PYTHON = 'PYTHON', 'Python 3'
        SQL = 'SQL', 'SQL (SQLite Sandbox)'
        JAVASCRIPT = 'JAVASCRIPT', 'JavaScript'
        JAVA = 'JAVA', 'Java'
        C = 'C', 'C'
        CPP = 'CPP', 'C++'
        HTML_CSS = 'HTML_CSS', 'HTML / CSS'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='coding_submissions')
    language = models.CharField(max_length=20, choices=Language.choices, default=Language.PYTHON)
    problem_title = models.CharField(max_length=180, default='Algorithm & Logic Practice')
    source_code = models.TextField()
    execution_output = models.TextField(blank=True, default='')
    ai_review_feedback = models.TextField(blank=True, default='')
    passed_sandbox = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']


class VoicePracticeSession(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='voice_sessions')
    language = models.CharField(max_length=10, choices=[('en', 'English'), ('mr', 'Marathi'), ('hi', 'Hindi')], default='en')
    practice_mode = models.CharField(max_length=40, default='Speaking & Pronunciation')
    recording_consent = models.BooleanField(default=False)
    spoken_transcript = models.TextField()
    ai_coach_feedback = models.TextField(blank=True, default='')
    fluency_score = models.PositiveSmallIntegerField(default=85)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
