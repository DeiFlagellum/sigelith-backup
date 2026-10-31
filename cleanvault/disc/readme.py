"""README.txt płyty archiwalnej — po polsku, angielsku i niemiecku.

Opis jest z założenia trójjęzyczny niezależnie od języka interfejsu (jak notatka
ratunkowa w rescue.py): czyta go ktoś bez programu, za wiele lat, być może bez
znajomości polskiego. Treść: co to za płyta, jak odczytać pliki, jak sprawdzić
sumy, co dowodzi pieczęć i jak ją sprawdzić bez żadnego programu, jak płytę
przechowywać.

Źródłem jest opis płyty (``sigelith-disc.json``), więc README i opis dla
programów nie mogą się rozjechać.
"""

from __future__ import annotations

from collections.abc import Callable

from . import layout

_RULE = "=" * 72
PROOF_PAGE = "https://sigelith.org/proof/"
SPEC_PAGE = "https://sigelith.org/spec/"
WITNESSES = "GitHub, Internet Archive, Zenodo"

_SUMS_WINDOWS = (
    "     Get-Content -Encoding UTF8 SHA256SUMS | ForEach-Object {",
    "       $h, $p = $_ -split '  ', 2",
    "       if ((Get-FileHash -Algorithm SHA256 -LiteralPath $p).Hash -ne $h) {",
    '         "{bad}: $p" } }',
)


def readme_text(info: dict) -> str:
    """Pełna treść README.txt dla płyty opisanej słownikiem z ``sigelith-disc.json``."""
    lines = [
        "SIGELITH BACKUP — PŁYTA ARCHIWALNA · ARCHIVE DISC · ARCHIV-DISC",
        _RULE,
        info["label"],
        "",
        "PL  Polski — poniżej",
        "EN  English — below",
        "DE  Deutsch — weiter unten",
        "",
    ]
    for title, block in (("PL — POLSKI", _polish), ("EN — ENGLISH", _english), ("DE — DEUTSCH", _german)):
        lines += [_RULE, title, _RULE, "", *block(info), ""]
    return "\n".join(lines)


# ------------------------------------------------------------------ pomocnicze


def _when(iso: str) -> str:
    """``2026-10-26T14:03:00Z`` → ``2026-10-26 14:03 UTC``."""
    if len(iso) >= 16 and iso[10] == "T":
        return f"{iso[:10]} {iso[11:16]} UTC"
    return iso


def _size(num: int, comma: bool) -> str:
    """Rozmiar w jednostkach dziesiętnych — tak jak pojemność na opakowaniu płyty."""
    value = float(num)
    for unit in ("B", "kB", "MB", "GB"):
        if value < 999.95 or unit == "GB":  # 999 999 B to „1,0 MB”, nie „1000,0 kB”
            break
        value /= 1000
    text = f"{num} B" if unit == "B" else f"{value:.1f} {unit}"
    return text.replace(".", ",") if comma else text


def _count(num: int, separator: str) -> str:
    return f"{num:,}".replace(",", separator)


def _numbered(sections: list[tuple[str, list[str]]]) -> list[str]:
    lines: list[str] = []
    for number, (title, body) in enumerate(sections, 1):
        lines += [f"{number}. {title}", "", *body, ""]
    return lines


def _windows_sums(bad: str) -> list[str]:
    return [line.replace("{bad}", bad) for line in _SUMS_WINDOWS]


#: Wszystkie archiwa tar płyty naraz (PowerShell) — z listy w opisie płyty, nie po końcówce
#: „.tar”: pliki .tar z kopii zostają nietknięte. Polecenia te same w każdym języku.
_TARS_PLAIN = (
    "        (Get-Content -Raw -Encoding UTF8 E:\\sigelith-disc.json |",
    '          ConvertFrom-Json).tar | ForEach-Object { tar -xf "E:\\$($_.path)" }',
)
_TARS_ENCRYPTED = (
    "        (Get-Content -Raw -Encoding UTF8 sigelith-disc.json |",
    "          ConvertFrom-Json).tar | ForEach-Object {",
    "          tar -xf ($_.path -replace '\\.age$') -C data }",
)

#: Naprawa wszystkich zestawów PAR2 — polecenia te same w każdym języku.
_REPAIR_COMMANDS = (
    "        Get-ChildItem par2\\[0-9][0-9][0-9].par2 | ForEach-Object {",
    "          & .\\tools\\par2\\windows-x64\\par2.exe repair -B. $_.FullName }",
    "      Linux:  P=tools/par2/linux-x64/par2   (ARM: tools/par2/linux-arm64/par2)",
    "      macOS:  P=tools/par2/macos/par2",
    "        chmod +x $P",
    '        for f in par2/[0-9][0-9][0-9].par2; do $P repair -B. "$f"; done',
)


def _lettered(steps: list[list[str]]) -> list[str]:
    """Kroki „a) … b) …” — pierwszy wiersz z literą, dalsze wcięte pod tekstem."""
    lines: list[str] = []
    for letter, step in zip("abcdefgh"[: len(steps)], steps, strict=True):
        lines.append(f"   {letter}) {step[0]}")
        lines += [f"      {line}" for line in step[1:]]
    return lines


def _tar(info: dict) -> dict | None:
    """Archiwum długich ścieżek (zawsze pierwsze na liście archiwów)."""
    archives = [item for item in info.get("tar") or [] if isinstance(item, dict) and not item.get("folder")]
    return archives[0] if archives else None


def _folder_tars(info: dict) -> list[dict]:
    """Archiwa folderów z mnóstwem drobnych plików (sets.py)."""
    return [item for item in info.get("tar") or [] if isinstance(item, dict) and item.get("folder")]


def _set(info: dict) -> dict | None:
    position = info.get("set")
    return position if isinstance(position, dict) and position.get("discs") else None


def _split(info: dict) -> list[dict]:
    return [entry for entry in info.get("parts") or [] if isinstance(entry, dict) and entry.get("parts")]


def _windows(path: str) -> str:
    return path.replace("/", "\\")


def _part_suffix(part: dict) -> str:
    """Końcówka części po odszyfrowaniu: ``data/film.mov.002.age`` → ``.002``."""
    name = str(part["file"])
    if name.endswith(layout.AGE_SUFFIX):
        name = name[: -len(layout.AGE_SUFFIX)]
    return name[name.rfind("."):]


def _join_commands(entry: dict) -> list[str]:
    """Sklejenie części jednego pliku w folderze z częściami — ``copy /b`` (cmd) i ``cat``."""
    name = str(entry["path"]).rsplit("/", 1)[-1]
    suffixes = [_part_suffix(part) for part in entry["parts"]]
    return [
        "        copy /b " + " + ".join(f'"{name}{suffix}"' for suffix in suffixes) + f' "{name}"',
        f'        cat "{name}".{"[0-9]" * (len(suffixes[0]) - 1)} > "{name}"',
    ]


def _part_discs(entry: dict, word: str) -> list[str]:
    """Która część na której płycie, po kilka w wierszu: ``.001 – płyta 1, .002 – płyta 2``."""
    items = [f"{_part_suffix(part)} – {word} {part['disc']}" for part in entry["parts"]]
    return [", ".join(items[start:start + 4]) for start in range(0, len(items), 4)]


def _redundancy(info: dict) -> int | None:
    par2 = info.get("par2")
    return int(par2["redundancy"]) if isinstance(par2, dict) else None


def _encrypted(info: dict) -> bool:
    return isinstance(info.get("encryption"), dict)


def _age_commands(key: str) -> list[str]:
    """Odszyfrowanie klucza i plików programem age z płyty — polecenia te same w każdym języku."""
    return [
        f"        Windows:  tools\\age\\windows-x64\\age.exe -d -o {key} {layout.KEY_FILE}",
        "        Linux:    A=tools/age/linux-x64/age      (ARM: linux-arm64)",
        "        macOS:    A=tools/age/macos-arm64/age    (Intel: macos-x64)",
        f"        Linux, macOS:  chmod +x $A; $A -d -o {key} {layout.KEY_FILE}",
    ]


