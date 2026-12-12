"""Testy silnika kopii i przywracania.

Najważniejszy test w całym pakiecie to :func:`test_second_backup_copies_nothing`
— pilnuje błędu, przez który „kopia przyrostowa" w 1.x kopiowała za każdym razem
wszystko od nowa.
"""

from __future__ import annotations

import logging
import os
import re
import sys
import time
from pathlib import Path

import pytest

from cleanvault import crypto, engine, rescue
from cleanvault.crypto import KdfParams, PasswordKeyring
from cleanvault.engine import BackupConfig, EngineError, Reporter
from cleanvault.snapshot import Manifest


@pytest.fixture()
def keyring() -> PasswordKeyring:
    return PasswordKeyring("Test-Hasło", KdfParams(crypto.KDF_PBKDF2_SHA256, b"s" * 16, 1000))


@pytest.fixture()
def tree(tmp_path):
    """Drzewo źródłowe: 3 pliki, w tym jeden w podkatalogu."""
    src = tmp_path / "zrodlo"
    (src / "pod").mkdir(parents=True)
    (src / "a.txt").write_text("alfa", encoding="utf-8")
    (src / "b.bin").write_bytes(os.urandom(4096))
    (src / "pod" / "c.txt").write_text("gamma", encoding="utf-8")
    return src


def make_config(src, dst, **kwargs) -> BackupConfig:
    params = dict(
        sources=[str(src)],
        destination=str(dst),
        structure="mirror",
        encrypt=False,
        verify_after_write=True,
        excludes=[],
        retention=0,
        stamp_updates=False,
    )
    params.update(kwargs)
    return BackupConfig(**params)


def run(config) -> tuple[engine.BackupPlan, engine.OperationResult]:
    reporter = Reporter()
    plan = engine.plan_backup(config, reporter)
    result = engine.run_backup(plan, None, reporter)
    return plan, result


@pytest.mark.parametrize("structure", ["mirror", "dated", "history"])
def test_af_unix_socket_in_source_is_not_an_error(tree, tmp_path, af_unix_socket, structure):
    """Regresja (11.12.2026): 1648 gniazd w ``AppData\\Local\\Dart\\perf`` dawało co dzień
    „Zakończono z błędami” w kopii profilu, bo odczyt gniazda kończy się Errno 22."""
    af_unix_socket(tree / "pod", "10028")
    dst = tmp_path / "kopia"

    _plan, result = run(make_config(tree, dst, structure=structure))

    assert result.ok, result.errors
    assert not result.errors
    assert result.files_done == 3
    assert not any(key.endswith("10028") for key in Manifest.load(dst).entries)


# --------------------------------------------------------- regresja z 1.x


def test_second_backup_copies_nothing(tree, tmp_path):
    """Regresja: w 1.x każdy przebieg kopiował całość, bo porównanie ścieżek
    liczyło ścieżkę względną wobec litery dysku i nigdy się nie zgadzało."""
    dst = tmp_path / "kopia"
    config = make_config(tree, dst)

    first_plan, first = run(config)
    assert first.ok
    assert len(first_plan.to_copy) == 3
    assert first.files_done == 3

    second_plan, second = run(config)
    assert second.ok
    assert second_plan.to_copy == [], "drugi przebieg nie może kopiować niezmienionych plików"
    assert len(second_plan.unchanged) == 3
    assert second.files_done == 0


def test_changed_file_is_detected(tree, tmp_path):
    dst = tmp_path / "kopia"
    config = make_config(tree, dst)
    run(config)

    (tree / "a.txt").write_text("alfa zmieniona", encoding="utf-8")
    plan, result = run(config)

    assert [p.key for p in plan.to_copy] == ["zrodlo/a.txt"]
    assert plan.to_copy[0].reason == "zmieniony"
    assert result.files_done == 1


def test_same_size_different_content_is_detected(tree, tmp_path):
    """Zmiana bez zmiany rozmiaru musi zostać złapana przez SHA-256."""
    dst = tmp_path / "kopia"
    config = make_config(tree, dst, thorough=True)
    run(config)

    target = tree / "a.txt"
    os.utime(target, (1_600_000_000, 1_600_000_000))
    run(config)
    target.write_text("beta", encoding="utf-8")  # ta sama długość co "alfa"
    os.utime(target, (1_600_000_000, 1_600_000_000))  # ten sam mtime!

    plan, _ = run(config)
    assert [p.key for p in plan.to_copy] == ["zrodlo/a.txt"]


def test_file_missing_from_backup_is_recopied(tree, tmp_path):
    dst = tmp_path / "kopia"
    config = make_config(tree, dst)
    run(config)

    (dst / "zrodlo" / "a.txt").unlink()
    plan, _ = run(config)

    assert [p.key for p in plan.to_copy] == ["zrodlo/a.txt"]
    assert plan.to_copy[0].reason == "brak w kopii"


# ------------------------------------------------------------ bezpieczeństwo


def test_destination_inside_source_is_rejected(tree):
    """1.x pozwalało zrobić kopię do podkatalogu źródła — kopia kopiowała samą siebie."""
    config = make_config(tree, tree / "kopia_w_srodku")
    with pytest.raises(EngineError, match="wewnątrz źródła"):
        engine.plan_backup(config, Reporter())


def test_destination_equal_to_source_is_rejected(tree):
    config = make_config(tree, tree)
    with pytest.raises(EngineError):
        engine.plan_backup(config, Reporter())


def test_missing_source_is_rejected(tmp_path):
    config = make_config(tmp_path / "nie_ma", tmp_path / "cel")
    with pytest.raises(EngineError, match="nie istnieje"):
        engine.plan_backup(config, Reporter())


def test_encryption_without_password_is_refused(tree, tmp_path):
    config = make_config(tree, tmp_path / "kopia", encrypt=True)
    plan = engine.plan_backup(config, Reporter())
    with pytest.raises(EngineError, match="hasła"):
        engine.run_backup(plan, None, Reporter())


def test_plan_does_not_write_anything(tree, tmp_path):
    """Podgląd planu musi być bezpieczny — to podstawa trybu „co się stanie"."""
    dst = tmp_path / "kopia"
    engine.plan_backup(make_config(tree, dst), Reporter())
    assert list(dst.iterdir()) == []


# ------------------------------------------------------------------ szyfrowanie


def test_encrypted_backup_and_restore_roundtrip(tree, tmp_path, keyring):
    dst = tmp_path / "kopia"
    config = make_config(tree, dst, encrypt=True)
    reporter = Reporter()
    plan = engine.plan_backup(config, reporter)
    result = engine.run_backup(plan, keyring, reporter)
    assert result.ok and result.files_done == 3

    stored = list(dst.rglob("*.cvlt"))
    assert len(stored) == 3
    assert crypto.is_encrypted_file(stored[0])

    out = tmp_path / "przywrocone"
    rplan = engine.plan_restore(dst, out, layout="tree")
    rresult = engine.run_restore(rplan, keyring, Reporter())

    assert rresult.ok, rresult.errors
    assert (out / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "alfa"
    assert (out / "zrodlo" / "pod" / "c.txt").read_text(encoding="utf-8") == "gamma"
    assert (out / "zrodlo" / "b.bin").read_bytes() == (tree / "b.bin").read_bytes()


def test_encrypted_incremental_also_works(tree, tmp_path, keyring):
    """1.x nie mógł porównywać kopii szyfrowanych — hash celu nigdy nie
    równa się hashowi źródła. Manifest rozwiązuje to bez czytania kopii."""
    dst = tmp_path / "kopia"
    config = make_config(tree, dst, encrypt=True)
    reporter = Reporter()
    engine.run_backup(engine.plan_backup(config, reporter), keyring, reporter)

    plan = engine.plan_backup(config, reporter)
    assert plan.to_copy == []


def test_restore_needs_password_for_encrypted_backup(tree, tmp_path, keyring):
    dst = tmp_path / "kopia"
    config = make_config(tree, dst, encrypt=True)
    engine.run_backup(engine.plan_backup(config, Reporter()), keyring, Reporter())

    rplan = engine.plan_restore(dst, tmp_path / "out")
    with pytest.raises(EngineError, match="hasło"):
        engine.run_restore(rplan, None, Reporter())


# -------------------------------------------------------------- przywracanie


def test_restore_plain_backup_roundtrip(tree, tmp_path):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))
    out = tmp_path / "przywrocone"

    plan = engine.plan_restore(dst, out)
    result = engine.run_restore(plan, None, Reporter())

    assert result.ok and result.files_done == 3
    assert (out / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "alfa"


def test_restore_flat_layout(tree, tmp_path):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))
    out = tmp_path / "plasko"

    plan = engine.plan_restore(dst, out, layout="flat")
    engine.run_restore(plan, None, Reporter())

    names = sorted(p.name for p in out.iterdir())
    assert names == ["a.txt", "b.bin", "c.txt"]


