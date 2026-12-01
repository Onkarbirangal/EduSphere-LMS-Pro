from django.urls import path
from apps.campus_ops.views import (
    document_center_view, document_download_view,
    id_cards_portal_view, id_card_pdf_view, verify_id_card_view,
    ptm_portal_view, academic_promotion_view, scholarships_portal_view
)
from apps.campus_ops.views_erp_ext import (
    labs_portal_view, grievances_portal_view, procurement_portal_view,
    branding_studio_view, help_center_view, offline_fallback_view, pwa_sync_api
)
from apps.campus_ops.views_v6 import (
    university_governance_view, health_safety_view, facility_booking_view,
    sitemap_xml_view, robots_txt_view
)

urlpatterns = [
    path('campus-ops/documents/', document_center_view, name='document_center'),
    path('campus-ops/documents/<int:doc_id>/download/', document_download_view, name='document_download'),
    path('id-cards/', id_cards_portal_view, name='id_cards_portal'),
    path('id-cards/<int:card_id>/pdf/', id_card_pdf_view, name='id_card_pdf'),
    path('verify-id/', verify_id_card_view, name='verify_id_card'),
    path('verify-id/<uuid:qr_token>/', verify_id_card_view, name='verify_id_card_token'),
    path('ptm/', ptm_portal_view, name='ptm_portal'),
    path('academic-promotion/', academic_promotion_view, name='academic_promotion'),
    path('scholarships/', scholarships_portal_view, name='scholarships_portal'),
    path('labs/', labs_portal_view, name='labs_portal'),
    path('grievances/', grievances_portal_view, name='grievances_portal'),
    path('procurement/', procurement_portal_view, name='procurement_portal'),
    path('branding/', branding_studio_view, name='branding_studio'),
    path('help-center/', help_center_view, name='help_center'),
    path('offline/', offline_fallback_view, name='offline_fallback'),
    path('api/v1/pwa/sync/', pwa_sync_api, name='pwa_sync_api'),
    path('university/', university_governance_view, name='university_governance'),
    path('health-safety/', health_safety_view, name='health_safety'),
    path('facilities/', facility_booking_view, name='facility_booking'),
    path('sitemap.xml', sitemap_xml_view, name='sitemap_xml'),
    path('robots.txt', robots_txt_view, name='robots_txt'),
]
