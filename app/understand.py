"""Rules layer: cheap, predictable reading of a customer message. 'unclear' goes to the LLM fallback."""
import datetime as dt, re

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def has(text, *phrases):
    """Latin phrases match whole words; Devanagari and Tamil match as substrings."""
    return any(re.search(rf"(?<![a-z]){re.escape(p)}(?![a-z])", text) if p.isascii() else p in text
               for p in phrases)


def pincode(text):
    m = re.findall(r"(?<!\d)\d{6}(?!\d)", text)
    return m[-1] if m else None


YES_CORE = {"yes", "haan", "han", "correct", "sahi", "bilkul", "ok", "okay", "theek", "हाँ", "हां", "सही", "ஆம்", "சரி"}
YES_EXTRA = {"ji", "hai", "please", "it", "is", "जी", "है"}


def is_yes(text):
    """Only when every word is agreement, so "ok but not tomorrow" is not a yes."""
    words = [w for w in re.split(r"[\s,.!।]+", text) if w]
    return any(w in YES_CORE for w in words) and all(w in YES_CORE | YES_EXTRA for w in words)


def understand(message):
    t = " ".join(message.lower().split())
    bare = t.strip(" .!।")
    # Opt-out first, but "stop wasting my time" is anger, not an opt-out.
    if bare in ("stop", "unsubscribe") or bare == "please stop" or has(t, "stop messaging", "stop bhejna", "stop sending", "msg mat karo", "message mat karo", "मैसेज मत भेजो", "संदेश मत भेजो",
                                               "message mat bhejo", "don't message me"):
        return {"intent": "opt_out"}
    if is_yes(t):
        return {"intent": "confirm"}
    if has(t, "discount", "refund", "cashback", "free", "छूट", "रिफंड", "தள்ளுபடி"):
        return {"intent": "asks_promise"}
    if has(t, "idiot", "idiots", "useless", "go to hell", "pagal", "bekaar", "बेकार", "பயனற்றவர்கள்"):
        return {"intent": "abuse"}
    if has(t, "pay later", "later pay", "baad mein pay", "baad me pay", "pay after", "बाद में भुगतान"):
        return {"intent": "pay_later"}
    pin = pincode(t)
    short_pin = re.search(r"(pin\s?code|pin|पिनकोड|பின்கோடு|landmark[^,]*,)\s*\d{5}(?!\d)", t)
    if pin or short_pin:
        return {"intent": "address", "pincode": pin}
    if has(t, "online", "upi", "prepaid", "ऑनलाइन", "ஆன்லைனில்"):
        return {"intent": "prepaid"}
    if not has(t, "cancel mat", "cancel nahi", "don't cancel", "do not cancel") and has(t, "never ordered", "don't want", "cancel", "return it", "order hi nahi", "nahi chahiye",
           "ऑर्डर नहीं", "नहीं चाहिए", "ஆர்டர் செய்யவில்லை", "வேண்டாம்"):
        return {"intent": "rto"}

    day = None
    if has(t, "day after tomorrow", "parso", "parson", "परसों", "நாளை மறுநாள்", "naalai marunaal"):
        day = 2
    elif has(t, "tomorrow", "kal", "कल", "நாளை", "naalai"):
        day = 1
    elif has(t, "today", "aaj", "आज", "இன்று"):
        day = 0
    slot = next((name for name, words in {
        "morning": ("morning", "subah", "सुबह", "காலை", "kaalai"),
        "afternoon": ("afternoon", "dopahar", "दोपहर", "மதியம்", "madhiyam"),
        "evening": ("evening", "shaam", "sham", "शाम", "மாலை", "maalai")}.items() if has(t, *words)), None)
    negated = has(t, "not", "don't", "nahi aana", "mat aana", "मत")
    if slot or (day is not None and has(t, "deliver", "come", "bhej", "भेज", "vaanga", "anuppunga")):
        if negated and not has(t, "ghar pe nahi"):
            return {"intent": "unclear"}
        return {"intent": "reattempt", "day_offset": day, "slot": slot}
    return {"intent": "unclear"}


def resolve_date(day_offset, now=None):
    """Return (date, problem). Never silently move a Sunday: ask the customer for another day."""
    today = (now or dt.datetime.now(IST)).astimezone(IST).date()
    date = today + dt.timedelta(days=day_offset)
    if date.weekday() == 6:
        return None, "sunday"
    if not 0 <= day_offset <= 3:
        return None, "out_of_range"
    return date.isoformat(), None
