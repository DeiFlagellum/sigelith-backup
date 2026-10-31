"""Płyty archiwalne: samoopisujące się płyty DVD i BD-R (także M-DISC) z kopii.

Płyta ma się dać odczytać, sprawdzić i naprawić bez tego programu — za wiele lat,
na innym komputerze, przez kogoś, kto programu nigdy nie widział. Wszystko, co do
tego potrzebne, leży na niej w otwartych formatach; Sigelith dokłada tylko dowód.

* :mod:`.media` — rodzaje płyt i ich pojemność;
* :mod:`.layout` — układ płyty, sumy kontrolne, opis dla programów;
* :mod:`.readme` — opis dla ludzi (PL, EN, DE);
* :mod:`.par2` — dane naprawcze PAR2: zestawy, tworzenie, sprawdzanie i naprawa;
* :mod:`.image` — obraz płyty UDF 2.01 przez IMAPI2 wbudowane w Windows, montowanie obrazu;
* :mod:`.burn` — nagrywanie obrazu na płytę przez IMAPI2 i sprawdzenie napędu bez zapisu;
* :mod:`.verify` — sprawdzanie płyty: każdy plik, pieczęć bez sieci, dowody plików;
* :mod:`.register` — rejestr płyt (tylko u użytkownika), jego kopie i katalog na płycie;
* :mod:`.encryption` — płyta szyfrowana: hasło i klucz płyty, pliki age;
* :mod:`.archive` — archiwum ad hoc: dowolne pliki i foldery z pieczęcią;
* :mod:`.sets` — zestaw płyt: podział na płyty, części dużych plików, foldery w tar;
* :mod:`.export` — przygotowanie płyty z wersji kopii albo archiwum;
* :mod:`.restore` — przywracanie z płyty i zestawu płyt, dowód pliku z płyty.
"""


class DiscError(Exception):
    """Płyty nie da się przygotować, sprawdzić albo naprawić — powód do pokazania człowiekowi."""