def _age_loop(key: str) -> list[str]:
    return [
        "        Get-ChildItem data -Recurse -Filter *.age | ForEach-Object {",
        "          $o = $_.FullName -replace '\\.age$'",
        f"          & .\\tools\\age\\windows-x64\\age.exe -d -i {key} -o $o $_.FullName }}",
    ]


def _age_loop_unix(key: str) -> list[str]:
    return [
        "        find data -name '*.age' -exec sh -c \\",
        f"          '\"$0\" -d -i {key} -o \"${{1%.age}}\" \"$1\"' \"$A\" {{}} \\;",
    ]


def _seal(info: dict) -> dict | None:
    seal = info.get("seal")
    return seal if isinstance(seal, dict) and seal.get("kind") else None


def _stamped_name(seal: dict) -> str:
    return seal["stamped"].rsplit("/", 1)[-1]


def _source(info: dict, version: Callable[[str], str], mirror: str, archive: Callable[[str], str]) -> str:
    source = info.get("source") or {}
    if source.get("kind") == "archive":  # archiwum ad hoc (archive.py)
        return archive(str(source.get("name") or ""))
    name = str(source.get("version") or "")
    return version(name) if name else mirror


# ----------------------------------------------------------------------- PL


def _pl_files(num: int) -> str:
    if num == 1:
        word = "plik"
    elif num % 10 in (2, 3, 4) and num % 100 not in (12, 13, 14):
        word = "pliki"
    else:
        word = "plików"
    return f"{_count(num, ' ')} {word}"


def _polish(info: dict) -> list[str]:
    source = _source(info, lambda name: f"wersja kopii {name}", "kopia lustrzana",
                     lambda name: f"archiwum „{name}”")
    position = _set(info)
    lines = [
        f"Etykieta płyty:  {info['label']}",
        *([f"Zestaw:          płyta {position['disc']} z {position['discs']}, zestaw {position['id']}"]
          if position else []),
        f"Nagrana:         {_when(info['created'])}, program {info['generator']}",
        f"Zawartość:       {_pl_files(info['files'])}, {_size(info['bytes'], True)}",
        f"Źródło:          {source}",
        *(["Szyfrowanie:     age — hasło płyty jest na karcie płyty, nie na płycie"] if _encrypted(info) else []),
        "",
        "Płyta jest samodzielna: do odczytania i sprawdzenia plików nie potrzeba",
        "programu Sigelith Backup ani żadnego programu o zamkniętym kodzie.",
        *(["Pliki są zaszyfrowane: do ich odczytu potrzebne jest hasło płyty."] if _encrypted(info) else []),
        "",
    ]
    if position:
        lines += [
            f"Płyta należy do zestawu {position['discs']} płyt. Każda płyta zestawu ma własne",
            "sumy, dane naprawcze i pieczęć. Plik nie jest dzielony między płyty,",
            "chyba że jest większy niż płyta (punkt 1). Który plik leży na której",
            "płycie, zapisuje program Sigelith Backup w rejestrze płyt (folder",
            "„catalog” na kolejnych płytach zestawu).",
            *(["Hasło i klucz płyty są wspólne dla całego zestawu."] if _encrypted(info) else []),
            "",
        ]
    reading = _pl_encrypted_reading() if _encrypted(info) else [
        "   Pliki leżą w folderze „data” w tym samym układzie co w kopii:",
        "   najpierw folder źródła kopii (np. „Dokumenty”), w nim ścieżka",
        "   jak na dysku. Płytę (system plików UDF 2.01) odczyta Windows,",
        "   macOS i Linux — pliki wystarczy skopiować.",
    ]
    if info.get("catalog"):
        reading += [
            "",
            "   W folderze „catalog” jest rejestr wcześniejszych płyt: jakie płyty",
            "   nagrano, co na nich jest (files/) i gdzie leżą (register.json).",
            *(["   Na tej płycie jest zaszyfrowany — odszyfrujesz go jak pliki (punkt c)."]
              if _encrypted(info) else []),
        ]
    tar = _tar(info)
    if tar and _encrypted(info):
        reading += [
            "",
            "   Pliki, których nazwy albo ścieżki są za długie albo niedozwolone",
            f"   w Windows ({_pl_files(tar['files'])}), leżą w archiwum {tar['path']}.",
            "   Po odszyfrowaniu (punkt c) rozpakujesz je obok pozostałych plików:",
            f"   tar -xf {layout.DATA_DIR}\\{layout.LONG_PATHS_TAR} -C {layout.DATA_DIR} (macOS i Linux: ukośniki /).",
            "   Linux nie zapisze nazwy dłuższej niż 255 bajtów (polska litera to",
            "   2 bajty) — takie pliki rozpakujesz w Windows.",
        ]
    elif tar:
        reading += [
            "",
            "   Pliki, których nazwy albo ścieżki są za długie albo niedozwolone",
            f"   w Windows ({_pl_files(tar['files'])}), leżą w archiwum {tar['path']}",
            "   z pełnymi ścieżkami. Rozpakujesz je w wybranym folderze poleceniem",
            f"   tar -xf E:\\{layout.DATA_DIR}\\{layout.LONG_PATHS_TAR} (E: to napęd z płytą;",
            "   macOS i Linux: ścieżka do płyty, np. /media/plyta/data/…).",
            "   Linux nie zapisze nazwy dłuższej niż 255 bajtów (polska litera to",
            "   2 bajty) — takie pliki rozpakujesz w Windows.",
        ]
    folders = _folder_tars(info)
    if folders:
        count = sum(int(item.get("files") or 0) for item in folders)
        example = str(folders[0]["path"])
        reading += [
            "",
            f"   Foldery z mnóstwem drobnych plików ({len(folders)}, razem {_pl_files(count)})",
            "   leżą w archiwach tar w miejscu folderu, z pełnymi ścieżkami — tak",
            "   płyta mieści więcej. Listę archiwów ma opis płyty sigelith-disc.json",
            "   (pole „tar”).",
            *([
                "   Po odszyfrowaniu (punkt c) rozpakujesz je obok pozostałych plików, np.",
                f"   tar -xf {_windows(example.removesuffix(layout.AGE_SUFFIX))} -C {layout.DATA_DIR}",
                "   a wszystkie naraz — w folderze kopii płyty (PowerShell):",
                *_TARS_ENCRYPTED,
            ] if _encrypted(info) else [
                "   Rozpakujesz je w folderze, do którego kopiujesz pliki z „data”, np.",
                f"   tar -xf E:\\{_windows(example)}",
                "   (macOS i Linux: ścieżka do płyty), a wszystkie naraz — w tym",
                "   folderze (PowerShell):",
                *_TARS_PLAIN,
            ]),
        ]
    split = _split(info)
    if split:
        reading += [
            "",
            *([
                "   Pliki większe niż płyta są podzielone na części („.001.age”,",
                "   „.002.age”…), które leżą na kolejnych płytach zestawu. Skopiuj",
                "   każdą płytę zestawu do tego samego folderu (np. C:\\P) — części",
                "   trafią obok siebie. Po odszyfrowaniu (punkt c) sklej je w ich",
                "   folderze: w wierszu polecenia Windows (cmd) poleceniem copy /b,",
                "   w Linuksie i macOS poleceniem cat.",
            ] if _encrypted(info) else [
                "   Pliki większe niż płyta są podzielone na części („.001”, „.002”…),",
                "   które leżą na kolejnych płytach zestawu. Skopiuj folder „data”",
                "   z każdej płyty zestawu do tego samego folderu na dysku — części",
                "   trafią obok siebie — i sklej je w ich folderze: w wierszu polecenia",
                "   Windows (cmd) poleceniem copy /b, w Linuksie i macOS poleceniem cat.",
            ]),
        ]
        for entry in split:
            reading += [
                "",
                f"   • {entry['path']} ({_size(int(entry['size']), True)}), części:",
                *[f"     {line}" for line in _part_discs(entry, "płyta")],
                *_join_commands(entry),
                *(["     SHA-256 całości:", f"     {entry['sha256']}"] if entry.get("sha256") else []),
            ]
    sections = [
        ("JAK ODCZYTAĆ PLIKI", reading),
        ("JAK SPRAWDZIĆ, CZY PLIKI SĄ CAŁE", [
            "   W pliku SHA256SUMS jest suma SHA-256 każdego pliku na płycie.",
            "   W katalogu głównym płyty uruchom:",
            "",
            "   Linux:    sha256sum -c SHA256SUMS",
            "   macOS:    shasum -a 256 -c SHA256SUMS",
            "   Windows (PowerShell):",
            *_windows_sums("BŁĄD"),
            "",
            "   Linux i macOS piszą „OK” przy każdym pliku. Windows wypisuje",
            "   tylko pliki z błędem — brak komunikatów znaczy, że wszystko",
            "   jest całe.",
            *(["   Sumy dotyczą plików na płycie, także zaszyfrowanych — sprawdzisz",
               "   je bez hasła."] if _encrypted(info) else []),
        ]),
    ]
    redundancy = _redundancy(info)
    if redundancy is not None:
        sections.append(("JAK NAPRAWIĆ USZKODZONE PLIKI", [
            f"   W folderze „par2” są dane naprawcze PAR2 ({redundancy}% danych płyty).",
            "   Odtworzą uszkodzone fragmenty plików, jeśli uszkodzeń nie jest",
            "   za dużo. Program par2 jest w folderze „tools/par2” (Windows,",
            "   Linux, macOS), a jego kod źródłowy w „tools/src”. Opis formatu",
            "   PAR2 (gdyby kiedyś trzeba było napisać program od nowa):",
            "   „tools/par2/PAR2-SPECIFICATION-2.0.html”.",
            "",
            "   a) Skopiuj całą płytę do krótkiego folderu na dysku, np. C:\\P",
            "      (plik, którego nie da się odczytać, pomiń — par2 go odtworzy)",
            "      i przejdź do tego folderu.",
            "   b) Uruchom naprawę:",
            "      Windows (PowerShell; na ARM: windows-arm64):",
            *_REPAIR_COMMANDS,
            "   c) Sprawdź sumy jeszcze raz (punkt 2) i nagraj dane na nową płytę.",
            "      par2 nie naprawia własnych plików: jeśli po naprawie błąd pokazują",
            "      już tylko pliki z folderu „par2”, Twoje pliki są całe.",
        ]))
    seal = _seal(info)
    if seal:
        sections.append(("PIECZĘĆ SIGELITH — DOWÓD CZASU", _polish_seal(seal) + ([
            "",
            "   Na tej płycie spis plików i dowody plików są zaszyfrowane (pliki",
            "   „.age” w folderze „seal”) — odszyfruj je jak pliki (punkt 1).",
            "   Oświadczenie, potwierdzenie i podpisy są jawne.",
        ] if _encrypted(info) else [])))
    sections.append(("PRZECHOWYWANIE I KONTROLA", [
        "   • Trzymaj płytę pionowo, w pudełku, w ciemnym, chłodnym i suchym",
        "     miejscu.",
        "   • Nie naklejaj etykiet. Pisz tylko na przezroczystym pierścieniu",
        "     przy środku płyty, markerem bez rozpuszczalnika.",
        *(["   • Płyty zestawu trzymaj razem; na pierścieniu zapisz etykietę",
           f"     i numer płyty w zestawie ({position['disc']}/{position['discs']})."] if position else []),
        *(["   • Co dwa lata sprawdź płytę (punkt 2). Przy błędach napraw pliki",
           "     (punkt 3) i nagraj dane na nową płytę."] if redundancy is not None else
          ["   • Co dwa lata sprawdź płytę (punkt 2). Przy błędach przegraj dane",
           "     na nową płytę, póki da się je odczytać."]),
        "   • Płyta przeżyje napędy: trzymaj działający napęd (np. na USB)",
        "     albo przenieś archiwum na nowszy nośnik, zanim napędy znikną.",
        "   • Płyta nie zastępuje pozostałych kopii: trzymaj też kopię na",
        "     dysku i kopię poza domem (zasada 3-2-1).",
        *(["   • Kartę płyty z hasłem trzymaj osobno od płyty, w bezpiecznym",
           "     miejscu. Bez hasła nikt — także Ty — płyty nie odczyta."] if _encrypted(info) else []),
    ]))
    return lines + _numbered(sections)


