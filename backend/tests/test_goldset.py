"""Small synthetic German text goldset; this is not an OCR or clinical benchmark."""

import pytest

from app.services.extraction_service import extract_deterministic_claims


CASES = [
    ("Frist: Bitte Unterlagen bis zum 15.01.2027 einreichen.", "deadline", "2027-01-15"),
    ("Bitte antworten Sie spätestens am 03.02.2027.", "deadline", "2027-02-03"),
    ("Stichtag: Formular bis zum 20.03.2027 zurücksenden.", "deadline", "2027-03-20"),
    ("Frist für die Rückmeldung: 30.04.2027.", "deadline", "2027-04-30"),
    ("Der Betrag ist fällig am 12.05.2027.", "deadline", "2027-05-12"),
    ("Bitte Unterlagen bis zum 01.06.2027 einreichen.", "deadline", "2027-06-01"),
    ("Spätestens am 22.07.2027 antworten.", "deadline", "2027-07-22"),
    ("Die Frist endet am 05.08.2027.", "deadline", "2027-08-05"),
    ("Frist: Bitte bis zum 19.09.2027 reagieren.", "deadline", "2027-09-19"),
    ("Stichtag für die Anmeldung ist der 07.10.2027.", "deadline", "2027-10-07"),
    ("Frist: Bitte bis zum 31.12. antworten.", "deadline", None),
    ("Frist: Rückmeldung folgt ohne Datum.", "deadline", None),
    ("Bitte senden Sie die Unterlagen ein.", "requirement", None),
    ("Bitte das Formular vollständig ausfüllen.", "requirement", None),
    ("Bitte die Unterschrift nachreichen.", "requirement", None),
    ("Bitte den zuständigen Dienst kontaktieren.", "requirement", None),
    ("Die Unterlagen sind erforderlich.", "requirement", None),
    ("Heute ist ein ruhiger Tag.", None, None),
    ("Der Brief enthält keine Handlungsaufforderung.", None, None),
    ("Vielen Dank für Ihre Nachricht.", None, None),
]


@pytest.mark.parametrize(("text", "claim_type", "value"), CASES)
def test_synthetic_text_goldset(text, claim_type, value):
    claims = extract_deterministic_claims([{"page_number": 1, "text_content": text}])
    if claim_type is None:
        assert claims == []
    else:
        assert len(claims) == 1
        assert claims[0]["claim_type"] == claim_type
        assert claims[0]["origin_category"] == "direct"
        assert claims[0]["normalized_value"] == value
        assert claims[0]["raw_text"] == text
