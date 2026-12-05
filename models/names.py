"""Builds a person's names from separate sign-up fields.

The sign-up form asks for first, middle, last name and suffix separately.
compose_names() validates each part and joins them into:
  - display name (users table):   "Juan Santos Dela Cruz Jr."
  - roster name (students table): "Dela Cruz, Juan S. Jr."  (class record order)
"""
import re

NAME_PART = re.compile(r"^[A-Za-zÀ-ÖØ-öø-ÿÑñ][A-Za-zÀ-ÖØ-öø-ÿÑñ .'-]*$")
SUFFIXES = ("Jr.", "Sr.", "II", "III", "IV", "V")
MAX_PART = 40


class InvalidNameError(ValueError):
    """A name part is missing or has characters that are not allowed."""


def tidy(part):
    """'  dela   CRUZ ' -> 'Dela Cruz', "o'brien" -> "O'Brien". Mixed case like 'McArthur' is kept."""
    words = []
    for word in str(part).split():
        if word.islower() or word.isupper():
            word = "-".join("'".join(piece[:1].upper() + piece[1:].lower() for piece in w.split("'"))
                            for w in word.split("-"))
        words.append(word)
    return " ".join(words)


def check_part(value, label, required=True):
    if value is None or not str(value).strip():
        if required:
            raise InvalidNameError(f"{label} is required")
        return ""
    if not isinstance(value, str):
        raise InvalidNameError(f"{label} must be text")
    value = tidy(value)
    if len(value) > MAX_PART:
        raise InvalidNameError(f"{label} must be at most {MAX_PART} characters")
    if not NAME_PART.match(value):
        raise InvalidNameError(f"{label} can only have letters, spaces, hyphens, periods and apostrophes")
    return value


def middle_initials(middle):
    """'Santos' -> 'S.'  'de la Paz' -> 'D.'"""
    return f"{middle[0].upper()}." if middle else ""


def compose_names(first, middle, last, suffix=""):
    first = check_part(first, "First name")
    middle = check_part(middle, "Middle name", required=False)
    last = check_part(last, "Last name")
    suffix = (suffix or "").strip()
    if suffix and suffix not in SUFFIXES:
        raise InvalidNameError(f"Suffix must be one of: {', '.join(SUFFIXES)}")
    display = " ".join(part for part in (first, middle, last, suffix) if part)
    roster = f"{last}, " + " ".join(part for part in (first, middle_initials(middle), suffix) if part)
    return {"first": first, "middle": middle, "last": last, "suffix": suffix,
            "display": display, "roster": roster}