def _pl_encrypted_reading() -> list[str]:
    return [
        "   Pliki leżą w folderze „data” w tym samym układzie co w kopii,",
        "   zaszyfrowane w otwartym formacie age (https://c2sp.org/age) — każdy",
        "   ma dopisane „.age”. Potrzebne są: hasło płyty z karty płyty",
        "   i program age z folderu „tools/age” (źródła w „tools/src”, opis",
        "   formatu w „tools/age/AGE-SPECIFICATION-v1.1.0.md”).",
        "",
        "   a) Skopiuj płytę do folderu na dysku, np. C:\\P, i przejdź do niego.",
        "   b) Odszyfruj klucz płyty — program zapyta o hasło płyty; wpisz je",
        "      dokładnie tak jak na karcie, razem z kreskami:",
        *_age_commands("key.txt"),
        "   c) Odszyfruj pliki kluczem płyty (pliki „.age” zostają obok):",
        "      Windows (PowerShell):",
        *_age_loop("key.txt"),
        "      Linux i macOS ($A z punktu b):",
        *_age_loop_unix("key.txt"),
        "   d) Usuń plik key.txt — kto go ma, odczyta płytę bez hasła.",
    ]


def _pl_cosign_item(seal: dict, stamped: str, end: str) -> list[str]:
    if not seal.get("cosign"):
        return []
    return [
        f"   • {stamped}{layout.COSIGN_SUFFIX} — podpisy pod stempel: kwit dziennika",
        f"     i potwierdzenia strażników dziennika („2 z 3”, niżej){end}",
    ]


