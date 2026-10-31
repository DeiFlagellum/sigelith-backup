"""Rodzaje płyt jednokrotnego zapisu i ich pojemność.

Pojemność w sektorach po 2048 bajtów — tyle, ile napęd naprawdę daje do zapisu przez
IMAPI2. Płyty BD-R napęd zakłada z domyślnym obszarem zapasowym (zarządzanie defektami):
SE-506 z czystą M-DISC BD-R 25 GB podał 27.10.2026 ``FreeSectorsOnMedia`` 11 826 176,
a nie nominalne 12 219 392 (768 MiB mniej). Ten sam obszar na warstwę zakładamy dla BD-R
50 GB i 100 GB. Po włożeniu płyty rzeczywistą wolną pojemność podaje napęd (burn.inspect);
tabela służy do planowania, zanim płyta jest w napędzie.

M-DISC ma tę samą pojemność co zwykła płyta tego typu — napęd ich nie odróżnia.
"""

from __future__ import annotations

from dataclasses import dataclass

SECTOR = 2048
#: Zapas przy planowaniu bez płyty w napędzie: różnice między producentami płyt
#: i narzut systemu plików, którego nie da się policzyć co do sektora.
PLANNING_MARGIN = 0.01


@dataclass(frozen=True)
class Media:
    key: str
    name: str  # nazwa handlowa, ta sama w każdym języku
    sectors: int
    #: płyty BDXL czytają tylko napędy BDXL — starsze napędy BD już nie
    bdxl: bool = False

    @property
    def capacity(self) -> int:
        return self.sectors * SECTOR

    @property
    def usable(self) -> int:
        """Pojemność do planowania: z zapasem, wyrównana do sektora."""
        return int(self.sectors * (1 - PLANNING_MARGIN)) * SECTOR


MEDIA: tuple[Media, ...] = (
    Media("dvd-r", "DVD-R", 2_298_496),
    Media("dvd+r", "DVD+R", 2_295_104),
    Media("dvd-r-dl", "DVD-R DL", 4_171_712),
    Media("dvd+r-dl", "DVD+R DL", 4_173_824),
    Media("bd-r", "BD-R 25 GB", 12_219_392 - 393_216),           # 11 826 176 — zmierzone
    Media("bd-r-dl", "BD-R 50 GB", 24_438_784 - 2 * 393_216),     # 23 652 352
    Media("bd-r-xl", "BD-R XL 100 GB", 48_878_592 - 3 * 393_216, bdxl=True),
)


def by_key(key: str) -> Media:
    for media in MEDIA:
        if media.key == key:
            return media
    raise KeyError(key)
