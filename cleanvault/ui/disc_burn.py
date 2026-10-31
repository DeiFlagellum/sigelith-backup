"""Kreator nagrania płyty archiwalnej (okno „Płyty archiwalne” → „Nagraj płytę…”).

Źródło (wersja kopii albo archiwum wybranych plików, z wyborem folderów) → płyta (nagrywarka
albo tylko obraz ISO, M-DISC, nadmiarowość PAR2, szyfrowanie) → plan zestawu → każda płyta po
kolei: zawartość, obraz, sprawdzenie obrazu, nagranie, sprawdzenie nagranej płyty, wpis do
rejestru, miejsce przechowywania i karta płyty szyfrowanej.

Zapis rusza tylko po wyraźnym potwierdzeniu przy każdej płycie: zapisu IMAPI2 nie da się
przerwać, a płyta jednokrotnego zapisu przerwana w połowie jest stracona.
"""

from __future__ import annotations

import contextlib
import dataclasses
import datetime
import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QRadioButton,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import browse, proof
from ..crypto import PasswordKeyring
from ..disc import (
    DiscError,
    archive,
    burn,
    encryption,
    export,
    hold,
    image,
    layout,
    media,
    par2,
    register,
    reminders,
    sets,
    verify,
)
from ..engine import human_size
from ..i18n import mark, plural, tr
from ..log import get_logger
from ..paths import long_path
from . import disc_card_pdf
from .disc_dialog import ProgressBox, no_drive_prompts
from .widgets import FlowLayout, Hint, PasswordField, PathPicker, button, checkbox, field_help, page_title
from .workers import EngineWorker

log = get_logger("ui.disc_burn")

#: Folder roboczy na zawartość i obrazy płyt (w folderze domowym — obraz ISO trzeba umieć znaleźć).
WORK_DIR = "Sigelith Disc Images"
#: strona podręcznika pod „?” na każdym kroku kreatora (odsyła dalej do archiwów, zestawów i szyfrowania)
MANUAL_PAGE = "burn-backup-version"
#: Stan pieczęci źródła → wyjaśnienie przy wyborze źródła („” — źródło bez pieczęci).
SEAL_TEXTS = {
    "": mark("Źródło bez pieczęci — płyta będzie miała tylko sumy kontrolne plików."),
    "complete": mark("Pieczęć pełna (podpis tygodnia i kotwica w Bitcoinie) — trafi na płytę w całości."),
    "signed": mark("Pieczęć czeka jeszcze na kotwicę w Bitcoinie (zwykle kilka godzin)."),
    "stamped": mark("Pieczęć czeka jeszcze na podpis tygodnia (po zamknięciu tygodnia w Sigelith)."),
    "pending": mark("Pieczęć czeka jeszcze na zapis w Sigelith."),
}


def group_of(key: str) -> str:
    """Grupa do wyboru w kreatorze: dwa pierwsze foldery ścieżki; plik wprost w folderze źródła — ten folder."""
    parts = key.split("/")
    return "/".join(parts[:2]) if len(parts) > 2 else parts[0]


def describe_state(state: burn.DiscState) -> str:
    if not state.present:
        return tr("W napędzie nie ma płyty.")
    if not state.ready:
        return tr("Płyta jeszcze się nie przygotowała — spróbuj za chwilę.")
    if not state.blank:
        return tr("{kind}: płyta nie jest pusta — archiwum nagrywamy tylko na czystą płytę.").format(kind=state.name)
    return tr("{kind}: czysta, wolne {size}.").format(kind=state.name, size=human_size(state.free_sectors * media.SECTOR))


def _names(items: list[str], limit: int = 5) -> str:
    return ", ".join(items[:limit]) + (f" (+{len(items) - limit})" if len(items) > limit else "")


def _free_space(folder: Path) -> int | None:
    for candidate in (folder, *folder.parents):
        if candidate.exists():
            try:
                return shutil.disk_usage(candidate).free
            except OSError:
                return None
    return None


@dataclass
class _Disc:
    """Płyta zestawu w pracy kreatora."""

    number: int                     # numer w zestawie (od 1)
    plan: export.DiscPlan
    label: str = ""
    serial: int = 0                 # globalny numer płyty (z etykiety)
    staged: export.StagedDisc | None = None
    iso: image.DiscImage | None = None
    checked: verify.DiscCheck | None = None
    registered: bool = False
    done: bool = False
    card: bool = False              # karta płyty szyfrowanej wydrukowana albo zapisana