def test_restore_to_original_location(tree, tmp_path):
    """1.x nie zapisywał oryginalnych katalogów, więc ta opcja nie mogła działać."""
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))

    (tree / "a.txt").unlink()
    plan = engine.plan_restore(dst, tmp_path / "nieistotne", layout="original")
    result = engine.run_restore(plan, None, Reporter())

    assert result.ok, result.errors
    assert (tree / "a.txt").read_text(encoding="utf-8") == "alfa"


def test_collision_policy_rename_keeps_existing(tree, tmp_path):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))
    out = tmp_path / "out"
    (out / "zrodlo").mkdir(parents=True)
    (out / "zrodlo" / "a.txt").write_text("STARE", encoding="utf-8")

    plan = engine.plan_restore(dst, out, collision="rename")
    engine.run_restore(plan, None, Reporter())

    assert (out / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "STARE"
    assert (out / "zrodlo" / "a (1).txt").read_text(encoding="utf-8") == "alfa"


def test_collision_policy_skip(tree, tmp_path):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))
    out = tmp_path / "out"
    (out / "zrodlo").mkdir(parents=True)
    (out / "zrodlo" / "a.txt").write_text("STARE", encoding="utf-8")

    plan = engine.plan_restore(dst, out, collision="skip")
    result = engine.run_restore(plan, None, Reporter())

    assert (out / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "STARE"
    assert result.skipped == 1


def test_restore_without_manifest_falls_back_to_scan(tree, tmp_path):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))
    for leftover in dst.glob(".cleanvault-manifest*"):
        leftover.unlink()

    plan = engine.plan_restore(dst, tmp_path / "out")
    assert not plan.from_manifest
    assert len(plan.items) == 3
    assert engine.run_restore(plan, None, Reporter()).ok


# ------------------------------------------------------------------ struktura


def test_multiple_sources_with_same_name_do_not_collide(tmp_path):
    a = tmp_path / "dysk1" / "Foto"
    b = tmp_path / "dysk2" / "Foto"
    a.mkdir(parents=True)
    b.mkdir(parents=True)
    (a / "jeden.txt").write_text("1", encoding="utf-8")
    (b / "dwa.txt").write_text("2", encoding="utf-8")

    dst = tmp_path / "kopia"
    config = make_config(a, dst, sources=[str(a), str(b)])
    plan, result = run(config)

    assert result.ok and result.files_done == 2
    labels = {p.key.split("/")[0] for p in plan.to_copy}
    assert labels == {"Foto", "Foto_2"}


def test_excludes_are_respected(tree, tmp_path):
    (tree / "Thumbs.db").write_text("smiec", encoding="utf-8")
    (tree / "notatka.tmp").write_text("smiec", encoding="utf-8")
    dst = tmp_path / "kopia"

    plan, _ = run(make_config(tree, dst, excludes=["Thumbs.db", "*.tmp"]))
    keys = {p.key for p in plan.to_copy}

    assert "zrodlo/Thumbs.db" not in keys
    assert "zrodlo/notatka.tmp" not in keys
    assert len(keys) == 3


@pytest.mark.parametrize("structure", ["mirror", "dated"])
def test_a_name_with_a_broken_character_does_not_stop_the_backup(tree, tmp_path, structure):
    """Plik o nazwie z niesparowanym znakiem zastępczym wywracał cały przebieg kopii
    (msgpack nie zapisze takiej nazwy w spisie). Teraz kopia idzie dalej, a ten plik jest
    wymieniony w ostrzeżeniu planu i w notatkach wyniku — znak pokazany jako ``\\udc80``."""
    (tree / "zly\udc80.txt").write_text("zly", encoding="utf-8")
    dst = tmp_path / "kopia"

    plan, result = run(make_config(tree, dst, structure=structure))

    assert result.ok, result.errors
    assert {p.key for p in plan.to_copy} == {"zrodlo/a.txt", "zrodlo/b.bin", "zrodlo/pod/c.txt"}
    assert plan.rejected == ["zrodlo/zly\\udc80.txt"]
    assert any("zly\\udc80.txt" in warning for warning in plan.warnings)
    assert any("zly\\udc80.txt" in note for note in result.notes)
    assert len(Manifest.load(dst).entries) == 3


def test_dated_structure_creates_versions_and_shares_data(tree, tmp_path):
    """Niezmienione pliki trafiają do nowej wersji twardym dowiązaniem,
    więc historia nie kosztuje podwójnego miejsca."""
    dst = tmp_path / "kopia"
    config = make_config(tree, dst, structure="dated")

    run(config)
    (tree / "a.txt").write_text("alfa v2", encoding="utf-8")
    run(config)

    versions = sorted(p for p in dst.iterdir() if p.is_dir())
    assert len(versions) == 2
    # Każda wersja jest kompletna — przywracanie nie wymaga sklejania wersji.
    for version in versions:
        assert (version / "zrodlo" / "a.txt").exists()
        assert (version / "zrodlo" / "b.bin").exists()
        assert (version / "zrodlo" / "pod" / "c.txt").exists()

    old_b = versions[0] / "zrodlo" / "b.bin"
    new_b = versions[1] / "zrodlo" / "b.bin"
    if os.name == "nt":
        assert old_b.stat().st_nlink >= 2 or old_b.read_bytes() == new_b.read_bytes()
    assert old_b.read_bytes() == new_b.read_bytes()


def test_retention_removes_oldest_versions(tree, tmp_path, monkeypatch):
    dst = tmp_path / "kopia"
    config = make_config(tree, dst, structure="dated", retention=2)

    stamps = iter(["2026-01-01_@416", "2026-01-02_@416", "2026-01-03_@416"])
    monkeypatch.setattr(engine.beat, "stamp", lambda *a: next(stamps))

    for i in range(3):
        (tree / "a.txt").write_text(f"wersja {i}", encoding="utf-8")
        run(config)

    versions = sorted(p.name for p in dst.iterdir() if p.is_dir())
    assert versions == ["2026-01-02_@416", "2026-01-03_@416"]


