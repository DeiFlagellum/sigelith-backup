"""Praca w tle: kopie planowe bez okien dialogowych, zasobnik, jedna instancja, autostart.

Najważniejsza zasada tego pliku: kopia uruchomiona przez harmonogram **nie może
otworzyć żadnego okna dialogowego** — nikt nie siedzi przy komputerze, a modalne
okno zatrzymałoby kopię do rana. Testy podmieniają wszystkie okna dialogowe na
pułapki, które od razu kończą test niepowodzeniem.
"""

from __future__ import annotations

import gc
import logging
import os
import subprocess
import sys
import time
import uuid
import weakref
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from cleanvault import autostart, crypto, scheduler
from cleanvault.i18n import tr
from cleanvault.state import StateStore, Template
from cleanvault.ui.background import SchedulerService, SingleInstance
from cleanvault.ui.main_window import MainWindow


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def window(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr("cleanvault.state.state_file", lambda: tmp_path / "state.msgpack")
    win = MainWindow(StateStore(tmp_path / "state.msgpack"))
    yield win
    win._quitting = True
    win.close()


@pytest.fixture()
def no_dialogs(monkeypatch):
    def trap(*_args, **_kwargs):
        pytest.fail("kopia planowa otworzyła okno dialogowe")

    for name in ("information", "warning", "critical", "question"):
        monkeypatch.setattr(QMessageBox, name, trap)
    monkeypatch.setattr(QMessageBox, "exec", trap)
    monkeypatch.setattr(QInputDialog, "getText", trap)


class FakeTray:
    def __init__(self):
        self.messages: list[tuple[str, str, bool]] = []
        self.hidden = False

    def notify(self, title, text, warning=False):
        self.messages.append((title, text, warning))

    def hide(self):
        self.hidden = True

    def rebuild_menu(self):
        pass

    def set_templates(self, _templates):
        pass

    def set_paused(self, _paused):
        pass


def _wait_for_worker(qapp, window, timeout=60.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        qapp.processEvents()
        # obejmuje też krok łańcucha (inspekcja → kopia) czekający na QTimer.singleShot(0)
        if not window._operation_in_progress():
            return
        time.sleep(0.02)
    pytest.fail("operacja nie zakończyła się w czasie")


def _scheduled_template(tmp_path, **kwargs) -> Template:
    source = tmp_path / "Dokumenty"
    source.mkdir(exist_ok=True)
    (source / "raport.txt").write_text("treść raportu", encoding="utf-8")
    return Template(
        name="Codzienna",
        sources=[str(source)],
        destination=str(tmp_path / "kopia"),
        schedule=scheduler.DAILY,
        schedule_time="20:00",
        catchup_passes=0,
        **kwargs,
    )


def test_scheduled_backup_runs_without_any_dialog(qapp, window, tmp_path, no_dialogs):
    tray = FakeTray()
    window.tray = tray
    template = _scheduled_template(tmp_path)
    window.store.put_template(template)

    window._run_scheduled(template.id, "daily")
    _wait_for_worker(qapp, window)

    saved = window.store.get_template(template.id)
    assert saved.last_attempt > 0
    assert saved.last_success > 0, saved.last_result
    assert (tmp_path / "kopia").is_dir()
    history = window.store.history(5)
    assert history[0]["scheduled"] is True and history[0]["ok"] is True
    assert tray.messages and not tray.messages[-1][2], "po udanej kopii — zwykłe powiadomienie"


def test_unfinished_version_is_resumed_without_asking(qapp, window, tmp_path, no_dialogs, monkeypatch):
    template = _scheduled_template(tmp_path)
    window.store.put_template(template)
    asked = []
    monkeypatch.setattr(window, "_ask_continuation", lambda *a: asked.append(a) or False)
    # pierwsza kopia, a potem udajemy, że jej wersja jest niedokończona
    window._run_scheduled(template.id, "daily")
    _wait_for_worker(qapp, window)
    monkeypatch.setattr("cleanvault.engine.suggest_continuation", lambda info, labels: info.runs[0])

    window._run_scheduled(template.id, "missed")
    _wait_for_worker(qapp, window)
    assert asked == [], "harmonogram zapytał o dokończenie wersji"


def test_encrypted_template_without_saved_password_only_notifies(window, tmp_path, no_dialogs):
    tray = FakeTray()
    window.tray = tray
    template = _scheduled_template(tmp_path, encrypt=True, remember_password=False)
    window.store.put_template(template)

    window._run_scheduled(template.id, "daily")
    assert window.worker is None
    assert tray.messages and tray.messages[-1][2], "brak hasła to ostrzeżenie w powiadomieniu"


def test_busy_program_postpones_the_slot(window, tmp_path, no_dialogs):
    template = _scheduled_template(tmp_path)
    window.store.put_template(template)

    class Busy:
        def isRunning(self):
            return True

    window.worker = Busy()
    try:
        window._run_scheduled(template.id, "daily")
    finally:
        window.worker = None
    assert window.store.get_template(template.id).last_attempt == 0.0, "termin nie może przepaść"


def test_a_waiting_deadline_is_logged_once_not_every_half_minute(qapp, window, tmp_path, no_dialogs, caplog):
    """Termin czekający na koniec innej kopii wraca co 30 s. Wpis co 30 s zapełniał dziennik
    w niecałą dobę i wypychał z niego wyniki wcześniejszych kopii."""
    template = _scheduled_template(tmp_path)
    window.store.put_template(template)

    class Busy:
        def isRunning(self):
            return True

    window.worker = Busy()
    try:
        with caplog.at_level(logging.INFO, logger="cleanvault"):
            for _ in range(5):
                window._run_scheduled(template.id, "missed")
    finally:
        window.worker = None
    assert len([r for r in caplog.records if "trwa inna operacja" in r.getMessage()]) == 1

    service = SchedulerService(window.store)
    fired = []
    service.due.connect(lambda tid, reason: fired.append(tid))
    # termin dzienny tego samego dnia: po godzinie kopii, bez żadnej wcześniejszej próby
    now = scheduler.last_slot(time.time(), template.schedule_time) + 60
    caplog.clear()
    with caplog.at_level(logging.INFO, logger="cleanvault"):
        for tick in range(4):
            service.check(now=now + 30 * tick)
    assert len(fired) == 4, "termin dalej wraca przy każdym sprawdzeniu"
    assert len([r for r in caplog.records if r.getMessage().startswith("Termin kopii:")]) == 1


def test_connected_disk_waits_for_the_running_backup(qapp, window, tmp_path, no_dialogs):
    """Kilka szablonów „po podłączeniu dysku” na jednym nośniku: drugi rusza po pierwszym,
    a nie dopiero po ponownym podłączeniu dysku."""
    template = _scheduled_template(tmp_path)
    template.schedule = scheduler.ON_CONNECT
    window.store.put_template(template)
    service = window.scheduler_service
    service.stop()  # sprawdzamy ręcznie, bez zegara

    class Busy:
        def isRunning(self):
            return True

    window.worker = Busy()
    try:
        service.check()  # dysk się pojawił, ale trwa inna kopia
    finally:
        window.worker = None
    assert window.store.get_template(template.id).last_attempt == 0.0, "termin nie może przepaść"

    service.check()  # dysk nadal podłączony, poprzednia kopia już się skończyła
    _wait_for_worker(qapp, window)
    saved = window.store.get_template(template.id)
    assert saved.last_attempt > 0, "kopia po podłączeniu dysku nie ruszyła po zwolnieniu programu"
    assert saved.last_success > 0, saved.last_result


def test_overdue_templates_from_one_check_run_one_after_another(qapp, window, tmp_path, no_dialogs):
    """Kilka zaległych kopii z jednego sprawdzenia harmonogramu (np. zaraz po starcie
    programu): każda rusza po poprzedniej i żadna nie przepada.

    Kopia startuje w dwóch krokach: wątek sprawdza folder docelowy, a właściwą kopię
    uruchamia okno, gdy odbierze jego wynik. Przy nieistniejącym folderze wątek kończył
    się, zanim harmonogram zgłosił następny termin z tej samej listy. Program uznawał się
    wtedy za wolny, następny szablon zastępował bieżącą operację, a terminy przepadały bez
    kopii i bez komunikatu (9.12.2026: cztery z sześciu szablonów).
    """
    ids = []
    for index in range(3):
        source = tmp_path / f"zrodlo{index}"
        source.mkdir()
        (source / "plik.txt").write_text(f"treść {index}", encoding="utf-8")
        template = Template(
            name=f"Codzienna {index}",
            sources=[str(source)],
            destination=str(tmp_path / f"kopia{index}"),
            schedule=scheduler.DAILY,
            schedule_time="20:00",
            catchup_passes=0,
        )
        window.store.put_template(template)
        ids.append(template.id)
    service = window.scheduler_service
    service.stop()  # sprawdzamy ręcznie, bez zegara

    def main_thread_is_slower(*_args):
        # W programie między terminami z jednej listy mijają milisekundy (zapis dziennika na
        # dysk), a sprawdzenie nieistniejącego folderu kończy się szybciej. Test czeka na
        # wątek wprost, więc wynik nie zależy od szybkości komputera.
        if window.worker is not None:
            window.worker.wait(5000)

    service.due.connect(main_thread_is_slower)
    for _ in range(len(ids) + 1):
        service.check()
        _wait_for_worker(qapp, window)

    for template_id in ids:
        saved = window.store.get_template(template_id)
        assert saved.last_success > 0, f"„{saved.name}”: termin przepadł bez kopii"
        assert Path(saved.destination).is_dir()


def test_scheduler_service_reports_a_connected_disk_again_on_request(qapp, tmp_path):
    store = StateStore(tmp_path / "state.msgpack")
    template = _scheduled_template(tmp_path)
    template.schedule = scheduler.ON_CONNECT
    store.put_template(template)
    service = SchedulerService(store)
    fired = []
    service.due.connect(lambda tid, reason: fired.append((tid, reason)))
    now = time.time()

    service.check(now=now)
    assert fired == [(template.id, "connected")]
    fired.clear()
    service.check(now=now + 30)
    assert fired == [], "dysk podłączony bez przerwy nie jest zgłaszany co sprawdzenie"

    service.retry_connected(template.id)
    service.check(now=now + 60)
    assert fired == [(template.id, "connected")]


def test_closing_hides_to_tray_when_backups_are_scheduled(window, tmp_path):
    tray = FakeTray()
    window.tray = tray
    window.store.put_template(_scheduled_template(tmp_path))
    window.show()

    window.close()
    assert not window.isVisible(), "okno powinno schować się do zasobnika"
    assert tray.messages, "pierwsze schowanie wyjaśnia, gdzie jest program"
    window.close()
    assert len(tray.messages) == 1, "wyjaśnienie tylko raz"

    window.quit_from_tray()
    assert tray.hidden


def test_closing_quits_without_schedules(window):
    window.tray = FakeTray()
    window.show()
    window.close()
    assert window.tray.hidden, "bez harmonogramu zamknięcie okna kończy program"


def test_scheduler_service_emits_due_and_respects_pause(qapp, tmp_path):
    store = StateStore(tmp_path / "state.msgpack")
    template = _scheduled_template(tmp_path, last_attempt=1.0)
    store.put_template(template)
    service = SchedulerService(store)
    fired = []
    service.due.connect(lambda tid, reason: fired.append((tid, reason)))

    service.check(now=time.time())
    assert [tid for tid, _ in fired] == [template.id]

    fired.clear()
    service.set_paused(True)
    service.check(now=time.time())
    assert fired == []


def test_overdue_reminder_once_a_day(qapp, tmp_path):
    store = StateStore(tmp_path / "state.msgpack")
    now = time.time()
    store.put_template(_scheduled_template(tmp_path, created=now - 30 * 86400, last_attempt=now))
    service = SchedulerService(store)
    reminded = []
    service.overdue.connect(reminded.append)
    service.check(now=now)
    service.check(now=now + 60)
    assert len(reminded) == 1
    service.check(now=now + 86400 + 1)
    assert len(reminded) == 2


SECOND_INSTANCE = """
import sys
from PySide6.QtCore import QCoreApplication
app = QCoreApplication([])
from cleanvault.ui.background import SingleInstance
print("forwarded" if SingleInstance(sys.argv[1]).forward_to_primary("show") else "alone")
"""


def test_second_instance_forwards_to_the_first(qapp):
    """Drugi egzemplarz jest osobnym procesem — dokładnie jak przy starcie z menu Start.

    (Wcześniej w wątku: gniazdo Qt z wątku, który potem znika, zostawiało
    oczekujące operacje, które wywracały proces testów kilkadziesiąt testów dalej.)
    """
    name = f"SigelithBackup-test-{uuid.uuid4().hex[:8]}"
    first = SingleInstance(name)
    assert first.become_primary()
    received = []
    first.message_received.connect(received.append)

    second = subprocess.Popen(
        [sys.executable, "-c", SECOND_INSTANCE, name],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=str(Path(__file__).resolve().parents[1]),
    )
    deadline = time.monotonic() + 30
    while second.poll() is None and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    qapp.processEvents()
    output, errors = second.communicate(timeout=5)
    assert output.strip() == "forwarded", errors
    assert received == ["show"]
    assert "nie potwierdził" not in errors, "wiadomość dotarła bez potwierdzenia"


HOLDING_CLIENT = """
import sys
from PySide6.QtCore import QCoreApplication
from PySide6.QtNetwork import QLocalSocket
app = QCoreApplication([])
socket = QLocalSocket()
socket.connectToServer(sys.argv[1])
if not socket.waitForConnected(5000):
    sys.exit("brak połączenia")
socket.write(b"show")
socket.waitForBytesWritten(2000)
sys.stdin.read()  # połączenie trwa, dopóki test nie zamknie wejścia
"""


def test_dropped_instance_is_released_while_a_client_is_still_connected(qapp):
    """Gniazdo połączenia nie może trzymać przy życiu porzuconego egzemplarza.

    Slot gniazda trzymał kiedyś silną referencję do instancji. Porzucona instancja żyła
    wtedy, dopóki gniazdo nie zniknęło, a usunięcie gniazda po rozłączeniu zwalniało ją
    w środku jego destruktora: serwer usuwał to samo gniazdo drugi raz i proces testów
    padał przy pierwszym ``processEvents`` kilka testów dalej. Klient w osobnym procesie
    trzyma tu połączenie otwarte, więc wynik nie zależy od tego, kiedy dotrze rozłączenie.
    """
    name = f"SigelithBackup-test-{uuid.uuid4().hex[:8]}"
    first = SingleInstance(name)
    assert first.become_primary()
    received = []
    first.message_received.connect(received.append)
    client = subprocess.Popen(
        [sys.executable, "-c", HOLDING_CLIENT, name],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        cwd=str(Path(__file__).resolve().parents[1]),
    )
    try:
        deadline = time.monotonic() + 30
        while not received and client.poll() is None and time.monotonic() < deadline:
            qapp.processEvents()
            time.sleep(0.01)
        assert received == ["show"], "klient nie przekazał wiadomości"

        instance = weakref.ref(first)
        del first
        gc.collect()
        assert instance() is None, "gniazdo trzyma przy życiu porzucony egzemplarz"
        qapp.processEvents()
    finally:
        try:
            client.communicate(input="", timeout=10)
        except subprocess.TimeoutExpired:
            client.kill()
            client.communicate()


def test_no_primary_means_nothing_to_forward(qapp):
    lonely = SingleInstance(f"SigelithBackup-test-{uuid.uuid4().hex[:8]}")
    assert not lonely.forward_to_primary("show")


@pytest.mark.skipif(os.name != "nt", reason="rejestr Windows")
def test_autostart_writes_and_removes_its_entry(monkeypatch):
    import winreg

    test_key = r"Software\SigelithBackupTests\Run"
    winreg.CreateKey(winreg.HKEY_CURRENT_USER, test_key).Close()
    monkeypatch.setattr(autostart, "RUN_KEY", test_key)
    monkeypatch.setattr(autostart, "supported", lambda: True)
    try:
        assert autostart.set_enabled(True)
        assert autostart.is_enabled()
        assert autostart.set_enabled(False)
        assert not autostart.is_enabled()
        assert autostart.set_enabled(False), "wyłączenie wyłączonego nie jest błędem"
    finally:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, test_key)
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, r"Software\SigelithBackupTests")


