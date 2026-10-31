"""Okno „Płyty archiwalne”: rejestr płyt, sprawdzenie płyty, miejsce przechowywania.

Rejestr leży tylko u użytkownika (disc/register.py): jakie płyty nagrano, co na nich jest,
gdzie leżą i kiedy były sprawdzane. Płytę sprawdza się co dwa lata — okno pokazuje, którym
minął termin, a wynik każdego sprawdzenia trafia do rejestru.
"""

from __future__ import annotations

import contextlib
import ctypes
import datetime
import os
import string
from collections.abc import Callable, Iterator
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QProgressBar,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import crypto
from ..crypto import ENCRYPTED_SUFFIX, PasswordKeyring
from ..disc import DiscError, encryption, layout, media, register, restore, verify
from ..engine import human_size
from ..i18n import mark, plural, tr
from ..paths import DISCS_DIR, DRIVE_OPTICAL, drive_kind
from .widgets import FlowLayout, Hint, button, field_help, page_title
from .workers import EngineWorker, ProgressTracker

#: Kolumny listy płyt (teksty tłumaczone przy budowie okna).
COLUMNS = (mark("Etykieta"), mark("Nagrana"), mark("Nośnik"), mark("Zawartość"), mark("Pieczęć"),
           mark("Miejsce"), mark("Następne sprawdzenie"))
_LOCATION, _NEXT_CHECK = 5, 6
#: Stan pieczęci zapisany przy nagraniu (disc/export.py) → opis w liście.
SEALS = {
    "complete": mark("pełna"),
    "signed": mark("czeka na Bitcoin"),
    "stamped": mark("czeka na podpis tygodnia"),
    "pending": mark("czeka na Sigelith"),
}
#: Bez systemowego okna „Włóż dysk do stacji” przy napędzie bez płyty.
_SEM_FAILCRITICALERRORS = 0x0001
_SEM_NOOPENFILEERRORBOX = 0x8000


class ProgressBox(QWidget):
    """Postęp operacji w oknie: etap, bieżący plik, przeczytane bajty i przerwanie."""

    def __init__(self, cancel_tip: str) -> None:
        super().__init__()
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(6)
        self.stage = QLabel("")
        self.stage.setObjectName("CardTitle")
        self.file = field_help("")
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        row = QHBoxLayout()
        self.stats = field_help("")
        self.cancel = button(tr("Przerwij"), cancel_tip, self._cancel, object_name="Danger")
        row.addWidget(self.stats, 1)
        row.addWidget(self.cancel)
        box.addWidget(self.stage)
        box.addWidget(self.file)
        box.addWidget(self.bar)
        box.addLayout(row)
        self._worker: EngineWorker | None = None
        self._tracker = ProgressTracker(0)
        self.hide()

    def attach(self, worker: EngineWorker, stage: str, total: int = 0, cancellable: bool = True) -> None:
        """``total`` — bajty całej operacji (np. obraz przy nagrywaniu); 0 — koniec nieznany,
        pasek bez procentów. ``cancellable`` False — operacji nie da się przerwać (zapis płyty)."""
        self._worker = worker
        self._tracker = ProgressTracker(total)
        self.bar.setRange(0, 100 if total else 0)
        self.bar.setValue(0)
        self.cancel.setEnabled(cancellable)
        self.stage.setText(stage)
        self.file.setText("")
        self.stats.setText("")
        worker.stage_changed.connect(self.stage.setText)
        worker.file_changed.connect(self._file)
        worker.bytes_advanced.connect(self._advance)
        worker.finished.connect(self.hide)
        self.show()

    def _cancel(self) -> None:
        if self._worker is not None:
            self._worker.cancel()

    def _file(self, name: str, index: int, total: int) -> None:
        self.file.setText(f"[{index}/{total}] {name}" if total else name)

    def _advance(self, delta: int) -> None:
        self._tracker.advance(delta)
        if self._tracker.total:
            self.bar.setValue(self._tracker.percent)
        self.stats.setText(self._tracker.describe())


@contextlib.contextmanager
def no_drive_prompts() -> Iterator[None]:
    if os.name != "nt":
        yield
        return
    old = ctypes.c_uint()
    ctypes.windll.kernel32.SetThreadErrorMode(_SEM_FAILCRITICALERRORS | _SEM_NOOPENFILEERRORBOX, ctypes.byref(old))
    try:
        yield
    finally:
        ctypes.windll.kernel32.SetThreadErrorMode(old.value, None)


