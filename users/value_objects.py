import re
from dataclasses import dataclass

_EMAIL_PATTERN = re.compile(
    r"[a-z0-9]+(?:[._-][a-z0-9]+)*@[a-z0-9]+(?:-[a-z0-9]+)*(?:\.[a-z0-9]+(?:-[a-z0-9]+)*)*\.[a-z]{2,10}"
)
_NAME_PATTERN = re.compile(
    r"(?:[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]+|[A-ZÀ-ÖØ-Þ](?='))(?:[ '][A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]+)*"
)
_ITALIAN_PHONE_PATTERN = re.compile(r"(?:\+39)?(?:3[1-9][0-9]{8}|0[1-9][0-9]{6,9})")


@dataclass(frozen=True)
class Email:
    address: str

    def __post_init__(self) -> None:
        if not isinstance(self.address, str):
            raise ValueError("L'indirizzo email deve essere una stringa.")
        if not 6 <= len(self.address) <= 100:
            raise ValueError("L'indirizzo email deve avere tra 6 e 100 caratteri.")
        if not _EMAIL_PATTERN.fullmatch(self.address):
            raise ValueError(
                "Formato email non valido (ammessi solo caratteri minuscoli alfanumerici, '.', '_' e '-')."
            )

    def __str__(self) -> str:
        return self.address


@dataclass(frozen=True)
class PersonName:
    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str):
            raise ValueError("Il campo deve essere una stringa.")
        trimmed = self.value.strip()
        if not 2 <= len(trimmed) <= 50:
            raise ValueError("La lunghezza deve essere compresa tra 2 e 50 caratteri.")
        if not _NAME_PATTERN.fullmatch(trimmed):
            raise ValueError(
                "Formato non valido (iniziale maiuscola; ammesse solo lettere, spazio singolo e apostrofo)."
            )
        object.__setattr__(self, "value", trimmed)

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class PhoneNumber:
    number: str

    def __post_init__(self) -> None:
        if not isinstance(self.number, str):
            raise ValueError("Il numero di telefono deve essere una stringa.")
        if not 8 <= len(self.number) <= 14:
            raise ValueError(
                "Il numero di telefono italiano deve avere tra 8 e 14 caratteri."
            )
        if not _ITALIAN_PHONE_PATTERN.fullmatch(self.number):
            raise ValueError(
                "Formato numero di telefono italiano non valido (es. 3331234567 o 0984123456; prefisso +39 opzionale, senza spazi)."
            )

    def __str__(self) -> str:
        return self.number