@pytest.mark.skipif(os.name != "nt", reason="rejestr Windows")
def test_autostart_moves_from_the_previous_program_name(monkeypatch):
    """Wpis „Time Vault Backup” wskazuje stary EXE — po zmianie nazwy uruchamiałby dawny program."""
    import winreg

    test_key = r"Software\SigelithBackupTests\Run"
    winreg.CreateKey(winreg.HKEY_CURRENT_USER, test_key).Close()
    monkeypatch.setattr(autostart, "RUN_KEY", test_key)
    monkeypatch.setattr(autostart, "supported", lambda: True)
    monkeypatch.setattr(autostart, "packaged", lambda: False)
    try:
        assert not autostart.migrate_legacy(), "bez starego wpisu nic się nie dzieje"
        assert not autostart.is_enabled(), "start nie włącza się sam"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, test_key, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "Time Vault Backup", 0, winreg.REG_SZ,
                              r'"C:\Stary\TimeVaultBackup.exe" --background')
        assert autostart.migrate_legacy()
        assert autostart.is_enabled(), "start przeniesiony na obecny program"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, test_key) as key, pytest.raises(FileNotFoundError):
            winreg.QueryValueEx(key, "Time Vault Backup")
        assert not autostart.migrate_legacy(), "przeniesienie tylko raz"
    finally:
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, test_key)
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, r"Software\SigelithBackupTests")


