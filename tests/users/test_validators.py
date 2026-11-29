import pytest
from django.core.exceptions import ValidationError

from users.validators import StrongPasswordValidator


class TestStrongPasswordValidator:
    def setup_method(self):
        self.validator = StrongPasswordValidator()

    @pytest.mark.parametrize(
        "password",
        [
            "Abcdef1234!@",  # length 12
            "Sicura2026!@#",
            "Aa1!" + "b" * 60,  # length 64
        ],
    )
    def test_valid_passwords(self, password):
        self.validator.validate(password)

    @pytest.mark.parametrize(
        "password",
        [
            None,
            123456789012,
            "Ab1!abcdefg",  # length 11
            "Aa1!" + "b" * 61,  # length 65
            "alllowercase1!",  # missing uppercase
            "ALLUPPERCASE1!",  # missing lowercase
            "NoDigitsHere!!",  # missing digit
            "NoSpecial12345",  # missing special char
            "Valid1! space",  # space not allowed
            "Valid1!<tag>a",  # '<' and '>' not allowed
        ],
    )
    def test_invalid_passwords_raise_validation_error(self, password):
        with pytest.raises(ValidationError) as exc_info:
            self.validator.validate(password)
        if isinstance(password, str) and len(password) > 3:
            assert password not in " ".join(exc_info.value.messages)

    def test_get_help_text(self):
        help_text = self.validator.get_help_text()
        assert isinstance(help_text, str)
        assert "12" in help_text
        assert "64" in help_text
