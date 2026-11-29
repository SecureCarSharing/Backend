import re

from django.core.exceptions import ValidationError

_ALLOWED_CHARS = re.compile(r"^[A-Za-z0-9@$!%*?&#._-]+$")
_UPPER = re.compile(r"[A-Z]")
_LOWER = re.compile(r"[a-z]")
_DIGIT = re.compile(r"[0-9]")
_SPECIAL = re.compile(r"[@$!%*?&#._-]")


class StrongPasswordValidator:
    min_length = 12
    max_length = 64

    def validate(self, password: str, user=None) -> None:
        if not isinstance(password, str) or not self.min_length <= len(password) <= self.max_length:
            raise ValidationError(
                f"La password deve avere una lunghezza compresa tra {self.min_length} e {self.max_length} caratteri.",
                code="password_length_invalid",
            )
        if not _ALLOWED_CHARS.fullmatch(password):
            raise ValidationError(
                "La password contiene caratteri non ammessi (consentiti lettere ASCII, cifre e @$!%*?&#._-).",
                code="password_invalid_chars",
            )
        if not (
            _UPPER.search(password)
            and _LOWER.search(password)
            and _DIGIT.search(password)
            and _SPECIAL.search(password)
        ):
            raise ValidationError(
                "La password deve contenere almeno una maiuscola, una minuscola, una cifra e un carattere speciale (@$!%*?&#._-).",
                code="password_too_weak",
            )

    def get_help_text(self) -> str:
        return (
            f"La password deve avere tra {self.min_length} e {self.max_length} caratteri "
            "e includere almeno una maiuscola, una minuscola, una cifra e un simbolo (@$!%*?&#._-)."
        )
