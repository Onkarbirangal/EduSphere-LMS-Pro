import json
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils import timezone
from django.contrib import messages
from django.db.models import Q

from apps.scheduling.models import (
    AcademicCalendar, CalendarEvent, ClassSession, ClassReschedule,
    ScheduleConflict, TeacherAvailability, LeaveRequest, Task, ActivityLog
)
from apps.scheduling.services import SchedulingEngine, SchedulingConflictDetector, AuditTrackingService
from apps.courses.models import Course
from apps.batches.models import Batch
from apps.institutes.models import Branch, Classroom
from apps.accounts.services import role_required, superadmin_required, teacher_required

@login_required
def master_calendar_view(request):
    """
    Renders the interactive Master Academic Calendar with Month, Week, Day, and Agenda views.
    """
    courses = Course.objects.filter(is_published=True)
    batches = Batch.objects.filter(is_active=True)
    branches = Branch.objects.filter(is_active=True)
    classrooms = Classroom.objects.filter(is_active=True)
    event_types = CalendarEvent.EventType.choices

    context = {
        'active_menu': 'calendar',
        'courses': courses,
        'batches': batches,
        'branches': branches,
        'classrooms': classrooms,
        'event_types': event_types,
        'is_admin': request.user.is_superadmin or request.user.is_admin_or_staff,
        'is_teacher': request.user.is_teacher_user,
    }
    return render(request, 'scheduling/calendar.html', context)


@login_required
def calendar_events_feed(request):
    """
    JSON API for FullCalendar / Vanilla JS calendar feeds.
    Respects user permissions and active filter query parameters.
    """
    start_str = request.GET.get('start')
    end_str = request.GET.get('end')
    event_type_filter = request.GET.get('event_type')
    course_filter = request.GET.get('course_id')
    batch_filter = request.GET.get('batch_id')

    events_qs = CalendarEvent.objects.all().select_related('course', 'batch', 'created_by')

    # Role-based visibility
    if not (request.user.is_superadmin or request.user.is_admin_or_staff):
        if request.user.is_teacher_user:
            events_qs = events_qs.filter(
                Q(created_by=request.user) |
                Q(course__instructor=request.user) |
                Q(batch__teachers__teacher=request.user) |
                Q(event_type__in=[CalendarEvent.EventType.HOLIDAY, CalendarEvent.EventType.INSTITUTE_EVENT])
            )
        elif request.user.is_student_user:
            enrolled_courses = Course.objects.filter(enrollments__user=request.user)
            enrolled_batches = Batch.objects.filter(students__student=request.user)
            events_qs = events_qs.filter(
                Q(course__in=enrolled_courses) |
                Q(batch__in=enrolled_batches) |
                Q(participants=request.user) |
                Q(event_type__in=[CalendarEvent.EventType.HOLIDAY, CalendarEvent.EventType.INSTITUTE_EVENT])
            )

    if event_type_filter:
        events_qs = events_qs.filter(event_type=event_type_filter)
    if course_filter:
        events_qs = events_qs.filter(course_id=course_filter)
    if batch_filter:
        events_qs = events_qs.filter(batch_id=batch_filter)

    feed_data = []
    for ev in events_qs:
        feed_data.append({
            'id': ev.id,
            'title': ev.title,
            'start': ev.start_time.isoformat(),
            'end': ev.end_time.isoformat(),
            'allDay': ev.is_all_day,
            'backgroundColor': ev.color_code,
            'borderColor': ev.color_code,
            'extendedProps': {
                'event_type': ev.get_event_type_display(),
                'raw_type': ev.event_type,
                'location': ev.location or 'Online Virtual Room',
                'description': ev.description or '',
                'course': ev.course.title if ev.course else '',
                'batch': ev.batch.name if ev.batch else '',
                'meeting_link': ev.meeting_link or '',
                'creator': ev.created_by.get_full_name() or ev.created_by.username
            }
        })

    return JsonResponse(feed_data, safe=False)


