import io
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib import colors

def generate_payslip_pdf(payroll):
    buffer = io.BytesIO()
    p = canvas.Canvas(buffer, pagesize=A4)
    width, height = A4

    p.setFillColor(colors.HexColor("#1e3a8a"))
    p.rect(0, height - 90, width, 90, fill=True, stroke=False)
    p.setFillColor(colors.white)
    p.setFont("Helvetica-Bold", 20)
    p.drawString(40, height - 45, f"{payroll.institute.name} — OFFICIAL PAYSLIP")
    p.setFont("Helvetica", 11)
    p.drawString(40, height - 68, f"Pay Period: {payroll.month:02d}/{payroll.year}  |  Status: {payroll.get_status_display()}")

    p.setFillColor(colors.black)
    p.setFont("Helvetica-Bold", 12)
    p.drawString(40, height - 130, f"Employee: {payroll.employee.get_full_name() or payroll.employee.username}")
    p.setFont("Helvetica", 10)
    p.drawString(40, height - 148, f"Email: {payroll.employee.email}  |  Role: {payroll.employee.get_role_display()}")
    p.drawString(40, height - 166, f"Transaction Ref: {payroll.transaction_ref or 'Pending Disbursement'}")

    y = height - 220
    rows = [
        ("Earnings / Deductions", "Amount (INR)"),
        ("Basic Salary", f"Rs. {payroll.basic_pay:.2f}"),
        ("HRA & Allowances", f"Rs. {payroll.allowances:.2f}"),
        ("Performance Incentives", f"Rs. {payroll.incentives:.2f}"),
        ("Tax & Deductions", f"- Rs. {payroll.deductions:.2f}"),
        ("NET PAYABLE SALARY", f"Rs. {payroll.net_salary:.2f}"),
    ]
    for idx, (label, val) in enumerate(rows):
        if idx == 0:
            p.setFont("Helvetica-Bold", 11)
            p.setFillColor(colors.HexColor("#e2e8f0"))
            p.rect(40, y - 6, width - 80, 22, fill=True, stroke=False)
            p.setFillColor(colors.black)
        elif idx == len(rows) - 1:
            p.setFont("Helvetica-Bold", 12)
        else:
            p.setFont("Helvetica", 10)
        p.drawString(50, y, label)
        p.drawRightString(width - 50, y, val)
        y -= 28

    p.setFont("Helvetica-Oblique", 9)
    p.setFillColor(colors.grey)
    p.drawString(40, 40, "Generated electronically by EduSphere LMS Pro Ultimate Enterprise HR Engine.")
    p.showPage()
    p.save()
    buffer.seek(0)
    return buffer
