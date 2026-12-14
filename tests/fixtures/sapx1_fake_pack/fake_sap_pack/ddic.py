"""A fake dictionary part: only what the seam test reads."""
RULE = "fake dictionary"


def present(schema) -> bool:
    return False


def digest(p, limit: int = 40):
    return None
