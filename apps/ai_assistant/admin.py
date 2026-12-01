from django.contrib import admin
from apps.ai_assistant.models import (
    AIProviderConfig, AIConversation, AIMessage, AIUsageLog,
    AIStudyPlan, LearningRecommendation, AINotesSummary, AIGeneratedQuestionDraft,
    AIKnowledgeDocument, AIKnowledgeChunk, AIPromptTemplate, AIStudioDraft,
    CodingSandboxSubmission, VoicePracticeSession
)

for model_cls in (
    AIProviderConfig, AIConversation, AIMessage, AIUsageLog,
    AIStudyPlan, LearningRecommendation, AINotesSummary, AIGeneratedQuestionDraft,
    AIKnowledgeDocument, AIKnowledgeChunk, AIPromptTemplate, AIStudioDraft,
    CodingSandboxSubmission, VoicePracticeSession
):
    admin.site.register(model_cls)
