import re
import unicodedata
from datetime import date

from app.schemas.conversation import ExtractedField, ProviderConversationResult
from app.schemas.form_fields import APPLICATION_FIELDS

_FIELD_ORDER = [field.id for field in APPLICATION_FIELDS]
_MOBILE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9][\d\s-]{8,14}\d(?!\d)")
_DATE = re.compile(r"(?<!\d)(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})(?!\d)")
_DATE_ISO = re.compile(r"(?<!\d)(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)")
_NAME_PATTERNS = {
    "en": re.compile(r"\b(?:my name is|i am|i'm)\s+([^,.!?]+)", re.IGNORECASE),
    "hi": re.compile(r"(?:मेरा नाम|मैं)\s+([^,.!?।]+?)(?:\s+है|[।,.!?]|$)"),
    "ta": re.compile(r"(?:என் பெயர்|நான்)\s+([^,.!?।]+?)(?:\s+என்று|[।,.!?]|$)"),
    "ml": re.compile(r"(?:എന്റെ പേര്|ഞാൻ)\s+([^,.!?।]+?)(?:\s+ആണ്|[।,.!?]|$)"),
    "te": re.compile(r"(?:నా పేరు|నేను)\s+([^,.!?।]+?)(?:\s+అని|[।,.!?]|$)"),
}
_FARMER_TERMS = {
    "en": ("farmer", "farming", "agriculture"),
    "hi": ("किसान", "खेती", "कृषक"),
    "ta": ("விவசாயி", "விவசாயம்"),
    "ml": ("കർഷകൻ", "കൃഷി", "കർഷക"),
    "te": ("రైతు", "వ్యవసాయం"),
}
_SAVINGS_TERMS = {
    "en": ("savings", "save account"),
    "hi": ("बचत", "सेविंग"),
    "ta": ("சேமிப்பு",),
    "ml": ("സേവിംഗ്സ്", "സമ്പാദ്യ"),
    "te": ("పొదుపు", "సేవింగ్స్"),
}
_FIELD_MARKERS = {
    "en": {
        "full_name": re.compile(r"(?:my\s+)?(?:full\s+)?name\s*(?:is|:)\s*", re.I),
        "date_of_birth": re.compile(
            r"(?:my\s+)?(?:date\s+of\s+birth|birth\s+date|dob)\s*(?:is|:)?\s*",
            re.I,
        ),
        "mobile_number": re.compile(
            r"(?:my\s+)?(?:mobile(?:\s+phone)?|phone|contact)\s*"
            r"(?:number|no\.?)?\s*(?:is|:)?\s*",
            re.I,
        ),
        "address": re.compile(
            r"(?:my\s+)?address\s*(?:is|:)?\s*|\bi\s+live\s+at\s+",
            re.I,
        ),
        "city": re.compile(
            r"(?:my\s+)?(?:city\s+or\s+town|city|town|village)\s*(?:is|:)?\s*"
            r"|\bi\s+live\s+in\s+",
            re.I,
        ),
        "state": re.compile(r"(?:my\s+)?state\s*(?:is|:)?\s*", re.I),
        "occupation": re.compile(
            r"(?:my\s+)?(?:occupation|profession|work)\s*(?:is|:)?\s*"
            r"|\bi\s+work\s+as\s+",
            re.I,
        ),
        "account_type": re.compile(
            r"(?:my\s+)?account\s+type\s*(?:is|:)?\s*", re.I
        ),
    },
    "hi": {
        "full_name": re.compile(r"(?:मेरा पूरा नाम|मेरा नाम)\s*(?:है)?\s*"),
        "date_of_birth": re.compile(r"(?:जन्मतिथि|जन्म की तारीख)\s*(?:है)?\s*"),
        "mobile_number": re.compile(r"(?:मोबाइल नंबर|फोन नंबर)\s*(?:है)?\s*"),
        "address": re.compile(r"(?:मेरा पता|पता)\s*(?:है)?\s*"),
        "city": re.compile(r"(?:शहर|गाँव|गांव)\s*(?:है)?\s*"),
        "state": re.compile(r"(?:राज्य)\s*(?:है)?\s*"),
        "occupation": re.compile(r"(?:पेशा|काम)\s*(?:है)?\s*"),
        "account_type": re.compile(r"(?:खाते का प्रकार|खाता)\s*(?:है)?\s*"),
    },
    "ta": {
        "full_name": re.compile(r"(?:என் முழுப் பெயர்|என் பெயர்)\s*(?:என்பது)?\s*"),
        "date_of_birth": re.compile(r"(?:பிறந்த தேதி|பிறந்தநாள்)\s*(?:என்பது)?\s*"),
        "mobile_number": re.compile(r"(?:கைபேசி எண்|மொபைல் எண்)\s*(?:என்பது)?\s*"),
        "address": re.compile(r"(?:என் முகவரி|முகவரி)\s*(?:என்பது)?\s*"),
        "city": re.compile(r"(?:நகரம்|ஊர்|கிராமம்)\s*(?:என்பது)?\s*"),
        "state": re.compile(r"(?:மாநிலம்)\s*(?:என்பது)?\s*"),
        "occupation": re.compile(r"(?:தொழில்|வேலை)\s*(?:என்பது)?\s*"),
        "account_type": re.compile(r"(?:கணக்கு வகை|கணக்கு)\s*(?:என்பது)?\s*"),
    },
    "ml": {
        "full_name": re.compile(r"(?:എന്റെ പൂർണ്ണ പേര്|എന്റെ പേര്)\s*(?:ആണ്)?\s*"),
        "date_of_birth": re.compile(r"(?:ജനനത്തീയതി|ജനിച്ച തീയതി)\s*(?:ആണ്)?\s*"),
        "mobile_number": re.compile(r"(?:മൊബൈൽ നമ്പർ|ഫോൺ നമ്പർ)\s*(?:ആണ്)?\s*"),
        "address": re.compile(r"(?:എന്റെ വിലാസം|വിലാസം)\s*(?:ആണ്)?\s*"),
        "city": re.compile(r"(?:നഗരം|പട്ടണം|ഗ്രാമം)\s*(?:ആണ്)?\s*"),
        "state": re.compile(r"(?:സംസ്ഥാനം)\s*(?:ആണ്)?\s*"),
        "occupation": re.compile(r"(?:തൊഴിൽ|ജോലി)\s*(?:ആണ്)?\s*"),
        "account_type": re.compile(r"(?:അക്കൗണ്ട് തരം|അക്കൗണ്ട്)\s*(?:ആണ്)?\s*"),
    },
    "te": {
        "full_name": re.compile(r"(?:నా పూర్తి పేరు|నా పేరు)\s*(?:అని)?\s*"),
        "date_of_birth": re.compile(r"(?:పుట్టిన తేదీ|జన్మ తేదీ)\s*(?:అని)?\s*"),
        "mobile_number": re.compile(r"(?:మొబైల్ నంబర్|ఫోన్ నంబర్)\s*(?:అని)?\s*"),
        "address": re.compile(r"(?:నా చిరునామా|చిరునామా)\s*(?:అని)?\s*"),
        "city": re.compile(r"(?:నగరం|పట్టణం|గ్రామం)\s*(?:అని)?\s*"),
        "state": re.compile(r"(?:రాష్ట్రం)\s*(?:అని)?\s*"),
        "occupation": re.compile(r"(?:వృత్తి|పని)\s*(?:అని)?\s*"),
        "account_type": re.compile(r"(?:ఖాతా రకం|ఖాతా)\s*(?:అని)?\s*"),
    },
}
_DATE_WITH_SPACES = re.compile(
    r"(?<!\d)(\d{1,2})\s+(\d{1,2})\s+(\d{4})(?!\d)"
)
_AMBIGUOUS_VALUE = re.compile(r"\b(?:unclear|unknown|inaudible|not sure)\b|[?…]")