def test_retention_spares_a_version_being_recorded_on_a_disc(tree, tmp_path, monkeypatch):
    """Kreator płyt wstrzymuje wersję (disc/hold.py) — kopia z harmonogramu jej nie usunie;
    blokada wygasa sama, więc po awarii programu wersja nie zostaje na zawsze."""
    from cleanvault.disc import hold

    dst = tmp_path / "kopia"
    config = make_config(tree, dst, structure="dated", retention=1)
    stamps = iter(["2026-01-01_@416", "2026-01-02_@416", "2026-01-03_@416"])
    monkeypatch.setattr(engine.beat, "stamp", lambda *a: next(stamps))
    run(config)
    hold.hold(dst, "2026-01-01_@416")
    assert hold.held(dst) == {"2026-01-01_@416"}
    for i in range(2):
        (tree / "a.txt").write_text(f"wersja {i}", encoding="utf-8")
        run(config)
    assert sorted(p.name for p in dst.iterdir() if p.is_dir()) == ["2026-01-01_@416", "2026-01-03_@416"]
    assert hold.held(dst, now=time.time() + hold.SECONDS + 1) == set()  # po dobie blokada nie działa
    hold.release(dst, "2026-01-01_@416")
    assert hold.held(dst) == set() and not (dst / hold.NAME).exists()


def test_removed_source_file_is_kept_by_default(tree, tmp_path):
    """Domyślnie kopia nie kasuje — usunięcie pliku w źródle nie może
    po cichu usunąć jedynej kopii zapasowej."""
    dst = tmp_path / "kopia"
    config = make_config(tree, dst)
    run(config)

    (tree / "a.txt").unlink()
    plan, _ = run(config)

    assert plan.removed == ["zrodlo/a.txt"]
    assert (dst / "zrodlo" / "a.txt").exists()


def test_delete_removed_when_explicitly_enabled(tree, tmp_path):
    dst = tmp_path / "kopia"
    config = make_config(tree, dst, delete_removed=True)
    run(config)

    (tree / "a.txt").unlink()
    run(config)

    assert not (dst / "zrodlo" / "a.txt").exists()
    assert (dst / "zrodlo" / "b.bin").exists()


def test_manifest_survives_reload(tree, tmp_path):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))

    manifest = Manifest.load(dst)
    assert len(manifest.entries) == 3
    assert manifest.roots == {"zrodlo": str(tree.resolve())}


def test_corrupted_manifest_falls_back_to_full_backup(tree, tmp_path):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))

    manifest_file = dst / ".cleanvault-manifest"
    blob = bytearray(manifest_file.read_bytes())
    blob[-1] ^= 0xFF
    # Manifest ma atrybut "ukryty", więc podmieniamy go tak jak robi to aplikacja.
    tmp = dst / "uszkodzony.tmp"
    tmp.write_bytes(bytes(blob))
    os.replace(tmp, manifest_file)

    # Uszkodzony manifest nie może wywrócić programu. Nie może też wymusić
    # przepisania całej kopii: pliki leżące już w kopii lustrzanej i zgodne ze
    # źródłem są rozpoznawane z nośnika, a manifest odbudowywany.
    (tree / "a.txt").write_text("zmienione po uszkodzeniu", encoding="utf-8")
    plan, result = run(make_config(tree, dst))
    assert [item.key for item in plan.to_copy] == ["zrodlo/a.txt"]
    assert set(plan.adopted) == {"zrodlo/b.bin", "zrodlo/pod/c.txt"}
    assert result.ok
    rebuilt = Manifest.load(dst)
    assert len(rebuilt.entries) == 3
    assert (dst / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "zmienione po uszkodzeniu"


def test_verify_after_write_detects_bad_write(tree, tmp_path, monkeypatch):
    """Symulujemy nośnik, który zapisuje śmieci — weryfikacja musi to złapać."""
    dst = tmp_path / "kopia"

    real_write = engine._write_stored

    def broken_write(src, target, reporter):
        """Suma kontrolna źródła się zgadza, ale na nośniku lądują śmieci — tak
        zachowuje się nośnik, który przyjął zapis i przekłamał dane."""
        pending = real_write(src, target, reporter)
        os.lseek(pending.fd, 0, os.SEEK_SET)
        os.write(pending.fd, b"USZKODZONE DANE")
        os.ftruncate(pending.fd, 15)
        return pending

    monkeypatch.setattr(engine, "_write_stored", broken_write)
    _, result = run(make_config(tree, dst, verify_after_write=True, catchup_passes=0))

    assert not result.ok
    assert len(result.errors) == 3
    assert "Weryfikacja" in result.errors[0]
    # Plik z czasem modyfikacji źródła, ale złą treścią, zostałby przy
    # wznowieniu uznany za poprawny — nie może zostać na nośniku. Notatka
    # ratunkowa w korzeniu kopii to nie dane, więc jej nie liczymy.
    leftovers = [
        path for path in [*dst.rglob("*.txt"), *dst.rglob("*.bin")]
        if not (path.parent == dst and path.name in rescue.RESCUE_FILES)
    ]
    assert not leftovers


def test_memory_error_is_named_and_logs_the_memory_state(tree, tmp_path, monkeypatch, caplog):
    """``MemoryError`` nie ma treści: na liście błędów wychodziło samo „zrodlo/pod/c.txt: ”, a w dzienniku
    nic, co pozwoliłoby ustalić przyczynę (kopia z 9.12.2026, plik 58 KB). Teraz jest nazwa
    wyjątku, a dziennik dostaje stan pamięci programu i systemu."""
    real_write = engine._write_stored

    def short_of_memory(src, target, reporter):
        if Path(src).name == "c.txt":
            raise MemoryError
        return real_write(src, target, reporter)

    monkeypatch.setattr(engine, "_write_stored", short_of_memory)
    with caplog.at_level(logging.ERROR, logger="cleanvault.engine"):
        _, result = run(make_config(tree, tmp_path / "kopia", catchup_passes=0))

    assert not result.ok
    assert result.errors == ["zrodlo/pod/c.txt: MemoryError"]
    assert "Brak pamięci przy pliku zrodlo/pod/c.txt." in caplog.text
    if sys.platform == "win32":
        assert re.search(r"Stan pamięci: program \d+\.\d GB \(szczyt \d+\.\d GB\); pamięć zadeklarowana "
                         r"systemu: wolne \d+\.\d z \d+\.\d GB; RAM: wolne \d+\.\d z \d+\.\d GB", caplog.text), caplog.text


def test_catchup_retries_files_that_failed(tree, tmp_path, monkeypatch):
    """Plik, którego nie udało się zapisać, dostaje drugą szansę w przebiegu
    uzupełniającym — a nie czeka do następnej kopii."""
    dst = tmp_path / "kopia"
    attempts: list[str] = []
    real_write = engine._write_stored

    def flaky(src, target, reporter):
        attempts.append(str(src))
        if len(attempts) <= 3:
            raise OSError("nośnik chwilowo niedostępny")
        return real_write(src, target, reporter)

    monkeypatch.setattr(engine, "_write_stored", flaky)
    _, result = run(make_config(tree, dst, verify_after_write=False, catchup_passes=1, workers=1))

    assert result.files_done == 3, "przebieg uzupełniający nie ponowił nieudanych plików"
    assert result.ok
    assert len(Manifest.load(dst).entries) == 3


def test_result_summary_is_human_readable(tree, tmp_path):
    _, result = run(make_config(tree, tmp_path / "kopia"))
    assert "Gotowe" in result.summary
    assert result.duration >= 0


# ----------------------------------------------------- bezpieczeństwo przywracania


def test_restore_rejects_path_escaping_destination(tree, tmp_path):
    """Manifest z cudzego nośnika nie może zapisać pliku poza katalogiem docelowym.

    Odpowiednik podatności „zip slip": wpis ze ścieżką ``../..`` wyprowadzałby
    zapis do dowolnego miejsca na dysku.
    """
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))

    manifest = Manifest.load(dst)
    entry = next(iter(manifest.entries.values()))
    manifest.entries["../../wyciek.txt"] = entry
    manifest.save()

    out = tmp_path / "out"
    plan = engine.plan_restore(dst, out)
    result = engine.run_restore(plan, None, Reporter())

    assert not (tmp_path.parent / "wyciek.txt").exists()
    assert not (tmp_path / "wyciek.txt").exists()
    assert any("poza katalog" in err for err in result.errors), result.errors