class NewArchiveDialog(QDialog):
    """Pliki i foldery do nowego archiwum oraz jego nazwa."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Nowe archiwum"))
        self.setMinimumSize(640, 440)
        box = QVBoxLayout(self)
        box.setContentsMargins(24, 22, 24, 18)
        box.setSpacing(10)
        box.addWidget(page_title(tr("Nowe archiwum"), tr(
            "Program policzy sumy wybranych plików i oznakuje ich spis czasem Sigelith — do Sigelith trafia "
            "tylko suma kontrolna spisu."), manual="burn-archive"))
        self.paths = QListWidget()
        self.paths.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)
        box.addWidget(self.paths, 1)
        row = QHBoxLayout()
        row.addWidget(button(tr("Dodaj folder…"), tr("Dodaje folder z całą zawartością"), self._add_folder,
                             icon="folder-plus"))
        row.addWidget(button(tr("Dodaj pliki…"), tr("Dodaje wybrane pliki"), self._add_files, icon="file-earmark-text"))
        row.addWidget(button(tr("Usuń z listy"), tr("Usuwa zaznaczone pozycje z listy"), self._remove, icon="trash"))
        row.addStretch(1)
        box.addLayout(row)
        self.name = QLineEdit()
        self.name.setPlaceholderText(tr("Nazwa archiwum, np. Zdjęcia 2019–2025"))
        box.addWidget(self.name)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        bottom.addWidget(button(tr("Utwórz archiwum"), tr("Liczy sumy plików i znakuje spis czasem Sigelith"),
                                self._accept, object_name="Primary", icon="archive"))
        bottom.addWidget(button(tr("Anuluj"), tr("Zamyka okno bez tworzenia archiwum"), self.reject))
        box.addLayout(bottom)

    def _add(self, path: str) -> None:
        if path and path not in self.selection()[0]:
            self.paths.addItem(path)

    def _add_folder(self) -> None:
        self._add(QFileDialog.getExistingDirectory(self, tr("Dodaj folder…"), str(Path.home())))

    def _add_files(self) -> None:
        files, _filter = QFileDialog.getOpenFileNames(self, tr("Dodaj pliki…"), str(Path.home()))
        for path in files:
            self._add(path)

    def _remove(self) -> None:
        for item in self.paths.selectedItems():
            self.paths.takeItem(self.paths.row(item))

    def _accept(self) -> None:
        if not self.paths.count():
            QMessageBox.warning(self, tr("Nowe archiwum"), tr("Dodaj co najmniej jeden plik albo folder."))
            return
        self.accept()

    def selection(self) -> tuple[list[str], str]:
        return [self.paths.item(i).text() for i in range(self.paths.count())], self.name.text().strip()


class BurnWizard(QDialog):
    """Nagranie płyty albo zestawu płyt — od wyboru źródła do wpisu w rejestrze."""

    SOURCE, DISC, PLAN, RUN = range(4)

    def __init__(self, backup_root: str, reg: register.Register, parent: QWidget | None = None,
                 client: proof.BeatTimeClient | None = None, archives_root: Path | None = None) -> None:
        super().__init__(parent)
        self.backup_root = backup_root if backup_root and Path(backup_root).is_dir() else ""
        self.register = reg
        self._client = client
        self._archives_root = archives_root
        self._worker: EngineWorker | None = None
        self._workers: list[EngineWorker] = []
        self._running = False
        self._burning = False
        self._source: export.DiscPlan | None = None
        self._keyring: PasswordKeyring | None = None
        self._drives: list[burn.Drive] = []
        self._state: burn.DiscState | None = None
        self._set: sets.DiscSet | None = None
        self._space_ok = False
        self._discs: list[_Disc] = []
        self._current = 0
        self._encryption: encryption.DiscEncryption | None = None
        self._held = ""  # wersja wstrzymana przed zasadami przechowywania (disc/hold.py)
        self.setWindowTitle(tr("Nagraj płytę archiwalną"))
        self.setMinimumSize(880, 660)
        main = QVBoxLayout(self)
        main.setContentsMargins(24, 22, 24, 18)
        main.setSpacing(12)
        self.pages = QStackedWidget()
        for build in (self._source_page, self._disc_page, self._plan_page, self._run_page):
            self.pages.addWidget(build())
        main.addWidget(self.pages, 1)
        self.progress = ProgressBox(tr("Zatrzymuje bieżący krok (samego zapisu płyty przerwać się nie da)"))
        main.addWidget(self.progress)
        nav = QHBoxLayout()
        self.back_btn = button(tr("Wstecz"), tr("Poprzedni krok"), self._back)
        self.next_btn = button(tr("Dalej"), tr("Następny krok"), self._next, object_name="Primary")
        self.close_btn = button(tr("Zamknij"), tr("Zamyka okno"), self.reject)
        nav.addWidget(self.back_btn)
        nav.addStretch(1)
        nav.addWidget(self.next_btn)
        nav.addWidget(self.close_btn)
        main.addLayout(nav)
        self._go(self.SOURCE)
        self._load_source()

    # ---------------------------------------------------------- 1. źródło

    def _source_page(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)
        box.addWidget(page_title(tr("Co nagrać?"), tr("Krok 1 z 4 — źródło płyty"), manual=MANUAL_PAGE))
        self.version_radio = QRadioButton(tr("Wersja kopii"))
        self.archive_radio = QRadioButton(tr("Archiwum wybranych plików i folderów"))
        kinds = QButtonGroup(page)
        kinds.addButton(self.version_radio)
        kinds.addButton(self.archive_radio)
        self.version_combo = QComboBox()
        for version in browse.versions(self.backup_root) if self.backup_root else []:
            self.version_combo.addItem(version.label, version.name)
        self.archive_combo = QComboBox()
        self._fill_archives()
        self.new_archive_btn = button(
            tr("Nowe archiwum…"),
            tr("Spis, oświadczenie i znacznik czasu Sigelith dla wybranych plików — potem nagrasz je na płytę"),
            self._new_archive, icon="archive")
        for radio, widget, extra in ((self.version_radio, self.version_combo, None),
                                     (self.archive_radio, self.archive_combo, self.new_archive_btn)):
            row = QHBoxLayout()
            row.addWidget(radio)
            row.addWidget(widget, 1)
            if extra is not None:
                row.addWidget(extra)
            box.addLayout(row)
        if not self.backup_root:
            box.addWidget(field_help(tr("Wersje kopii pokażą się, gdy na stronie „Przywracanie” wskażesz folder kopii.")))
        self.version_radio.setEnabled(bool(self.version_combo.count()))
        (self.version_radio if self.version_combo.count() else self.archive_radio).setChecked(True)
        self.source_hint = Hint("", icon="info-circle")
        box.addWidget(self.source_hint)
        self.remind_btn = button(tr("Przypomnij, gdy pieczęć będzie pełna"),
                                 tr("Program przypomni o nagraniu, gdy pieczęć będzie pełna"), self._remind,
                                 icon="calendar-check")
        self.remind_btn.hide()
        box.addWidget(self.remind_btn, 0, Qt.AlignmentFlag.AlignLeft)
        self.password_help = field_help(tr("Kopia jest zaszyfrowana — podaj hasło użyte przy jej tworzeniu."))
        self.password = PasswordField(tr("Hasło do kopii"), show_strength=False)
        box.addWidget(self.password_help)
        box.addWidget(self.password)
        box.addWidget(field_help(tr("Foldery do nagrania — odznacz te, których nie chcesz na płycie:")))
        self.groups = QListWidget()
        self.groups.itemChanged.connect(lambda _item: self._update_nav())
        box.addWidget(self.groups, 1)
        # duża kopia to setki podfolderów — jeden folder na płytę bez odklikiwania każdego
        marks = QHBoxLayout()
        self.check_all_btn = button(tr("Zaznacz wszystko"), tr("Zaznacza wszystkie foldery"),
                                    lambda: self._mark_groups(Qt.CheckState.Checked))
        self.uncheck_all_btn = button(tr("Odznacz wszystko"), tr("Odznacza wszystkie foldery"),
                                      lambda: self._mark_groups(Qt.CheckState.Unchecked))
        marks.addWidget(self.check_all_btn)
        marks.addWidget(self.uncheck_all_btn)
        marks.addStretch(1)
        box.addLayout(marks)
        for radio in (self.version_radio, self.archive_radio):
            radio.toggled.connect(lambda checked: checked and self._load_source())
        self.version_combo.currentIndexChanged.connect(lambda _index: self._load_source())
        self.archive_combo.currentIndexChanged.connect(lambda _index: self._load_source())
        self._show_password(False)
        return page

    def _show_password(self, shown: bool) -> None:
        self.password_help.setVisible(shown)
        self.password.setVisible(shown)

    def _fill_archives(self, select: str = "") -> None:
        self.archive_combo.blockSignals(True)
        self.archive_combo.clear()
        for item in archive.load_all(self._archives_root):
            files = f"{item.files} {plural(item.files, 'plik', 'pliki', 'plików')}"
            self.archive_combo.addItem(f"{item.name} — {item.created[:10]} — {files} • {human_size(item.bytes)}", item)
            if item.id == select:
                self.archive_combo.setCurrentIndex(self.archive_combo.count() - 1)
        self.archive_combo.blockSignals(False)

    def _load_source(self) -> None:
        if self._busy():
            return
        self._source, self._keyring = None, None
        self.groups.clear()
        self.remind_btn.hide()
        self.password.clear()
        self._show_password(False)
        if self.version_radio.isChecked() and self.version_combo.count():
            root, name = self.backup_root, self.version_combo.currentData()
            client = self._client or proof.BeatTimeClient()

            def job(reporter):
                export.refresh_seal(root, name, client)
                return export.plan_version(root, name, cancel=lambda: reporter.cancelled), []
        elif self.archive_radio.isChecked() and self.archive_combo.count():
            chosen = self.archive_combo.currentData()

            def job(reporter):
                return archive.plan_archive(chosen, cancel=lambda: reporter.cancelled)
        else:
            self.source_hint.set_message(tr("Wybierz wersję kopii albo utwórz archiwum przyciskiem „Nowe archiwum…”."))
            self._update_nav()
            return
        self.source_hint.set_message(tr("Wczytywanie źródła…"))
        self._start(job, tr("Wczytywanie źródła…"), self._source_loaded, failed=self.source_hint.set_message)

    def _source_loaded(self, result: tuple[export.DiscPlan, list[str]]) -> None:
        plan, notes = result
        self._source = plan
        counts: dict[str, list[int]] = {}
        for item in plan.files:
            entry = counts.setdefault(group_of(item.key), [0, 0])
            entry[0] += 1
            entry[1] += item.size or 0
        self.groups.blockSignals(True)
        for group in sorted(counts):
            files, size = counts[group]
            name = group
            if any(other.startswith(group + "/") for other in counts):
                name += " " + tr("(tylko pliki wprost w tym folderze)")
            item = QListWidgetItem(f"{name}  —  {files} {plural(files, 'plik', 'pliki', 'plików')} • {human_size(size)}")
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            item.setData(Qt.ItemDataRole.UserRole, group)
            self.groups.addItem(item)
        self.groups.blockSignals(False)
        status = plan.seal.status if plan.seal.kind else ""
        lines = [tr(SEAL_TEXTS[status])] if status in SEAL_TEXTS else []
        incomplete = bool(plan.seal.kind) and not plan.seal.complete
        if incomplete:
            lines.append(tr("Możesz nagrać płytę teraz — README na płycie powie, gdzie znaleźć pełny dowód — albo "
                            "poczekać, aż pieczęć będzie pełna."))
        if plan.missing:
            lines.append(tr("W kopii brakuje plików ze spisu wersji: {files}").format(files=_names(plan.missing)))
        self.source_hint.set_message(" ".join(lines + notes))
        asked = not plan.from_archive and plan.version in reminders.pending(self.backup_root)
        self.remind_btn.setVisible(incomplete and not asked)
        self._show_password(plan.needs_password and not plan.from_archive)
        self._update_nav()

    def _mark_groups(self, state: Qt.CheckState) -> None:
        self.groups.blockSignals(True)
        for index in range(self.groups.count()):
            self.groups.item(index).setCheckState(state)
        self.groups.blockSignals(False)
        self._update_nav()

    def _chosen_groups(self) -> set[str]:
        return {str(item.data(Qt.ItemDataRole.UserRole)) for item in
                (self.groups.item(i) for i in range(self.groups.count()))
                if item.checkState() == Qt.CheckState.Checked}

    def _selected_plan(self) -> export.DiscPlan:
        """Plan źródła zawężony do zaznaczonych folderów (to samo, co ``select`` w planie wersji)."""
        plan = self._source
        assert plan is not None
        chosen = self._chosen_groups()
        files = [item for item in plan.files if group_of(item.key) in chosen]
        keys = [item.key for item in files]
        return dataclasses.replace(
            plan, files=files, missing=[key for key in plan.missing if group_of(key) in chosen],
            long_names=layout.too_long_names(keys), unsafe=[key for key in plan.unsafe if group_of(key) in chosen])

    def _remind(self) -> None:
        plan = self._source
        if plan is None:
            return
        if plan.from_archive:
            chosen = self.archive_combo.currentData()
            archive.set_remind(chosen, True)
            text = tr("Przypomnę, gdy pieczęć archiwum „{name}” będzie pełna — wtedy nagrasz je na płytę.").format(
                name=chosen.name)
        else:  # pieczęć wersji uzupełnia przebieg kopii — przypomnienie przychodzi po nim
            label = self.version_combo.currentText()
            try:
                reminders.remind_version(self.backup_root, plan.version, label)
            except OSError as exc:
                QMessageBox.warning(self, tr("Przypomnij, gdy pieczęć będzie pełna"), str(exc))
                return
            text = tr("Przypomnę po kopii, przy której pieczęć wersji {version} będzie już pełna — wtedy nagrasz ją "
                      "na płytę.").format(version=label)
        self.remind_btn.hide()
        self.source_hint.set_message(text)

    def _new_archive(self) -> None:
        if self._busy():
            return
        dialog = NewArchiveDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        paths, name = dialog.selection()
        client = self._client or proof.BeatTimeClient()
        root = self._archives_root
        self._start(lambda reporter: archive.create(paths, name, client, reporter, root=root),
                    tr("Tworzenie archiwum…"), self._archive_created)

    def _archive_created(self, created: archive.Archive) -> None:
        self._fill_archives(created.id)
        if self.archive_radio.isChecked():
            self._load_source()
        else:
            self.archive_radio.setChecked(True)  # wczyta źródło
        if created.notes:
            QMessageBox.information(self, tr("Nowe archiwum"), " ".join(created.notes))

    def _password_checked(self, plan: export.DiscPlan, keyring: PasswordKeyring) -> None:
        self._source, self._keyring = plan, keyring
        self._go(self.DISC)

    # ------------------------------------------------------------ 2. płyta

    def _disc_page(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)
        box.addWidget(page_title(tr("Na czym nagrać?"), tr("Krok 2 z 4 — płyta, dane naprawcze i szyfrowanie"),
                                 manual=MANUAL_PAGE))
        self.drive_radio = QRadioButton(tr("Nagraj w nagrywarce"))
        self.iso_radio = QRadioButton(tr("Tylko obraz ISO — nagram go później"))
        modes = QButtonGroup(page)
        modes.addButton(self.drive_radio)
        modes.addButton(self.iso_radio)
        self.drive_combo = QComboBox()
        self.inspect_btn = button(tr("Sprawdź płytę w napędzie"),
                                  tr("Odczytuje rodzaj płyty i wolne miejsce — nic nie zapisuje"), self._inspect,
                                  icon="search")
        row = QHBoxLayout()
        row.addWidget(self.drive_radio)
        row.addWidget(self.drive_combo, 1)
        row.addWidget(self.inspect_btn)
        box.addLayout(row)
        self.disc_state = field_help("")
        box.addWidget(self.disc_state)
        box.addWidget(self.iso_radio)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Rodzaj płyty:")))
        self.media_combo = QComboBox()
        self.media_combo.setToolTip(tr("Według niego program liczy miejsce, gdy w napędzie nie ma jeszcze płyty "
                                       "albo przygotowujesz tylko obraz"))
        for item in media.MEDIA:
            self.media_combo.addItem(item.name, item.key)
        self.media_combo.setCurrentIndex(self.media_combo.findData("bd-r"))
        row.addWidget(self.media_combo)
        self.mdisc = checkbox(tr("Płyta M-DISC"), tr("Zapisuje w rejestrze, że to płyta M-DISC — przeznaczona do "
                                                     "przechowywania przez dziesięciolecia"))
        row.addWidget(self.mdisc)
        row.addStretch(1)
        box.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Dane naprawcze PAR2:")))
        self.redundancy = QSpinBox()
        self.redundancy.setRange(10, 30)
        self.redundancy.setValue(par2.DEFAULT_REDUNDANCY)
        self.redundancy.setSuffix(" %")
        self.redundancy.setToolTip(tr("Ile danych płyty da się odtworzyć, gdy jej część stanie się nieczytelna"))
        row.addWidget(self.redundancy)
        row.addStretch(1)
        box.addLayout(row)

        self.encrypt = checkbox(tr("Szyfruj płytę hasłem płyty"),
                                tr("Pliki na płycie zaszyfrowane (age) — bez hasła nikt ich nie odczyta, także Ty"))
        box.addWidget(self.encrypt)
        self.use_generated = QRadioButton(tr("Hasło z generatora (zalecane)"))
        self.use_own = QRadioButton(tr("Własne hasło"))
        sources = QButtonGroup(page)
        sources.addButton(self.use_generated)
        sources.addButton(self.use_own)
        self.use_generated.setChecked(True)
        self.generated = QLineEdit(encryption.generate_password())
        self.generated.setReadOnly(True)
        self.generated.setToolTip(tr("Hasło płyty — kreski są jego częścią"))
        regenerate = button(tr("Nowe hasło"), tr("Losuje nowe hasło"),
                            lambda: self.generated.setText(encryption.generate_password()))
        row = QHBoxLayout()
        row.addWidget(self.use_generated)
        row.addWidget(self.generated, 1)
        row.addWidget(regenerate)
        box.addLayout(row)
        self.own_password = PasswordField(tr("Własne hasło płyty"), show_strength=False)
        row = QHBoxLayout()
        row.addWidget(self.use_own)
        row.addWidget(self.own_password, 1)
        box.addLayout(row)
        self.encryption_hint = Hint(tr("Zapisz hasło albo po nagraniu wydrukuj kartę płyty — bez hasła nikt nie "
                                       "odczyta płyty. Hasło nie trafia do rejestru."), icon="shield-lock")
        box.addWidget(self.encryption_hint)
        self._encryption_widgets = (self.use_generated, self.use_own, self.generated, regenerate, self.own_password,
                                    self.encryption_hint)
        self.encrypt.toggled.connect(self._encryption_toggled)
        self._encryption_toggled(False)
        box.addStretch(1)
        self.drive_combo.currentIndexChanged.connect(lambda _index: self._forget_state())
        return page

    def _encryption_toggled(self, on: bool) -> None:
        for widget in self._encryption_widgets:
            widget.setVisible(on)

    def _forget_state(self) -> None:
        self._state = None
        self.disc_state.setText("")

    def _refresh_drives(self) -> None:
        self.drive_combo.blockSignals(True)
        self.drive_combo.clear()
        try:
            self._drives = burn.drives()
        except Exception as exc:  # noqa: BLE001 - bez IMAPI2 zostaje przygotowanie obrazu
            log.warning("Nagrywarki niedostępne: %s", exc)
            self._drives = []
        for drive in self._drives:
            self.drive_combo.addItem(f"{drive.name} ({', '.join(drive.letters) or '—'})", drive.id)
        self.drive_combo.blockSignals(False)
        found = bool(self._drives)
        self.drive_radio.setEnabled(found)
        self.drive_combo.setEnabled(found)
        self.inspect_btn.setEnabled(found)
        if not found:
            self.iso_radio.setChecked(True)
            self.disc_state.setText(tr("Nie znaleziono nagrywarki — możesz przygotować obraz ISO i nagrać go później."))
        elif not self.iso_radio.isChecked():
            self.drive_radio.setChecked(True)

    def _drive(self) -> burn.Drive | None:
        wanted = self.drive_combo.currentData()
        return next((drive for drive in self._drives if drive.id == wanted), None)

    def _inspect(self) -> None:
        drive = self._drive()
        if drive is None:
            return
        try:
            state = burn.inspect(drive)
        except DiscError as exc:
            self._forget_state()
            self.disc_state.setText(str(exc))
            return
        self._state = state
        self.disc_state.setText(describe_state(state))
        if state.media:
            self.media_combo.setCurrentIndex(self.media_combo.findData(state.media))

    def _target(self) -> tuple[int, int, str]:
        """(bajty do planowania, sektory obrazu, klucz nośnika): z płyty w napędzie albo z tabeli nośników."""
        state = self._state
        if (self.drive_radio.isChecked() and state is not None and state.usable and state.blank and state.ready
                and state.free_sectors):
            usable = int(state.free_sectors * (1 - media.PLANNING_MARGIN)) * media.SECTOR
            return usable, state.free_sectors, state.media or str(self.media_combo.currentData())
        chosen = media.by_key(str(self.media_combo.currentData()))
        return chosen.usable, chosen.sectors, chosen.key

    def _disc_password(self) -> str:
        return self.generated.text() if self.use_generated.isChecked() else self.own_password.password()

    # -------------------------------------------------------------- 3. plan

    def _plan_page(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)
        box.addWidget(page_title(tr("Plan płyt"), tr("Krok 3 z 4 — ile płyt i gdzie powstaną obrazy"),
                                 manual=MANUAL_PAGE))
        box.addWidget(field_help(tr("Folder na zawartość i obrazy płyt:")))
        self.work = PathPicker(tr("Folder roboczy płyt"), dialog_title=tr("Folder roboczy płyt"))
        self.work.set_path(str(Path.home() / WORK_DIR))
        self.work.changed.connect(lambda _text: self._check_space())
        box.addWidget(self.work)
        # liczba zamiast „ok. dwie płyty” — czytane było jako „potrzebne dwie płyty” (instalacja próbna 3.1.0)
        self.space_text = field_help("")
        box.addWidget(self.space_text)
        self.keep_iso = checkbox(tr("Zachowaj obrazy ISO po nagraniu (np. na drugi egzemplarz płyty)"),
                                 tr("Bez tego obraz znika po nagraniu i sprawdzeniu płyty"))
        self.keep_iso.toggled.connect(lambda _on: self._check_space())
        box.addWidget(self.keep_iso)
        self.plan_text = field_help("")
        self.plan_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        box.addWidget(self.plan_text)
        self.index_hint = Hint("", icon="exclamation-triangle")
        self.index_hint.hide()
        box.addWidget(self.index_hint)
        self.space_hint = Hint("", icon="exclamation-triangle")
        self.space_hint.hide()
        box.addWidget(self.space_hint)
        box.addStretch(1)
        return page

    def _plan(self) -> None:
        self._set = None
        self.plan_text.setText("")
        self.index_hint.hide()
        self.keep_iso.setVisible(self.drive_radio.isChecked())
        plan = self._selected_plan()
        capacity, _sectors, _key = self._target()
        redundancy, encrypted, reg = self.redundancy.value(), self.encrypt.isChecked(), self.register
        self._start(lambda reporter: sets.plan_discs(plan, capacity, redundancy, reg, encrypted),
                    tr("Planowanie płyt…"), self._planned, failed=self.plan_text.setText)

    def _planned(self, planned: sets.DiscSet) -> None:
        self._set = planned
        _capacity, _sectors, key = self._target()
        selected, source = self._selected_plan(), self._source
        files = len(selected.files)
        size = sum(item.size or 0 for item in selected.files)
        # Pieczęć sprzed 3.0 nie ma dowodów pojedynczych plików — sprawdza ją tylko pełny spis
        # (export._write_seal), więc trafia na płytę także przy części wersji.
        if source is not None and source.seal.kind not in ("", "statement") and files < len(source.files):
            self.index_hint.set_message(tr(
                "Pieczęć tej wersji powstała przed wersją 3.0 programu. Żeby płytę dało się sprawdzić, trafi na nią "
                "pełny spis wersji — nazwy i sumy wszystkich jej plików ({count}), także tych, których na płycie "
                "nie ma.").format(count=len(source.files)))
            self.index_hint.show()
        lines = [tr("Płyt: {count} ({media}). Dane: {size}, {files}.").format(
            count=planned.count, media=media.by_key(key).name if key in {m.key for m in media.MEDIA} else key,
            size=human_size(size), files=f"{files} {plural(files, 'plik', 'pliki', 'plików')}")]
        if planned.split:
            lines.append(tr("Pliki większe niż płyta, podzielone na części: {files}.").format(files=_names(planned.split)))
        if planned.packed:
            lines.append(tr("Foldery z mnóstwem drobnych plików, spakowane do archiwów tar: {folders}.").format(
                folders=_names(planned.packed)))
        for number, estimate in enumerate(planned.estimates, 1):
            lines.append(tr("Płyta {number}: ok. {size}").format(number=number, size=human_size(estimate)))
        if planned.count > 1:
            lines.append(tr("Płyty zestawu nagrywasz po kolei — program poprosi o każdą następną. Zestaw trzeba "
                            "skończyć w tym oknie."))
        self.plan_text.setText("\n".join(lines))
        self._check_space()

    def _check_space(self) -> None:
        folder = Path(self.work.path()) if self.work.path() else None
        problems = []
        self.space_text.setText("")
        if folder is None:
            problems.append(tr("Wskaż folder na zawartość i obrazy płyt."))
        elif len(str(folder / layout.label(datetime.date.today(), 999))) > layout.MAX_ROOT:
            problems.append(tr("Ścieżka folderu jest za długa — wybierz folder bliżej katalogu głównego dysku."))
        elif self._set is not None:
            biggest = max(self._set.estimates)
            kept = sum(self._set.estimates) if self.iso_radio.isChecked() or self.keep_iso.isChecked() else biggest
            self.space_text.setText(tr("Potrzebne miejsce w tym folderze: ok. {size}.").format(
                size=human_size(kept + biggest)))
            free = _free_space(folder)
            if free is not None and free < kept + biggest:
                problems.append(tr("Za mało miejsca na dysku z folderem: potrzeba ok. {need}, wolne {free}.").format(
                    need=human_size(kept + biggest), free=human_size(free)))
        self._space_ok = not problems
        self.space_hint.set_message(" ".join(problems))
        self.space_hint.setVisible(bool(problems))
        self._update_nav()

    # ------------------------------------------------------------ 4. płyty

    def _run_page(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)
        box.addWidget(page_title(tr("Nagrywanie"), tr("Krok 4 z 4 — płyta po płycie"), manual=MANUAL_PAGE))
        self.run_title = QLabel("")
        self.run_title.setObjectName("CardTitle")
        box.addWidget(self.run_title)
        self.run_log = QListWidget()
        self.run_log.setWordWrap(True)
        box.addWidget(self.run_log, 1)
        self.run_hint = Hint("", icon="disc")
        box.addWidget(self.run_hint)
        actions = FlowLayout(spacing=10)
        self.burn_btn = button(tr("Nagraj płytę…"), tr("Sprawdza płytę w napędzie i po Twoim potwierdzeniu nagrywa "
                                                      "obraz"), self._burn, object_name="Primary", icon="disc")
        self.retry_btn = button(tr("Spróbuj ponownie"), tr("Powtarza krok, który się nie udał"), self._retry,
                                icon="arrow-counterclockwise")
        self.next_disc_btn = button(tr("Następna płyta"), tr("Przygotowuje kolejną płytę zestawu"), self._next_disc,
                                    object_name="Primary", icon="play-circle")
        self.print_btn = button(tr("Drukuj kartę płyty…"), tr("Karta z hasłem płyty — trzymaj ją osobno od płyty"),
                                self._print_card, icon="file-earmark-text")
        self.save_card_btn = button(tr("Zapisz kartę płyty (PDF)…"), tr("Plik z hasłem płyty — tajny jak samo hasło"),
                                    self._save_card)
        for widget in (self.burn_btn, self.retry_btn, self.next_disc_btn, self.print_btn, self.save_card_btn):
            widget.hide()
            actions.addWidget(widget)
        box.addLayout(actions)
        self._retry_step: Callable[[], None] | None = None
        return page

    def _log(self, text: str) -> None:
        self.run_log.addItem(text)
        self.run_log.scrollToBottom()

    def _disc(self) -> _Disc:
        return self._discs[self._current]

    def _show_actions(self, *shown: QWidget) -> None:
        for widget in (self.burn_btn, self.retry_btn, self.next_disc_btn, self.print_btn, self.save_card_btn):
            widget.setVisible(widget in shown)

    def _begin(self) -> None:
        folder = Path(self.work.path())
        try:
            Path(long_path(folder)).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(self, tr("Plan płyt"), str(exc))
            return
        assert self._set is not None and self._source is not None
        self._encryption = encryption.DiscEncryption(self._disc_password()) if self.encrypt.isChecked() else None
        self._discs = [_Disc(number, plan) for number, plan in enumerate(self._set.discs, 1)]
        self._current = 0
        if not self._source.from_archive and self._source.version and self.backup_root:
            self._held = self._source.version  # zasady przechowywania nie usuną wersji w trakcie
        self._go(self.RUN)
        self._prepare()

    def _paths(self, disc: _Disc) -> tuple[Path, Path]:
        folder = Path(self.work.path())
        return folder / disc.label, folder / f"{disc.label}.iso"

    def _prepare(self) -> None:
        disc = self._disc()
        if self._held:  # blokada wygasa sama po dobie — odnawiana przy każdej płycie zestawu
            hold.hold(self.backup_root, self._held)
        disc.serial = self.register.next_number()
        disc.label = layout.label(datetime.date.today(), disc.serial)
        self.run_title.setText(tr("Płyta {disc} z {discs} — {label}").format(
            disc=disc.number, discs=len(self._discs), label=disc.label))
        self._show_actions()
        self.run_hint.set_message(tr("Program przygotowuje zawartość płyty, obraz ISO i sprawdza obraz — płyta nie "
                                     "jest jeszcze potrzebna."))
        root, iso_path = self._paths(disc)
        set_id = self._discs[0].label if disc.number > 1 else ""
        keyring, sealed_with, reg = self._keyring, self._encryption, self.register
        redundancy = self.redundancy.value()
        _capacity, sectors, _key = self._target()
        password = sealed_with.password if sealed_with is not None else None
        client = self._client or proof.BeatTimeClient()

        def job(reporter):
            staged = export.stage(disc.plan, root, disc.label, keyring, reporter, redundancy=redundancy,
                                  catalog=reg, client=client, encryption=sealed_with, set_id=set_id)
            try:
                built = image.build_iso(staged.root, iso_path, disc.label, sectors, reporter)
                checked = burn.check_image(built, reporter, staged.sums_sha256, password)
            except BaseException:
                with contextlib.suppress(OSError):
                    os.remove(long_path(iso_path))
                raise
            finally:
                export.discard(staged.root)  # obraz ma już całą zawartość
            return staged, built, checked

        self._log(tr("Płyta {label}: zawartość, obraz ISO i sprawdzenie obrazu…").format(label=disc.label))
        self._start(job, tr("Przygotowanie płyty {label}…").format(label=disc.label), self._prepared,
                    failed=lambda message: self._step_failed(message, self._prepare))

    def _prepared(self, result: tuple[export.StagedDisc, image.DiscImage, verify.DiscCheck]) -> None:
        disc = self._disc()
        disc.staged, disc.iso, disc.checked = result
        for note in disc.staged.notes:
            self._log(note)
        if not disc.checked.ok:
            with contextlib.suppress(OSError):
                os.remove(long_path(disc.iso.path))
            self._step_failed(tr("Obraz płyty nie przeszedł sprawdzenia: {details}").format(
                details=disc.checked.describe()), self._prepare)
            return
        self._log(tr("Obraz gotowy i sprawdzony: {path} ({size}).").format(path=disc.iso.path,
                                                                           size=human_size(disc.iso.size)))
        if self.iso_radio.isChecked():
            self._register(disc)
            self._log(tr("Płyta {label} jest w rejestrze. Obraz nagrasz dowolnym programem do nagrywania płyt; potem "
                         "sprawdź płytę w oknie „Płyty archiwalne”.").format(label=disc.label))
            self._disc_done(disc)
            return
        drive = self._drive()
        self.run_hint.set_message(tr("Włóż czystą płytę do napędu {drive} i kliknij „Nagraj płytę…”.").format(
            drive=drive.name if drive else ""))
        self.burn_btn.setText("  " + tr("Nagraj płytę…"))
        self._show_actions(self.burn_btn)

    def _register(self, disc: _Disc) -> None:
        """Płyta (albo jej obraz) istnieje — etykieta zajęta, więc wpis do rejestru od razu."""
        assert disc.staged is not None and disc.iso is not None
        if disc.registered:
            return
        _capacity, _sectors, key = self._target()
        record = register.record_from_info(
            disc.staged.info, disc.serial, media=key, mdisc=self.mdisc.isChecked(), image_sha256=disc.iso.sha256,
            image_size=disc.iso.size, sums_sha256=disc.staged.sums_sha256)
        try:
            self.register.add(record, disc.staged.entries, disc.staged.parts)
        except (DiscError, OSError) as exc:
            log.error("Płyta %s: wpis do rejestru się nie udał: %s", disc.label, exc)
            self._log(tr("Wpis do rejestru się nie udał: {error}").format(error=exc))
            return
        disc.registered = True

    def _burn(self) -> None:
        disc, drive = self._disc(), self._drive()
        if self._busy() or drive is None or disc.iso is None or disc.checked is None:
            return
        try:
            found = burn.preflight(drive, disc.iso.sectors)
        except DiscError as exc:
            self._log(str(exc))
            self.run_hint.set_message(str(exc))
            return
        if not found.ok:
            message = " ".join(found.problems)
            self._log(message)
            self.run_hint.set_message(message)
            return
        text = tr("Nagrać płytę {label} ({size}) w napędzie {drive}?").format(
            label=disc.label, size=human_size(disc.iso.size), drive=drive.name)
        if found.warnings:
            text += "\n\n" + "\n".join(found.warnings)
        text += "\n\n" + tr("Zapisu nie da się przerwać ani cofnąć. Nie wyjmuj płyty i nie odłączaj nagrywarki, dopóki "
                            "program nie skończy.")
        answer = QMessageBox.question(self, tr("Nagrywanie płyty"), text,
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                      QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            self._log(tr("Nagrywanie anulowane — płyta nietknięta."))
            return
        iso, checked = disc.iso, disc.checked
        self._burning = True
        self._show_actions()
        self.run_hint.set_message(tr("Trwa zapis płyty — nie wyjmuj płyty i nie odłączaj nagrywarki."))
        self._log(tr("Nagrywanie płyty {label}…").format(label=disc.label))
        self._start(lambda reporter: burn.burn(drive, iso, checked, reporter),
                    tr("Nagrywanie płyty {label}…").format(label=disc.label), self._burned, failed=self._burn_failed,
                    total=iso.size, cancellable=False)

    def _burn_failed(self, message: str) -> None:
        self._burning = False
        self._log(message)
        self.run_hint.set_message(tr("Nagranie się nie udało. Włóż nową czystą płytę i spróbuj jeszcze raz — obraz "
                                     "jest gotowy."))
        self.burn_btn.setText("  " + tr("Nagraj na nowej płycie…"))
        self._show_actions(self.burn_btn)

    def _burned(self, _result: object) -> None:
        self._burning = False
        disc, drive = self._disc(), self._drive()
        self._register(disc)
        self._log(tr("Płyta {label} nagrana i wpisana do rejestru.").format(label=disc.label))
        if drive is not None and not drive.can_load:
            QMessageBox.information(self, tr("Nagrywanie płyty"), tr(
                "Napęd wysunął płytę. Wsuń ją z powrotem i kliknij OK — sprawdzę, czy nagranie jest całe."))
        self._verify_burned()

    def _verify_burned(self) -> None:
        disc, drive = self._disc(), self._drive()
        assert disc.staged is not None and drive is not None
        label, sums = disc.label, disc.staged.sums_sha256
        password = self._encryption.password if self._encryption is not None else None

        def job(reporter):
            burn.close_tray(drive)  # napęd z wysuwaną szufladą wsunie ją sam
            with no_drive_prompts():
                root = burn.wait_for_disc(drive, label, reporter)
            return verify.verify_disc(root, reporter, sums_sha256=sums, password=password)

        self.run_hint.set_message(tr("Sprawdzanie nagranej płyty: program czyta każdy plik."))
        self._start(job, tr("Sprawdzanie nagranej płyty {label}…").format(label=label), self._verified,
                    failed=lambda message: self._step_failed(message, self._verify_burned))

    def _verified(self, check: verify.DiscCheck) -> None:
        disc = self._disc()
        if check.cancelled:
            self._log(tr("Sprawdzanie przerwane — sprawdź płytę później w oknie „Płyty archiwalne”."))
            self._disc_done(disc)
            return
        self.register.record_check(disc.label, check.ok, check.describe())
        self._log(check.describe())
        if check.ok:
            self._disc_done(disc)
            return
        self.run_hint.set_message(tr("Nagrana płyta nie przeszła sprawdzenia. Zniszcz ją i nagraj obraz jeszcze raz "
                                     "na nowej płycie — z tą samą etykietą."))
        self.burn_btn.setText("  " + tr("Nagraj na nowej płycie…"))
        self._show_actions(self.burn_btn)

    def _step_failed(self, message: str, step: Callable[[], None]) -> None:
        self._log(message)
        self.run_hint.set_message(message)
        self._retry_step = step
        self._show_actions(self.retry_btn)

    def _retry(self) -> None:
        if self._retry_step is not None and not self._busy():
            self._retry_step()

    def _disc_done(self, disc: _Disc) -> None:
        disc.done = True
        if self.drive_radio.isChecked():
            text, accepted = QInputDialog.getText(
                self, tr("Miejsce przechowywania"),
                tr("Gdzie leży płyta {label}? Np. szafa w biurze, sejf u rodziców.").format(label=disc.label))
            if accepted and text.strip():
                self.register.set_location(disc.label, text)
            if not self.keep_iso.isChecked() and disc.iso is not None:
                with contextlib.suppress(OSError):
                    os.remove(long_path(disc.iso.path))
        shown: list[QWidget] = []
        if self._current + 1 < len(self._discs):
            self.next_disc_btn.setText("  " + tr("Przygotuj płytę {disc} z {discs}").format(
                disc=self._current + 2, discs=len(self._discs)))
            shown.append(self.next_disc_btn)
            message = tr("Płyta {label} gotowa.").format(label=disc.label)
        else:
            message = tr("Gotowe — płyt w rejestrze: {count}.").format(count=len(self._discs))
            self.close_btn.setText(tr("Zakończ"))
        if self._encryption is not None:
            shown += [self.print_btn, self.save_card_btn]
            message += " " + tr("Wydrukuj kartę płyty z hasłem i przechowuj ją osobno od płyty.")
        self.run_hint.set_message(message)
        self._show_actions(*shown)

    def _next_disc(self) -> None:
        if self._busy() or not self._card_ready():
            return
        self._current += 1
        self._prepare()

    def _card_ready(self) -> bool:
        """Płyta szyfrowana bez wydrukowanej albo zapisanej karty: ostatnie pytanie przed pójściem dalej."""
        disc = self._disc()
        if self._encryption is None or disc.card or not disc.done:
            return True
        answer = QMessageBox.question(
            self, tr("Karta płyty"),
            tr("Karta płyty {label} z hasłem nie została wydrukowana ani zapisana. Bez hasła nikt nie odczyta płyty. "
               "Przejść dalej mimo to?").format(label=disc.label),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        return answer == QMessageBox.StandardButton.Yes

    def _print_card(self) -> None:
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter

        disc = self._disc()
        assert disc.staged is not None and self._encryption is not None
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        if QPrintDialog(printer, self).exec() != QDialog.DialogCode.Accepted:
            return
        disc_card_pdf.card_document(disc.staged.info, self._encryption.password).print_(printer)
        disc.card = True
        self._log(tr("Karta płyty {label} wysłana do drukarki.").format(label=disc.label))

    def _save_card(self) -> None:
        disc = self._disc()
        assert disc.staged is not None and self._encryption is not None
        answer = QMessageBox.question(
            self, tr("Karta płyty"),
            tr("Plik PDF z kartą zawiera hasło płyty — jest tak samo tajny jak hasło. Nie zapisuj go w chmurze, "
               "w telefonie ani obok płyty. Zapisać mimo to?"),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        target, _filter = QFileDialog.getSaveFileName(self, tr("Karta płyty"),
                                                      str(Path.home() / f"{disc.label}.pdf"), "PDF (*.pdf)")
        if not target:
            return
        try:
            disc_card_pdf.write_card(disc.staged.info, self._encryption.password, Path(target))
        except OSError as exc:
            QMessageBox.warning(self, tr("Karta płyty"), str(exc))
            return
        disc.card = True
        self._log(tr("Karta płyty {label} zapisana: {path}").format(label=disc.label, path=target))

    # ------------------------------------------------------------- nawigacja

    def _go(self, page: int) -> None:
        self.pages.setCurrentIndex(page)
        if page == self.DISC and not self._drives:
            self._refresh_drives()
        self._update_nav()

    def _back(self) -> None:
        page = self.pages.currentIndex()
        if page in (self.DISC, self.PLAN) and not self._busy():
            self._go(page - 1)

    def _next(self) -> None:
        page = self.pages.currentIndex()
        if self._busy():
            return
        if page == self.SOURCE:
            self._next_from_source()
        elif page == self.DISC:
            self._next_from_disc()
        elif page == self.PLAN:
            self._begin()

    def _next_from_source(self) -> None:
        plan = self._source
        if plan is None or not self._chosen_groups():
            return
        if plan.needs_password and not plan.from_archive and self._keyring is None:
            password = self.password.password()
            if not password:
                QMessageBox.warning(self, tr("Hasło do kopii"),
                                    tr("Kopia jest zaszyfrowana — podaj hasło użyte przy jej tworzeniu."))
                return
            keyring = PasswordKeyring(password)
            root, name = self.backup_root, plan.version

            def job(reporter):
                export.check_password(plan, keyring)
                return export.plan_version(root, name, keyring=keyring, cancel=lambda: reporter.cancelled)

            self._start(job, tr("Sprawdzanie hasła kopii…"), lambda checked: self._password_checked(checked, keyring))
            return
        self._go(self.DISC)

    def _next_from_disc(self) -> None:
        if self.drive_radio.isChecked() and self._drive() is None:
            return
        if self.encrypt.isChecked():
            problem = encryption.password_problem(self._disc_password())
            if problem:
                QMessageBox.warning(self, tr("Hasło płyty"), problem)
                return
        self._go(self.PLAN)
        self._plan()

    def _update_nav(self) -> None:
        page = self.pages.currentIndex()
        busy = self._busy()
        self.back_btn.setVisible(page in (self.DISC, self.PLAN))
        self.next_btn.setVisible(page != self.RUN)
        self.back_btn.setEnabled(not busy)
        ready = {
            self.SOURCE: self._source is not None and bool(self._chosen_groups()),
            self.DISC: self.iso_radio.isChecked() or self._drive() is not None,
            self.PLAN: self._set is not None and self._space_ok,
        }.get(page, False)
        self.next_btn.setEnabled(ready and not busy)
        self.close_btn.setEnabled(not self._burning)
        # źródło nie zmienia się w trakcie wczytywania — lista folderów pokazałaby poprzednie
        self.version_radio.setEnabled(not busy and bool(self.version_combo.count()))
        for widget in (self.archive_radio, self.version_combo, self.archive_combo, self.groups, self.new_archive_btn,
                       self.check_all_btn, self.uncheck_all_btn):
            widget.setEnabled(not busy)

    # ------------------------------------------------------------ praca w tle

    def _busy(self) -> bool:
        return self._running

    def _start(self, job: Callable, stage: str, done: Callable, failed: Callable[[str], None] | None = None,
               total: int = 0, cancellable: bool = True) -> None:
        """Krok w tle. Następny krok rusza dopiero po zakończeniu wątku (``finished``), a wątki
        zostają w ``_workers`` do zamknięcia okna — QThread usunięty w biegu kończy cały program."""
        worker = EngineWorker(job, stage)
        self._workers.append(worker)
        self._worker = worker
        self._running = True
        self.progress.attach(worker, stage, total, cancellable)
        outcome: dict[str, object] = {}
        worker.succeeded.connect(lambda result: outcome.__setitem__("result", result))
        worker.failed.connect(lambda message: outcome.__setitem__("error", message))
        worker.finished.connect(lambda: self._finished(outcome, done, failed))
        worker.start()
        self._update_nav()

    def _finished(self, outcome: dict[str, object], done: Callable, failed: Callable[[str], None] | None) -> None:
        self._running = False
        self._update_nav()
        if "error" in outcome:
            (failed or (lambda message: QMessageBox.warning(self, tr("Nagraj płytę archiwalną"), message)))(
                str(outcome["error"]))
        elif "result" in outcome:
            done(outcome["result"])

    def done(self, result: int) -> None:
        if self._burning:
            QMessageBox.warning(self, tr("Nagrywanie płyty"), tr("Trwa zapis płyty — okno zamkniesz po jego "
                                                                 "zakończeniu."))
            return
        unfinished = [disc for disc in self._discs if not disc.done]
        if self._discs and unfinished and not self._busy():
            finished = len(self._discs) - len(unfinished)
            if len(self._discs) > 1 and finished:
                text = tr("Zestaw nie jest skończony — gotowe płyty: {done} z {count}. Brakujących płyt nie da się "
                          "później dograć do tego zestawu. Zamknąć?").format(done=finished, count=len(self._discs))
                answer = QMessageBox.question(self, tr("Nagraj płytę archiwalną"), text,
                                              QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                              QMessageBox.StandardButton.No)
                if answer != QMessageBox.StandardButton.Yes:
                    return
        if self._discs and not self._card_ready():
            return
        for worker in self._workers:
            worker.cancel()
            worker.wait()
        for disc in unfinished:  # obraz płyty, której nie nagrano: etykieta nie trafiła do rejestru
            if disc.iso is not None and not disc.registered:
                with contextlib.suppress(OSError):
                    os.remove(long_path(disc.iso.path))
        if self._held:
            hold.release(self.backup_root, self._held)
            self._held = ""
        super().done(result)
