"""Zrzuty ekranu do podręcznika (docs/podrecznik) — po angielsku, do strony sigelith.org/backup/manual/.

Po jednym pliku PNG na każde miejsce „[Zrzut: …]” w podręczniku: ``<slug>-<n>.png``, gdzie
``slug`` to adres zadania, a ``n`` — kolejny zrzut w tym zadaniu. Strona robi z nich obrazy
WebP (beattime: ``apps/web/backup_manual/build.py --shots <folder>``).

Okna rysuje tak samo jak ``store_screenshots.py``: bez pokazywania na ekranie, na przykładowych
danych, ze ścieżkami podmienionymi na neutralne (D:, E:). Do tego:

* obraz w podwójnej rozdzielczości (``QT_SCALE_FACTOR=2``) — ostry na ekranach o dużej gęstości;
  strona podaje mu wymiary w pikselach logicznych, czyli o połowę mniejsze;
* program nie łączy się z siecią (zablokowane gniazda) — nic z przykładowych danych nie trafia
  do publicznego dziennika Sigelith, a okna znaczników czasu wypełniają się tekstami programu;
* przed każdym zrzutem przegląd tekstów okna: ścieżka danych roboczych, katalog domowy albo
  nazwa konta w obrazie przerywa pracę.

Dane robocze (przykładowe pliki i dwie wersje kopii — pierwsze przygotowanie trwa ok. półtorej
minuty) leżą w ``%TEMP%/sigelith-manual-screens`` i służą następnym uruchomieniom; ``--fresh``
przygotowuje je od nowa.

Użycie::

    .venv/Scripts/python.exe tools/manual_screenshots.py <folder na pliki PNG> [--fresh] [--scale 2]
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime
import hashlib
import os
import shutil
import socket
import sys
import tempfile
import time
from pathlib import Path, PureWindowsPath

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

LANGUAGE = "en"
#: okno niewiele szersze od najmniejszego (1060 px) — na stronie zrzut i tak jest pomniejszony
WINDOW = (1100, 740)
#: dysk E: z przykładu — zewnętrzny 2 TB (wolne, całość), a nie dysk tego komputera
E_DRIVE = (1_640_000_000_000, 2_000_000_000_000)
WORK = Path(tempfile.gettempdir()) / "sigelith-manual-screens"


def _offline(*_args, **_kwargs):
    raise OSError("zrzuty podręcznika działają bez sieci")


def _neutral_paths() -> dict[str, str]:
    import store_screenshots as base

    sample = base.SAMPLES[LANGUAGE]
    folders = [name for name, files in sample.items() if isinstance(files, list)]
    return {
        "sources": [str(PureWindowsPath("D:/", name)) for name in folders],
        "destination": str(PureWindowsPath(sample["destination"])),
        "restored": str(PureWindowsPath(sample["restored"])),
    }


def _prepare(fresh: bool) -> tuple[list[Path], Path, str]:
    """Przykładowe pliki i dwie wersje kopii — z poprzedniego uruchomienia, jeśli są."""
    import store_screenshots as base

    from cleanvault import browse

    base.WORK = WORK
    sample = base.SAMPLES[LANGUAGE]
    folders = [WORK / LANGUAGE / name for name, files in sample.items() if isinstance(files, list)]
    destination = WORK / LANGUAGE / "Backup"
    if not fresh and destination.is_dir() and len(browse.versions(destination)) >= 2:
        return folders, destination, sample["changed"]
    sources, destination, changed = base._sample_data(LANGUAGE)
    base._backups(sources, destination, changed)
    return sources, destination, changed


class Shots:
    """Zapis zrzutów z przeglądem tekstów okna przed każdym."""

    def __init__(self, app, folder: Path, forbidden: list[str]) -> None:
        self.app = app
        self.folder = folder
        self.forbidden = [text.lower() for text in forbidden if text]
        self.saved: list[Path] = []

    def settle(self, seconds: float = 0.5) -> None:
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.02)

    def wait(self, condition, what: str, seconds: float = 60.0) -> None:
        deadline = time.monotonic() + seconds
        while not condition():
            if time.monotonic() > deadline:
                raise SystemExit(f"Nie doczekałem się: {what}")
            self.app.processEvents()
            time.sleep(0.05)
        self.settle(0.3)

    def texts(self, widget) -> list[str]:
        """Teksty widoczne w oknie: etykiety, pola, przyciski, listy, drzewa, pasek stanu."""
        from PySide6.QtWidgets import (
            QAbstractButton,
            QComboBox,
            QLabel,
            QLineEdit,
            QListWidget,
            QPlainTextEdit,
            QStatusBar,
            QTextEdit,
            QTreeWidget,
            QTreeWidgetItemIterator,
            QWidget,
        )

        found: list[str] = []
        for item in [widget, *widget.findChildren(QWidget)]:
            if not item.isVisible():
                continue
            if isinstance(item, QLabel | QAbstractButton):
                found.append(item.text())
            elif isinstance(item, QLineEdit):
                if item.echoMode() == QLineEdit.EchoMode.Normal:
                    found.append(item.text())
            elif isinstance(item, QComboBox):
                found += [item.itemText(i) for i in range(item.count())]
            elif isinstance(item, QPlainTextEdit | QTextEdit):
                found.append(item.toPlainText())
            elif isinstance(item, QListWidget):
                found += [item.item(i).text() for i in range(item.count())]
            elif isinstance(item, QTreeWidget):
                iterator = QTreeWidgetItemIterator(item)
                while iterator.value() is not None:
                    node = iterator.value()
                    found += [node.text(column) for column in range(node.columnCount())]
                    iterator += 1
            elif isinstance(item, QStatusBar):
                found.append(item.currentMessage())
        return found

    def save(self, name: str, widget) -> Path:
        self.settle()
        leaks = [text for text in self.texts(widget) if any(bad in text.lower() for bad in self.forbidden)]
        if leaks:
            raise SystemExit(f"{name}: na zrzucie byłaby prawdziwa ścieżka: {leaks}")
        path = self.folder / f"{name}.png"
        if not widget.grab().save(str(path)):
            raise SystemExit(f"{name}: nie udało się zapisać {path}")
        self.saved.append(path)
        print(f"{path.name}  {widget.width()}×{widget.height()}")
        return path


def _mask_subtitles(dialog, text: str) -> None:
    """Podtytuł okna z folderem kopii albo rejestru — bez ścieżki danych roboczych."""
    from PySide6.QtWidgets import QLabel

    for label in dialog.findChildren(QLabel, "PageSubtitle"):
        label.setText(text)


def _dialog(widget, size: tuple[int, int] | None = None):
    from PySide6.QtCore import Qt

    widget.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    if size:
        widget.resize(*size)
    widget.show()
    return widget


def _fit_height(shots: Shots, dialog, area) -> None:
    """Okno tak wysokie, żeby zawartość ``area`` (QScrollArea) mieściła się bez przewijania."""
    for _ in range(10):
        shots.settle(0.3)
        extra = area.verticalScrollBar().maximum()
        if not extra:
            return
        dialog.resize(dialog.width(), dialog.height() + extra + 2)
    raise SystemExit("Okno nie mieści zawartości bez przewijania")


def _show_whole(shots: Shots, window, widget, margin: int = 20) -> None:
    """Okno tak wysokie, żeby ``widget`` (ramka formularza) był w przewijanej stronie widoczny w całości."""
    from PySide6.QtCore import QPoint
    from PySide6.QtWidgets import QScrollArea

    area = widget.parentWidget()
    while area is not None and not isinstance(area, QScrollArea):
        area = area.parentWidget()
    if area is None:
        raise SystemExit("Ramka nie leży w przewijanej stronie")
    view = area.viewport()
    for _ in range(10):
        shots.settle(0.3)
        extra = widget.mapTo(view, QPoint(0, widget.height())).y() + margin - view.height()
        if extra <= 0:
            return
        window.resize(window.width(), window.height() + extra)
    raise SystemExit("Okno nie mieści całej ramki")


def _digest(text: str) -> str:
    """Suma SHA-256 do szczegółów płyty — wygląda jak prawdziwa, a nie „9999…”."""
    return hashlib.sha256(text.encode()).hexdigest()


def _moments(now: datetime.datetime) -> list[datetime.datetime]:
    """Kopie planowe o 20:00 z ostatnich pięciu dni i dwie tygodniowe (retencja: kalendarz)."""
    evening = now.astimezone().replace(hour=20, minute=0, second=12, microsecond=0)
    if evening > now:
        evening -= datetime.timedelta(days=1)
    days = [0, 1, 2, 3, 4, 11, 18]
    return [evening - datetime.timedelta(days=day) for day in days]


def shoot(out: Path, fresh: bool) -> list[Path]:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication, QListWidgetItem, QMessageBox

    from cleanvault.ui import main_window as main_window_module

    main_window_module.Tray.available = staticmethod(lambda: False)

    import store_screenshots as base

    from cleanvault import beat, browse, capsule, engine, i18n, scheduler, sigelith
    from cleanvault.audit import VersionAudit
    from cleanvault.disc import burn, export, layout, media, register
    from cleanvault.disc.verify import DiscCheck
    from cleanvault.paths import CAPSULES_DIR
    from cleanvault.s3 import S3Target
    from cleanvault.snapshot import VersionState
    from cleanvault.state import StateStore, Template
    from cleanvault.ui import disc_burn, qtlang
    from cleanvault.ui import wizard as wizard_module
    from cleanvault.ui.capsule_dialog import CapsuleDialog
    from cleanvault.ui.cloud import OffsiteDialog, OffsiteRestoreDialog, ProofDialog
    from cleanvault.ui.disc_dialog import DiscsDialog
    from cleanvault.ui.disc_restore import DiscRestoreDialog
    from cleanvault.ui.main_window import MainWindow
    from cleanvault.ui.widgets import Card
    from cleanvault.ui.wizard import SetupWizard

    sigelith.find_data_dir = lambda: Path("D:/Sigelith")
    sigelith.load_stamps = lambda _folder: [None] * 18

    sources, destination, changed = _prepare(fresh)
    shown = _neutral_paths()
    home = Path.home()
    forbidden = [str(WORK), WORK.as_posix(), str(home), home.as_posix(), home.name, str(out), out.as_posix(),
                 "AppData", tempfile.gettempdir()]

    app = QApplication.instance() or QApplication([])
    qtlang.apply(LANGUAGE)
    i18n.set_language(LANGUAGE)
    tr = i18n.tr
    shots = Shots(app, out, forbidden)

    state = WORK / LANGUAGE / "state"  # stan od zera: StateStore odtworzyłby poprzedni z kopii .bak
    shutil.rmtree(state, ignore_errors=True)
    state.mkdir(parents=True)
    store = StateStore(state / "state.msgpack")
    store.set_setting("language", LANGUAGE)
    store.set_setting("wizard_done", True)
    store.set_setting("show_welcome", False)
    window = MainWindow(store)
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    window.resize(*WINDOW)
    window.show()
    shots.settle(1.0)

    # --- A. kreator przy pierwszym uruchomieniu (bez szablonów: „Ustawienia pierwszej kopii”)
    wizard = _dialog(SetupWizard(StateStore(state / "first-run.msgpack"), window), (880, 760))
    wizard._set_sources(shown["sources"])
    _fit_height(shots, wizard, wizard.steps.currentWidget())  # cały krok 1 z kartą Sigelith, bez przewijania
    shots.save("first-backup-1", wizard)
    wizard.resize(880, 660)  # podsumowanie jest krótkie
    real_inspect = wizard_module.engine.inspect_destination
    wizard_module.engine.inspect_destination = lambda path, **_kw: engine.DestinationInfo(
        path=Path(path), exists=True, filesystem="NTFS", cluster=4096, hardlinks_likely=True,
        free=E_DRIVE[0], total=E_DRIVE[1])
    try:
        wizard._set_destination(shown["destination"])
        wizard._show_step(wizard.steps.count() - 1)
        shots.save("first-backup-2", wizard)
    finally:
        wizard_module.engine.inspect_destination = real_inspect
    wizard.close()

    # okno tuż po starcie: strona „Kopia zapasowa”, nic jeszcze nie wybrano
    window._go_to(MainWindow.PAGE_BACKUP)
    shots.save("main-window-1", window)

    # --- B. szablon z harmonogramem i historią, jak w zrzutach do Sklepu
    template = Template(name=base.SAMPLES[LANGUAGE]["template"], sources=shown["sources"],
                        destination=shown["destination"], schedule=scheduler.DAILY, schedule_time="20:00",
                        gfs_daily=7, gfs_weekly=4, gfs_monthly=12, retention=0, encrypt=True)
    now = time.time()
    template.last_attempt = template.last_success = now - 86400
    template.created, template.last_run = now - 3 * 86400 - 3600, now - 86400
    scheduler.arm(template)
    store.put_template(template)
    for days, files in ((3, 1240), (2, 17), (1, 42)):
        store.add_history({"action": "backup", "ok": True, "files": files, "at": now - days * 86400})
    window._refresh_templates()

    window.source_list.set_paths([str(s) for s in sources])
    window.dest_picker.set_path(str(destination))
    window._go_to(MainWindow.PAGE_BACKUP)
    shots.settle(2.0)  # ocena nośnika po zmianie katalogu docelowego
    window._set_retention(0, 7, 4, 12)
    layout_card = window.structure_history.parentWidget()
    while layout_card is not None and not isinstance(layout_card, Card):
        layout_card = layout_card.parentWidget()
    _show_whole(shots, window, layout_card)  # widać też całą ramkę „Układ kopii” z trzema układami
    for index, text in enumerate(shown["sources"]):
        window.source_list.item(index).setText(text)
    base._mask(window.dest_picker, shown["destination"])
    # wolne miejsce dysku E: z przykładu (jak w kreatorze), a nie dysku tego komputera
    _space, rest = window.dest_info.text().split(" • ", 1)
    window.dest_info.setText(" • ".join([tr("Wolne miejsce: {free} z {total}").format(
        free=engine.human_size(E_DRIVE[0]), total=engine.human_size(E_DRIVE[1])), rest]))
    shots.save("manual-backup-1", window)
    window.resize(*WINDOW)
    shots.settle(1.0)

    window._go_to(MainWindow.PAGE_TEMPLATES)
    window.template_list.setCurrentRow(0)
    shots.save("scheduled-backups-1", window)

    # „Kopia do dokończenia”: okno pytania przechwycone zamiast exec()
    versions = browse.versions(destination)
    unfinished = VersionState(name=versions[-1].name, started=now - 86400, complete=False, labels=["Documents"],
                              planned_files=1852, planned_bytes=8_420_000_000, done_files=1215,
                              done_bytes=5_310_000_000)
    info = engine.DestinationInfo(path=Path(shown["destination"]), exists=True, filesystem="NTFS",
                                  hardlinks_likely=True)
    real_exec = QMessageBox.exec

    def capture(box) -> int:
        _dialog(box)
        box.adjustSize()
        shots.save("resume-backup-1", box)
        box.close()
        return 0

    QMessageBox.exec = capture
    try:
        window._ask_continuation(unfinished, info)
    finally:
        QMessageBox.exec = real_exec

    offsite = _dialog(OffsiteDialog(store, dataclasses.replace(template, offsite={}), window))
    form = offsite.form
    form.bucket.setText("family-backups")
    form.prefix.setText("home-computer")
    form.access_key.setText("0051a2b3c4d5e6f0000000003")
    form.secret.set_password("K0051a2b3c4d5e6f7a8b9c0d1e2f3a4")
    form.password.set_password("seven-lakes-under-one-moon")
    form.password_confirm.setText("seven-lakes-under-one-moon")
    offsite.status.setText(tr("Połączenie działa: zapis, odczyt i usuwanie się udały."))
    shots.settle(0.3)  # siła hasła pojawia się dopiero po jego wpisaniu — rozmiar po przeliczeniu układu
    offsite.resize(680, offsite.sizeHint().height())
    shots.save("offsite-backup-1", offsite)
    offsite.reject()

    # --- C. płyty: kreator nagrywania na przykładowej kopii i udawanej nagrywarce
    drive = burn.Drive(id="sample-burner", name="BD-RE USB", letters=["F:\\"], media=["bd-r", "bd-r-dl"])
    burn.drives = lambda: [drive]
    blank = media.by_key("bd-r")
    burn.inspect = lambda _drive: burn.DiscState(present=True, kind=0x12, name="BD-R", media="bd-r", blank=True,
                                                 free_sectors=blank.sectors, total_sectors=blank.sectors)
    shutil.rmtree(WORK / LANGUAGE / "discs-burn", ignore_errors=True)
    reg = register.Register(WORK / LANGUAGE / "discs-burn")
    burner = _dialog(disc_burn.BurnWizard(str(destination), reg, window, archives_root=WORK / LANGUAGE / "archives"),
                     (880, 660))
    shots.wait(lambda: burner.groups.count() > 0, "lista folderów wersji")
    shots.save("burn-backup-version-1", burner)
    burner._go(burner.DISC)
    burner._inspect()
    burner.mdisc.setChecked(True)
    burner._update_nav()
    shots.save("burn-backup-version-2", burner)

    # strona „Nagrywanie” po nagraniu i sprawdzeniu płyty szyfrowanej — komunikaty programu
    label = layout.label(datetime.date.today(), 1)
    burner._discs = [disc_burn._Disc(1, None, label=label)]
    burner._current = 0
    burner._encryption = object()  # _disc_done pyta tylko, czy płyta jest szyfrowana
    burner.iso_radio.setChecked(True)  # bez pytania o miejsce przechowywania (QInputDialog)
    burner._go(burner.RUN)
    burner.run_title.setText(tr("Płyta {disc} z {discs} — {label}").format(disc=1, discs=1, label=label))
    burner._log(tr("Płyta {label}: zawartość, obraz ISO i sprawdzenie obrazu…").format(label=label))
    iso = PureWindowsPath("D:/", disc_burn.WORK_DIR, f"{label}.iso")
    burner._log(tr("Obraz gotowy i sprawdzony: {path} ({size}).").format(path=iso, size=engine.human_size(21_780_000_000)))
    burner._log(tr("Nagrywanie płyty {label}…").format(label=label))
    burner._log(tr("Płyta {label} nagrana i wpisana do rejestru.").format(label=label))
    burner._log(DiscCheck(root=Path("F:/"), label=label, checked=2187, encrypted=True).describe())
    burner._disc_done(burner._discs[0])
    burner._update_nav()
    shots.save("burn-encrypted-disc-1", burner)
    burner._encryption = None
    burner.reject()

    newest = versions[0].name
    today = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    keys = [f"{name}/{rel}" for name, files in base.SAMPLES[LANGUAGE].items() if isinstance(files, list)
            for rel in files]
    shutil.rmtree(WORK / LANGUAGE / "discs-one", ignore_errors=True)
    one = register.Register(WORK / LANGUAGE / "discs-one")
    place = base.PLACES[LANGUAGE][0]
    whole = tr("Płyta {label} jest cała: wszystkie pliki zgodne z sumami ({count}).")
    one.add(register.DiscRecord(label, 1, today, "bd-r", 2187, 21_640_000_000, mdisc=True, location=place,
                                image_sha256=_digest(label), sums_sha256=_digest(label + "/sums"),
                                source={"kind": "version", "version": newest},
                                checks=[{"date": today[:10], "ok": True, "summary": whole.format(label=label, count=2193)}]),
            [(key, 250_000, "0" * 64) for key in keys])
    recorded = _dialog(DiscsDialog(str(destination), window, WORK / LANGUAGE / "discs-one"), (1100, 640))
    _mask_subtitles(recorded, str(PureWindowsPath(shown["destination"], "Sigelith Discs")))
    recorded.table.setCurrentItem(recorded.table.topLevelItem(0))
    shots.save("burn-backup-version-3", recorded)
    recorded.reject()

    archive_dialog = _dialog(disc_burn.NewArchiveDialog(window), (680, 460))
    for folder in (r"D:\Documents\Contracts", r"D:\Documents\Invoices", r"D:\Photos\Holiday 2026"):
        archive_dialog.paths.addItem(folder)
    archive_dialog.name.setText("Documents 2026")
    shots.save("burn-archive-1", archive_dialog)
    archive_dialog.reject()

    # --- D. odzyskiwanie
    browser = window.browser
    browser.open_backup(str(destination))
    window._go_to(MainWindow.PAGE_BROWSE)
    top = browser.tree.topLevelItem(0)
    browser.tree.expandItem(top)
    for i in range(top.childCount()):
        child = top.child(i)
        if child.childCount():
            browser.tree.expandItem(child)
        if child.text(0) == changed:
            browser.tree.setCurrentItem(child)
    browser._show_history()
    base._mask(browser.picker, shown["destination"])
    shots.save("browse-versions-1", window)

    window.restore_src.set_path(str(destination))
    window._go_to(MainWindow.PAGE_RESTORE)
    shots.settle(1.5)
    base._mask(window.restore_src, shown["destination"])
    base._mask(window.restore_dst, shown["restored"])
    text = window.restore_info.text()
    for real, neutral in zip(sources, shown["sources"], strict=True):
        text = text.replace(str(real), neutral)
    window.restore_info.setText(text)
    shots.save("restore-all-1", window)

    with_offsite = dataclasses.replace(template, offsite=S3Target(
        endpoint="https://s3.eu-central-003.backblazeb2.com", region="eu-central-003", bucket="family-backups",
        access_key="0051a2b3c4d5e6f0000000003", prefix="home-computer").to_dict(), offsite_enabled=True,
        offsite_keep=30)
    store.put_template(with_offsite)
    restore_offsite = _dialog(OffsiteRestoreDialog(store, window))
    stamps = [beat.stamp(moment.timestamp() + 600) for moment in reversed(_moments(datetime.datetime.now().astimezone()))]
    restore_offsite._show(stamps)
    base._mask(restore_offsite.destination, shown["restored"])
    shots.settle(0.3)
    restore_offsite.resize(700, restore_offsite.sizeHint().height() + 92)  # lista pokazuje cztery migawki
    shots.save("restore-offsite-1", restore_offsite)
    restore_offsite.reject()
    store.put_template(template)

    # --- E. płyta przygotowana naprawdę (folder z zawartością płyty) i rejestr z przykładu do Sklepu
    staged = WORK / LANGUAGE / "disc" / label
    shutil.rmtree(staged.parent, ignore_errors=True)
    staged.parent.mkdir(parents=True)
    plan = export.plan_version(destination, newest)
    export.stage(plan, staged, label, None, engine.Reporter(), redundancy=0)
    from_disc = _dialog(DiscRestoreDialog(reg, staged, window), (880, 640))
    shots.wait(lambda: from_disc.tree.topLevelItemCount() > 0, "lista plików płyty")
    from_disc.tree.expandAll()
    base._mask(from_disc.destination, shown["restored"])
    shots.save("restore-from-disc-1", from_disc)
    from_disc.reject()

    discs = _dialog(DiscsDialog(str(destination), window, base._sample_discs(LANGUAGE, now)), (1100, 640))
    _mask_subtitles(discs, str(PureWindowsPath(shown["destination"], "Sigelith Discs")))
    discs.table.setCurrentItem(discs.table.topLevelItem(1))
    shots.save("disc-register-1", discs)
    discs.reject()

    # --- F, G. znaczniki czasu: lista i szczegóły z tekstów programu (bez stempli w publicznym dzienniku)
    proofs = _dialog(ProofDialog(str(destination), window), (880, 560))
    _mask_subtitles(proofs, shown["destination"])
    moments = _moments(datetime.datetime.now().astimezone())
    week_now = datetime.datetime.now(datetime.UTC).isocalendar()
    rows = []
    for moment in moments:
        utc = moment.astimezone(datetime.UTC)
        name = beat.stamp(utc.timestamp())
        year, week, _day = utc.isocalendar()
        if (year, week) == (week_now.year, week_now.week):
            status = tr("oznakowana {when} — podpis po zamknięciu tygodnia").format(when=utc.strftime("%Y-%m-%d %H:%M"))
        else:
            status = tr("podpisana (tydzień {week}){bitcoin}").format(
                week=f"{year}-W{week:02d}", bitcoin=tr(", zakotwiczona w Bitcoinie"))
        rows.append((name, utc, status))
    chosen = next(index for index, row in enumerate(rows) if "W" in row[2] and "(" in row[2])
    proofs.list.blockSignals(True)
    proofs.list.clear()
    for name, _utc, status in rows:
        proofs.list.addItem(QListWidgetItem(f"{beat.describe(name)}  •  {status}"))
    proofs.list.setCurrentRow(chosen)
    proofs.list.blockSignals(False)
    name, utc, _status = rows[chosen]
    beat_text = beat.format_beat(beat.beats_from_unix(utc.timestamp()), 2)
    proofs.details.setText("\n".join([
        tr("Spis wersji zgodny ze znacznikiem: {answer}").format(answer=tr("tak")),
        tr("Oznakowana: {utc} (BeatTime {beat})").format(utc=utc.strftime("%Y-%m-%dT%H:%M:%SZ"), beat=beat_text),
        tr("Suma w drzewie tygodnia: {answer}").format(answer=tr("tak")),
        tr("Podpis Sigelith: {answer}").format(answer=tr("poprawny")),
        tr("Korzeń tygodnia zakotwiczony w łańcuchu Bitcoina."),
    ]))
    shots.save("timestamp-versions-1", proofs)
    audit = VersionAudit(version=name, sealed=True, seal_proven=True, checked=1852, listed=1852)
    proofs.details.setText(f"{beat.describe(name)}: {audit.describe()}")
    shots.save("content-audit-1", proofs)
    proofs.reject()

    # kapsuła zapieczętowana naprawdę — pieczętowanie nie wymaga sieci
    shutil.rmtree(destination / CAPSULES_DIR, ignore_errors=True)
    opens = datetime.datetime.now().astimezone().replace(hour=20, minute=0, second=0, microsecond=0)
    opens = opens.replace(year=opens.year + 10).astimezone(datetime.UTC)
    capsule_name = "Family documents"
    target = destination / CAPSULES_DIR / capsule.capsule_dir_name(capsule_name, opens)
    capsule.seal_files([sources[0] / "Contracts"], opens, target, capsule_name)
    capsules = _dialog(CapsuleDialog(str(destination), window), (820, 520))
    _mask_subtitles(capsules, str(PureWindowsPath(shown["destination"], CAPSULES_DIR)))
    capsules.list.setCurrentRow(0)
    shots.save("time-capsule-1", capsules)
    capsules.reject()

    window.browser.shutdown()
    window.close()
    return shots.saved


def main() -> int:
    sys.stdout.reconfigure(errors="replace")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path, help="folder na pliki PNG (powstaje od nowa)")
    parser.add_argument("--fresh", action="store_true", help="przygotuj przykładowe dane i kopie od nowa")
    parser.add_argument("--scale", type=float, default=2.0, help="gęstość obrazu (domyślnie 2)")
    args = parser.parse_args()
    # przed pierwszym importem Qt; 1 piksel logiczny = ``scale`` pikseli obrazu niezależnie od ekranu
    os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"
    os.environ["QT_SCALE_FACTOR"] = f"{args.scale:g}"
    socket.socket.connect = _offline
    socket.create_connection = _offline
    out = args.out.resolve()
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    saved = shoot(out, args.fresh)
    print(f"{len(saved)} zrzutów w {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