def test_autostart_is_off_when_running_from_sources():
    assert not autostart.supported()
    assert not autostart.set_enabled(True)


def _encrypted_looking_source(tmp_path, window):
    """Źródło z pierwszą kopią, potem połowa plików „zaszyfrowana” szumem."""
    template = _scheduled_template(tmp_path)
    source = Path(template.sources[0])
    for index in range(300):
        (source / f"notatka{index:03}.txt").write_text(f"Notatka {index}. " * 60, encoding="utf-8")
    window.store.put_template(template)
    window._run_scheduled(template.id, "daily")
    return template, source


def test_scheduled_backup_pauses_on_mass_change(qapp, window, tmp_path, no_dialogs):
    tray = FakeTray()
    window.tray = tray
    template, source = _encrypted_looking_source(tmp_path, window)
    _wait_for_worker(qapp, window)
    versions_before = sorted(p.name for p in (tmp_path / "kopia").iterdir() if p.is_dir())
    for path in sorted(source.glob("notatka*.txt"))[:150]:
        path.write_bytes(os.urandom(4096))

    template = window.store.get_template(template.id)
    template.last_attempt = 0.0
    window.store.put_template(template)
    window._run_scheduled(template.id, "daily")
    _wait_for_worker(qapp, window)

    title, text, warning = tray.messages[-1]
    assert warning and "wstrzymana" in title
    assert "sprawdź pliki" in text
    versions_after = sorted(p.name for p in (tmp_path / "kopia").iterdir() if p.is_dir())
    assert versions_after == versions_before, "przed decyzją nic nie może trafić do kopii"