def _polish_seal(seal: dict) -> list[str]:
    stamped = _stamped_name(seal)
    lines: list[str] = []
    if seal.get("stamped_utc"):
        lines += [
            "   Pliki z tej płyty istniały już w chwili stempla",
            f"   ({_when(seal['stamped_utc'])}) i od tamtej pory się nie zmieniły.",
            "",
        ]
    lines.append("   Folder „seal”:")
    if seal["kind"] == "statement":
        lines += [
            f"   • {stamped} — oświadczenie pieczęci: suma spisu plików",
            "     i korzeń drzewa Merkle'a nad wszystkimi plikami wersji;",
        ]
        if seal.get("beatproof"):
            lines += [
                f"   • {stamped}{layout.BEATPROOF_SUFFIX} — potwierdzenie z publicznego",
                "     dziennika Sigelith dla tego oświadczenia;",
            ]
        lines += _pl_cosign_item(seal, stamped, ";")
        if seal.get("index"):
            lines += [f"   • {layout.INDEX_FILE} — spis plików wersji: ścieżka, rozmiar, SHA-256;"]
        else:
            lines += [
                "   • spisu całej wersji tu nie ma: płyta ma tylko część plików wersji,",
                "     a każdy z nich sprawdza się własnym dowodem;",
            ]
        if seal.get("file_proofs"):
            lines += [
                f"   • {layout.FILE_PROOFS_FILE} — dowód dla każdego pliku z tej płyty,",
                "     jeden plik na wiersz.",
            ]
    else:
        lines += [
            f"   • {stamped} — spis plików wersji (ścieżka, rozmiar, SHA-256);",
            "     to jego suma została oznakowana;",
        ]
        if seal.get("beatproof"):
            lines += [f"   • {stamped}{layout.BEATPROOF_SUFFIX} — potwierdzenie z publicznego dziennika Sigelith"
                      + (";" if seal.get("cosign") else ".")]
        lines += _pl_cosign_item(seal, stamped, ".")
    if seal.get("beatproof"):
        lines += [
            "",
            f"   Najprościej: przeciągnij {stamped} razem z plikiem .beatproof",
            f"   na stronę {PROOF_PAGE} albo otwórz je w programie",
            "   Sigelith Desktop.",
        ]
    if seal.get("cosign"):
        lines += [
            "",
            "   Stempel popierają trzy niezależne podpisy: klucz dziennika Sigelith",
            "   i dwaj strażnicy dziennika — programy na osobnych serwerach (AWS",
            "   i niezależny operator), które co minutę podpisują stan dziennika",
            "   czasem z własnego zegara. Wystarczą dowolne dwa, więc dowód nie",
            "   zależy od jednego serwera ani od jednego klucza.",
        ]
    lines += ["", "   Bez żadnego programu:"]
    if seal["kind"] == "statement":
        steps = [[f"SHA-256 pliku {layout.INDEX_FILE} = wiersz „index-sha256” w oświadczeniu;"]] if seal.get(
            "index") else []
        steps += [
            [f"dowód pliku (wiersz {layout.FILE_PROOFS_FILE}): SHA-256 pliku = „sha256”,",
             "długość = „size”, SHA-256 ścieżki „path” (UTF-8) = „path_sha256”;",
             "liść = SHA-256(0x00 || salt || sha256 || size jako 8 bajtów",
             "big-endian || path_sha256); potem kolejno dla każdego kroku",
             "„merkle_path”: SHA-256(0x01 || lewy || prawy), gdzie „side”",
             "mówi, po której stronie stoi sąsiad. Wynik = „files-root”",
             "w oświadczeniu;"],
            [f"SHA-256 pliku {stamped} = „digest” w pliku .beatproof,",
             f"a sam .beatproof sprawdza się według {SPEC_PAGE}"] if seal.get("beatproof") else
            [f"SHA-256 pliku {stamped} = skrót w adresie pełnego dowodu (niżej)."],
        ]
        if seal.get("cosign"):
            steps.append([f"podpisy „2 z 3” ({stamped}{layout.COSIGN_SUFFIX}) sprawdza się",
                          "według pola „how_to_verify” w tym pliku; klucze strażników:",
                          f"{SPEC_PAGE}#cosigners"])
        lines += _lettered(steps)
    elif seal.get("beatproof"):
        lines += [
            f"   SHA-256 pliku {stamped} = „digest” w pliku .beatproof, a sumy plików",
            f"   z płyty = sumy w {stamped}. Sam .beatproof sprawdza się według",
            f"   {SPEC_PAGE}",
        ]
        if seal.get("cosign"):
            lines += [
                f"   Podpisy „2 z 3” ({stamped}{layout.COSIGN_SUFFIX}) sprawdza się według pola",
                f"   „how_to_verify” w tym pliku; klucze strażników: {SPEC_PAGE}#cosigners",
            ]
    else:
        lines += [
            f"   SHA-256 pliku {stamped} = skrót w adresie pełnego dowodu (niżej), a sumy",
            f"   plików z płyty = sumy w {stamped}.",
        ]
    status = seal.get("status")
    if status == "pending":
        lines += [
            "",
            "   Gdy nagrywano płytę, pieczęć czekała jeszcze na zapis w dzienniku",
            "   Sigelith. Jeśli zapisano ją później, potwierdzenie znajdziesz",
            "   po skrócie pieczęci:",
            f"   {seal['proof_page']}",
        ]
    elif status != "complete":
        lines += [
            "",
            "   Gdy nagrywano płytę, pieczęć nie była jeszcze pełna (podpis",
            "   tygodnia albo kotwica w Bitcoinie dochodzą później). Pełny dowód",
            "   znajdziesz po skrócie pieczęci:",
            f"   {seal['proof_page']}",
        ]
    if status != "complete":
        lines += [
            "   Dziennik Sigelith jest publiczny, a jego kopie trzymają niezależni",
            f"   świadkowie ({WITNESSES}).",
        ]
    return lines


# ----------------------------------------------------------------------- EN