def test_restore_flat_layout_cannot_escape(tree, tmp_path):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))

    manifest = Manifest.load(dst)
    entry = next(iter(manifest.entries.values()))
    manifest.entries["../../zly.txt"] = entry
    manifest.save()

    out = tmp_path / "plasko"
    engine.run_restore(engine.plan_restore(dst, out, layout="flat"), None, Reporter())

    assert sorted(p.name for p in out.iterdir()) == ["a.txt", "b.bin", "c.txt", "zly.txt"]
    assert not (tmp_path.parent / "zly.txt").exists()


# ------------------------------------------------------ bezpieczeństwo retencji


def test_retention_never_touches_foreign_folders(tree, tmp_path, monkeypatch):
    """Czyszczenie historii nie może skasować katalogu, którego nie utworzyliśmy,
    nawet jeśli jego nazwa wygląda jak nasza data."""
    dst = tmp_path / "kopia"
    dst.mkdir(parents=True)
    intruder = dst / "2020-01-01_00-00-00"
    intruder.mkdir()
    (intruder / "cenne-dane.txt").write_text("nie kasuj mnie", encoding="utf-8")

    config = make_config(tree, dst, structure="dated", retention=1)
    stamps = iter(["2026-05-01_@416", "2026-05-02_@416"])
    monkeypatch.setattr(engine.beat, "stamp", lambda *a: next(stamps))
    run(config)
    (tree / "a.txt").write_text("zmiana", encoding="utf-8")
    run(config)

    assert intruder.exists(), "usunięto katalog spoza manifestu"
    assert (intruder / "cenne-dane.txt").read_text(encoding="utf-8") == "nie kasuj mnie"


def test_retention_keeps_versions_still_referenced(tree, tmp_path, monkeypatch):
    """Wersja, na którą wciąż wskazuje spis treści, nie może zniknąć —
    inaczej kopia straciłaby pliki, które uważa za zapisane."""
    dst = tmp_path / "kopia"
    config = make_config(tree, dst, structure="dated", retention=1)

    stamps = iter(["2026-06-01_@416", "2026-06-02_@416"])
    monkeypatch.setattr(engine.beat, "stamp", lambda *a: next(stamps))

    # Twarde dowiązania zawodzą (np. FAT) -> wpisy zostają przy starej wersji.
    def failing_link(*_args, **_kwargs):
        raise OSError("system plików nie wspiera twardych dowiązań")

    run(config)
    monkeypatch.setattr(engine.os, "link", failing_link)
    monkeypatch.setattr(engine, "_duplicate_file", failing_link)
    (tree / "a.txt").write_text("zmiana", encoding="utf-8")
    run(config)

    manifest = Manifest.load(dst)
    for entry in manifest.entries.values():
        assert (dst / entry.stored).exists(), f"brak pliku {entry.stored} wskazywanego przez manifest"


def test_manifest_tracks_versions(tree, tmp_path):
    dst = tmp_path / "kopia"
    config = make_config(tree, dst, structure="dated")
    run(config)
    (tree / "a.txt").write_text("v2", encoding="utf-8")
    run(config)

    manifest = Manifest.load(dst)
    assert len(manifest.versions) == 2
    assert manifest.versions == sorted(manifest.versions)


def test_end_to_end_with_production_argon2(tmp_path):
    """Pełny obieg na domyślnych parametrach produkcyjnych.

    Pozostałe testy używają szybkiego PBKDF2, żeby nie trwać minutami. Ten jeden
    przechodzi realną ścieżką (Argon2id, 64 MiB) i pilnuje, że klucz wyprowadza
    się raz na sesję — inaczej ten test sam stałby się nieznośnie wolny.
    """
    src = tmp_path / "dane"
    src.mkdir()
    for i in range(12):
        (src / f"plik{i}.txt").write_text(f"zawartość {i}", encoding="utf-8")

    dst = tmp_path / "kopia"
    config = make_config(src, dst, encrypt=True, structure="dated")
    keyring = crypto.PasswordKeyring("Prawdziwe-Hasło-Produkcyjne-2026")

    result = engine.run_backup(engine.plan_backup(config, Reporter()), keyring, Reporter())
    assert result.ok and result.files_done == 12, result.errors

    out = tmp_path / "odzyskane"
    restore = engine.run_restore(engine.plan_restore(dst, out), keyring, Reporter())
    assert restore.ok, restore.errors

    for i in range(12):
        assert (out / "dane" / f"plik{i}.txt").read_text(encoding="utf-8") == f"zawartość {i}"

    # Złe hasło nie może odzyskać niczego.
    zly = crypto.PasswordKeyring("Nieprawidłowe-Hasło")
    bad = engine.run_restore(engine.plan_restore(dst, tmp_path / "nic"), zly, Reporter())
    assert not bad.ok
    assert bad.files_done == 0


# ------------------------------------------- regresja: przerwana kopia a manifest


class CancelAfter:
    """Reporter zgłaszający przerwanie po ``n`` plikach.

    Odwzorowuje realny scenariusz: użytkownik zatrzymuje wielogodzinną kopię
    w połowie.
    """

    def __init__(self, n: int) -> None:
        self.n = n
        self.seen = 0

    def reporter(self) -> Reporter:
        def on_file(_name, _index, _total):
            self.seen += 1

        return Reporter(on_file=on_file, is_cancelled=lambda: self.seen >= self.n)


def test_cancelled_backup_keeps_entries_of_other_job(tmp_path):
    """Przerwanie kopii zadania B nie może skasować z manifestu wpisów zadania A.

    Realny incydent: dwa zadania pisały do jednego katalogu na dysku N. Przerwanie
    drugiego wyczyściło manifest pierwszego, więc jego 360 GB przestało być
    widoczne dla programu i kolejny przebieg chciał skopiować wszystko od nowa.
    """
    job_a = tmp_path / "JobA"
    job_b = tmp_path / "JobB"
    dest = tmp_path / "Cel"
    job_a.mkdir()
    job_b.mkdir()
    for i in range(3):
        (job_a / f"a{i}.bin").write_bytes(b"A" * 512)
    for i in range(8):
        (job_b / f"b{i}.bin").write_bytes(b"B" * 512)

    config_a = make_config(job_a, dest, structure="dated", verify_after_write=False)
    run(config_a)
    assert len(Manifest.load(dest).entries) == 3

    config_b = make_config(job_b, dest, structure="dated", verify_after_write=False, workers=1)
    canceller = CancelAfter(3)
    plan_b = engine.plan_backup(config_b, Reporter())
    result = engine.run_backup(plan_b, None, canceller.reporter())
    assert result.cancelled

    manifest = Manifest.load(dest)
    kept = [key for key in manifest.entries if key.startswith("JobA/")]
    assert len(kept) == 3, "przerwana kopia skasowała wpisy drugiego zadania"
    assert "JobA" in manifest.roots, "przerwana kopia skasowała mapowanie katalogów źródłowych"

    # I najważniejsze: powtórka zadania A nie kopiuje niczego od nowa.
    plan_a2 = engine.plan_backup(config_a, Reporter())
    assert plan_a2.to_copy == [], "zadanie A chce skopiować wszystko ponownie"


