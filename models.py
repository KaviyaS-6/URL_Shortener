
import secrets
import string

CHARACTERS = string.ascii_letters + string.digits


def generate_code(length: int = 6) -> str:
    """Generate a cryptographically secure random short code."""
    return ''.join(
        secrets.choice(CHARACTERS)
        for _ in range(length)
    )
