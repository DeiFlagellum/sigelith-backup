"""Nagrywarka BEZ ZAPISU — test ręczny, z napędem podłączonym i czystą płytą w środku.

Uruchomienie (PowerShell, w folderze programu)::

    $env:SIGELITH_DRIVE_TEST = "1"
    .venv\\Scripts\\python -m pytest tests\\test_disc_drive.py -s

Test nie woła ``Write``. Przechodzi każdy krok nagrywania oprócz zapisu (burn.check_without_writing):
wykrycie napędu, rodzaj i stan płyty, wolne miejsce, odbiorca postępu przyjęty przez IMAPI2, strumień
obrazu, wyłączny dostęp, powiadomienia o zmianie płyty, wysunięcie płyty. Potem prosi o ponowne
włożenie płyty i sprawdza, że jest tak samo czysta jak przed testem.
"""

from __future__ import annotations

import os
import sys
import time

import pytest
from test_disc import short_folder

from cleanvault.disc import DiscError, burn, image, media
from cleanvault.engine import Reporter

pytestmark = pytest.mark.skipif(os.environ.get("SIGELITH_DRIVE_TEST") != "1",
                                reason="test ręczny: nagrywarka podłączona, czysta płyta w środku")


@pytest.fixture()
def tmp_path():
    yield from short_folder()


def _say(text: str) -> None:
    print(text, flush=True)


def test_the_recorder_goes_through_every_step_except_writing(tmp_path):
    sys.stdout.reconfigure(errors="backslashreplace")  # type: ignore[union-attr]
    found = burn.drives()
    assert found, "Windows nie widzi żadnej nagrywarki — podłącz napęd i spróbuj ponownie"
    for drive in found:
        _say(f"Napęd: {drive.name} ({drive.revision}), litery {drive.letters}, płyty {drive.media}, "
             f"szuflada sama: {drive.can_load}")
    drive = found[0]
    before = burn.inspect(drive)
    _say(f"Płyta przed testem: {before}")

    folder = tmp_path / "plyta"
    folder.mkdir()
    (folder / "README.txt").write_text("test napędu bez zapisu", encoding="utf-8")
    iso = image.build_iso(folder, tmp_path / "test.iso", "SGL-TEST", media.by_key("bd-r").sectors, Reporter())
    check = burn.check_without_writing(drive, iso)
    _say(f"Sprawdzenie: {check}")
    assert check.errors == [], check.errors
    assert check.state is not None and check.state.present and check.state.blank, check.state
    assert check.preflight is not None and check.preflight.ok, check.preflight
    assert check.events and check.stream and check.exclusive and check.notifications and check.ejected

    _say("Płyta wysunięta. Włóż ją z powrotem (wsuń szufladę) — czekam do 3 minut…")
    deadline = time.monotonic() + 180
    after = burn.DiscState(False)
    while time.monotonic() < deadline:
        time.sleep(2)
        try:  # płyta dopiero się rozpędza: napęd mówi „przygotowuje się”, nie „brak płyty”
            after = burn.inspect(drive)
        except DiscError:
            continue
        if after.present and after.ready:  # tuż po włożeniu napęd widzi płytę, ale jej jeszcze nie rozpoznał
            break
    _say(f"Płyta po teście: {after}")
    assert after.present, "płyta nie wróciła do napędu"
    assert after.blank and after.free_sectors == before.free_sectors, "płyta po teście nie jest tak samo czysta"