def _versions(tmp_path) -> list[str]:
    return sorted(p.name for p in (tmp_path / "kopia").iterdir() if p.is_dir() and p.name[:4].isdigit())


def test_live_runs_top_up_todays_version_quietly(qapp, window, tmp_path, no_dialogs):
    """„Na bieżąco”: druga dogrywka trafia do tej samej, dzisiejszej wersji — bez nowej
    nazwy i bez powiadomienia o sukcesie (byłoby co kilka minut)."""
    tray = FakeTray()
    window.tray = tray
    template = _scheduled_template(tmp_path)
    template.schedule = scheduler.LIVE
    window.store.put_template(template)
    window._run_scheduled(template.id, "live")
    _wait_for_worker(qapp, window)
    first = _versions(tmp_path)
    assert len(first) == 1, first

    source = Path(template.sources[0])
    (source / "nowa umowa.txt").write_text("podpisana dziś", encoding="utf-8")
    window._run_scheduled(template.id, "live")
    _wait_for_worker(qapp, window)

    assert _versions(tmp_path) == first, "jedna wersja na dzień, nazwa bez daty uzupełnienia"
    assert (tmp_path / "kopia" / first[0] / "Dokumenty" / "nowa umowa.txt").is_file()
    assert [m for m in tray.messages if not m[2]] == [], "udana dogrywka bez powiadomienia"
    tracker = window.scheduler_service.live_tracker
    assert tracker.last_run(template.id) > 0 and not tracker.held(template.id)


