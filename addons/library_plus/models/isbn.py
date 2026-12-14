"""ISBN helpers (no Odoo dependency, unit-testable)."""

import re


def normalize_isbn(value):
    """Remove spaces and hyphens, upper-case the ISBN-10 check digit 'x'."""
    if not value:
        return value
    return re.sub(r"[\s-]", "", value).upper()


def is_valid_isbn10(code):
    if not re.fullmatch(r"\d{9}[\dX]", code or ""):
        return False
    total = sum((10 - i) * int(c) for i, c in enumerate(code[:9]))
    total += 10 if code[9] == "X" else int(code[9])
    return total % 11 == 0


def is_valid_isbn13(code):
    if not re.fullmatch(r"\d{13}", code or ""):
        return False
    total = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(code[:12]))
    return (10 - total % 10) % 10 == int(code[12])


def is_valid_isbn(value):
    code = normalize_isbn(value)
    return is_valid_isbn10(code) or is_valid_isbn13(code)


def isbn10_to_isbn13(code):
    """Convert a valid ISBN-10 to its ISBN-13 form (978 prefix)."""
    core = "978" + code[:9]
    total = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(core))
    return core + str((10 - total % 10) % 10)