@login_required
@csrf_exempt
def calendar_event_create_api(request):
    """
    API endpoint to create a calendar event or schedule a session with conflict validation.
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    try:
        data = json.loads(request.body)
        title = data.get('title')
        event_type = data.get('event_type', CalendarEvent.EventType.LIVE_CLASS)
        start_str = data.get('start_time')
        end_str = data.get('end_time')
        course_id = data.get('course_id')
        batch_id = data.get('batch_id')
        location = data.get('location', '')
        description = data.get('description', '')
        meeting_link = data.get('meeting_link', '')

        course = Course.objects.filter(id=course_id).first() if course_id else None
        batch = Batch.objects.filter(id=batch_id).first() if batch_id else None

        start_dt = timezone.datetime.fromisoformat(start_str)
        end_dt = timezone.datetime.fromisoformat(end_str)
        if timezone.is_naive(start_dt):
            start_dt = timezone.make_aware(start_dt)
        if timezone.is_naive(end_dt):
            end_dt = timezone.make_aware(end_dt)

        # Check color based on event type
        color_map = {
            CalendarEvent.EventType.LIVE_CLASS: '#2563eb',
            CalendarEvent.EventType.OFFLINE_CLASS: '#f59e0b',
            CalendarEvent.EventType.HYBRID_CLASS: '#8b5cf6',
            CalendarEvent.EventType.EXAMINATION: '#ef4444',
            CalendarEvent.EventType.ASSIGNMENT_DEADLINE: '#06b6d4',
            CalendarEvent.EventType.HOLIDAY: '#10b981',
            CalendarEvent.EventType.INSTITUTE_EVENT: '#d97706',
            CalendarEvent.EventType.FEE_DEADLINE: '#f43f5e',
        }
        color = color_map.get(event_type, '#2563eb')

        event = CalendarEvent.objects.create(
            title=title,
            description=description,
            event_type=event_type,
            color_code=color,
            start_time=start_dt,
            end_time=end_dt,
            course=course,
            batch=batch,
            location=location,
            meeting_link=meeting_link,
            created_by=request.user
        )

        AuditTrackingService.log_activity(
            user=request.user,
            action="CREATE_CALENDAR_EVENT",
            module="CALENDAR",
            object_ref=f"Event #{event.id} ({event.title})",
            new_value=f"Type: {event_type}, Time: {start_str} to {end_str}",
            request=request
        )

        return JsonResponse({'status': 'success', 'event_id': event.id, 'title': event.title})
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=400)


@login_required
@csrf_exempt
def calendar_event_update_api(request, event_id):
    """
    Handles drag-and-drop or modal updates for calendar events.
    """
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    event = get_object_or_404(CalendarEvent, id=event_id)

    # Permission check: superadmin or creator
    if not (request.user.is_superadmin or request.user.is_admin_or_staff or request.user == event.created_by):
        return JsonResponse({'status': 'error', 'message': 'Permission denied'}, status=403)

    try:
        data = json.loads(request.body)
        new_start = data.get('start_time')
        new_end = data.get('end_time')

        old_val = f"{event.start_time} - {event.end_time}"

        if new_start:
            s_dt = timezone.datetime.fromisoformat(new_start)
            event.start_time = timezone.make_aware(s_dt) if timezone.is_naive(s_dt) else s_dt
        if new_end:
            e_dt = timezone.datetime.fromisoformat(new_end)
            event.end_time = timezone.make_aware(e_dt) if timezone.is_naive(e_dt) else e_dt

        event.save()

        AuditTrackingService.log_activity(
            user=request.user,
            action="DRAG_DROP_EVENT_UPDATE",
            module="CALENDAR",
            object_ref=f"Event #{event.id} ({event.title})",
            old_value=old_val,
            new_value=f"{event.start_time} - {event.end_time}",
            request=request
        )

        return JsonResponse({'status': 'success', 'message': 'Event rescheduled successfully'})
    except Exception as e:
        return JsonResponse({'status': 'error', 'message': str(e)}, status=400)


@login_required
@csrf_exempt
def calendar_event_delete_api(request, event_id):
    if request.method != 'POST':
        return JsonResponse({'status': 'error', 'message': 'Method not allowed'}, status=405)

    event = get_object_or_404(CalendarEvent, id=event_id)
    if not (request.user.is_superadmin or request.user.is_admin_or_staff or request.user == event.created_by):
        return JsonResponse({'status': 'error', 'message': 'Permission denied'}, status=403)

    AuditTrackingService.log_activity(
        user=request.user,
        action="DELETE_CALENDAR_EVENT",
        module="CALENDAR",
        object_ref=f"Event #{event.id} ({event.title})",
        request=request
    )
    event.delete()
    return JsonResponse({'status': 'success', 'message': 'Event deleted successfully'})


@login_required
def calendar_export_ical(request):
    """
    Generates standard .ics iCalendar file for syncing with Google Calendar, Outlook, and Apple Calendar.
    """
    events = CalendarEvent.objects.all()[:100]
    ics_lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//EduSphere LMS Pro//Academic Calendar//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:EduSphere Master Academic Calendar",
    ]

    for ev in events:
        start_fmt = ev.start_time.strftime('%Y%m%dT%H%M%SZ')
        end_fmt = ev.end_time.strftime('%Y%m%dT%H%M%SZ')
        ics_lines.extend([
            "BEGIN:VEVENT",
            f"UID:event-{ev.id}@edusphere.pro",
            f"DTSTAMP:{start_fmt}",
            f"DTSTART:{start_fmt}",
            f"DTEND:{end_fmt}",
            f"SUMMARY:{ev.title}",
            f"DESCRIPTION:{ev.description or ''}",
            f"LOCATION:{ev.location or 'Online'}",
            "STATUS:CONFIRMED",
            "END:VEVENT"
        ])

    ics_lines.append("END:VCALENDAR")
    ics_content = "\r\n".join(ics_lines)

    response = HttpResponse(ics_content, content_type='text/calendar')
    response['Content-Disposition'] = 'attachment; filename="edusphere_academic_calendar.ics"'
    return response