def test_live_mode_waits_for_a_human_after_mass_changes(qapp, window, tmp_path, no_dialogs):
    tray = FakeTray()
    window.tray = tray
    template, source = _encrypted_looking_source(tmp_path, window)
    _wait_for_worker(qapp, window)
    template = window.store.get_template(template.id)
    template.schedule = scheduler.LIVE
    window.store.put_template(template)
    versions_before = _versions(tmp_path)
    for path in sorted(source.glob("notatka*.txt"))[:150]:
        path.write_bytes(os.urandom(4096))

    window._run_scheduled(template.id, "live")
    _wait_for_worker(qapp, window)

    assert tray.messages and tray.messages[-1][2], "ostrzeżenie zamiast cichej dogrywki"
    assert window.scheduler_service.live_tracker.held(template.id), "nie ponawiamy co kilka minut"
    assert _versions(tmp_path) == versions_before


def test_manual_backup_asks_and_continues_after_confirmation(qapp, window, tmp_path, monkeypatch):
    template, source = _encrypted_looking_source(tmp_path, window)
    _wait_for_worker(qapp, window)
    for path in sorted(source.glob("notatka*.txt"))[:150]:
        path.write_bytes(os.urandom(4096))

    asked = []

    def choose_continue(box):
        asked.append(box.text())
        next(b for b in box.buttons() if "Kontynuuj" in b.text()).click()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", choose_continue)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    monkeypatch.setattr(window, "_ask_continuation", lambda *a: False)  # nowa wersja
    window._run_template_now(window.store.get_template(template.id))
    _wait_for_worker(qapp, window)

    assert asked and "ransomware" in asked[0]
    saved = window.store.get_template(template.id)
    assert window.store.history(1)[0]["ok"], saved.last_result


