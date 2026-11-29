from io import BytesIO
from functools import lru_cache
from pathlib import Path
import textwrap

from fastapi import HTTPException, status
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from sqlalchemy.orm import Session

from app.models.session import ApplicationSession
from app.services.application_service import get_draft_or_404


_SCRIPT_FONT_FILES = {
    "hi": "NotoSansDevanagari-Regular.ttf",
    "ta": "NotoSansTamil-Regular.ttf",
    "ml": "NotoSansMalayalam-Regular.ttf",
    "te": "NotoSansTelugu-Regular.ttf",
}
_SCRIPT_RANGES = {
    "hi": (0x0900, 0x097F),
    "te": (0x0C00, 0x0C7F),
    "ta": (0x0B80, 0x0BFF),
    "ml": (0x0D00, 0x0D7F),
}
_LOCALIZED_PDF_COPY = {
    "en": {
        "title": "Savings Account Application Draft",
        "subtitle": "Prepared with FormAI. This is not a bank submission.",
        "footer": "Prototype document — no account has been opened.",
    },
    "ta": {
        "title": "சேமிப்புக் கணக்கு விண்ணப்ப வரைவு",
        "subtitle": "FormAI மூலம் தயாரிக்கப்பட்டது. இது வங்கி சமர்ப்பிப்பு அல்ல.",
        "footer": "மாதிரி ஆவணம் — கணக்கு திறக்கப்படவில்லை.",
    },
    "hi": {
        "title": "बचत खाता आवेदन का मसौदा",
        "subtitle": "FormAI से तैयार। यह बैंक में जमा नहीं किया गया है।",
        "footer": "प्रोटोटाइप दस्तावेज़ — कोई खाता नहीं खोला गया है।",
    },
    "ml": {
        "title": "സേവിംഗ്സ് അക്കൗണ്ട് അപേക്ഷാ കരട്",
        "subtitle": "FormAI തയ്യാറാക്കിയത്. ഇത് ബാങ്കിൽ സമർപ്പിച്ചതല്ല.",
        "footer": "മാതൃകാ രേഖ — അക്കൗണ്ട് തുറന്നിട്ടില്ല.",
    },
    "te": {
        "title": "పొదుపు ఖాతా దరఖాస్తు ముసాయిదా",
        "subtitle": "FormAIతో సిద్ధం చేసింది. ఇది బ్యాంకుకు సమర్పించినది కాదు.",
        "footer": "నమూనా పత్రం — ఖాతా తెరవబడలేదు.",
    },
}
_LOCALIZED_LABELS = {
    "ta": {
        "full_name": "முழுப் பெயர்",
        "date_of_birth": "பிறந்த தேதி",
        "mobile_number": "கைபேசி எண்",
        "address": "முகவரி",
        "city": "நகரம் அல்லது ஊர்",
        "state": "மாநிலம்",
        "occupation": "தொழில்",
        "account_type": "கணக்கு வகை",
    },
    "hi": {
        "full_name": "पूरा नाम",
        "date_of_birth": "जन्मतिथि",
        "mobile_number": "मोबाइल नंबर",
        "address": "पता",
        "city": "शहर या कस्बा",
        "state": "राज्य",
        "occupation": "काम",
        "account_type": "खाते का प्रकार",
    },
    "ml": {
        "full_name": "പൂർണ്ണ പേര്",
        "date_of_birth": "ജനനത്തീയതി",
        "mobile_number": "മൊബൈൽ നമ്പർ",
        "address": "വിലാസം",
        "city": "നഗരം അല്ലെങ്കിൽ പട്ടണം",
        "state": "സംസ്ഥാനം",
        "occupation": "തൊഴിൽ",
        "account_type": "അക്കൗണ്ട് തരം",
    },
    "te": {
        "full_name": "పూర్తి పేరు",
        "date_of_birth": "పుట్టిన తేదీ",
        "mobile_number": "మొబైల్ నంబర్",
        "address": "చిరునామా",
        "city": "నగరం లేదా పట్టణం",
        "state": "రాష్ట్రం",
        "occupation": "వృత్తి",
        "account_type": "ఖాతా రకం",
    },
}
_LATIN_FONT = "Helvetica"
_INDIC_FONT_NAMES = {language: f"FormAI-{language}" for language in _SCRIPT_FONT_FILES}


