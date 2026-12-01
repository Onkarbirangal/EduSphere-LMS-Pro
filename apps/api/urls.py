from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from apps.api.views import (
    CourseViewSet, StudentViewSet, TeacherViewSet, EnrollmentViewSet,
    AttendanceViewSet, ExaminationViewSet, PaymentOrderViewSet, NotificationViewSet,
    api_me_view, api_reports_summary_view, api_docs_view
)

router = DefaultRouter()
router.register(r'courses', CourseViewSet, basename='api-courses')
router.register(r'students', StudentViewSet, basename='api-students')
router.register(r'teachers', TeacherViewSet, basename='api-teachers')
router.register(r'enrollments', EnrollmentViewSet, basename='api-enrollments')
router.register(r'attendance', AttendanceViewSet, basename='api-attendance')
router.register(r'examinations', ExaminationViewSet, basename='api-examinations')
router.register(r'payments', PaymentOrderViewSet, basename='api-payments')
router.register(r'notifications', NotificationViewSet, basename='api-notifications')

urlpatterns = [
    path('', include(router.urls)),
    path('auth/token/', TokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('auth/token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('me/', api_me_view, name='api_me'),
    path('reports/summary/', api_reports_summary_view, name='api_reports_summary'),
    path('docs/', api_docs_view, name='api_docs'),
]