def test_cancelled_backup_keeps_unchanged_entries(tree, tmp_path):
    """Przerwanie w pętli kopiowania zachowuje wpisy plików niezmienionych."""
    dest = tmp_path / "cel"
    config = make_config(tree, dest, structure="dated", verify_after_write=False, workers=1)
    run(config)
    before = len(Manifest.load(dest).entries)
    assert before == 3

    (tree / "nowy1.txt").write_text("x", encoding="utf-8")
    (tree / "nowy2.txt").write_text("y", encoding="utf-8")
    canceller = CancelAfter(1)
    plan = engine.plan_backup(config, Reporter())
    result = engine.run_backup(plan, None, canceller.reporter())
    assert result.cancelled

    manifest = Manifest.load(dest)
    assert len(manifest.entries) >= before, "przerwanie zgubiło wpisy plików niezmienionych"
    for entry in manifest.entries.values():
        assert (dest / entry.stored).exists(), f"manifest wskazuje na nieistniejący plik {entry.stored}"


# ------------------------------------------- realny koszt kopii na nośniku


def test_plan_counts_cluster_slack(tree, tmp_path, monkeypatch):
    """Plan podaje miejsce zajęte naprawdę, z zaokrągleniem do klastrów.

    Na nośniku z klastrem 256 KB trzy małe pliki zajmują 768 KB, a nie ~4 KB.
    Bez tego kontrola wolnego miejsca przepuszczała kopie, które się nie mieszczą.
    """
    monkeypatch.setattr(engine, "cluster_size", lambda _p: 262144)
    monkeypatch.setattr(engine, "supports_hardlinks", lambda _p: True)
    plan = engine.plan_backup(make_config(tree, tmp_path / "cel"), Reporter())
    assert plan.cluster == 262144
    assert plan.physical_bytes == 3 * 262144
    assert plan.physical_bytes > plan.total_bytes


def test_plan_warns_when_medium_has_no_hardlinks(tree, tmp_path, monkeypatch):
    """Bez twardych dowiązań każda wersja z datą jest pełną kopią — i plan to mówi."""
    monkeypatch.setattr(engine, "cluster_size", lambda _p: 4096)
    monkeypatch.setattr(engine, "supports_hardlinks", lambda _p: False)
    monkeypatch.setattr(engine, "filesystem_name", lambda _p: "exFAT")
    dest = tmp_path / "cel"

    config = make_config(tree, dest, structure="dated", verify_after_write=False)
    run(config)

    plan = engine.plan_backup(config, Reporter())
    assert plan.unchanged and not plan.to_copy
    assert plan.physical_bytes > 0, "powielenie niezmienionych plików musi być policzone"
    assert any("twardych dowiązań" in w for w in plan.warnings)


def test_free_space_check_uses_physical_size(tree, tmp_path, monkeypatch):
    """Kopia, która logicznie się mieści, ale fizycznie nie, jest odrzucana."""
    import shutil as _shutil

    monkeypatch.setattr(engine, "cluster_size", lambda _p: 1024 * 1024)
    monkeypatch.setattr(engine, "supports_hardlinks", lambda _p: True)
    monkeypatch.setattr(
        engine.shutil, "disk_usage", lambda _p: _shutil._ntuple_diskusage(100, 50, 1024 * 1024)
    )
    with pytest.raises(EngineError, match="Za mało miejsca"):
        engine.plan_backup(make_config(tree, tmp_path / "cel"), Reporter())


# ------------------------------------------------- wznawianie przerwanej kopii


@pytest.fixture()
def big_tree(tmp_path):
    """Dwanaście plików — na tyle dużo, by przerwać kopię w połowie."""
    src = tmp_path / "dane"
    src.mkdir()
    for i in range(12):
        (src / f"plik{i:02d}.bin").write_bytes(bytes([i]) * 2048)
    return src


def _incomplete(dest):
    return [r for r in Manifest.load(dest).runs.values() if not r.complete]


def test_interrupted_version_is_marked_incomplete(big_tree, tmp_path):
    """Przerwana kopia zostaje oznaczona jako niedokończona, a nie jako zwykła wersja."""
    dest = tmp_path / "cel"
    config = make_config(big_tree, dest, structure="dated", verify_after_write=False, workers=1)
    plan = engine.plan_backup(config, Reporter())
    result = engine.run_backup(plan, None, CancelAfter(5).reporter())
    assert result.cancelled

    pending = _incomplete(dest)
    assert len(pending) == 1
    assert pending[0].name == plan.version
    assert pending[0].missing_files > 0


def test_resume_adopts_already_copied_files(big_tree, tmp_path):
    """Wznowienie dogrywa wyłącznie brakujące pliki — reszty nie tyka."""
    dest = tmp_path / "cel"
    config = make_config(big_tree, dest, structure="dated", verify_after_write=False, workers=1)
    first = engine.plan_backup(config, Reporter())
    interrupted = engine.run_backup(first, None, CancelAfter(5).reporter())
    assert interrupted.cancelled
    done_before = interrupted.files_done
    assert 0 < done_before < 12

    resume_config = make_config(
        big_tree, dest, structure="dated", verify_after_write=False,
        target_version=first.version,
    )
    plan = engine.plan_backup(resume_config, Reporter())
    assert plan.resuming
    assert plan.version == first.version
    assert len(plan.adopted) == done_before, "wznowienie nie rozpoznało zapisanych plików"
    assert len(plan.to_copy) == 12 - done_before

    result = engine.run_backup(plan, None, Reporter())
    assert result.ok and not result.cancelled
    assert result.files_done == 12 - done_before, "wznowienie skopiowało coś po raz drugi"

    manifest = Manifest.load(dest)
    assert len(manifest.entries) == 12
    assert manifest.runs[first.version].complete
    assert _incomplete(dest) == []
    for entry in manifest.entries.values():
        assert entry.stored.startswith(first.version + "/")
        assert (dest / entry.stored).exists()


def test_resume_works_without_any_manifest(big_tree, tmp_path):
    """Po twardym zabiciu procesu manifest może nie istnieć — wznowienie i tak działa.

    Wznawianie pyta nośnik, a nie manifest: plik leżący pod docelową nazwą jest
    kompletny, bo zapis idzie przez plik tymczasowy i atomową podmianę.
    """
    dest = tmp_path / "cel"
    config = make_config(big_tree, dest, structure="dated", verify_after_write=False, workers=1)
    first = engine.plan_backup(config, Reporter())
    engine.run_backup(first, None, CancelAfter(6).reporter())
    saved = len(list((dest / first.version).rglob("*.bin")))
    assert saved > 0

    # Symulacja zaniku zasilania: żaden ślad stanu kopii nie trafił na dysk —
    # ani manifest, ani podsumowanie, ani dziennik punktów kontrolnych.
    for name in (".cleanvault-manifest", ".cleanvault-manifest.summary", ".cleanvault-manifest.journal"):
        (dest / name).unlink(missing_ok=True)

    resume_config = make_config(
        big_tree, dest, structure="dated", verify_after_write=False,
        target_version=first.version,
    )
    plan = engine.plan_backup(resume_config, Reporter())
    assert len(plan.adopted) == saved, "bez manifestu wznowienie kopiowałoby wszystko od nowa"
    result = engine.run_backup(plan, None, Reporter())
    assert result.ok
    assert result.files_done == 12 - saved
    assert len(Manifest.load(dest).entries) == 12


def test_resume_recopies_file_changed_since_interruption(big_tree, tmp_path):
    """Plik zmieniony po zapisaniu musi zostać dograny ponownie, nie zaadoptowany."""
    dest = tmp_path / "cel"
    config = make_config(big_tree, dest, structure="dated", verify_after_write=False, workers=1)
    first = engine.plan_backup(config, Reporter())
    engine.run_backup(first, None, CancelAfter(5).reporter())

    stored = sorted((dest / first.version).rglob("*.bin"))
    victim = big_tree / stored[0].name
    victim.write_bytes(b"CALKIEM NOWA TRESC" * 200)

    resume_config = make_config(
        big_tree, dest, structure="dated", verify_after_write=False,
        target_version=first.version,
    )
    plan = engine.plan_backup(resume_config, Reporter())
    assert victim.name not in {Path(k).name for k in plan.adopted}, "zmieniony plik został uznany za gotowy"
    engine.run_backup(plan, None, Reporter())
    copied = (dest / first.version / big_tree.name / victim.name)
    assert copied.read_bytes() == victim.read_bytes()