def _english(info: dict) -> list[str]:
    files = info["files"]
    source = _source(info, lambda name: f"backup version {name}", "mirror backup", lambda name: f'archive "{name}"')
    position = _set(info)
    lines = [
        f"Disc label:  {info['label']}",
        *([f"Set:         disc {position['disc']} of {position['discs']}, set {position['id']}"] if position else []),
        f"Recorded:    {_when(info['created'])} with {info['generator']}",
        f"Contents:    {_count(files, ',')} {'file' if files == 1 else 'files'}, {_size(info['bytes'], False)}",
        f"Source:      {source}",
        *(["Encryption:  age — the disc password is on the disc card, not on the disc"] if _encrypted(info) else []),
        "",
        "This disc is self-contained: reading and checking the files needs",
        "neither Sigelith Backup nor any closed-source program.",
        *(["The files are encrypted: reading them needs the disc password."] if _encrypted(info) else []),
        "",
    ]
    if position:
        lines += [
            f"This disc belongs to a set of {position['discs']} discs. Each disc of the set has its",
            "own checksums, recovery data and seal. A file is not split across",
            "discs unless it is larger than a disc (point 1). Sigelith Backup keeps",
            "track of which file is on which disc in its disc register (the folder",
            '"catalog" on the later discs of the set).',
            *(["The password and the disc key are the same for the whole set."] if _encrypted(info) else []),
            "",
        ]
    reading = _en_encrypted_reading() if _encrypted(info) else [
        '   The files are in the folder "data", laid out as in the backup:',
        '   first the backup source folder (e.g. "Documents"), then the path',
        "   as it was on the disk. Windows, macOS and Linux read this disc",
        "   (UDF 2.01 file system) — just copy the files.",
    ]
    if info.get("catalog"):
        reading += [
            "",
            '   The folder "catalog" holds the register of earlier discs: which',
            "   discs were recorded, what is on them (files/) and where they are",
            "   kept (register.json).",
            *(["   On this disc it is encrypted — decrypt it like the files (step c)."]
              if _encrypted(info) else []),
        ]
    tar = _tar(info)
    if tar and _encrypted(info):
        count = tar["files"]
        reading += [
            "",
            "   Files whose names or paths are too long or not allowed in Windows",
            f"   ({_count(count, ',')} {'file' if count == 1 else 'files'}) are in the archive {tar['path']}. After",
            "   decrypting (step c) extract them next to the other files:",
            f"   tar -xf {layout.DATA_DIR}\\{layout.LONG_PATHS_TAR} -C {layout.DATA_DIR} (macOS and Linux: slashes /).",
            "   Linux cannot store a name longer than 255 bytes (a letter like ż",
            "   takes 2) — extract such files in Windows.",
        ]
    elif tar:
        count = tar["files"]
        reading += [
            "",
            "   Files whose names or paths are too long or not allowed in Windows",
            f"   ({_count(count, ',')} {'file' if count == 1 else 'files'}) are in the archive {tar['path']} with their",
            "   full paths. Extract them in a folder of your choice with",
            f"   tar -xf E:\\{layout.DATA_DIR}\\{layout.LONG_PATHS_TAR} (E: is the drive with the disc;",
            "   macOS and Linux: the path to the disc, e.g. /media/disc/data/…).",
            "   Linux cannot store a name longer than 255 bytes (a letter like ż",
            "   takes 2) — extract such files in Windows.",
        ]
    folders = _folder_tars(info)
    if folders:
        count = sum(int(item.get("files") or 0) for item in folders)
        example = str(folders[0]["path"])
        reading += [
            "",
            f"   Folders with very many small files ({len(folders)}, {_count(count, ',')} files in all)",
            "   are in tar archives in place of the folder, with full paths — this",
            "   way the disc holds more. The disc description sigelith-disc.json",
            '   lists the archives (the field "tar").',
            *([
                "   After decrypting (step c) extract them next to the other files, e.g.",
                f"   tar -xf {_windows(example.removesuffix(layout.AGE_SUFFIX))} -C {layout.DATA_DIR}",
                "   or all at once, in the folder with the copy of the disc (PowerShell):",
                *_TARS_ENCRYPTED,
            ] if _encrypted(info) else [
                '   Extract them in the folder you copy the files from "data" to, e.g.',
                f"   tar -xf E:\\{_windows(example)}",
                "   (macOS and Linux: the path to the disc), or all at once, in that",
                "   folder (PowerShell):",
                *_TARS_PLAIN,
            ]),
        ]
    split = _split(info)
    if split:
        reading += [
            "",
            *([
                '   Files larger than a disc are split into parts (".001.age",',
                '   ".002.age"…) on consecutive discs of the set. Copy each disc of the',
                "   set to the same folder (e.g. C:\\P) — the parts end up side by",
                "   side. After decrypting (step c) join them in their folder: in the",
                "   Windows command prompt (cmd) with copy /b, in Linux and macOS with",
                "   cat.",
            ] if _encrypted(info) else [
                '   Files larger than a disc are split into parts (".001", ".002"…)',
                '   on consecutive discs of the set. Copy the folder "data" of each disc',
                "   of the set to the same folder on a disk — the parts end up side by",
                "   side — and join them in their folder: in the Windows command prompt",
                "   (cmd) with copy /b, in Linux and macOS with cat.",
            ]),
        ]
        for entry in split:
            reading += [
                "",
                f"   • {entry['path']} ({_size(int(entry['size']), False)}), parts:",
                *[f"     {line}" for line in _part_discs(entry, "disc")],
                *_join_commands(entry),
                *(["     SHA-256 of the whole file:", f"     {entry['sha256']}"] if entry.get("sha256") else []),
            ]
    sections = [
        ("HOW TO READ THE FILES", reading),
        ("HOW TO CHECK THAT THE FILES ARE INTACT", [
            "   The file SHA256SUMS lists the SHA-256 of every file on the disc.",
            "   In the root folder of the disc run:",
            "",
            "   Linux:    sha256sum -c SHA256SUMS",
            "   macOS:    shasum -a 256 -c SHA256SUMS",
            "   Windows (PowerShell):",
            *_windows_sums("BAD"),
            "",
            '   Linux and macOS print "OK" for each file. Windows prints only the',
            "   files that fail — no output means everything is intact.",
            *(["   The hashes cover the files as stored, the encrypted ones too — no",
               "   password is needed to check them."] if _encrypted(info) else []),
        ]),
    ]
    redundancy = _redundancy(info)
    if redundancy is not None:
        sections.append(("HOW TO REPAIR DAMAGED FILES", [
            f'   The folder "par2" holds PAR2 recovery data ({redundancy}% of the data on',
            "   the disc). It rebuilds damaged parts of files as long as the damage",
            '   is not too large. The par2 program is in "tools/par2" (Windows,',
            '   Linux, macOS) and its source code in "tools/src". The PAR2 format',
            "   (should a program ever have to be written anew) is described in",
            '   "tools/par2/PAR2-SPECIFICATION-2.0.html".',
            "",
            "   a) Copy the whole disc to a short folder on a disk, e.g. C:\\P (skip",
            "      any file that cannot be read — par2 will rebuild it) and go to",
            "      that folder.",
            "   b) Run the repair:",
            "      Windows (PowerShell; on ARM: windows-arm64):",
            *_REPAIR_COMMANDS,
            "   c) Check the hashes again (point 2) and record the data on a new",
            "      disc.",
            "      par2 does not repair its own files: if after the repair only files",
            '      in the "par2" folder still fail, your files are intact.',
        ]))
    seal = _seal(info)
    if seal:
        sections.append(("SIGELITH SEAL — PROOF OF TIME", _english_seal(seal) + ([
            "",
            "   On this disc the file list and the file proofs are encrypted",
            '   (".age" files in the folder "seal") — decrypt them like the files',
            "   (point 1). The statement, the receipt and the signatures are not",
            "   encrypted.",
        ] if _encrypted(info) else [])))
    sections.append(("STORAGE AND CHECKS", [
        "   • Keep the disc upright in its case, in a dark, cool and dry place.",
        "   • Do not stick labels on it. Write only on the clear ring in the",
        "     middle, with a solvent-free marker.",
        *(["   • Keep the discs of the set together; write the label and the number",
           f"     of the disc in the set ({position['disc']}/{position['discs']}) on the clear ring."]
          if position else []),
        *(["   • Check the disc every two years (point 2). If errors appear, repair",
           "     the files (point 3) and record the data on a new disc."] if redundancy is not None else
          ["   • Check the disc every two years (point 2). If errors appear, copy",
           "     the data to a new disc while it can still be read."]),
        "   • The disc will outlive its drives: keep a working drive (e.g. USB)",
        "     or move the archive to newer media before drives disappear.",
        "   • The disc does not replace your other backups: also keep a copy on",
        "     a disk and one away from home (the 3-2-1 rule).",
        *(["   • Keep the disc card with the password apart from the disc, in a safe",
           "     place. Without the password nobody — you included — can read it."] if _encrypted(info) else []),
    ]))
    return lines + _numbered(sections)


def _en_cosign_item(seal: dict, stamped: str, end: str) -> list[str]:
    if not seal.get("cosign"):
        return []
    return [
        f"   • {stamped}{layout.COSIGN_SUFFIX} — signatures backing the stamp: the",
        '     log receipt and the confirmations of the log cosigners ("2 of 3",',
        f"     below){end}",
    ]


def _en_encrypted_reading() -> list[str]:
    return [
        '   The files are in the folder "data", laid out as in the backup and',
        "   encrypted in the open age format (https://c2sp.org/age) — each one",
        '   ends in ".age". You need the disc password from the disc card and',
        '   the age program from the folder "tools/age" (source in "tools/src",',
        '   the format described in "tools/age/AGE-SPECIFICATION-v1.1.0.md").',
        "",
        "   a) Copy the disc to a folder on a disk, e.g. C:\\P, and go there.",
        "   b) Decrypt the disc key — the program asks for the disc password;",
        "      type it exactly as on the card, dashes included:",
        *_age_commands("key.txt"),
        '   c) Decrypt the files with the disc key (the ".age" files stay):',
        "      Windows (PowerShell):",
        *_age_loop("key.txt"),
        "      Linux and macOS ($A from step b):",
        *_age_loop_unix("key.txt"),
        "   d) Delete key.txt — whoever has it can read the disc without the",
        "      password.",
    ]


