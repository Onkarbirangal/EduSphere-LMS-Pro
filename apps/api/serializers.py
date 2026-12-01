from rest_framework import serializers
from apps.accounts.models import User
from apps.courses.models import Course, CourseCategory, LearningPath
from apps.enrollments.models import Enrollment
from apps.attendance.models import AttendanceRecord
from apps.examinations.models import Examination
from apps.payments.models import PaymentOrder
from apps.communication.models import Notification

class UserSerializer(serializers.ModelSerializer):
    role_display = serializers.CharField(source='get_role_display', read_only=True)
    institute_name = serializers.CharField(source='institute.name', read_only=True, default='Platform')

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'role', 'role_display', 'institute', 'institute_name', 'is_active', 'is_suspended']


class CourseCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = CourseCategory
        fields = ['id', 'name', 'slug', 'icon']


class CourseSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='category.name', read_only=True, default='General')
    instructor_name = serializers.CharField(source='instructor.get_full_name', read_only=True)
    institute_name = serializers.CharField(source='institute.name', read_only=True, default='Global')

    class Meta:
        model = Course
        fields = [
            'id', 'title', 'slug', 'category', 'category_name', 'instructor', 'instructor_name',
            'institute', 'institute_name', 'delivery_mode', 'level', 'language',
            'price', 'discounted_price', 'is_free', 'duration_hours', 'drip_enabled', 'is_published'
        ]


class EnrollmentSerializer(serializers.ModelSerializer):
    course_title = serializers.CharField(source='course.title', read_only=True)
    student_username = serializers.CharField(source='user.username', read_only=True)

    class Meta:
        model = Enrollment
        fields = ['id', 'user', 'student_username', 'course', 'course_title', 'batch', 'status', 'completion_percentage', 'enrollment_date', 'expires_at']


class AttendanceSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)

    class Meta:
        model = AttendanceRecord
        fields = ['id', 'user', 'username', 'user_type', 'mode', 'status', 'date', 'course', 'batch', 'verification_method']


class ExaminationSerializer(serializers.ModelSerializer):
    course_title = serializers.CharField(source='course.title', read_only=True)

    class Meta:
        model = Examination
        fields = ['id', 'title', 'course', 'course_title', 'exam_type', 'total_marks', 'passing_marks', 'duration_minutes', 'start_time', 'end_time', 'is_published']


class PaymentOrderSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)

    class Meta:
        model = PaymentOrder
        fields = ['id', 'order_id', 'razorpay_order_id', 'user', 'username', 'purpose', 'course', 'amount', 'currency', 'status', 'created_at']


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ['id', 'title', 'message', 'notification_type', 'link_url', 'is_read', 'created_at']
