"""Przywracanie z płyty archiwalnej (okno „Płyty archiwalne” → „Przywróć z płyty…”).

Płyta w napędzie, zamontowany obraz albo folder z kopią płyty; płyta szyfrowana — z hasłem
płyty (jednym dla całego zestawu). Pliki wybiera się w drzewie; plik podzielony między płyty
zestawu składa się z części z kolejnych płyt — okno mówi, którą płytę włożyć, a rejestr
podpowiada jej etykietę i miejsce przechowywania. Do tego dowód pojedynczego pliku
i sprawdzenie plików podzielonych całego zestawu (bez zapisu na dysk).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QMessageBox,
    QTreeWidget,
    QTreeWidgetItem,
    QTreeWidgetItemIterator,
    QVBoxLayout,
    QWidget,
)

from ..disc import DiscError, layout, register, restore
from ..engine import OperationResult, human_size
from ..i18n import plural, tr
from ..paths import long_path
from .disc_dialog import ProgressBox, ask_password, choose_disc
from .widgets import FlowLayout, Hint, PathPicker, button, field_help, page_title
from .workers import EngineWorker

_KEY = Qt.ItemDataRole.UserRole


def where_on_disc(item: restore.DiscItem) -> str:
    if item.where == restore.TAR:
        return tr("w archiwum {name}").format(name=item.path.rsplit("/", 1)[-1])
    if item.where == restore.PARTS:
        return tr("części na płytach {discs}").format(discs=", ".join(str(disc) for disc in item.discs))
    return ""


class DiscRestoreDialog(QDialog):
    """Pliki z płyty (albo zestawu płyt) z powrotem na dysk."""

    def __init__(self, reg: register.Register, root: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.register = reg
        self._reader: restore.DiscReader | None = None
        self._password: str | None = None
        self._job: restore.DiscRestore | None = None
        self._set_check: restore.SetCheck | None = None
        self._worker: EngineWorker | None = None
        self._workers: list[EngineWorker] = []
        self._running = False
        self.setWindowTitle(tr("Przywróć z płyty"))
        self.setMinimumSize(880, 640)
        main = QVBoxLayout(self)
        main.setContentsMargins(24, 22, 24, 18)
        main.setSpacing(10)
        self.title = page_title(tr("Przywróć z płyty"), tr("Zaznacz pliki do przywrócenia i wskaż, dokąd je zapisać."),
                                manual="restore-from-disc")
        main.addWidget(self.title)
        self.info = field_help("")
        self.info.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        main.addWidget(self.info)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("Nazwa"), tr("Rozmiar"), tr("Na płycie")])
        self.tree.setUniformRowHeights(True)
        self.tree.setColumnWidth(0, 420)
        self.tree.currentItemChanged.connect(lambda *_args: self._update_buttons())
        main.addWidget(self.tree, 1)
        marks = QHBoxLayout()
        marks.addWidget(button(tr("Zaznacz wszystko"), tr("Zaznacza wszystkie pliki z płyty"),
                               lambda: self._mark_all(Qt.CheckState.Checked)))
        marks.addWidget(button(tr("Odznacz wszystko"), tr("Odznacza wszystkie pliki"),
                               lambda: self._mark_all(Qt.CheckState.Unchecked)))
        marks.addStretch(1)
        main.addLayout(marks)

        self.destination = PathPicker(tr("Wskaż katalog docelowy."), dialog_title=tr("Wybierz katalog docelowy"))
        main.addWidget(self.destination)
        options = QHBoxLayout()
        self.layout_combo = QComboBox()
        self.layout_combo.addItem(tr("Odtwórz pełną strukturę folderów"), "tree")
        self.layout_combo.addItem(tr("Wszystko do jednego folderu"), "flat")
        self.collision_combo = QComboBox()
        self.collision_combo.addItem(tr("Zachowaj oba — dopisz numer do nazwy"), "rename")
        self.collision_combo.addItem(tr("Pomiń istniejące pliki"), "skip")
        self.collision_combo.addItem(tr("Nadpisz istniejące pliki"), "overwrite")
        options.addWidget(self.layout_combo, 1)
        options.addWidget(self.collision_combo, 1)
        main.addLayout(options)

        self.hint = Hint("", icon="disc")
        self.hint.hide()
        main.addWidget(self.hint)
        self.progress = ProgressBox(tr("Zatrzymuje przywracanie — pliki zapisane do tej pory zostają"))
        main.addWidget(self.progress)

        actions = FlowLayout(spacing=10)
        self.restore_btn = button(tr("Przywróć zaznaczone"), tr("Zapisuje zaznaczone pliki w katalogu docelowym; "
                                                                "każdy plik sprawdzony sumą z płyty"),
                                  self._restore, object_name="Primary", icon="box-arrow-down")
        self.next_btn = button(tr("Wczytaj następną płytę…"), tr("Następna płyta zestawu z częściami plików"),
                               self._open_next, icon="disc")
        self.next_btn.hide()
        self.open_btn = button(tr("Inna płyta…"), tr("Otwiera inną płytę albo folder z kopią płyty"),
                               self._open_other, icon="folder2-open")
        self.proof_btn = button(tr("Zapisz dowód pliku…"), tr("Dowód zaznaczonego pliku (.sigelith-proof) z pieczęci "
                                                              "na płycie — do sprawdzenia bez programu"),
                                self._save_proof, icon="patch-check")
        self.set_btn = button(tr("Sprawdź zestaw…"), tr("Czyta części plików podzielonych z kolejnych płyt zestawu "
                                                        "i porównuje całość z pieczęcią — nic nie zapisuje"),
                              self._check_set, icon="shield-check")
        for widget in (self.restore_btn, self.next_btn, self.open_btn, self.proof_btn, self.set_btn):
            actions.addWidget(widget)
        bottom = QHBoxLayout()
        bottom.addLayout(actions, 1)
        bottom.addWidget(button(tr("Zamknij"), tr("Zamyka okno"), self.reject), 0, Qt.AlignmentFlag.AlignBottom)
        main.addLayout(bottom)
        self._update_buttons()
        self._open(root, self._show_reader)

    # ------------------------------------------------------------ płyta

    def _open(self, root: Path, then: Callable[[restore.DiscReader], None]) -> None:
        """Płyta otwarta w tle (lista plików z dowodów i archiwów); szyfrowana — z hasłem płyty."""
        try:
            info = layout.read_info(root)
        except (OSError, ValueError):
            QMessageBox.warning(self, tr("Przywróć z płyty"), tr(
                "To nie jest płyta archiwalna Sigelith Backup (brak opisu {name}).").format(name=layout.INFO_NAME))
            return
        password = None
        if isinstance(info.get("encryption"), dict):
            password = self._password or ask_password(self, tr("Hasło płyty"), tr(
                "Płyta jest zaszyfrowana — podaj hasło płyty."))
            if password is None:
                return

        def job(reporter):
            reader = restore.DiscReader(root, password)
            reader.items()  # dowody plików i archiwa tar czytane tu, nie w oknie
            return reader

        def opened(reader: restore.DiscReader) -> None:
            self._password = password
            then(reader)

        def failed(message: str) -> None:
            self._password = None  # złe hasło — przy następnej płycie pytamy jeszcze raz
            QMessageBox.warning(self, tr("Przywróć z płyty"), message)

        self._start(job, tr("Wczytywanie płyty…"), opened, failed)

    def _show_reader(self, reader: restore.DiscReader) -> None:
        job = self._job
        if job is not None and job.needed_discs():
            if not reader.set or str(reader.set["id"]) != job.set_id:
                QMessageBox.warning(self, tr("Przywróć z płyty"), tr(
                    "Ta płyta nie należy do zestawu {set} — włóż płytę z tego zestawu.").format(set=job.set_id))
                return
        elif job is not None:
            self._job = None  # poprzednie przywracanie skończone — nowa płyta, nowe ustawienia
        self._reader = reader
        self._fill_tree(reader)
        self._describe(reader)
        if self._job is not None:  # dokładamy części plików podzielonych z tej płyty
            self._run([])
        self._update_buttons()

    def _describe(self, reader: restore.DiscReader) -> None:
        items = reader.items()
        lines = [tr("Płyta {label}: {count} {files}.").format(
            label=reader.label, count=len(items), files=plural(len(items), "plik", "pliki", "plików"))]
        if reader.set:
            lines.append(tr("Płyta {disc} z {discs} zestawu {set}.").format(
                disc=reader.set.get("disc"), discs=reader.set.get("discs"), set=reader.set.get("id")))
        lines += reader.notes
        self.info.setText("\n".join(lines))

    def _fill_tree(self, reader: restore.DiscReader) -> None:
        self.tree.clear()
        folders: dict[str, QTreeWidgetItem] = {}

        def folder(path: str) -> QTreeWidgetItem | None:
            if not path:
                return None
            if path not in folders:
                parent_path, _slash, name = path.rpartition("/")
                parent = folder(parent_path)
                node = QTreeWidgetItem([name, "", ""])
                node.setFlags(node.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsAutoTristate)
                node.setCheckState(0, Qt.CheckState.Checked)
                if parent is None:
                    self.tree.addTopLevelItem(node)
                else:
                    parent.addChild(node)
                folders[path] = node
            return folders[path]

        for item in reader.items():
            parent_path, _slash, name = item.key.rpartition("/")
            parent = folder(parent_path)
            node = QTreeWidgetItem([name, human_size(item.size) if item.size is not None else "—", where_on_disc(item)])
            node.setData(0, _KEY, item.key)
            node.setFlags(node.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            node.setCheckState(0, Qt.CheckState.Checked)
            if parent is None:
                self.tree.addTopLevelItem(node)
            else:
                parent.addChild(node)
        if self.tree.topLevelItemCount() == 1:
            self.tree.topLevelItem(0).setExpanded(True)

    def _mark_all(self, state: Qt.CheckState) -> None:
        for index in range(self.tree.topLevelItemCount()):
            self.tree.topLevelItem(index).setCheckState(0, state)

    def checked_keys(self) -> list[str]:
        keys = []
        iterator = QTreeWidgetItemIterator(self.tree, QTreeWidgetItemIterator.IteratorFlag.Checked)
        while iterator.value():
            key = iterator.value().data(0, _KEY)
            if key:
                keys.append(str(key))
            iterator += 1
        return keys

    def _open_other(self) -> None:
        if self._busy():
            return
        root = choose_disc(self, tr("Przywróć z płyty"))
        if root is not None:
            self._open(root, self._show_reader)

    def _open_next(self) -> None:
        self._open_other()

    # ------------------------------------------------------- przywracanie

    def _restore(self) -> None:
        if self._busy() or self._reader is None:
            return
        keys = self.checked_keys()
        if not keys:
            QMessageBox.information(self, tr("Przywróć z płyty"), tr("Zaznacz pliki do przywrócenia."))
            return
        destination = self.destination.path()
        if not destination:
            QMessageBox.warning(self, tr("Przywróć z płyty"), tr("Wskaż katalog docelowy."))
            return
        collision = str(self.collision_combo.currentData())
        if collision == "overwrite" and QMessageBox.question(
                self, tr("Nadpisywanie plików"),
                tr("Wybrano nadpisywanie istniejących plików. Ich obecna zawartość zostanie bezpowrotnie "
                   "zastąpiona.\n\nCzy kontynuować?")) != QMessageBox.StandardButton.Yes:
            return
        try:
            Path(long_path(destination)).mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            QMessageBox.warning(self, tr("Przywróć z płyty"), str(exc))
            return
        if self._job is None or not self._job.needed_discs():
            self._job = restore.DiscRestore(destination, str(self.layout_combo.currentData()), collision)
        self._run(keys)

    def _run(self, keys: list[str]) -> None:
        reader, job = self._reader, self._job
        assert reader is not None and job is not None
        self._start(lambda reporter: job.run(reader, keys, reporter),
                    tr("Przywracanie z płyty {label}…").format(label=reader.label), self._restored)

    def _restored(self, result: OperationResult) -> None:
        job = self._job
        assert job is not None
        lines = [result.summary, *result.errors[:10], *result.notes]
        needed = job.needed_discs()
        if needed and not result.cancelled:
            lines.append(self._insert_text(needed[0]))
            self.hint.set_message(self._insert_text(needed[0]))
        self.hint.setVisible(bool(needed))
        self.next_btn.setVisible(bool(needed))
        text = "\n\n".join(line for line in lines if line)
        if result.ok and not needed:
            text += tr("\n\nLokalizacja:\n{path}").format(path=result.output_path)
        if result.ok:
            QMessageBox.information(self, tr("Przywróć z płyty"), text)
        else:
            QMessageBox.warning(self, tr("Przywróć z płyty"), text)
        self._update_buttons()

    def _insert_text(self, disc: int) -> str:
        assert self._reader is not None and self._reader.set
        set_id = str(self._reader.set["id"])
        return " ".join(part for part in (
            tr("Pliki podzielone czekają na płytę {disc} z {discs} zestawu {set}.").format(
                disc=disc, discs=self._reader.set.get("discs"), set=set_id),
            self._disc_hint(set_id, disc), tr("Włóż ją i kliknij „Wczytaj następną płytę…”.")) if part)

    def _disc_hint(self, set_id: str, disc: int) -> str:
        """Etykieta płyty zestawu i miejsce jej przechowywania z rejestru (pusto, gdy płyty tam nie ma)."""
        record = next((record for record in self.register.records
                       if record.set and str(record.set.get("id")) == set_id and record.set.get("disc") == disc), None)
        if record is None:
            return ""
        if record.location:
            return tr("To płyta {label}, leży: {location}.").format(label=record.label, location=record.location)
        return tr("To płyta {label}.").format(label=record.label)

    # ----------------------------------------------------- dowód pliku

    def _selected_key(self) -> str:
        item = self.tree.currentItem()
        return str(item.data(0, _KEY) or "") if item is not None else ""

    def _save_proof(self) -> None:
        key, reader = self._selected_key(), self._reader
        if not key or reader is None:
            return
        name = key.rsplit("/", 1)[-1] + ".sigelith-proof"
        target, _filter = QFileDialog.getSaveFileName(self, tr("Zapisz dowód pliku…"), str(Path.home() / name),
                                                      "Sigelith (*.sigelith-proof)")
        if not target:
            return
        try:
            saved = restore.save_file_proof(reader, key, target)
        except (DiscError, OSError) as exc:
            QMessageBox.warning(self, tr("Zapisz dowód pliku…"), str(exc))
            return
        QMessageBox.information(self, tr("Zapisz dowód pliku…"), tr("Dowód pliku zapisany: {path}").format(path=saved))

    # --------------------------------------------------- sprawdzenie zestawu

    def _check_set(self) -> None:
        if self._busy() or self._reader is None or not self._reader.set:
            return
        self._set_check = restore.SetCheck()
        self._feed(self._reader)

    def _feed(self, reader: restore.DiscReader) -> None:
        check = self._set_check
        if check is None:
            return
        self._start(lambda reporter: check.feed(reader, reporter),
                    tr("Sprawdzanie zestawu: płyta {label}…").format(label=reader.label), lambda _done: self._fed(),
                    lambda message: self._check_failed(message))

    def _fed(self) -> None:
        check = self._set_check
        assert check is not None
        disc = check.next_disc()
        if disc is not None:
            QMessageBox.information(self, tr("Sprawdź zestaw…"), " ".join(part for part in (
                tr("Sprawdzanie zestawu potrzebuje płyty {disc} z {discs}.").format(disc=disc, discs=check.discs),
                self._disc_hint(check.set_id, disc), tr("Włóż ją i wskaż w następnym oknie.")) if part))
            root = choose_disc(self, tr("Sprawdź zestaw…"))
            if root is None:
                self._set_check = None
                return
            self._open(root, self._feed)
            return
        self._set_check = None
        good = sorted(key for key, ok in check.results.items() if ok)
        bad = sorted(key for key, ok in check.results.items() if ok is False)
        unknown = sorted(key for key, ok in check.results.items() if ok is None)
        lines = [tr("Pliki podzielone zestawu zgodne z pieczęcią: {count}.").format(count=len(good))]
        if bad:
            lines.append(tr("Niezgodne albo nieczytelne: {files}").format(files=", ".join(bad)))
        if unknown:
            lines.append(tr("Bez sumy całości do porównania (płyta szyfrowana bez pieczęci): {files}").format(
                files=", ".join(unknown)))
        if bad:
            QMessageBox.warning(self, tr("Sprawdź zestaw…"), "\n\n".join(lines))
        else:
            QMessageBox.information(self, tr("Sprawdź zestaw…"), "\n\n".join(lines))

    def _check_failed(self, message: str) -> None:
        self._set_check = None
        QMessageBox.warning(self, tr("Sprawdź zestaw…"), message)

    # ------------------------------------------------------------ praca w tle

    def _busy(self) -> bool:
        return self._running

    def _start(self, job: Callable, stage: str, done: Callable, failed: Callable[[str], None] | None = None) -> None:
        """Krok w tle; następny rusza po zakończeniu wątku, wątki zostają do zamknięcia okna
        (jak w kreatorze nagrania — QThread usunięty w biegu kończy program)."""
        worker = EngineWorker(job, stage)
        self._workers.append(worker)
        self._worker = worker
        self._running = True
        self.progress.attach(worker, stage)
        outcome: dict[str, object] = {}
        worker.succeeded.connect(lambda result: outcome.__setitem__("result", result))
        worker.failed.connect(lambda message: outcome.__setitem__("error", message))
        worker.finished.connect(lambda: self._finished(outcome, done, failed))
        worker.start()
        self._update_buttons()

    def _finished(self, outcome: dict[str, object], done: Callable, failed: Callable[[str], None] | None) -> None:
        self._running = False
        self._update_buttons()
        if "error" in outcome:
            (failed or (lambda message: QMessageBox.warning(self, tr("Przywróć z płyty"), message)))(
                str(outcome["error"]))
        elif "result" in outcome:
            done(outcome["result"])

    def _update_buttons(self) -> None:
        idle = not self._running
        has_reader = self._reader is not None
        joining = self._job is not None and bool(self._job.needed_discs())
        self.restore_btn.setEnabled(idle and has_reader and not joining)
        self.next_btn.setEnabled(idle)
        self.open_btn.setEnabled(idle)
        self.proof_btn.setEnabled(idle and has_reader and bool(self._selected_key()))
        self.set_btn.setVisible(has_reader and bool(self._reader and self._reader.set))
        self.set_btn.setEnabled(idle)
        for widget in (self.destination, self.layout_combo, self.collision_combo):
            widget.setEnabled(idle and not joining)  # składanie plików podzielonych trwa w tym samym miejscu

    def done(self, result: int) -> None:
        job = self._job
        if job is not None and job.needed_discs() and not self._running:
            answer = QMessageBox.question(self, tr("Przywróć z płyty"), tr(
                "Pliki podzielone nie są złożone — brakuje płyty {disc}. Zamknięcie usunie ich części zapisane do tej "
                "pory. Zamknąć?").format(disc=job.needed_discs()[0]))
            if answer != QMessageBox.StandardButton.Yes:
                return
        for worker in self._workers:
            worker.cancel()
            worker.wait()
        if job is not None:
            job.discard()
        super().done(result)