def optical_discs() -> list[tuple[Path, str]]:
    """Płyty Sigelith Backup w napędach optycznych (także obrazy ISO zamontowane jak płyta):
    (katalog główny, etykieta)."""
    if os.name != "nt":
        return []
    used = ctypes.windll.kernel32.GetLogicalDrives()
    found = []
    with no_drive_prompts():
        for index, letter in enumerate(string.ascii_uppercase):
            root = Path(f"{letter}:\\")
            if not used & (1 << index) or drive_kind(root) != DRIVE_OPTICAL:
                continue
            try:
                found.append((root, str(layout.read_info(root).get("label") or "")))
            except (OSError, ValueError):
                continue  # pusty napęd albo płyta nie z programu
    return found


def choose_disc(parent: QWidget, title: str) -> Path | None:
    """Płyta w napędzie albo folder z kopią płyty (np. obraz rozpakowany na dysk)."""
    discs = {f"{root}  {label}": root for root, label in optical_discs()}
    other = tr("Inny folder (kopia płyty na dysku)…")
    if discs:
        picked, accepted = QInputDialog.getItem(parent, title, tr("Płyta:"), [*discs, other], 0, False)
        if not accepted:
            return None
        if picked != other:
            return discs[picked]
    folder = QFileDialog.getExistingDirectory(parent, title, str(Path.home()))
    return Path(folder) if folder else None


def ask_password(parent: QWidget, title: str, text: str) -> str | None:
    password, accepted = QInputDialog.getText(parent, title, text, QLineEdit.EchoMode.Password)
    return password if accepted and password else None