def _english_seal(seal: dict) -> list[str]:
    stamped = _stamped_name(seal)
    lines: list[str] = []
    if seal.get("stamped_utc"):
        lines += [
            "   The files on this disc already existed at the time of the stamp",
            f"   ({_when(seal['stamped_utc'])}) and have not changed since.",
            "",
        ]
    lines.append('   Folder "seal":')
    if seal["kind"] == "statement":
        lines += [
            f"   • {stamped} — the seal statement: the hash of the file list",
            "     and the Merkle root over all files of the version;",
        ]
        if seal.get("beatproof"):
            lines += [
                f"   • {stamped}{layout.BEATPROOF_SUFFIX} — the receipt from the public",
                "     Sigelith log for this statement;",
            ]
        lines += _en_cosign_item(seal, stamped, ";")
        if seal.get("index"):
            lines += [f"   • {layout.INDEX_FILE} — the list of files of the version: path, size, SHA-256;"]
        else:
            lines += [
                "   • the list of the whole version is not here: the disc holds only part",
                "     of the version's files, and each of them is checked with its own proof;",
            ]
        if seal.get("file_proofs"):
            lines += [
                f"   • {layout.FILE_PROOFS_FILE} — a proof for each file on this disc,",
                "     one file per line.",
            ]
    else:
        lines += [
            f"   • {stamped} — the list of files of the version (path, size,",
            "     SHA-256); its hash is what was stamped;",
        ]
        if seal.get("beatproof"):
            lines += [f"   • {stamped}{layout.BEATPROOF_SUFFIX} — the receipt from the public Sigelith log"
                      + (";" if seal.get("cosign") else ".")]
        lines += _en_cosign_item(seal, stamped, ".")
    if seal.get("beatproof"):
        lines += [
            "",
            f"   The easy way: drop {stamped} together with its .beatproof file",
            f"   on {PROOF_PAGE} or open them in Sigelith Desktop.",
        ]
    if seal.get("cosign"):
        lines += [
            "",
            "   Three independent signatures back the stamp: the Sigelith log key",
            "   and two log cosigners — programs on separate servers (AWS and an",
            "   independent operator) that sign the state of the log every minute",
            "   with time from their own clock. Any two are enough, so the proof",
            "   does not depend on a single server or a single key.",
        ]
    lines += ["", "   Without any program:"]
    if seal["kind"] == "statement":
        steps = [[f'SHA-256 of {layout.INDEX_FILE} = the "index-sha256" line of the statement;']] if seal.get(
            "index") else []
        steps += [
            [f"file proof (a line of {layout.FILE_PROOFS_FILE}): SHA-256 of the file =",
             '"sha256", its length = "size", SHA-256 of "path" (UTF-8) =',
             '"path_sha256"; leaf = SHA-256(0x00 || salt || sha256 || size as',
             "8-byte big-endian || path_sha256); then for each step of",
             '"merkle_path": SHA-256(0x01 || left || right), where "side" is',
             'the side of the sibling. The result = "files-root" in the',
             "statement;"],
            [f'SHA-256 of {stamped} = "digest" in the .beatproof file;',
             "the .beatproof itself is verified as described at",
             f"{SPEC_PAGE}"] if seal.get("beatproof") else
            [f"SHA-256 of {stamped} = the hash in the address of the complete proof (below)."],
        ]
        if seal.get("cosign"):
            steps.append([f'the "2 of 3" signatures ({stamped}{layout.COSIGN_SUFFIX}) are checked',
                          'as its "how_to_verify" field describes; cosigner keys:',
                          f"{SPEC_PAGE}#cosigners"])
        lines += _lettered(steps)
    elif seal.get("beatproof"):
        lines += [
            f'   SHA-256 of {stamped} = "digest" in the .beatproof file, and the',
            f"   hashes of the files on the disc = the hashes in {stamped}. The",
            f"   .beatproof itself is verified as described at {SPEC_PAGE}",
        ]
        if seal.get("cosign"):
            lines += [
                f'   The "2 of 3" signatures ({stamped}{layout.COSIGN_SUFFIX}) are checked as',
                f'   its "how_to_verify" field describes; cosigner keys: {SPEC_PAGE}#cosigners',
            ]
    else:
        lines += [
            f"   SHA-256 of {stamped} = the hash in the address of the complete proof",
            f"   (below), and the hashes of the files on the disc = the hashes in {stamped}.",
        ]
    status = seal.get("status")
    if status == "pending":
        lines += [
            "",
            "   When this disc was recorded, the seal was still waiting to be",
            "   entered in the Sigelith log. If it was entered later, the receipt",
            "   is available by the hash of the seal:",
            f"   {seal['proof_page']}",
        ]
    elif status != "complete":
        lines += [
            "",
            "   When this disc was recorded, the seal was not yet complete (the",
            "   weekly signature or the Bitcoin anchor comes later). The complete",
            "   proof is available by the hash of the seal:",
            f"   {seal['proof_page']}",
        ]
    if status != "complete":
        lines += [
            "   The Sigelith log is public, and independent witnesses keep copies",
            f"   of it ({WITNESSES}).",
        ]
    return lines


# ----------------------------------------------------------------------- DE