def test_resume_of_unknown_version_is_rejected(big_tree, tmp_path):
    config = make_config(big_tree, tmp_path / "cel", structure="dated", target_version="nie-ma-takiej")
    with pytest.raises(EngineError, match="Nie ma wersji kopii"):
        engine.plan_backup(config, Reporter())


def _run_with(config, keyring):
    plan = engine.plan_backup(config, Reporter())
    return plan, engine.run_backup(plan, keyring, Reporter())


@pytest.mark.parametrize("first, second", [(False, True), (True, False)])
def test_encryption_cannot_change_for_an_existing_backup(tree, tmp_path, keyring, first, second):
    # Pliki bez zmian trafiały do nowej wersji pod nazwą z bieżącego ustawienia: jawne z „.cvlt” nie
    # dawały się przywrócić, a zaszyfrowane bez niej wracały jako szyfrogram (do 3.0.0 włącznie).
    dst = tmp_path / "kopia"
    _run_with(make_config(tree, dst, structure="dated", encrypt=first), keyring if first else None)
    with pytest.raises(EngineError, match="Wskaż nowy, pusty folder kopii"):
        engine.plan_backup(make_config(tree, dst, structure="dated", encrypt=second), Reporter())
    other = tmp_path / "inne"
    other.mkdir()
    (other / "x.txt").write_text("inne foldery mogą mieć własne szyfrowanie", encoding="utf-8")
    engine.plan_backup(make_config(other, dst, structure="dated", encrypt=second), Reporter())


def test_a_file_named_like_a_container_is_not_taken_for_encryption(tmp_path):
    src = tmp_path / "zrodlo"
    src.mkdir()
    (src / "raport.cvlt").write_text("zwykły plik o takiej nazwie", encoding="utf-8")
    dst = tmp_path / "kopia"
    run(make_config(src, dst, structure="dated"))
    engine.plan_backup(make_config(src, dst, structure="dated"), Reporter())  # bez odmowy


@pytest.mark.parametrize("first, second", [(False, True), (True, False)])
def test_restore_reads_files_by_content_in_backups_from_3_0(tree, tmp_path, keyring, monkeypatch, first, second):
    # stan z 3.0.0: szyfrowanie zmienione dla istniejącej kopii, nazwy plików nie pasują do treści
    monkeypatch.setattr(engine, "_check_encryption_unchanged", lambda *args: None)
    stamps = iter(["2026-01-01_@416", "2026-01-02_@416"])
    monkeypatch.setattr(engine.beat, "stamp", lambda *a: next(stamps))
    dst = tmp_path / "kopia"
    _run_with(make_config(tree, dst, structure="dated", encrypt=first), keyring if first else None)
    (tree / "a.txt").write_text("zmieniony", encoding="utf-8")
    _run_with(make_config(tree, dst, structure="dated", encrypt=second), keyring if second else None)
    out = tmp_path / "przywrocone"
    result = engine.run_restore(engine.plan_restore(dst, out), keyring, Reporter())
    assert result.ok, result.errors
    for path in (p for p in tree.rglob("*") if p.is_file()):
        assert (out / tree.name / path.relative_to(tree)).read_bytes() == path.read_bytes()
    if first and not second:  # bez hasła: błąd zamiast szyfrogramu zapisanego jako plik
        bare = tmp_path / "bez-hasla"
        result = engine.run_restore(engine.plan_restore(dst, bare), None, Reporter())
        assert not result.ok and "zaszyfrowany" in result.errors[0]
        assert not any(p.read_bytes().startswith(crypto.MAGIC) for p in bare.rglob("*") if p.is_file())


def test_a_sealed_version_is_topped_up_only_with_a_new_seal(big_tree, tmp_path):
    # Uzupełnienie bez znacznika czasu podmieniało pliki oznakowanej wersji, a stara pieczęć zostawała —
    # audyt widział „podmianę”, płyty nie dało się zrobić (instalacja próbna 3.1.0).
    from cleanvault import proof

    dest = tmp_path / "cel"
    first = engine.plan_backup(make_config(big_tree, dest, structure="dated"), Reporter())
    engine.run_backup(first, None, Reporter())
    proof.seal_version(dest / first.version, [("plik", 1, "0" * 64)], proof.BeatTimeClient("http://127.0.0.1:9"))
    topped = make_config(big_tree, dest, structure="dated", target_version=first.version)
    with pytest.raises(EngineError, match="ma pieczęć Sigelith"):
        engine.plan_backup(topped, Reporter())
    assert engine.plan_backup(make_config(big_tree, dest, structure="dated", target_version=first.version,
                                          timestamp=True), Reporter()).resuming


# ------------------------------ źródło żyjące w trakcie kopii (dogrywka)


def test_file_changed_during_copy_is_not_trusted(tree, tmp_path, monkeypatch):
    """Plik zmieniony w trakcie własnego kopiowania nie trafia do spisu treści.

    Zapisane bajty mogą być sklejką starej i nowej treści. Wpis w manifeście
    mówiłby, że kopia jest aktualna — i plik nigdy nie zostałby poprawiony.
    """
    dst = tmp_path / "kopia"
    real_write = engine._write_stored
    touched: list[str] = []

    def copy_then_mutate(src, target, reporter):
        out = real_write(src, target, reporter)
        if src.name == "b.bin" and src.name not in touched:
            touched.append(src.name)
            # Użytkownik zapisuje plik dokładnie w chwili, gdy go kopiujemy.
            src.write_bytes(os.urandom(9000))
        return out

    monkeypatch.setattr(engine, "_write_stored", copy_then_mutate)
    _, result = run(make_config(tree, dst, verify_after_write=False, catchup_passes=0))

    manifest = Manifest.load(dst)
    assert "zrodlo/b.bin" not in manifest.entries, "niepewny plik został uznany za zapisany"
    assert result.skipped == 1
    assert not manifest.runs[""].complete if "" in manifest.runs else True


def test_catchup_repairs_file_changed_during_copy(tree, tmp_path, monkeypatch):
    """Przebieg uzupełniający dogrywa plik, który zmienił się w trakcie kopiowania."""
    dst = tmp_path / "kopia"
    real_write = engine._write_stored
    touched: list[str] = []

    def copy_then_mutate(src, target, reporter):
        out = real_write(src, target, reporter)
        if src.name == "b.bin" and src.name not in touched:
            touched.append(src.name)
            src.write_bytes(b"TRESC PO ZMIANIE" * 500)
        return out

    monkeypatch.setattr(engine, "_write_stored", copy_then_mutate)
    _, result = run(make_config(tree, dst, verify_after_write=True, catchup_passes=1))

    manifest = Manifest.load(dst)
    assert "zrodlo/b.bin" in manifest.entries, "dogrywka nie naprawiła niepewnego pliku"
    stored = dst / manifest.entries["zrodlo/b.bin"].stored
    assert stored.read_bytes() == (tree / "b.bin").read_bytes()
    assert result.ok


