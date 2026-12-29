"""Local contact candidate extraction, storage and vCard export."""

from __future__ import annotations

import re
import sqlite3
import uuid
from typing import Any

FIELDS = ("name", "organization", "phone", "fax", "email", "address")

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
PHONE_RE = re.compile(
    r"\b(telefon|tel|fon|mobil|handy|telefax|fax)\b\.?\s*(?:nr\.?)?\s*[:.]?[ \t]*"
    r"(\+?\(?\d[\d \t/()\-–.]{4,}\d)",
    re.IGNORECASE,
)
NAME_RE = re.compile(
    r"(?i:ansprechpartner(?:in)?|sachbearbeiter(?:in)?|berater(?:in)?|kontaktperson)[ \t]*:[ \t]*"
    r"([A-ZÄÖÜ][^,;|:\d]{2,60})"
    r"|\b((?:Herrn?|Frau|Dr\.)[ \t]+[A-ZÄÖÜ][\w-]+(?:[ \t]+[A-ZÄÖÜ][\w-]+)?)"
)
ORGANIZATION_RE = re.compile(
    r"\b(g?GmbH|AG|e\.\s?V\.|AOK|Pflegedienst|Pflegestützpunkt|Krankenkasse|Pflegekasse|"
    r"Landratsamt|Landesamt|Amt|Praxis|Klinik|Stiftung|Caritas|Diakonie|Sozialstation|"
    r"Beratungsstelle|Versicherung)\b"
)
ADDRESS_RE = re.compile(r"(?:([^,|·]*\d[^,|·]*)[,|·]\s*)?\b(\d{5}[ \t]+[A-ZÄÖÜ][^,|·\d]*)")
STREET_RE = re.compile(r"^[A-ZÄÖÜ][^:]*?\s\d+\s?[a-z]?$")


def _address(lines: list[str]) -> str:
    for index, line in enumerate(lines):
        match = ADDRESS_RE.search(line)
        if match:
            street = match.group(1)
            if not street and index and STREET_RE.match(lines[index - 1]):
                street = lines[index - 1]
            return ", ".join(part.strip() for part in (street, match.group(2)) if part)
    return ""


def _contact_from(window: list[str]) -> dict[str, str]:
    contact = dict.fromkeys(FIELDS, "")
    text = "\n".join(window)
    for match in PHONE_RE.finditer(text):
        field = "fax" if match.group(1).lower().endswith("fax") else "phone"
        contact[field] = contact[field] or match.group(2).strip()
    email = EMAIL_RE.search(text)
    contact["email"] = email.group(0) if email else ""
    name = NAME_RE.search(text)
    contact["name"] = (name.group(1) or name.group(2)).strip() if name else ""
    plain = [
        line for line in window
        if len(line) <= 80 and not PHONE_RE.search(line) and not EMAIL_RE.search(line)
    ]
    contact["organization"] = next(
        (line for line in plain if ORGANIZATION_RE.search(line)),
        next((line for line in plain if not re.search(r"[\d:]", line) and line != contact["name"]), ""),
    )
    contact["address"] = _address(window)
    return contact


def extract_contacts(pages: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Group phone and e-mail lines with the preceding block into contact candidates."""
    contacts: list[dict[str, str]] = []
    for page in pages:
        lines = [line.strip() for line in str(page.get("text_content", "")).splitlines()]
        clusters: list[list[int]] = []
        for index, line in enumerate(lines):
            if not (PHONE_RE.search(line) or EMAIL_RE.search(line)):
                continue
            if clusters and index - clusters[-1][1] <= 2:
                clusters[-1][1] = index
            else:
                clusters.append([index, index])
        previous_end = -1
        for first, last in clusters:
            start = first
            while start > max(previous_end + 1, first - 5) and lines[start - 1]:
                start -= 1
            contacts.append(_contact_from([line for line in lines[start:last + 1] if line]))
            previous_end = last
    return contacts


def save_new_contacts(
    conn: sqlite3.Connection,
    *,
    case_id: str | None,
    document_id: str,
    contacts: list[dict[str, str]],
) -> int:
    """Store candidates whose phone and e-mail are not yet known in the case."""
    created = 0
    for contact in contacts:
        duplicate = conn.execute(
            """SELECT 1 FROM contacts WHERE case_id IS ?
               AND ((email != '' AND lower(email) = lower(?)) OR (phone != '' AND phone = ?)
                    OR (fax != '' AND fax = ?))""",
            (case_id, contact["email"], contact["phone"], contact["fax"]),
        ).fetchone()
        if duplicate:
            continue
        insert_contact(conn, case_id=case_id, document_id=document_id, values=contact)
        created += 1
    return created


def insert_contact(
    conn: sqlite3.Connection,
    *,
    case_id: str | None,
    document_id: str | None,
    values: dict[str, Any],
) -> str:
    contact_id = str(uuid.uuid4())
    conn.execute(
        f"INSERT INTO contacts (id, case_id, document_id, {', '.join(FIELDS)}) "
        f"VALUES (?, ?, ?, {', '.join('?' for _ in FIELDS)})",
        (contact_id, case_id, document_id, *(str(values.get(f) or "").strip() for f in FIELDS)),
    )
    return contact_id


def _escape(value: str | None) -> str:
    return " ".join((value or "").split()).replace(";", "\\;")


def build_vcard(contact: dict[str, Any]) -> str:
    """Render a vCard 2.1 with UTF-8 charset markers for Outlook import."""
    person = (contact.get("name") or "").split()
    prefix = person.pop(0) if person and person[0] in {"Herr", "Herrn", "Frau", "Dr."} else ""
    last = person.pop() if person else ""
    display = (
        contact.get("name") or contact.get("organization")
        or contact.get("email") or contact.get("phone") or "Kontakt"
    )
    zip_city = re.search(r"(\d{5})\s+(.+)$", contact.get("address") or "")
    street = (contact.get("address") or "")[:zip_city.start()] if zip_city else contact.get("address")
    lines = [
        "BEGIN:VCARD",
        "VERSION:2.1",
        f"N;CHARSET=UTF-8:{_escape(last)};{_escape(' '.join(person))};;{_escape(prefix)};",
        f"FN;CHARSET=UTF-8:{_escape(display)}",
    ]
    if contact.get("organization"):
        lines.append(f"ORG;CHARSET=UTF-8:{_escape(contact['organization'])}")
    for key, prop in (("phone", "TEL;WORK;VOICE"), ("fax", "TEL;WORK;FAX"), ("email", "EMAIL;INTERNET")):
        if contact.get(key):
            lines.append(f"{prop}:{_escape(contact[key])}")
    if contact.get("address"):
        city, code = (zip_city.group(2), zip_city.group(1)) if zip_city else ("", "")
        lines.append(
            f"ADR;WORK;CHARSET=UTF-8:;;{_escape((street or '').strip(' ,'))};{_escape(city)};;{code};"
        )
    lines.append("END:VCARD")
    return "\r\n".join(lines) + "\r\n"
