from django.urls import path
from apps.ai_assistant.views_v7 import (
    ai_super_admin_view, ai_knowledge_view, ai_agents_workspace_view,
    ai_export_conversation_view, ai_studio_view, ai_coding_lab_view,
    ai_voice_center_view
)

urlpatterns = [
    path('ai-admin/', ai_super_admin_view, name='ai_super_admin'),
    path('ai-knowledge/', ai_knowledge_view, name='ai_knowledge'),
    path('ai-agents/', ai_agents_workspace_view, name='ai_agents'),
    path('ai-agents/export/<int:conv_id>/', ai_export_conversation_view, name='ai_export_conversation'),
    path('ai-studio/', ai_studio_view, name='ai_studio'),
    path('ai-coding-lab/', ai_coding_lab_view, name='ai_coding_lab'),
    path('ai-voice/', ai_voice_center_view, name='ai_voice_center'),
]