class DiscsDialog(QDialog):
    """Rejestr płyt archiwalnych z działaniami na nich."""

    def __init__(self, backup_root: str = "", parent: QWidget | None = None, folder: Path | None = None) -> None:
        super().__init__(parent)
        self.backup_root = backup_root
        self.register = register.Register(folder or register.default_folder())
        self._worker: EngineWorker | None = None
        self.setWindowTitle(tr("Płyty archiwalne"))
        self.setMinimumSize(900, 580)
        main = QVBoxLayout(self)
        main.setContentsMargins(24, 22, 24, 18)
        main.setSpacing(12)
        main.addWidget(page_title(tr("Płyty archiwalne"), str(self.register.folder), manual="disc-register"))
        main.addWidget(Hint(
            tr("Rejestr płyt leży tylko na tym komputerze i w katalogach kopii — do Sigelith nie trafia z niego "
               "nic. Płytę sprawdzaj co dwa lata: program przeczyta każdy plik, sprawdzi sumy i pieczęć, "
               "a wynik zapisze tutaj."), icon="disc"))
        self.due = Hint("", icon="exclamation-triangle")
        self.due.hide()
        main.addWidget(self.due)

        self.table = QTreeWidget()
        self.table.setHeaderLabels([tr(column) for column in COLUMNS])
        self.table.setRootIsDecorated(False)
        self.table.setUniformRowHeights(True)
        header = self.table.header()
        header.setStretchLastSection(False)
        for column in range(len(COLUMNS)):  # miejsce (tekst użytkownika) bierze resztę szerokości
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch if column == _LOCATION
                                        else QHeaderView.ResizeMode.ResizeToContents)
        self.table.setToolTip(tr("Płyty z rejestru — zaznacz płytę, żeby zobaczyć szczegóły"))
        self.table.currentItemChanged.connect(self._selected_changed)
        main.addWidget(self.table, 2)
        self.details = field_help("")
        self.details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        main.addWidget(self.details)

        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Szukaj pliku na płytach — część nazwy albo ścieżki"))
        self.search.setToolTip(tr("Pokazuje, na której płycie leży plik — według list plików w rejestrze"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._search)
        main.addWidget(self.search)
        self.found = QListWidget()
        self.found.hide()
        main.addWidget(self.found, 1)

        self.progress = ProgressBox(tr("Zatrzymuje sprawdzanie — płyta zostaje nietknięta"))
        main.addWidget(self.progress)

        actions = FlowLayout(spacing=10)
        self.burn_btn = button(
            tr("Nagraj płytę…"),
            tr("Kreator: wersja kopii albo archiwum → płyta albo zestaw płyt, sprawdzenie i wpis do rejestru"),
            self._burn, object_name="Primary", icon="disc")
        self.restore_btn = button(
            tr("Przywróć z płyty…"),
            tr("Pliki z płyty z powrotem na dysk — także pliki podzielone między płyty zestawu"),
            self._restore, icon="box-arrow-down")
        self.check_btn = button(
            tr("Sprawdź płytę…"),
            tr("Czyta każdy plik płyty i sprawdza sumy, pieczęć i dowody plików; wynik trafia do rejestru"),
            self._check, icon="shield-check")
        self.merge_btn = button(
            tr("Wczytaj rejestr…"),
            tr("Dołącza rejestr z płyty (folder „catalog”) albo z katalogu kopii — np. na nowym komputerze"),
            self._merge, icon="journal-text")
        self.location_btn = button(
            tr("Miejsce przechowywania…"), tr("Zapisuje, gdzie leży zaznaczona płyta"),
            self._location, icon="pencil-square")
        self.remove_btn = button(
            tr("Usuń z rejestru…"),
            tr("Gdy płyta zginęła albo zniszczała, albo gdy obrazu ISO nigdy nie nagrano — program przestanie "
               "o niej przypominać"),
            self._remove, object_name="Danger", icon="trash")
        for widget in (self.burn_btn, self.restore_btn, self.check_btn, self.merge_btn, self.location_btn,
                       self.remove_btn):
            actions.addWidget(widget)
        bottom = QHBoxLayout()
        bottom.addLayout(actions, 1)
        bottom.addWidget(button(tr("Zamknij"), tr("Zamyka okno"), self.reject), 0, Qt.AlignmentFlag.AlignBottom)
        main.addLayout(bottom)
        self._fill()

    # ---------------------------------------------------------------- lista

    def _fill(self) -> None:
        selected = self._label()
        self.table.clear()
        today = datetime.date.today()
        due = []
        for record in sorted(self.register.records, key=lambda r: r.number):
            item = QTreeWidgetItem([
                record.label, record.created[:10], _media_name(record), _contents(record), _seal(record),
                record.location or "—", record.next_check.isoformat()])
            item.setData(0, Qt.ItemDataRole.UserRole, record.label)
            item.setToolTip(_LOCATION, record.location)
            if record.next_check <= today:
                due.append(record.label)
                font = item.font(_NEXT_CHECK)
                font.setBold(True)
                item.setFont(_NEXT_CHECK, font)
            self.table.addTopLevelItem(item)
            if record.label == selected:
                self.table.setCurrentItem(item)
        if due:
            self.due.set_message(tr("Czas sprawdzić płyty (co dwa lata): {labels}.").format(labels=", ".join(due)))
        self.due.setVisible(bool(due))
        self._selected_changed()

    def _label(self) -> str:
        item = self.table.currentItem()
        return str(item.data(0, Qt.ItemDataRole.UserRole)) if item is not None else ""

    def _selected_changed(self, *_args: object) -> None:
        record = self.register.find(self._label())
        self.location_btn.setEnabled(record is not None)
        self.remove_btn.setEnabled(record is not None)
        if record is None:
            self.details.setText(tr("Zaznacz płytę, żeby zobaczyć szczegóły.") if self.register.records
                                 else tr("W rejestrze nie ma jeszcze płyt — pojawią się tu po nagraniu "
                                         "albo po wczytaniu rejestru z płyty."))
            return
        lines = [tr("Płyta {label} (nr {number}), nagrana {date} UTC.").format(
            label=record.label, number=record.number, date=record.created[:16].replace("T", " "))]
        if record.set:
            lines.append(tr("Płyta {disc} z {discs} zestawu {set}.").format(
                disc=record.set.get("disc"), discs=record.set.get("discs"), set=record.set.get("id")))
        if record.source.get("kind") == "archive":
            lines.append(tr("Źródło: archiwum „{name}”.").format(name=record.source.get("name", "")))
        elif record.source.get("version"):
            lines.append(tr("Źródło: wersja kopii {version}.").format(version=record.source.get("version")))
        if record.image_sha256:
            lines.append(tr("SHA-256 obrazu płyty: {sha}").format(sha=record.image_sha256))
        for check in record.checks[-3:]:
            lines.append(tr("Sprawdzenie {date}: {summary}").format(
                date=check.get("date", ""), summary=check.get("summary", "")))
        self.details.setText("\n".join(lines))

    def _search(self, text: str) -> None:
        self.found.clear()
        needle = text.strip()
        results = self.register.search(needle) if len(needle) >= 2 else []
        for label, path, part in results:
            suffix = "  " + tr("(część {part})").format(part=part) if part else ""
            self.found.addItem(f"{label}  —  {path}{suffix}")
        if len(needle) >= 2 and not results:
            self.found.addItem(tr("Na płytach z rejestru nie ma takiego pliku."))
        self.found.setVisible(len(needle) >= 2)

    # ------------------------------------------------------------ sprawdzenie

    def _busy(self) -> bool:
        return self._worker is not None and self._worker.isRunning()

    def _check(self) -> None:
        if self._busy():
            return
        title = tr("Sprawdź płytę")
        root = choose_disc(self, title)
        if root is None:
            return
        try:
            info = layout.read_info(root)
        except (OSError, ValueError):
            QMessageBox.warning(self, title, tr("To nie jest płyta archiwalna Sigelith Backup (brak opisu {name}).")
                                .format(name=layout.INFO_NAME))
            return
        label = str(info.get("label") or "")
        password = None
        if isinstance(info.get("encryption"), dict):
            password = ask_password(self, tr("Hasło płyty"), tr(
                "Płyta {label} jest zaszyfrowana. Bez hasła sprawdzę, czy pliki są nienaruszone, a z hasłem "
                "także, czy ich treść zgadza się z pieczęcią.").format(label=label))
        record = self.register.find(label)
        sums = record.sums_sha256 if record is not None else ""

        def job(reporter):
            return verify.verify_disc(root, reporter, sums_sha256=sums, password=password)

        self._start(job, tr("Sprawdzanie płyty {label}…").format(label=label),
                    lambda check: self._checked(check, password))

    def _checked(self, check: verify.DiscCheck, password: str | None) -> None:
        summary = check.describe()
        if check.cancelled:
            self.details.setText(summary)
            return
        title = tr("Sprawdź płytę")
        if self.register.find(check.label) is None:
            question = summary + "\n\n" + tr("Tej płyty nie ma w rejestrze. Dopisać ją na podstawie danych z płyty "
                                             "— razem z wcześniejszymi płytami z jej katalogu?")
            if QMessageBox.question(self, title, question) == QMessageBox.StandardButton.Yes:
                self._add_disc(check, password)
            return
        self.register.record_check(check.label, check.ok, summary)
        self._fill()
        if check.ok:
            QMessageBox.information(self, title, summary)
        else:
            QMessageBox.warning(self, title, summary)

    def _add_disc(self, check: verify.DiscCheck, password: str | None) -> None:
        """Płyta spoza rejestru: dopisana z jej opisu i listy plików, a z jej ``catalog/`` —
        płyty wcześniejsze (najnowsza płyta po utracie komputera i kopii)."""
        title = tr("Sprawdź płytę")
        if check.encrypted and password is None:
            password = ask_password(self, tr("Hasło płyty"), tr("Listę plików płyty szyfrowanej odczytam dopiero "
                                                                "z hasłem płyty."))
            if password is None:
                return
        catalog = check.root / layout.CATALOG_DIR
        try:
            reader = restore.DiscReader(check.root, password)
            if (catalog / (register.REGISTER_NAME + layout.AGE_SUFFIX)).is_file():
                register.merge_encrypted_catalog(self.register, catalog, reader.identity)
            elif (catalog / register.REGISTER_NAME).is_file():
                self.register.merge(catalog)
            if self.register.find(check.label) is None:
                self.register.add_from_disc(reader, check.sums_sha256)
        except (DiscError, OSError) as exc:
            QMessageBox.warning(self, title, str(exc))
            return
        self.register.record_check(check.label, check.ok, check.describe())
        self._fill()
        QMessageBox.information(self, title, tr("Płyta {label} jest już w rejestrze — razem z wynikiem "
                                                "sprawdzenia.").format(label=check.label))

    def _start(self, job: Callable, stage: str, done: Callable) -> None:
        self._worker = EngineWorker(job, stage)
        self.progress.attach(self._worker, stage)
        self._worker.succeeded.connect(done)
        self._worker.failed.connect(lambda message: QMessageBox.warning(self, tr("Płyty archiwalne"), message))
        self._worker.finished.connect(self._update_buttons)
        self._worker.start()
        self._update_buttons()

    def _update_buttons(self) -> None:
        idle = not self._busy()
        self.burn_btn.setEnabled(idle)
        self.restore_btn.setEnabled(idle)
        self.check_btn.setEnabled(idle)
        self.merge_btn.setEnabled(idle)

    # --------------------------------------------------------------- rejestr

    def _burn(self) -> None:
        if self._busy():
            return
        from .disc_burn import BurnWizard

        BurnWizard(self.backup_root, self.register, self).exec()
        self._fill()

    def _restore(self) -> None:
        if self._busy():
            return
        root = choose_disc(self, tr("Przywróć z płyty"))
        if root is None:
            return
        from .disc_restore import DiscRestoreDialog

        DiscRestoreDialog(self.register, root, self).exec()

    def _merge(self) -> None:
        title = tr("Wczytaj rejestr")
        folder = QFileDialog.getExistingDirectory(
            self, tr("Wskaż płytę, jej folder „catalog” albo katalog kopii"), self.backup_root or str(Path.home()))
        if not folder:
            return
        try:
            added = merge_from(self, self.register, Path(folder))
        except DiscError as exc:
            QMessageBox.warning(self, title, str(exc))
            return
        if added is None:
            return
        self._fill()
        QMessageBox.information(self, title, tr("Rejestr wczytany — nowych płyt: {count}.").format(count=added))

    def _location(self) -> None:
        record = self.register.find(self._label())
        if record is None:
            return
        text, accepted = QInputDialog.getText(
            self, tr("Miejsce przechowywania"),
            tr("Gdzie leży płyta {label}? Np. szafa w biurze, sejf u rodziców.").format(label=record.label),
            QLineEdit.EchoMode.Normal, record.location)
        if accepted:
            self.register.set_location(record.label, text)
            self._fill()

    def _remove(self) -> None:
        """Płyta znika z rejestru (strona 30 podręcznika); znacznik nie pozwala jej wrócić z kopii rejestru."""
        record = self.register.find(self._label())
        if record is None:
            return
        answer = QMessageBox.question(
            self, tr("Płyty archiwalne"),
            tr("Usunąć płytę {label} z rejestru? Program przestanie przypominać o tej płycie. Samej płyty, "
               "jeśli ją masz, nic to nie zmienia.").format(label=record.label),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No, QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            return
        self.register.remove(record.label)
        self._fill()
        self._search(self.search.text())  # wyniki wyszukiwania bez usuniętej płyty

    def done(self, result: int) -> None:
        if self._worker is not None and self._worker.isRunning():
            self._worker.cancel()
            self._worker.wait()
        super().done(result)


def catalog_folder(folder: Path) -> Path | None:
    """Rejestr do wczytania: ``catalog/`` płyty, ``Sigelith Discs`` katalogu kopii albo sam folder."""
    for candidate in (folder / layout.CATALOG_DIR, folder / DISCS_DIR, folder):
        if any((candidate / name).is_file()
               for name in (register.REGISTER_NAME, register.REGISTER_NAME + layout.AGE_SUFFIX)):
            return candidate
    return None


def merge_from(parent: QWidget, target: register.Register, folder: Path) -> int | None:
    """Dołącza rejestr z płyty albo katalogu kopii, pytając o hasło, gdy jest zaszyfrowany.
    Zwraca liczbę nowych płyt; ``None`` — użytkownik zrezygnował z podania hasła."""
    source = catalog_folder(folder)
    if source is None:
        raise DiscError(tr("Nie ma tu rejestru płyt — wskaż płytę, jej folder „catalog” albo katalog kopii."))
    if (source / (register.REGISTER_NAME + layout.AGE_SUFFIX)).is_file():
        # cały katalog płyty szyfrowanej jest zaszyfrowany kluczem płyty
        disc_root = source.parent if source.name == layout.CATALOG_DIR else source
        password = ask_password(parent, tr("Hasło płyty"), tr("Rejestr na tej płycie jest zaszyfrowany — "
                                                              "podaj hasło płyty."))
        if password is None:
            return None
        return register.merge_encrypted_catalog(target, source, encryption.open_key(disc_root, password))
    lists = sorted((source / register.FILES_DIR).glob(f"*.tsv{ENCRYPTED_SUFFIX}"))
    if not lists:
        return target.merge(source)
    # kopia szyfrowana: opis płyt jawny, listy plików zaszyfrowane hasłem kopii
    password = ask_password(parent, tr("Hasło do kopii"), tr("Listy plików płyt w tym katalogu kopii są "
                                                              "zaszyfrowane — podaj hasło kopii."))
    if password is None:
        return None
    keyring = PasswordKeyring(password)
    try:  # złe hasło: bez tego płyty doszłyby do rejestru z pustymi listami plików
        crypto.decrypt_bytes(lists[0].read_bytes(), keyring)
    except (OSError, crypto.CryptoError) as exc:
        raise DiscError(str(exc)) from exc
    return target.merge(source, keyring)


def _media_name(record: register.DiscRecord) -> str:
    try:
        name = media.by_key(record.media).name
    except KeyError:
        name = record.media or "—"  # płyta dopisana z niej samej: nośnik nieznany
    return f"{name} M-DISC" if record.mdisc else name


def _contents(record: register.DiscRecord) -> str:
    text = f"{record.files} {plural(record.files, 'plik', 'pliki', 'plików')} • {human_size(record.bytes)}"
    if record.set:
        text += " • " + tr("zestaw {disc}/{discs}").format(disc=record.set.get("disc"),
                                                          discs=record.set.get("discs"))
    return text


def _seal(record: register.DiscRecord) -> str:
    status = (record.seal or {}).get("status", "")
    return tr(SEALS[status]) if status in SEALS else "—"
