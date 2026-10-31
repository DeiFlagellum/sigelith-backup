"""Karta płyty szyfrowanej do wydruku (PDF): etykieta, zawartość i hasło płyty.

Hasło płyty nie leży na płycie — leży na tej karcie, przechowywanej osobno od płyty. Bez
niego nikt, także właściciel, płyty nie odczyta. Karta jest trójjęzyczna (PL, EN, DE), jak
README płyty: czyta ją ktoś za wiele lat, być może bez znajomości polskiego. Zamiast
wydrukowanego hasła karta może mieć puste miejsce na hasło wpisane ręcznie.

PDF z wydrukowanym hasłem jest tak samo tajny jak hasło — wydrukować i usunąć, nie trzymać
w kopii ani w chmurze. Rysowany przez Qt, jak certyfikat dowodu (``proof_pdf.py``).
"""

from __future__ import annotations

from html import escape
from pathlib import Path

from PySide6.QtCore import QMarginsF
from PySide6.QtGui import QFont, QPageLayout, QPageSize, QPdfWriter, QTextDocument

from ..disc import layout, readme

_CSS = """
body { font-family: 'Segoe UI', sans-serif; font-size: 10pt; color: #191c23; }
h1 { font-size: 18pt; margin: 0 0 2pt 0; }
h2 { font-size: 12pt; margin: 14pt 0 4pt 0; }
.label { font-family: Consolas, 'Courier New', monospace; font-size: 16pt; margin: 0 0 10pt 0; }
td { padding: 3pt 8pt 3pt 0; vertical-align: top; }
td.k { color: #5b6170; white-space: nowrap; }
.password { font-family: Consolas, 'Courier New', monospace; font-size: 22pt; font-weight: bold;
            margin: 6pt 0 4pt 0; }
.blank { font-size: 16pt; color: #5b6170; margin: 10pt 0 0 0; }
.small { color: #5b6170; font-size: 8pt; }
"""


def _row(label: str, value: str) -> str:
    return f'<tr><td class="k">{escape(label)}</td><td>{escape(value)}</td></tr>'


def card_html(info: dict, password: str | None) -> str:
    """Karta płyty opisanej słownikiem z ``sigelith-disc.json``; ``password`` ``None`` — puste miejsce."""
    files = int(info.get("files") or 0)
    size = int(info.get("bytes") or 0)
    source = info.get("source") or {}
    version = str(source.get("version") or "")
    if source.get("kind") == "archive":  # archiwum ad hoc (disc/archive.py)
        version = f"archiwum · archive · Archiv „{source.get('name') or ''}”"
    position = readme._set(info)
    rows = [
        *([_row("Zestaw · Set · Satz",
                f"płyta {position['disc']} z {position['discs']} · disc {position['disc']} of {position['discs']} · "
                f"Disc {position['disc']} von {position['discs']} — {position['id']}")] if position else []),
        _row("Nagrana · Recorded · Gebrannt", readme._when(str(info.get("created") or ""))),
        _row("Zawartość · Contents · Inhalt",
             f"{readme._pl_files(files)} · {readme._count(files, ',')} files · {readme._size(size, False)}"),
        _row("Źródło · Source · Quelle", version or "kopia lustrzana · mirror backup · Spiegelsicherung"),
        _row("Szyfrowanie · Encryption · Verschlüsselung",
             f"age (https://c2sp.org/age) — {layout.KEY_FILE}"),
    ]
    if password:
        secret = (f'<p class="password">{escape(password)}</p>'
                  "<p class=\"small\">Wpisz dokładnie tak, razem z kreskami · Type it exactly, dashes included · "
                  "Genau so eingeben, mit Bindestrichen</p>")
    else:
        secret = '<p class="blank">______________________________________________</p>' * 2
    if position:
        secret += ("<p class=\"small\">Hasło jest wspólne dla wszystkich płyt zestawu · The password is the same "
                   "for every disc of the set · Das Passwort gilt für alle Discs des Satzes</p>")
    return f"""<html><head><style>{_CSS}</style></head><body>
<h1>Karta płyty · Disc card · Disc-Karte</h1>
<p class="label">{escape(str(info.get("label") or ""))}</p>
<table>{''.join(rows)}</table>
<h2>Hasło płyty · Disc password · Passwort der Disc</h2>
{secret}
<h2>Jak odczytać płytę · How to read the disc · So liest man die Disc</h2>
<p>Instrukcja jest na płycie w pliku README.txt (punkt 1). Program age leży na płycie w folderze
tools/age: hasło odszyfrowuje klucz płyty {layout.KEY_FILE}, a klucz — pliki.</p>
<p>The instructions are on the disc in README.txt (point 1). The age program is on the disc in
the folder tools/age: the password decrypts the disc key {layout.KEY_FILE}, and the key decrypts
the files.</p>
<p>Die Anleitung steht auf der Disc in README.txt (Punkt 1). Das Programm age liegt auf der Disc
im Ordner tools/age: Das Passwort entschlüsselt den Schlüssel {layout.KEY_FILE}, der Schlüssel
die Dateien.</p>
<h2>Ważne · Important · Wichtig</h2>
<ul>
<li>Bez hasła nikt — także Ty — nie odczyta płyty. Trzymaj tę kartę osobno od płyty, w bezpiecznym
miejscu, i nie przechowuj jej zdjęcia w telefonie ani w chmurze.</li>
<li>Without the password nobody — you included — can read the disc. Keep this card apart from the
disc, in a safe place, and do not keep a photo of it on a phone or in the cloud.</li>
<li>Ohne Passwort kann niemand die Disc lesen — auch der Eigentümer nicht. Diese Karte getrennt von
der Disc sicher aufbewahren und kein Foto davon auf dem Telefon oder in der Cloud speichern.</li>
</ul>
<p class="small">{escape(str(info.get("generator") or ""))} · {escape(str(info.get("created") or ""))}
· format {escape(str(info.get("format") or ""))}</p>
</body></html>"""


def card_document(info: dict, password: str | None) -> QTextDocument:
    """Karta jako dokument Qt — do druku wprost (QPrinter) albo do PDF."""
    document = QTextDocument()
    document.setDefaultFont(QFont("Segoe UI", 10))
    document.setHtml(card_html(info, password))
    return document


def write_card(info: dict, password: str | None, target: Path) -> Path:
    writer = QPdfWriter(str(target))
    writer.setPageLayout(QPageLayout(QPageSize(QPageSize.PageSizeId.A4), QPageLayout.Orientation.Portrait,
                                     QMarginsF(16, 16, 16, 16), QPageLayout.Unit.Millimeter))
    writer.setTitle(f"Karta płyty — {info.get('label', '')}")
    writer.setCreator(str(info.get("generator") or "Sigelith Backup"))
    card_document(info, password).print_(writer)
    return target
