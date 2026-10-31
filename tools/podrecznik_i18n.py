"""Tłumaczenia podręcznika (docs/podrecznik): nazwy z programu i sprawdzenie każdego języka.

Podręcznik powstaje po polsku (``docs/podrecznik/pl``), a wersja w każdym języku programu leży
obok (``docs/podrecznik/<język>/``), w plikach o tych samych nazwach. Nazwy przycisków
i komunikatów cytowane w podręczniku muszą brzmieć dokładnie tak jak w programie w danym
języku, dlatego:

* ``map <język> [plik]`` wypisuje polskie cytaty z odpowiednikami: z katalogu tłumaczeń
  programu (``cleanvault/locale``), z tytułów stron tej wersji językowej albo z ręcznej listy
  ``docs/podrecznik/i18n/<język>.json`` (także dla jednego pliku albo jednej strony). Cytat bez
  odpowiednika trzeba dopisać do tej listy;
* ``check <język>`` porównuje wersję językową z polską: te same strony i adresy, na każdej
  stronie te same cytaty (w odpowiednikach) i ta sama budowa (części, kroki, punkty, wiersze
  tabel, akapity z pogrubieniem, miejsca na zrzuty), bez długich myślników poza cytatami.

Użycie::

    .venv/Scripts/python.exe tools/podrecznik_i18n.py map en B-robie-kopie.md
    .venv/Scripts/python.exe tools/podrecznik_i18n.py check en
"""

from __future__ import annotations

import importlib
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

MANUAL = ROOT / "docs" / "podrecznik"

#: Cudzysłowy, którymi podręcznik w danym języku otacza nazwy z programu (jak katalog programu).
QUOTES = {
    "pl": ("„", "”"),
    "en": ("“", "”"),
    "de": ("„", "“"),
    "es": ("«", "»"),
    "fr": ("« ", " »"),
    "ru": ("«", "»"),
    "tr": ("“", "”"),
    "ja": ("「", "」"),
    "ko": ("‘", "’"),
    "zh": ("“", "”"),
    "ar": ("«", "»"),
}
LONG_DASHES = "–—"
#: Podręcznik cytuje komunikat często tylko do myślnika, nawiasu, przecinka, kropki albo dwukropka:
#: polski znak za cytatem → znaki, przed którymi kończy się ten sam fragment w tłumaczeniu.
_CUTS = {
    " —": (" — ", " —", "——", " – ", "—"),
    " (": (" (", "（", "("),
    ",": (",", "，", "、", "،"),
    ".": (".", "。"),
    ":": (":", "："),
}
#: tłumaczenie bywa bez myślnika w miejscu polskiego (np. po hiszpańsku dwukropek albo średnik)
_DASH_FALLBACK = (":", "：", ";", "；")


#: rodzaje wierszy, których każda strona ma w tłumaczeniu tyle samo co po polsku
_SHAPES = {
    "części": r"### ",
    "kroków": r"\s*\d+\. ",
    "punktów": r"\s*- ",
    "wierszy tabeli": r"\|",
    "akapitów z pogrubieniem": r"\*\*",
    "miejsc na zrzut": r"\s*\[[^\]]*\]\s*$",
}


@dataclass
class Page:
    number: int
    title: str
    slug: str = ""
    quotes: list[str] = field(default_factory=list)
    shape: Counter[str] = field(default_factory=Counter)


@dataclass
class Chapter:
    letter: str
    name: str
    intro: list[str] = field(default_factory=list)
    pages: list[Page] = field(default_factory=list)


def quotes_in(text: str, lang: str) -> list[str]:
    opening, closing = QUOTES[lang]
    return re.findall(re.escape(opening) + "(.+?)" + re.escape(closing), text)