_QUESTIONS = {
    "en": {
        "full_name": "What is your full name?",
        "date_of_birth": "What is your date of birth? Please say day, month, and year.",
        "mobile_number": "What 10-digit mobile number would you like on the draft?",
        "address": "What is your home or village address?",
        "city": "Which town or village do you live in?",
        "state": "Which state do you live in?",
        "occupation": "What work do you do?",
        "account_type": "This demo prepares a savings-account draft only. Would you like to continue?",
    },
    "ta": {
        "full_name": "உங்கள் முழுப் பெயர் என்ன?",
        "date_of_birth": "உங்கள் பிறந்த தேதியை நாள், மாதம், ஆண்டு எனச் சொல்லுங்கள்.",
        "mobile_number": "வரைவில் சேர்க்க வேண்டிய 10 இலக்க கைபேசி எண் என்ன?",
        "address": "உங்கள் வீட்டு அல்லது கிராம முகவரி என்ன?",
        "city": "நீங்கள் எந்த நகரம் அல்லது கிராமத்தில் வசிக்கிறீர்கள்?",
        "state": "நீங்கள் எந்த மாநிலத்தில் வசிக்கிறீர்கள்?",
        "occupation": "நீங்கள் என்ன வேலை செய்கிறீர்கள்?",
        "account_type": "இந்த மாதிரி சேமிப்புக் கணக்கு வரைவையே தயாரிக்கும். தொடர விரும்புகிறீர்களா?",
    },
    "hi": {
        "full_name": "आपका पूरा नाम क्या है?",
        "date_of_birth": "अपनी जन्मतिथि दिन, महीना और साल बताइए।",
        "mobile_number": "मसौदे में जोड़ने के लिए आपका 10 अंकों का मोबाइल नंबर क्या है?",
        "address": "आपका घर या गाँव का पता क्या है?",
        "city": "आप किस शहर या गाँव में रहते हैं?",
        "state": "आप किस राज्य में रहते हैं?",
        "occupation": "आप क्या काम करते हैं?",
        "account_type": "यह डेमो केवल बचत खाते का मसौदा बनाता है। क्या आप आगे बढ़ना चाहते हैं?",
    },
    "ml": {
        "full_name": "നിങ്ങളുടെ മുഴുവൻ പേര് എന്താണ്?",
        "date_of_birth": "ജനനത്തീയതി ദിവസം, മാസം, വർഷം എന്ന ക്രമത്തിൽ പറയൂ.",
        "mobile_number": "കരടിൽ ചേർക്കേണ്ട 10 അക്ക മൊബൈൽ നമ്പർ എന്താണ്?",
        "address": "നിങ്ങളുടെ വീടിന്റെ അല്ലെങ്കിൽ ഗ്രാമത്തിന്റെ വിലാസം എന്താണ്?",
        "city": "നിങ്ങൾ ഏത് പട്ടണത്തിലോ ഗ്രാമത്തിലോ ആണ് താമസിക്കുന്നത്?",
        "state": "നിങ്ങൾ ഏത് സംസ്ഥാനത്താണ് താമസിക്കുന്നത്?",
        "occupation": "നിങ്ങൾ എന്ത് ജോലി ചെയ്യുന്നു?",
        "account_type": "ഈ ഡെമോ സേവിംഗ്സ് അക്കൗണ്ടിന്റെ കരട് മാത്രമേ തയ്യാറാക്കൂ. തുടരണമോ?",
    },
    "te": {
        "full_name": "మీ పూర్తి పేరు ఏమిటి?",
        "date_of_birth": "మీ పుట్టిన తేదీని రోజు, నెల, సంవత్సరం క్రమంలో చెప్పండి.",
        "mobile_number": "ముసాయిదాలో చేర్చాల్సిన 10 అంకెల మొబైల్ నంబర్ ఏమిటి?",
        "address": "మీ ఇంటి లేదా గ్రామ చిరునామా ఏమిటి?",
        "city": "మీరు ఏ పట్టణం లేదా గ్రామంలో నివసిస్తున్నారు?",
        "state": "మీరు ఏ రాష్ట్రంలో నివసిస్తున్నారు?",
        "occupation": "మీరు ఏ పని చేస్తారు?",
        "account_type": "ఈ డెమో పొదుపు ఖాతా ముసాయిదాను మాత్రమే తయారు చేస్తుంది. కొనసాగించాలా?",
    },
}

