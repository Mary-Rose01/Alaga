import re

from django.core.exceptions import ValidationError

_PH_MOBILE = re.compile(r'^(?:\+63|0)?9\d{9}$')


def normalize_ph_phone(value):
    """Return a PH mobile number in 09XXXXXXXXX form, or raise ValidationError."""
    cleaned = re.sub(r'[\s\-()]', '', value or '')
    if not _PH_MOBILE.match(cleaned):
        raise ValidationError(
            'Enter a valid Philippine mobile number (e.g. 09171234567 or +639171234567).'
        )
    digits = cleaned[-10:]  # 9XXXXXXXXX
    return '0' + digits
