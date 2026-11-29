from dataclasses import FrozenInstanceError

import pytest

from users.value_objects import Email, PersonName, PhoneNumber


class TestEmail:
    @pytest.mark.parametrize(
        "value",
        [
            "a@b.it",
            "mario.rossi@example.com",
            "mario_rossi-1@studenti.unical.it",
            "user@sub-1.mail.example.co.uk",
            f"{'a' * 88}@example.com",  # length 100
        ],
    )
    def test_valid_email(self, value):
        email = Email(value)
        assert email.address == value
        assert str(email) == value

    @pytest.mark.parametrize(
        "value",
        [
            None,
            12345,
            "",
            "a@b.c",  # length 5
            f"{'a' * 89}@example.com",  # length 101
            "Mario@example.com",  # uppercase
            " mario@example.com",  # leading space
            "mario@example.com ",  # trailing space
            "mario+tag@example.com",  # disallowed '+'
            "<script>@example.com",  # XSS attempt
            "mario@localhost",  # missing TLD
            "mario..rossi@example.com",  # consecutive dots
            "mario@example.toolongtldx",  # TLD > 10
        ],
    )
    def test_invalid_email_raises_without_leaking_input(self, value):
        with pytest.raises(ValueError) as exc_info:
            Email(value)
        if isinstance(value, str) and len(value) > 3:
            assert value not in str(exc_info.value)

    def test_email_is_immutable(self):
        email = Email("mario@example.com")
        with pytest.raises(FrozenInstanceError):
            email.address = "other@example.com"


class TestPersonName:
    @pytest.mark.parametrize(
        "raw,expected",
        [
            ("Li", "Li"),
            ("Mario", "Mario"),
            ("  Mario  ", "Mario"),
            ("De Luca", "De Luca"),
            ("D'Angelo", "D'Angelo"),
            ("  D'Angelo  ", "D'Angelo"),
            ("L'Abate", "L'Abate"),
            ("Dell'Orto", "Dell'Orto"),
            ("Niccolò", "Niccolò"),
            ("A" + "a" * 49, "A" + "a" * 49),  # length 50
        ],
    )
    def test_valid_person_name(self, raw, expected):
        name = PersonName(raw)
        assert name.value == expected
        assert str(name) == expected

    @pytest.mark.parametrize(
        "value",
        [
            None,
            42,
            "",
            " ",
            "A",  # length 1
            "A" + "a" * 50,  # length 51
            "mario",  # not capitalized
            "De luca",  # second word not capitalized
            "A Rossi",  # single letter before space
            "Mario  Rossi",  # double space
            "Mario123",  # digits
            "D'",  # trailing apostrophe
            "'Angelo",  # leading apostrophe
            "<script>",  # XSS attempt
        ],
    )
    def test_invalid_person_name_raises_without_leaking_input(self, value):
        with pytest.raises(ValueError) as exc_info:
            PersonName(value)
        if isinstance(value, str) and len(value) > 3:
            assert value not in str(exc_info.value)

    def test_person_name_is_immutable(self):
        name = PersonName("Mario")
        with pytest.raises(FrozenInstanceError):
            name.value = "Luca"


class TestPhoneNumber:
    @pytest.mark.parametrize(
        "value",
        [
            "3331234567",
            "3479876543",
            "+393331234567",
            "06123456",  # 8-digit landline
            "0984123456",  # 10-digit landline
            "09841234567",  # 11-digit landline
            "+390984123456",  # landline with +39
            "+3909841234567",  # length 14
        ],
    )
    def test_valid_italian_phone(self, value):
        phone = PhoneNumber(value)
        assert phone.number == value
        assert str(phone) == value

    @pytest.mark.parametrize(
        "value",
        [
            None,
            3331234567,
            "",
            "0612345",  # length 7
            "+39098412345678",  # length 15
            "+441234567890",  # foreign prefix
            "333 1234567",  # spaces not allowed
            "333-1234567",  # dashes not allowed
            " 3479876543",  # leading space
            "1234567890",  # invalid Italian prefix
            "3001234567",  # invalid mobile prefix 30x
            "345998877",  # 9-digit mobile
            "33312345678",  # 11-digit mobile
            "0012345678",  # invalid landline 00x
        ],
    )
    def test_invalid_phone_raises_without_leaking_input(self, value):
        with pytest.raises(ValueError) as exc_info:
            PhoneNumber(value)
        if isinstance(value, str) and len(value) > 3 and value != "3331234567":
            assert value not in str(exc_info.value)

    def test_phone_is_immutable(self):
        phone = PhoneNumber("3331234567")
        with pytest.raises(FrozenInstanceError):
            phone.number = "3479876543"