_THANKS = {
    "en": "Thank you. I noted that.",
    "ta": "நன்றி. இதைக் குறித்துக்கொண்டேன்.",
    "hi": "धन्यवाद। मैंने इसे लिख लिया है।",
    "ml": "നന്ദി. ഞാൻ ഇത് രേഖപ്പെടുത്തി.",
    "te": "ధన్యవాదాలు. నేను దీన్ని నమోదు చేశాను.",
}
_START_PROMPTS = {
    "en": "I can guide you one question at a time. I do not use AI in this demo.",
    "ta": "இந்த மாதிரியில் AI பயன்படுத்தப்படாது. ஒவ்வொரு கேள்வியாக வழிகாட்டுவேன்.",
    "hi": "इस डेमो में AI का उपयोग नहीं होता। मैं एक-एक सवाल पूछकर मदद करूँगा।",
    "ml": "ഈ ഡെമോയിൽ AI ഉപയോഗിക്കുന്നില്ല. ഓരോ ചോദ്യമായി ഞാൻ സഹായിക്കാം.",
    "te": "ఈ డెమోలో AI ఉపయోగించబడదు. ఒక్కో ప్రశ్నతో నేను సహాయం చేస్తాను.",
}
_YES_TERMS = {
    "en": ("yes", "okay", "ok", "continue", "sure"),
    "ta": ("ஆம்", "சரி", "தொடர"),
    "hi": ("हाँ", "हां", "ठीक", "जारी"),
    "ml": ("അതെ", "ശരി", "തുടര"),
    "te": ("అవును", "సరే", "కొనసాగ"),
}
_CORRECTION_TERMS = {
    "en": ("actually", "correction", "not correct", "change it", "no"),
    "ta": ("திருத்தம்", "தவறு", "மாற்று", "சரியில்லை", "இல்லை"),
    "hi": ("असल में", "गलत", "बदलें", "सही नाम", "नहीं"),
    "ml": ("തിരുത്ത്", "തെറ്റ്", "മാറ്റുക", "ശരിയല്ല", "അല്ല"),
    "te": ("సవరణ", "తప్పు", "మార్చు", "సరైంది కాదు", "కాదు"),
}
_CONFIRM_QUESTIONS = {
    "en": "I heard “{value}”. Is that correct? Say yes, or tell me the correction.",
    "ta": "“{value}” என்று கேட்டேன். இது சரியா? ஆம் என்று சொல்லுங்கள் அல்லது திருத்தத்தைச் சொல்லுங்கள்.",
    "hi": "मैंने “{value}” सुना। क्या यह सही है? हाँ कहें या सुधार बताएं।",
    "ml": "“{value}” എന്നാണ് ഞാൻ കേട്ടത്. ശരിയാണോ? അതെ എന്ന് പറയുക, അല്ലെങ്കിൽ തിരുത്തുക.",
    "te": "“{value}” అని విన్నాను. ఇది సరైనదా? అవును అని చెప్పండి లేదా సరిచెప్పండి.",
}
def _normalize_digits(value: str) -> str:
    return "".join(
        str(unicodedata.digit(character)) if character.isdigit() else character
        for character in value
    )


