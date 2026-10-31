"""Przypomnienie „nagraj, gdy pieczęć będzie pełna” dla wersji kopii (cleanvault/disc/reminders.py).

Prośba leży w danych programu; spełnia ją przebieg kopii, który uzupełnia pieczęcie wersji —
przypomnienie trafia do wyniku kopii (uwagi i powiadomienie po kopii z harmonogramu).
"""

from __future__ import annotations

import shutil

import pytest
from test_disc import _backup, _complete, _source, beattime, short_folder  # noqa: F401 — fixture

from cleanvault import engine
from cleanvault.disc import register, reminders
from cleanvault.engine import BackupConfig, Reporter


@pytest.fixture()
def tmp_path():
    """Krótki folder zamiast folderu pytesta (zob. ``test_disc.short_folder``)."""
    yield from short_folder()


@pytest.fixture()
def data(tmp_path, monkeypatch):
    folder = tmp_path / "dane-programu"
    monkeypatch.setattr(register, "default_folder", lambda: folder)
    return folder


def test_a_version_reminder_comes_once_when_the_seal_is_complete(tmp_path, beattime, data):  # noqa: F811
    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination)
    reminders.remind_version(destination, version, "27.10.2026 @306")
    reminders.remind_version(destination, version, "27.10.2026 @306")  # drugi raz — bez dubla
    assert reminders.pending(destination) == [version]
    assert reminders.versions_due(destination) == []  # pieczęć świeża, jeszcze niepełna
    _complete(beattime, destination / version)
    assert reminders.versions_due(destination) == ["27.10.2026 @306"]
    assert reminders.versions_due(destination) == [] and reminders.pending(destination) == []


def test_the_backup_run_brings_the_reminder(tmp_path, beattime, data):  # noqa: F811
    destination = tmp_path / "kopia"
    source = _source(tmp_path)
    version = _backup(source, destination)
    reminders.remind_version(destination, version, "pierwsza wersja")
    _complete(beattime, destination / version)
    (source / "nowy.txt").write_text("nowy plik", encoding="utf-8")
    config = BackupConfig(sources=[str(source)], destination=str(destination), structure="dated", excludes=[],
                          stamp_updates=False, catchup_passes=0, timestamp=True)
    result = engine.run_backup(engine.plan_backup(config, Reporter()), None, Reporter())
    text = reminders.version_reminder("pierwsza wersja")
    assert result.ok and text in result.reminders and text in result.notes


def test_a_reminder_for_a_removed_version_disappears(tmp_path, beattime, data):  # noqa: F811
    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination)
    reminders.remind_version(destination, version)
    reminders.remind_version(tmp_path / "inna-kopia", "2026-10-01_@500")
    shutil.rmtree(destination / version)
    assert reminders.versions_due(destination) == []
    assert reminders.pending(destination) == [] and reminders.pending(tmp_path / "inna-kopia") == ["2026-10-01_@500"]


def _anchor_on_close(fake) -> None:
    """Tydzień zamknięty i podpisany, kotwica w Bitcoinie — ale pieczęci w kopii nikt jeszcze nie odświeżył."""
    fake.close_week()
    original = fake.payload

    def payload(digest):
        body = original(digest)
        body["ots_status"] = "bitcoin"
        return body

    fake.payload = payload


def test_the_reminder_comes_without_a_timestamped_backup(tmp_path, beattime, data):  # noqa: F811
    """Regresja: prośbę spełniała tylko kopia ze znakowaniem czasem — bez takich kopii przypomnienie nie
    przychodziło. Program sprawdza ją teraz sam (okno główne co kilka godzin)."""
    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination)
    assert not reminders.anything_waiting(), "bez prośby — bez zapytań do sieci"
    reminders.remind_version(destination, version, "27.10.2026 @306")
    assert reminders.anything_waiting()
    assert reminders.check_all() == []  # tydzień jeszcze otwarty
    _anchor_on_close(beattime)
    assert reminders.check_all() == [reminders.version_reminder("27.10.2026 @306")]
    assert not reminders.anything_waiting() and reminders.check_all() == []


def test_a_disconnected_backup_drive_keeps_the_request(tmp_path, beattime, data):  # noqa: F811
    destination = tmp_path / "kopia"
    version = _backup(_source(tmp_path), destination)
    reminders.remind_version(destination, version)
    _anchor_on_close(beattime)
    unplugged = tmp_path / "odlaczony"
    destination.rename(unplugged)
    assert reminders.check_all() == [] and reminders.pending(destination) == [version]
    unplugged.rename(destination)
    assert len(reminders.check_all()) == 1