def test_replacing_a_template_keeps_its_schedule_and_cloud(window, tmp_path, monkeypatch):
    """Regresja: „Zapisz jako szablon” pod istniejącą nazwą kasowało harmonogram."""
    template = _scheduled_template(tmp_path, offsite={"endpoint": "https://x", "bucket": "b"},
                                   offsite_enabled=True, last_success=123.0)
    window.store.put_template(template)
    window._apply_template_to_form(template)
    # okno zapisu podpowiada harmonogram zastępowanego szablonu (TemplateDialog), użytkownik go nie zmienia
    monkeypatch.setattr(window, "_ask_template_settings",
                        lambda _suggested: (template.name, template.schedule, template.schedule_time))
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    window.catchup_spin.setValue(3)
    window._save_as_template()

    saved = window.store.get_template(template.id)
    assert saved.catchup_passes == 3, "zmiana z formularza weszła"
    assert saved.schedule == scheduler.DAILY and saved.schedule_time == "20:00"
    assert saved.offsite_enabled and saved.offsite["bucket"] == "b"
    assert saved.last_success == 123.0


def test_scheduled_backup_alert_is_the_last_notification(window, caplog):
    """Regresja: ostrzeżenie audytu z pieczęcią po kopii planowej nie trafiało ani do powiadomienia,
    ani do dziennika — uwagi wyniku pokazywało tylko okno kopii uruchomionej ręcznie."""
    from cleanvault import engine

    tray = FakeTray()
    window.tray = tray
    alert = "UWAGA — audyt z pieczęcią, wersja 27.10.2026 @487: PODMIENIONA albo uszkodzona"
    result = engine.OperationResult(ok=True, files_done=1, notes=["Dowody Sigelith: bez zmian.", alert],
                                    alerts=[alert])
    with caplog.at_level(logging.INFO):
        window._report_result(result, "Szablon „Codzienna”", unattended=True)
    assert len(tray.messages) == 2 and not tray.messages[0][2], "najpierw zwykłe powiadomienie o wyniku"
    assert tray.messages[-1] == ("Szablon „Codzienna”", alert, True), "ostrzeżenie na końcu, nie zasłonięte"
    assert "Dowody Sigelith: bez zmian." in caplog.text, "uwagi kopii planowej zostają w dzienniku"

    tray.messages.clear()
    window._report_result(result, "Szablon „Codzienna”", unattended=True, quiet=True)
    assert tray.messages == [("Szablon „Codzienna”", alert, True)], "cicha dogrywka „na bieżąco” też ostrzega"


@pytest.fixture()
def remembered(monkeypatch):
    """Menedżer poświadczeń w pamięci — test nie może pisać do prawdziwego magazynu Windows."""
    from cleanvault import secrets_store

    stored: dict[str, str] = {}
    monkeypatch.setattr(secrets_store, "is_available", lambda: True)
    monkeypatch.setattr(secrets_store, "load_password", stored.get)
    monkeypatch.setattr(secrets_store, "save_password", lambda tid, pw: bool(pw) and stored.update({tid: pw}) is None)
    monkeypatch.setattr(secrets_store, "delete_password", lambda tid: stored.pop(tid, None) is not None)
    return stored


def test_replacing_an_encrypted_template_keeps_its_remembered_password(window, tmp_path, monkeypatch, remembered):
    """Regresja: „Wczytaj do formularza” nie zaznaczało „Zapamiętaj hasło”, a zapis pod tą samą
    nazwą po cichu kasował hasło z Menedżera poświadczeń — kopie planowe przestawały ruszać."""
    template = _scheduled_template(tmp_path, encrypt=True, remember_password=True)
    window.store.put_template(template)
    remembered[template.id] = "hasło-kopii-2026"
    window.encrypt_cb.setChecked(True)
    window.password_field.set_password("hasło-innej-kopii")  # zostało w formularzu po innej kopii
    window.password_confirm.setText("hasło-innej-kopii")

    window._apply_template_to_form(template)
    assert window.remember_cb.isChecked(), "formularz pokazuje, że hasło jest zapamiętane"
    assert not window.password_field.password(), "hasło innej kopii nie przechodzi do tego szablonu"

    monkeypatch.setattr(window, "_ensure_autostart", lambda: None)
    monkeypatch.setattr(window, "_ask_template_settings",
                        lambda _suggested: (template.name, template.schedule, template.schedule_time))
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: pytest.fail("mylące „Hasło niezapisane”"))
    window.catchup_spin.setValue(2)
    window._save_as_template()

    saved = window.store.get_template(template.id)
    assert saved.catchup_passes == 2 and saved.remember_password
    assert remembered == {template.id: "hasło-kopii-2026"}

    window.remember_cb.setChecked(False)  # świadome odznaczenie nadal usuwa hasło
    window._save_as_template()
    assert not window.store.get_template(template.id).remember_password
    assert remembered == {}