def test_catchup_saves_files_created_during_backup(tree, tmp_path, monkeypatch):
    """Pliki, które powstały w źródle w trakcie kopii, trafiają do tej samej wersji.

    Bez tego użytkownik pracujący na danych przez kilkanaście godzin kopiowania
    dostawał kopię niekompletną już w chwili jej zakończenia.
    """
    dst = tmp_path / "kopia"
    real_write = engine._write_stored
    created: list[str] = []

    def copy_then_create(src, target, reporter):
        out = real_write(src, target, reporter)
        if not created:
            created.append("tak")
            # zawsze w głównym folderze źródła: przy kopii równoległej pierwszy skopiowany
            # plik bywa w „pod/”, a wtedy nowy plik lądował obok niego, nie tam, gdzie go szukamy
            (tree / "powstal_w_trakcie.txt").write_text("nowe dane", encoding="utf-8")
        return out

    monkeypatch.setattr(engine, "_write_stored", copy_then_create)
    plan, result = run(
        make_config(tree, dst, structure="dated", verify_after_write=False, catchup_passes=1)
    )

    manifest = Manifest.load(dst)
    assert "zrodlo/powstal_w_trakcie.txt" in manifest.entries, "dogrywka pominęła nowy plik"
    assert (dst / manifest.entries["zrodlo/powstal_w_trakcie.txt"].stored).exists()
    assert manifest.runs[plan.version].complete
    assert result.files_done == 4


def test_catchup_can_be_switched_off(tree, tmp_path):
    """catchup_passes=0 zachowuje stare zachowanie: jeden przebieg i koniec."""
    dst = tmp_path / "kopia"
    _, result = run(make_config(tree, dst, catchup_passes=0))
    assert result.ok and result.files_done == 3


# ------------------------------------- mniej pytań do nośnika z kopią (3.2)


def _count_questions(monkeypatch) -> list[str]:
    """Liczy pytania do nośnika z kopią o pojedynczy plik: „czy leży w kopii” i „czy jest w tej wersji”."""
    asked: list[str] = []
    real_exists, real_adoptable = engine._stored_exists, engine._adoptable

    def exists(destination, entry):
        asked.append("kopia")
        return real_exists(destination, entry)

    def adoptable(*args, **kwargs):
        asked.append("wersja")
        return real_adoptable(*args, **kwargs)

    monkeypatch.setattr(engine, "_stored_exists", exists)
    monkeypatch.setattr(engine, "_adoptable", adoptable)
    return asked


def test_a_new_dated_version_costs_one_link_per_unchanged_file(tree, tmp_path, monkeypatch):
    """Kolejna wersja z datą przy niezmienionym źródle: nośnik dostaje samo dowiązanie.

    Do 3.1.2 każdy niezmieniony plik kosztował nośnik z kopią cztery operacje: pytanie,
    czy leży w kopii, pytanie przed dowiązaniem, dowiązanie i pytanie w przebiegu
    uzupełniającym. Przy dwóch milionach plików i dysku talerzowym to były godziny.
    """
    dst = tmp_path / "kopia"
    config = make_config(tree, dst, structure="dated", catchup_passes=1)
    stamps = iter(["2026-01-01_@416", "2026-01-02_@416"])
    monkeypatch.setattr(engine.beat, "stamp", lambda *a: next(stamps))
    run(config)

    asked = _count_questions(monkeypatch)
    plan, result = run(config)

    assert result.ok and not plan.to_copy and len(plan.unchanged) == 3
    assert asked == []
    old, new = dst / "2026-01-01_@416" / "zrodlo", dst / "2026-01-02_@416" / "zrodlo"
    for name in ("a.txt", "b.bin", "pod/c.txt"):
        assert os.path.samefile(old / name, new / name)
    assert Manifest.load(dst).runs["2026-01-02_@416"].complete


def test_a_mirror_asks_the_copy_once_not_again_in_the_catchup_pass(tree, tmp_path, monkeypatch):
    """Lustro nie ma dowiązań, więc o plik w kopii pyta plan. Przebieg uzupełniający już nie."""
    dst = tmp_path / "kopia"
    config = make_config(tree, dst, catchup_passes=1)
    run(config)

    asked = _count_questions(monkeypatch)
    plan, result = run(config)

    assert result.ok and not plan.to_copy
    assert asked == ["kopia"] * 3


def test_a_first_copy_is_not_looked_up_again_in_the_catchup_pass(tree, tmp_path, monkeypatch):
    """Pliki zapisane przed chwilą przebieg uzupełniający zna ze spisu, nie z nośnika."""
    dst = tmp_path / "kopia"
    asked = _count_questions(monkeypatch)

    _, result = run(make_config(tree, dst, structure="dated", catchup_passes=1))

    assert result.ok and result.files_done == 3
    assert asked == []


@pytest.mark.parametrize("hardlinks", [True, False], ids=["dowiazania", "bez-dowiazan"])
def test_a_file_gone_from_the_copy_is_written_again_into_the_new_version(tree, tmp_path, monkeypatch, hardlinks):
    """Plan nie pyta już nośnika o plik ze starszej wersji: brak wychodzi przy dowiązaniu.

    Plik skasowany z kopii (ręcznie, przez naprawę dysku) musi mimo to wrócić do niej przy
    najbliższym przebiegu, tak jak wracał, gdy plan pytał nośnik o każdy plik.
    """
    dst = tmp_path / "kopia"
    config = make_config(tree, dst, structure="dated", catchup_passes=1)
    stamps = iter(["2026-01-01_@416", "2026-01-02_@416"])
    monkeypatch.setattr(engine.beat, "stamp", lambda *a: next(stamps))
    run(config)
    (dst / "2026-01-01_@416" / "zrodlo" / "a.txt").unlink()
    if not hardlinks:
        def no_links(*_args, **_kwargs):
            raise OSError("system plików nie wspiera twardych dowiązań")

        monkeypatch.setattr(engine.os, "link", no_links)

    _, result = run(config)

    assert result.ok, result.errors
    assert result.files_done == 1
    new = dst / "2026-01-02_@416" / "zrodlo"
    assert (new / "a.txt").read_text(encoding="utf-8") == "alfa"
    assert (new / "b.bin").read_bytes() == (tree / "b.bin").read_bytes()
    manifest = Manifest.load(dst)
    assert manifest.entries["zrodlo/a.txt"].stored == "2026-01-02_@416/zrodlo/a.txt"
    assert manifest.runs["2026-01-02_@416"].complete
    for entry in manifest.entries.values():
        assert (dst / entry.stored).exists(), f"brak pliku {entry.stored} wskazywanego przez spis"


def test_a_whole_version_gone_from_the_copy_is_planned_as_a_fresh_copy(tree, tmp_path, monkeypatch):
    """Skasowany cały folder starszej wersji: plan z góry pokazuje, że wszystko trzeba zapisać od nowa."""
    import shutil

    dst = tmp_path / "kopia"
    config = make_config(tree, dst, structure="dated", catchup_passes=1)
    stamps = iter(["2026-01-01_@416", "2026-01-02_@416"])
    monkeypatch.setattr(engine.beat, "stamp", lambda *a: next(stamps))
    run(config)
    shutil.rmtree(dst / "2026-01-01_@416")

    plan, result = run(config)

    assert sorted(item.reason for item in plan.to_copy) == ["brak w kopii"] * 3
    assert plan.total_bytes == sum(p.stat().st_size for p in tree.rglob("*") if p.is_file())
    assert result.ok and result.files_done == 3
    assert Manifest.load(dst).runs["2026-01-02_@416"].complete


def test_a_file_gone_from_the_copy_and_unreadable_leaves_no_entry_behind(tree, tmp_path, monkeypatch):
    """Spis nie może wskazywać pliku, którego nie ma w kopii i którego nie udało się zapisać od nowa."""
    dst = tmp_path / "kopia"
    config = make_config(tree, dst, structure="dated", catchup_passes=0)
    stamps = iter(["2026-01-01_@416", "2026-01-02_@416"])
    monkeypatch.setattr(engine.beat, "stamp", lambda *a: next(stamps))
    run(config)
    (dst / "2026-01-01_@416" / "zrodlo" / "a.txt").unlink()
    real_write = engine._write_stored

    def unreadable(src, target, reporter):
        if Path(src).name == "a.txt":
            raise OSError("nie da się odczytać")
        return real_write(src, target, reporter)

    monkeypatch.setattr(engine, "_write_stored", unreadable)
    _, result = run(config)

    assert not result.ok
    assert [error.partition(":")[0] for error in result.errors] == ["zrodlo/a.txt"]
    manifest = Manifest.load(dst)
    assert "zrodlo/a.txt" not in manifest.entries
    assert not manifest.runs["2026-01-02_@416"].complete
    for entry in manifest.entries.values():
        assert (dst / entry.stored).exists(), f"brak pliku {entry.stored} wskazywanego przez spis"