@lru_cache(maxsize=1)
def _register_indic_fonts() -> dict[str, str]:
    windows_font = Path("C:/Windows/Fonts/Nirmala.ttc")
    linux_font_root = Path("/usr/share/fonts/truetype/noto")
    registered: dict[str, str] = {}
    for language, filename in _SCRIPT_FONT_FILES.items():
        font_path = linux_font_root / filename
        if font_path.is_file():
            pdfmetrics.registerFont(
                TTFont(_INDIC_FONT_NAMES[language], str(font_path), shapable=True)
            )
            registered[language] = _INDIC_FONT_NAMES[language]
        elif windows_font.is_file():
            font_name = "FormAI-Nirmala"
            if font_name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(
                    TTFont(font_name, str(windows_font), subfontIndex=0, shapable=True)
                )
            registered[language] = font_name
    return registered


def _font_for_value(value: str) -> tuple[str, bool]:
    for language, (start, end) in _SCRIPT_RANGES.items():
        if any(start <= ord(character) <= end for character in value):
            font_name = _register_indic_fonts().get(language)
            if font_name is None:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={
                        "code": "unicode_font_unavailable",
                        "message": "A font for this language is not installed. The approved draft was not generated.",
                    },
                )
            return font_name, True
    return _LATIN_FONT, False


def _draw_text(
    pdf: canvas.Canvas,
    x: float,
    y: float,
    value: str,
    *,
    font_size: int,
    bold: bool = False,
) -> None:
    font_name, shaping = _font_for_value(value)
    if font_name == _LATIN_FONT and bold:
        font_name = "Helvetica-Bold"
    pdf.setFont(font_name, font_size)
    pdf.drawString(x, y, value, shaping=shaping)


def _wrap_value(value: str, font_name: str, *, max_width: float, font_size: int) -> list[str]:
    words = value.split()
    lines: list[str] = []
    current = ""
    for word in words or [value]:
        candidate = f"{current} {word}".strip()
        if pdfmetrics.stringWidth(candidate, font_name, font_size) <= max_width:
            current = candidate
            continue
        if current:
            lines.append(current)
        if pdfmetrics.stringWidth(word, font_name, font_size) <= max_width:
            current = word
            continue
        fragments = textwrap.wrap(word, width=48, break_long_words=True)
        lines.extend(fragments[:-1])
        current = fragments[-1] if fragments else ""
    if current:
        lines.append(current)
    return lines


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
    _, height = A4
    y = height - 60
    pdf.setTitle("FormAI savings account application draft")
    language = session.selected_language
    copy = _LOCALIZED_PDF_COPY.get(language, _LOCALIZED_PDF_COPY["en"])
    _draw_text(pdf, 48, y, copy["title"], font_size=16, bold=True)
    y -= 26
    _draw_text(pdf, 48, y, copy["subtitle"], font_size=9)
    y -= 34
    labels = _LOCALIZED_LABELS.get(language, {})
    for field_id, value in draft.application_data.items():
        label = labels.get(field_id, field_id.replace("_", " ").title())
        _draw_text(pdf, 48, y, f"{label}:", font_size=10, bold=True)
        y -= 16
        font_name, shaping = _font_for_value(str(value))
        pdf.setFont(font_name, 11)
        for line in _wrap_value(
            str(value),
            font_name,
            max_width=A4[0] - 96,
            font_size=11,
        ):
            pdf.drawString(48, y, line, shaping=shaping)
            y -= 16
            if y < 72:
                pdf.showPage()
                y = height - 60
                pdf.setFont(font_name, 11)
        y -= 8
        if y < 72:
            pdf.showPage()
            y = height - 60
    _draw_text(pdf, 48, 42, copy["footer"], font_size=9)
    pdf.save()
    output.seek(0)
    return output
