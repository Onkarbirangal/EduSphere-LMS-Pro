from rest_framework import viewsets, permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from django.shortcuts import render
from django.contrib.auth.decorators import login_required

from apps.accounts.models import User
from apps.accounts.tenant import scope_queryset_to_tenant
from apps.courses.models import Course
from apps.enrollments.models import Enrollment
from apps.attendance.models import AttendanceRecord
from apps.examinations.models import Examination
from apps.payments.models import PaymentOrder
from apps.communication.models import Notification
from apps.analytics.services import AnalyticsService

from apps.api.serializers import (
    UserSerializer, CourseSerializer, EnrollmentSerializer, AttendanceSerializer,
    ExaminationSerializer, PaymentOrderSerializer, NotificationSerializer
)
from apps.api.permissions import IsTenantAdminOrReadOnly, IsAdminOrCoordinator


class CourseViewSet(viewsets.ModelViewSet):
    serializer_class = CourseSerializer
    permission_classes = [IsTenantAdminOrReadOnly]
    filterset_fields = ['delivery_mode', 'level', 'language', 'is_free', 'is_published']
    search_fields = ['title', 'short_description']
    ordering_fields = ['created_at', 'price']

    def get_queryset(self):
        qs = Course.objects.select_related('category', 'instructor', 'institute').all()
        if not self.request.user.is_superadmin and getattr(self.request.user, 'institute_id', None):
            qs = qs.filter(institute_id=self.request.user.institute_id)
        return qs


class StudentViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = UserSerializer
    permission_classes = [IsAdminOrCoordinator]
    search_fields = ['username', 'email', 'first_name', 'last_name']

    def get_queryset(self):
        qs = User.objects.filter(role=User.Roles.STUDENT).select_related('institute')
        return scope_queryset_to_tenant(qs, self.request.user, 'institute')


class TeacherViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]
    search_fields = ['username', 'email', 'first_name', 'last_name']

    def get_queryset(self):
        qs = User.objects.filter(role__in=[User.Roles.TEACHER, User.Roles.ASSISTANT_TEACHER]).select_related('institute')
        return scope_queryset_to_tenant(qs, self.request.user, 'institute')


class EnrollmentViewSet(viewsets.ModelViewSet):
    serializer_class = EnrollmentSerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['status', 'course']

    def get_queryset(self):
        user = self.request.user
        qs = Enrollment.objects.select_related('user', 'course', 'batch')
        if user.is_superadmin:
            return qs
        if user.is_admin_or_staff and user.institute_id:
            return qs.filter(course__institute_id=user.institute_id)
        return qs.filter(user=user)


class AttendanceViewSet(viewsets.ModelViewSet):
    serializer_class = AttendanceSerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['status', 'mode', 'date', 'course']

    def get_queryset(self):
        user = self.request.user
        qs = AttendanceRecord.objects.select_related('user', 'course', 'batch')
        if user.is_superadmin:
            return qs
        if user.is_admin_or_staff and user.institute_id:
            return qs.filter(user__institute_id=user.institute_id)
        return qs.filter(user=user)


class ExaminationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ExaminationSerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['exam_type', 'is_published', 'course']

    def get_queryset(self):
        qs = Examination.objects.select_related('course').all()
        if not self.request.user.is_superadmin and getattr(self.request.user, 'institute_id', None):
            qs = qs.filter(course__institute_id=self.request.user.institute_id)
        return qs


class PaymentOrderViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = PaymentOrderSerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['status', 'purpose']

    def get_queryset(self):
        user = self.request.user
        qs = PaymentOrder.objects.select_related('user', 'course')
        if user.is_superadmin:
            return qs
        if user.is_admin_or_staff and user.institute_id:
            return qs.filter(user__institute_id=user.institute_id)
        return qs.filter(user=user)


class NotificationViewSet(viewsets.ModelViewSet):
    serializer_class = NotificationSerializer
    permission_classes = [permissions.IsAuthenticated]
    filterset_fields = ['is_read', 'notification_type']

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user)


@api_view(['GET'])
@permission_classes([permissions.IsAuthenticated])
def api_me_view(request):
    serializer = UserSerializer(request.user)
    return Response(serializer.data)


@api_view(['GET'])
@permission_classes([IsAdminOrCoordinator])
def api_reports_summary_view(request):
    stats = AnalyticsService.get_superadmin_dashboard_stats()
    return Response({'version': 'v1', 'metrics': stats})


@login_required
def api_docs_view(request):
    endpoints = [
        {'method': 'POST', 'path': '/api/v1/auth/token/', 'desc': 'Obtain JWT Access & Refresh Tokens'},
        {'method': 'POST', 'path': '/api/v1/auth/token/refresh/', 'desc': 'Refresh JWT Access Token'},
        {'method': 'GET', 'path': '/api/v1/me/', 'desc': 'Current authenticated user profile & tenant'},
        {'method': 'GET/POST', 'path': '/api/v1/courses/', 'desc': 'Paginated, filterable Course catalog & management'},
        {'method': 'GET', 'path': '/api/v1/students/', 'desc': 'Tenant-isolated Student directory'},
        {'method': 'GET', 'path': '/api/v1/teachers/', 'desc': 'Tenant-isolated Faculty directory'},
        {'method': 'GET/POST', 'path': '/api/v1/enrollments/', 'desc': 'Student enrollments & course progress'},
        {'method': 'GET/POST', 'path': '/api/v1/attendance/', 'desc': 'Online & offline attendance records'},
        {'method': 'GET', 'path': '/api/v1/examinations/', 'desc': 'Scheduled Online/Hybrid/Mock examinations'},
        {'method': 'GET', 'path': '/api/v1/payments/', 'desc': 'Verified Razorpay order history'},
        {'method': 'GET/PATCH', 'path': '/api/v1/notifications/', 'desc': 'User notification feed & read-state'},
        {'method': 'GET', 'path': '/api/v1/reports/summary/', 'desc': 'Executive BI metrics snapshot'},
    ]
    return render(request, 'enterprise/api_docs.html', {'active_menu': 'api_docs', 'endpoints': endpoints})