def test_linking_replaces_a_stray_file_and_keeps_a_matching_one(tmp_path):
    """Dowiązanie idzie pierwsze; dopiero gdy pod nową nazwą coś leży, rozstrzyga porównanie."""
    dst = tmp_path / "kopia"
    old = dst / "v1" / "zrodlo"
    new = dst / "v2" / "zrodlo"
    old.mkdir(parents=True)
    new.mkdir(parents=True)
    config = make_config(tmp_path, dst, structure="dated")
    entries = {}
    for name in ("obcy.txt", "zgodny.txt"):
        (old / name).write_text("treść z kopii", encoding="utf-8")
        st = (old / name).stat()
        entries[name] = engine.ManifestEntry(st.st_size, st.st_mtime, "", f"v1/zrodlo/{name}", st.st_size)
    (new / "obcy.txt").write_text("pozostałość po przerwanym zapisie", encoding="utf-8")
    (new / "zgodny.txt").write_text("treść z kopii", encoding="utf-8")
    os.utime(new / "zgodny.txt", (entries["zgodny.txt"].mtime, entries["zgodny.txt"].mtime))

    for name, entry in entries.items():
        linked = engine._link_into_version(dst, f"zrodlo/{name}", entry, "v2/", config, Reporter())
        assert linked.stored == f"v2/zrodlo/{name}"

    assert os.path.samefile(old / "obcy.txt", new / "obcy.txt")
    assert not os.path.samefile(old / "zgodny.txt", new / "zgodny.txt")
    assert (new / "zgodny.txt").read_text(encoding="utf-8") == "treść z kopii"


def test_linking_reports_a_file_gone_from_the_copy(tmp_path):
    dst = tmp_path / "kopia"
    (dst / "v1" / "zrodlo").mkdir(parents=True)
    config = make_config(tmp_path, dst, structure="dated")
    entry = engine.ManifestEntry(5, time.time(), "", "v1/zrodlo/a.txt", 5)

    with pytest.raises(engine.StoredMissing):
        engine._link_into_version(dst, "zrodlo/a.txt", entry, "v2/", config, Reporter())


# --------------------------------------- pliki dostępne tylko online (3.2)

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="atrybuty plików „na żądanie” są tylko w Windows")


def make_online_only(path: Path) -> None:
    """Nadaje plikowi atrybut „offline”: Windows zgłasza tak plik, którego treści nie ma na dysku.

    Prawdziwy plik z chmury ma zwykle FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS, którego program
    nie może nadać sam; FILE_ATTRIBUTE_OFFLINE da się ustawić i skaner traktuje go tak samo.
    """
    import ctypes

    assert ctypes.windll.kernel32.SetFileAttributesW(str(path), 0x1000)


def _reads(monkeypatch) -> list[str]:
    """Nazwy plików źródłowych, których treść przebieg przeczytał (zapis albo suma kontrolna)."""
    read: list[str] = []
    real_write, real_hash = engine._write_stored, engine.hash_file

    def write(src, target, reporter):
        read.append(Path(src).name)
        return real_write(src, target, reporter)

    def digest(path, cancel=None):
        read.append(Path(path).name)
        return real_hash(path, cancel=cancel)

    monkeypatch.setattr(engine, "_write_stored", write)
    monkeypatch.setattr(engine, "hash_file", digest)
    return read


@windows_only
@pytest.mark.parametrize("structure", ["mirror", "dated"])
def test_a_new_online_only_file_is_not_read_and_is_reported(tree, tmp_path, monkeypatch, structure):
    dst = tmp_path / "kopia"
    make_online_only(tree / "b.bin")
    read = _reads(monkeypatch)

    plan, result = run(make_config(tree, dst, structure=structure, skip_online=True, catchup_passes=1))

    assert result.ok, result.errors
    assert "b.bin" not in read
    assert plan.online_skipped == ["zrodlo/b.bin"]
    assert result.files_done == 2
    assert "zrodlo/b.bin" not in Manifest.load(dst).entries
    note = engine.online_note(1)
    assert note in result.notes and note in plan.warnings
    assert result.notes.count(note) == 1, "przebieg uzupełniający nie powtarza uwagi"


@windows_only
def test_an_unchanged_online_only_file_stays_in_the_new_version_unread(tree, tmp_path, monkeypatch):
    """Plik skopiowany, zanim trafił do chmury, zostaje w kopii: dowiązanie nie czyta źródła."""
    dst = tmp_path / "kopia"
    stamps = iter(["2026-01-01_@416", "2026-01-02_@416"])
    monkeypatch.setattr(engine.beat, "stamp", lambda *a: next(stamps))
    config = make_config(tree, dst, structure="dated", skip_online=True, thorough=True)
    content = (tree / "b.bin").read_bytes()
    run(config)
    make_online_only(tree / "b.bin")
    read = _reads(monkeypatch)

    plan, result = run(config)

    assert result.ok and "b.bin" not in read
    assert plan.online_skipped == [] and not result.notes
    assert (dst / "2026-01-02_@416" / "zrodlo" / "b.bin").read_bytes() == content


@windows_only
def test_a_changed_online_only_file_keeps_its_older_copy(tree, tmp_path, monkeypatch):
    dst = tmp_path / "kopia"
    config = make_config(tree, dst, skip_online=True)
    content = (tree / "b.bin").read_bytes()
    run(config)
    (tree / "b.bin").write_bytes(b"nowa tresc w chmurze")
    make_online_only(tree / "b.bin")
    read = _reads(monkeypatch)

    plan, result = run(config)

    assert result.ok and "b.bin" not in read
    assert plan.online_skipped == ["zrodlo/b.bin"]
    assert (dst / "zrodlo" / "b.bin").read_bytes() == content
    assert Manifest.load(dst).entries["zrodlo/b.bin"].size == len(content)


@windows_only
def test_an_online_only_file_gone_from_the_copy_is_not_downloaded_to_restore_it(tree, tmp_path, monkeypatch):
    dst = tmp_path / "kopia"
    stamps = iter(["2026-01-01_@416", "2026-01-02_@416"])
    monkeypatch.setattr(engine.beat, "stamp", lambda *a: next(stamps))
    config = make_config(tree, dst, structure="dated", skip_online=True, catchup_passes=0)
    run(config)
    make_online_only(tree / "b.bin")
    (dst / "2026-01-01_@416" / "zrodlo" / "b.bin").unlink()
    read = _reads(monkeypatch)

    plan, result = run(config)

    assert result.ok and "b.bin" not in read
    assert plan.online_skipped == ["zrodlo/b.bin"]
    manifest = Manifest.load(dst)
    assert "zrodlo/b.bin" not in manifest.entries
    for entry in manifest.entries.values():
        assert (dst / entry.stored).exists()


@windows_only
def test_without_the_option_online_only_files_are_copied_as_before(tree, tmp_path):
    dst = tmp_path / "kopia"
    make_online_only(tree / "b.bin")

    plan, result = run(make_config(tree, dst))

    assert result.ok and result.files_done == 3
    assert plan.online_skipped == [] and not plan.online
    assert (dst / "zrodlo" / "b.bin").read_bytes() == (tree / "b.bin").read_bytes()