def parse(path: Path, lang: str) -> Chapter:
    chapter: Chapter | None = None
    page: Page | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if page is not None:
            page.shape.update(kind for kind, pattern in _SHAPES.items() if re.match(pattern, line))
        heading = re.match(r"^# ([A-J])\. (.+)$", line)
        if heading:
            chapter = Chapter(heading.group(1), heading.group(2).strip())
            continue
        if chapter is None:
            continue
        numbered = re.match(r"^## (\d+)\. (.+)$", line)
        if numbered:
            page = Page(int(numbered.group(1)), numbered.group(2).strip())
            chapter.pages.append(page)
            continue
        if page is not None and not page.slug and re.fullmatch(r"`[a-z0-9-]+`", line.strip()):
            page.slug = line.strip().strip("`")
            continue
        if re.fullmatch(r"\s*\[[^\]]*\]\s*", line):
            continue  # „[Zrzut: …]”: miejsce na zrzut ekranu, które zastąpi obrazek — bez sprawdzania
        (page.quotes if page is not None else chapter.intro).extend(quotes_in(line, lang))
    if chapter is None:
        raise SystemExit(f"{path}: brak nagłówka rozdziału („# X. Nazwa”)")
    return chapter


def load(lang: str) -> dict[str, Chapter]:
    folder = MANUAL / lang
    return {path.name: parse(path, lang) for path in sorted(folder.glob("*.md"))}


def _catalog(lang: str) -> dict[str, str]:
    return importlib.import_module(f"cleanvault.locale.{lang}").TEXTS


def _cut(value: str, marks: tuple[str, ...]) -> str | None:
    positions = [value.find(mark) for mark in marks if mark in value]
    return value[: min(positions)].strip() if positions else None


class QuoteMap:
    """Odpowiednik polskiego cytatu w danym języku — i skąd się wziął."""

    def __init__(self, lang: str, polish: dict[str, Chapter], translated: dict[str, Chapter]) -> None:
        self.catalog = _catalog(lang)
        manual_path = MANUAL / "i18n" / f"{lang}.json"
        manual = json.loads(manual_path.read_text(encoding="utf-8")) if manual_path.exists() else {}
        self.manual: dict[str, str] = manual.get("quotes", {})
        #: ten sam polski cytat bywa w różnych rozdziałach czym innym (np. „Kopia”: ramka albo
        #: początek nazwy szablonu) — wtedy odpowiednik dla jednego pliku
        self.per_file: dict[str, dict[str, str]] = manual.get("per_file", {})
        #: a bywa czym innym nawet w jednym rozdziale (np. „OK”: przycisk okna albo wynik
        #: polecenia sha256sum) — wtedy odpowiednik dla jednej strony, klucz „plik#numer”
        self.per_page: dict[str, dict[str, str]] = manual.get("per_page", {})
        self.titles: dict[str, str] = {}
        for name, chapter in polish.items():
            other = translated.get(name)
            if other is None:
                continue
            self.titles[chapter.name] = other.name
            numbers = {page.number: page for page in other.pages}
            for page in chapter.pages:
                if page.number in numbers:
                    self.titles[page.title] = numbers[page.number].title

    def resolve(self, quote: str, file: str = "", page: int | None = None) -> tuple[str | None, str]:
        if quote in self.per_page.get(f"{file}#{page}", {}):
            return self.per_page[f"{file}#{page}"][quote], "ręcznie dla strony"
        if quote in self.per_file.get(file, {}):
            return self.per_file[file][quote], "ręcznie dla pliku"
        if quote in self.manual:
            return self.manual[quote], "ręcznie"
        if quote in self.titles:
            return self.titles[quote], "tytuł"
        if quote in self.catalog:
            return self.catalog[quote], "katalog"
        for separator, marks in _CUTS.items():
            for key, value in self.catalog.items():
                if key.startswith(quote + separator):
                    cut = _cut(value, marks)
                    if cut is None and separator == " —":
                        cut = _cut(value, _DASH_FALLBACK)
                    if cut:
                        return cut, f"katalog do „{separator.strip()}”"
        return None, "BRAK"


