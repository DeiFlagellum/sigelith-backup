"""Układ „lustro z historią zmian”: aktualne pliki w jednym miejscu, poprzednie postacie w historii.

Najważniejsza zasada, której pilnują te testy: poprzednia postać pliku znika z lustra dopiero
wtedy, gdy leży w historii albo gdy nowa jest zapisana i sprawdzona. W żadnym kroku, także
po awarii w jego połowie, nie zostaje ani zniszczona, ani zgubiona.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import time
from pathlib import Path

import pytest

from cleanvault import chunks, crypto, engine, history
from cleanvault.crypto import KdfParams, PasswordKeyring
from cleanvault.engine import BackupConfig, Reporter
from cleanvault.paths import HISTORY_DIR
from cleanvault.snapshot import Manifest


@pytest.fixture()
def keyring() -> PasswordKeyring:
    return PasswordKeyring("Test-Hasło", KdfParams(crypto.KDF_PBKDF2_SHA256, b"s" * 16, 1000))


@pytest.fixture()
def tree(tmp_path):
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
        structure="history",
        encrypt=False,
        verify_after_write=True,
        excludes=[],
        catchup_passes=0,
    )
    params.update(kwargs)
    return BackupConfig(**params)


def run(config, key=None) -> tuple[engine.BackupPlan, engine.OperationResult]:
    reporter = Reporter()
    plan = engine.plan_backup(config, reporter)
    return plan, engine.run_backup(plan, key, reporter)


def records(dst, folder, label="zrodlo") -> list[dict]:
    path = history.changes_path(dst, folder, label)
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def ops(dst, folder, label="zrodlo") -> list[tuple[str, str]]:
    return [(r["op"], r.get("key", "")) for r in records(dst, folder, label) if r["op"] != "end"]


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ------------------------------------------------------------------ zwykły przebieg


def test_first_run_describes_the_whole_source_with_one_record(tree, tmp_path):
    dst = tmp_path / "kopia"
    plan, result = run(make_config(tree, dst))

    assert result.ok
    assert (dst / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "alfa"
    assert history.folders(dst) == [plan.history_folder]
    assert records(dst, plan.history_folder)[0] == {"op": "root", "key": "zrodlo"}
    assert records(dst, plan.history_folder)[-1]["op"] == "end"
    assert ops(dst, plan.history_folder) == [("root", "zrodlo")], "bez rekordu dla każdego z plików"
    assert not list((dst / HISTORY_DIR).glob("*" + history.FILLING_SUFFIX))


def test_a_run_without_changes_leaves_no_history_folder(tree, tmp_path):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))
    before = history.folders(dst)

    plan, result = run(make_config(tree, dst))

    assert result.ok and plan.to_copy == []
    assert history.folders(dst) == before


def test_a_changed_file_keeps_its_previous_form_in_history(tree, tmp_path):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))
    (tree / "a.txt").write_text("alfa zmieniona", encoding="utf-8")

    plan, result = run(make_config(tree, dst))

    assert result.ok and result.files_done == 1
    assert (dst / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "alfa zmieniona"
    kept = dst / HISTORY_DIR / plan.history_folder / "zrodlo" / "a.txt"
    assert kept.read_text(encoding="utf-8") == "alfa"
    (record,) = [r for r in records(dst, plan.history_folder) if r["op"] == "replaced"]
    assert record["key"] == "zrodlo/a.txt" and record["stored"] == "zrodlo/a.txt"
    assert record["size"] == 4 and record["sha256"] == sha("alfa")
    assert records(dst, plan.history_folder)[-1]["op"] == "end"
    assert not (dst / "zrodlo" / "a.txt.part").exists()
    entry = Manifest.load(dst).entries["zrodlo/a.txt"]
    assert entry.stored == "zrodlo/a.txt" and entry.sha256 == sha("alfa zmieniona")


def test_a_new_file_is_recorded_as_added(tree, tmp_path):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))
    (tree / "nowy.txt").write_text("nowy", encoding="utf-8")

    plan, result = run(make_config(tree, dst))

    assert result.ok
    assert ops(dst, plan.history_folder) == [("added", "zrodlo/nowy.txt")]
    assert not (dst / HISTORY_DIR / plan.history_folder / "zrodlo").exists()


def test_a_file_deleted_in_the_source_moves_to_history_when_asked(tree, tmp_path):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst, delete_removed=True))
    (tree / "pod" / "c.txt").unlink()

    plan, result = run(make_config(tree, dst, delete_removed=True))

    assert result.ok
    assert not (dst / "zrodlo" / "pod" / "c.txt").exists()
    assert (dst / HISTORY_DIR / plan.history_folder / "zrodlo" / "pod" / "c.txt").read_text(encoding="utf-8") == "gamma"
    assert ops(dst, plan.history_folder) == [("removed", "zrodlo/pod/c.txt")]
    assert "zrodlo/pod/c.txt" not in Manifest.load(dst).entries


def test_a_file_deleted_in_the_source_stays_in_the_mirror_by_default(tree, tmp_path):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))
    before = history.folders(dst)
    (tree / "pod" / "c.txt").unlink()

    _, result = run(make_config(tree, dst))

    assert result.ok
    assert (dst / "zrodlo" / "pod" / "c.txt").read_text(encoding="utf-8") == "gamma"
    assert history.folders(dst) == before
    assert "zrodlo/pod/c.txt" in Manifest.load(dst).entries


def test_an_encrypted_copy_keeps_the_previous_container(tree, tmp_path, keyring):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst, encrypt=True), keyring)
    (tree / "a.txt").write_text("alfa zmieniona", encoding="utf-8")

    plan, result = run(make_config(tree, dst, encrypt=True), keyring)

    assert result.ok
    kept = dst / HISTORY_DIR / plan.history_folder / "zrodlo" / "a.txt.cvlt"
    crypto.decrypt_file(kept, tmp_path / "stara.txt", keyring)
    assert (tmp_path / "stara.txt").read_text(encoding="utf-8") == "alfa"
    crypto.decrypt_file(dst / "zrodlo" / "a.txt.cvlt", tmp_path / "nowa.txt", keyring)
    assert (tmp_path / "nowa.txt").read_text(encoding="utf-8") == "alfa zmieniona"
    assert not (dst / "zrodlo" / "a.txt.cvlt.part").exists()
    (record,) = [r for r in records(dst, plan.history_folder) if r["op"] == "replaced"]
    assert record["stored"] == "zrodlo/a.txt.cvlt" and record["sha256"] == sha("alfa")


def test_a_file_in_the_mirror_unknown_to_the_manifest_is_overwritten_without_history(tree, tmp_path):
    """Historia to poprzednie wersje plików, które program sam zapisał. Obcy plik pod tą nazwą
    (albo plik urwany przez awarię przy pierwszym zapisie) nie jest poprzednią wersją."""
    dst = tmp_path / "kopia"
    (dst / "zrodlo").mkdir(parents=True)
    (dst / "zrodlo" / "a.txt").write_text("cos obcego i dluzszego", encoding="utf-8")

    plan, result = run(make_config(tree, dst))

    assert result.ok
    assert (dst / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "alfa"
    assert not (dst / HISTORY_DIR / plan.history_folder / "zrodlo").exists()


def test_a_mirror_file_that_differs_from_the_manifest_goes_to_history_without_a_checksum(tree, tmp_path):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))
    (dst / "zrodlo" / "a.txt").write_text("ktos to zmienil w kopii", encoding="utf-8")
    (tree / "a.txt").write_text("alfa zmieniona", encoding="utf-8")

    plan, result = run(make_config(tree, dst))

    assert result.ok
    kept = dst / HISTORY_DIR / plan.history_folder / "zrodlo" / "a.txt"
    assert kept.read_text(encoding="utf-8") == "ktos to zmienil w kopii"
    (record,) = [r for r in records(dst, plan.history_folder) if r["op"] == "replaced"]
    assert record["sha256"] == "" and record["size"] == len("ktos to zmienil w kopii")


# --------------------------------------------------------------------- awarie w połowie


def test_a_failed_check_of_the_new_file_leaves_the_previous_one_in_the_mirror(tree, tmp_path, monkeypatch):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))
    (tree / "a.txt").write_text("alfa zmieniona", encoding="utf-8")

    def refuse(*_args, **_kwargs):
        raise engine.EngineError("zapis nie zgadza sie ze zrodlem")

    monkeypatch.setattr(engine, "_verify_stored", refuse)
    plan, result = run(make_config(tree, dst))
    monkeypatch.undo()

    assert not result.ok
    assert (dst / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "alfa", "stara postać nietknięta"
    assert not (dst / "zrodlo" / "a.txt.part").exists()
    assert not (dst / HISTORY_DIR / plan.history_folder / "zrodlo").exists()
    assert Manifest.load(dst).entries["zrodlo/a.txt"].sha256 == sha("alfa"), "spis nadal opisuje starą postać"

    plan, result = run(make_config(tree, dst))
    assert result.ok
    assert (dst / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "alfa zmieniona"
    assert (dst / HISTORY_DIR / plan.history_folder / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "alfa"


def test_power_loss_between_moving_the_old_file_and_placing_the_new_one(tree, tmp_path, monkeypatch):
    """Najgorsza chwila: stara postać jest już w historii, nowa jeszcze pod nazwą tymczasową."""
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))
    (tree / "a.txt").write_text("alfa zmieniona", encoding="utf-8")

    class PowerLoss(BaseException):
        pass

    def lights_out(_temp, _final):
        raise PowerLoss

    monkeypatch.setattr(engine, "_replace", lights_out)
    monkeypatch.setattr(engine, "_unlink_quiet", lambda _path: None)  # po zaniku zasilania nikt nie sprząta
    reporter = Reporter()
    plan = engine.plan_backup(make_config(tree, dst, workers=1), reporter)
    with pytest.raises(PowerLoss):
        engine._store_one(plan.to_copy[0], _context(plan, reporter))
    monkeypatch.undo()

    crashed = plan.history_folder
    assert not (dst / "zrodlo" / "a.txt").exists()
    assert (dst / HISTORY_DIR / crashed / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "alfa"
    assert (dst / "zrodlo" / "a.txt.part").exists()

    plan, result = run(make_config(tree, dst))

    assert result.ok
    assert [item.reason for item in plan.to_copy] == ["brak w kopii"]
    assert (dst / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "alfa zmieniona"
    assert not (dst / "zrodlo" / "a.txt.part").exists(), "pozostałość po awarii sprzątnięta"
    assert (dst / HISTORY_DIR / crashed / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "alfa"
    # Rekord przepadł razem z zasilaniem, ale odczyt historii znajduje postać w folderze.
    (form,) = [c for c in history.changes(dst, crashed, "zrodlo") if isinstance(c, history.Form)]
    assert form.key == "zrodlo/a.txt" and form.size == 4


def _context(plan, reporter) -> engine._PassContext:
    manifest = Manifest.load(plan.destination)
    return engine._PassContext(
        config=plan.config, destination=plan.destination, version_prefix="", keyring=None, reporter=reporter,
        dirs=engine.DirectoryCache(), total=1,
        history=history.Recorder(plan.destination, plan.history_folder, plan.mtime_tolerance),
        previous=manifest.entries,
    )


def test_a_file_that_could_not_be_copied_keeps_its_history_for_the_next_run(tree, tmp_path, monkeypatch):
    """Plik otwarty w innym programie: kopia się nie udała, stara postać leży w lustrze.
    Następny przebieg musi ją jeszcze umieć odłożyć do historii."""
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))
    (tree / "a.txt").write_text("alfa zmieniona", encoding="utf-8")
    real = engine._write_stored

    def busy(src, dst_path, reporter):
        if Path(src).name == "a.txt":
            raise OSError(5, "odmowa dostepu")
        return real(src, dst_path, reporter)

    monkeypatch.setattr(engine, "_write_stored", busy)
    _, failed = run(make_config(tree, dst))
    monkeypatch.undo()
    assert not failed.ok
    assert (dst / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "alfa"

    plan, result = run(make_config(tree, dst))

    assert result.ok
    assert [item.reason for item in plan.to_copy] == ["zmieniony"]
    assert (dst / HISTORY_DIR / plan.history_folder / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "alfa"


def test_a_previous_form_that_cannot_be_moved_is_not_overwritten(tree, tmp_path, monkeypatch):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))
    (tree / "a.txt").write_text("alfa zmieniona", encoding="utf-8")
    real = os.rename

    def stuck(src, dst_path, *args, **kwargs):
        if HISTORY_DIR in str(dst_path):
            raise PermissionError(13, "zajety")
        return real(src, dst_path, *args, **kwargs)

    monkeypatch.setattr(history.os, "rename", stuck)
    _, result = run(make_config(tree, dst))
    monkeypatch.undo()

    assert not result.ok
    assert (dst / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "alfa"
    assert not (dst / "zrodlo" / "a.txt.part").exists()


def test_an_interrupted_first_copy_does_not_record_a_million_added_files(tree, tmp_path):
    dst = tmp_path / "kopia"
    calls = {"n": 0}

    def cancelled() -> bool:
        calls["n"] += 1
        return calls["n"] > 6

    reporter = Reporter(is_cancelled=cancelled)
    plan = engine.plan_backup(make_config(tree, dst, workers=1), Reporter())
    first = engine.run_backup(plan, None, reporter)
    assert first.cancelled
    assert list((dst / HISTORY_DIR).glob("*" + history.FILLING_SUFFIX)), "źródło nadal się zapełnia"

    plan, result = run(make_config(tree, dst))

    assert result.ok
    assert not list((dst / HISTORY_DIR).glob("*" + history.FILLING_SUFFIX))
    added = [op for folder in history.folders(dst) for op in ops(dst, folder) if op[0] == "added"]
    assert added == []

    (tree / "po.txt").write_text("po zapelnieniu", encoding="utf-8")
    plan, result = run(make_config(tree, dst))
    assert ops(dst, plan.history_folder) == [("added", "zrodlo/po.txt")]


# -------------------------------------------------------------- jeden folder na dzień


def test_the_same_history_folder_keeps_the_earliest_form_of_a_file(tree, tmp_path):
    """Dogrywka i tryb „na bieżąco” piszą do istniejącego folderu: zostaje w nim stan pliku
    sprzed pierwszej zmiany, a późniejsza postać pośrednia jest nadpisywana."""
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))
    (tree / "a.txt").write_text("druga postac", encoding="utf-8")
    plan, _ = run(make_config(tree, dst))
    folder = plan.history_folder

    (tree / "a.txt").write_text("trzecia postac pliku", encoding="utf-8")
    again, result = run(make_config(tree, dst, history_folder=folder))

    assert result.ok and again.history_folder == folder
    assert (dst / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "trzecia postac pliku"
    assert (dst / HISTORY_DIR / folder / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "alfa"
    assert [op for op in ops(dst, folder) if op[0] == "replaced"] == [("replaced", "zrodlo/a.txt")]


def test_live_runs_share_the_folder_of_the_day(tree, tmp_path):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))
    (tree / "a.txt").write_text("druga postac", encoding="utf-8")
    first, _ = run(make_config(tree, dst, history_daily=True))
    (tree / "b.bin").write_bytes(b"inna tresc")

    second, result = run(make_config(tree, dst, history_daily=True))

    assert result.ok
    assert second.history_folder == first.history_folder
    assert (dst / HISTORY_DIR / first.history_folder / "zrodlo" / "b.bin").stat().st_size == 4096


def test_the_catchup_pass_writes_to_the_history_folder_of_the_main_pass(tree, tmp_path, monkeypatch):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))
    (tree / "a.txt").write_text("druga postac", encoding="utf-8")
    real = engine._run_backup_pass
    seen: list[str] = []

    def spy(plan, keyring, reporter):
        if not seen:  # w trakcie głównego przebiegu zmienia się drugi plik
            (tree / "pod" / "c.txt").write_text("gamma zmieniona", encoding="utf-8")
        seen.append(plan.history_folder)
        return real(plan, keyring, reporter)

    monkeypatch.setattr(engine, "_run_backup_pass", spy)
    plan, result = run(make_config(tree, dst, catchup_passes=1))

    assert result.ok
    assert seen == [plan.history_folder, plan.history_folder]
    folder = dst / HISTORY_DIR / plan.history_folder / "zrodlo"
    assert (folder / "a.txt").read_text(encoding="utf-8") == "alfa"
    assert (folder / "pod" / "c.txt").read_text(encoding="utf-8") == "gamma"


# -------------------------------------------------------------------------- sprzątanie


def _old_folder(monkeypatch, name: str):
    monkeypatch.setattr(engine.history, "new_folder", lambda _destination, now=None: name)


def test_history_older_than_the_period_is_removed_after_a_run(tree, tmp_path, monkeypatch):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst, history_days=90))
    old = time.time() - 100 * 86400
    name = history.beat.stamp(old)
    _old_folder(monkeypatch, name)
    (tree / "a.txt").write_text("druga postac", encoding="utf-8")
    run(make_config(tree, dst, history_days=90))
    monkeypatch.undo()
    assert (dst / HISTORY_DIR / name / "zrodlo" / "a.txt").exists()

    (tree / "a.txt").write_text("trzecia postac pliku", encoding="utf-8")
    plan, result = run(make_config(tree, dst, history_days=90))

    assert result.ok
    assert not (dst / HISTORY_DIR / name).exists()
    assert (dst / HISTORY_DIR / plan.history_folder / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "druga postac"


def test_history_is_kept_forever_when_the_period_is_zero(tree, tmp_path, monkeypatch):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst, history_days=0))
    name = history.beat.stamp(time.time() - 4000 * 86400)
    _old_folder(monkeypatch, name)
    (tree / "a.txt").write_text("druga postac", encoding="utf-8")
    run(make_config(tree, dst, history_days=0))
    monkeypatch.undo()

    (tree / "a.txt").write_text("trzecia postac pliku", encoding="utf-8")
    run(make_config(tree, dst, history_days=0))

    assert (dst / HISTORY_DIR / name / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "alfa"


def test_pruning_leaves_the_history_of_another_job_in_the_same_destination(tree, tmp_path, monkeypatch):
    dst = tmp_path / "kopia"
    other = tmp_path / "inne"
    other.mkdir()
    (other / "x.txt").write_text("iks", encoding="utf-8")
    run(make_config(tree, dst))
    run(make_config(other, dst, history_days=0))
    name = history.beat.stamp(time.time() - 100 * 86400)
    _old_folder(monkeypatch, name)
    (tree / "a.txt").write_text("druga postac", encoding="utf-8")
    (other / "x.txt").write_text("iks zmieniony", encoding="utf-8")
    run(make_config(tree, dst, history_days=0))
    run(make_config(other, dst, history_days=0))
    monkeypatch.undo()

    (tree / "a.txt").write_text("trzecia postac pliku", encoding="utf-8")
    _, result = run(make_config(tree, dst, history_days=30))

    assert result.ok
    assert not (dst / HISTORY_DIR / name / "zrodlo").exists()
    assert not history.changes_path(dst, name, "zrodlo").exists()
    assert (dst / HISTORY_DIR / name / "inne" / "x.txt").read_text(encoding="utf-8") == "iks"
    assert history.changes_path(dst, name, "inne").exists()


# ----------------------------------------------------------------------- stan z dnia


def test_state_before_a_run_is_put_together_from_history(tree, tmp_path):
    dst = tmp_path / "kopia"
    config = make_config(tree, dst, delete_removed=True)
    run(config)

    (tree / "a.txt").write_text("druga postac", encoding="utf-8")
    (tree / "d.txt").write_text("dodany", encoding="utf-8")
    second, _ = run(config)

    (tree / "a.txt").write_text("trzecia postac pliku", encoding="utf-8")
    (tree / "pod" / "c.txt").unlink()
    third, _ = run(config)

    files, absent = history.state_before(dst, second.history_folder, ["zrodlo"])
    assert absent == set()
    assert files["zrodlo/d.txt"] is None, "plik dodany w tym przebiegu wtedy nie istniał"
    assert (dst / files["zrodlo/a.txt"].stored).read_text(encoding="utf-8") == "alfa"
    assert (dst / files["zrodlo/pod/c.txt"].stored).read_text(encoding="utf-8") == "gamma"
    assert "zrodlo/b.bin" not in files, "plik bez zmian jest w lustrze"

    files, absent = history.state_before(dst, third.history_folder, ["zrodlo"])
    assert (dst / files["zrodlo/a.txt"].stored).read_text(encoding="utf-8") == "druga postac"
    assert "zrodlo/d.txt" not in files
    assert files["zrodlo/pod/c.txt"].op == "removed"

    first = history.folders(dst)[0]
    _, absent = history.state_before(dst, first, ["zrodlo"])
    assert absent == {"zrodlo"}, "przed pierwszym przebiegiem źródła w kopii nie było"


def test_history_folders_are_listed_in_the_order_of_runs(tmp_path):
    base = tmp_path / HISTORY_DIR
    for name in ("2026-12-11_@612_10", "2026-12-11_@612", "2026-12-11_@612_2", "2026-12-10_@999", "obcy folder"):
        (base / name).mkdir(parents=True)
    (base / "zrodlo.filling").write_bytes(b"")

    assert history.folders(tmp_path) == [
        "2026-12-10_@999", "2026-12-11_@612", "2026-12-11_@612_2", "2026-12-11_@612_10",
    ]


# ---------------------------------------------------------------------- inne układy


def test_a_source_cannot_take_the_name_of_the_history_folder(tmp_path):
    src = tmp_path / HISTORY_DIR
    src.mkdir()
    (src / "a.txt").write_text("alfa", encoding="utf-8")
    dst = tmp_path / "kopia"

    _, result = run(make_config(src, dst))

    assert result.ok
    assert (dst / (HISTORY_DIR + "_2") / "a.txt").exists()
    assert engine.source_labels([str(src)]) == [HISTORY_DIR + "_2"]


def test_the_plan_counts_space_for_the_previous_forms(tree, tmp_path, monkeypatch):
    """W zwykłym lustrze nowa postać pliku zwalnia miejsce starej. Tu stara zostaje w historii."""
    monkeypatch.setattr(engine, "cluster_size", lambda _path: 4096)
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))
    (tree / "b.bin").write_bytes(os.urandom(8192))

    with_history = engine.plan_backup(make_config(tree, dst), Reporter())
    assert with_history.physical_bytes == 8192


def test_a_history_mirror_started_on_dated_versions_links_unchanged_files_into_place(tree, tmp_path):
    """Zmiana układu w szablonie bez osobnego przejścia: pliki bez zmian leżą w folderze
    wersji z datą. Trafiają do lustra dowiązaniem, a folder wersji zostaje nietknięty."""
    dst = tmp_path / "kopia"
    dated, _ = run(make_config(tree, dst, structure="dated", stamp_updates=False))
    (tree / "a.txt").write_text("alfa zmieniona", encoding="utf-8")

    plan, result = run(make_config(tree, dst))

    assert result.ok
    assert (dst / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "alfa zmieniona"
    assert (dst / "zrodlo" / "pod" / "c.txt").read_text(encoding="utf-8") == "gamma"
    assert (dst / dated.version / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "alfa"
    entries = Manifest.load(dst).entries
    assert {entry.stored for entry in entries.values()} == {"zrodlo/a.txt", "zrodlo/b.bin", "zrodlo/pod/c.txt"}

    (tree / "pod" / "c.txt").write_text("gamma zmieniona", encoding="utf-8")
    plan, result = run(make_config(tree, dst))
    assert result.ok
    assert (dst / HISTORY_DIR / plan.history_folder / "zrodlo" / "pod" / "c.txt").read_text(encoding="utf-8") == "gamma"
    assert (dst / dated.version / "zrodlo" / "pod" / "c.txt").read_text(encoding="utf-8") == "gamma"


# ------------------------------------------------------------------------ duże pliki


@pytest.fixture()
def small_chunks(monkeypatch):
    monkeypatch.setattr(chunks, "DELTA_MIN_SIZE", 1024 * 1024)
    monkeypatch.setattr(chunks, "MIN_CHUNK", 16 * 1024)
    monkeypatch.setattr(chunks, "AVG_CHUNK", 64 * 1024)
    monkeypatch.setattr(chunks, "MAX_CHUNK", 256 * 1024)
    monkeypatch.setattr(chunks, "WINDOW", 1024 * 1024)


@pytest.mark.skipif(not chunks.AVAILABLE, reason="brak skompilowanego FastCDC")
def test_fragments_of_a_previous_form_survive_the_cleanup(tmp_path, small_chunks):
    src = tmp_path / "Maszyny"
    src.mkdir()
    rng = random.Random(3)
    original = rng.randbytes(3 * 1024 * 1024)
    (src / "dysk.vhdx").write_bytes(original)
    dst = tmp_path / "kopia"
    run(make_config(src, dst))

    changed = bytearray(original)
    changed[1_500_000:1_600_000] = rng.randbytes(100_000)
    (src / "dysk.vhdx").write_bytes(bytes(changed))
    plan, result = run(make_config(src, dst))
    assert result.ok

    # trzeci przebieg też sprząta magazyn: lista przepisów folderu historii musi się zgadzać
    (src / "maly.txt").write_text("maly", encoding="utf-8")
    assert run(make_config(src, dst))[1].ok

    kept = dst / HISTORY_DIR / plan.history_folder / "Maszyny" / ("dysk.vhdx" + chunks.RECIPE_SUFFIX)
    store = chunks.ChunkStore(dst, None)
    chunks.restore_file(chunks.read_recipe(kept, None), store, tmp_path / "stary.vhdx")
    assert (tmp_path / "stary.vhdx").read_bytes() == original
    current = dst / "Maszyny" / ("dysk.vhdx" + chunks.RECIPE_SUFFIX)
    chunks.restore_file(chunks.read_recipe(current, None), store, tmp_path / "nowy.vhdx")
    assert (tmp_path / "nowy.vhdx").read_bytes() == bytes(changed)
    (record,) = [r for r in records(dst, plan.history_folder, "Maszyny") if r["op"] == "replaced"]
    assert record["chunked"] is True and record["sha256"] == hashlib.sha256(original).hexdigest()


@pytest.mark.skipif(not chunks.AVAILABLE, reason="brak skompilowanego FastCDC")
def test_fragments_are_freed_once_the_history_expires(tmp_path, small_chunks, monkeypatch):
    src = tmp_path / "Maszyny"
    src.mkdir()
    rng = random.Random(5)
    (src / "dysk.vhdx").write_bytes(rng.randbytes(2 * 1024 * 1024))
    dst = tmp_path / "kopia"
    run(make_config(src, dst, history_days=90))
    name = history.beat.stamp(time.time() - 100 * 86400)
    _old_folder(monkeypatch, name)
    (src / "dysk.vhdx").write_bytes(rng.randbytes(2 * 1024 * 1024))
    run(make_config(src, dst, history_days=90))
    monkeypatch.undo()
    store = dst / chunks.CHUNK_DIR
    count = lambda: sum(1 for p in store.rglob("*") if p.is_file() and p.parent.parent.parent == store)  # noqa: E731
    with_history = count()

    (src / "maly.txt").write_text("maly", encoding="utf-8")
    _, result = run(make_config(src, dst, history_days=90))

    assert result.ok
    assert not (dst / HISTORY_DIR / name).exists()
    assert count() < with_history, "fragmenty samej tylko starej postaci zostały zwolnione"
    current = dst / "Maszyny" / ("dysk.vhdx" + chunks.RECIPE_SUFFIX)
    chunks.restore_file(chunks.read_recipe(current, None), chunks.ChunkStore(dst, None), tmp_path / "nowy.vhdx")
    assert (tmp_path / "nowy.vhdx").read_bytes() == (src / "dysk.vhdx").read_bytes()


# ------------------------------------------------------- przywracanie i przeglądanie


def _three_runs(tree, dst, key=None, **kwargs):
    """Trzy przebiegi: pierwszy, potem zmiana i nowy plik, potem druga zmiana i skasowanie."""
    config = make_config(tree, dst, delete_removed=True, **kwargs)
    run(config, key)
    (tree / "a.txt").write_text("druga postac", encoding="utf-8")
    (tree / "d.txt").write_text("dodany", encoding="utf-8")
    second, _ = run(config, key)
    (tree / "a.txt").write_text("trzecia postac pliku", encoding="utf-8")
    (tree / "pod" / "c.txt").unlink()
    third, _ = run(config, key)
    return second.history_folder, third.history_folder


def _restore(dst, out, key=None, **kwargs):
    reporter = Reporter()
    plan = engine.plan_restore(dst, out, reporter=reporter, **kwargs)
    result = engine.run_restore(plan, key, reporter)
    assert result.ok, result.errors
    return {p.relative_to(out).as_posix(): p for p in out.rglob("*") if p.is_file()}


def test_restore_brings_back_the_state_from_before_a_chosen_run(tree, tmp_path):
    dst = tmp_path / "kopia"
    second, third = _three_runs(tree, dst)

    today = _restore(dst, tmp_path / "dzis")
    assert sorted(today) == ["zrodlo/a.txt", "zrodlo/b.bin", "zrodlo/d.txt"]
    assert today["zrodlo/a.txt"].read_text(encoding="utf-8") == "trzecia postac pliku"

    before_third = _restore(dst, tmp_path / "przed3", before=third)
    assert sorted(before_third) == ["zrodlo/a.txt", "zrodlo/b.bin", "zrodlo/d.txt", "zrodlo/pod/c.txt"]
    assert before_third["zrodlo/a.txt"].read_text(encoding="utf-8") == "druga postac"
    assert before_third["zrodlo/pod/c.txt"].read_text(encoding="utf-8") == "gamma"

    before_second = _restore(dst, tmp_path / "przed2", before=second)
    assert sorted(before_second) == ["zrodlo/a.txt", "zrodlo/b.bin", "zrodlo/pod/c.txt"]
    assert before_second["zrodlo/a.txt"].read_text(encoding="utf-8") == "alfa"
    assert before_second["zrodlo/b.bin"].read_bytes() == (tree / "b.bin").read_bytes()


def test_restore_of_a_past_state_from_an_encrypted_copy(tree, tmp_path, keyring):
    dst = tmp_path / "kopia"
    second, _third = _three_runs(tree, dst, keyring, encrypt=True)

    restored = _restore(dst, tmp_path / "przed2", keyring, before=second)

    assert sorted(restored) == ["zrodlo/a.txt", "zrodlo/b.bin", "zrodlo/pod/c.txt"]
    assert restored["zrodlo/a.txt"].read_text(encoding="utf-8") == "alfa"


def test_restore_refuses_a_history_folder_that_does_not_exist(tree, tmp_path):
    dst = tmp_path / "kopia"
    run(make_config(tree, dst))

    with pytest.raises(engine.EngineError):
        engine.plan_restore(dst, tmp_path / "out", before="2020-01-01_@000")


def test_restore_of_a_past_state_needs_the_table_of_contents(tree, tmp_path):
    """Bez spisu treści program zna tylko dzisiejsze lustro. Nie podaje go jako stanu sprzed kopii."""
    dst = tmp_path / "kopia"
    config = make_config(tree, dst)
    run(config)
    (tree / "a.txt").write_text("zmieniony", encoding="utf-8")
    second, _ = run(config)
    for path in dst.glob(".cleanvault-manifest*"):
        path.unlink()

    with pytest.raises(engine.EngineError):
        engine.plan_restore(dst, tmp_path / "out", before=second.history_folder)
    assert engine.plan_restore(dst, tmp_path / "out").items, "stan aktualny nadal da się przywrócić ze skanu"


def test_only_the_first_line_tells_which_sources_began_in_a_run(tree, tmp_path):
    dst = tmp_path / "kopia"
    config = make_config(tree, dst)
    first, _ = run(config)
    (tree / "a.txt").write_text("zmieniony", encoding="utf-8")
    second, _ = run(config)

    assert history.started_in(dst, first.history_folder) == {"zrodlo"}
    assert history.started_in(dst, second.history_folder) == set()
    assert history.started_in(dst, "2020-01-01_@000") == set()


def test_the_browser_shows_the_mirror_first_and_then_the_history(tree, tmp_path):
    from cleanvault import browse

    dst = tmp_path / "kopia"
    second, third = _three_runs(tree, dst)

    listed = browse.versions(dst)
    assert [v.name for v in listed][:3] == ["", f"{HISTORY_DIR}/{third}", f"{HISTORY_DIR}/{second}"]

    assert [item.name for item in browse.list_folder(dst, "")] == ["zrodlo"], "historia to nie źródło"
    top = browse.list_folder(dst, f"{HISTORY_DIR}/{third}")
    assert [item.name for item in top] == ["zrodlo"], "opis zmian nie jest plikiem kopii"
    inside = browse.list_folder(dst, f"{HISTORY_DIR}/{third}", "zrodlo")
    assert sorted(item.name for item in inside) == ["a.txt", "pod"]

    rows = browse.history(dst, "zrodlo/a.txt")
    assert [row.version.name for row in rows] == ["", f"{HISTORY_DIR}/{third}", f"{HISTORY_DIR}/{second}"]
    out = browse.extract(dst, rows[2].item, tmp_path / "a-najstarsza.txt", None)
    assert out.read_text(encoding="utf-8") == "alfa"
    out = browse.extract(dst, rows[1].item, tmp_path / "a-srodkowa.txt", None)
    assert out.read_text(encoding="utf-8") == "druga postac"
    assert browse.locate(dst, "zrodlo/pod/c.txt")[0].name == f"{HISTORY_DIR}/{third}", "skasowany plik jest w historii"


def test_an_ordinary_mirror_is_listed_as_before(tree, tmp_path):
    from cleanvault import browse

    dst = tmp_path / "kopia"
    run(make_config(tree, dst, structure="mirror"))

    assert [(v.name, v.label) for v in browse.versions(dst)] == [("", "kopia lustrzana")]


# ------------------------------------------------- przejście z wersji z datą


def _dated_runs(tree, dst, **kwargs):
    """Trzy wersje z datą: pierwsza, po zmianie a.txt, po drugiej zmianie a.txt."""
    config = make_config(tree, dst, structure="dated", stamp_updates=False, **kwargs)
    first, _ = run(config)
    (tree / "a.txt").write_text("druga postac", encoding="utf-8")
    second, _ = run(config)
    (tree / "a.txt").write_text("trzecia postac pliku", encoding="utf-8")
    third, _ = run(config)
    return first.version, second.version, third.version


def test_conversion_turns_the_newest_dated_version_into_the_mirror_without_copying(tree, tmp_path):
    dst = tmp_path / "kopia"
    first, second, third = _dated_runs(tree, dst)
    same_file = os.stat(dst / third / "zrodlo" / "b.bin").st_ino

    change = engine.convert_to_history(dst, [str(tree)])

    assert change.mirrored == ["zrodlo"] and change.deferred == []
    assert sorted(change.archived) == sorted([first, second])
    assert os.stat(dst / "zrodlo" / "b.bin").st_ino == same_file, "zmiana nazwy, nie kopiowanie"
    assert (dst / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "trzecia postac pliku"
    assert not (dst / third).exists() and not (dst / first).exists()
    assert (dst / HISTORY_DIR / first / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "alfa"
    assert (dst / HISTORY_DIR / second / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "druga postac"
    assert history.is_snapshot(dst, first) and history.is_snapshot(dst, second)
    manifest = Manifest.load(dst)
    assert {entry.stored for entry in manifest.entries.values()} == {"zrodlo/a.txt", "zrodlo/b.bin", "zrodlo/pod/c.txt"}
    assert manifest.versions == [] and set(manifest.runs) == {""}
    assert manifest.runs[""].structure == "history" and manifest.runs[""].complete


def test_a_live_run_after_conversion_does_not_write_into_a_former_dated_version(tree, tmp_path):
    """Dawna wersja z dzisiejszą datą leży w historii jako pełny obraz. Dogrywka „na bieżąco”
    zakłada własny folder zmian, zamiast dopisywać do obrazu."""
    dst = tmp_path / "kopia"
    first, second, _third = _dated_runs(tree, dst)
    engine.convert_to_history(dst, [str(tree)])
    assert history.is_snapshot(dst, first) and history.is_snapshot(dst, second)
    assert history.todays_folder(dst) == "", "pełny obraz dnia to nie folder zmian"

    (tree / "a.txt").write_text("czwarta postac pliku, po zmianie ukladu", encoding="utf-8")
    plan, result = run(make_config(tree, dst, history_daily=True, delete_removed=True))
    assert result.ok
    assert plan.history_folder not in (first, second)
    assert not history.is_snapshot(dst, plan.history_folder)
    assert not history.changes_path(dst, first, "zrodlo").exists()
    assert not history.changes_path(dst, second, "zrodlo").exists()
    previous = dst / HISTORY_DIR / plan.history_folder / "zrodlo" / "a.txt"
    assert previous.read_text(encoding="utf-8") == "trzecia postac pliku"
    # następna dogrywka tego dnia trafia już do tego folderu zmian
    assert history.todays_folder(dst) == plan.history_folder


def test_the_first_copy_after_conversion_writes_only_the_changes(tree, tmp_path):
    from cleanvault import browse

    dst = tmp_path / "kopia"
    first, second, _third = _dated_runs(tree, dst)
    engine.convert_to_history(dst, [str(tree)])
    (tree / "pod" / "c.txt").write_text("gamma zmieniona", encoding="utf-8")

    plan, result = run(make_config(tree, dst))

    assert result.ok
    assert [item.key for item in plan.to_copy] == ["zrodlo/pod/c.txt"]
    assert len(plan.unchanged) == 2
    assert (dst / HISTORY_DIR / plan.history_folder / "zrodlo" / "pod" / "c.txt").read_text(encoding="utf-8") == "gamma"
    assert ops(dst, plan.history_folder) == [("replaced", "zrodlo/pod/c.txt")], "źródło nie jest nowe"
    names = [version.name for version in browse.versions(dst)]
    assert names == ["", f"{HISTORY_DIR}/{plan.history_folder}", f"{HISTORY_DIR}/{second}", f"{HISTORY_DIR}/{first}"]
    files, absent = history.state_before(dst, plan.history_folder, ["zrodlo"])
    assert absent == set() and list(files) == ["zrodlo/pod/c.txt"]


def test_old_dated_versions_expire_from_history_like_any_other_history(tree, tmp_path, monkeypatch):
    dst = tmp_path / "kopia"
    old = history.beat.stamp(time.time() - 200 * 86400)
    monkeypatch.setattr(engine.beat, "stamp", lambda *_a: old)
    run(make_config(tree, dst, structure="dated", stamp_updates=False))
    monkeypatch.undo()
    (tree / "a.txt").write_text("druga postac", encoding="utf-8")
    run(make_config(tree, dst, structure="dated", stamp_updates=False))
    engine.convert_to_history(dst, [str(tree)])
    assert (dst / HISTORY_DIR / old / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "alfa"

    (tree / "a.txt").write_text("trzecia postac pliku", encoding="utf-8")
    _, result = run(make_config(tree, dst, history_days=90))

    assert result.ok
    assert not (dst / HISTORY_DIR / old).exists()
    assert (dst / "zrodlo" / "b.bin").read_bytes() == (tree / "b.bin").read_bytes(), "lustro nietknięte"


def test_a_sealed_version_stays_whole_and_its_files_are_linked_into_the_mirror(tree, tmp_path, monkeypatch):
    dst = tmp_path / "kopia"
    _first, _second, third = _dated_runs(tree, dst)
    monkeypatch.setattr(engine.proof, "read_seal", lambda folder: object() if Path(folder).name == third else None)

    change = engine.convert_to_history(dst, [str(tree)])
    monkeypatch.undo()

    assert change.mirrored == [] and change.deferred == ["zrodlo"]
    assert third in change.archived
    assert (dst / HISTORY_DIR / third / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "trzecia postac pliku"
    stored = {entry.stored for entry in Manifest.load(dst).entries.values()}
    assert stored == {f"{HISTORY_DIR}/{third}/zrodlo/{name}" for name in ("a.txt", "b.bin", "pod/c.txt")}

    plan, result = run(make_config(tree, dst, history_days=1))

    assert result.ok and plan.to_copy == []
    assert (dst / "zrodlo" / "a.txt").read_text(encoding="utf-8") == "trzecia postac pliku"
    assert (dst / HISTORY_DIR / third / "zrodlo" / "a.txt").exists(), "wersja z pieczęcią została cała"
    assert {entry.stored for entry in Manifest.load(dst).entries.values()} == {
        "zrodlo/a.txt", "zrodlo/b.bin", "zrodlo/pod/c.txt"}


def test_a_conversion_cut_short_is_finished_by_the_journal_and_a_second_try(tree, tmp_path, monkeypatch):
    dst = tmp_path / "kopia"
    _dated_runs(tree, dst)

    def lights_out(_self):
        raise KeyboardInterrupt

    monkeypatch.setattr(Manifest, "save", lights_out)
    with pytest.raises(KeyboardInterrupt):
        engine.convert_to_history(dst, [str(tree)])
    monkeypatch.undo()

    manifest = Manifest.load(dst)  # stary spis plus dziennik zamiarów
    assert {entry.stored for entry in manifest.entries.values()} == {"zrodlo/a.txt", "zrodlo/b.bin", "zrodlo/pod/c.txt"}
    assert all(Path(dst / entry.stored).exists() for entry in manifest.entries.values())

    change = engine.convert_to_history(dst, [str(tree)])
    assert change.deferred == []
    assert Manifest.load(dst).versions == []
    plan, result = run(make_config(tree, dst))
    assert result.ok and plan.to_copy == [] and len(plan.unchanged) == 3


def test_conversion_leaves_the_versions_of_another_job_alone(tree, tmp_path):
    dst = tmp_path / "kopia"
    other = tmp_path / "inne"
    other.mkdir()
    (other / "x.txt").write_text("iks", encoding="utf-8")
    foreign, _ = run(make_config(other, dst, structure="dated", stamp_updates=False))
    _dated_runs(tree, dst)

    engine.convert_to_history(dst, [str(tree)])

    assert (dst / foreign.version / "inne" / "x.txt").read_text(encoding="utf-8") == "iks"
    manifest = Manifest.load(dst)
    assert manifest.versions == [foreign.version]
    assert manifest.entries["inne/x.txt"].stored == f"{foreign.version}/inne/x.txt"


def test_a_source_that_lost_most_of_its_files_needs_a_human_before_the_mirror_follows(tmp_path):
    src = tmp_path / "zrodlo"
    src.mkdir()
    for index in range(engine.MASS_MIN_PREVIOUS + 20):
        (src / f"plik{index:04}.txt").write_text(f"tresc {index}", encoding="utf-8")
    dst = tmp_path / "kopia"
    run(make_config(src, dst, delete_removed=True, verify_after_write=False))
    for path in list(src.iterdir())[10:]:
        path.unlink()

    plan = engine.plan_backup(make_config(src, dst, delete_removed=True), Reporter())
    assert plan.suspicion
    with pytest.raises(engine.MassChangeDetected):
        engine.run_backup(plan, None, Reporter())

    plan = engine.plan_backup(make_config(src, dst, delete_removed=False), Reporter())
    assert not plan.suspicion, "bez usuwania z lustra nic nie znika z kopii"