def _german(info: dict) -> list[str]:
    files = info["files"]
    source = _source(info, lambda name: f"Sicherungsversion {name}", "Spiegelsicherung",
                     lambda name: f"Archiv „{name}“")
    position = _set(info)
    lines = [
        f"Etikett der Disc:  {info['label']}",
        *([f"Satz:              Disc {position['disc']} von {position['discs']}, Satz {position['id']}"]
          if position else []),
        f"Gebrannt:          {_when(info['created'])} mit {info['generator']}",
        f"Inhalt:            {_count(files, '.')} {'Datei' if files == 1 else 'Dateien'}, {_size(info['bytes'], True)}",
        f"Quelle:            {source}",
        *(["Verschlüsselung:   age — Passwort auf der Disc-Karte, nicht auf der Disc"]
          if _encrypted(info) else []),
        "",
        "Diese Disc ist eigenständig: Zum Lesen und Prüfen der Dateien braucht",
        "man weder Sigelith Backup noch ein Programm mit geschlossenem Quellcode.",
        *(["Die Dateien sind verschlüsselt: Zum Lesen braucht man das Passwort der Disc."]
          if _encrypted(info) else []),
        "",
    ]
    if position:
        lines += [
            f"Diese Disc gehört zu einem Satz aus {position['discs']} Discs. Jede Disc des Satzes",
            "hat eigene Prüfsummen, Wiederherstellungsdaten und ein eigenes Siegel.",
            "Eine Datei wird nur dann auf mehrere Discs verteilt, wenn sie größer",
            "als eine Disc ist (Punkt 1). Welche Datei auf welcher Disc liegt, hält",
            "Sigelith Backup im Disc-Verzeichnis fest (Ordner „catalog“ auf den",
            "späteren Discs des Satzes).",
            *(["Passwort und Schlüssel der Disc gelten für den ganzen Satz."] if _encrypted(info) else []),
            "",
        ]
    reading = _de_encrypted_reading() if _encrypted(info) else [
        "   Die Dateien liegen im Ordner „data“, angeordnet wie in der",
        "   Sicherung: zuerst der Quellordner der Sicherung (z. B.",
        "   „Dokumente“), darin der Pfad wie auf dem Datenträger. Windows,",
        "   macOS und Linux lesen diese Disc (Dateisystem UDF 2.01) — die",
        "   Dateien einfach kopieren.",
    ]
    if info.get("catalog"):
        reading += [
            "",
            "   Der Ordner „catalog“ enthält das Verzeichnis früherer Discs: welche",
            "   Discs gebrannt wurden, was darauf ist (files/) und wo sie liegen",
            "   (register.json).",
            *(["   Auf dieser Disc ist es verschlüsselt — wie die Dateien entschlüsseln",
               "   (Schritt c)."] if _encrypted(info) else []),
        ]
    tar = _tar(info)
    if tar and _encrypted(info):
        count = tar["files"]
        reading += [
            "",
            "   Dateien, deren Namen oder Pfade zu lang oder in Windows nicht",
            f"   erlaubt sind ({_count(count, '.')} {'Datei' if count == 1 else 'Dateien'}), liegen im Archiv {tar['path']}.",
            "   Nach dem Entschlüsseln (Schritt c) neben die übrigen Dateien entpacken:",
            f"   tar -xf {layout.DATA_DIR}\\{layout.LONG_PATHS_TAR} -C {layout.DATA_DIR} (macOS und Linux: Schrägstriche /).",
            "   Linux speichert keine Namen über 255 Byte (ein Buchstabe wie ż",
            "   braucht 2) — solche Dateien unter Windows entpacken.",
        ]
    elif tar:
        count = tar["files"]
        reading += [
            "",
            "   Dateien, deren Namen oder Pfade zu lang oder in Windows nicht",
            f"   erlaubt sind ({_count(count, '.')} {'Datei' if count == 1 else 'Dateien'}), liegen im Archiv {tar['path']}",
            "   mit ihren vollständigen Pfaden. Entpacken in einem beliebigen Ordner",
            f"   mit tar -xf E:\\{layout.DATA_DIR}\\{layout.LONG_PATHS_TAR} (E: ist das Laufwerk mit",
            "   der Disc; macOS und Linux: Pfad zur Disc, z. B. /media/disc/data/…).",
            "   Linux speichert keine Namen über 255 Byte (ein Buchstabe wie ż",
            "   braucht 2) — solche Dateien unter Windows entpacken.",
        ]
    folders = _folder_tars(info)
    if folders:
        count = sum(int(item.get("files") or 0) for item in folders)
        example = str(folders[0]["path"])
        reading += [
            "",
            f"   Ordner mit sehr vielen kleinen Dateien ({len(folders)}, zusammen {_count(count, '.')} Dateien)",
            "   liegen als tar-Archive an der Stelle des Ordners, mit vollständigen",
            "   Pfaden — so passt mehr auf die Disc. Die Liste der Archive steht in",
            "   der Beschreibung sigelith-disc.json (Feld „tar“).",
            *([
                "   Nach dem Entschlüsseln (Schritt c) neben die übrigen Dateien",
                "   entpacken, z. B.",
                f"   tar -xf {_windows(example.removesuffix(layout.AGE_SUFFIX))} -C {layout.DATA_DIR}",
                "   oder alle auf einmal, im Ordner mit der Kopie der Disc (PowerShell):",
                *_TARS_ENCRYPTED,
            ] if _encrypted(info) else [
                "   Entpacken im Ordner, in den die Dateien aus „data“ kopiert werden,",
                "   z. B.",
                f"   tar -xf E:\\{_windows(example)}",
                "   (macOS und Linux: Pfad zur Disc), oder alle auf einmal in diesem",
                "   Ordner (PowerShell):",
                *_TARS_PLAIN,
            ]),
        ]
    split = _split(info)
    if split:
        reading += [
            "",
            *([
                "   Dateien, die größer als eine Disc sind, sind in Teile geteilt",
                "   („.001.age“, „.002.age“…), die auf aufeinanderfolgenden Discs des",
                "   Satzes liegen. Jede Disc des Satzes in denselben Ordner kopieren",
                "   (z. B. C:\\P) — die Teile landen nebeneinander. Nach dem",
                "   Entschlüsseln (Schritt c) die Teile in ihrem Ordner zusammenfügen:",
                "   in der Windows-Eingabeaufforderung (cmd) mit copy /b, unter Linux",
                "   und macOS mit cat.",
            ] if _encrypted(info) else [
                "   Dateien, die größer als eine Disc sind, sind in Teile geteilt",
                "   („.001“, „.002“…), die auf aufeinanderfolgenden Discs des Satzes",
                "   liegen. Den Ordner „data“ jeder Disc des Satzes in denselben Ordner",
                "   auf einem Datenträger kopieren — die Teile landen nebeneinander —",
                "   und sie in ihrem Ordner zusammenfügen: in der Windows-",
                "   Eingabeaufforderung (cmd) mit copy /b, unter Linux und macOS mit cat.",
            ]),
        ]
        for entry in split:
            reading += [
                "",
                f"   • {entry['path']} ({_size(int(entry['size']), True)}), Teile:",
                *[f"     {line}" for line in _part_discs(entry, "Disc")],
                *_join_commands(entry),
                *(["     SHA-256 der ganzen Datei:", f"     {entry['sha256']}"] if entry.get("sha256") else []),
            ]
    sections = [
        ("SO LIEST MAN DIE DATEIEN", reading),
        ("SO PRÜFT MAN, OB DIE DATEIEN UNVERSEHRT SIND", [
            "   Die Datei SHA256SUMS enthält die SHA-256-Prüfsumme jeder Datei auf",
            "   der Disc. Im Hauptverzeichnis der Disc ausführen:",
            "",
            "   Linux:    sha256sum -c SHA256SUMS",
            "   macOS:    shasum -a 256 -c SHA256SUMS",
            "   Windows (PowerShell):",
            *_windows_sums("FEHLER"),
            "",
            "   Linux und macOS melden „OK“ für jede Datei. Windows zeigt nur",
            "   fehlerhafte Dateien an — keine Ausgabe bedeutet, dass alles",
            "   unversehrt ist.",
            *(["   Die Prüfsummen gelten für die Dateien, wie sie auf der Disc liegen,",
               "   auch für die verschlüsselten — dafür braucht man kein Passwort."]
              if _encrypted(info) else []),
        ]),
    ]
    redundancy = _redundancy(info)
    if redundancy is not None:
        sections.append(("SO REPARIERT MAN BESCHÄDIGTE DATEIEN", [
            f"   Der Ordner „par2“ enthält PAR2-Wiederherstellungsdaten ({redundancy} % der",
            "   Daten auf der Disc). Sie stellen beschädigte Teile von Dateien",
            "   wieder her, solange die Schäden nicht zu groß sind. Das Programm",
            "   par2 liegt in „tools/par2“ (Windows, Linux, macOS), sein Quellcode",
            "   in „tools/src“. Das Format PAR2 (falls je ein Programm neu",
            "   geschrieben werden muss) beschreibt",
            "   „tools/par2/PAR2-SPECIFICATION-2.0.html“.",
            "",
            "   a) Die ganze Disc in einen kurzen Ordner auf einem Datenträger",
            "      kopieren, z. B. C:\\P (unlesbare Dateien auslassen — par2 stellt",
            "      sie wieder her), und in diesen Ordner wechseln.",
            "   b) Reparatur starten:",
            "      Windows (PowerShell; auf ARM: windows-arm64):",
            *_REPAIR_COMMANDS,
            "   c) Die Prüfsummen erneut prüfen (Punkt 2) und die Daten auf eine",
            "      neue Disc brennen.",
            "      par2 repariert seine eigenen Dateien nicht: Melden nach der",
            "      Reparatur nur noch Dateien im Ordner „par2“ Fehler, sind die",
            "      Dateien unversehrt.",
        ]))
    seal = _seal(info)
    if seal:
        sections.append(("SIGELITH-SIEGEL — ZEITNACHWEIS", _german_seal(seal) + ([
            "",
            "   Auf dieser Disc sind die Dateiliste und die Dateinachweise",
            "   verschlüsselt („.age“-Dateien im Ordner „seal“) — wie die Dateien",
            "   entschlüsseln (Punkt 1). Erklärung, Bestätigung und Signaturen",
            "   sind unverschlüsselt.",
        ] if _encrypted(info) else [])))
    sections.append(("AUFBEWAHRUNG UND KONTROLLE", [
        "   • Die Disc senkrecht in der Hülle lagern, dunkel, kühl und trocken.",
        "   • Keine Etiketten aufkleben. Nur auf den durchsichtigen Ring in der",
        "     Mitte schreiben, mit einem lösungsmittelfreien Stift.",
        *(["   • Die Discs des Satzes zusammen aufbewahren; Etikett und Nummer der",
           f"     Disc im Satz ({position['disc']}/{position['discs']}) auf den durchsichtigen Ring schreiben."]
          if position else []),
        *(["   • Alle zwei Jahre die Disc prüfen (Punkt 2). Bei Fehlern die Dateien",
           "     reparieren (Punkt 3) und die Daten auf eine neue Disc brennen."]
          if redundancy is not None else
          ["   • Alle zwei Jahre die Disc prüfen (Punkt 2). Bei Fehlern die Daten",
           "     auf eine neue Disc übertragen, solange sie sich noch lesen lassen."]),
        "   • Die Disc überlebt die Laufwerke: ein funktionierendes Laufwerk",
        "     aufbewahren (z. B. per USB) oder das Archiv rechtzeitig auf ein",
        "     neueres Medium umziehen.",
        "   • Die Disc ersetzt die anderen Sicherungen nicht: auch eine Kopie",
        "     auf einer Festplatte und eine außer Haus aufbewahren",
        "     (3-2-1-Regel).",
        *(["   • Die Disc-Karte mit dem Passwort getrennt von der Disc sicher",
           "     aufbewahren. Ohne Passwort kann niemand die Disc lesen — auch",
           "     der Eigentümer nicht."] if _encrypted(info) else []),
    ]))
    return lines + _numbered(sections)