def test_template_remembers_only_a_correctly_repeated_password(window, tmp_path, monkeypatch, remembered):
    template = _scheduled_template(tmp_path, encrypt=True, remember_password=True)
    window.store.put_template(template)
    remembered[template.id] = "hasło-kopii-2026"
    window._apply_template_to_form(template)
    monkeypatch.setattr(window, "_ensure_autostart", lambda: None)
    monkeypatch.setattr(window, "_ask_template_settings",
                        lambda _suggested: (template.name, template.schedule, template.schedule_time))
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _parent, _title, text: warnings.append(text))
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: pytest.fail("pytanie przed sprawdzeniem hasła"))
    window.password_field.set_password("nowe-hasło-2026")
    window.password_confirm.setText("nowe-haslo-2026")
    window._save_as_template()
    assert warnings == [tr("Hasła w obu polach różnią się.")]
    assert remembered == {template.id: "hasło-kopii-2026"}, "hasło z literówką nie trafia do Menedżera"

    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    window.password_confirm.setText("nowe-hasło-2026")
    window._save_as_template()
    assert remembered == {template.id: "nowe-hasło-2026"}


def test_first_encrypted_backup_from_the_list_asks_for_the_password_twice(qapp, window, tmp_path, monkeypatch):
    """Pierwsza zaszyfrowana kopia ustala hasło, którego nie da się odzyskać.

    Lista szablonów pytała o nie raz, więc literówka stawała się hasłem kopii. Teraz przy
    pierwszej kopii w danym miejscu hasło trzeba powtórzyć. Przy następnych wystarczy jedno
    pytanie, bo silnik porównuje hasło z plikami zapisanymi wcześniej.
    """
    template = _scheduled_template(tmp_path, encrypt=True, remember_password=False)
    window.store.put_template(template)
    answers: list[str] = []
    labels: list[str] = []

    def get_text(_parent, _title, label, *_args, **_kwargs):
        labels.append(label)
        return answers.pop(0), True

    warnings = []
    monkeypatch.setattr(QInputDialog, "getText", get_text)
    monkeypatch.setattr(QMessageBox, "warning", lambda _parent, _title, text: warnings.append(text))
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: pytest.fail("nieoczekiwane pytanie"))
    monkeypatch.setattr(QMessageBox, "exec", lambda *a, **k: pytest.fail("nieoczekiwane okno"))
    monkeypatch.setattr(window, "_ask_continuation", lambda *a: False)

    answers[:] = ["hasło-kopii-2026", "hasło-kopii-2062"]
    window._run_template_now(template)
    assert labels[1:] == [tr("Powtórz hasło")]
    assert warnings == [tr("Hasła w obu polach różnią się.")]
    assert window.worker is None, "kopia z literówką w haśle nie może ruszyć"

    labels.clear()
    answers[:] = ["hasło-kopii-2026", "hasło-kopii-2026"]
    window._run_template_now(template)
    _wait_for_worker(qapp, window)
    assert len(labels) == 2
    assert window.store.get_template(template.id).last_success > 0

    labels.clear()
    answers[:] = ["hasło-kopii-2026"]
    window._run_template_now(window.store.get_template(template.id))
    _wait_for_worker(qapp, window)
    assert len(labels) == 1, "przy kolejnej kopii hasło sprawdza silnik, drugie pytanie jest zbędne"
    assert window.store.history(1)[0]["ok"]


