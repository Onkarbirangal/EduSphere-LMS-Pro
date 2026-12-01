from decimal import Decimal
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import User, ParentStudentRelationship
from apps.institutes.models import Institute, TenantConfiguration
from apps.courses.models import Course, CourseCategory, Lesson
from apps.ai_assistant.models import (
    AIProviderConfig, AIConversation, AIUsageLog,
    AIKnowledgeDocument, AIKnowledgeChunk, AIPromptTemplate,
    AIStudioDraft, CodingSandboxSubmission, VoicePracticeSession
)
from apps.ai_assistant.rag_and_agents import RAGKnowledgeEngine, AIMultiAgentRouter


class EduSphereV7AITests(TestCase):
    def setUp(self):
        self.inst_a = Institute.objects.create(
            name='Institute Alpha', code='INST-A', slug='inst-a', email='a@edu.org', phone='9000000001', address='Pune'
        )
        self.inst_b = Institute.objects.create(
            name='Institute Beta', code='INST-B', slug='inst-b', email='b@edu.org', phone='9000000002', address='Mumbai'
        )
        TenantConfiguration.objects.create(institute=self.inst_a)
        TenantConfiguration.objects.create(institute=self.inst_b)
        self.cfg = AIProviderConfig.objects.create(
            provider=AIProviderConfig.Provider.LOCAL_SMART,
            model_name='gpt-4o-mini',
            daily_user_quota=20,
            monthly_cost_cap_usd=Decimal('50.00'),
        )

        self.superadmin = User.objects.create_user(username='v7_sa', password='Password123!', role=User.Roles.SUPER_ADMIN, institute=self.inst_a)
        self.teacher_a = User.objects.create_user(username='v7_tch_a', password='Password123!', role=User.Roles.TEACHER, institute=self.inst_a)
        self.student_a = User.objects.create_user(username='v7_stu_a', password='Password123!', role=User.Roles.STUDENT, institute=self.inst_a)
        self.student_b = User.objects.create_user(username='v7_stu_b', password='Password123!', role=User.Roles.STUDENT, institute=self.inst_b)
        self.parent_a = User.objects.create_user(username='v7_par_a', password='Password123!', role=User.Roles.PARENT, institute=self.inst_a)
        ParentStudentRelationship.objects.create(parent=self.parent_a, student=self.student_a, is_verified=True)

        self.cat = CourseCategory.objects.create(name='AI Engineering', slug='ai-eng')
        self.course_a = Course.objects.create(title='Algorithms V7', slug='algos-v7', category=self.cat, instructor=self.teacher_a, institute=self.inst_a, price=500, is_published=True)

    def test_ai_super_admin_permissions_prompt_and_cost_cap(self):
        # Students & Teachers cannot open /ai-admin/
        self.client.force_login(self.student_a)
        self.assertEqual(self.client.get('/ai-admin/').status_code, 302)
        self.client.force_login(self.teacher_a)
        self.assertEqual(self.client.get('/ai-admin/').status_code, 302)

        # SuperAdmin updates config & creates prompt template
        self.client.force_login(self.superadmin)
        self.assertEqual(self.client.get('/ai-admin/').status_code, 200)
        self.client.post('/ai-admin/', {
            'action': 'update_provider_config',
            'provider': AIProviderConfig.Provider.LOCAL_SMART,
            'model_name': 'gpt-4o-mini',
            'env_key_name': 'AI_API_KEY',
            'daily_user_quota': '15',
            'monthly_cost_cap_usd': '75.00',
            'prompt_version': 'v7.2',
            'allow_student_tutor': 'on',
            'allow_teacher_generator': 'on',
            'safety_filter_enabled': 'on',
            'is_active': 'on',
        })
        self.cfg.refresh_from_db()
        self.assertEqual(self.cfg.prompt_version, 'v7.2')
        self.assertEqual(self.cfg.monthly_cost_cap_usd, Decimal('75.00'))

        self.client.post('/ai-admin/', {
            'action': 'create_prompt_version',
            'agent_type': 'STUDENT',
            'version_tag': 'v7.2-stu',
            'system_prompt': 'Explain strictly using approved institute sources.',
        })
        self.assertTrue(AIPromptTemplate.objects.filter(version_tag='v7.2-stu', is_active=True).exists())

    def test_rag_tenant_isolation_staff_scope_reindex_and_delete(self):
        self.client.force_login(self.teacher_a)
        self.client.post('/ai-knowledge/', {
            'action': 'upload_knowledge_doc',
            'title': 'Quicksort Lecture Notes',
            'scope': AIKnowledgeDocument.Scope.INSTITUTE,
            'raw_text': 'Quicksort uses divide and conquer with median-of-three pivot selection for O(n log n) average runtime.',
        })
        self.client.post('/ai-knowledge/', {
            'action': 'upload_knowledge_doc',
            'title': 'Internal Grading Rubric Key',
            'scope': AIKnowledgeDocument.Scope.STAFF_ONLY,
            'raw_text': 'Confidential grading scale quicksort rubric secret answer key.',
        })
        pub_doc = AIKnowledgeDocument.objects.get(title='Quicksort Lecture Notes')
        self.assertGreaterEqual(pub_doc.chunk_count, 1)

        # Student A retrieves INSTITUTE doc, never STAFF_ONLY
        hits_a = RAGKnowledgeEngine.retrieve(self.student_a, 'quicksort pivot rubric answer key')
        titles_a = [h['title'] for h in hits_a]
        self.assertIn('Quicksort Lecture Notes', titles_a)
        self.assertNotIn('Internal Grading Rubric Key', titles_a)

        # Student B from another institute retrieves NOTHING from Institute A
        hits_b = RAGKnowledgeEngine.retrieve(self.student_b, 'quicksort pivot divide conquer')
        self.assertEqual(hits_b, [])

        # Re-index & delete cleanup
        self.client.post('/ai-knowledge/', {'action': 'reindex_doc', 'doc_id': pub_doc.id})
        pub_doc.refresh_from_db()
        self.assertEqual(pub_doc.version_number, 2)
        self.client.post('/ai-knowledge/', {'action': 'delete_doc', 'doc_id': pub_doc.id})
        self.assertEqual(AIKnowledgeChunk.objects.filter(document_id=pub_doc.id).count(), 0)

    def test_10_agents_permissions_parent_grounding_safety_feedback_and_export(self):
        # Student cannot invoke MANAGEMENT or EXAM agents directly
        conv_bad, msg_bad, _ = AIMultiAgentRouter.run_agent(self.student_a, 'MANAGEMENT', 'Show finance totals')
        self.assertIsNone(conv_bad)
        self.assertIn('Permission denied', msg_bad)

        # Safety redaction + Student Agent execution + Feedback + JSON Export
        self.client.force_login(self.student_a)
        conv, data, _ = AIMultiAgentRouter.run_agent(
            self.student_a, 'STUDENT', 'Explain binary search card 4111222233334444', language='mr'
        )
        self.assertIsNotNone(conv)
        first_msg = conv.messages.filter(role='user').first().content
        self.assertIn('[REDACTED_NUMBER]', first_msg)

        self.client.post('/ai-agents/', {'action': 'rate_feedback', 'usage_id': data['usage_id'], 'rating': '5', 'comment': 'Clear Marathi breakdown'})
        log = AIUsageLog.objects.get(id=data['usage_id'])
        self.assertEqual(log.feedback_rating, 5)

        exp = self.client.get(f'/ai-agents/export/{conv.id}/')
        self.assertEqual(exp.status_code, 200)
        self.assertEqual(exp['Content-Type'], 'application/json')

        # Parent Agent accesses ONLY linked child records
        p_conv, p_data, _ = AIMultiAgentRouter.run_agent(self.parent_a, 'PARENT', 'Summarize child progress')
        self.assertIsNotNone(p_conv)
        self.assertIn('v7_stu_a', p_data['reply'])
        self.assertNotIn('v7_stu_b', p_data['reply'])

        # Monthly Cost Cap blocks request when reached
        self.cfg.monthly_cost_cap_usd = Decimal('0.00')
        self.cfg.save(update_fields=['monthly_cost_cap_usd'])
        cap_conv, cap_msg, _ = AIMultiAgentRouter.run_agent(self.student_a, 'STUDENT', 'Test over cap')
        self.assertIsNone(cap_conv)
        self.assertIn('budget cap', cap_msg)

    def test_content_studio_approval_coding_sandbox_and_voice_consent(self):
        # 1. Content Studio human approval gate
        self.client.force_login(self.teacher_a)
        self.client.post('/ai-studio/', {
            'action': 'create_draft',
            'content_type': 'LESSON_PLAN',
            'course_id': self.course_a.id,
            'title': 'Dynamic Programming Essentials',
        })
        draft = AIStudioDraft.objects.get(title='Dynamic Programming Essentials')
        self.assertEqual(draft.status, AIStudioDraft.Status.DRAFT)
        self.assertFalse(Lesson.objects.filter(title='Dynamic Programming Essentials').exists())

        self.client.post('/ai-studio/', {'action': 'approve_publish', 'draft_id': draft.id})
        draft.refresh_from_db()
        self.assertEqual(draft.status, AIStudioDraft.Status.PUBLISHED)
        self.assertTrue(Lesson.objects.filter(title='Dynamic Programming Essentials', section__course=self.course_a).exists())

        # 2. Isolated Coding Sandbox (Python OK + dangerous import blocked + In-memory SQL OK)
        self.client.force_login(self.student_a)
        self.client.post('/ai-coding-lab/', {'language': 'PYTHON', 'problem_title': 'Multiply', 'source_code': 'print(6 * 7)'})
        py_ok = CodingSandboxSubmission.objects.first()
        self.assertTrue(py_ok.passed_sandbox)
        self.assertIn('42', py_ok.execution_output)

        self.client.post('/ai-coding-lab/', {'language': 'PYTHON', 'problem_title': 'Blocked OS', 'source_code': 'import os\nprint(os.listdir())'})
        py_bad = CodingSandboxSubmission.objects.first()
        self.assertFalse(py_bad.passed_sandbox)
        self.assertIn('blocked', py_bad.execution_output.lower())

        self.client.post('/ai-coding-lab/', {'language': 'SQL', 'problem_title': 'Top Student', 'source_code': 'SELECT name, score FROM students ORDER BY score DESC LIMIT 1;'})
        sql_ok = CodingSandboxSubmission.objects.first()
        self.assertTrue(sql_ok.passed_sandbox)
        self.assertIn('Aarav', sql_ok.execution_output)

        # 3. Voice Coach Consent Gate
        self.client.post('/ai-voice/', {'language': 'hi', 'practice_mode': 'Speaking', 'spoken_transcript': 'Namaste dosto aaj hum Python sikhenge'})
        self.assertEqual(VoicePracticeSession.objects.count(), 0)
        self.client.post('/ai-voice/', {'language': 'hi', 'practice_mode': 'Speaking', 'spoken_transcript': 'Namaste dosto aaj hum Python sikhenge', 'recording_consent': 'on'})
        self.assertEqual(VoicePracticeSession.objects.count(), 1)
