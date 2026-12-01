import base64
import io
import qrcode
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.pdfgen import canvas


def generate_qr_data_uri(payload: str) -> str:
    """Generates a PNG base64 QR data URI using qrcode."""
    qr = qrcode.QRCode(version=1, box_size=5, border=2)
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    b64 = base64.b64encode(buf.getvalue()).decode('ascii')
    return f"data:image/png;base64,{b64}"


def build_id_card_pdf(card, institute=None) -> bytes:
    """Builds a clean printable ReportLab PDF for Student / Teacher / Staff ID Cards."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    width, height = letter

    inst_name = institute.name if institute else "EduSphere LMS Pro"
    cfg = getattr(institute, 'config', None) if institute else None
    brand_hex = getattr(cfg, 'primary_color', '#2563eb') or '#2563eb'

    # Card frame (centered ID card portrait block on page)
    card_x, card_y = 140, height - 420
    card_w, card_h = 330, 320

    c.setStrokeColor(colors.HexColor(brand_hex))
    c.setLineWidth(2)
    c.roundRect(card_x, card_y, card_w, card_h, 12, stroke=1, fill=0)

    # Header bar
    c.setFillColor(colors.HexColor(brand_hex))
    c.rect(card_x, card_y + card_h - 62, card_w, 62, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 14)
    c.drawCentredString(card_x + card_w / 2, card_y + card_h - 28, inst_name[:38])
    c.setFont("Helvetica", 9)
    c.drawCentredString(card_x + card_w / 2, card_y + card_h - 46, f"OFFICIAL {card.get_card_type_display().upper()}")

    # Holder details
    holder = card.user
    c.setFillColor(colors.HexColor("#0f172a"))
    c.setFont("Helvetica-Bold", 13)
    c.drawCentredString(card_x + card_w / 2, card_y + card_h - 95, holder.get_full_name() or holder.username)
    c.setFont("Helvetica", 9)
    c.setFillColor(colors.HexColor("#475569"))
    c.drawCentredString(card_x + card_w / 2, card_y + card_h - 112, f"{holder.get_role_display()} | {holder.email}")

    rows = [
        ("Card Number", card.card_number),
        ("Dept / Batch", card.department_or_batch or "General"),
        ("Blood Group", card.blood_group or "O+"),
        ("Emergency", card.emergency_contact or "On File"),
        ("Valid Until", str(card.valid_until or "Active")),
        ("QR Token", str(card.qr_token)),
    ]
    y_cursor = card_y + card_h - 145
    for label, val in rows:
        c.setFont("Helvetica-Bold", 9)
        c.setFillColor(colors.HexColor("#334155"))
        c.drawString(card_x + 24, y_cursor, f"{label}:")
        c.setFont("Helvetica", 9)
        c.setFillColor(colors.HexColor("#0f172a"))
        c.drawString(card_x + 110, y_cursor, str(val)[:36])
        y_cursor -= 22

    c.setFont("Helvetica-Oblique", 8)
    c.setFillColor(colors.HexColor("#64748b"))
    c.drawCentredString(card_x + card_w / 2, card_y + 18, "Verify online at /verify-id/<qr_token>/")

    c.showPage()
    c.save()
    buf.seek(0)
    return buf.getvalue()


def render_branded_email_html(subject: str, body_html: str, institute=None) -> str:
    """Renders tenant-branded transactional HTML email markup."""
    cfg = getattr(institute, 'config', None) if institute else None
    inst_name = institute.name if institute else "EduSphere LMS Pro"
    primary = getattr(cfg, 'primary_color', '#2563eb') or '#2563eb'
    footer = getattr(cfg, 'email_footer_text', 'Sent securely via EduSphere LMS Pro') or 'Sent securely via EduSphere LMS Pro'
    contact = getattr(cfg, 'contact_email', None) or (institute.email if institute else 'support@edusphere.pro')
    return (
        f"<div style='font-family:Inter,Arial,sans-serif;max-width:600px;margin:0 auto;border:1px solid #e2e8f0;border-radius:12px;overflow:hidden;'>"
        f"<div style='background:{primary};color:#ffffff;padding:20px 24px;'>"
        f"<h2 style='margin:0;font-size:18px;'>{inst_name}</h2>"
        f"<p style='margin:4px 0 0;font-size:13px;opacity:0.9;'>{subject}</p></div>"
        f"<div style='padding:24px;color:#0f172a;font-size:14px;line-height:1.6;'>{body_html}</div>"
        f"<div style='background:#f8fafc;padding:14px 24px;font-size:12px;color:#64748b;border-top:1px solid #e2e8f0;'>"
        f"{footer} &bull; Contact: {contact}</div></div>"
    )