def test_restore_from_template_uses_the_remembered_password_without_showing_it(
    qapp, window, tmp_path, monkeypatch, remembered
):
    """Kto zapomniał hasła, a kopie planowe dalej je mają, przywraca choć na tym komputerze (jak z kopii
    poza domem). Hasło nie trafia do pola, bo tam przycisk „pokaż” by je odsłonił."""
    from cleanvault import engine
    from cleanvault.crypto import KdfParams, PasswordKeyring
    from cleanvault.engine import BackupConfig, Reporter

    template = _scheduled_template(tmp_path, encrypt=True, remember_password=True)
    window.store.put_template(template)
    remembered[template.id] = "hasło-kopii-2026"
    keyring = PasswordKeyring("hasło-kopii-2026", KdfParams(crypto.KDF_PBKDF2_SHA256, b"s" * 16, 1000))
    config = BackupConfig(sources=template.sources, destination=template.destination, encrypt=True,
                          excludes=[], catchup_passes=0)
    assert engine.run_backup(engine.plan_backup(config, Reporter()), keyring, Reporter()).ok

    window.selected_template_id = template.id
    window._restore_from_template()
    assert window._restore_encrypted and window.verify_btn.isEnabled()
    assert not window.restore_password.password(), "zapamiętane hasło nie trafia do pola"
    assert template.name in window.restore_pass_help.text()

    reports = []
    monkeypatch.setattr(window, "_report_result", lambda result, *_a, **_k: reports.append(result))
    window._verify_backup()
    _wait_for_worker(qapp, window)
    assert reports and reports[0].ok, reports and reports[0].errors

    window.restore_src.set_path(str(tmp_path / "inna-kopia"))
    assert window._remembered_restore_password() == "", "hasło szablonu nie dotyczy innego folderu kopii"


def test_seal_reminders_are_checked_in_the_background(qapp, window, monkeypatch):
    from cleanvault.disc import reminders

    tray = FakeTray()
    window.tray = tray
    asked = []
    monkeypatch.setattr(reminders, "anything_waiting", lambda root=None: False)
    monkeypatch.setattr(reminders, "check_all", lambda client=None, root=None: asked.append(True) or [])
    window._check_seal_reminders()
    assert window._seal_worker is None and not asked, "bez próśb o przypomnienie nie ma zapytań do sieci"

    text = "Archiwum „Dom” ma już pełną pieczęć — można je nagrać na płytę."
    monkeypatch.setattr(reminders, "anything_waiting", lambda root=None: True)
    monkeypatch.setattr(reminders, "check_all", lambda client=None, root=None: [text])
    window._check_seal_reminders()
    assert window._seal_worker.wait(10_000)
    qapp.processEvents()
    assert tray.messages and tray.messages[-1][1] == text


def test_remembering_an_empty_password_asks_for_it(window, tmp_path, monkeypatch, remembered):
    """Zaznaczone „Zapamiętaj hasło” przy pustym polu: zamiast mylącego „Hasło niezapisane”
    program prosi o hasło i niczego nie zapisuje."""
    template = _scheduled_template(tmp_path)
    window.source_list.set_paths(template.sources)
    window.dest_picker.set_path(template.destination)
    window.encrypt_cb.setChecked(True)
    window.remember_cb.setChecked(True)
    monkeypatch.setattr(window, "_ensure_autostart", lambda: None)
    monkeypatch.setattr(window, "_ask_template_settings", lambda _suggested: ("Nowa", scheduler.DAILY, "20:00"))
    warnings = []
    monkeypatch.setattr(QMessageBox, "warning", lambda _parent, _title, text: warnings.append(text))
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: pytest.fail("mylące „Hasło niezapisane”"))
    window._save_as_template()

    assert len(warnings) == 1
    assert not window.store.templates()
    assert remembered == {}


def test_successful_backup_is_followed_by_the_offsite_snapshot(qapp, window, tmp_path, no_dialogs, monkeypatch):
    from fake_s3 import FakeS3

    from cleanvault import offsite
    from cleanvault.s3 import S3Client, S3Target
    from cleanvault.ui import cloud

    with FakeS3() as server:
        tray = FakeTray()
        window.tray = tray
        target = S3Target(endpoint=server.endpoint, region="x", bucket="kubel", access_key="AKIATEST")
        template = _scheduled_template(tmp_path, offsite=target.to_dict(), offsite_enabled=True)
        window.store.put_template(template)
        monkeypatch.setattr(cloud, "secrets_for", lambda _tid: ("sekret", "hasło-chmury-2026"))

        window._run_scheduled(template.id, "daily")
        _wait_for_worker(qapp, window)

        stamps = offsite.list_snapshots(S3Client(target, "sekret"))
        assert len(stamps) == 1, "po udanej kopii lokalnej powinna powstać migawka poza domem"
        assert window.store.history(1)[0]["action"] == "offsite"
        assert window.store.get_template(template.id).offsite_last > 0

