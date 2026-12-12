"""Katalog niemiecki: „polski tekst źródłowy” → „tekst (niemiecki)”.

Klucze są te same co w ``en.py`` i muszą dokładnie odpowiadać napisom w kodzie;
pilnuje tego ``tests/test_i18n.py``. Pola w nawiasach klamrowych (``{count}``)
zostają bez zmian. Formaty dat są te same co w Sigelith Desktop.
"""

from __future__ import annotations

TEXTS: dict[str, str] = {
    '\n\nLokalizacja:\n{path}':
        '\n\nSpeicherort:\n{path}',
    '\nDo uzupełnienia: niedokończone kopie: {count} — możesz je uzupełnić, wybierając wersję poniżej.':
        '\nUnvollständige Sicherungen: {count} — du kannst sie ergänzen, indem du unten eine Version wählst.',
    '\nUwaga: duży klaster ({size}): każdy mały plik zajmuje co najmniej tyle miejsca. Przy wielu małych plikach kopia zajmie wielokrotnie więcej niż dane.':
        '\nHinweis: großer Cluster ({size}): Jede kleine Datei belegt mindestens so viel Platz. Bei vielen kleinen Dateien belegt die Sicherung ein Vielfaches der eigentlichen Datenmenge.',
    '\nUwaga: niedokończone wersje (nie zawierają wszystkich plików): {names}':
        '\nHinweis: unvollständige Versionen (sie enthalten nicht alle Dateien): {names}',
    '\nUwaga: {filesystem} nie obsługuje twardych dowiązań — każda wersja z datą zajmuje tyle miejsca co pełna kopia.':
        '\nHinweis: {filesystem} unterstützt keine Hardlinks — jede datierte Version belegt so viel Platz wie eine vollständige Kopie.',
    ' wersji':
        ' Versionen',
    ' z szyfrowaniem AES-256-GCM…':
        ' mit AES-256-GCM-Verschlüsselung…',
    ' ×':
        ' ×',
    ' — a ponieważ {filesystem} nie obsługuje twardych dowiązań, zapisze ponownie wszystkie pliki i zajmie tyle miejsca co cała kopia':
        ' — und da {filesystem} keine Hardlinks unterstützt, schreibt sie alle Dateien neu und belegt so viel Platz wie die gesamte Sicherung',
    ' • pozostało {time}':
        ' • noch {time}',
    '%d.%m %H:%M':
        '%d.%m. %H:%M',
    '%d.%m.%Y':
        '%d.%m.%Y',
    '%d.%m.%Y %H:%M':
        '%d.%m.%Y, %H:%M',
    ', klaster {size}':
        ', Cluster {size}',
    ', uzupełniona {when}':
        ', ergänzt {when}',
    'Analizuje pliki i pokazuje plan. Nic nie zapisuje.':
        'Analysiert die Dateien und zeigt den Plan. Schreibt nichts.',
    'Anulowano przed rozpoczęciem kopii.':
        'Vor Beginn der Sicherung abgebrochen.',
    'Anuluj':
        'Abbrechen',
    'Argon2id (t={passes}, {memory} MiB, p={threads})':
        'Argon2id (t={passes}, {memory} MiB, p={threads})',
    'Argon2id — {passes} przebiegi, {memory} MiB, {threads} wątki':
        'Argon2id — {passes} Durchläufe, {memory} MiB, {threads} Threads',
    'Automatycznie (język systemu)':
        'Automatisch (Systemsprache)',
    'Bardzo dobre':
        'Sehr stark',
    'Bardzo słabe':
        'Sehr schwach',
    'Brak manifestu — skanuję katalog kopii.':
        'Kein Manifest — der Sicherungsordner wird gescannt.',
    'Brakuje tagu uwierzytelniającego — plik jest obcięty.':
        'Das Authentifizierungs-Tag fehlt — die Datei ist abgeschnitten.',
    'Błąd uruchamiania':
        'Startfehler',
    'Ciemny':
        'Dunkel',
    'Co dokładnie zostanie zapisane przy najbliższym przebiegu.':
        'Was beim nächsten Durchlauf genau geschrieben wird.',
    'Co kopiujemy':
        'Was gesichert wird',
    'Co zrobić, gdy plik o tej nazwie już istnieje w katalogu docelowym.':
        'Was geschehen soll, wenn eine Datei dieses Namens im Zielordner bereits existiert.',
    'Czas w nazwie to BeatTime — 1000 beatów na dobę, kotwica w UTC, ten sam moment na całym świecie. Data jest datą UTC, więc zgadza się z zegarem.':
        'Die Zeit im Namen ist BeatTime — 1000 Beats pro Tag, an UTC verankert, überall auf der Welt derselbe Moment. Das Datum ist das UTC-Datum und passt daher zur Uhr.',
    'Czym jest {app}':
        'Was ist {app}',
    'Czyści tylko okno — plik dziennika pozostaje':
        'Leert nur das Fenster — die Protokolldatei bleibt erhalten',
    'Dane aplikacji: {path}':
        'Programmdaten: {path}',
    'Decyduje, czy zachowujemy historię wersji.':
        'Legt fest, ob ein Versionsverlauf aufbewahrt wird.',
    'Dobre':
        'Stark',
    'Dodaj folder':
        'Ordner hinzufügen',
    'Dodaj przynajmniej jeden folder źródłowy.':
        'Füge mindestens einen Quellordner hinzu.',
    'Dogrywka zmian z czasu kopii:':
        'Änderungen während der Sicherung nachsichern:',
    'Dokąd przywracamy':
        'Wohin wiederhergestellt wird',
    'Dokładnie to, co program realnie stosuje.':
        'Genau das, was das Programm tatsächlich verwendet.',
    'Domyślne wykluczenia':
        'Standard-Ausschlüsse',
    'Domyślne wykluczenia zapisane.':
        'Standard-Ausschlüsse gespeichert.',
    'Domyślnie wyłączone. Przy włączonej opcji skasowanie pliku w źródle\nusuwa też jego jedyną kopię zapasową — operacja nieodwracalna.':
        'Standardmäßig aus. Wenn eingeschaltet, wird beim Löschen einer Datei in der Quelle\nauch ihre einzige Sicherungskopie entfernt — das lässt sich nicht rückgängig machen.',
    'Dopisuj do nazwy katalogu datę ostatniego uzupełnienia':
        'Datum der letzten Ergänzung an den Ordnernamen anhängen',
    'Dziennik':
        'Protokoll',
    'Dziennik: {path}':
        'Protokoll: {path}',
    'Ekran przywracania wypełniony danymi szablonu.':
        'Wiederherstellungsseite mit den Daten der Vorlage ausgefüllt.',
    'Folder docelowy kopii — najlepiej na innym dysku fizycznym.':
        'Zielordner der Sicherung — am besten auf einem anderen physischen Laufwerk.',
    'Folder zawierający kopię utworzoną przez {app}.':
        'Ein Ordner mit einer Sicherung, die {app} erstellt hat.',
    'Gdy plik już istnieje:':
        'Wenn die Datei schon existiert:',
    'Gdzie zapisujemy':
        'Wohin gesichert wird',
    'Gotowe do pracy.':
        'Bereit.',
    'Gotowe. Wybierz foldery do kopii.':
        'Bereit. Wähle die Ordner, die gesichert werden sollen.',
    'Gotowe: {count} {files}, {size}, {seconds} s.':
        'Fertig: {count} {files}, {size}, {seconds} s.',
    'Główny folder kopii. Zawiera spis treści (.cleanvault-manifest).':
        'Der Hauptordner der Sicherung. Er enthält das Inhaltsverzeichnis (.cleanvault-manifest).',
    'Hasła nie da się odzyskać ani zresetować. Jeśli je zgubisz, dane z kopii zaszyfrowanej są bezpowrotnie stracone — tak działa poprawne szyfrowanie.':
        'Das Passwort lässt sich weder wiederherstellen noch zurücksetzen. Verlierst du es, sind die Daten einer verschlüsselten Sicherung unwiederbringlich verloren — so funktioniert korrekte Verschlüsselung.',
    'Hasła w obu polach różnią się.':
        'Die Passwörter in den beiden Feldern stimmen nicht überein.',
    'Hasło':
        'Passwort',
    'Hasło do kopii':
        'Passwort der Sicherung',
    'Hasło nie jest nigdzie zapisywane w postaci jawnej.\nBez niego nie da się odzyskać danych — nie istnieje żadna furtka serwisowa.':
        'Das Passwort wird nirgends im Klartext gespeichert.\nOhne Passwort lassen sich die Daten nicht wiederherstellen — eine Hintertür gibt es nicht.',
    'Hasło nie może być puste.':
        'Das Passwort darf nicht leer sein.',
    'Hasło niezapisane':
        'Passwort nicht gespeichert',
    'Hasło powinno mieć co najmniej 8 znaków.':
        'Das Passwort sollte mindestens 8 Zeichen lang sein.',
    'Hasło trafia do magazynu systemowego powiązanego z Twoim kontem.\nNigdy nie jest zapisywane w plikach programu.':
        'Das Passwort kommt in den Passwortspeicher des Systems, der an dein Konto gebunden ist.\nEs wird nie in die Dateien des Programms geschrieben.',
    'Hasło użyte przy tworzeniu kopii':
        'Das beim Erstellen der Sicherung verwendete Passwort',
    'Ile plików kopia przetwarza jednocześnie. Przy setkach tysięcy małych plików\nczas kopii to głównie opóźnienia na każdy plik (otwarcie, skanowanie\nantywirusowe, zapis na nośnik), a nie przesył danych — praca równoległa\nskraca go kilkukrotnie.\n\n„automatycznie” dobiera liczbę do procesora (do 32). Na wolnym dysku\ntalerzowym mniejsza wartość (2–4) bywa szybsza.':
        'Wie viele Dateien die Sicherung gleichzeitig verarbeitet. Bei Hunderttausenden kleiner Dateien\nbesteht die Dauer vor allem aus Wartezeiten pro Datei (Öffnen, Virenscan,\nSchreiben auf den Datenträger), nicht aus der Datenübertragung — paralleles Arbeiten\nverkürzt sie um ein Mehrfaches.\n\n„automatisch“ wählt die Anzahl passend zum Prozessor (bis 32). Auf einer langsamen\nMagnetfestplatte ist ein kleinerer Wert (2–4) oft schneller.',
    'Informacje przydatne przy zgłaszaniu problemu.':
        'Angaben, die beim Melden eines Problems helfen.',
    'Jak to działa':
        'So funktioniert es',
    'Jasny':
        'Hell',
    'Jeden folder utrzymywany w zgodzie ze źródłem. Brak historii wersji,\nza to najprostsza struktura i najmniejsze zużycie miejsca.':
        'Ein einziger Ordner, der mit der Quelle abgeglichen wird. Kein Versionsverlauf,\ndafür die einfachste Struktur und der geringste Platzbedarf.',
    'Jeśli operacja zakończy się błędem, skopiuj stąd ostatnie wiersze — zawierają dokładną przyczynę, a nie tylko komunikat ogólny.':
        'Endet ein Vorgang mit einem Fehler, kopiere von hier die letzten Zeilen — sie enthalten die genaue Ursache, nicht nur eine allgemeine Meldung.',
    'Język interfejsu zmieniony.':
        'Sprache der Oberfläche geändert.',
    'Język zmienisz po zakończeniu bieżącej operacji.':
        'Die Sprache kannst du ändern, sobald der laufende Vorgang abgeschlossen ist.',
    'Język:':
        'Sprache:',
    'Katalog docelowy leży wewnątrz źródła ({path}). Kopia kopiowałaby samą siebie w nieskończoność.':
        'Der Zielordner liegt innerhalb der Quelle ({path}). Die Sicherung würde sich endlos selbst kopieren.',
    'Katalog docelowy nie może być tym samym katalogiem co źródłowy.':
        'Der Zielordner darf nicht derselbe Ordner wie der Quellordner sein.',
    'Katalog jeszcze nie istnieje — zostanie utworzony.':
        'Der Ordner existiert noch nicht — er wird angelegt.',
    'Katalog kopii nie istnieje: {path}':
        'Der Sicherungsordner existiert nicht: {path}',
    'Katalog źródłowy nie istnieje: {path}':
        'Der Quellordner existiert nicht: {path}',
    'Katalog, w którym pojawią się odtworzone pliki.':
        'Der Ordner, in dem die wiederhergestellten Dateien erscheinen.',
    'Katalog, w którym powstanie kopia. Nie może leżeć wewnątrz folderu źródłowego.':
        'Der Ordner, in dem die Sicherung entsteht. Er darf nicht innerhalb eines Quellordners liegen.',
    'Katalogi objęte kopią.\nMożesz przeciągnąć foldery z Eksploratora Windows wprost na tę listę.':
        'Ordner, die gesichert werden.\nDu kannst Ordner aus dem Datei-Explorer direkt auf diese Liste ziehen.',
    'Każdy folder z datą jest kompletny — przywracanie nie wymaga sklejania wersji.':
        'Jeder datierte Ordner ist vollständig — zum Wiederherstellen müssen keine Versionen zusammengesetzt werden.',
    'Każdy plik jest czytany ponownie zaraz po zapisaniu. Dane pochodzą wtedy\nzwykle z pamięci podręcznej systemu, więc niewiele mówi to o nośniku,\na wydłuża kopię nawet dwukrotnie.\n\nSkuteczniejsza jest weryfikacja odroczona: ekran „Przywracanie” →\n„Sprawdź kopię”, najlepiej po ponownym podłączeniu dysku.':
        'Jede Datei wird direkt nach dem Schreiben erneut gelesen. Die Daten kommen dann\nmeist aus dem Cache des Systems, das sagt also wenig über den Datenträger aus,\nverlängert die Sicherung aber bis auf das Doppelte.\n\nWirksamer ist eine spätere Prüfung: Seite „Wiederherstellung“ →\n„Sicherung prüfen“, am besten nach erneutem Anschließen des Laufwerks.',
    'Każdy plik trafia do kopii jako zaszyfrowany kontener .cvlt.\nKlucz powstaje z hasła przez Argon2id.':
        'Jede Datei kommt als verschlüsselter .cvlt-Container in die Sicherung.\nDer Schlüssel wird mit Argon2id aus dem Passwort abgeleitet.',
    'Każdy przebieg tworzy osobny folder z datą i godziną.\nPliki niezmienione są podpinane twardym dowiązaniem, więc historia\nzajmuje tyle miejsca, ile realnie się zmieniło.':
        'Jeder Durchlauf legt einen eigenen Ordner mit Datum und Uhrzeit an.\nUnveränderte Dateien werden per Hardlink eingebunden, daher belegt der Verlauf\nnur so viel Platz, wie sich tatsächlich geändert hat.',
    'Klaster nośnika to {cluster} — pliki zajmą {actual} zamiast {logical} (narzut {overhead}).':
        'Der Cluster des Datenträgers beträgt {cluster} — die Dateien belegen {actual} statt {logical} (Mehrbedarf {overhead}).',
    'Kliknij szablon, aby zobaczyć jego szczegóły.':
        'Klicke auf eine Vorlage, um ihre Details zu sehen.',
    'Kliknij „Podgląd zmian”, aby sprawdzić plan bez zapisywania czegokolwiek.':
        'Klicke auf „Änderungsvorschau“, um den Plan zu prüfen, ohne etwas zu schreiben.',
    'Kolor wyróżnienia':
        'Akzentfarbe',
    'Kolor wyróżnienia…':
        'Akzentfarbe…',
    'Kopia':
        'Sicherung',
    'Kopia do dokończenia':
        'Unvollständige Sicherung',
    'Kopia jest aktualna — nie ma czego zapisywać.':
        'Die Sicherung ist aktuell — es gibt nichts zu schreiben.',
    'Kopia jest zaszyfrowana — podaj hasło użyte przy jej tworzeniu.':
        'Die Sicherung ist verschlüsselt — gib das Passwort ein, mit dem sie erstellt wurde.',
    'Kopia jest zaszyfrowana — podaj hasło, aby ją przywrócić.':
        'Die Sicherung ist verschlüsselt — gib das Passwort ein, um sie wiederherzustellen.',
    'Kopia jest zaszyfrowana — podaj hasło, aby ją zweryfikować.':
        'Die Sicherung ist verschlüsselt — gib das Passwort ein, um sie zu prüfen.',
    'Kopia jest zaszyfrowana — podaj hasło.':
        'Die Sicherung ist verschlüsselt — gib das Passwort ein.',
    'Kopia lustrzana':
        'Spiegelkopie',
    'Kopia nie została uruchomiona.':
        'Die Sicherung wurde nicht gestartet.',
    'Kopia wykonana. Uruchom podgląd ponownie, aby sprawdzić stan.':
        'Sicherung abgeschlossen. Starte die Vorschau erneut, um den Stand zu prüfen.',
    'Kopia zapasowa':
        'Sicherung',
    'Kopia {folder}':
        'Sicherung von {folder}',
    'Kopia {kind} • {count} {files} • {size} • ostatnia aktualizacja {when}\nŹródła: {roots}':
        'Sicherung, {kind} • {count} {files} • {size} • zuletzt aktualisiert {when}\nQuellen: {roots}',
    'Kopiowane są wyłącznie pliki nowe i zmienione od ostatniego przebiegu.':
        'Kopiert werden nur Dateien, die seit dem letzten Durchlauf neu sind oder sich geändert haben.',
    'Kopiuje ustawienia szablonu na ekran „Kopia zapasowa”':
        'Übernimmt die Einstellungen der Vorlage auf die Seite „Sicherung“',
    'Kopię możesz sprawdzić później: ekran „Przywracanie” → „Sprawdź kopię”. Najlepiej po ponownym podłączeniu dysku — wtedy dane są czytane z nośnika.':
        'Du kannst die Sicherung später prüfen: Seite „Wiederherstellung“ → „Sicherung prüfen“. Am besten nach erneutem Anschließen des Laufwerks — dann werden die Daten wirklich vom Datenträger gelesen.',
    'Kryptografia':
        'Kryptografie',
    'Lista podpowiadana przy tworzeniu nowej kopii.':
        'Die Liste, die beim Einrichten einer neuen Sicherung vorgeschlagen wird.',
    'Magazyn haseł: {backend}':
        'Passwortspeicher: {backend}',
    'Magazyn systemowy: {backend}':
        'Speicher des Systems: {backend}',
    'Menedżer poświadczeń Windows (DPAPI, powiązany z kontem użytkownika).':
        'Windows-Anmeldeinformationsverwaltung (DPAPI, an dein Benutzerkonto gebunden).',
    'Miejsce i układ odtwarzanych plików.':
        'Ort und Anordnung der wiederhergestellten Dateien.',
    'Motyw zmieniony na {theme}.':
        'Farbschema geändert: {theme}.',
    'Motyw:':
        'Farbschema:',
    'Możesz też przeciągnąć foldery z Eksploratora Windows wprost na listę.':
        'Du kannst Ordner auch aus dem Datei-Explorer direkt auf die Liste ziehen.',
    'Można ją dokończyć — zostaną dograne tylko brakujące i zmienione pliki.':
        'Sie lässt sich abschließen — nur fehlende und geänderte Dateien werden nachgetragen.',
    'Na nośniku docelowym zajmie to ok. {size}.':
        'Auf dem Zieldatenträger belegt das ca. {size}.',
    'Nadpisywanie plików':
        'Dateien überschreiben',
    'Nadpisz istniejące pliki':
        'Überschreiben',
    'Nazwa szablonu':
        'Name der Vorlage',
    'Nazwa szablonu nie może być pusta.':
        'Der Name der Vorlage darf nicht leer sein.',
    'Nazwa szablonu zapisana.':
        'Name der Vorlage gespeichert.',
    'Nazwa szablonu:':
        'Name der Vorlage:',
    'Nie ma wersji kopii o nazwie {name} w katalogu {path}.':
        'Im Ordner {path} gibt es keine Sicherungsversion namens {name}.',
    'Nie można odczytać informacji o dysku: {error}':
        'Die Laufwerksinformationen konnten nicht gelesen werden: {error}',
    'Nie udało się uruchomić programu — brakuje biblioteki: {error}\nZainstaluj zależności poleceniem:  pip install -r requirements.txt':
        'Das Programm konnte nicht starten — eine Bibliothek fehlt: {error}\nInstalliere die Abhängigkeiten mit:  pip install -r requirements.txt',
    'Nie udało się wykonać operacji':
        'Der Vorgang konnte nicht ausgeführt werden',
    'Nie udało się zapisać hasła w magazynie systemowym.\nSzablon działa normalnie — program poprosi o hasło przy uruchomieniu.':
        'Das Passwort konnte nicht im Passwortspeicher des Systems gespeichert werden.\nDie Vorlage funktioniert trotzdem — das Programm fragt bei jedem Durchlauf nach dem Passwort.',
    'Nie udało się znaleźć wolnej nazwy dla {path}':
        'Für {path} wurde kein freier Name gefunden',
    'Nie wskazano katalogu docelowego.':
        'Es wurde kein Zielordner angegeben.',
    'Nie wskazano żadnego katalogu źródłowego.':
        'Es wurde kein Quellordner angegeben.',
    'Nie wybrano katalogu':
        'Kein Ordner gewählt',
    'Nie wybrano szablonu':
        'Keine Vorlage gewählt',
    'Nie znaleziono spisu treści kopii — program przeskanuje folder i rozpozna pliki po ich zawartości.':
        'Kein Inhaltsverzeichnis der Sicherung gefunden — das Programm scannt den Ordner und erkennt die Dateien an ihrem Inhalt.',
    'Nie znam oryginalnej lokalizacji dla {key} — wybierz inny układ przywracania.':
        'Der ursprüngliche Speicherort von {key} ist unbekannt — wähle eine andere Anordnung für die Wiederherstellung.',
    'Niedostępny — backend {backend} nie gwarantuje poufności.':
        'Nicht verfügbar — das Backend {backend} garantiert keine Vertraulichkeit.',
    'Niedostępny — brak biblioteki keyring.':
        'Nicht verfügbar — die Bibliothek keyring fehlt.',
    'Nieznany algorytm wyprowadzania klucza: {name}':
        'Unbekanntes Verfahren zur Schlüsselableitung: {name}',
    'Nowa wersja z datą':
        'Neue datierte Version',
    'Nowa wersja z datą to kopia od początku do osobnego folderu':
        'Eine neue datierte Version ist eine Sicherung von Grund auf in einen eigenen Ordner',
    'Nowa wersja z datą — kopia do nowego folderu.\nWybrana istniejąca wersja — dogrywa do niej tylko brakujące i zmienione\npliki, a pliki różniące się od źródła nadpisuje. Tak dokończysz przerwaną\nkopię albo uzupełnisz ją o dane, które powstały w trakcie jej wykonywania.':
        'Neue datierte Version — Sicherung in einen neuen Ordner.\nEine gewählte vorhandene Version — nur fehlende und geänderte Dateien werden\nnachgetragen, von der Quelle abweichende Dateien überschrieben. So schließt du eine\nunterbrochene Sicherung ab oder ergänzt sie um Daten, die währenddessen entstanden sind.',
    'Nowy szablon':
        'Neue Vorlage',
    'Nośnik docelowy ({filesystem}) nie obsługuje twardych dowiązań, więc każda wersja z datą jest pełną kopią. Te {count} niezmienionych plików zostanie powielone ({size}). Rozważ układ „kopia lustrzana” albo nośnik NTFS.':
        'Der Zieldatenträger ({filesystem}) unterstützt keine Hardlinks, daher ist jede datierte Version eine vollständige Kopie. Unveränderte Dateien, die dupliziert werden: {count} ({size}). Erwäge den Aufbau „Spiegelkopie“ oder einen NTFS-Datenträger.',
    'O programie':
        'Über das Programm',
    'Obsługiwane są wzorce w stylu Windows:\n  *.tmp          — wszystkie pliki tymczasowe\n  Thumbs.db      — konkretna nazwa\n  node_modules/* — cały folder wraz z zawartością':
        'Unterstützt werden Muster im Windows-Stil:\n  *.tmp          — alle temporären Dateien\n  Thumbs.db      — ein bestimmter Name\n  node_modules/* — ein ganzer Ordner samt Inhalt',
    'Ochrona danych':
        'Datensicherheit',
    'Odczytuje wszystkie pliki kopii i weryfikuje ich poprawność.\nNic nie zapisuje na dysku.':
        'Liest alle Dateien der Sicherung und prüft, ob sie fehlerfrei sind.\nEs wird nichts auf das Laufwerk geschrieben.',
    'Odpowiednik synchronizacji folderu. Wcześniejsze wersje plików nie są zachowywane.':
        'Entspricht der Synchronisierung eines Ordners. Frühere Versionen von Dateien werden nicht aufbewahrt.',
    'Odtwarza pliki z kopii — również z kopii zaszyfrowanej.':
        'Stellt Dateien aus einer Sicherung wieder her — auch aus einer verschlüsselten.',
    'Odtwarza pliki zgodnie z ustawieniami powyżej':
        'Stellt die Dateien gemäß den Einstellungen oben wieder her',
    'Odtwórz pełną strukturę folderów':
        'Vollständige Ordnerstruktur wiederherstellen',
    'Odtwórz pliki z istniejącej kopii':
        'Dateien aus einer vorhandenen Sicherung wiederherstellen',
    'Operacja nie powiodła się.':
        'Der Vorgang ist fehlgeschlagen.',
    'Operacja przerwana przez użytkownika.':
        'Der Vorgang wurde vom Benutzer abgebrochen.',
    'Operacja przerwana — utrwalam stan dotychczas zapisanych plików.':
        'Vorgang abgebrochen — der Stand der bisher geschriebenen Dateien wird festgehalten.',
    'Operacja w toku':
        'Vorgang läuft',
    'Operacja zakończona błędem.':
        'Der Vorgang endete mit einem Fehler.',
    'Ostatnie operacje':
        'Letzte Vorgänge',
    'Otwiera ekran przywracania z wypełnionymi ścieżkami':
        'Öffnet die Wiederherstellungsseite mit ausgefüllten Pfaden',
    'Otwiera pełny dziennik w domyślnym edytorze':
        'Öffnet das vollständige Protokoll im Standard-Editor',
    'Otwórz katalog danych':
        'Datenordner öffnen',
    'Otwórz katalog dziennika':
        'Protokollordner öffnen',
    'Otwórz okno wyboru katalogu':
        'Ordnerauswahl öffnen',
    'Otwórz plik dziennika':
        'Protokolldatei öffnen',
    'PBKDF2-HMAC-SHA256 ({count} iteracji)':
        'PBKDF2-HMAC-SHA256 ({count} Iterationen)',
    'PBKDF2-HMAC-SHA256 — {count} iteracji':
        'PBKDF2-HMAC-SHA256 — {count} Iterationen',
    'PBKDF2-HMAC-SHA256, {count} iteracji':
        'PBKDF2-HMAC-SHA256, {count} Iterationen',
    'Pełna struktura — układ jak w źródle, wewnątrz wskazanego katalogu.\nJeden folder — wygodne, gdy szukasz kilku plików.\nPierwotne lokalizacje — zapisuje pliki tam, skąd zostały pobrane.':
        'Vollständige Struktur — Anordnung wie in der Quelle, im gewählten Ordner.\nEin Ordner — praktisch, wenn du nur ein paar Dateien suchst.\nUrsprüngliche Speicherorte — schreibt die Dateien dorthin zurück, woher sie stammen.',
    'Pierwszy przebieg kopiuje wszystko i trwa najdłużej. Kolejne porównują rozmiar i datę modyfikacji, więc zwykle kończą się w kilka sekund.':
        'Der erste Durchlauf kopiert alles und dauert am längsten. Weitere vergleichen Größe und Änderungsdatum und sind daher meist in wenigen Sekunden fertig.',
    'Plan gotowy: {count} {files} do zapisania.':
        'Plan fertig: {count} {files} zu schreiben.',
    'Plik jest za krótki, by być kontenerem tego programu.':
        'Die Datei ist zu kurz, um ein Container dieses Programms zu sein.',
    'Plik skończył się wcześniej, niż deklaruje nagłówek.':
        'Die Datei endet früher, als ihr Header angibt.',
    'Plik w formacie w wersji {found}; ta wersja programu obsługuje {supported}.':
        'Die Datei hat das Format in Version {found}; diese Programmversion unterstützt {supported}.',
    'Plik wymaga Argon2id, a biblioteka argon2-cffi jest niedostępna.':
        'Die Datei erfordert Argon2id, aber die Bibliothek argon2-cffi ist nicht verfügbar.',
    'Pliki pominięte — kopia jest aktualna':
        'Übersprungene Dateien — die Sicherung ist aktuell',
    'Pliki trafią do wskazanego katalogu z zachowaniem struktury folderów.':
        'Die Dateien kommen in den gewählten Ordner, die Ordnerstruktur bleibt erhalten.',
    'Pliki wrócą dokładnie tam, skąd pochodzą. Katalog docelowy zostanie zignorowany.':
        'Die Dateien kehren genau dorthin zurück, woher sie stammen. Der Zielordner wird ignoriert.',
    'Pliki zmienione od ostatniego przebiegu':
        'Seit dem letzten Durchlauf geänderte Dateien',
    'Pliki zostaną zapisane dokładnie tam, skąd pochodzą.\n\nKonflikty nazw: {collision}.\n\nCzy kontynuować?':
        'Die Dateien werden genau dorthin geschrieben, woher sie stammen.\n\nNamenskonflikte: {collision}.\n\nFortfahren?',
    'Pliki, których jeszcze nie ma w kopii':
        'Dateien, die noch nicht in der Sicherung sind',
    'Po uzupełnieniu istniejącej wersji jej katalog nazywa się np.\n  2026-09-17_@687--2026-09-24_@921\nczyli: data utworzenia kopii i data ostatniego uzupełnienia.\n\nData utworzenia zostaje z przodu, więc katalogi nadal układają się\nchronologicznie. Widać to w Eksploratorze bez uruchamiania programu.':
        'Nach dem Ergänzen einer vorhandenen Version heißt ihr Ordner z. B.\n  2026-09-17_@687--2026-09-24_@921\nalso: Erstellungsdatum der Sicherung und Datum der letzten Ergänzung.\n\nDas Erstellungsdatum bleibt vorne, daher sortieren sich die Ordner weiterhin\nchronologisch. Das siehst du im Datei-Explorer, ohne das Programm zu starten.',
    'Po wykonaniu kopii zostanie mało wolnego miejsca ({free}).':
        'Nach der Sicherung bleibt wenig freier Platz ({free}).',
    'Po zakończeniu kopii program ponownie skanuje źródło i dogrywa do tej samej\nwersji pliki, które w międzyczasie powstały lub się zmieniły.\nPrzydatne, gdy pracujesz na danych w trakcie wielogodzinnej kopii.\nPlik zmieniony w trakcie własnego kopiowania nigdy nie jest uznawany za zapisany.':
        'Nach der Sicherung scannt das Programm die Quelle erneut und trägt in dieselbe\nVersion Dateien nach, die inzwischen entstanden sind oder sich geändert haben.\nNützlich, wenn du während einer stundenlangen Sicherung mit den Daten arbeitest.\nEine Datei, die sich während ihres eigenen Kopierens ändert, gilt nie als geschrieben.',
    'Poczekaj na zakończenie bieżącej operacji.':
        'Warte, bis der laufende Vorgang abgeschlossen ist.',
    'Podaj hasło dla szablonu „{name}”:':
        'Gib das Passwort für die Vorlage „{name}“ ein:',
    'Podaj hasło — bez niego nie można zaszyfrować kopii.':
        'Gib ein Passwort ein — ohne Passwort lässt sich die Sicherung nicht verschlüsseln.',
    'Podane hasło nie pasuje do plików zapisanych wcześniej w tej kopii. Wznowienie z innym hasłem zostawiłoby w jednej kopii pliki pod dwoma hasłami. Podaj hasło użyte przy poprzednim przebiegu albo utwórz kopię w nowym katalogu.':
        'Das eingegebene Passwort passt nicht zu den Dateien, die zuvor in diese Sicherung geschrieben wurden. Ein Fortsetzen mit einem anderen Passwort hinterließe in einer Sicherung Dateien unter zwei Passwörtern. Gib das Passwort des vorherigen Durchlaufs ein oder lege die Sicherung in einem neuen Ordner an.',
    'Podgląd zmian':
        'Änderungsvorschau',
    'Pokazuje folder z plikami dziennika':
        'Zeigt den Ordner mit den Protokolldateien',
    'Pokazuje folder z ustawieniami i szablonami':
        'Zeigt den Ordner mit Einstellungen und Vorlagen',
    'Pokaż / ukryj wpisane hasło':
        'Eingegebenes Passwort anzeigen / verbergen',
    'Pomiń istniejące pliki':
        'Überspringen',
    'Potwierdź usuwanie':
        'Löschen bestätigen',
    'Powtórz hasło':
        'Passwort wiederholen',
    'Program nie mógł się uruchomić:\n\n{error}\n\nSzczegóły zapisano w dzienniku aplikacji.':
        'Das Programm konnte nicht starten:\n\n{error}\n\nDie Details wurden im Protokoll des Programms gespeichert.',
    'Program nie wie, czy ta kopia została dokończona. Uzupełnienie jej dogra tylko brakujące i zmienione pliki, a tego, co już jest zapisane, nie kopiuje ponownie.':
        'Das Programm weiß nicht, ob diese Sicherung abgeschlossen wurde. Beim Ergänzen werden nur fehlende und geänderte Dateien nachgetragen; was bereits geschrieben ist, wird nicht erneut kopiert.',
    'Program sam wykryje, czy kopia jest zaszyfrowana.':
        'Das Programm erkennt selbst, ob die Sicherung verschlüsselt ist.',
    'Przebieg operacji i diagnostyka':
        'Ablauf der Vorgänge und Diagnose',
    'Przebieg operacji na żywo. Pełna historia trafia do pliku.':
        'Der laufende Vorgang in Echtzeit. Der vollständige Verlauf wird in eine Datei geschrieben.',
    'Przebieg uzupełniający: {error}':
        'Nachsicherung: {error}',
    'Przeciętne':
        'Mittel',
    'Przerwano liczenie sumy kontrolnej.':
        'Berechnung der Prüfsumme abgebrochen.',
    'Przerwano skanowanie.':
        'Scan abgebrochen.',
    'Przerwano. Zapisano {count} {files} ({size}).':
        'Abgebrochen. {count} {files} geschrieben ({size}).',
    'Przerwij':
        'Abbrechen',
    'Przerywanie operacji…':
        'Vorgang wird abgebrochen…',
    'Przerywanie — zapisuję spis treści kopii, nie wyłączaj komputera…':
        'Abbruch — das Inhaltsverzeichnis der Sicherung wird geschrieben, schalte den Computer nicht aus…',
    'Przeskanowano {count} {files}.':
        '{count} {files} gescannt.',
    'Przygotowanie…':
        'Vorbereitung…',
    'Przywracanie':
        'Wiederherstellung',
    'Przywracanie do pierwotnych lokalizacji':
        'Wiederherstellung an den ursprünglichen Speicherorten',
    'Przywracanie przerwane.':
        'Wiederherstellung abgebrochen.',
    'Przywracanie {count} {files} ({size})…':
        'Wiederherstellung von {count} {files} ({size})…',
    'Przywróć do pierwotnych lokalizacji':
        'An den ursprünglichen Speicherorten wiederherstellen',
    'Przywróć domyślne':
        'Standard wiederherstellen',
    'Przywróć fabryczne':
        'Eingebaute Liste wiederherstellen',
    'Przywróć pliki':
        'Dateien wiederherstellen',
    'Przywróć z tej kopii':
        'Aus dieser Sicherung wiederherstellen',
    'Pusta nazwa':
        'Leerer Name',
    'Równoległe operacje:':
        'Parallele Vorgänge:',
    'Skanowanie plików źródłowych…':
        'Quelldateien werden gescannt…',
    'Skrót z dziennika — pełny zapis znajdziesz w zakładce „Dziennik”.':
        'Auszug aus dem Protokoll — die vollständige Aufzeichnung findest du auf der Seite „Protokoll“.',
    'Skąd przywracamy':
        'Woher wiederhergestellt wird',
    'Sprawdzam, co zmieniło się w źródle w trakcie kopii (przebieg uzupełniający {attempt} z {passes})…':
        'Es wird geprüft, was sich während der Sicherung in der Quelle geändert hat (Nachsicherung {attempt} von {passes})…',
    'Sprawdzam, czy hasło zgadza się z hasłem wcześniej zapisanych plików…':
        'Es wird geprüft, ob das Passwort zu den zuvor geschriebenen Dateien passt…',
    'Sprawdzam, czy w katalogu docelowym jest kopia do dokończenia…':
        'Es wird geprüft, ob im Zielordner eine unvollständige Sicherung liegt…',
    'Sprawdź hasło':
        'Passwort prüfen',
    'Sprawdź kopię':
        'Sicherung prüfen',
    'Szablon przechowuje foldery, opcje i wykluczenia. Hasło nigdy nie trafia do szablonu — jest przechowywane w Menedżerze poświadczeń Windows albo wpisywane przy każdym uruchomieniu.':
        'Eine Vorlage enthält Ordner, Optionen und Ausschlüsse. Das Passwort kommt nie in die Vorlage — es liegt in der Windows-Anmeldeinformationsverwaltung oder wird bei jedem Durchlauf eingegeben.',
    'Szablon usunięty.':
        'Vorlage gelöscht.',
    'Szablon „{name}”':
        'Vorlage „{name}“',
    'Szablon „{name}” już istnieje.\n\nZastąpić go bieżącymi ustawieniami z formularza?':
        'Die Vorlage „{name}“ existiert bereits.\n\nMit den aktuellen Einstellungen aus dem Formular ersetzen?',
    'Szablon „{name}” zostanie usunięty.\n\nPliki kopii zapasowej pozostaną nienaruszone.':
        'Die Vorlage „{name}“ wird gelöscht.\n\nDie Sicherungsdateien bleiben unangetastet.',
    'Szablony':
        'Vorlagen',
    'Szablony: {count}\nSzyfrowanie: AES-256-GCM\nKlucz: {kdf}':
        'Vorlagen: {count}\nVerschlüsselung: AES-256-GCM\nSchlüssel: {kdf}',
    'Szyfrowanie i kontrola poprawności zapisu.':
        'Verschlüsselung und Prüfung der geschriebenen Daten.',
    'Szyfrowanie: AES-256-GCM (uwierzytelnione)\nWyprowadzanie klucza: {kdf}':
        'Verschlüsselung: AES-256-GCM (authentifiziert)\nSchlüsselableitung: {kdf}',
    'Szyfruj kopię (AES-256-GCM)':
        'Sicherung verschlüsseln (AES-256-GCM)',
    'Słabe':
        'Schwach',
    'Ta kopia nie jest zaszyfrowana — hasło nie jest potrzebne.':
        'Diese Sicherung ist nicht verschlüsselt — es wird kein Passwort benötigt.',
    'Ten folder jest już na liście.':
        'Dieser Ordner steht bereits in der Liste.',
    'To nie jest plik zaszyfrowany przez ten program.':
        'Diese Datei wurde nicht von diesem Programm verschlüsselt.',
    'Trwa inna operacja — poczekaj na jej zakończenie.':
        'Ein anderer Vorgang läuft — warte, bis er abgeschlossen ist.',
    'Trwa operacja':
        'Vorgang läuft',
    'Trwa operacja na plikach. Zamknięcie programu ją przerwie.\n\nPliki zapisane do tej chwili zostaną zachowane, a kopię będzie można później dokończyć.\n\nZamknąć mimo to?':
        'Ein Dateivorgang läuft. Wenn du das Programm schließt, wird er abgebrochen.\n\nDie bis jetzt geschriebenen Dateien bleiben erhalten, und die Sicherung lässt sich später abschließen.\n\nTrotzdem schließen?',
    'Trwa: {description}…':
        'Läuft: {description}…',
    'Tryb dokładny — licz sumę kontrolną każdego pliku':
        'Gründlicher Modus — Prüfsumme jeder Datei berechnen',
    'Układ kopii':
        'Aufbau der Sicherung',
    'Układ plików:':
        'Anordnung der Dateien:',
    'Uruchom kopię':
        'Sicherung starten',
    'Ustawienia':
        'Einstellungen',
    'Usunąć szablon?':
        'Vorlage löschen?',
    'Usuwa pozycję z listy. Nie kasuje żadnych plików.':
        'Entfernt den Eintrag aus der Liste. Es werden keine Dateien gelöscht.',
    'Usuwa szablon. Nie kasuje żadnych plików kopii.':
        'Löscht die Vorlage. Es werden keine Sicherungsdateien gelöscht.',
    'Usuwaj z kopii pliki skasowane w źródle':
        'In der Quelle gelöschte Dateien aus der Sicherung entfernen',
    'Usuń':
        'Löschen',
    'Usuń zaznaczone':
        'Ausgewählte entfernen',
    'Uszkodzony nagłówek pliku.':
        'Der Header der Datei ist beschädigt.',
    'Utwórz lub zaktualizuj kopię wybranych folderów':
        'Sicherung ausgewählter Ordner erstellen oder aktualisieren',
    'Utwórz nową wersję':
        'Neue Version erstellen',
    'Uzupełnienie istniejącej wersji nie kopiuje ponownie tego, co już w niej jest — dokończysz przerwaną kopię bez tworzenia kolejnej pełnej wersji.':
        'Das Ergänzen einer vorhandenen Version kopiert nicht erneut, was schon darin ist — so schließt du eine unterbrochene Sicherung ab, ohne eine weitere vollständige Version anzulegen.',
    'Uzupełnij tę wersję':
        'Diese Version ergänzen',
    'Uzupełnij: {version} • {labels}':
        'Ergänzen: {version} • {labels}',
    'W katalogu docelowym jest kopia tych samych folderów zapisana starszą wersją programu:':
        'Im Zielordner liegt eine Sicherung derselben Ordner, die mit einer älteren Programmversion geschrieben wurde:',
    'W katalogu docelowym jest niedokończona kopia tych samych folderów:':
        'Im Zielordner liegt eine unvollständige Sicherung derselben Ordner:',
    'W tym katalogu nie ma spisu treści kopii — nie ma z czym porównać plików.':
        'In diesem Ordner gibt es kein Inhaltsverzeichnis der Sicherung — es gibt nichts, womit sich die Dateien vergleichen ließen.',
    'Wczytaj do formularza':
        'Ins Formular laden',
    'Wczytano manifest kopii: {count} {files}.':
        'Manifest der Sicherung geladen: {count} {files}.',
    'Wczytano szablon „{name}” do formularza.':
        'Vorlage „{name}“ ins Formular geladen.',
    'Wersja kopii nosi teraz nazwę {name}.':
        'Die Sicherungsversion heißt jetzt {name}.',
    'Wersja, licencja i użyta kryptografia':
        'Version, Lizenz und verwendete Kryptografie',
    'Weryfikacja kopii':
        'Prüfung der Sicherung',
    'Weryfikacja nie powiodła się: nieprawidłowe hasło lub uszkodzony plik.':
        'Prüfung fehlgeschlagen: falsches Passwort oder beschädigte Datei.',
    'Weryfikacja po zapisie nie powiodła się — zapisane dane różnią się od źródła.':
        'Die Prüfung nach dem Schreiben ist fehlgeschlagen — die geschriebenen Daten weichen von der Quelle ab.',
    'Weryfikacja {count} {files} ({size}), {threads} równolegle…':
        'Prüfung von {count} {files} ({size}), {threads} parallel…',
    'Weryfikuj natychmiast po zapisie (spowalnia kopię)':
        'Sofort nach dem Schreiben prüfen (verlangsamt die Sicherung)',
    'Wolne miejsce: {free} z {total}':
        'Freier Platz: {free} von {total}',
    'Wolniejszy, ale wykrywa zmiany, które nie zmieniły rozmiaru ani daty\n(np. po przywróceniu pliku z innego nośnika).':
        'Langsamer, erkennt aber Änderungen, die weder Größe noch Datum verändert haben\n(z. B. nachdem eine Datei von einem anderen Datenträger wiederhergestellt wurde).',
    'Wpis {key} w spisie treści kopii wskazuje poza katalog docelowy — pomijam go.':
        'Der Eintrag {key} im Inhaltsverzeichnis der Sicherung zeigt aus dem Zielordner hinaus — er wird übersprungen.',
    'Wraca do listy wbudowanej w program':
        'Kehrt zur im Programm eingebauten Liste zurück',
    'Wskaż folder kopii, aby zobaczyć jej zawartość.':
        'Wähle den Sicherungsordner, um den Inhalt der Sicherung zu sehen.',
    'Wskaż folder kopii.':
        'Wähle den Sicherungsordner.',
    'Wskaż foldery objęte kopią. Podfoldery są uwzględniane automatycznie.':
        'Wähle die Ordner, die gesichert werden sollen. Unterordner werden automatisch einbezogen.',
    'Wskaż katalog docelowy kopii.':
        'Wähle den Zielordner der Sicherung.',
    'Wskaż katalog docelowy.':
        'Wähle den Zielordner.',
    'Wstawia zalecaną listę wykluczeń':
        'Fügt die empfohlene Liste von Ausschlüssen ein',
    'Wszystkie pliki wylądują bezpośrednio w katalogu docelowym, bez podfolderów.':
        'Alle Dateien landen direkt im Zielordner, ohne Unterordner.',
    'Wszystko do jednego folderu':
        'Alles in einen Ordner',
    'Wybierz folder do kopii':
        'Ordner zum Sichern wählen',
    'Wybierz folder kopii':
        'Sicherungsordner wählen',
    'Wybierz katalog':
        'Ordner wählen',
    'Wybierz katalog docelowy':
        'Zielordner wählen',
    'Wybierz katalog docelowy kopii':
        'Zielordner der Sicherung wählen',
    'Wybierz katalog, aby zobaczyć dostępne miejsce.':
        'Wähle einen Ordner, um den verfügbaren Platz zu sehen.',
    'Wybierz kolejny folder do kopii':
        'Weiteren Ordner zum Sichern wählen',
    'Wybierz szablon z listy.':
        'Wähle eine Vorlage aus der Liste.',
    'Wybierz…':
        'Wählen…',
    'Wybrano nadpisywanie istniejących plików. Ich obecna zawartość zostanie bezpowrotnie zastąpiona.\n\nCzy kontynuować?':
        'Du hast das Überschreiben vorhandener Dateien gewählt. Ihr jetziger Inhalt wird unwiderruflich ersetzt.\n\nFortfahren?',
    'Wyczyść widok':
        'Ansicht leeren',
    'Wygląd':
        'Darstellung',
    'Wygląd, wykluczenia domyślne i informacje o środowisku.':
        'Darstellung, Standard-Ausschlüsse und Angaben zur Umgebung.',
    'Wygląd, wykluczenia i magazyn haseł':
        'Darstellung, Ausschlüsse und Passwortspeicher',
    'Wykluczenia':
        'Ausschlüsse',
    'Wykonuje kopię według tego szablonu':
        'Führt die Sicherung nach dieser Vorlage aus',
    'Wykonuje kopię zgodnie z powyższymi ustawieniami':
        'Führt die Sicherung mit den Einstellungen oben aus',
    'Wymagane wyłącznie dla kopii zaszyfrowanych.':
        'Nur für verschlüsselte Sicherungen erforderlich.',
    'Wzorce plików i folderów pomijanych w kopii — po jednym w wierszu.':
        'Muster für Dateien und Ordner, die nicht gesichert werden — eines pro Zeile.',
    'Włączono szyfrowanie, ale nie podano hasła.':
        'Die Verschlüsselung ist eingeschaltet, aber es wurde kein Passwort angegeben.',
    'Włączono usuwanie z kopii plików skasowanych w źródle.\n\nPliki usunięte w źródle stracą swoją jedyną kopię zapasową. Czy na pewno kontynuować?':
        'Das Entfernen von in der Quelle gelöschten Dateien aus der Sicherung ist eingeschaltet.\n\nIn der Quelle gelöschte Dateien verlieren ihre einzige Sicherungskopie. Wirklich fortfahren?',
    'Za mało miejsca w katalogu docelowym. Potrzeba ok. {needed}, dostępne {free}.':
        'Nicht genug Platz im Zielordner. Benötigt werden ca. {needed}, verfügbar sind {free}.',
    'Zabezpieczenie przed literówką — hasła nie da się odzyskać.':
        'Schutz vor Tippfehlern — das Passwort lässt sich nicht wiederherstellen.',
    'Zachowaj oba — dopisz numer do nazwy':
        'Beide behalten — durchnummerieren',
    'Zakończono z błędami ({errors}). Zapisano {count} {files}.':
        'Mit Fehlern beendet ({errors}). {count} {files} geschrieben.',
    'Zakończono.':
        'Abgeschlossen.',
    'Zapamiętaj hasło w Menedżerze poświadczeń Windows':
        'Passwort in der Windows-Anmeldeinformationsverwaltung speichern',
    'Zapamiętuje te ustawienia do ponownego użycia':
        'Speichert diese Einstellungen zur erneuten Verwendung',
    'Zapis bieżącej sesji':
        'Aufzeichnung der aktuellen Sitzung',
    'Zapisane konfiguracje do ponownego użycia':
        'Gespeicherte Konfigurationen zur erneuten Verwendung',
    'Zapisane konfiguracje — uruchamiasz je jednym kliknięciem.':
        'Gespeicherte Konfigurationen — du startest sie mit einem Klick.',
    'Zapisane szablony':
        'Gespeicherte Vorlagen',
    'Zapisano szablon „{name}”.':
        'Vorlage „{name}“ gespeichert.',
    'Zapisuje listę jako domyślną':
        'Speichert die Liste als Standard',
    'Zapisuje nową nazwę szablonu':
        'Speichert den neuen Namen der Vorlage',
    'Zapisywanie {count} {files} ({size}), {workers} równolegle':
        'Schreiben von {count} {files} ({size}), {workers} parallel',
    'Zapisz':
        'Speichern',
    'Zapisz do:':
        'Schreiben in:',
    'Zapisz jako szablon':
        'Als Vorlage speichern',
    'Zapisz nazwę':
        'Namen speichern',
    'Zapisz szablon':
        'Vorlage speichern',
    'Zastąpić szablon?':
        'Vorlage ersetzen?',
    'Zatrzymuje operację. Pliki już zapisane pozostają nienaruszone.':
        'Bricht den Vorgang ab. Bereits geschriebene Dateien bleiben unangetastet.',
    'Zaznacz szablon na liście.':
        'Markiere eine Vorlage in der Liste.',
    'Zmiana języka przebudowuje okno; wypełnione ścieżki zostają.':
        'Ein Sprachwechsel baut das Fenster neu auf; eingetragene Pfade bleiben erhalten.',
    'Zmiana motywu działa natychmiast.':
        'Das Farbschema ändert sich sofort.',
    'Zmienia kolor przycisków i zaznaczeń':
        'Ändert die Farbe von Schaltflächen und Markierungen',
    'Zmień nazwę, aby łatwiej rozpoznawać szablon.':
        'Gib der Vorlage einen Namen, an dem du sie leicht erkennst.',
    'Znaleziono {count} {files}. Porównuję z poprzednią kopią…':
        '{count} {files} gefunden. Vergleich mit der vorherigen Sicherung…',
    'automatycznie':
        'automatisch',
    'bez zmian':
        'unverändert',
    'brak (biblioteka keyring niezainstalowana)':
        'keiner (Bibliothek keyring nicht installiert)',
    'brak danych':
        'keine Angaben',
    'brak pliku w kopii':
        'Datei fehlt in der Sicherung',
    'do zapisania':
        'zu schreiben',
    'istniejąca kopia: {count} {files}, ostatnio {when}':
        'vorhandene Sicherung: {count} {files}, zuletzt {when}',
    'jeszcze nie uruchamiany':
        'noch nie ausgeführt',
    'kompletna':
        'vollständig',
    'kopia lustrzana':
        'Spiegelkopie',
    'kopia zapasowa':
        'Sicherung',
    'nie':
        'nein',
    'niedokończona':
        'unvollständig',
    'niedokończona — brakuje ok. {count} {files} ({size})':
        'unvollständig — fehlend: ca. {count} {files} ({size})',
    'niezaszyfrowana':
        'unverschlüsselt',
    'nieznany format manifestu':
        'unbekanntes Manifestformat',
    'nowych plików':
        'neue Dateien',
    'np. C:\\Odzyskane':
        'z. B. C:\\Wiederhergestellt',
    'np. E:\\Kopie zapasowe':
        'z. B. E:\\Sicherungen',
    'plik':
        'Datei',
    'plik stanu jest za krótki':
        'die Statusdatei ist zu kurz',
    'plik stanu w wersji {found}, obsługiwana: {supported}':
        'Statusdatei in Version {found}, unterstützt: {supported}',
    'pliki':
        'Dateien',
    'plików':
        'Dateien',
    'podgląd kopii':
        'Sicherungsvorschau',
    'pozostaną w kopii':
        'sie bleiben in der Sicherung',
    'rozmiar w kopii {actual} B zamiast {expected} B':
        'Größe in der Sicherung {actual} B statt {expected} B',
    'sprawdzanie kopii':
        'Prüfung der Sicherung',
    'stan nieznany (zapisana starszą wersją programu)':
        'Status unbekannt (mit einer älteren Programmversion geschrieben)',
    'suma kontrolna manifestu się nie zgadza':
        'die Prüfsumme des Manifests stimmt nicht',
    'suma kontrolna się nie zgadza — plik uszkodzony':
        'die Prüfsumme stimmt nicht — die Datei ist beschädigt',
    'szablon {name}':
        'Vorlage {name}',
    'tak':
        'ja',
    'ten system plików':
        'dieses Dateisystem',
    'wersja {version}':
        'Version {version}',
    'wersje z datą':
        'datierte Versionen',
    'weryfikacja':
        'Prüfung',
    'wyłączona':
        'aus',
    'zaszyfrowana (AES-256-GCM)':
        'verschlüsselt (AES-256-GCM)',
    'zawartość różni się od pliku źródłowego':
        'der Inhalt weicht von der Quelldatei ab',
    'zawartość różni się od sumy kontrolnej zapisanej podczas kopii':
        'der Inhalt weicht von der bei der Sicherung gespeicherten Prüfsumme ab',
    'zmienionych':
        'geändert',
    'zostaną usunięte z kopii':
        'sie werden aus der Sicherung entfernt',
    '{done} z {total} • {speed}/s{eta}':
        '{done} von {total} • {speed}/s{eta}',
    '{done} • {speed}/s':
        '{done} • {speed}/s',
    '{hours} h {minutes} min':
        '{hours} h {minutes} min',
    '{label}: {count} {files}':
        '{label}: {count} {files}',
    '{message}\n\nSzczegóły techniczne znajdziesz w zakładce „Dziennik”.':
        '{message}\n\nTechnische Details findest du auf der Seite „Protokoll“.',
    '{minutes} min {seconds} s':
        '{minutes} min {seconds} s',
    '{name}: nie można odczytać ({error})':
        '{name}: kann nicht gelesen werden ({error})',
    '{seconds} s':
        '{seconds} s',
    '{summary}\n\nProblemy:\n{problems}\n\nPełna lista znajduje się w zakładce „Dziennik”.':
        '{summary}\n\nProbleme:\n{problems}\n\nDie vollständige Liste findest du auf der Seite „Protokoll“.',
    '{summary}{notes}\n\nPliki zapisane przed przerwaniem są kompletne i zostały odnotowane w spisie treści kopii.\n\nAby dokończyć kopię, uruchom ją ponownie — program zaproponuje uzupełnienie tej wersji zamiast tworzenia nowej.':
        '{summary}{notes}\n\nDie vor dem Abbruch geschriebenen Dateien sind vollständig und im Inhaltsverzeichnis der Sicherung erfasst.\n\nUm die Sicherung abzuschließen, starte sie erneut — das Programm schlägt dann vor, diese Version zu ergänzen, statt eine neue anzulegen.',
    '{title} — gotowe':
        '{title} — fertig',
    '{title} — przerwano':
        '{title} — abgebrochen',
    '{title} — zakończono z błędami':
        '{title} — mit Fehlern beendet',
    '{when}  •  {action}  •  {count} {files}':
        '{when}  •  {action}  •  {count} {files}',
    'Łączny rozmiar danych do przesłania':
        'Gesamtgröße der zu übertragenden Daten',
    'Środowisko':
        'Umgebung',
    'Źródła: {sources}\nCel: {destination}\nUkład: {structure} • Szyfrowanie: {encrypt} • Weryfikacja: {verify} • Dogrywka: {catchup} • Równolegle: {workers} • Data uzupełnienia w nazwie: {stamp}\nUtworzony: {created} • Ostatni przebieg: {last}':
        'Quellen: {sources}\nZiel: {destination}\nAufbau: {structure} • Verschlüsselung: {encrypt} • Prüfung: {verify} • Nachsicherung: {catchup} • Parallel: {workers} • Ergänzungsdatum im Namen: {stamp}\nErstellt: {created} • Letzter Durchlauf: {last}',
    'Źródło nie zmieniło się w trakcie kopii — nie ma czego uzupełniać.':
        'Die Quelle hat sich während der Sicherung nicht geändert — es gibt nichts nachzusichern.',
    '—':
        '—',
    '• Kopia przyrostowa — zapisywane są wyłącznie pliki nowe i zmienione.\n  Porównanie opiera się na spisie treści kopii, rozmiarze i dacie modyfikacji;\n  przy różnicy liczona jest suma kontrolna SHA-256.\n\n• Wersje z datą — każdy przebieg tworzy kompletny folder z datą, a pliki\n  niezmienione są podpinane twardym dowiązaniem, więc nie zajmują miejsca dwa razy.\n\n• Weryfikacja po zapisie — zapisany plik jest odczytywany z powrotem\n  i porównywany ze źródłem.\n\n• Odporność na przerwania — pliki powstają pod nazwą tymczasową i są\n  podmieniane dopiero po pełnym zapisie.':
        '• Inkrementelle Sicherung — geschrieben werden nur neue und geänderte Dateien.\n  Der Vergleich stützt sich auf das Inhaltsverzeichnis der Sicherung, Größe und Änderungsdatum;\n  bei Abweichungen wird eine SHA-256-Prüfsumme berechnet.\n\n• Datierte Versionen — jeder Durchlauf legt einen vollständigen datierten Ordner an, und unveränderte\n  Dateien werden per Hardlink eingebunden, sodass sie nie doppelt Platz belegen.\n\n• Prüfung nach dem Schreiben — die geschriebene Datei wird zurückgelesen\n  und mit der Quelle verglichen.\n\n• Robust bei Unterbrechungen — Dateien entstehen unter einem temporären Namen und\n  ersetzen das Original erst, wenn sie vollständig geschrieben sind.',
    '• Szyfr: AES-256 w trybie GCM (szyfrowanie z uwierzytelnieniem).\n• Wyprowadzanie klucza z hasła: {kdf}.\n• Nagłówek każdego pliku jest uwierzytelniony jako AAD — podmiana parametrów\n  unieważnia tag.\n• Każdy plik dostaje losowy, niepowtarzalny nonce.\n• Odszyfrowany plik powstaje dopiero po pomyślnej weryfikacji tagu.\n• Hasła nie są zapisywane w plikach programu. Opcjonalnie trafiają do\n  Menedżera poświadczeń Windows.':
        '• Chiffre: AES-256 im GCM-Modus (authentifizierte Verschlüsselung).\n• Schlüsselableitung aus dem Passwort: {kdf}.\n• Der Header jeder Datei ist als AAD authentifiziert — eine Änderung der Parameter\n  macht das Authentifizierungs-Tag ungültig.\n• Jede Datei erhält eine zufällige, einmalige Nonce.\n• Eine entschlüsselte Datei entsteht erst nach erfolgreicher Prüfung des Authentifizierungs-Tags.\n• Passwörter werden nicht in den Dateien des Programms gespeichert. Optional kommen sie in die\n  Windows-Anmeldeinformationsverwaltung.',
    'Bez hasła nie da się odczytać ani jednego pliku z kopii.':
        'Ohne das Passwort lässt sich keine einzige Datei der Sicherung lesen.',
    'Co chcesz chronić?':
        'Was möchtest du schützen?',
    'Co chcesz teraz zrobić?':
        'Was möchtest du jetzt tun?',
    'Czyta kopię z nośnika i porównuje ją z zapisanymi sumami kontrolnymi.':
        'Liest die Sicherung vom Datenträger und vergleicht sie mit den gespeicherten Prüfsummen.',
    'Dalej':
        'Weiter',
    'Dokumenty i zdjęcia':
        'Dokumente und Fotos',
    'Ekran powitalny wrócisz w ustawieniach, gdy zmienisz zdanie.':
        'Den Willkommensbildschirm kannst du in den Einstellungen zurückholen, falls du es dir anders überlegst.',
    'Ekran z pytaniem, co chcesz teraz zrobić: kopia, przywracanie, sprawdzenie.':
        'Ein Bildschirm mit der Frage, was du jetzt tun möchtest: sichern, wiederherstellen oder prüfen.',
    'Foldery objęte kopią':
        'Zu sichernde Ordner',
    'Foldery z pracą. Kreator pominie katalogi, które odtwarza się jednym poleceniem (node_modules, venv, build).':
        'Ordner mit deiner Arbeit. Der Assistent lässt Ordner aus, die sich mit einem einzigen Befehl neu erzeugen lassen (node_modules, venv, build).',
    'Gdzie zapisać kopię?':
        'Wohin soll die Sicherung?',
    'Historia i szyfrowanie':
        'Verlauf und Verschlüsselung',
    'Historia zmian (zalecane)':
        'Änderungsverlauf (empfohlen)',
    'Jak bardzo chcesz się zabezpieczyć?':
        'Wie gut möchtest du dich absichern?',
    'Jak wyżej, a dodatkowo każdy plik trafia do kopii zaszyfrowany (AES-256-GCM). Potrzebne przy kopii wożonej poza dom.':
        'Wie oben, zusätzlich wird jede Datei verschlüsselt in der Sicherung abgelegt (AES-256-GCM). Sinnvoll für eine Sicherung, die das Haus verlässt.',
    'Jedna aktualna kopia':
        'Eine aktuelle Kopie',
    'Język, motyw, domyślne wykluczenia i informacje o środowisku.':
        'Sprache, Farbschema, Standard-Ausschlüsse und Angaben zur Umgebung.',
    'Katalog docelowy leży wewnątrz źródła — wybierz inny.':
        'Der Zielordner liegt innerhalb der Quelle — wähle einen anderen.',
    'Kopia powstanie w: {path}':
        'Die Sicherung entsteht in: {path}',
    'Kopia trafi do: {path}':
        'Ziel der Sicherung: {path}',
    'Kopia: {what}':
        'Sicherung: {what}',
    'Krok {number} z {total}':
        'Schritt {number} von {total}',
    'Najlepiej na innym dysku fizycznym niż ten, który chronisz — kopia obok oryginału ginie razem z nim.':
        'Am besten auf einem anderen physischen Laufwerk als dem, das du schützt — eine Sicherung neben dem Original geht mit ihm verloren.',
    'Najszybsza i najmniejsza. Kopia odpowiada temu, co masz teraz — bez historii wcześniejszych wersji.':
        'Am schnellsten und kleinsten. Die Sicherung entspricht dem, was du jetzt hast — ohne Verlauf früherer Versionen.',
    'Nie było jeszcze żadnej kopii. Zacznij od „Zrób kopię”.':
        'Es gab noch keine Sicherung. Beginne mit „Jetzt sichern“.',
    'Nie lista ustawień, tylko ich skutki.':
        'Keine Liste von Einstellungen, sondern was sie bewirken.',
    'Nie pokazuj tego ekranu przy starcie':
        'Diesen Bildschirm beim Start nicht anzeigen',
    'Nośnik docelowy':
        'Zieldatenträger',
    'Odtwarza pliki z kopii — całość albo wybrany folder.':
        'Stellt Dateien aus einer Sicherung wieder her — alles oder einen gewählten Ordner.',
    'Odśwież listę':
        'Liste aktualisieren',
    'Ostatnia kopia: {when} • {count} {files}.':
        'Letzte Sicherung: {when} • {count} {files}.',
    'Pierwszy przebieg jest najdłuższy — kolejne porównują rozmiar i datę modyfikacji, więc zwykle trwają sekundy.':
        'Der erste Durchlauf dauert am längsten — weitere vergleichen Größe und Änderungsdatum und dauern daher meist nur Sekunden.',
    'Pliki w kopii będą zaszyfrowane; bez hasła nie da się ich odczytać.':
        'Die Dateien in der Sicherung werden verschlüsselt; ohne das Passwort lassen sie sich nicht lesen.',
    'Podfoldery są uwzględniane automatycznie.':
        'Unterordner werden automatisch einbezogen.',
    'Pokazuj ekran powitalny przy starcie':
        'Willkommensbildschirm beim Start anzeigen',
    'Ponownie sprawdza podłączone nośniki':
        'Prüft die angeschlossenen Laufwerke erneut',
    'Program będzie utrzymywał jeden folder zgodny ze źródłem. Każdy kolejny przebieg dopisze tylko to, co się zmieniło.':
        'Das Programm hält einen Ordner mit der Quelle abgeglichen. Jeder weitere Durchlauf schreibt nur, was sich geändert hat.',
    'Projekty i kod':
        'Projekte und Code',
    'Przechodzi do następnego kroku':
        'Geht zum nächsten Schritt',
    'Przechodzi do pełnego okna programu':
        'Wechselt zum vollständigen Programmfenster',
    'System plików: {filesystem}, klaster {cluster}':
        'Dateisystem: {filesystem}, Cluster {cluster}',
    'Ten katalog leży wewnątrz folderu źródłowego — wybierz inny.':
        'Dieser Ordner liegt innerhalb eines Quellordners — wähle einen anderen.',
    'To dysk systemowy — kopia nie przetrwa jego awarii. Jeśli masz drugi dysk albo pendrive, wybierz jego.':
        'Das ist das Systemlaufwerk — die Sicherung übersteht seinen Ausfall nicht. Wenn du ein zweites Laufwerk oder einen USB-Stick hast, wähle lieber diesen Datenträger.',
    'To się wydarzy':
        'Das wird passieren',
    'Trzy gotowe zestawy zamiast kilkunastu przełączników.':
        'Drei fertige Varianten statt Dutzender Schalter.',
    'Twoje pliki osobiste z folderów użytkownika. Najczęstszy wybór.':
        'Deine persönlichen Dateien aus deinen Benutzerordnern. Die häufigste Wahl.',
    'Uruchamia kreator, który ustawi kopię krok po kroku':
        'Startet den Assistenten, der die Sicherung Schritt für Schritt einrichtet',
    'Nowa kopia krok po kroku…':
        'Neue Sicherung Schritt für Schritt…',
    'Ustawia kopię krok po kroku i zapisuje ją jako szablon':
        'Richtet die Sicherung Schritt für Schritt ein und speichert sie als Vorlage',
    'Ustawienia pierwszej kopii':
        'Erste Sicherung einrichten',
    'Ustawienia pierwszej kopii…':
        'Erste Sicherung einrichten…',
    'W tym katalogu jest już kopia ({count} {files}) — program ją uzupełni, a nie nadpisze.':
        'In diesem Ordner liegt bereits eine Sicherung ({count} {files}) — das Programm ergänzt sie, statt sie zu überschreiben.',
    'Wraca do poprzedniego kroku':
        'Geht zum vorherigen Schritt zurück',
    'Wskaż dowolny katalog docelowy':
        'Beliebigen Zielordner wählen',
    'Wskaż folder kopii i kliknij „Sprawdź kopię”.':
        'Wähle den Sicherungsordner und klicke auf „Sicherung prüfen“.',
    'Wstecz':
        'Zurück',
    'Wybierz':
        'Auswählen',
    'Wybierz inny folder…':
        'Anderen Ordner wählen…',
    'Wybierz to, co najbliższe. Dokładną listę folderów poprawisz niżej.':
        'Wähle, was am ehesten passt. Die genaue Ordnerliste kannst du unten anpassen.',
    'Wybrane foldery':
        'Ausgewählte Ordner',
    'Zamknij':
        'Schließen',
    'Zamyka kreator bez zapisywania':
        'Schließt den Assistenten, ohne zu speichern',
    'Zapisuje nowe i zmienione pliki. Pierwszy raz trwa najdłużej.':
        'Schreibt neue und geänderte Dateien. Das erste Mal dauert am längsten.',
    'Zapisuje szablon bez uruchamiania kopii':
        'Speichert die Vorlage, ohne die Sicherung zu starten',
    'Zapisuje szablon i od razu uruchamia kopię':
        'Speichert die Vorlage und startet sofort die Sicherung',
    'Zapisz i zrób kopię':
        'Speichern und jetzt sichern',
    'Zapisz ustawienia':
        'Einstellungen speichern',
    'Zrób kopię':
        'Jetzt sichern',
    'dysk systemowy':
        'Systemlaufwerk',
    'wolne {free} z {total}':
        '{free} von {total} frei',
    'Porównano ze źródłem: {source}; tylko z sumą kontrolną (źródło zmieniło się albo jest niedostępne): {checksum}.':
        'Mit der Quelle verglichen: {source}; nur mit der Prüfsumme (Quelle geändert oder nicht verfügbar): {checksum}.',
    'Przywraca losową próbkę plików do katalogu tymczasowego i porównuje je ze źródłem.\nSprawdza całą drogę odzyskiwania, a trwa minuty. Nic nie zostaje na dysku.':
        'Stellt eine zufällige Stichprobe von Dateien in einem temporären Ordner wieder her und vergleicht sie mit der Quelle.\nPrüft den gesamten Wiederherstellungsweg und dauert nur Minuten. Auf dem Laufwerk bleibt nichts zurück.',
    'Próbne przywrócenie':
        'Probewiederherstellung',
    'W kopii nie ma plików, które dałoby się sprawdzić próbnie.':
        'Die Sicherung enthält keine Dateien, die sich per Probewiederherstellung prüfen ließen.',
    'przywrócony plik różni się od pliku źródłowego':
        'die wiederhergestellte Datei weicht von der Quelldatei ab',
    'przywrócony plik różni się od sumy kontrolnej zapisanej podczas kopii':
        'die wiederhergestellte Datei weicht von der bei der Sicherung gespeicherten Prüfsumme ab',
    'próbne przywrócenie':
        'Probewiederherstellung',
    '(brak zapisanych szablonów)':
        '(keine gespeicherten Vorlagen)',
    'Codziennie o godzinie':
        'Täglich zu fester Uhrzeit',
    'Codziennie o wybranej godzinie (zalecane)':
        'Täglich zu einer gewählten Uhrzeit (empfohlen)',
    'Dla dysku USB podłączanego od czasu do czasu. Najwyżej jedna kopia na 12 godzin.':
        'Für ein USB-Laufwerk, das du ab und zu anschließt. Höchstens eine Sicherung alle 12 Stunden.',
    'Dostępne w zainstalowanej wersji programu (plik EXE).':
        'Verfügbar in der installierten Version des Programms (EXE-Datei).',
    'Godzina kopii codziennej (czas tego komputera).':
        'Uhrzeit der täglichen Sicherung (Zeit dieses Computers).',
    'Harmonogram działa wtedy, gdy działa program — także ukryty przy zegarze.':
        'Der Zeitplan arbeitet, solange das Programm läuft — auch nur als Symbol neben der Uhr.',
    'Harmonogram nie uruchamia kopii, dopóki tego nie odznaczysz. Ręczne kopie działają.':
        'Der Zeitplan startet keine Sicherungen, bis du das Häkchen wieder entfernst. Manuelle Sicherungen funktionieren weiterhin.',
    'Harmonogram szablonu „{name}” zapisany.':
        'Zeitplan der Vorlage „{name}“ gespeichert.',
    'Harmonogram:':
        'Zeitplan:',
    'Jeśli komputer będzie wtedy wyłączony, kopia ruszy po jego włączeniu.':
        'Ist der Computer zu dieser Zeit aus, startet die Sicherung nach dem Einschalten.',
    'Kiedy kopia z tego szablonu ma ruszać sama.':
        'Wann die Sicherung dieser Vorlage von selbst starten soll.',
    'Kiedy robić kopię?':
        'Wann soll gesichert werden?',
    'Kopia będzie robiona codziennie o {time}; termin przegapiony przy wyłączonym komputerze program nadrobi po jego włączeniu.':
        'Die Sicherung läuft täglich um {time}; einen Termin, der bei ausgeschaltetem Computer verpasst wurde, holt das Programm nach dem Einschalten nach.',
    'Kopia planowa nie powiodła się':
        'Geplante Sicherung fehlgeschlagen',
    'Kopia rusza tylko wtedy, gdy ją uruchomisz.':
        'Die Sicherung läuft nur, wenn du sie selbst startest.',
    'Kopia ruszy po podłączeniu dysku docelowego (najwyżej raz na 12 godzin).':
        'Die Sicherung startet, sobald das Ziellaufwerk angeschlossen wird (höchstens einmal alle 12 Stunden).',
    'Kopia ruszy po podłączeniu dysku docelowego — najwyżej raz na 12 godzin.':
        'Die Sicherung startet, sobald das Ziellaufwerk angeschlossen wird — höchstens einmal alle 12 Stunden.',
    'Kopia sprzed miesiąca nie chroni tego, co zmieniło się od tamtej pory.':
        'Eine Sicherung von vor einem Monat schützt nicht, was sich seitdem geändert hat.',
    'Kopia „{name}” czeka':
        'Sicherung „{name}“ ist überfällig',
    'Kopia „{name}” nie ruszyła':
        'Sicherung „{name}“ wurde nicht gestartet',
    'Kopie planowe działają, gdy działa program (także ukryty przy zegarze).':
        'Geplante Sicherungen laufen, solange das Programm läuft (auch nur als Symbol neben der Uhr).',
    'Kopie planowe działają, gdy działa program: po zamknięciu okna zostaje ikona przy zegarze, a przy logowaniu do Windows program uruchamia się w tle.':
        'Geplante Sicherungen laufen, solange das Programm läuft: Nach dem Schließen des Fensters bleibt ein Symbol neben der Uhr, und bei der Anmeldung bei Windows startet das Programm im Hintergrund.',
    'Kopie planowe i praca w tle':
        'Geplante Sicherungen und Hintergrundbetrieb',
    'Kopie planowe wykonają się o czasie. Program zamkniesz z menu ikony przy zegarze.':
        'Geplante Sicherungen laufen pünktlich. Beenden kannst du das Programm über das Menü des Symbols neben der Uhr.',
    'Kopię uruchamiasz przyciskiem. Najprostsze, ale łatwo o niej zapomnieć.':
        'Du startest die Sicherung per Schaltfläche. Am einfachsten, aber man vergisst sie leicht.',
    'Następna kopia: {when}. Jeśli komputer będzie wtedy wyłączony, kopia ruszy po jego włączeniu.':
        'Nächste Sicherung: {when}. Ist der Computer zu dieser Zeit aus, startet die Sicherung nach dem Einschalten.',
    'Nie udało się zmienić startu przy logowaniu — szczegóły w dzienniku.':
        'Der Start bei der Anmeldung ließ sich nicht ändern — Details im Protokoll.',
    'Od {days} dni nie było udanej kopii. Podłącz dysk docelowy albo otwórz program, żeby sprawdzić, co się dzieje.':
        'Seit {days} Tagen gab es keine erfolgreiche Sicherung. Schließe das Ziellaufwerk an oder öffne das Programm, um nachzusehen, was los ist.',
    'Otwórz Sigelith Backup':
        'Sigelith Backup öffnen',
    'Po podłączeniu dysku docelowego':
        'Beim Anschließen des Ziellaufwerks',
    'Po podłączeniu dysku z kopią':
        'Beim Anschließen des Sicherungslaufwerks',
    'Po zamknięciu okna działaj dalej przy zegarze, gdy są kopie planowe':
        'Nach dem Schließen des Fensters neben der Uhr weiterlaufen, wenn Sicherungen geplant sind',
    'Potrzebne, żeby kopie planowe ruszały bez Twojego udziału. Hasło trafia do magazynu systemowego powiązanego z Twoim kontem, nie do plików programu.':
        'Nötig, damit geplante Sicherungen ohne dein Zutun starten. Das Passwort kommt in den Passwortspeicher des Systems, der an dein Konto gebunden ist, nicht in die Dateien des Programms.',
    'Program uruchamia się w tle przy logowaniu, więc terminy nie przepadną.':
        'Das Programm startet bei der Anmeldung im Hintergrund, sodass keine Termine verloren gehen.',
    'Ręcznie':
        'Manuell',
    'Ręcznie — kiedy zechcę':
        'Manuell — wann ich will',
    'Start przy logowaniu włączony':
        'Start bei der Anmeldung eingeschaltet',
    'Szablon jest zaszyfrowany, a hasło nie jest zapamiętane. Kopie planowe potrzebują hasła zapisanego w Menedżerze poświadczeń Windows.':
        'Die Vorlage ist verschlüsselt, und das Passwort ist nicht gespeichert. Geplante Sicherungen brauchen ein Passwort in der Windows-Anmeldeinformationsverwaltung.',
    'Sigelith Backup będzie uruchamiał się w tle, żeby wykonywać kopie planowe. Wyłączysz to w ustawieniach programu.':
        'Sigelith Backup startet künftig im Hintergrund, um geplante Sicherungen auszuführen. Ausschalten kannst du das in den Einstellungen des Programms.',
    'Sigelith Backup działa w tle':
        'Sigelith Backup läuft im Hintergrund',
    'Uruchamiaj program w tle przy logowaniu do Windows':
        'Programm bei der Windows-Anmeldung im Hintergrund starten',
    'Wstrzymaj kopie planowe':
        'Geplante Sicherungen pausieren',
    'Zamknięcie okna chowa je, a harmonogram pilnuje terminów. Program zamkniesz z menu ikony przy zegarze.':
        'Das Schließen blendet das Fenster nur aus, der Zeitplan behält die Termine im Blick. Beenden kannst du das Programm über das Menü des Symbols neben der Uhr.',
    'Zrób kopię teraz':
        'Jetzt sichern',
    '{summary} Szczegóły znajdziesz w programie, w zakładce „Dziennik”.':
        '{summary} Details findest du im Programm auf der Seite „Protokoll“.',
    'Program działa z uprawnieniami administratora. Nie są mu potrzebne — kopia i przywracanie działają bez nich, a pliki zapisane przez administratora mogą później nie dać się zmienić ze zwykłego konta.':
        'Das Programm läuft mit Administratorrechten. Es braucht sie nicht — Sicherung und Wiederherstellung funktionieren ohne sie, und von einem Administrator geschriebene Dateien lassen sich später unter einem normalen Konto womöglich nicht ändern.',
    'Pliki otwarte w innych programach nie trafiły do kopii: {files}. Zamknij te programy i uruchom kopię ponownie — dograne zostaną tylko te pliki.':
        'In anderen Programmen geöffnete Dateien wurden nicht gesichert: {files}. Schließe diese Programme und starte die Sicherung erneut — nur diese Dateien werden nachgetragen.',
    'Uwaga: w źródle zmieniło się podejrzanie dużo plików — {reasons}':
        'Warnung: In der Quelle haben sich verdächtig viele Dateien geändert — {reasons}',
    'Wstrzymano kopię: w źródle zmieniło się podejrzanie dużo plików. {reasons}':
        'Sicherung angehalten: In der Quelle haben sich verdächtig viele Dateien geändert. {reasons}',
    'Zmieniło się albo zniknęło {count} z {previous} plików poprzedniej kopii.':
        '{count} von {previous} Dateien der vorherigen Sicherung wurden geändert oder sind verschwunden.',
    '{suspicious} z {evaluated} sprawdzonych zmienionych plików ma treść, która nie pasuje do ich typu (wygląda na zaszyfrowaną).':
        '{suspicious} von {evaluated} geprüften geänderten Dateien haben einen Inhalt, der nicht zu ihrem Typ passt (er sieht verschlüsselt aus).',
    'Kontynuuj mimo to':
        'Trotzdem fortfahren',
    'Kopia planowa wstrzymana':
        'Geplante Sicherung angehalten',
    'Kopia wstrzymana do decyzji.':
        'Sicherung angehalten, bis du entscheidest.',
    'Kopia wstrzymana — w źródle zmieniło się podejrzanie dużo plików.':
        'Sicherung angehalten — in der Quelle haben sich verdächtig viele Dateien geändert.',
    'Podejrzanie dużo zmian':
        'Verdächtig viele Änderungen',
    'Wstrzymaj kopię':
        'Sicherung anhalten',
    '{reasons}\n\nJeśli to spodziewane — aktualizacja programu, przeniesienie albo przerobienie wielu plików — kontynuuj.\n\nJeśli nie, NIE kontynuuj: tak wygląda działanie oprogramowania szyfrującego pliki (ransomware). Sprawdź najpierw, czy Twoje pliki dają się otworzyć. Wcześniejsze wersje w kopii pozostają nietknięte.':
        '{reasons}\n\nWenn das zu erwarten war — ein Programm-Update, das Verschieben oder Überarbeiten vieler Dateien —, fahre fort.\n\nWenn nicht, fahre NICHT fort: So äußert sich Schadsoftware, die Dateien verschlüsselt (Ransomware). Prüfe zuerst, ob sich deine Dateien öffnen lassen. Frühere Versionen in der Sicherung bleiben unangetastet.',
    '{reasons} To może być działanie złośliwego oprogramowania szyfrującego pliki. Otwórz program, sprawdź pliki i uruchom kopię ręcznie.':
        '{reasons} Das kann das Werk von Schadsoftware sein, die Dateien verschlüsselt. Öffne das Programm, prüfe deine Dateien und starte die Sicherung manuell.',
    'Pominięto {count} {files}.':
        '{count} {files} übersprungen.',
    'Ponawiam {count} {files}…':
        'Neuer Versuch für {count} {files}…',
    ' (bez {count} {files})':
        ' (ohne {count} {files})',
    'plik otwarty w innym programie':
        'in einem anderen Programm geöffnete Datei',
    'pliki otwarte w innych programach':
        'in anderen Programmen geöffnete Dateien',
    'plików otwartych w innych programach':
        'in anderen Programmen geöffnete Dateien',
    'pliku otwartego w innym programie':
        'in einem anderen Programm geöffnete Datei',
    '\n\n…i kolejne: {count}.':
        '\n\n…und weitere: {count}.',
    'Foldery objęte kopią ({count}): {list}':
        'Zu sichernde Ordner ({count}): {list}',
    'Nośnik nie obsługuje twardych dowiązań — kopiuję do nowej wersji niezmienione pliki: {count} ({size})…':
        'Der Datenträger unterstützt keine Hardlinks — unveränderte Dateien werden in die neue Version kopiert: {count} ({size})…',
    'Pliki bez sumy kontrolnej sprawdzone tylko co do rozmiaru, bo ich źródło zmieniło się albo jest niedostępne: {count}.':
        'Dateien ohne Prüfsumme, nur anhand der Größe geprüft, weil ihre Quelle sich geändert hat oder nicht verfügbar ist: {count}.',
    'Pliki bez zapisanej sumy kontrolnej, porównane ze źródłem i uzupełnione w spisie treści: {count}.':
        'Dateien ohne gespeicherte Prüfsumme, mit der Quelle verglichen und im Inhaltsverzeichnis ergänzt: {count}.',
    'Pliki przeniesione w źródle: {count} — trafią do kopii bez przesyłania danych.':
        'In der Quelle verschobene Dateien: {count} — sie kommen ohne Datenübertragung in die Sicherung.',
    'Pliki skasowane w źródle: {count} — {action}.':
        'In der Quelle gelöschte Dateien: {count} — {action}.',
    'Pliki z końcówką dopisaną do nazwy, których oryginały zniknęły: {count}.':
        'Dateien mit einer an den Namen angehängten Endung, deren Originale verschwunden sind: {count}.',
    'Pliki zmienione w trakcie kopiowania: {count} — zostaną zapisane ponownie w przebiegu uzupełniającym.':
        'Während des Kopierens geänderte Dateien: {count} — sie werden bei der Nachsicherung erneut geschrieben.',
    'Pliki, których brakuje w kopii i które zostaną zapisane ponownie: {count}.':
        'Dateien, die in der Sicherung fehlen und erneut geschrieben werden: {count}.',
    'Podpinanie niezmienionych plików do nowej wersji: {count}…':
        'Unveränderte Dateien werden in die neue Version eingebunden: {count}…',
    'Pomijam pliki, które już są w tej wersji kopii: {count}.':
        'Dateien, die bereits in dieser Sicherungsversion sind, werden übersprungen: {count}.',
    'Porządkowanie historii — usunięte najstarsze wersje: {count}.':
        'Verlauf aufgeräumt — älteste Versionen entfernt: {count}.',
    'Przenoszenie plików, które zmieniły miejsce w źródle: {count}…':
        'Dateien, die in der Quelle ihren Ort gewechselt haben, werden verschoben: {count}…',
    'Próbne przywrócenie losowo wybranych plików: {count}…':
        'Probewiederherstellung zufällig gewählter Dateien: {count}…',
    'Usuwanie z kopii plików skasowanych w źródle: {count}…':
        'In der Quelle gelöschte Dateien werden aus der Sicherung entfernt: {count}…',
    'Uzupełniam kopię o pliki, które przybyły lub zmieniły się w trakcie: {count} ({size})…':
        'Dateien, die währenddessen hinzugekommen sind oder sich geändert haben, werden nachgesichert: {count} ({size})…',
    'Uzupełnianie wersji {version} — pliki już zapisane, które zostaną pominięte: {count}.':
        'Version {version} wird ergänzt — bereits geschriebene Dateien, die übersprungen werden: {count}.',
    'Wznawiam wersję {version} — już zapisane: {done}, do dogrania: {todo}.':
        'Version {version} wird fortgesetzt — bereits geschrieben: {done}, noch offen: {todo}.',
    'pliku':
        'Datei',
    'Brak fragmentu {cid} w magazynie kopii.':
        'Fragment {cid} fehlt im Fragmentspeicher der Sicherung.',
    'Brak opisu magazynu fragmentów w katalogu kopii.':
        'Im Sicherungsordner fehlt die Beschreibung des Fragmentspeichers.',
    'Duże pliki zapisuj różnicowo (od 256 MB)':
        'Große Dateien differenziell speichern (ab 256 MB)',
    'Fragment {cid} jest uszkodzony.':
        'Fragment {cid} ist beschädigt.',
    'Kolejna wersja dużego pliku — maszyny wirtualnej, skrzynki pocztowej, bazy —\nzapisuje tylko zmienione fragmenty zamiast całego pliku. W kopii taki plik\nleży jako przepis + fragmenty; złoży go program albo skrypt ratunkowy.':
        'Bei jeder weiteren Version einer großen Datei — einer virtuellen Maschine, eines Postfachs, einer Datenbank —\nwerden nur die geänderten Fragmente statt der ganzen Datei gespeichert. In der Sicherung liegt so eine Datei\nals Bauplan plus Fragmente; das Programm oder das Rettungsskript setzt sie wieder zusammen.',
    'Opis magazynu fragmentów jest uszkodzony.':
        'Die Beschreibung des Fragmentspeichers ist beschädigt.',
    'Plik złożony z fragmentów różni się od zapisanego w przepisie.':
        'Die aus Fragmenten zusammengesetzte Datei weicht von der im Bauplan beschriebenen ab.',
    'Podane hasło nie pasuje do fragmentów zapisanych wcześniej w tej kopii.':
        'Das eingegebene Passwort passt nicht zu den Fragmenten, die zuvor in diese Sicherung geschrieben wurden.',
    'Przepis pliku jest uszkodzony.':
        'Der Bauplan der Datei ist beschädigt.',
    'To nie jest przepis pliku zapisanego fragmentami.':
        'Das ist kein Bauplan einer in Fragmenten gespeicherten Datei.',
    'Usunięto nieużywane fragmenty dużych plików: {count} ({size}).':
        'Nicht mehr benötigte Fragmente großer Dateien entfernt: {count} ({size}).',
    ', zakotwiczona w Bitcoinie':
        ', in Bitcoin verankert',
    'Adres usługi:':
        'Dienstadresse:',
    'Brak fragmentu {cid} w kopii poza domem.':
        'Fragment {cid} fehlt in der Kopie außer Haus.',
    'Brak klucza albo hasła w Menedżerze poświadczeń Windows — zapisz ustawienia kopii poza domem jeszcze raz.':
        'Schlüssel oder Passwort fehlen in der Windows-Anmeldeinformationsverwaltung — speichere die Einstellungen der Kopie außer Haus erneut.',
    'Brak spisu wersji, którego dotyczy znacznik.':
        'Die Dateiliste der Version, auf die sich der Zeitstempel bezieht, fehlt.',
    'Certyfikat PDF':
        'PDF-Zertifikat',
    'Druga, zaszyfrowana kopia w usłudze zgodnej z S3 (np. Backblaze B2)':
        'Eine zweite, verschlüsselte Kopie in einem S3-kompatiblen Dienst (z. B. Backblaze B2)',
    'Folder w kubełku:':
        'Ordner im Bucket:',
    'Hasło kopii poza domem':
        'Passwort der Kopie außer Haus',
    'Hasło kopii poza domem nie pasuje do danych zapisanych w tym miejscu.':
        'Das Passwort der Kopie außer Haus passt nicht zu den dort gespeicherten Daten.',
    'Hasło kopii poza domem powinno mieć co najmniej 10 znaków.':
        'Das Passwort der Kopie außer Haus sollte mindestens 10 Zeichen lang sein.',
    'Hasło szyfrowania:':
        'Verschlüsselungspasswort:',
    'Identyfikator klucza:':
        'Schlüssel-ID:',
    'Katalog, do którego trafią pliki':
        'Ordner, in den die Dateien kommen',
    'Klucz tajny':
        'Geheimer Schlüssel',
    'Klucz tajny:':
        'Geheimer Schlüssel:',
    'Kopia na dysku obok komputera nie przetrwa pożaru ani kradzieży. Tu ustawisz drugą kopię w usłudze zgodnej z S3 (np. Backblaze B2). Pliki są szyfrowane na tym komputerze osobnym hasłem — usługa widzi tylko nieczytelne fragmenty.':
        'Eine Sicherung auf einem Laufwerk neben dem Computer übersteht weder Brand noch Diebstahl. Hier richtest du eine zweite Kopie in einem S3-kompatiblen Dienst ein (z. B. Backblaze B2). Die Dateien werden auf diesem Computer mit einem eigenen Passwort verschlüsselt — der Dienst sieht nur unlesbare Fragmente.',
    'Kopia poza domem':
        'Kopie außer Haus',
    'Kopia poza domem dla szablonu „{name}” zapisana.':
        'Kopie außer Haus für die Vorlage „{name}“ gespeichert.',
    'Kopia poza domem nie ruszyła':
        'Kopie außer Haus wurde nicht gestartet',
    'Kopia poza domem potrzebuje Menedżera poświadczeń Windows, a jest on niedostępny.':
        'Die Kopie außer Haus braucht die Windows-Anmeldeinformationsverwaltung, die aber nicht verfügbar ist.',
    'Kopia poza domem „{name}”':
        'Kopie außer Haus „{name}“',
    'Kopia poza domem…':
        'Kopie außer Haus…',
    'Korzeń tygodnia zakotwiczony w łańcuchu Bitcoina.':
        'Der Root der Woche ist in der Bitcoin-Chain verankert.',
    'Kubełek (bucket):':
        'Bucket:',
    'Migawek w usłudze: {count}.':
        'Snapshots im Dienst: {count}.',
    'Migawka i cel':
        'Snapshot und Ziel',
    'Migawka kopii poza domem jest uszkodzona.':
        'Der Snapshot der Kopie außer Haus ist beschädigt.',
    'Migawka {stamp}: plików bez zmian {reused}, wysłanych {files}, nowych fragmentów {chunks} ({size}).':
        'Snapshot {stamp}: unveränderte Dateien {reused}, hochgeladen {files}, neue Fragmente {chunks} ({size}).',
    'MinIO / Wasabi / inna zgodna z S3':
        'MinIO / Wasabi / anderer S3-kompatibler Dienst',
    'NIEPOPRAWNY':
        'UNGÜLTIG',
    'Nie ma migawki {stamp} w kopii poza domem.':
        'In der Kopie außer Haus gibt es keinen Snapshot {stamp}.',
    'Nie udało się połączyć z usługą przechowywania: {error}':
        'Keine Verbindung zum Speicherdienst: {error}',
    'Nie udało się wczytać migawek: {error}':
        'Die Snapshots konnten nicht geladen werden: {error}',
    'Nie udało się zapisać klucza albo hasła w magazynie systemowym.':
        'Schlüssel oder Passwort konnten nicht im Passwortspeicher des Systems gespeichert werden.',
    'Odśwież z sieci':
        'Online aktualisieren',
    'Opis kopii poza domem jest uszkodzony.':
        'Die Beschreibung der Kopie außer Haus ist beschädigt.',
    'Oznakowana: {utc} (BeatTime {beat})':
        'Gestempelt: {utc} (BeatTime {beat})',
    'Pliki wersji różnią się od spisu, który został oznakowany.':
        'Die Dateien der Version weichen von der gestempelten Dateiliste ab.',
    'Pobiera i odszyfrowuje pliki wybranej migawki':
        'Lädt die Dateien des gewählten Snapshots herunter und entschlüsselt sie',
    'Pobiera listę migawek z usługi':
        'Lädt die Liste der Snapshots vom Dienst',
    'Pobiera podpis tygodnia i stan kotwicy w Bitcoinie':
        'Ruft die Wochensignatur und den Stand der Bitcoin-Verankerung ab',
    'Pobieram potwierdzenia…':
        'Bestätigungen werden abgerufen…',
    'Podaj hasło szyfrowania kopii poza domem.':
        'Gib das Verschlüsselungspasswort der Kopie außer Haus ein.',
    'Podaj klucz tajny usługi.':
        'Gib den geheimen Schlüssel des Dienstes ein.',
    'Podam dane ręcznie':
        'Ich gebe die Daten selbst ein',
    'Pominięte (otwarte w innych programach albo zmienione w trakcie): {count}.':
        'Übersprungen (in anderen Programmen geöffnet oder währenddessen geändert): {count}.',
    'Porządkowanie kopii poza domem…':
        'Kopie außer Haus wird aufgeräumt…',
    'Potwierdzenia odświeżone.':
        'Bestätigungen aktualisiert.',
    'Poza dom':
        'Außer Haus',
    'Połączenie działa: zapis, odczyt i usuwanie się udały.':
        'Die Verbindung funktioniert: Schreiben, Lesen und Löschen waren erfolgreich.',
    'Połączenie nie działa: {error}':
        'Die Verbindung funktioniert nicht: {error}',
    'Przywraca pliki z zaszyfrowanej kopii w usłudze S3 — także na nowym komputerze':
        'Stellt Dateien aus der verschlüsselten Kopie im S3-Dienst wieder her — auch auf einem neuen Computer',
    'Przywracanie z kopii poza domem':
        'Wiederherstellung aus der Kopie außer Haus',
    'Przywracanie {count} {files} z kopii poza domem…':
        'Wiederherstellung von {count} {files} aus der Kopie außer Haus…',
    'Przywróć':
        'Wiederherstellen',
    'Region:':
        'Region:',
    'Skąd':
        'Quelle',
    'Spis wersji zgodny ze znacznikiem: {answer}':
        'Dateiliste der Version passt zum Zeitstempel: {answer}',
    'Spis wersji został zmieniony po oznakowaniu.':
        'Die Dateiliste der Version wurde nach dem Stempeln geändert.',
    'Sprawdza spis wersji, drogę w drzewie tygodnia i podpis — bez sieci':
        'Prüft die Dateiliste der Version, den Pfad im Baum der Woche und die Signatur — offline',
    'Sprawdzam połączenie…':
        'Verbindung wird geprüft…',
    'Sprawdź':
        'Prüfen',
    'Sprawdź połączenie':
        'Verbindung prüfen',
    'Starsze migawki są usuwane, gdy nadmiar sięgnie kilku — co kilka dni.':
        'Ältere Snapshots werden entfernt, sobald sich einige zu viel angesammelt haben — alle paar Tage.',
    'Suma w drzewie tygodnia: {answer}':
        'Hash im Baum der Woche: {answer}',
    'Suma wersji nie należy do drzewa tygodnia podanego w potwierdzeniu.':
        'Der Hash der Version gehört nicht zum Baum der Woche aus der Bestätigung.',
    'Ta wersja nie ma znacznika czasu.':
        'Diese Version hat keinen Zeitstempel.',
    'Także po kopiach planowych. Wysyłane są tylko pliki nowe i zmienione.':
        'Auch nach geplanten Sicherungen. Hochgeladen werden nur neue und geänderte Dateien.',
    'Tydzień jeszcze się nie zamknął — podpis pojawi się po poniedziałku 00:00 UTC.':
        'Die Woche ist noch nicht abgeschlossen — die Signatur kommt nach Montag, 00:00 UTC.',
    'Usunięto starsze migawki: {count}, nieużywane fragmenty: {chunks}.':
        'Ältere Snapshots entfernt: {count}, nicht mehr benötigte Fragmente: {chunks}.',
    'Usługa chwilowo niedostępna ({status}).':
        'Der Dienst ist vorübergehend nicht erreichbar ({status}).',
    'Usługa odrzuciła żądanie ({status} {code}): {message}':
        'Der Dienst hat die Anfrage abgelehnt ({status} {code}): {message}',
    'Usługa przechowywania':
        'Speicherdienst',
    'Usługa zwróciła inną treść niż zapisana.':
        'Der Dienst hat einen anderen Inhalt zurückgegeben als geschrieben.',
    'Usługa:':
        'Dienst:',
    'Uzupełnij adres usługi, nazwę kubełka i klucze dostępu.':
        'Gib die Dienstadresse, den Namen des Buckets und die Zugangsschlüssel ein.',
    'Uzupełnij adres usługi, region, kubełek i identyfikator klucza.':
        'Gib Dienstadresse, Region, Bucket und Schlüssel-ID ein.',
    'W tym katalogu kopii nie ma jeszcze znaczników czasu.':
        'In diesem Sicherungsordner gibt es noch keine Zeitstempel.',
    'W tym miejscu nie ma jeszcze kopii poza domem.':
        'An diesem Ort gibt es noch keine Kopie außer Haus.',
    'Wczytaj migawki':
        'Snapshots laden',
    'Wczytaj migawki i wybierz jedną z listy.':
        'Lade die Snapshots und wähle einen aus der Liste.',
    'Wczytuję migawkę {stamp}…':
        'Snapshot {stamp} wird geladen…',
    'Wczytuję poprzednią migawkę kopii poza domem…':
        'Vorheriger Snapshot der Kopie außer Haus wird geladen…',
    'Wybierz migawkę i katalog, do którego trafią pliki.':
        'Wähle einen Snapshot und den Ordner, in den die Dateien kommen.',
    'Wybierz wersję z listy.':
        'Wähle eine Version aus der Liste.',
    'Wysyłaj poza dom po każdej udanej kopii z tego szablonu':
        'Nach jeder erfolgreichen Sicherung dieser Vorlage außer Haus hochladen',
    'Wysyłam poza dom pliki nowe i zmienione: {count}…':
        'Neue und geänderte Dateien werden außer Haus hochgeladen: {count}…',
    'Z kopii poza domem…':
        'Aus der Kopie außer Haus…',
    'Zachowuj migawek:':
        'Snapshots behalten:',
    'Zapisuje ustawienia; klucz i hasło trafiają do Menedżera poświadczeń Windows':
        'Speichert die Einstellungen; Schlüssel und Passwort kommen in die Windows-Anmeldeinformationsverwaltung',
    'Zapisuje, odczytuje i usuwa mały plik próbny':
        'Schreibt, liest und löscht eine kleine Testdatei',
    'Zapisuję migawkę {stamp}…':
        'Snapshot {stamp} wird gespeichert…',
    'Znacznik dowodzi, że wersja kopii w dokładnie tym kształcie istniała w podanej chwili. Podpis tygodnia pojawia się po jego zamknięciu (poniedziałek 00:00 UTC), a kotwica w Bitcoinie — zwykle kilka godzin później.':
        'Ein Zeitstempel beweist, dass die Sicherungsversion genau in dieser Form zum angegebenen Zeitpunkt existierte. Die Wochensignatur kommt nach dem Abschluss der Woche (Montag 00:00 UTC), die Bitcoin-Verankerung meist einige Stunden später.',
    'Znacznika czasu nie udało się zapisać: {error}':
        'Der Zeitstempel konnte nicht gespeichert werden: {error}',
    'Znaczniki czasu':
        'Zeitstempel',
    'Znaczniki czasu…':
        'Zeitstempel…',
    'kopia poza domem':
        'Kopie außer Haus',
    'np. komputer-domowy':
        'z. B. pc-zuhause',
    'oznakowana {when} — podpis po zamknięciu tygodnia':
        'gestempelt {when} — Signatur nach Abschluss der Woche',
    'podpisana (tydzień {week}){bitcoin}':
        'signiert (Woche {week}){bitcoin}',
    'poprawny':
        'gültig',
    'przywracanie z kopii poza domem':
        'Wiederherstellung aus der Kopie außer Haus',
    'Łączę się z usługą…':
        'Verbindung zum Dienst wird hergestellt…',
    ' dni':
        ' Tage',
    ' mies.':
        ' Mon.',
    ' tyg.':
        ' Wo.',
    'Ile ostatnich wersji zachować. Starsze są kasowane po udanym przebiegu.':
        'Wie viele der letzten Versionen aufbewahrt werden. Ältere werden nach einem erfolgreichen Durchlauf gelöscht.',
    'Kalendarz zostawia najnowszą wersję z każdego z ostatnich dni, tygodni\ni miesięcy — gęsto dla świeżych zmian, rzadko dla dawnych. Nadmiar jest\nkasowany po udanym przebiegu; wersje niedokończone nigdy.':
        'Der Kalender behält die neueste Version jedes der letzten Tage, Wochen\nund Monate — dicht für frische Änderungen, dünn für alte. Der Überschuss wird\nnach einem erfolgreichen Durchlauf gelöscht; unvollständige Versionen nie.',
    'Z ilu ostatnich dni zachować po jednej, najnowszej wersji.':
        'Für wie viele der letzten Tage jeweils die neueste Version aufbewahrt wird.',
    'Z ilu ostatnich miesięcy zachować po jednej, najnowszej wersji.':
        'Für wie viele der letzten Monate jeweils die neueste Version aufbewahrt wird.',
    'Z ilu ostatnich tygodni zachować po jednej, najnowszej wersji.':
        'Für wie viele der letzten Wochen jeweils die neueste Version aufbewahrt wird.',
    'Zachowuj:':
        'Aufbewahren:',
    'kalendarz: dni, tygodnie, miesiące':
        'Kalender: Tage, Wochen, Monate',
    'ostatnie wersje':
        'letzte Versionen',
    'wszystkie wersje':
        'alle Versionen',
    ' (niedokończona)':
        ' (unvollständig)',
    'Fragment nazwy albo ścieżki, bez rozróżniania wielkości liter.':
        'Teil eines Namens oder Pfads, ohne Unterscheidung von Groß- und Kleinschreibung.',
    'Główny folder kopii':
        'Hauptordner der Sicherung',
    'Historia pliku':
        'Dateiverlauf',
    'Nazwa':
        'Name',
    'Nic nie znaleziono.':
        'Nichts gefunden.',
    'Nie udało się: {error}':
        'Fehlgeschlagen: {error}',
    'Odtwarza plik do katalogu tymczasowego i otwiera go':
        'Stellt die Datei in einem temporären Ordner wieder her und öffnet sie',
    'Odtwarza plik w wybranym miejscu':
        'Stellt die Datei an einem Ort deiner Wahl wieder her',
    'Odtwarzam „{name}”…':
        '„{name}“ wird wiederhergestellt…',
    'Otwarto kopię „{name}” (plik tymczasowy, zniknie po zamknięciu programu).':
        'Kopie von „{name}“ geöffnet (temporäre Datei, wird beim Schließen des Programms entfernt).',
    'Otwórz':
        'Öffnen',
    'Otwórz kopię':
        'Kopie öffnen',
    'Pliki i wersje wprost z kopii — bez przywracania':
        'Dateien und Versionen direkt aus der Sicherung — ohne Wiederherstellung',
    'Pliki i wersje wprost z kopii — bez przywracania całości.':
        'Dateien und Versionen direkt aus der Sicherung — ohne alles wiederherzustellen.',
    'Pokazuje pliki i wersje tej kopii — pojedynczy plik otworzysz bez przywracania całości':
        'Zeigt die Dateien und Versionen dieser Sicherung — eine einzelne Datei öffnest du, ohne alles wiederherzustellen',
    'Pokaż foldery':
        'Ordner anzeigen',
    'Przeglądaj…':
        'Durchsuchen…',
    'Przeglądanie':
        'Durchsuchen',
    'Przeszukuje spis treści kopii':
        'Durchsucht das Inhaltsverzeichnis der Sicherung',
    'Rozmiar':
        'Größe',
    'Szukaj':
        'Suchen',
    'Szukaj pliku w najnowszym stanie kopii…':
        'Datei im neuesten Stand der Sicherung suchen…',
    'Szukam…':
        'Suche läuft…',
    'W których wersjach jest ten plik i kiedy się zmieniał':
        'In welchen Versionen diese Datei enthalten ist und wann sie sich geändert hat',
    'W tym folderze nie ma wersji kopii.':
        'In diesem Ordner gibt es keine Sicherungsversionen.',
    'Wczytuje wersje z tego folderu kopii':
        'Lädt die Versionen aus diesem Sicherungsordner',
    'Wersja kopii, której zawartość widzisz poniżej.':
        'Die Sicherungsversion, deren Inhalt du unten siehst.',
    'Wersja: {version}':
        'Version: {version}',
    'Wersje z tym plikiem: {count}. Dwuklik otwiera kopię z danej wersji.':
        'Versionen mit dieser Datei: {count}. Ein Doppelklick öffnet die Kopie aus der jeweiligen Version.',
    'Wraca z wyników wyszukiwania do drzewa folderów':
        'Kehrt von den Suchergebnissen zum Ordnerbaum zurück',
    'Wskaż folder kopii i kliknij „Otwórz”.':
        'Wähle den Sicherungsordner und klicke auf „Öffnen“.',
    'Zapisano: {path}':
        'Gespeichert: {path}',
    'Zapisz jako…':
        'Speichern unter…',
    'Zapisz kopię pliku':
        'Kopie der Datei speichern',
    'Zaznacz plik i wybierz „Otwórz kopię”, żeby zajrzeć do niego w zwykłym programie, albo „Historia pliku”, żeby zobaczyć, w których wersjach się zmieniał.':
        'Markiere eine Datei und wähle „Kopie öffnen“, um sie im gewohnten Programm anzusehen, oder „Dateiverlauf“, um zu sehen, in welchen Versionen sie sich geändert hat.',
    'Zmieniono':
        'Geändert',
    'Znalezione pliki: {count}. Wyniki pochodzą z najnowszego stanu kopii.':
        'Gefundene Dateien: {count}. Die Ergebnisse stammen aus dem neuesten Stand der Sicherung.',
    'przeglądanie kopii':
        'Durchsuchen der Sicherung',
    'zmieniony':
        'geändert',
    'najstarsza zachowana kopia':
        'älteste erhaltene Kopie',
    'Foldery w AppData':
        'Ordner in AppData',
    'Przywracanie utworzy nowe foldery bezpośrednio w AppData:\n\n{folders}\n\nWindows pozwala wersji programu ze Sklepu tworzyć je tylko w jej prywatnej kopii — pliki będą widoczne w tym programie, ale nie w programie, do którego należą.\n\nNajprościej: zainstaluj i raz uruchom tamten program (utworzy swój folder), a potem przywróć jeszcze raz. Albo przywróć do zwykłego folderu i przenieś pliki Eksploratorem.':
        'Die Wiederherstellung legt neue Ordner direkt in AppData an:\n\n{folders}\n\nWindows lässt die Version dieses Programms aus dem Microsoft Store solche Ordner nur in ihrer privaten Kopie anlegen — die Dateien sind dann in diesem Programm sichtbar, aber nicht in dem Programm, zu dem sie gehören.\n\nAm einfachsten: Installiere das andere Programm und starte es einmal (es legt seinen Ordner an), dann stelle erneut wieder her. Oder stelle in einen normalen Ordner wieder her und verschiebe die Dateien mit dem Datei-Explorer.',
    'Przywracanie utworzyłoby w AppData nowe foldery, których inne programy nie zobaczą: {folders}':
        'Die Wiederherstellung würde in AppData neue Ordner anlegen, die andere Programme nicht sehen: {folders}',
    'Przywracanie wstrzymane do decyzji.':
        'Wiederherstellung angehalten, bis du entscheidest.',
    'Przywróć mimo to':
        'Trotzdem wiederherstellen',
    'Start programu przy logowaniu wyłączono w Ustawieniach Windows. Włączysz go tam: Ustawienia → Aplikacje → Uruchamianie → Sigelith Backup.':
        'Der Programmstart bei der Anmeldung wurde in den Windows-Einstellungen ausgeschaltet. Dort kannst du ihn wieder einschalten: Einstellungen → Apps → Autostart → Sigelith Backup.',
    'Start przy logowaniu':
        'Start bei der Anmeldung',
    'Start przy logowaniu wyłączono w Ustawieniach Windows → Aplikacje → Uruchamianie; dopóki go tam nie włączysz, kopie planowe działają tylko przy otwartym programie.':
        'Der Start bei der Anmeldung wurde in den Windows-Einstellungen → Apps → Autostart ausgeschaltet; solange du ihn dort nicht wieder einschaltest, laufen geplante Sicherungen nur bei geöffnetem Programm.',
    'Ten sam przełącznik jest w Ustawieniach Windows → Aplikacje → Uruchamianie. Wyłączony tam da się włączyć tylko tam.':
        'Derselbe Schalter befindet sich in den Windows-Einstellungen → Apps → Autostart. Wurde er dort ausgeschaltet, lässt er sich nur dort wieder einschalten.',
    'Brak pliku {name} w katalogu programu.':
        'Die Datei {name} fehlt im Programmordner.',
    'Jakie dane program przetwarza i gdzie':
        'Welche Daten das Programm verarbeitet und wo',
    'Kod źródłowy Qt':
        'Qt-Quelltext',
    'Licencja programu':
        'Lizenz des Programms',
    'Licencja programu i licencje użytych składników':
        'Lizenz des Programms und Lizenzen der verwendeten Komponenten',
    'Licencje':
        'Lizenzen',
    'Licencje i prywatność':
        'Lizenzen und Datenschutz',
    'Licencje…':
        'Lizenzen…',
    'Otwiera folder z plikami licencji w Eksploratorze':
        'Öffnet den Ordner mit den Lizenzdateien im Datei-Explorer',
    'Pokaż pliki licencji':
        'Lizenzdateien anzeigen',
    'Polityka prywatności':
        'Datenschutzerklärung',
    'Polityka prywatności…':
        'Datenschutzerklärung…',
    'Program korzysta z bibliotek Qt i PySide6 na licencji LGPL-3.0 — to osobne pliki w katalogu programu, które można zastąpić zgodnymi wersjami. Kod źródłowy wersji dołączonych do programu: {qt} oraz {pyside}.':
        'Das Programm verwendet die Bibliotheken Qt und PySide6 unter der Lizenz LGPL-3.0 — es sind separate Dateien im Programmordner, die sich durch kompatible Versionen ersetzen lassen. Quelltext der mitgelieferten Versionen: {qt} und {pyside}.',
    'Program korzysta z bibliotek Qt i PySide6 na licencji LGPL-3.0, z Pythona i z innych składników na licencjach otwartych (m.in. MIT, BSD, Apache 2.0); ikony: Bootstrap Icons (MIT). Wykaz, prawa autorskie, pełne teksty licencji i adresy kodu źródłowego Qt są pod przyciskiem „Licencje”.':
        'Das Programm verwendet die Bibliotheken Qt und PySide6 unter der Lizenz LGPL-3.0, Python und weitere Komponenten unter Open-Source-Lizenzen (u. a. MIT, BSD, Apache 2.0); Symbole: Bootstrap Icons (MIT). Die Liste, Urheberrechtshinweise, vollständige Lizenztexte und die Adressen des Qt-Quelltexts findest du unter der Schaltfläche „Lizenzen“.',
    'Program usunie z Menedżera poświadczeń Windows wszystkie hasła, które zapamiętał: hasła kopii i dane dostępu do kopii poza domem. Kopie planowe szablonów zaszyfrowanych będą potem czekać, aż podasz hasło.\n\nUsunąć?':
        'Das Programm löscht aus der Windows-Anmeldeinformationsverwaltung alle Passwörter, die es gespeichert hat: Passwörter der Sicherungen und Zugangsdaten der Kopie außer Haus. Geplante Sicherungen verschlüsselter Vorlagen warten danach, bis du das Passwort eingibst.\n\nLöschen?',
    'Składniki i ich licencje':
        'Komponenten und ihre Lizenzen',
    'Strona z kodem źródłowym Qt w wersji użytej w programie':
        'Die Seite mit dem Qt-Quelltext der im Programm verwendeten Version',
    'Usunięte zapamiętane hasła: {count}.':
        'Gelöschte gespeicherte Passwörter: {count}.',
    'Usuwa z Menedżera poświadczeń Windows wszystkie hasła zapamiętane przez program — na przykład przed odinstalowaniem':
        'Löscht alle vom Programm gespeicherten Passwörter aus der Windows-Anmeldeinformationsverwaltung — zum Beispiel vor der Deinstallation',
    'Usuń zapamiętane hasła':
        'Gespeicherte Passwörter löschen',
    'Usuń zapamiętane hasła…':
        'Gespeicherte Passwörter löschen…',
    '© {years} {publisher}. Wolne oprogramowanie na licencji GNU GPL w wersji 3 lub nowszej.':
        '© {years} {publisher}. Freie Software unter der GNU GPL, Version 3 oder später.',
    'Kod źródłowy':
        'Quelltext',
    'Kod źródłowy programu w serwisie GitHub':
        'Quelltext des Programms auf GitHub',
    'Sigelith odrzucił żądanie ({status}): {detail}':
        'Sigelith hat die Anfrage abgelehnt ({status}): {detail}',
    'Nie udało się połączyć z Sigelith: {error}':
        'Keine Verbindung zu Sigelith: {error}',
    'Sigelith odesłał potwierdzenie innej sumy kontrolnej.':
        'Sigelith hat eine Bestätigung für einen anderen Hash zurückgeschickt.',
    'Znacznik czeka na połączenie z Sigelith.':
        'Der Zeitstempel wartet auf eine Verbindung zu Sigelith.',
    'Podpis tygodnia nie zgadza się z kluczem Sigelith zapisanym w programie.':
        'Die Wochensignatur passt nicht zum im Programm eingebauten Sigelith-Schlüssel.',
    'Otwiera certyfikat znacznika na stronie Sigelith':
        'Öffnet das Zertifikat des Zeitstempels auf der Sigelith-Website',
    'Podpis Sigelith: {answer}':
        'Sigelith-Signatur: {answer}',
    'Znaczniki Sigelith wersji w tym katalogu kopii: sprawdzenie i certyfikat':
        'Sigelith-Zeitstempel der Versionen in diesem Sicherungsordner: Prüfung und Zertifikat',
    'Znakuję wersję czasem Sigelith (wysyłana jest tylko suma kontrolna)…':
        'Die Version erhält einen Sigelith-Zeitstempel (gesendet wird nur der Hash)…',
    'Znacznik czasu czeka na połączenie z Sigelith — zostanie wysłany przy następnej kopii.':
        'Der Zeitstempel wartet auf eine Verbindung zu Sigelith — er wird bei der nächsten Sicherung gesendet.',
    'Znakuj wersję czasem Sigelith':
        'Version mit Sigelith-Zeitstempel versehen',
    'Znaczniki czasu Sigelith':
        'Sigelith-Zeitstempel',
    'czeka na połączenie z Sigelith':
        'wartet auf eine Verbindung zu Sigelith',
    'Dowód, że kopia w tym kształcie istniała danego dnia (podpis Ed25519, kotwica\nw Bitcoinie). Do sigelith.org trafia wyłącznie suma kontrolna spisu wersji —\nżadne nazwy plików ani ich treść.':
        'Nachweis, dass die Sicherung in genau dieser Form an einem bestimmten Tag existierte (Ed25519-Signatur,\nBitcoin-Verankerung). An sigelith.org geht nur der Hash der Dateiliste der Version —\nkeine Dateinamen und keine Inhalte.',
    'Bez dokumentu: {count} {stamps} — plik zmienił się po stemplu albo zniknął i nie ma go w żadnej wersji tej kopii ({names}). Sam dowód jest zachowany.':
        'Ohne Dokument: {count} {stamps} — die Datei wurde nach dem Stempeln geändert oder ist verschwunden und in keiner Version dieser Sicherung enthalten ({names}). Der Nachweis selbst bleibt erhalten.',
    'Brak pliku dowodu albo dowód jest zaszyfrowany.':
        'Die Nachweisdatei fehlt oder der Nachweis ist verschlüsselt.',
    'Chroni dowody Sigelith: historię stempli i oznakowane dokumenty.':
        'Schützt Sigelith-Nachweise: den Stempelverlauf und die gestempelten Dokumente.',
    'Chroń dowody Sigelith':
        'Sigelith-Nachweise schützen',
    'Chroń też dowody Sigelith':
        'Auch Sigelith-Nachweise schützen',
    'Dokument':
        'Dokument',
    'Dokumenty oznakowane w Sigelith, zabezpieczone w tej kopii: sprawdzenie i odzyskanie':
        'In Sigelith gestempelte Dokumente aus dieser Sicherung: prüfen und wiederherstellen',
    'Dowody Sigelith':
        'Sigelith-Nachweise',
    'Dowody Sigelith: historia stempli i dokładne kopie oznakowanych dokumentów z plikami .beatproof trafią do magazynu dowodów w katalogu kopii.':
        'Sigelith-Nachweise: Der Stempelverlauf und exakte Kopien der gestempelten Dokumente samt ihren .beatproof-Dateien kommen in den Nachweisspeicher im Sicherungsordner.',
    'Dowody Sigelith: zabezpieczone dokumenty {count} z {total}':
        'Sigelith-Nachweise: {count} von {total} Dokumenten gesichert',
    'Dowody Sigelith…':
        'Sigelith-Nachweise…',
    'Dowody z problemem: {count} — szczegóły w kolumnie „Stan”.':
        'Nachweise mit Problemen: {count} — Details in der Spalte „Zustand“.',
    'Dowodów Sigelith nie udało się zabezpieczyć: {error}':
        'Die Sigelith-Nachweise konnten nicht gesichert werden: {error}',
    "Droga w drzewie Merkle'a nie prowadzi do podpisanego korzenia tygodnia.":
        'Der Pfad im Merkle-Baum führt nicht zum signierten Root der Woche.',
    'Gdzie zapisać dokumenty i dowody':
        'Speicherort für Dokumente und Nachweise',
    'Historia stempli Sigelith Desktop i dokładne bajty oznakowanych dokumentów, z plikami .beatproof — w osobnym magazynie, którego retencja nie sprząta.':
        'Der Stempelverlauf von Sigelith Desktop und die exakten Bytes der gestempelten Dokumente, mit .beatproof-Dateien — in einem separaten Speicher, den die Bereinigung alter Versionen nie anrührt.',
    'Każdy stempel ma tu swój folder z dokładnie tym dokumentem, który oznakowano, i plikiem .beatproof. „Sprawdź” liczy sumę każdego dokumentu i sprawdza podpis tygodnia bez łączenia się z siecią.':
        'Jeder Zeitstempel hat hier einen eigenen Ordner mit genau dem Dokument, das gestempelt wurde, und einer .beatproof-Datei. „Prüfen“ berechnet den Hash jedes Dokuments und prüft die Wochensignatur, ohne sich mit dem Netz zu verbinden.',
    'Kopia obejmie folder danych Sigelith Desktop (historię stempli), a każdy oznakowany\ndokument trafi — dokładnie w tej postaci, którą oznakowano — do magazynu dowodów\nw katalogu kopii, razem z plikiem .beatproof. Starych wersji magazyn nie dotyczy:\nretencja go nie sprząta.':
        'Die Sicherung umfasst den Datenordner von Sigelith Desktop (den Stempelverlauf), und jedes gestempelte\nDokument kommt — genau in der Form, in der es gestempelt wurde — in den Nachweisspeicher\nim Sicherungsordner, zusammen mit seiner .beatproof-Datei. Dieser Speicher ist von den Versionen getrennt:\ndie Bereinigung alter Versionen rührt ihn nie an.',
    'Magazyn dowodów jest pusty.':
        'Der Nachweisspeicher ist leer.',
    'Na tym komputerze jest Sigelith Desktop: {count} {stamps}.':
        'Sigelith Desktop ist auf diesem Computer installiert: {count} {stamps}.',
    'Na tym komputerze nie ma danych Sigelith Desktop.':
        'Auf diesem Computer gibt es keine Daten von Sigelith Desktop.',
    'Otwórz folder dowodów':
        'Nachweisordner öffnen',
    'Oznakowano':
        'Gestempelt',
    'Pokazuje magazyn dowodów w Eksploratorze':
        'Zeigt den Nachweisspeicher im Datei-Explorer',
    'Przywróć zaznaczone…':
        'Ausgewählte wiederherstellen…',
    'Sigelith Desktop: {count} {stamps} w folderze {path}.':
        'Sigelith Desktop: {count} {stamps} im Ordner {path}.',
    'Sprawdza każdy dokument i jego dowód bez łączenia z siecią':
        'Prüft jedes Dokument und seinen Nachweis, ohne sich mit dem Netz zu verbinden',
    'Sprawdzam dowody…':
        'Nachweise werden geprüft…',
    'Stan':
        'Zustand',
    'Stemple w magazynie: {count}, z dokumentem: {documents}.':
        'Zeitstempel im Speicher: {count}, mit Dokument: {documents}.',
    'Suma dokumentu nie zgadza się z dowodem.':
        'Der Hash des Dokuments passt nicht zum Nachweis.',
    'To nie jest plik dowodu Sigelith (beatproof-v1).':
        'Das ist keine Sigelith-Nachweisdatei (beatproof-v1).',
    'Tydzień stempla jeszcze się nie zamknął — podpis dojdzie przy kolejnej kopii.':
        'Die Woche des Zeitstempels ist noch nicht abgeschlossen — die Signatur kommt bei einer späteren Sicherung hinzu.',
    'W magazynie nie ma dokumentu do tego dowodu.':
        'Im Speicher gibt es kein Dokument zu diesem Nachweis.',
    'Wszystkie dowody pasują do dokumentów i mają poprawny podpis.':
        'Alle Nachweise passen zu ihren Dokumenten und haben eine gültige Signatur.',
    'Zabezpieczam dokumenty oznakowane w Sigelith…':
        'In Sigelith gestempelte Dokumente werden gesichert…',
    'Zapisano pliki: {count} w {path}.':
        'Dateien gespeichert: {count} in {path}.',
    'Zapisuje dokumenty razem z plikami .beatproof we wskazanym folderze':
        'Speichert die Dokumente samt ihren .beatproof-Dateien in einem Ordner deiner Wahl',
    'bez dokumentu — dowód zachowany':
        'ohne Dokument — Nachweis erhalten',
    'czekają na podpis tygodnia: {count}':
        'warten auf die Wochensignatur: {count}',
    'dokument i dowód są w kopii':
        'Dokument und Nachweis sind in der Sicherung',
    'dokument jest; dowód czeka na podpis tygodnia':
        'Dokument vorhanden; Nachweis wartet auf die Wochensignatur',
    'dowodu nie da się odczytać':
        'Nachweis nicht lesbar',
    'dowody Sigelith':
        'Sigelith-Nachweise',
    'dowody uzupełnione o podpis tygodnia: {count}':
        'um die Wochensignatur ergänzte Nachweise: {count}',
    'nowe: {count}':
        'neu: {count}',
    'odtworzone ze starszych wersji kopii: {count}':
        'aus älteren Sicherungsversionen wiederhergestellt: {count}',
    'sprawdzony: dokument i dowód się zgadzają':
        'geprüft: Dokument und Nachweis stimmen überein',
    'stempel':
        'Zeitstempel',
    'stemple':
        'Zeitstempel',
    'stempli':
        'Zeitstempel',
    'zaszyfrowany — podaj hasło, żeby sprawdzić':
        'verschlüsselt — gib das Passwort ein, um zu prüfen',
    'Chroń dowody Sigelith, gdy go zainstaluję':
        'Sigelith-Nachweise schützen, sobald ich Sigelith Desktop installiere',
    'Dowody Sigelith: na tym komputerze nie ma jeszcze Sigelith Desktop — ochrona zacznie działać sama, gdy się pojawi.':
        'Sigelith-Nachweise: Sigelith Desktop ist auf diesem Computer noch nicht installiert — der Schutz beginnt von selbst, sobald es da ist.',
    'Dowody Sigelith: ochrona zacznie działać sama, gdy zainstalujesz Sigelith Desktop.':
        'Sigelith-Nachweise: Der Schutz beginnt von selbst, sobald du Sigelith Desktop installierst.',
    'Dowody czasu dla ważnych dokumentów':
        'Zeitnachweise für wichtige Dokumente',
    'Kopia zachowa każdy dokument oznakowany w Sigelith Desktop dokładnie w tej postaci, którą oznakowano, razem z dowodem — nawet gdy oryginał później się zmieni.':
        'Die Sicherung bewahrt jedes in Sigelith Desktop gestempelte Dokument genau so auf, wie es gestempelt wurde, samt Nachweis — auch wenn sich das Original später ändert.',
    'Ochrona zacznie działać sama, gdy na komputerze pojawi się Sigelith Desktop.':
        'Der Schutz beginnt von selbst, sobald Sigelith Desktop auf dem Computer installiert ist.',
    'Otwiera stronę programu Sigelith Desktop':
        'Öffnet die Seite von Sigelith Desktop',
    'Poznaj Sigelith Desktop':
        'Sigelith Desktop kennenlernen',
    'Sigelith Desktop, program tego samego wydawcy, oznakuje dokument czasem: to podpisany dowód, że plik w tej postaci istniał w danej chwili, sprawdzalny bez udziału kogokolwiek. Sigelith Backup przechowa potem każdy oznakowany dokument razem z dowodem.':
        'Sigelith Desktop, ein Programm desselben Herausgebers, versieht ein Dokument mit einem Zeitstempel: einem signierten Nachweis, dass die Datei in genau dieser Form zu einem bestimmten Zeitpunkt existierte, prüfbar, ohne jemandem vertrauen zu müssen. Sigelith Backup bewahrt dann jedes gestempelte Dokument samt Nachweis auf.',
    'Umowy, faktury, projekty — czasem trzeba wykazać, że dokument istniał danego dnia.':
        'Verträge, Rechnungen, Projekte — manchmal muss man belegen, dass ein Dokument an einem bestimmten Tag existierte.',
    'Nieznany format spisu wersji.':
        'Unbekanntes Format der Dateiliste der Version.',
    'Ta wersja nie ma pieczęci dla pojedynczych plików (kopia sprzed wersji 3.0 albo bez znaczników czasu).':
        'Diese Version hat kein Siegel für einzelne Dateien (Sicherung aus der Zeit vor Version 3.0 oder ohne Zeitstempel).',
    'Pieczęć tej wersji czeka jeszcze na podpis tygodnia Sigelith — dowód będzie gotowy po poniedziałku 00:00 UTC i kolejnej kopii.':
        'Das Siegel dieser Version wartet noch auf die Sigelith-Wochensignatur — der Nachweis ist nach Montag 00:00 UTC und der nächsten Sicherung fertig.',
    'Brak oświadczenia pieczęci w folderze wersji.':
        'Die Siegelerklärung fehlt im Ordner der Version.',
    'Oświadczenie pieczęci nie zgadza się z pieczęcią wersji.':
        'Die Siegelerklärung passt nicht zum Siegel der Version.',
    'Drzewo plików wersji nie zgadza się z pieczęcią.':
        'Der Dateibaum der Version passt nicht zum Siegel.',
    'Tego pliku nie ma w spisie tej wersji.':
        'Diese Datei steht nicht in der Dateiliste dieser Version.',
    'To nie jest dowód pliku z kopii Sigelith Backup ({format}).':
        'Das ist kein Dateinachweis aus Sigelith Backup ({format}).',
    'Dowód jest uszkodzony — brakuje pól albo mają zły format.':
        'Der Nachweis ist beschädigt — Felder fehlen oder haben ein falsches Format.',
    'Ten plik nie jest plikiem, którego dotyczy dowód.':
        'Diese Datei ist nicht die Datei, auf die sich der Nachweis bezieht.',
    'Ścieżka pliku w dowodzie nie zgadza się z liściem drzewa.':
        'Der Dateipfad im Nachweis passt nicht zum Blatt des Dateibaums.',
    'Droga w drzewie plików nie prowadzi do korzenia z pieczęci.':
        'Der Pfad im Dateibaum führt nicht zur versiegelten Wurzel.',
    'Oświadczenie pieczęci nie potwierdza tego drzewa plików.':
        'Die Siegelerklärung bestätigt diesen Dateibaum nicht.',
    'Potwierdzenie Sigelith nie dotyczy tej pieczęci.':
        'Die Sigelith-Bestätigung betrifft nicht dieses Siegel.',
    'Dowód czasu…':
        'Zeitnachweis…',
    'Zapisuje dowód, że ten plik był w kopii w chwili jej oznakowania — bez ujawniania innych plików':
        'Speichert einen Nachweis, dass diese Datei zum Zeitpunkt des Zeitstempels in der Sicherung war — ohne andere Dateien preiszugeben',
    'Dowód czasu':
        'Zeitnachweis',
    'Dołączyć do dowodu ścieżkę pliku w kopii („{path}”)?\n\nBez niej dowód dalej potwierdza plik i chwilę oznakowania, ale nie mówi, gdzie plik leżał.':
        'Den Pfad der Datei in der Sicherung („{path}“) in den Nachweis aufnehmen?\n\nOhne ihn bestätigt der Nachweis weiterhin die Datei und den Zeitpunkt des Zeitstempels, sagt aber nicht, wo die Datei lag.',
    'Przygotowuję dowód dla „{name}”…':
        'Nachweis für „{name}“ wird vorbereitet…',
    'Zapisz dowód czasu':
        'Zeitnachweis speichern',
    'Dowód pliku Sigelith (*{suffix})':
        'Sigelith-Dateinachweis (*{suffix})',
    'Zapisano dowód i certyfikat PDF: {path}. Sprawdzi go Sigelith Desktop albo strona sigelith.org/verify/.':
        'Nachweis und PDF-Zertifikat gespeichert: {path}. Prüfen lässt sich der Nachweis in Sigelith Desktop oder auf sigelith.org/verify/.',
    'Kopia jest zaszyfrowana — podaj hasło, aby ją sprawdzić.':
        'Die Sicherung ist verschlüsselt — gib das Passwort ein, um sie zu prüfen.',
    'Ta wersja nie ma pieczęci — nie ma z czym porównać plików.':
        'Diese Version hat kein Siegel — es gibt nichts, womit sich die Dateien vergleichen ließen.',
    'Pieczęć wersji się nie potwierdza: {problems}':
        'Das Siegel der Version ist nicht stimmig: {problems}',
    'brak podpisu tygodnia':
        'keine Wochensignatur',
    'Audyt przerwany.':
        'Inhaltsprüfung abgebrochen.',
    'próbka {checked} z {listed} plików':
        'Stichprobe von {checked} aus {listed} Dateien',
    'wszystkie pliki ({count})':
        'alle Dateien ({count})',
    'Nietknięta: sprawdzono {scope}, wszystko zgodne z pieczęcią w publicznym dzienniku.':
        'Unversehrt: {scope} geprüft, alles stimmt mit dem Siegel im öffentlichen Log überein.',
    'zmienione: {files}':
        'geändert: {files}',
    'brakujące: {files}':
        'fehlend: {files}',
    'nieczytelne albo uszkodzone: {files}':
        'unlesbar oder beschädigt: {files}',
    'PODMIENIONA albo uszkodzona ({scope}) — {details}.':
        'MANIPULIERT oder beschädigt ({scope}) — {details}.',
    'Audyt treści':
        'Inhaltsprüfung',
    'Czyta z nośnika każdy plik tej wersji i porównuje go z sumą oznakowaną w publicznym dzienniku':
        'Liest jede Datei dieser Version vom Datenträger und vergleicht sie mit dem im öffentlichen Log versiegelten Hash',
    'Ostatnia nietknięta':
        'Letzte unversehrte Version',
    'Sprawdza wersje od najnowszej i wskazuje ostatnią zgodną z pieczęcią — z niej przywracaj':
        'Prüft die Versionen ab der neuesten und zeigt die letzte, die zu ihrem Siegel passt — aus ihr wiederherstellen',
    'Ostatnia nietknięta wersja: {label} — z niej przywracaj.':
        'Letzte unversehrte Version: {label} — stelle aus ihr wieder her.',
    'Żadna wersja z pieczęcią nie jest nietknięta.':
        'Keine versiegelte Version ist unversehrt.',
    'Czytam pliki kopii i porównuję je z pieczęcią w publicznym dzienniku…':
        'Die Dateien der Sicherung werden gelesen und mit dem Siegel im öffentlichen Log verglichen…',
    'Sprawdzam próbkę starszej wersji z pieczęcią w publicznym dzienniku…':
        'Eine Stichprobe einer älteren Version wird mit ihrem Siegel im öffentlichen Log verglichen…',
    'Audyt z pieczęcią: próbka wersji {label} zgodna z publicznym dziennikiem.':
        'Siegelprüfung: Die Stichprobe der Version {label} stimmt mit dem öffentlichen Log überein.',
    'UWAGA — audyt z pieczęcią, wersja {label}: {details}':
        'WARNUNG — Siegelprüfung, Version {label}: {details}',
    'Przekaż…':
        'Übergeben…',
    'Zapisuje tę wersję pliku i otwiera ją w Sigelith Handover — odbiorca potwierdzi odbiór własnym kluczem':
        'Speichert diese Version der Datei und öffnet sie in Sigelith Handover — der Empfänger bestätigt den Erhalt mit seinem eigenen Schlüssel',
    'Przekazanie z dowodem doręczenia':
        'Mit Übergabenachweis übergeben',
    'Przekazanie z dowodem doręczenia robi Sigelith Desktop (od wersji 3.0.1): odbiorca potwierdza odbiór własnym kluczem, a chwila doręczenia trafia do publicznego dziennika. Na tym komputerze go nie ma albo jest w starszej wersji. Otworzyć stronę programu?':
        'Die Übergabe mit Übergabenachweis übernimmt Sigelith Desktop (ab Version 3.0.1): Der Empfänger bestätigt den Erhalt mit seinem eigenen Schlüssel, und der Zeitpunkt der Übergabe wird im öffentlichen Log festgehalten. Auf diesem Computer ist es nicht installiert oder nur in einer älteren Version. Die Seite des Programms öffnen?',
    'Zapisz plik do przekazania':
        'Datei für die Übergabe speichern',
    'Otwieram Sigelith Handover z plikiem „{name}” — wybierz odbiorcę.':
        'Sigelith Handover wird mit „{name}“ geöffnet — wähle den Empfänger.',
    'Kapsuły czasu…':
        'Zeitkapseln…',
    'Pliki zapieczętowane w tej kopii do daty — klucze wydają dopiero po niej sieć drand i serwer kluczy Sigelith':
        'Dateien, die in dieser Sicherung bis zu einem Datum versiegelt sind — die Schlüssel geben das drand-Netzwerk und der Sigelith-Schlüsselserver erst danach frei',
    'Wskaż najpierw folder kopii — kapsuła leży w kopii.':
        'Wähle zuerst den Sicherungsordner — die Kapsel liegt in der Sicherung.',
    'Kapsuły czasu':
        'Zeitkapseln',
    'Kapsuła pieczętuje wybrany folder do chwili, którą wskażesz. Otwierają ją dowolne dwie z trzech części: runda sieci drand z tej chwili, udział serwera kluczy Sigelith (wydawany dopiero po tej chwili — to zasada operatora, nie kryptografia) i kod odzyskiwania zapisany obok kapsuły. Kto ma tę kopię, ma więc i kod: do wcześniejszego otwarcia wystarczy mu, że operator złamie swoją zasadę. Po tej chwili otworzy ją każdy, kto ma jej pliki. Kapsuła leży w tej kopii, nie na serwerze; otwiera ją strona sigelith.org/capsule/.':
        'Die Kapsel versiegelt den gewählten Ordner bis zu dem Moment, den du festlegst. Zwei beliebige von drei Teilen öffnen sie: die drand-Runde für diesen Moment, der Anteil des Sigelith-Schlüsselservers (erst nach diesem Moment freigegeben — eine Regel des Betreibers, keine Kryptografie) und der Wiederherstellungscode, der neben der Kapsel gespeichert ist. Wer diese Sicherung hat, hat also auch den Code: Für ein vorzeitiges Öffnen braucht er nur noch, dass der Betreiber seine Regel bricht. Nach diesem Moment kann sie jeder öffnen, der ihre Dateien hat. Die Kapsel liegt in dieser Sicherung, nicht auf einem Server; geöffnet wird sie auf der Seite sigelith.org/capsule/.',
    'Wybierz kapsułę z listy albo utwórz nową.':
        'Wähle eine Kapsel aus der Liste oder erstelle eine neue.',
    'Nowa kapsuła…':
        'Neue Kapsel…',
    'Pieczętuje wybrany folder do daty':
        'Versiegelt einen gewählten Ordner bis zu einem Datum',
    'Pokaż w folderze':
        'Im Ordner anzeigen',
    'Otwiera folder kapsuły w Eksploratorze':
        'Öffnet den Ordner der Kapsel im Datei-Explorer',
    'Otwórz na stronie':
        'Auf der Website öffnen',
    'Strona sigelith.org/capsule/ otwiera kapsułę po jej dacie':
        'Die Seite sigelith.org/capsule/ öffnet die Kapsel nach ihrem Datum',
    'można otworzyć':
        'kann geöffnet werden',
    'zamknięta':
        'versiegelt',
    'W tej kopii nie ma jeszcze kapsuł czasu.':
        'In dieser Sicherung gibt es noch keine Zeitkapseln.',
    'Ta kapsuła da się otworzyć na stronie sigelith.org/capsule/ — wskaż jej pliki.':
        'Diese Kapsel lässt sich auf der Seite sigelith.org/capsule/ öffnen — wähle dort ihre Dateien.',
    'Kapsuła jest zamknięta do daty z listy. Kod odzyskiwania leży w pliku obok niej.':
        'Die Kapsel ist bis zum Datum in der Liste versiegelt. Der Wiederherstellungscode liegt in einer Datei neben ihr.',
    'Wybierz folder do zapieczętowania':
        'Ordner zum Versiegeln wählen',
    'Pieczętuję „{name}” — kilka sekund na krzywej eliptycznej…':
        '„{name}“ wird versiegelt — ein paar Sekunden auf der elliptischen Kurve…',
    'kapsuła czasu':
        'Zeitkapsel',
    'Kapsuła zapieczętowana':
        'Kapsel versiegelt',
    '„{name}” otworzy się najwcześniej {when}.\n\nKod odzyskiwania (skopiowany do schowka, zapisany też obok kapsuły):\n\n{code}\n\nZapisz go w bezpiecznym miejscu. Przed datą otwarcia sam niczego nie otwiera; po niej zastępuje jeden z kluczy, gdyby był niedostępny.':
        '„{name}“ öffnet sich frühestens am {when}.\n\nWiederherstellungscode (in die Zwischenablage kopiert, auch neben der Kapsel gespeichert):\n\n{code}\n\nBewahre ihn an einem sicheren Ort auf. Vor dem Öffnungsdatum öffnet er allein nichts; danach ersetzt er einen der Schlüssel, falls einer nicht verfügbar ist.',
    'Nie udało się zapieczętować: {error}':
        'Versiegeln fehlgeschlagen: {error}',
    'Nowa kapsuła czasu':
        'Neue Zeitkapsel',
    'Otworzy się najwcześniej':
        'Öffnet sich frühestens am',
    'kapsuła':
        'Kapsel',
    'Chwila otwarcia musi być w przyszłości.':
        'Der Öffnungszeitpunkt muss in der Zukunft liegen.',
    'Na bieżąco':
        'Laufend',
    'Zmiany w folderach źródłowych trafiają do dzisiejszej wersji kopii kilka minut po zapisie, a po podłączeniu dysku kopia od razu się synchronizuje. Jedna wersja na dzień; ze znacznikami czasu zamyka ją pieczęć następnego dnia.':
        'Änderungen in den Quellordnern kommen wenige Minuten nach dem Speichern in die heutige Sicherungsversion, und beim Anschließen des Laufwerks wird die Sicherung sofort synchronisiert. Eine Version pro Tag; mit Zeitstempeln wird sie am nächsten Tag durch ein Siegel abgeschlossen.',
    'Na bieżąco — po każdej zmianie i po podłączeniu dysku':
        'Laufend — nach jeder Änderung und beim Anschließen des Laufwerks',
    'Dla dysku podłączonego na stałe albo często: zmiany trafiają do kopii kilka minut po zapisie, a po podłączeniu dysku kopia od razu się synchronizuje.':
        'Für ein Laufwerk, das dauerhaft oder oft angeschlossen ist: Änderungen kommen wenige Minuten nach dem Speichern in die Sicherung, und beim Anschließen des Laufwerks wird die Sicherung sofort synchronisiert.',
    'Kopia będzie na bieżąco: zmiany trafią do dzisiejszej wersji kilka minut po zapisie, a po podłączeniu dysku kopia od razu się zsynchronizuje.':
        'Die Sicherung bleibt laufend aktuell: Änderungen kommen wenige Minuten nach dem Speichern in die heutige Version, und beim Anschließen des Laufwerks wird die Sicherung sofort synchronisiert.',
    'przywracanie':
        'Wiederherstellung',
    'Nowa kopia krok po kroku':
        'Neue Sicherung Schritt für Schritt',
    # płyty archiwalne (disc/export.py)
    'Spis wersji nie zgadza się z jej pieczęcią, więc z tej wersji nie da się przygotować płyty. Sprawdź wersję audytem treści.':
        'Die Dateiliste der Version stimmt nicht mit ihrem Siegel überein, daher lässt sich aus dieser Version keine Disc vorbereiten. Prüfe die Version mit der Inhaltsprüfung.',
    'W kopii brakuje plików ze spisu wersji: {files}':
        'In der Sicherung fehlen Dateien aus der Dateiliste der Version: {files}',
    'Folder na zawartość płyty nie jest pusty: {path}':
        'Der Ordner für den Inhalt der Disc ist nicht leer: {path}',
    'Płyta: zapisywanie plików…':
        'Disc: Dateien werden geschrieben…',
    'Płyta: pieczęć, opis i sumy kontrolne…':
        'Disc: Siegel, Beschreibung und Prüfsummen…',
    'Tych plików nie da się odtworzyć z kopii w postaci zgodnej ze spisem wersji: {files}':
        'Diese Dateien lassen sich nicht in einer zur Dateiliste der Version passenden Form aus der Sicherung wiederherstellen: {files}',
    # płyty archiwalne: PAR2 (disc/par2.py, disc/export.py)
    'Ścieżka folderu na zawartość płyty jest za długa ({length} znaków) — wybierz folder bliżej katalogu głównego dysku.':
        'Der Pfad des Ordners für den Inhalt der Disc ist zu lang ({length} Zeichen) — wähle einen Ordner näher am Stammverzeichnis des Laufwerks.',
    'Płyta: dane naprawcze PAR2, zestaw {number} z {count}…':
        'Disc: PAR2-Wiederherstellungsdaten, Satz {number} von {count}…',
    'Płyta: sprawdzanie danych naprawczych, zestaw {number} z {count}…':
        'Disc: Prüfung mit den Wiederherstellungsdaten, Satz {number} von {count}…',
    'Płyta: naprawa z danych naprawczych, zestaw {number} z {count}…':
        'Disc: Reparatur mit den Wiederherstellungsdaten, Satz {number} von {count}…',
    'Nie udało się utworzyć danych naprawczych PAR2: {error}':
        'Die PAR2-Wiederherstellungsdaten konnten nicht erstellt werden: {error}',
    # płyty archiwalne: obraz płyty (disc/image.py)
    'Nazwy za długie dla płyty (najwyżej {limit} znaków w jednej nazwie): {files}':
        'Namen zu lang für eine Disc (höchstens {limit} Zeichen pro Name): {files}',
    'Płyta: obraz płyty (UDF)…':
        'Disc: Abbild der Disc (UDF)…',
    'Windows nie zbudował obrazu płyty: {error}':
        'Windows konnte das Abbild der Disc nicht erstellen: {error}',
    'Zawartość nie mieści się na płycie: {need} MB, a płyta mieści {capacity} MB.':
        'Der Inhalt passt nicht auf die Disc: {need} MB, die Disc fasst aber nur {capacity} MB.',
    'Windows nie zamontował obrazu płyty.':
        'Windows konnte das Abbild der Disc nicht einbinden.',
    # płyty archiwalne: sprawdzanie płyty i ścieżki (disc/verify.py, disc/export.py)
    'Sprawdzanie płyty przerwane.':
        'Prüfung der Disc abgebrochen.',
    'pliki spoza spisu sum: {files}':
        'Dateien außerhalb der Prüfsummenliste: {files}',
    'spis sum różni się od zapisanego w rejestrze płyt':
        'die Prüfsummenliste weicht von der im Disc-Verzeichnis gespeicherten ab',
    'Płyta {label} ma problemy — {details}.':
        'Die Disc {label} hat Probleme — {details}.',
    'Płyta {label} jest cała: wszystkie pliki zgodne z sumami ({count}).':
        'Die Disc {label} ist unversehrt: alle Dateien stimmen mit den Prüfsummen überein ({count}).',
    'To nie jest płyta archiwalna Sigelith Backup (brak opisu {name}).':
        'Das ist keine Archiv-Disc von Sigelith Backup ({name} fehlt).',
    'Spis sum na płycie jest nieczytelny: {error}':
        'Die Prüfsummenliste auf der Disc ist nicht lesbar: {error}',
    'Płyta: sprawdzanie plików…':
        'Disc: Dateien werden geprüft…',
    'Płyta: sprawdzanie pieczęci…':
        'Disc: Siegel wird geprüft…',
    'Brak plików pieczęci na płycie: {error}':
        'Siegeldateien fehlen auf der Disc: {error}',
    'Spis wersji na płycie ma nieznany format.':
        'Die Dateiliste der Version auf der Disc hat ein unbekanntes Format.',
    'Pieczęć na płycie nie zgadza się ze spisem plików.':
        'Das Siegel auf der Disc passt nicht zur Dateiliste.',
    'Potwierdzenie Sigelith na płycie się nie sprawdza: {problems}':
        'Die Sigelith-Bestätigung auf der Disc ist nicht stimmig: {problems}',
    'Pliki na płycie różnią się od oznakowanego spisu: {files}':
        'Dateien auf der Disc weichen von der gestempelten Liste ab: {files}',
    'Dowody plików na płycie nie prowadzą do korzenia pieczęci: {files}':
        'Dateinachweise auf der Disc führen nicht zur Wurzel des Siegels: {files}',
    'Spis wersji zawiera ścieżki niedozwolone na płycie: {files}':
        'Die Dateiliste der Version enthält Pfade, die auf einer Disc nicht erlaubt sind: {files}',
    # płyty archiwalne: ścieżki z obcej płyty (disc/verify.py)
    'ścieżki niedozwolone: {files}':
        'nicht erlaubte Pfade: {files}',
    # płyty archiwalne: poprawki po przeglądzie poprawności (disc/par2.py, disc/export.py)
    'PAR2 objął {done} z {count} plików zestawu — dane naprawcze byłyby niepełne.':
        'PAR2 hat {done} von {count} Dateien des Satzes erfasst — die Wiederherstellungsdaten wären unvollständig.',
    'Nie udało się uruchomić programu par2: {error}':
        'Das Programm par2 konnte nicht gestartet werden: {error}',
    'Za mało miejsca na dysku z folderem płyty: potrzeba ok. {need} GB, wolne {free} GB.':
        'Zu wenig Platz auf dem Laufwerk mit dem Disc-Ordner: etwa {need} GB nötig, {free} GB frei.',
    'Zapis w folderze płyty się nie udał: {error}':
        'Das Schreiben in den Disc-Ordner ist fehlgeschlagen: {error}',
    'Nie znam rozmiaru części plików — podaj hasło kopii, żeby policzyć miejsce na płycie.':
        'Die Größe einiger Dateien ist unbekannt — gib das Passwort der Sicherung ein, um den Platz auf der Disc zu berechnen.',
    # płyty archiwalne: poprawki po przeglądzie stabilności (disc/par2.py, disc/export.py)
    'par2 zakończył się błędem (kod {code}): {error}':
        'par2 wurde mit einem Fehler beendet (Code {code}): {error}',
    'Tych plików z kopii nie da się teraz odczytać, bo są otwarte w innym programie: {files}. Zamknij ten program i spróbuj ponownie.':
        'Diese Dateien der Sicherung lassen sich gerade nicht lesen, weil ein anderes Programm sie geöffnet hat: {files}. Schließe dieses Programm und versuche es erneut.',
    # silnik kopii: nazwa pliku z niesparowanym znakiem zastępczym UTF-16 (snapshot.py, engine.py)
    'Tych plików nie ma w kopii, bo ich nazwy zawierają uszkodzony znak, którego kopia nie zapisze: {files}. Zmień ich nazwy, a trafią do następnej kopii.':
        'Diese Dateien fehlen in der Sicherung, weil ihre Namen ein beschädigtes Zeichen enthalten, das die Sicherung nicht speichern kann: {files}. Benenne sie um, dann kommen sie in die nächste Sicherung.',
    # płyty archiwalne, etap 4b: podpisy „2 z 3” (disc/export.py, disc/verify.py); słowa jak na stronie Sigelith
    'Podpisów strażników dziennika nie udało się pobrać ({error}) — płyta ma pieczęć bez nich.':
        'Die Signaturen der Mitunterzeichner des Protokolls ließen sich nicht herunterladen ({error}) — die Disc hat das Siegel ohne sie.',
    'UWAGA: część podpisów pod stempel pobranych z Sigelith się nie zgadza ({names}) — na płytę trafiły tylko zgodne. Sprawdź stempel na stronie {page}':
        'ACHTUNG: Ein Teil der von Sigelith geladenen Signaturen zum Stempel stimmt nicht ({names}) — auf die Disc kamen nur die passenden. Prüfe den Stempel unter {page}',
    'Stempel ma na razie {valid} z 3 podpisów — strażnicy dziennika podpisują go zwykle w ciągu minuty. Płytę można przygotować ponownie później.':
        'Der Stempel hat bisher {valid} von 3 Signaturen — die Mitunterzeichner des Protokolls signieren ihn meist innerhalb einer Minute. Die Disc lässt sich später erneut vorbereiten.',
    'Podpisy strażników dziennika na płycie nie dotyczą tej pieczęci.':
        'Die Signaturen der Mitunterzeichner auf der Disc betreffen nicht dieses Siegel.',
    'Podpisy pod stempel zapisane na płycie się nie zgadzają: {names}.':
        'Die auf der Disc gespeicherten Signaturen zum Stempel stimmen nicht: {names}.',
    # płyty archiwalne, etap 5: płyta szyfrowana age (disc/encryption.py, disc/verify.py)
    'Podaj hasło płyty — bez niego nikt, także Ty, nie odczyta płyty.':
        'Gib das Passwort der Disc ein — ohne es kann niemand die Disc lesen, auch du nicht.',
    'Hasło płyty powinno mieć co najmniej {count} znaków — płyta leży latami poza Twoją kontrolą.':
        'Das Passwort der Disc sollte mindestens {count} Zeichen haben — die Disc liegt jahrelang außerhalb deiner Kontrolle.',
    'W haśle płyty używaj tylko znaków z angielskiej klawiatury, bez polskich liter i bez spacji na początku i końcu — po latach wpiszesz je na każdym komputerze.':
        'Verwende im Passwort der Disc nur Zeichen einer englischen Tastatur — ohne Umlaute oder Akzente und ohne Leerzeichen am Anfang oder Ende —, damit du es noch in Jahren an jedem Computer eingeben kannst.',
    'Na płycie brakuje klucza płyty ({name}): {error}':
        'Auf der Disc fehlt der Schlüssel der Disc ({name}): {error}',
    'Hasło płyty się nie zgadza.':
        'Das Passwort der Disc stimmt nicht.',
    'Klucz płyty ({name}) jest uszkodzony: {error}':
        'Der Schlüssel der Disc ({name}) ist beschädigt: {error}',
    'Treść płyty szyfrowanej sprawdzisz po podaniu hasła płyty.':
        'Den Inhalt der verschlüsselten Disc prüfst du nach Eingabe des Passworts der Disc.',
    # płyty archiwalne, etap 6: archiwum ad hoc (disc/archive.py, disc/export.py, engine.py)
    'Archiwum „{name}” ma już pełną pieczęć — można je nagrać na płytę.':
        'Das Archiv „{name}“ hat jetzt ein vollständiges Siegel — es kann auf eine Disc gebrannt werden.',
    'Archiwum: liczenie sum kontrolnych…':
        'Archiv: Prüfsummen werden berechnet…',
    'Archiwum: wyszukiwanie plików…':
        'Archiv: Dateien werden gesucht…',
    'Archiwum: znakowanie czasem Sigelith (wysyłana jest tylko suma kontrolna)…':
        'Archiv: Zeitstempel bei Sigelith (es wird nur eine Prüfsumme gesendet)…',
    'Nazwa archiwum jest za długa (najwyżej {count} znaków).':
        'Der Name des Archivs ist zu lang (höchstens {count} Zeichen).',
    'Nie ma takiego pliku ani folderu: {path}':
        'Diese Datei oder dieser Ordner existiert nicht: {path}',
    'Nie wskazano plików ani folderów do archiwum.':
        'Für das Archiv wurden keine Dateien oder Ordner ausgewählt.',
    'Opis archiwum jest nieczytelny: {error}':
        'Die Beschreibung des Archivs ist nicht lesbar: {error}',
    'Pieczęć archiwum się nie potwierdza: {problems}':
        'Das Siegel des Archivs bestätigt sich nicht: {problems}',
    'Spis archiwum nie zgadza się z jego pieczęcią — z tego archiwum nie da się przygotować płyty.':
        'Die Dateiliste des Archivs passt nicht zu seinem Siegel — aus diesem Archiv lässt sich keine Disc vorbereiten.',
    'Te pliki zmieniły się od utworzenia archiwum: {files}.':
        'Diese Dateien haben sich seit dem Anlegen des Archivs geändert: {files}.',
    'Tych plików nie da się odczytać: {files}':
        'Diese Dateien lassen sich nicht lesen: {files}',
    'Tych plików nie da się teraz odczytać, bo są otwarte w innym programie: {files}. Zamknij ten program i spróbuj ponownie.':
        'Diese Dateien lassen sich gerade nicht lesen, weil ein anderes Programm sie geöffnet hat: {files}. Schließe dieses Programm und versuche es erneut.',
    'Tych plików nie ma już tam, gdzie były przy tworzeniu archiwum: {files}.':
        'Diese Dateien liegen nicht mehr dort, wo sie beim Anlegen des Archivs lagen: {files}.',
    'Tych plików nie ma w archiwum, bo ich nazwy zawierają uszkodzony znak: {files}. Zmień ich nazwy i utwórz archiwum ponownie.':
        'Diese Dateien fehlen im Archiv, weil ihre Namen ein beschädigtes Zeichen enthalten: {files}. Benenne sie um und lege das Archiv erneut an.',
    'Utwórz nowe archiwum z obecnych plików.':
        'Lege ein neues Archiv aus den aktuellen Dateien an.',
    'W wybranych folderach są nowe pliki, których to archiwum nie obejmuje: {files}':
        'In den ausgewählten Ordnern gibt es neue Dateien, die dieses Archiv nicht enthält: {files}',
    'W wybranych miejscach nie ma żadnych plików.':
        'An den ausgewählten Orten gibt es keine Dateien.',
    'Wybrane miejsca zachodzą na siebie: {paths}':
        'Die ausgewählten Orte überschneiden sich: {paths}',
    # płyty archiwalne, etap 7: zestawy kilku płyt i części dużych plików (disc/sets.py, disc/export.py)
    'Te pliki są większe niż płyta, a ich nazwa albo ścieżka jest za długa albo niedozwolona na płycie, więc nie da się ich podzielić na części: {files}. Wybierz pliki bez nich.':
        'Diese Dateien sind größer als eine Disc, und ihr Name oder Pfad ist zu lang oder auf einer Disc nicht erlaubt, deshalb lassen sie sich nicht in Teile aufteilen: {files}. Wähle die Dateien ohne sie aus.',
    'Te pliki zmieniły się od zapisu poprzedniej płyty zestawu, więc ich części nie złożyłyby się w całość: {files}. Przygotuj zestaw od nowa.':
        'Diese Dateien haben sich seit dem Schreiben der vorherigen Disc des Satzes geändert, ihre Teile ließen sich also nicht mehr zusammenfügen: {files}. Bereite den Satz neu vor.',
    'Na płycie tej pojemności nie zmieszczą się nawet opis płyty, pieczęć i narzędzia.':
        'Auf eine Disc dieser Kapazität passen nicht einmal die Beschreibung der Disc, das Siegel und die Werkzeuge.',
    # płyty archiwalne, etap 8: przywracanie z płyty i dowód pliku (disc/restore.py)
    'Płyta jest zaszyfrowana — podaj hasło płyty.':
        'Die Disc ist verschlüsselt — gib das Passwort der Disc ein.',
    'Część dowodów plików na płycie nie prowadzi do pieczęci ({count}) — te pliki przywrócę bez porównania z pieczęcią. Sprawdź płytę.':
        'Einige Dateinachweise auf der Disc führen nicht zum Siegel ({count}) — diese Dateien werden ohne Abgleich mit dem Siegel wiederhergestellt. Prüfe die Disc.',
    'Płyta zawiera ścieżki niedozwolone — tych plików nie przywrócę: {files}':
        'Die Disc enthält unzulässige Pfade — diese Dateien werden nicht wiederhergestellt: {files}',
    'Archiwum {name} na płycie jest nieczytelne: {error}':
        'Das Archiv {name} auf der Disc ist nicht lesbar: {error}',
    'Ta płyta nie ma dowodów pojedynczych plików (płyta bez pieczęci albo z kopii sprzed wersji 3.0).':
        'Diese Disc hat keine Nachweise für einzelne Dateien (Disc ohne Siegel oder aus einer Sicherung vor Version 3.0).',
    'Oświadczenie pieczęci na płycie nie zgadza się z pieczęcią płyty.':
        'Die Siegelerklärung auf der Disc passt nicht zum Siegel der Disc.',
    'Gdy nagrywano płytę, pieczęć nie miała jeszcze podpisu tygodnia — pełny dowód pobierzesz po skrócie pieczęci: {page}':
        'Beim Brennen hatte das Siegel noch keine Wochensignatur — den vollständigen Nachweis gibt es über die Prüfsumme des Siegels: {page}',
    'Dowód pliku z płyty się nie sprawdza: {problems}':
        'Der Dateinachweis von der Disc lässt sich nicht bestätigen: {problems}',
    'Tego pliku nie ma w dowodach plików tej płyty: {file}':
        'Diese Datei ist nicht unter den Dateinachweisen dieser Disc: {file}',
    'Ta płyta nie należy do zestawu {set} — włóż płytę z tego zestawu.':
        'Diese Disc gehört nicht zum Satz {set} — lege eine Disc aus diesem Satz ein.',
    '{file}: brak w archiwum {archive} na płycie':
        '{file}: fehlt im Archiv {archive} auf der Disc',
    '{file}: część {number} nieczytelna: {error}':
        '{file}: Teil {number} ist nicht lesbar: {error}',
    '{file}: część {number} ma inny rozmiar niż w opisie płyty.':
        '{file}: Teil {number} hat eine andere Größe als in der Beschreibung der Disc.',
    'Treść pliku z płyty nie zgadza się z pieczęcią — plik jest uszkodzony albo podmieniony. Sprawdź płytę i napraw ją danymi naprawczymi PAR2.':
        'Der Inhalt der Datei auf der Disc passt nicht zum Siegel — die Datei ist beschädigt oder ausgetauscht. Prüfe die Disc und repariere sie mit den PAR2-Wiederherstellungsdaten.',
    # płyty archiwalne, etap 8: plik z dowodów, którego nie ma na płycie (disc/restore.py)
    'Tych plików z dowodów nie ma na płycie: {files}. Sprawdź płytę.':
        'Diese Dateien aus den Dateinachweisen fehlen auf der Disc: {files}. Prüfe die Disc.',
    # płyty archiwalne, etap 9: nagrywanie przez IMAPI2 (disc/burn.py, disc/image.py)
    'Płyta: przygotowanie napędu…':
        'Disc: Laufwerk wird vorbereitet…',
    'Płyta: nagrywanie…':
        'Disc: wird gebrannt…',
    'Płyta: zamykanie płyty…':
        'Disc: Disc wird abgeschlossen…',
    'W napędzie nie ma płyty.':
        'Im Laufwerk liegt keine Disc.',
    'Napęd nie obsługuje tej płyty.':
        'Das Laufwerk unterstützt diese Disc nicht.',
    'Płyta jest włożona odwrotnie.':
        'Die Disc liegt verkehrt herum im Laufwerk.',
    'Płyta jeszcze się nie przygotowała — spróbuj za chwilę.':
        'Die Disc ist noch nicht bereit — versuche es gleich noch einmal.',
    'Napęd jest zajęty przez inny program.':
        'Das Laufwerk wird von einem anderen Programm verwendet.',
    'Płyta jest zabezpieczona przed zapisem.':
        'Die Disc ist schreibgeschützt.',
    'Napęd nie odpowiedział w wyznaczonym czasie.':
        'Das Laufwerk hat nicht rechtzeitig geantwortet.',
    'Tej płyty nie da się nagrać w tym napędzie.':
        'Diese Disc lässt sich in diesem Laufwerk nicht brennen.',
    'Obraz nie zmieści się na tej płycie.':
        'Das Abbild passt nicht auf diese Disc.',
    'Płyta nie jest pusta.':
        'Die Disc ist nicht leer.',
    'Windows nie nagrywa płyt z danymi w tym napędzie.':
        'Windows kann in diesem Laufwerk keine Daten-Discs brennen.',
    'W napędzie nie ma płyty — włóż czystą płytę.':
        'Im Laufwerk liegt keine Disc — lege eine leere Disc ein.',
    'Napęd zgłasza, że płyta jest uszkodzona albo nieobsługiwana.':
        'Das Laufwerk meldet, dass die Disc beschädigt oder nicht unterstützt ist.',
    'Płyta nie jest pusta — archiwum nagrywamy tylko na czystą płytę, jedną zamkniętą sesją.':
        'Die Disc ist nicht leer — das Archiv wird nur auf eine leere Disc gebrannt, in einer abgeschlossenen Sitzung.',
    'To płyta wielokrotnego zapisu — archiwum na niej da się nadpisać albo skasować. Na archiwum lepsza jest płyta jednokrotnego zapisu, najlepiej M-DISC.':
        'Das ist eine wiederbeschreibbare Disc — ein Archiv darauf lässt sich überschreiben oder löschen. Für ein Archiv ist eine einmal beschreibbare Disc besser, am besten M-DISC.',
    'Płytę BD-R XL odczytają tylko napędy BDXL — starsze napędy Blu-ray już nie.':
        'Eine BD-R-XL-Disc lesen nur BDXL-Laufwerke — ältere Blu-ray-Laufwerke nicht.',
    'Napęd jest zajęty przez inny program ({owner}) — zamknij go i spróbuj ponownie.':
        'Das Laufwerk wird von einem anderen Programm verwendet ({owner}) — schließe es und versuche es erneut.',
    'Na tej płycie ({name}) nie nagramy archiwum — włóż czystą płytę DVD±R albo BD-R.':
        'Auf diese Disc ({name}) lässt sich kein Archiv brennen — lege eine leere DVD±R oder BD-R ein.',
    'Obraz ({need} MB) nie zmieści się na tej płycie (wolne {free} MB).':
        'Das Abbild ({need} MB) passt nicht auf diese Disc ({free} MB frei).',
    'Obraz płyty nie przeszedł sprawdzenia — nie nagram go: {details}':
        'Das Abbild der Disc hat die Prüfung nicht bestanden — es wird nicht gebrannt: {details}',
    'Napęd nie odpowiada: {error}':
        'Das Laufwerk antwortet nicht: {error}',
    'Nie udało się otworzyć obrazu płyty: {error}':
        'Das Abbild der Disc konnte nicht geöffnet werden: {error}',
    'Płyta {label} nie pojawiła się w napędzie — włóż ją i spróbuj ponownie.':
        'Die Disc {label} ist im Laufwerk nicht erschienen — lege sie ein und versuche es erneut.',
    'Nagrywanie się nie udało: {error}':
        'Das Brennen ist fehlgeschlagen: {error}',
    'Za mało miejsca na dysku na obraz płyty: potrzeba ok. {need} GB, wolne {free} GB.':
        'Nicht genug Platz auf dem Datenträger für das Abbild der Disc: etwa {need} GB nötig, {free} GB frei.',
    # płyty archiwalne, etap 10a: okno „Płyty archiwalne” (ui/disc_dialog.py)
    'Płyty archiwalne…':
        'Archiv-Discs…',
    'Rejestr płyt archiwalnych: co jest na której płycie, gdzie leży i kiedy ją sprawdzić':
        'Verzeichnis der Archiv-Discs: was auf welcher Disc ist, wo sie liegt und wann sie zu prüfen ist',
    'Płyty archiwalne':
        'Archiv-Discs',
    'Etykieta':
        'Bezeichnung',
    'Nagrana':
        'Gebrannt',
    'Nośnik':
        'Medium',
    'Zawartość':
        'Inhalt',
    'Pieczęć':
        'Siegel',
    'Miejsce':
        'Ort',
    'Następne sprawdzenie':
        'Nächste Prüfung',
    'pełna':
        'vollständig',
    'czeka na Bitcoin':
        'wartet auf Bitcoin',
    'czeka na podpis tygodnia':
        'wartet auf die Wochensignatur',
    'czeka na Sigelith':
        'wartet auf Sigelith',
    'Zatrzymuje sprawdzanie — płyta zostaje nietknięta':
        'Hält die Prüfung an — die Disc bleibt unberührt',
    'Inny folder (kopia płyty na dysku)…':
        'Anderer Ordner (Kopie der Disc auf einem Laufwerk)…',
    'Płyta:':
        'Disc:',
    'Rejestr płyt leży tylko na tym komputerze i w katalogach kopii — do Sigelith nie trafia z niego nic. Płytę sprawdzaj co dwa lata: program przeczyta każdy plik, sprawdzi sumy i pieczęć, a wynik zapisze tutaj.':
        'Das Disc-Verzeichnis liegt nur auf diesem Computer und in den Sicherungsordnern — nichts davon geht an Sigelith. Prüfe jede Disc alle zwei Jahre: Das Programm liest jede Datei, prüft Prüfsummen und Siegel und speichert das Ergebnis hier.',
    'Płyty z rejestru — zaznacz płytę, żeby zobaczyć szczegóły':
        'Discs im Verzeichnis — wähle eine Disc, um die Einzelheiten zu sehen',
    'Szukaj pliku na płytach — część nazwy albo ścieżki':
        'Datei auf den Discs suchen — Teil des Namens oder Pfads',
    'Pokazuje, na której płycie leży plik — według list plików w rejestrze':
        'Zeigt, auf welcher Disc eine Datei liegt — anhand der Dateilisten im Verzeichnis',
    'Sprawdź płytę…':
        'Disc prüfen…',
    'Czyta każdy plik płyty i sprawdza sumy, pieczęć i dowody plików; wynik trafia do rejestru':
        'Liest jede Datei der Disc und prüft Prüfsummen, Siegel und Dateinachweise; das Ergebnis kommt ins Verzeichnis',
    'Wczytaj rejestr…':
        'Verzeichnis übernehmen…',
    'Dołącza rejestr z płyty (folder „catalog”) albo z katalogu kopii — np. na nowym komputerze':
        'Übernimmt das Verzeichnis von einer Disc (Ordner „catalog“) oder aus einem Sicherungsordner — z. B. auf einem neuen Computer',
    'Miejsce przechowywania…':
        'Aufbewahrungsort…',
    'Zapisuje, gdzie leży zaznaczona płyta':
        'Speichert, wo die ausgewählte Disc liegt',
    'Zamyka okno':
        'Schließt das Fenster',
    'Czas sprawdzić płyty (co dwa lata): {labels}.':
        'Zeit, diese Discs zu prüfen (alle zwei Jahre): {labels}.',
    'Zaznacz płytę, żeby zobaczyć szczegóły.':
        'Wähle eine Disc, um die Einzelheiten zu sehen.',
    'W rejestrze nie ma jeszcze płyt — pojawią się tu po nagraniu albo po wczytaniu rejestru z płyty.':
        'Im Verzeichnis gibt es noch keine Discs — sie erscheinen hier nach dem Brennen oder nach dem Übernehmen des Verzeichnisses von einer Disc.',
    'Płyta {label} (nr {number}), nagrana {date} UTC.':
        'Disc {label} (Nr. {number}), gebrannt am {date} UTC.',
    'Płyta {disc} z {discs} zestawu {set}.':
        'Disc {disc} von {discs} des Satzes {set}.',
    'Źródło: archiwum „{name}”.':
        'Quelle: Archiv „{name}“.',
    'Źródło: wersja kopii {version}.':
        'Quelle: Sicherungsversion {version}.',
    'SHA-256 obrazu płyty: {sha}':
        'SHA-256 des Disc-Abbilds: {sha}',
    'Sprawdzenie {date}: {summary}':
        'Prüfung {date}: {summary}',
    '(część {part})':
        '(Teil {part})',
    'Na płytach z rejestru nie ma takiego pliku.':
        'Auf den Discs im Verzeichnis gibt es keine solche Datei.',
    'Sprawdź płytę':
        'Disc prüfen',
    'Hasło płyty':
        'Passwort der Disc',
    'Płyta {label} jest zaszyfrowana. Bez hasła sprawdzę, czy pliki są nienaruszone, a z hasłem także, czy ich treść zgadza się z pieczęcią.':
        'Die Disc {label} ist verschlüsselt. Ohne Passwort prüfe ich, ob die Dateien unversehrt sind, mit Passwort auch, ob ihr Inhalt zum Siegel passt.',
    'Sprawdzanie płyty {label}…':
        'Disc {label} wird geprüft…',
    'Wczytaj rejestr':
        'Verzeichnis übernehmen',
    'Wskaż płytę, jej folder „catalog” albo katalog kopii':
        'Wähle eine Disc, ihren Ordner „catalog“ oder einen Sicherungsordner',
    'Rejestr wczytany — nowych płyt: {count}.':
        'Verzeichnis übernommen — neue Discs: {count}.',
    'Miejsce przechowywania':
        'Aufbewahrungsort',
    'Gdzie leży płyta {label}? Np. szafa w biurze, sejf u rodziców.':
        'Wo liegt die Disc {label}? Z. B. Schrank im Büro, Safe bei den Eltern.',
    'Nie ma tu rejestru płyt — wskaż płytę, jej folder „catalog” albo katalog kopii.':
        'Hier gibt es kein Disc-Verzeichnis — wähle eine Disc, ihren Ordner „catalog“ oder einen Sicherungsordner.',
    'Rejestr na tej płycie jest zaszyfrowany — podaj hasło płyty.':
        'Das Verzeichnis auf dieser Disc ist verschlüsselt — gib das Passwort der Disc ein.',
    'Listy plików płyt w tym katalogu kopii są zaszyfrowane — podaj hasło kopii.':
        'Die Dateilisten der Discs in diesem Sicherungsordner sind verschlüsselt — gib das Passwort der Sicherung ein.',
    'zestaw {disc}/{discs}':
        'Satz {disc}/{discs}',
    # płyty archiwalne, etap 10a: płyta spoza rejestru dopisana z niej samej
    'Tej płyty nie ma w rejestrze. Dopisać ją na podstawie danych z płyty — razem z wcześniejszymi płytami z jej katalogu?':
        'Diese Disc steht nicht im Verzeichnis. Soll sie anhand der Daten auf der Disc eingetragen werden — zusammen mit den früheren Discs aus ihrem Katalog?',
    'Listę plików płyty szyfrowanej odczytam dopiero z hasłem płyty.':
        'Die Dateiliste einer verschlüsselten Disc kann ich nur mit dem Passwort der Disc lesen.',
    'Płyta {label} jest już w rejestrze — razem z wynikiem sprawdzenia.':
        'Die Disc {label} steht jetzt im Verzeichnis — zusammen mit dem Ergebnis der Prüfung.',
    'Opis płyty {label} jest niepełny — płyty nie da się dopisać do rejestru.':
        'Die Beschreibung der Disc {label} ist unvollständig — die Disc lässt sich nicht ins Verzeichnis eintragen.',
    # płyty archiwalne, etap 10b: kreator nagrania (ui/disc_burn.py) — źródło, płyta, plan
    'Nagraj płytę archiwalną':
        'Archiv-Disc brennen',
    'Nagraj płytę…':
        'Disc brennen…',
    'Kreator: wersja kopii albo archiwum → płyta albo zestaw płyt, sprawdzenie i wpis do rejestru':
        'Assistent: Sicherungsversion oder Archiv → Disc oder Satz von Discs, Prüfung und Eintrag ins Verzeichnis',
    'Co nagrać?':
        'Was soll gebrannt werden?',
    'Krok 1 z 4 — źródło płyty':
        'Schritt 1 von 4 — Quelle der Disc',
    'Wersja kopii':
        'Sicherungsversion',
    'Archiwum wybranych plików i folderów':
        'Archiv ausgewählter Dateien und Ordner',
    'Nowe archiwum…':
        'Neues Archiv…',
    'Nowe archiwum':
        'Neues Archiv',
    'Spis, oświadczenie i znacznik czasu Sigelith dla wybranych plików — potem nagrasz je na płytę':
        'Liste, Erklärung und Sigelith-Zeitstempel für die ausgewählten Dateien — danach kannst du sie auf eine Disc brennen',
    'Wersje kopii pokażą się, gdy na stronie „Przywracanie” wskażesz folder kopii.':
        'Sicherungsversionen erscheinen, sobald du auf der Seite „Wiederherstellung“ den Sicherungsordner wählst.',
    'Przypomnij, gdy pieczęć będzie pełna':
        'Erinnern, wenn das Siegel vollständig ist',
    'Foldery do nagrania — odznacz te, których nie chcesz na płycie:':
        'Ordner zum Brennen — entferne das Häkchen bei denen, die nicht auf die Disc sollen:',
    'Wybierz wersję kopii albo utwórz archiwum przyciskiem „Nowe archiwum…”.':
        'Wähle eine Sicherungsversion oder lege mit „Neues Archiv…“ ein Archiv an.',
    'Wczytywanie źródła…':
        'Quelle wird geladen…',
    '(tylko pliki wprost w tym folderze)':
        '(nur Dateien direkt in diesem Ordner)',
    'Źródło bez pieczęci — płyta będzie miała tylko sumy kontrolne plików.':
        'Die Quelle hat kein Siegel — die Disc enthält nur die Prüfsummen der Dateien.',
    'Pieczęć pełna (podpis tygodnia i kotwica w Bitcoinie) — trafi na płytę w całości.':
        'Das Siegel ist vollständig (Wochensignatur und Bitcoin-Verankerung) — es kommt vollständig auf die Disc.',
    'Pieczęć czeka jeszcze na podpis tygodnia (po zamknięciu tygodnia w Sigelith).':
        'Das Siegel wartet noch auf die Wochensignatur (nach dem Abschluss der Woche in Sigelith).',
    'Pieczęć czeka jeszcze na zapis w Sigelith.':
        'Das Siegel wartet noch auf den Eintrag in Sigelith.',
    'Możesz nagrać płytę teraz — README na płycie powie, gdzie znaleźć pełny dowód — albo poczekać, aż pieczęć będzie pełna.':
        'Du kannst die Disc jetzt brennen — die README auf der Disc sagt, wo der vollständige Nachweis zu finden ist — oder warten, bis das Siegel vollständig ist.',
    'Przypomnę, gdy pieczęć archiwum „{name}” będzie pełna — wtedy nagrasz je na płytę.':
        'Ich erinnere dich, wenn das Siegel des Archivs „{name}“ vollständig ist — dann kannst du es auf eine Disc brennen.',
    'Tworzenie archiwum…':
        'Archiv wird angelegt…',
    'Program policzy sumy wybranych plików i oznakuje ich spis czasem Sigelith — do Sigelith trafia tylko suma kontrolna spisu.':
        'Das Programm berechnet die Prüfsummen der ausgewählten Dateien und versieht ihre Liste mit einem Sigelith-Zeitstempel — an Sigelith geht nur die Prüfsumme der Liste.',
    'Dodaj folder…':
        'Ordner hinzufügen…',
    'Dodaj pliki…':
        'Dateien hinzufügen…',
    'Dodaje folder z całą zawartością':
        'Fügt einen Ordner mit seinem ganzen Inhalt hinzu',
    'Dodaje wybrane pliki':
        'Fügt die ausgewählten Dateien hinzu',
    'Usuń z listy':
        'Aus der Liste entfernen',
    'Usuwa zaznaczone pozycje z listy':
        'Entfernt die markierten Einträge aus der Liste',
    'Nazwa archiwum, np. Zdjęcia 2019–2025':
        'Name des Archivs, z. B. Fotos 2019–2025',
    'Utwórz archiwum':
        'Archiv anlegen',
    'Liczy sumy plików i znakuje spis czasem Sigelith':
        'Berechnet die Prüfsummen der Dateien und versieht die Liste mit einem Sigelith-Zeitstempel',
    'Zamyka okno bez tworzenia archiwum':
        'Schließt das Fenster, ohne ein Archiv anzulegen',
    'Dodaj co najmniej jeden plik albo folder.':
        'Füge mindestens eine Datei oder einen Ordner hinzu.',
    'Na czym nagrać?':
        'Worauf brennen?',
    'Krok 2 z 4 — płyta, dane naprawcze i szyfrowanie':
        'Schritt 2 von 4 — Disc, Wiederherstellungsdaten und Verschlüsselung',
    'Nagraj w nagrywarce':
        'Im Brenner brennen',
    'Tylko obraz ISO — nagram go później':
        'Nur ISO-Abbild — ich brenne es später',
    'Sprawdź płytę w napędzie':
        'Disc im Laufwerk prüfen',
    'Odczytuje rodzaj płyty i wolne miejsce — nic nie zapisuje':
        'Liest die Art der Disc und den freien Platz — schreibt nichts',
    'Rodzaj płyty:':
        'Disc-Typ:',
    'Według niego program liczy miejsce, gdy w napędzie nie ma jeszcze płyty albo przygotowujesz tylko obraz':
        'Danach plant das Programm den Platz, wenn noch keine Disc im Laufwerk liegt oder du nur das Abbild vorbereitest',
    'Płyta M-DISC':
        'M-DISC',
    'Zapisuje w rejestrze, że to płyta M-DISC — przeznaczona do przechowywania przez dziesięciolecia':
        'Vermerkt im Verzeichnis, dass es eine M-DISC ist — gemacht für die Aufbewahrung über Jahrzehnte',
    'Dane naprawcze PAR2:':
        'PAR2-Wiederherstellungsdaten:',
    'Ile danych płyty da się odtworzyć, gdy jej część stanie się nieczytelna':
        'Wie viel der Disc sich wiederherstellen lässt, wenn ein Teil unlesbar wird',
    'Szyfruj płytę hasłem płyty':
        'Disc mit einem Disc-Passwort verschlüsseln',
    'Pliki na płycie zaszyfrowane (age) — bez hasła nikt ich nie odczyta, także Ty':
        'Dateien auf der Disc verschlüsselt (age) — ohne Passwort kann sie niemand lesen, auch du nicht',
    'Hasło z generatora (zalecane)':
        'Passwort vom Generator (empfohlen)',
    'Hasło płyty — kreski są jego częścią':
        'Passwort der Disc — die Bindestriche gehören dazu',
    'Nowe hasło':
        'Neues Passwort',
    'Losuje nowe hasło':
        'Erzeugt ein neues Passwort',
    'Własne hasło':
        'Eigenes Passwort',
    'Własne hasło płyty':
        'Eigenes Passwort der Disc',
    'Zapisz hasło albo po nagraniu wydrukuj kartę płyty — bez hasła nikt nie odczyta płyty. Hasło nie trafia do rejestru.':
        'Schreib das Passwort auf oder drucke nach dem Brennen die Disc-Karte — ohne Passwort kann niemand die Disc lesen. Das Passwort kommt nicht ins Verzeichnis.',
    'Nie znaleziono nagrywarki — możesz przygotować obraz ISO i nagrać go później.':
        'Kein Brenner gefunden — du kannst ein ISO-Abbild vorbereiten und es später brennen.',
    '{kind}: czysta, wolne {size}.':
        '{kind}: leer, {size} frei.',
    '{kind}: płyta nie jest pusta — archiwum nagrywamy tylko na czystą płytę.':
        '{kind}: Die Disc ist nicht leer — das Archiv wird nur auf eine leere Disc gebrannt.',
    'Plan płyt':
        'Disc-Plan',
    'Krok 3 z 4 — ile płyt i gdzie powstaną obrazy':
        'Schritt 3 von 4 — wie viele Discs und wo die Abbilder entstehen',
    'Folder roboczy płyt':
        'Arbeitsordner der Discs',
    'Zachowaj obrazy ISO po nagraniu (np. na drugi egzemplarz płyty)':
        'ISO-Abbilder nach dem Brennen behalten (z. B. für ein zweites Exemplar der Disc)',
    'Bez tego obraz znika po nagraniu i sprawdzeniu płyty':
        'Sonst wird das Abbild nach dem Brennen und Prüfen der Disc gelöscht',
    'Planowanie płyt…':
        'Discs werden geplant…',
    'Płyt: {count} ({media}). Dane: {size}, {files}.':
        'Discs: {count} ({media}). Daten: {size}, {files}.',
    'Pliki większe niż płyta, podzielone na części: {files}.':
        'Dateien, größer als eine Disc, in Teile geteilt: {files}.',
    'Foldery z mnóstwem drobnych plików, spakowane do archiwów tar: {folders}.':
        'Ordner mit sehr vielen kleinen Dateien, in tar-Archive gepackt: {folders}.',
    'Płyta {number}: ok. {size}':
        'Disc {number}: etwa {size}',
    'Płyty zestawu nagrywasz po kolei — program poprosi o każdą następną. Zestaw trzeba skończyć w tym oknie.':
        'Die Discs des Satzes brennst du nacheinander — das Programm bittet um jede nächste. Der Satz muss in diesem Fenster fertig werden.',
    'Wskaż folder na zawartość i obrazy płyt.':
        'Wähle einen Ordner für Inhalt und Abbilder der Discs.',
    'Ścieżka folderu jest za długa — wybierz folder bliżej katalogu głównego dysku.':
        'Der Ordnerpfad ist zu lang — wähle einen Ordner näher am Stammverzeichnis des Laufwerks.',
    'Za mało miejsca na dysku z folderem: potrzeba ok. {need}, wolne {free}.':
        'Zu wenig Platz auf dem Laufwerk des Ordners: etwa {need} nötig, {free} frei.',
    'Sprawdzanie hasła kopii…':
        'Passwort der Sicherung wird geprüft…',
    'Poprzedni krok':
        'Vorheriger Schritt',
    'Następny krok':
        'Nächster Schritt',
    'Zatrzymuje bieżący krok (samego zapisu płyty przerwać się nie da)':
        'Hält den aktuellen Schritt an (das Brennen selbst lässt sich nicht unterbrechen)',
    # płyty archiwalne, etap 10b: kreator nagrania (ui/disc_burn.py) — płyta po płycie, karta płyty
    'Nagrywanie':
        'Brennen',
    'Krok 4 z 4 — płyta po płycie':
        'Schritt 4 von 4 — Disc für Disc',
    'Sprawdza płytę w napędzie i po Twoim potwierdzeniu nagrywa obraz':
        'Prüft die Disc im Laufwerk und brennt das Abbild, nachdem du bestätigt hast',
    'Spróbuj ponownie':
        'Erneut versuchen',
    'Powtarza krok, który się nie udał':
        'Wiederholt den fehlgeschlagenen Schritt',
    'Następna płyta':
        'Nächste Disc',
    'Przygotowuje kolejną płytę zestawu':
        'Bereitet die nächste Disc des Satzes vor',
    'Drukuj kartę płyty…':
        'Disc-Karte drucken…',
    'Karta z hasłem płyty — trzymaj ją osobno od płyty':
        'Karte mit dem Passwort der Disc — getrennt von der Disc aufbewahren',
    'Zapisz kartę płyty (PDF)…':
        'Disc-Karte speichern (PDF)…',
    'Plik z hasłem płyty — tajny jak samo hasło':
        'Datei mit dem Passwort der Disc — so geheim wie das Passwort selbst',
    'Płyta {disc} z {discs} — {label}':
        'Disc {disc} von {discs} — {label}',
    'Program przygotowuje zawartość płyty, obraz ISO i sprawdza obraz — płyta nie jest jeszcze potrzebna.':
        'Das Programm bereitet den Inhalt der Disc und das ISO-Abbild vor und prüft das Abbild — die Disc wird noch nicht gebraucht.',
    'Płyta {label}: zawartość, obraz ISO i sprawdzenie obrazu…':
        'Disc {label}: Inhalt, ISO-Abbild und Prüfung des Abbilds…',
    'Przygotowanie płyty {label}…':
        'Disc {label} wird vorbereitet…',
    'Obraz płyty nie przeszedł sprawdzenia: {details}':
        'Das Abbild der Disc hat die Prüfung nicht bestanden: {details}',
    'Obraz gotowy i sprawdzony: {path} ({size}).':
        'Abbild fertig und geprüft: {path} ({size}).',
    'Płyta {label} jest w rejestrze. Obraz nagrasz dowolnym programem do nagrywania płyt; potem sprawdź płytę w oknie „Płyty archiwalne”.':
        'Die Disc {label} steht im Verzeichnis. Brenne das Abbild mit einem beliebigen Brennprogramm und prüfe die Disc danach im Fenster „Archiv-Discs“.',
    'Włóż czystą płytę do napędu {drive} i kliknij „Nagraj płytę…”.':
        'Lege eine leere Disc in das Laufwerk {drive} ein und klicke auf „Disc brennen…“.',
    'Wpis do rejestru się nie udał: {error}':
        'Der Eintrag ins Verzeichnis ist fehlgeschlagen: {error}',
    'Nagrać płytę {label} ({size}) w napędzie {drive}?':
        'Disc {label} ({size}) im Laufwerk {drive} brennen?',
    'Zapisu nie da się przerwać ani cofnąć. Nie wyjmuj płyty i nie odłączaj nagrywarki, dopóki program nie skończy.':
        'Das Brennen lässt sich weder unterbrechen noch rückgängig machen. Nimm die Disc nicht heraus und trenne den Brenner nicht, bis das Programm fertig ist.',
    'Nagrywanie płyty':
        'Disc brennen',
    'Nagrywanie anulowane — płyta nietknięta.':
        'Brennen abgebrochen — die Disc ist unberührt.',
    'Trwa zapis płyty — nie wyjmuj płyty i nie odłączaj nagrywarki.':
        'Die Disc wird gebrannt — nimm sie nicht heraus und trenne den Brenner nicht.',
    'Nagrywanie płyty {label}…':
        'Disc {label} wird gebrannt…',
    'Nagranie się nie udało. Włóż nową czystą płytę i spróbuj jeszcze raz — obraz jest gotowy.':
        'Das Brennen ist fehlgeschlagen. Lege eine neue leere Disc ein und versuche es noch einmal — das Abbild ist fertig.',
    'Nagraj na nowej płycie…':
        'Auf eine neue Disc brennen…',
    'Płyta {label} nagrana i wpisana do rejestru.':
        'Disc {label} gebrannt und ins Verzeichnis eingetragen.',
    'Napęd wysunął płytę. Wsuń ją z powrotem i kliknij OK — sprawdzę, czy nagranie jest całe.':
        'Das Laufwerk hat die Disc ausgeworfen. Schieb sie wieder hinein und klicke auf OK — ich prüfe, ob die Aufnahme vollständig ist.',
    'Sprawdzanie nagranej płyty: program czyta każdy plik.':
        'Prüfung der gebrannten Disc: Das Programm liest jede Datei.',
    'Sprawdzanie nagranej płyty {label}…':
        'Gebrannte Disc {label} wird geprüft…',
    'Sprawdzanie przerwane — sprawdź płytę później w oknie „Płyty archiwalne”.':
        'Prüfung abgebrochen — prüfe die Disc später im Fenster „Archiv-Discs“.',
    'Nagrana płyta nie przeszła sprawdzenia. Zniszcz ją i nagraj obraz jeszcze raz na nowej płycie — z tą samą etykietą.':
        'Die gebrannte Disc hat die Prüfung nicht bestanden. Vernichte sie und brenne das Abbild noch einmal auf eine neue Disc — mit derselben Bezeichnung.',
    'Płyta {label} gotowa.':
        'Disc {label} fertig.',
    'Przygotuj płytę {disc} z {discs}':
        'Disc {disc} von {discs} vorbereiten',
    'Gotowe — płyt w rejestrze: {count}.':
        'Fertig — Discs im Verzeichnis: {count}.',
    'Wydrukuj kartę płyty z hasłem i przechowuj ją osobno od płyty.':
        'Drucke die Disc-Karte mit dem Passwort und bewahre sie getrennt von der Disc auf.',
    'Karta płyty':
        'Disc-Karte',
    'Karta płyty {label} z hasłem nie została wydrukowana ani zapisana. Bez hasła nikt nie odczyta płyty. Przejść dalej mimo to?':
        'Die Karte der Disc {label} mit dem Passwort wurde weder gedruckt noch gespeichert. Ohne Passwort kann niemand die Disc lesen. Trotzdem weiter?',
    'Karta płyty {label} wysłana do drukarki.':
        'Karte der Disc {label} an den Drucker gesendet.',
    'Plik PDF z kartą zawiera hasło płyty — jest tak samo tajny jak hasło. Nie zapisuj go w chmurze, w telefonie ani obok płyty. Zapisać mimo to?':
        'Die PDF-Datei mit der Karte enthält das Passwort der Disc — sie ist so geheim wie das Passwort. Speichere sie nicht in der Cloud, auf dem Telefon oder neben der Disc. Trotzdem speichern?',
    'Karta płyty {label} zapisana: {path}':
        'Karte der Disc {label} gespeichert: {path}',
    'Trwa zapis płyty — okno zamkniesz po jego zakończeniu.':
        'Die Disc wird gebrannt — das Fenster kannst du schließen, wenn es fertig ist.',
    'Zestaw nie jest skończony — gotowe płyty: {done} z {count}. Brakujących płyt nie da się później dograć do tego zestawu. Zamknąć?':
        'Der Satz ist nicht fertig — fertige Discs: {done} von {count}. Die fehlenden Discs lassen sich später nicht zu diesem Satz hinzufügen. Schließen?',
    # płyty archiwalne, etap 10c: przywracanie z płyty (ui/disc_restore.py)
    'Przywróć z płyty…':
        'Von Disc wiederherstellen…',
    'Przywróć z płyty':
        'Von Disc wiederherstellen',
    'Pliki z płyty z powrotem na dysk — także pliki podzielone między płyty zestawu':
        'Dateien von der Disc zurück auf das Laufwerk — auch auf die Discs eines Satzes verteilte Dateien',
    'Zaznacz pliki do przywrócenia i wskaż, dokąd je zapisać.':
        'Markiere die wiederherzustellenden Dateien und wähle, wohin sie gespeichert werden.',
    'Na płycie':
        'Auf der Disc',
    'Zaznacz wszystko':
        'Alle markieren',
    'Zaznacza wszystkie pliki z płyty':
        'Markiert alle Dateien der Disc',
    'Odznacz wszystko':
        'Alle abwählen',
    'Odznacza wszystkie pliki':
        'Entfernt alle Markierungen',
    'Zatrzymuje przywracanie — pliki zapisane do tej pory zostają':
        'Hält die Wiederherstellung an — bisher gespeicherte Dateien bleiben',
    'Przywróć zaznaczone':
        'Markierte wiederherstellen',
    'Zapisuje zaznaczone pliki w katalogu docelowym; każdy plik sprawdzony sumą z płyty':
        'Speichert die markierten Dateien im Zielordner; jede Datei wird mit der Prüfsumme von der Disc geprüft',
    'Wczytaj następną płytę…':
        'Nächste Disc laden…',
    'Następna płyta zestawu z częściami plików':
        'Die nächste Disc des Satzes mit Teilen von Dateien',
    'Inna płyta…':
        'Andere Disc…',
    'Otwiera inną płytę albo folder z kopią płyty':
        'Öffnet eine andere Disc oder einen Ordner mit einer Kopie einer Disc',
    'Zapisz dowód pliku…':
        'Dateinachweis speichern…',
    'Dowód zaznaczonego pliku (.sigelith-proof) z pieczęci na płycie — do sprawdzenia bez programu':
        'Nachweis der markierten Datei (.sigelith-proof) aus dem Siegel auf der Disc — prüfbar ohne das Programm',
    'Sprawdź zestaw…':
        'Satz prüfen…',
    'Czyta części plików podzielonych z kolejnych płyt zestawu i porównuje całość z pieczęcią — nic nie zapisuje':
        'Liest die Teile geteilter Dateien von den Discs des Satzes nacheinander und vergleicht das Ganze mit dem Siegel — schreibt nichts',
    'Wczytywanie płyty…':
        'Disc wird geladen…',
    'Płyta {label}: {count} {files}.':
        'Disc {label}: {count} {files}.',
    'Zaznacz pliki do przywrócenia.':
        'Markiere die wiederherzustellenden Dateien.',
    'Przywracanie z płyty {label}…':
        'Wiederherstellung von Disc {label}…',
    'Pliki podzielone czekają na płytę {disc} z {discs} zestawu {set}.':
        'Geteilte Dateien warten auf Disc {disc} von {discs} des Satzes {set}.',
    'To płyta {label}, leży: {location}.':
        'Es ist die Disc {label}, sie liegt: {location}.',
    'To płyta {label}.':
        'Es ist die Disc {label}.',
    'Włóż ją i kliknij „Wczytaj następną płytę…”.':
        'Lege sie ein und klicke auf „Nächste Disc laden…“.',
    'Dowód pliku zapisany: {path}':
        'Dateinachweis gespeichert: {path}',
    'Sprawdzanie zestawu: płyta {label}…':
        'Satz wird geprüft: Disc {label}…',
    'Sprawdzanie zestawu potrzebuje płyty {disc} z {discs}.':
        'Die Prüfung des Satzes braucht Disc {disc} von {discs}.',
    'Włóż ją i wskaż w następnym oknie.':
        'Lege sie ein und wähle sie im nächsten Fenster.',
    'Pliki podzielone zestawu zgodne z pieczęcią: {count}.':
        'Geteilte Dateien des Satzes, die zum Siegel passen: {count}.',
    'Niezgodne albo nieczytelne: {files}':
        'Nicht passend oder unlesbar: {files}',
    'Bez sumy całości do porównania (płyta szyfrowana bez pieczęci): {files}':
        'Keine Prüfsumme der ganzen Datei zum Vergleich (verschlüsselte Disc ohne Siegel): {files}',
    'Pliki podzielone nie są złożone — brakuje płyty {disc}. Zamknięcie usunie ich części zapisane do tej pory. Zamknąć?':
        'Die geteilten Dateien sind nicht zusammengesetzt — Disc {disc} fehlt. Beim Schließen werden die bisher gespeicherten Teile gelöscht. Schließen?',
    'w archiwum {name}':
        'im Archiv {name}',
    'części na płytach {discs}':
        'Teile auf den Discs {discs}',
    # płyty archiwalne, etap 10d: przypomnienia o wersjach i płytach, blokada wersji na czas nagrywania
    'Program przypomni o nagraniu, gdy pieczęć będzie pełna':
        'Das Programm erinnert ans Brennen, sobald das Siegel vollständig ist',
    'Przypomnę po kopii, przy której pieczęć wersji {version} będzie już pełna — wtedy nagrasz ją na płytę.':
        'Ich erinnere dich nach der Sicherung, bei der das Siegel der Version {version} vollständig ist — dann kannst du sie auf eine Disc brennen.',
    'Wersja kopii {version} ma już pełną pieczęć — można ją nagrać na płytę.':
        'Die Sicherungsversion {version} hat jetzt ein vollständiges Siegel — sie kann auf eine Disc gebrannt werden.',
    # płyty archiwalne, etap 12: zaznaczanie wszystkich folderów w kreatorze nagrania
    'Zaznacza wszystkie foldery':
        'Markiert alle Ordner',
    'Odznacza wszystkie foldery':
        'Entfernt die Markierung bei allen Ordnern',
    # płyty archiwalne, etap 12: instalacja próbna — pieczęć czekająca na podpis tygodnia, uzupełnianie oznakowanej wersji, spis sprzed 3.0, miejsce w folderze roboczym
    'Potwierdzenie Sigelith na płycie nie ma jeszcze podpisu tygodnia — pełny dowód czasu pokaże strona podana w README płyty.':
        'Die Sigelith-Bestätigung auf der Disc hat noch keine Wochensignatur — den vollständigen Zeitnachweis zeigt die Seite, die in der README der Disc steht.',
    'Wersja {name} ma pieczęć Sigelith. Uzupełnienie bez znakowania czasem podmieniłoby w niej zmienione pliki i pieczęć przestałaby się zgadzać z treścią. Włącz „Znakuj wersję czasem Sigelith” — pieczęć powstanie wtedy od nowa — albo zrób nową wersję.':
        'Die Version {name} hat ein Sigelith-Siegel. Ein Ergänzen ohne Zeitstempel würde darin geänderte Dateien ersetzen, und das Siegel würde nicht mehr zum Inhalt passen. Schalte „Version mit Sigelith-Zeitstempel versehen“ ein — dann entsteht das Siegel neu — oder erstelle eine neue Version.',
    'Folder na zawartość i obrazy płyt:':
        'Ordner für die Inhalte und Abbilder der Discs:',
    'Potrzebne miejsce w tym folderze: ok. {size}.':
        'Benötigter Platz in diesem Ordner: etwa {size}.',
    'Pieczęć tej wersji powstała przed wersją 3.0 programu. Żeby płytę dało się sprawdzić, trafi na nią pełny spis wersji — nazwy i sumy wszystkich jej plików ({count}), także tych, których na płycie nie ma.':
        'Das Siegel dieser Version entstand vor Version 3.0 des Programms. Damit sich die Disc prüfen lässt, kommt die vollständige Versionsliste darauf — Namen und Prüfsummen aller ihrer Dateien ({count}), auch derer, die nicht auf der Disc sind.',
    # kopie: szyfrowania nie zmieniamy dla istniejącej kopii; przywracanie, przeglądanie i płyty rozpoznają zapis po treści (błąd do 3.0.0)
    'Kopia tych folderów w {path} jest bez szyfrowania. Szyfrowania nie da się włączyć dla istniejącej kopii: pliki zapisane wcześniej zostałyby jawne. Wskaż nowy, pusty folder kopii, a powstanie w nim pełna kopia zaszyfrowana.':
        'Die Sicherung dieser Ordner in {path} ist nicht verschlüsselt. Für eine vorhandene Sicherung lässt sich die Verschlüsselung nicht einschalten: früher gesicherte Dateien blieben unverschlüsselt. Wähle einen neuen, leeren Sicherungsordner, dann entsteht dort eine vollständige verschlüsselte Sicherung.',
    'Kopia tych folderów w {path} jest zaszyfrowana. Szyfrowania nie da się wyłączyć dla istniejącej kopii. Wskaż nowy, pusty folder kopii, a powstanie w nim pełna kopia bez szyfrowania.':
        'Die Sicherung dieser Ordner in {path} ist verschlüsselt. Für eine vorhandene Sicherung lässt sich die Verschlüsselung nicht ausschalten. Wähle einen neuen, leeren Sicherungsordner, dann entsteht dort eine vollständige unverschlüsselte Sicherung.',
    'Ten plik jest zaszyfrowany, a nie podano hasła do kopii. Wpisz hasło i przywróć jeszcze raz.':
        'Diese Datei ist verschlüsselt, aber es wurde kein Passwort der Sicherung angegeben. Gib das Passwort ein und stelle noch einmal wieder her.',
    'Plik {key} jest w kopii zaszyfrowany: podaj hasło do kopii.':
        'Die Datei {key} ist in der Sicherung verschlüsselt: gib das Passwort der Sicherung ein.',
    # szablony: zapamiętane hasło zostaje przy zastępowaniu szablonu; zapamiętujemy tylko poprawnie powtórzone
    'Zaznaczono „Zapamiętaj hasło w Menedżerze poświadczeń Windows”, ale pole „Hasło do kopii” jest puste. Wpisz hasło w obu polach albo odznacz tę opcję.':
        '„Passwort in der Windows-Anmeldeinformationsverwaltung speichern“ ist ausgewählt, aber das Feld „Passwort der Sicherung“ ist leer. Gib das Passwort in beide Felder ein oder wähle diese Option ab.',
    # formy neutralne zamiast męskich w zwrotach do użytkownika (tłumaczenia bez zmian)
    'Wskaż główny folder kopii (ten wybrany jako cel kopii), a nie pojedynczy folder z datą. Program sam odczyta spis treści kopii.':
        'Wähle den Hauptordner der Sicherung (den du als Ziel gewählt hast), nicht einen einzelnen datierten Ordner. Das Programm liest das Inhaltsverzeichnis der Sicherung selbst.',
    'Bez tego kopia planowa ruszy dopiero po otwarciu programu.':
        'Ohne das startet eine geplante Sicherung erst, wenn du das Programm selbst öffnest.',
    'Kopie zapasowe folderów na dysk zewnętrzny, z historią wersji i szyfrowaniem. Wszystko dzieje się na Twoim komputerze, bez konta i bez telemetrii. Z internetem program łączy się tylko wtedy, gdy włączysz kopię poza domem albo znaczniki czasu Sigelith.':
        'Sicherungen deiner Ordner auf ein externes Laufwerk, mit Versionsverlauf und Verschlüsselung. Alles geschieht auf deinem Computer, ohne Konto und ohne Telemetrie. Mit dem Internet verbindet sich das Programm nur, wenn du selbst die Kopie außer Haus oder die Sigelith-Zeitstempel einschaltest.',
    'Samodzielnie wskażesz, co ma trafić do kopii.':
        'Du legst selbst fest, was in die Sicherung kommt.',
    'Kopię uruchamiasz samodzielnie — przyciskiem w programie albo z menu ikony przy zegarze.':
        'Du startest die Sicherung selbst — mit der Schaltfläche im Programm oder über das Menü des Symbols neben der Uhr.',
    # hasło szablonu przy przywracaniu; przypomnienia o pieczęci w tle; naprawa uszkodzonych plików
    'Kopia jest zaszyfrowana. Program użyje hasła zapamiętanego dla szablonu „{name}”, chyba że wpiszesz inne.':
        'Die Sicherung ist verschlüsselt. Das Programm verwendet das für die Vorlage „{name}“ gespeicherte Passwort, sofern du kein anderes eingibst.',
    'Pieczęć czeka jeszcze na kotwicę w Bitcoinie (zwykle kilka godzin).':
        'Das Siegel wartet noch auf die Bitcoin-Verankerung (meist einige Stunden).',
    'Uszkodzone pliki w kopii: {count}. Jeśli ich oryginały są na komputerze, następna kopia zapisze je od nowa.':
        'Beschädigte Dateien in der Sicherung: {count}. Wenn die Originale auf dem Computer sind, schreibt die nächste Sicherung sie neu.',
    'Pliki uszkodzone w kopii zapisane od nowa: {count}.':
        'Beschädigte Dateien neu in die Sicherung geschrieben: {count}.',
    'Pliki uszkodzone w kopii, które zostaną zapisane od nowa: {count}.':
        'Dateien, die in der Sicherung beschädigt sind und neu geschrieben werden: {count}.',
    # „Zakończ program” w menu przy zegarze; „Zakończ” kończy kreator płyt (Finish)
    'Zakończ program':
        'Beenden',
    'Zakończ':
        'Fertigstellen',
    # 3.1.0: przyciski „?” (podręcznik na sigelith.org), „Zapisz folder…”, „Usuń z rejestru…”
    'Strona podręcznika o tym oknie — otwiera się w przeglądarce':
        'Die Handbuchseite zu diesem Fenster — öffnet sich im Browser',
    'Pomoc':
        'Hilfe',
    'Zapisz folder…':
        'Ordner speichern…',
    'Odtwarza zaznaczony folder z tej wersji, razem z podfolderami, w wybranym miejscu':
        'Stellt den ausgewählten Ordner aus dieser Version samt Unterordnern an einem Ort deiner Wahl wieder her',
    'Gdzie zapisać folder?':
        'Wohin soll der Ordner?',
    'Usuń z rejestru…':
        'Aus dem Verzeichnis entfernen…',
    'Gdy płyta zginęła albo zniszczała, albo gdy obrazu ISO nigdy nie nagrano — program przestanie o niej przypominać':
        'Wenn eine Disc verloren gegangen oder kaputt ist oder ein ISO-Abbild nie gebrannt wurde — das Programm erinnert nicht mehr an sie',
    'Usunąć płytę {label} z rejestru? Program przestanie przypominać o tej płycie. Samej płyty, jeśli ją masz, nic to nie zmienia.':
        'Disc {label} aus dem Verzeichnis entfernen? Das Programm erinnert nicht mehr an diese Disc. An der Disc selbst, falls du sie hast, ändert das nichts.',
    'Zapisuję od nowa pliki, których brakuje w kopii: {count}…':
        'Dateien, die in der Sicherung fehlen, werden neu geschrieben: {count}…',
    'Pominięte pliki dostępne tylko online (bez pobierania z chmury): {count}.':
        'Übersprungene Nur-online-Dateien (nichts aus der Cloud heruntergeladen): {count}.',
    'Pomijaj pliki dostępne tylko online (OneDrive i inne chmury)':
        'Nur online verfügbare Dateien überspringen (OneDrive und andere Clouds)',
    'Plik „tylko online” leży w chmurze, a na dysku jest sam jego wpis. Odczyt\ntakiego pliku pobiera go z chmury, więc kopia potrafi ściągnąć całe konto.\nZ tą opcją kopia niczego nie pobiera: plik bez zmian zostaje w kopii,\na nowy albo zmieniony jest pomijany i wykazany w wyniku.':
        'Eine Nur-online-Datei liegt in der Cloud, auf dem Laufwerk steht nur ihr Eintrag. Das Lesen\neiner solchen Datei lädt sie herunter, eine Sicherung kann so ein ganzes Konto herunterladen.\nMit dieser Option lädt die Sicherung nichts herunter: Eine unveränderte Datei bleibt in der Sicherung,\neine neue oder geänderte wird übersprungen und im Ergebnis aufgeführt.',
    'Aktualne pliki leżą w jednym folderze, a poprzednie wersje zmienionych i skasowanych plików osobno, przez {days} dni. Kolejne kopie trwają tyle, ile jest zmian.':
        'Die aktuellen Dateien liegen in einem Ordner, frühere Versionen geänderter und gelöschter Dateien getrennt davon, {days} Tage lang. Weitere Sicherungen dauern nur so lange, wie es Änderungen gibt.',
    'Aktualne pliki leżą zawsze w jednym folderze, tak jak w źródle.\nZanim program nadpisze zmieniony plik, przenosi jego poprzednią wersję\ndo folderu „Sigelith History”. Kolejna kopia trwa tyle, ile jest zmian.':
        'Die aktuellen Dateien liegen immer in einem Ordner, so wie in der Quelle.\nBevor das Programm eine geänderte Datei überschreibt, verschiebt es ihre vorherige Version\nin den Ordner „Sigelith History“. Die nächste Sicherung dauert nur so lange, wie es Änderungen gibt.',
    'Jeden aktualny folder i osobno poprzednie wersje zmienionych plików. Kolejne kopie są najszybsze.':
        'Ein aktueller Ordner und getrennt davon die früheren Versionen geänderter Dateien. Weitere Sicherungen sind am schnellsten.',
    'Kopia szablonu „{name}” przejdzie z wersji z datą na lustro z historią zmian. Dane nie są kopiowane od nowa:\n\n• pliki najnowszej wersji staną się lustrem w katalogu kopii,\n• starsze foldery z datą trafią do folderu „{folder}” i znikną po {days} dniach,\n• pliki skasowane w źródle będą przechodzić do historii zamiast zostawać w kopii.\n\nDysk z kopią musi być podłączony. Czy kontynuować?':
        'Die Sicherung der Vorlage „{name}“ wechselt von datierten Versionen zum Spiegel mit Änderungsverlauf. Es werden keine Daten neu kopiert:\n\n• die Dateien der neuesten Version werden zum Spiegel im Sicherungsordner,\n• ältere datierte Ordner kommen in den Ordner „{folder}“ und verschwinden nach {days} Tagen,\n• in der Quelle gelöschte Dateien wandern in den Verlauf, statt in der Sicherung zu bleiben.\n\nDas Laufwerk mit der Sicherung muss angeschlossen sein. Fortfahren?',
    'Lustro z historią zmian (zalecane)':
        'Spiegel mit Änderungsverlauf (empfohlen)',
    'Lustro z historią zmian: program odtworzy pliki w postaci sprzed wybranej kopii.\nPliki dodane później pominie, a zmienione i skasowane weźmie z historii.':
        'Spiegel mit Änderungsverlauf: Das Programm stellt die Dateien so wieder her, wie sie vor der gewählten Sicherung waren.\nSpäter hinzugekommene Dateien lässt es aus, geänderte und gelöschte nimmt es aus dem Verlauf.',
    'Plik skasowany w źródle znika z lustra, ale nie z kopii: przechodzi do historii\ni zostaje w niej przez okres ustawiony wyżej.':
        'Eine in der Quelle gelöschte Datei verschwindet aus dem Spiegel, aber nicht aus der Sicherung: Sie wandert in den Verlauf\nund bleibt dort für den oben eingestellten Zeitraum.',
    'Pliki pozostałych źródeł trafią do lustra przy najbliższej kopii.':
        'Die Dateien der übrigen Quellen kommen bei der nächsten Sicherung in den Spiegel.',
    'Po tylu dniach poprzednia wersja zmienionego albo skasowanego pliku znika z historii.\n0 = bez końca.':
        'Nach so vielen Tagen verschwindet die vorherige Version einer geänderten oder gelöschten Datei aus dem Verlauf.\n0 = unbegrenzt.',
    'Podpinanie do lustra plików z folderów wersji z datą: {count}…':
        'Dateien aus datierten Versionsordnern werden in den Spiegel eingehängt: {count}…',
    'Program będzie utrzymywał jeden folder zgodny ze źródłem. Poprzednie wersje zmienionych i skasowanych plików zachowa przez {days} dni w folderze „{folder}”.':
        'Das Programm hält einen Ordner mit der Quelle abgeglichen. Frühere Versionen geänderter und gelöschter Dateien bewahrt es {days} Tage lang im Ordner „{folder}“ auf.',
    'Przenoszenie do historii plików skasowanych w źródle: {count}…':
        'In der Quelle gelöschte Dateien werden in den Verlauf verschoben: {count}…',
    'Przestawia szablon i jego kopię z wersji z datą na lustro z historią zmian.\nDanych nie kopiuje od nowa.':
        'Stellt die Vorlage und ihre Sicherung von datierten Versionen auf den Spiegel mit Änderungsverlauf um.\nDaten werden nicht neu kopiert.',
    'Stan kopii:':
        'Stand der Sicherung:',
    'Ten szablon nie używa wersji z datą, więc nie ma czego zmieniać.':
        'Diese Vorlage verwendet keine datierten Versionen, es gibt also nichts umzustellen.',
    'Układ kopii zmieniony. Źródła przeniesione do lustra: {mirrored}. Foldery z datą przeniesione do historii: {archived}.':
        'Aufbau der Sicherung geändert. In den Spiegel verschobene Quellen: {mirrored}. In den Verlauf verschobene datierte Ordner: {archived}.',
    'Usunięto historię zmian starszą niż {days} dni (foldery: {count}).':
        'Änderungsverlauf, der älter als {days} Tage ist, wurde entfernt (Ordner: {count}).',
    'W tym katalogu nie ma spisu treści kopii, więc nie da się odtworzyć stanu sprzed wybranej kopii. Wybierz stan aktualny.':
        'In diesem Ordner gibt es kein Inhaltsverzeichnis der Sicherung, daher lässt sich der Stand vor der gewählten Sicherung nicht wiederherstellen. Wähle den aktuellen Stand.',
    'Wersje z datą':
        'Datierte Versionen',
    'Zachowuj poprzednie wersje plików przez:':
        'Frühere Dateiversionen aufbewahren für:',
    'Zmiana układu kopii':
        'Aufbau der Sicherung ändern',
    'Zmieniam układ kopii na lustro z historią zmian…':
        'Der Aufbau der Sicherung wird auf den Spiegel mit Änderungsverlauf umgestellt…',
    'Zmień układ na lustro z historią…':
        'Auf Spiegel mit Verlauf umstellen…',
    'aktualny (z ostatniej kopii)':
        'aktuell (aus der letzten Sicherung)',
    'bez końca':
        'unbegrenzt',
    'lustro (aktualny stan)':
        'Spiegel (aktueller Stand)',
    'lustro z historią zmian':
        'Spiegel mit Änderungsverlauf',
    'poprzednie wersje plików sprzed {when}':
        'frühere Dateiversionen (vor {when})',
    'sprzed kopii z {when}':
        'vor der Sicherung vom {when}',
    'zmiana układu kopii':
        'Umstellung des Sicherungsaufbaus',
    'zostaną przeniesione do historii':
        'sie werden in den Verlauf verschoben',
}