def _de_encrypted_reading() -> list[str]:
    return [
        "   Die Dateien liegen im Ordner „data“, angeordnet wie in der",
        "   Sicherung, verschlüsselt im offenen Format age",
        "   (https://c2sp.org/age) — jede endet auf „.age“. Man braucht das",
        "   Passwort von der Disc-Karte und das Programm age aus dem Ordner",
        "   „tools/age“ (Quellcode in „tools/src“, das Format beschreibt",
        "   „tools/age/AGE-SPECIFICATION-v1.1.0.md“).",
        "",
        "   a) Die Disc in einen Ordner auf einem Datenträger kopieren, z. B.",
        "      C:\\P, und in diesen Ordner wechseln.",
        "   b) Den Schlüssel der Disc entschlüsseln — das Programm fragt nach",
        "      dem Passwort; genau wie auf der Karte eingeben, mit Bindestrichen:",
        *_age_commands("key.txt"),
        "   c) Die Dateien mit dem Schlüssel entschlüsseln (die „.age“-Dateien",
        "      bleiben daneben):",
        "      Windows (PowerShell):",
        *_age_loop("key.txt"),
        "      Linux und macOS ($A aus Schritt b):",
        *_age_loop_unix("key.txt"),
        "   d) key.txt löschen — wer die Datei hat, liest die Disc ohne",
        "      Passwort.",
    ]


def _de_cosign_item(seal: dict, stamped: str, end: str) -> list[str]:
    if not seal.get("cosign"):
        return []
    return [
        f"   • {stamped}{layout.COSIGN_SUFFIX} — Signaturen zum Stempel: die",
        "     Quittung des Protokolls und die Bestätigungen der Mitunterzeichner",
        f"     („2 von 3“, unten){end}",
    ]


def _german_seal(seal: dict) -> list[str]:
    stamped = _stamped_name(seal)
    lines: list[str] = []
    if seal.get("stamped_utc"):
        lines += [
            "   Die Dateien auf dieser Disc existierten bereits zum Zeitpunkt des",
            f"   Stempels ({_when(seal['stamped_utc'])}) und sind seitdem unverändert.",
            "",
        ]
    lines.append("   Ordner „seal“:")
    if seal["kind"] == "statement":
        lines += [
            f"   • {stamped} — die Siegelerklärung: Prüfsumme der Dateiliste",
            "     und Merkle-Wurzel über alle Dateien der Version;",
        ]
        if seal.get("beatproof"):
            lines += [
                f"   • {stamped}{layout.BEATPROOF_SUFFIX} — die Bestätigung aus dem",
                "     öffentlichen Sigelith-Protokoll für diese Erklärung;",
            ]
        lines += _de_cosign_item(seal, stamped, ";")
        if seal.get("index"):
            lines += [f"   • {layout.INDEX_FILE} — die Dateiliste der Version: Pfad, Größe, SHA-256;"]
        else:
            lines += [
                "   • die Dateiliste der ganzen Version fehlt hier: Die Disc enthält nur",
                "     einen Teil der Dateien, und jede wird mit ihrem eigenen Nachweis geprüft;",
            ]
        if seal.get("file_proofs"):
            lines += [
                f"   • {layout.FILE_PROOFS_FILE} — ein Nachweis für jede Datei auf dieser",
                "     Disc, eine Datei pro Zeile.",
            ]
    else:
        lines += [
            f"   • {stamped} — die Dateiliste der Version (Pfad, Größe, SHA-256);",
            "     gestempelt wurde ihre Prüfsumme;",
        ]
        if seal.get("beatproof"):
            lines += [
                f"   • {stamped}{layout.BEATPROOF_SUFFIX} — die Bestätigung aus dem",
                "     öffentlichen Sigelith-Protokoll" + (";" if seal.get("cosign") else "."),
            ]
        lines += _de_cosign_item(seal, stamped, ".")
    if seal.get("beatproof"):
        lines += [
            "",
            f"   Am einfachsten: {stamped} zusammen mit der .beatproof-Datei",
            f"   auf {PROOF_PAGE} ziehen oder in Sigelith Desktop öffnen.",
        ]
    if seal.get("cosign"):
        lines += [
            "",
            "   Drei unabhängige Signaturen stützen den Stempel: der Schlüssel des",
            "   Sigelith-Protokolls und zwei Mitunterzeichner — Programme auf eigenen",
            "   Servern (AWS und ein unabhängiger Betreiber), die jede Minute den",
            "   Stand des Protokolls mit der Zeit ihrer eigenen Uhr signieren. Zwei",
            "   beliebige genügen; der Nachweis hängt also an keinem einzelnen Server",
            "   und an keinem einzelnen Schlüssel.",
        ]
    lines += ["", "   Ohne jedes Programm:"]
    if seal["kind"] == "statement":
        steps = [[f"SHA-256 von {layout.INDEX_FILE} = Zeile „index-sha256“ der Erklärung;"]] if seal.get(
            "index") else []
        steps += [
            [f"Dateinachweis (eine Zeile von {layout.FILE_PROOFS_FILE}): SHA-256 der",
             "Datei = „sha256“, Länge = „size“, SHA-256 von „path“ (UTF-8) =",
             "„path_sha256“; Blatt = SHA-256(0x00 || salt || sha256 || size als",
             "8 Byte big-endian || path_sha256); danach für jeden Schritt von",
             "„merkle_path“: SHA-256(0x01 || links || rechts), wobei „side“",
             "die Seite des Nachbarn angibt. Ergebnis = „files-root“ der",
             "Erklärung;"],
            [f"SHA-256 von {stamped} = „digest“ in der .beatproof-Datei;",
             "die .beatproof-Datei selbst prüft man wie unter",
             f"{SPEC_PAGE} beschrieben."] if seal.get("beatproof") else
            [f"SHA-256 von {stamped} = die Prüfsumme in der Adresse des",
             "vollständigen Nachweises (unten)."],
        ]
        if seal.get("cosign"):
            steps.append([f"die Signaturen „2 von 3“ ({stamped}{layout.COSIGN_SUFFIX})",
                          "prüft man wie im Feld „how_to_verify“ dieser Datei beschrieben;",
                          f"Schlüssel der Mitunterzeichner: {SPEC_PAGE}#cosigners"])
        lines += _lettered(steps)
    elif seal.get("beatproof"):
        lines += [
            f"   SHA-256 von {stamped} = „digest“ in der .beatproof-Datei, und die",
            f"   Prüfsummen der Dateien auf der Disc = die Prüfsummen in {stamped}.",
            f"   Die .beatproof-Datei selbst prüft man wie unter {SPEC_PAGE}",
            "   beschrieben.",
        ]
        if seal.get("cosign"):
            lines += [
                f"   Die Signaturen „2 von 3“ ({stamped}{layout.COSIGN_SUFFIX}) prüft man wie",
                "   im Feld „how_to_verify“ dieser Datei beschrieben; Schlüssel der",
                f"   Mitunterzeichner: {SPEC_PAGE}#cosigners",
            ]
    else:
        lines += [
            f"   SHA-256 von {stamped} = die Prüfsumme in der Adresse des vollständigen",
            "   Nachweises (unten), und die Prüfsummen der Dateien auf der Disc = die",
            f"   Prüfsummen in {stamped}.",
        ]
    status = seal.get("status")
    if status == "pending":
        lines += [
            "",
            "   Beim Brennen wartete das Siegel noch auf die Eintragung in das",
            "   Sigelith-Protokoll. Wurde es später eingetragen, findet man die",
            "   Bestätigung über die Prüfsumme des Siegels:",
            f"   {seal['proof_page']}",
        ]
    elif status != "complete":
        lines += [
            "",
            "   Beim Brennen war das Siegel noch nicht vollständig (die",
            "   Wochensignatur oder der Bitcoin-Anker kommen später hinzu). Den",
            "   vollständigen Nachweis findet man über die Prüfsumme des Siegels:",
            f"   {seal['proof_page']}",
        ]
    if status != "complete":
        lines += [
            "   Das Sigelith-Protokoll ist öffentlich; unabhängige Zeugen bewahren",
            f"   Kopien davon auf ({WITNESSES}).",
        ]
    return lines
