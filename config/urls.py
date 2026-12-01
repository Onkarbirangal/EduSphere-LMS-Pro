from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

from apps.portal.views import (
    home_view, course_catalog_view, course_detail_view,
    book_store_view, offline_centers_view, certificate_verification_view,
    login_view, register_view, logout_view, portal_dispatch, profile_view
)
from apps.portal.views_public import (
    about_view, programs_view, institutes_directory_view, faculty_directory_view,
    pricing_view, blog_view, contact_demo_view, register_institute_view,
    legal_privacy_view, legal_terms_view,
    health_check_view, robots_txt_view, sitemap_xml_view
)
from apps.portal.views_auth import (
    send_verification_email_view, verify_email_token_view,
    forgot_password_view, reset_password_confirm_view, verify_2fa_view
)
from apps.portal.views_admin import (
    admin_dashboard_view, admin_users_view, admin_courses_view,
    admin_institutes_view, admin_batches_view, admin_live_classes_view,
    admin_examinations_view, admin_attendance_view, admin_library_view,
    admin_payments_view, admin_certificates_view, admin_analytics_view,
    export_students_excel, export_revenue_excel
)
from apps.portal.views_teacher import (
    teacher_dashboard_view, teacher_courses_view, teacher_course_manage_view,
    teacher_live_classes_view, teacher_exams_view, teacher_assignments_view,
    teacher_attendance_view, teacher_materials_view
)
from apps.portal.views_student import (
    student_dashboard_view, student_my_courses_view, student_course_player_view,
    student_live_classes_view, student_live_room_view, student_exams_view,
    student_take_exam_view, exam_autosave_api, student_exam_result_view, student_assignments_view,
    student_materials_view, student_attendance_view, student_certificates_view,
    student_payments_view
)
from apps.portal.views_checkout import (
    checkout_course_view, verify_payment_view, download_invoice_view,
    parent_dashboard_view
)
from apps.scheduling.views import (
    master_calendar_view, calendar_events_feed, calendar_event_create_api,
    calendar_event_update_api, calendar_event_delete_api, calendar_export_ical
)
from apps.scheduling.views_tracking import (
    admin_tracking_dashboard_view, admin_class_sessions_view, admin_conflicts_view,
    teacher_schedule_dashboard_view
)
from apps.scheduling.views_tasks import tasks_list_view
from apps.scheduling.views_reports import (
    advanced_reports_dashboard_view, export_schedule_excel, export_academic_summary_pdf
)
from apps.scheduling.views_student_schedule import student_schedule_view
from apps.ai_assistant.views import ai_hub_view
from apps.portal.views_enterprise import (
    set_language_view, privacy_center_view, admin_control_center_view,
    system_health_view, razorpay_webhook_view, finance_dashboard_view,
    hr_dashboard_view, download_payslip_pdf_view, placement_portal_view,
    gamification_portal_view, messaging_hub_view, student_id_card_view,
    admissions_portal_view
)
from apps.portal.views_automation import automation_center_view
from apps.portal.views_integrations import integrations_center_view
from apps.portal.views_erp import (
    global_search_view, public_inquiry_view, admissions_crm_view,
    admission_offer_letter_pdf_view, transport_erp_view, hostel_erp_view,
    alumni_portal_view, events_portal_view, inventory_erp_view, exam_erp_view, book_cart_view
)