def _clean_labeled_value(value: str, language: str) -> str:
    cleaned = value.strip(" \t\r\n,;.!?।")
    cleaned = re.sub(r"^(?:and|then)\s+", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s+(?:and|then)$", "", cleaned, flags=re.IGNORECASE)
    endings = {
        "hi": r"\s+(?:है|हैं|हूँ)$",
        "ta": r"\s+(?:என்று|ஆகும்)$",
        "ml": r"\s+(?:ആണ്|ആകുന്നു)$",
        "te": r"\s+(?:అని|ఉంది)$",
    }
    if language in endings:
        cleaned = re.sub(endings[language], "", cleaned)
    return cleaned.strip()


def _date_value(value: str) -> str | None:
    normalized = _normalize_digits(value)
    match = _DATE_ISO.search(normalized)
    if match:
        year, month, day = (int(part) for part in match.groups())
    else:
        match = _DATE.search(normalized) or _DATE_WITH_SPACES.search(normalized)
        if not match:
            return None
        day, month, year = (int(part) for part in match.groups())
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return None


def _field_value(field_id: str, raw_value: str) -> tuple[str, bool]:
    if field_id == "date_of_birth":
        parsed_date = _date_value(raw_value)
        if parsed_date and not _AMBIGUOUS_VALUE.search(raw_value):
            return parsed_date, False
        return raw_value, True
    if field_id == "mobile_number":
        digits = re.sub(r"\D", "", _normalize_digits(raw_value))
        if len(digits) == 12 and digits.startswith("91"):
            digits = digits[2:]
        if (
            len(digits) == 10
            and digits[0] in "6789"
            and not _AMBIGUOUS_VALUE.search(raw_value)
        ):
            return digits, False
        return raw_value, True
    if field_id == "account_type":
        if any(term in raw_value.casefold() for term in _SAVINGS_TERMS["en"]):
            return "savings", False
        if any(
            term in raw_value.casefold()
            for language_terms in _SAVINGS_TERMS.values()
            for term in language_terms
        ):
            return "savings", False
        return raw_value, True
    if field_id == "full_name" and not raw_value:
        return raw_value, True
    return raw_value, bool(_AMBIGUOUS_VALUE.search(raw_value))


def _extract_labeled_fields(
    message: str,
    language: str,
    application_data: dict[str, object],
) -> list[ExtractedField]:
    markers = _FIELD_MARKERS.get(language, _FIELD_MARKERS["en"])
    matches: list[tuple[int, int, str]] = []
    for field_id, pattern in markers.items():
        match = pattern.search(message)
        if match:
            matches.append((match.start(), match.end(), field_id))

    account_marker_present = any(field_id == "account_type" for _, _, field_id in matches)
    if not account_marker_present:
        for language_terms in _SAVINGS_TERMS.values():
            for term in language_terms:
                match = re.search(re.escape(term), message, re.IGNORECASE)
                if match:
                    matches.append((match.start(), match.start(), "account_type"))
                    account_marker_present = True
                    break
            if account_marker_present:
                break

    matches.sort()
    extracted: list[ExtractedField] = []
    seen: set[str] = set()
    for index, (start, value_start, field_id) in enumerate(matches):
        if field_id in seen:
            continue
        next_start = next(
            (candidate[0] for candidate in matches[index + 1 :] if candidate[0] > value_start),
            len(message),
        )
        raw_value = _clean_labeled_value(message[value_start:next_start], language)
        if field_id == "occupation":
            raw_value = re.split(
                r"\b(?:i\s+(?:want|would\s+like)|i'd\s+like|i’d\s+like)\b.*$",
                raw_value,
                flags=re.IGNORECASE,
            )[0].strip(" \t\r\n,;.!?।")
        evidence = message[start:next_start].strip(" \t\r\n,;.!?।")
        if not raw_value or len(raw_value) > 240:
            continue

        value, needs_clarification = _field_value(field_id, raw_value)
        explicit_correction = any(
            term in message.casefold()
            for term in _CORRECTION_TERMS.get(language, _CORRECTION_TERMS["en"])
        )
        status = (
            "updated"
            if field_id in application_data and explicit_correction
            else "needs_confirmation"
            if needs_clarification
            else "new"
        )
        extracted.append(
            ExtractedField(
                field_name=field_id,
                value=value,
                confidence=0.4 if needs_clarification else 0.96,
                evidence=evidence,
                status=status,
                needs_clarification=needs_clarification,
            )
        )
        seen.add(field_id)
    return extracted


def _extract_value(field_id: str, message: str, language: str) -> tuple[str | None, str]:
    normalized = _normalize_digits(message).strip()
    if field_id == "full_name":
        match = _NAME_PATTERNS.get(language, _NAME_PATTERNS["en"]).search(message)
        if match:
            return match.group(1).strip(), match.group(0).strip()
    elif field_id == "date_of_birth":
        match = _DATE_ISO.search(normalized)
        if match:
            year, month, day = match.groups()
            return f"{int(year):04d}-{int(month):02d}-{int(day):02d}", match.group(0)
        match = _DATE.search(normalized)
        if match:
            day, month, year = match.groups()
            return f"{int(year):04d}-{int(month):02d}-{int(day):02d}", match.group(0)
    elif field_id == "mobile_number":
        match = _MOBILE.search(normalized)
        if match:
            digits = re.sub(r"\D", "", match.group(0))
            return digits[-10:], match.group(0)
    elif field_id == "occupation":
        if any(term in message.casefold() for term in _FARMER_TERMS.get(language, ())):
            return "Farmer", message.strip()
    elif field_id == "account_type":
        if any(term in message.casefold() for term in _SAVINGS_TERMS.get(language, ())):
            return "savings", message.strip()
        if any(term in message.casefold() for term in _YES_TERMS.get(language, ())):
            return "savings", message.strip()
    elif field_id in {"full_name", "address", "city", "state", "occupation"} and message.strip():
        return message.strip(), message.strip()

    return None, ""


def _strip_correction_prefix(message: str, language: str) -> str:
    terms = sorted(_CORRECTION_TERMS[language], key=len, reverse=True)
    pattern = re.compile(
        r"^\s*(?:" + "|".join(re.escape(term) for term in terms) + r")[\s,.:;—-]*",
        re.IGNORECASE,
    )
    return pattern.sub("", message, count=1).strip()


class DemoConversationProvider:
    mode = "demo"

    async def process_message(
        self,
        *,
        message: str,
        language: str,
        application_data: dict[str, object],
        missing_fields: list[str],
        needs_confirmation: list[str],
        conversation_history: list[dict[str, str]],
    ) -> ProviderConversationResult:
        locale = language if language in _QUESTIONS else "en"
        ordered_missing = [
            field_id
            for field_id in _FIELD_ORDER
            if field_id in missing_fields and not application_data.get(field_id)
        ]
        target = ordered_missing[0] if ordered_missing else None
        confirmation_target = next(
            (
                field_id
                for field_id in _FIELD_ORDER
                if field_id in needs_confirmation and application_data.get(field_id)
            ),
            None,
        )
        extracted_fields = _extract_labeled_fields(
            message,
            locale,
            application_data,
        )
        confirmed_fields: list[str] = []
        is_correction = any(
            term in message.casefold()
            for term in _CORRECTION_TERMS[locale]
        )
        is_affirmative = any(
            term in message.casefold()
            for term in _YES_TERMS[locale]
        )
        remaining = list(ordered_missing)

        if confirmation_target and not extracted_fields:
            if is_affirmative and not is_correction:
                confirmed_fields.append(confirmation_target)
                next_field = target
                response = (
                    f"{_THANKS[locale]} {_QUESTIONS[locale][next_field]}"
                    if next_field
                    else f"{_THANKS[locale]} Your required details are ready to review."
                )
                return ProviderConversationResult(
                    assistant_response=response,
                    confirmed_fields=confirmed_fields,
                    next_question=_QUESTIONS[locale][next_field] if next_field else None,
                    next_question_field=next_field,
                )
            if is_correction:
                corrected = _strip_correction_prefix(message, locale).strip(" ,.!?")
                value, evidence = _extract_value(
                    confirmation_target,
                    corrected,
                    locale,
                )
                if value is None and corrected and len(corrected) <= 240:
                    value, evidence = corrected, message.strip()
                if value and len(value) <= 240 and len(evidence) <= 500:
                    extracted_fields.append(
                        ExtractedField(
                            field_name=confirmation_target,
                            value=value,
                            confidence=0.96,
                            evidence=evidence or message.strip(),
                            status="updated",
                        )
                    )
                    response = _CONFIRM_QUESTIONS[locale].format(value=value)
                    return ProviderConversationResult(
                        assistant_response=response,
                        extracted_fields=extracted_fields,
                        next_question=response,
                        next_question_field=confirmation_target,
                    )
            current_value = str(application_data[confirmation_target])
            value_for_readback = (
                "your mobile number"
                if confirmation_target == "mobile_number"
                else current_value
            )
            response = _CONFIRM_QUESTIONS[locale].format(
                value=value_for_readback
            )
            return ProviderConversationResult(
                assistant_response=response,
                next_question=response,
                next_question_field=confirmation_target,
            )

        if target and not extracted_fields:
            value, evidence = _extract_value(target, message, locale)
            if (
                value is None
                and conversation_history
                and conversation_history[-1]["role"] == "assistant"
                and target in {"full_name", "address", "city", "state", "occupation"}
                and len(message.strip()) <= 240
            ):
                value, evidence = message.strip(), message.strip()
            if value and len(value) <= 240 and len(evidence) <= 500:
                extracted_fields.append(
                    ExtractedField(
                        field_name=target,
                        value=value,
                        confidence=0.96,
                        evidence=evidence,
                        status="new",
                    )
                )
                remaining = [field for field in ordered_missing if field != target]

        next_field = remaining[0] if remaining else None
        clarification_field = next(
            (field for field in extracted_fields if field.needs_clarification),
            None,
        )
        if clarification_field:
            response = _QUESTIONS[locale][clarification_field.field_name]
            next_question = response
            next_question_field = clarification_field.field_name
        elif extracted_fields:
            field = extracted_fields[0]
            value_for_readback = (
                "your mobile number"
                if field.field_name == "mobile_number"
                else field.value
            )
            response = _CONFIRM_QUESTIONS[locale].format(value=value_for_readback)
            next_question = response
            next_question_field = field.field_name
        elif next_field:
            response = f"{_THANKS[locale]} {_QUESTIONS[locale][next_field]}"
            next_question = _QUESTIONS[locale][next_field]
            next_question_field = next_field
        elif target:
            response = f"{_START_PROMPTS[locale]} {_QUESTIONS[locale][target]}"
            next_question = _QUESTIONS[locale][target]
            next_question_field = target
        else:
            response = f"{_THANKS[locale]} Your required details are ready to review."
            next_question = None
            next_question_field = None

        return ProviderConversationResult(
            assistant_response=response,
            extracted_fields=extracted_fields,
            next_question=next_question,
            next_question_field=next_question_field,
            confirmed_fields=confirmed_fields,
        )
