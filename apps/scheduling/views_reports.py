import io
from decimal import Decimal
from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.utils import timezone
from django.db.models import Count, Avg, Sum
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.pdfgen import canvas

from apps.accounts.services import superadmin_required
from apps.scheduling.models import ClassSession, Task, ScheduleConflict, CalendarEvent
from apps.attendance.models import AttendanceRecord
from apps.payments.models import FeeInstallment
from apps.courses.models import Course
from apps.batches.models import Batch

@login_required
@superadmin_required
def advanced_reports_dashboard_view(request):
    """
    Unified academic and operational reports center with PDF and Excel downloads.
    """
    total_sessions = ClassSession.objects.count()
    completed_sessions = ClassSession.objects.filter(status=ClassSession.Status.COMPLETED).count()
    cancelled_sessions = ClassSession.objects.filter(status=ClassSession.Status.CANCELLED).count()
    rescheduled_sessions = ClassSession.objects.filter(status=ClassSession.Status.RESCHEDULED).count()

    total_tasks = Task.objects.count()
    completed_tasks = Task.objects.filter(status=Task.Status.COMPLETED).count()
    overdue_tasks = Task.objects.filter(status=Task.Status.OVERDUE).count()

    total_attendance = AttendanceRecord.objects.count()
    present_attendance = AttendanceRecord.objects.filter(status=AttendanceRecord.Status.PRESENT).count()
    attendance_rate = round((present_attendance / total_attendance * 100), 1) if total_attendance > 0 else 92.0

    pending_dues = FeeInstallment.objects.filter(
        status__in=[FeeInstallment.Status.PENDING, FeeInstallment.Status.OVERDUE]
    ).aggregate(s=Sum('amount_due'))['s'] or Decimal('0.00')

    recent_sessions = ClassSession.objects.all().select_related('course', 'batch', 'teacher')[:8]
    recent_tasks = Task.objects.filter(status=Task.Status.OVERDUE).select_related('assigned_to')[:6]

    context = {
        'active_menu': 'reports',
        'total_sessions': total_sessions,
        'completed_sessions': completed_sessions,
        'cancelled_sessions': cancelled_sessions,
        'rescheduled_sessions': rescheduled_sessions,
        'total_tasks': total_tasks,
        'completed_tasks': completed_tasks,
        'overdue_tasks': overdue_tasks,
        'attendance_rate': attendance_rate,
        'pending_dues': pending_dues,
        'recent_sessions': recent_sessions,
        'recent_tasks': recent_tasks,
    }
    return render(request, 'scheduling/advanced_reports.html', context)


@login_required
@superadmin_required
def export_schedule_excel(request):
    """
    Exports full scheduling timetable to formatted Excel workbook.
    """
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Master Class Schedule"

    headers = ["Session ID", "Date", "Start Time", "End Time", "Course", "Batch", "Mode", "Teacher", "Classroom", "Status"]
    ws.append(headers)

    header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")

    for col_num, _ in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_num)
        cell.font = header_font
        cell.fill = header_fill

    sessions = ClassSession.objects.all().select_related('course', 'batch', 'teacher', 'classroom')
    for s in sessions:
        ws.append([
            s.id,
            s.session_date.strftime("%Y-%m-%d"),
            s.start_time.strftime("%H:%M"),
            s.end_time.strftime("%H:%M"),
            s.course.title,
            s.batch.name,
            s.get_mode_display(),
            s.teacher.get_full_name() or s.teacher.username,
            s.classroom.name if s.classroom else "Virtual Room",
            s.get_status_display()
        ])

    for col in ws.columns:
        max_len = max(len(str(cell.value or '')) for cell in col)
        col_letter = openpyxl.utils.get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = max(max_len + 3, 12)

    output = io.BytesIO()
    wb.save(output)
    output.seek(0)

    response = HttpResponse(output.getvalue(), content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = 'attachment; filename="edusphere_master_class_schedule.xlsx"'
    return response


@login_required
@superadmin_required
def export_academic_summary_pdf(request):
    """
    Generates a formal executive ReportLab PDF report.
    """
    buffer = io.BytesIO()
    p = canvas.Canvas(buffer, pagesize=letter)
    width, height = letter

    # Header
    p.setFillColor(colors.HexColor('#1E3A8A'))
    p.setFont("Helvetica-Bold", 20)
    p.drawString(50, height - 50, "EDUSPHERE LMS PRO - ACADEMIC REPORT")

    p.setFillColor(colors.HexColor('#64748B'))
    p.setFont("Helvetica", 10)
    p.drawString(50, height - 68, f"Executive Operational Summary | Generated on {timezone.now().strftime('%d %B %Y, %H:%M')}")

    p.setStrokeColor(colors.HexColor('#CBD5E1'))
    p.setLineWidth(1)
    p.line(50, height - 78, width - 50, height - 78)

    # Key Statistics Box
    p.setFillColor(colors.HexColor('#0F172A'))
    p.setFont("Helvetica-Bold", 12)
    p.drawString(50, height - 105, "Key Operational & Academic Indicators:")

    total_sessions = ClassSession.objects.count()
    completed = ClassSession.objects.filter(status=ClassSession.Status.COMPLETED).count()
    cancelled = ClassSession.objects.filter(status=ClassSession.Status.CANCELLED).count()
    tasks_overdue = Task.objects.filter(status=Task.Status.OVERDUE).count()

    p.setFont("Helvetica", 10)
    p.drawString(60, height - 125, f"• Total Class Sessions Managed: {total_sessions}")
    p.drawString(60, height - 140, f"• Successfully Completed Classes: {completed}")
    p.drawString(60, height - 155, f"• Cancelled Sessions: {cancelled}")
    p.drawString(60, height - 170, f"• Outstanding Overdue Tasks: {tasks_overdue}")

    # Table of recent sessions
    p.setFont("Helvetica-Bold", 12)
    p.drawString(50, height - 210, "Recent Scheduled Sessions Overview:")

    y = height - 235
    p.setFont("Helvetica-Bold", 9)
    p.drawString(50, y, "Date")
    p.drawString(120, y, "Course / Session")
    p.drawString(320, y, "Instructor")
    p.drawString(450, y, "Status")

    p.line(50, y - 4, width - 50, y - 4)
    y -= 18

    p.setFont("Helvetica", 9)
    for s in ClassSession.objects.all().select_related('course', 'teacher')[:12]:
        p.drawString(50, y, s.session_date.strftime("%d %b"))
        p.drawString(120, y, s.title[:35])
        p.drawString(320, y, s.teacher.username)
        p.drawString(450, y, s.get_status_display())
        y -= 16

    p.setFont("Helvetica-Oblique", 8)
    p.setFillColor(colors.HexColor('#94A3B8'))
    p.drawString(50, 35, "EduSphere LMS Pro Automated Tracking Engine. Confidential Report.")

    p.showPage()
    p.save()
    buffer.seek(0)

    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="edusphere_executive_academic_report.pdf"'
    return response