def command_map(lang: str, only: str | None) -> int:
    polish = load("pl")
    translated = load(lang) if (MANUAL / lang).is_dir() else {}
    mapping = QuoteMap(lang, polish, translated)
    missing = 0
    for name, chapter in polish.items():
        if only and name != only:
            continue
        print(f"== {name}")
        seen: dict[tuple[str, str | None], str] = {}
        places = [(None, chapter.intro)] + [(page.number, page.quotes) for page in chapter.pages]
        for number, quotes in places:
            for quote in quotes:
                value, source = mapping.resolve(quote, name, number)
                seen.setdefault((quote, value), source)
        for (quote, value), source in seen.items():
            missing += value is None
            print(f"  „{quote}” -> {value if value is not None else '???'}   [{source}]")
    print(f"bez odpowiednika: {missing}")
    return 0


def command_check(lang: str) -> int:
    polish = load("pl")
    translated = load(lang)
    mapping = QuoteMap(lang, polish, translated)
    problems: list[str] = []
    for name, chapter in polish.items():
        other = translated.get(name)
        if other is None:
            problems.append(f"{name}: brak pliku")
            continue
        if other.letter != chapter.letter:
            problems.append(f"{name}: rozdział {other.letter} zamiast {chapter.letter}")
        mine = [(page.number, page.slug) for page in chapter.pages]
        theirs = [(page.number, page.slug) for page in other.pages]
        if mine != theirs:
            problems.append(f"{name}: strony/adresy {theirs} zamiast {mine}")
        sections = [("wstęp", None, chapter.intro, other.intro)] + [
            (
                f"strona {page.number}",
                page.number,
                page.quotes,
                next((p.quotes for p in other.pages if p.number == page.number), []),
            )
            for page in chapter.pages
        ]
        theirs_by_number = {page.number: page for page in other.pages}
        for page in chapter.pages:
            their_shape = (
                theirs_by_number[page.number].shape if page.number in theirs_by_number else Counter()
            )
            for kind in _SHAPES:
                if page.shape[kind] != their_shape[kind]:
                    problems.append(
                        f"{name}, strona {page.number}: {kind} {their_shape[kind]} zamiast {page.shape[kind]}"
                    )
        for label, number, source_quotes, target_quotes in sections:
            expected: Counter[str] = Counter()
            for quote in source_quotes:
                value, _source = mapping.resolve(quote, name, number)
                if value is None:
                    problems.append(f"{name}, {label}: brak odpowiednika dla „{quote}”")
                else:
                    expected[value] += 1
            actual = Counter(target_quotes)
            for value, count in (expected - actual).items():
                problems.append(f"{name}, {label}: brakuje cytatu {value!r} (×{count})")
            for value, count in (actual - expected).items():
                problems.append(f"{name}, {label}: nadmiarowy cytat {value!r} (×{count})")
        text = (MANUAL / lang / name).read_text(encoding="utf-8")
        opening, closing = QUOTES[lang]
        outside = re.sub(re.escape(opening) + ".+?" + re.escape(closing), "", text)
        dashes = sum(outside.count(dash) for dash in LONG_DASHES)
        if dashes:
            problems.append(f"{name}: długie myślniki poza cytatami: {dashes}")
        if lang == "fr":
            # jak w katalogu programu: twarda spacja przed : ; ? ! » i po «, inaczej cytat nie pasuje
            loose = len(re.findall(r" [:;?!»]|« ", text))
            if loose:
                problems.append(f"{name}: zwykła spacja zamiast twardej przy : ; ? ! « »: {loose}")
    for extra in sorted(set(translated) - set(polish)):
        problems.append(f"{extra}: plik bez polskiego odpowiednika")
    for problem in problems:
        print(problem)
    pages = sum(len(chapter.pages) for chapter in translated.values())
    print(f"{lang}: plików {len(translated)}, stron {pages}, problemów {len(problems)}")
    return 1 if problems else 0


def main(argv: list[str]) -> int:
    if len(argv) < 2 or argv[0] not in ("map", "check") or argv[1] not in QUOTES:
        print(__doc__)
        return 2
    if argv[0] == "map":
        return command_map(argv[1], argv[2] if len(argv) > 2 else None)
    return command_check(argv[1])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
