from django.contrib import admin
from apps.campus_ops.models import (
    StudentDocument, DigitalIDCard, PTMAvailability, ParentTeacherMeeting,
    AcademicPromotionRecord, ScholarshipScheme, ScholarshipApplication,
    Laboratory, LabEquipment, LabSchedule, LabPracticalRecord, LabMaintenanceLog,
    GrievanceTicket, PurchaseRequest, PurchaseOrder, DeliveryRecord,
    VendorPayment, OfflineSyncNote, BlogPost, DemoRequest, InstituteOnboardingRequest,
    UniversityAffiliation, AcademicProgram, ResearchAndInternshipRecord,
    EmergencyContact, CounsellingAppointment, CampusIncidentReport,
    FacilityBooking, PartnerAPIKey, WebhookEndpoint, WebhookDeliveryLog
)

for model_cls in (
    StudentDocument, DigitalIDCard, PTMAvailability, ParentTeacherMeeting,
    AcademicPromotionRecord, ScholarshipScheme, ScholarshipApplication,
    Laboratory, LabEquipment, LabSchedule, LabPracticalRecord, LabMaintenanceLog,
    GrievanceTicket, PurchaseRequest, PurchaseOrder, DeliveryRecord,
    VendorPayment, OfflineSyncNote, BlogPost, DemoRequest, InstituteOnboardingRequest,
    UniversityAffiliation, AcademicProgram, ResearchAndInternshipRecord,
    EmergencyContact, CounsellingAppointment, CampusIncidentReport,
    FacilityBooking, PartnerAPIKey, WebhookEndpoint, WebhookDeliveryLog
):
    admin.site.register(model_cls)