urlpatterns = [
    path('django-admin/', admin.site.urls),

    # Public Routes
    path('', home_view, name='home'),
    path('health/', health_check_view, name='health_check'),
    path('robots.txt', robots_txt_view, name='robots_txt'),
    path('sitemap.xml', sitemap_xml_view, name='sitemap_xml'),
    path('about/', about_view, name='about'),
    path('programs/', programs_view, name='programs'),
    path('institutes/', institutes_directory_view, name='institutes_directory'),
    path('faculty/', faculty_directory_view, name='faculty_directory'),
    path('pricing/', pricing_view, name='pricing'),
    path('blog/', blog_view, name='blog'),
    path('contact/', contact_demo_view, name='contact_demo'),
    path('register/institute/', register_institute_view, name='register_institute'),
    path('legal/privacy/', legal_privacy_view, name='legal_privacy'),
    path('legal/terms/', legal_terms_view, name='legal_terms'),
    path('courses/', course_catalog_view, name='course_catalog'),
    path('courses/<slug:slug>/', course_detail_view, name='course_detail'),
    path('library/store/', book_store_view, name='book_store'),
    path('offline-centers/', offline_centers_view, name='offline_centers'),
    path('certificates/verify/', certificate_verification_view, name='verify_certificate'),
    path('certificates/verify/<uuid:uuid_str>/', certificate_verification_view, name='verify_certificate_uuid'),

    # Checkout & Payment
    path('checkout/<slug:slug>/', checkout_course_view, name='checkout_course'),
    path('payments/verify/', verify_payment_view, name='verify_payment'),
    path('invoices/<str:invoice_number>/', download_invoice_view, name='view_invoice'),

    # Authentication & Profile
    path('login/', login_view, name='login'),
    path('login/verify-2fa/', verify_2fa_view, name='verify_2fa'),
    path('forgot-password/', forgot_password_view, name='forgot_password'),
    path('reset-password/<str:token>/', reset_password_confirm_view, name='reset_password_confirm'),
    path('verify-email/send/', send_verification_email_view, name='send_verification_email'),
    path('verify-email/<str:token>/', verify_email_token_view, name='verify_email_token'),
    path('register/', register_view, name='register'),
    path('logout/', logout_view, name='logout'),
    path('profile/', profile_view, name='profile'),
    path('portal/', portal_dispatch, name='portal_dispatch'),

    # Administrator Portal
    path('admin-portal/dashboard/', admin_dashboard_view, name='admin_dashboard'),
    path('admin-portal/users/', admin_users_view, name='admin_users'),
    path('admin-portal/courses/', admin_courses_view, name='admin_courses'),
    path('admin-portal/institutes/', admin_institutes_view, name='admin_institutes'),
    path('admin-portal/batches/', admin_batches_view, name='admin_batches'),
    path('admin-portal/live-classes/', admin_live_classes_view, name='admin_live_classes'),
    path('admin-portal/examinations/', admin_examinations_view, name='admin_examinations'),
    path('admin-portal/attendance/', admin_attendance_view, name='admin_attendance'),
    path('admin-portal/library/', admin_library_view, name='admin_library'),
    path('admin-portal/payments/', admin_payments_view, name='admin_payments'),
    path('admin-portal/certificates/', admin_certificates_view, name='admin_certificates'),
    path('admin-portal/analytics/', admin_analytics_view, name='admin_analytics'),
    path('admin-portal/export/students/', export_students_excel, name='export_students_excel'),
    path('admin-portal/export/revenue/', export_revenue_excel, name='export_revenue_excel'),

    # Teacher Portal
    path('teacher/dashboard/', teacher_dashboard_view, name='teacher_dashboard'),
    path('teacher/courses/', teacher_courses_view, name='teacher_courses'),
    path('teacher/courses/<int:course_id>/manage/', teacher_course_manage_view, name='teacher_course_manage'),
    path('teacher/live-classes/', teacher_live_classes_view, name='teacher_live_classes'),
    path('teacher/exams/', teacher_exams_view, name='teacher_exams'),
    path('teacher/assignments/', teacher_assignments_view, name='teacher_assignments'),
    path('teacher/attendance/', teacher_attendance_view, name='teacher_attendance'),
    path('teacher/materials/', teacher_materials_view, name='teacher_materials'),

    # Student Portal
    path('student/dashboard/', student_dashboard_view, name='student_dashboard'),
    path('student/courses/', student_my_courses_view, name='student_my_courses'),
    path('student/courses/<slug:slug>/learn/', student_course_player_view, name='student_course_player'),
    path('student/courses/<slug:slug>/learn/<int:lesson_id>/', student_course_player_view, name='student_course_player_lesson'),
    path('student/live-classes/', student_live_classes_view, name='student_live_classes'),
    path('student/live-room/<str:room_name>/', student_live_room_view, name='student_live_room'),
    path('student/exams/', student_exams_view, name='student_exams'),
    path('student/exams/<int:exam_id>/take/', student_take_exam_view, name='student_take_exam'),
    path('api/v1/exam/autosave/', exam_autosave_api, name='exam_autosave_api'),
    path('student/exams/result/<int:attempt_id>/', student_exam_result_view, name='student_exam_result'),
    path('student/assignments/', student_assignments_view, name='student_assignments'),
    path('student/materials/', student_materials_view, name='student_materials'),
    path('student/attendance/', student_attendance_view, name='student_attendance'),
    path('student/certificates/', student_certificates_view, name='student_certificates'),
    path('student/payments/', student_payments_view, name='student_payments'),

    # Parent Portal
    path('parent/dashboard/', parent_dashboard_view, name='parent_dashboard'),

    # Master Academic Calendar & Feeds
    path('calendar/', master_calendar_view, name='master_calendar'),
    path('api/calendar/events/', calendar_events_feed, name='calendar_events_feed'),
    path('api/calendar/events/create/', calendar_event_create_api, name='calendar_event_create_api'),
    path('api/calendar/events/<int:event_id>/update/', calendar_event_update_api, name='calendar_event_update_api'),
    path('api/calendar/events/<int:event_id>/delete/', calendar_event_delete_api, name='calendar_event_delete_api'),
    path('calendar/export/ical/', calendar_export_ical, name='calendar_export_ical'),

    # Advanced Tracking & Scheduling Portals
    path('admin-portal/tracking/', admin_tracking_dashboard_view, name='admin_tracking'),
    path('admin-portal/sessions/', admin_class_sessions_view, name='admin_class_sessions'),
    path('admin-portal/conflicts/', admin_conflicts_view, name='admin_conflicts'),
    path('admin-portal/reports/advanced/', advanced_reports_dashboard_view, name='admin_advanced_reports'),
    path('admin-portal/reports/export/pdf/', export_academic_summary_pdf, name='export_academic_pdf'),
    path('admin-portal/reports/export/excel/', export_schedule_excel, name='export_schedule_excel'),

    # Teacher Scheduling & Timetable
    path('teacher/schedule/', teacher_schedule_dashboard_view, name='teacher_schedule'),

    # Student Timetable & Study Goals
    path('student/schedule/', student_schedule_view, name='student_schedule'),

    # Task & Homework Management
    path('tasks/', tasks_list_view, name='tasks_list'),

    # =====================================================
    # ULTIMATE ENTERPRISE EDITION PORTALS & REST API v1
    # =====================================================
    path('ai-hub/', ai_hub_view, name='ai_hub'),
    path('automation-center/', automation_center_view, name='automation_center'),
    path('control-center/', admin_control_center_view, name='admin_control_center'),
    path('system-health/', system_health_view, name='system_health'),
    path('integrations/', integrations_center_view, name='integrations_center'),
    path('finance/', finance_dashboard_view, name='finance_dashboard'),
    path('payments/webhook/razorpay/', razorpay_webhook_view, name='razorpay_webhook'),
    path('hr/', hr_dashboard_view, name='hr_dashboard'),
    path('hr/payslip/<int:payroll_id>/pdf/', download_payslip_pdf_view, name='download_payslip_pdf'),
    path('placement/', placement_portal_view, name='placement_portal'),
    path('gamification/', gamification_portal_view, name='gamification_portal'),
    path('messages-hub/', messaging_hub_view, name='messaging_hub'),
    path('admissions/', admissions_portal_view, name='admissions_portal'),
    path('student/id-card/', student_id_card_view, name='student_id_card'),
    path('privacy/', privacy_center_view, name='privacy_center'),
    path('set-language/<str:lang_code>/', set_language_view, name='set_language'),

    # =====================================================
    # 2027 ULTIMATE ERP MODULES & WORKFLOWS
    # =====================================================
    path('search/', global_search_view, name='global_search'),
    path('admissions/inquiry/', public_inquiry_view, name='public_inquiry'),
    path('admissions/crm/', admissions_crm_view, name='admissions_crm'),
    path('admissions/<int:adm_id>/offer-letter/', admission_offer_letter_pdf_view, name='admission_offer_letter_pdf'),
    path('transport/', transport_erp_view, name='transport_erp'),
    path('hostel/', hostel_erp_view, name='hostel_erp'),
    path('alumni/', alumni_portal_view, name='alumni_portal'),
    path('events/', events_portal_view, name='events_portal'),
    path('inventory/', inventory_erp_view, name='inventory_erp'),
    path('exam-erp/', exam_erp_view, name='exam_erp'),
    path('library/cart/', book_cart_view, name='book_cart'),

    # Native Live Streaming & VOD Platform
    path('', include('apps.streaming.urls')),

    # Campus Operations ERP, ID Cards, Branding, Help Center & PWA Sync
    path('', include('apps.campus_ops.urls')),

    # Version 7.0 AI Intelligence Platform Workspace Routes
    path('', include('apps.ai_assistant.urls')),

    # Versioned REST API v1
    path('api/v1/', include('apps.api.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
