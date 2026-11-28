from io import BytesIO

from fastapi import HTTPException, status
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session

from app.models.session import ApplicationSession
from app.services.application_service import get_draft_or_404


def _pdf_safe_value(value: object) -> str:
    text = str(value)
    try:
        text.encode("cp1252")
        return text
    except UnicodeEncodeError:
        return "[Text not supported by the local PDF font]"


def generate_approved_draft_pdf(db: Session, session: ApplicationSession) -> BytesIO:
    draft = get_draft_or_404(db, session)
    if draft.approval_status != "approved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "approval_required",
                "message": "The draft must be approved before a PDF can be created.",
            },
        )
    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=A4)
    width, height = A4
    y = height - 60
    pdf.setTitle("FormAI savings account application draft")
    pdf.setFont("Helvetica-Bold", 17)
    pdf.drawString(48, y, "Savings Account Application Draft")
    y -= 26
    pdf.setFont("Helvetica", 9)
    pdf.drawString(48, y, "Prepared with FormAI. This is not a bank submission.")
    y -= 34
    pdf.setFont("Helvetica", 11)
    for label, value in draft.application_data.items():
        pdf.drawString(48, y, f"{label.replace('_', ' ').title()}:")
        pdf.drawString(205, y, _pdf_safe_value(value)[:70])
        y -= 23
        if y < 72:
            pdf.showPage()
            pdf.setFont("Helvetica", 11)
            y = height - 60
    pdf.setFont("Helvetica", 9)
    pdf.drawString(48, 42, "Prototype document — no account has been opened.")
    pdf.save()
    output.seek(0)
    return output
