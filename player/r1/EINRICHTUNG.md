# PLAYER · Vom Mac direkt auf die eMMC

[Werksfreigabe und Gerätetausch](../../EINRICHTUNG.md) · Neue isolierte Standorte nutzen die signierte Zuordnung. Ein Ersatzgerät erhält eine eigene ID und eine separate CMS-Zuweisung. Der Einmalcode gilt nur für Bestandsstandorte ohne Werksfreigabe.


## Installation und Update mit PLAYER 0.1.32

Im entpackten Ordner player/r1 unter macOS oder Ubuntu zuerst `bash setup-r1.sh --check` ausführen. Unter Windows mit Ubuntu in WSL 2 `setup-r1.cmd --check` verwenden. Die DEB, ihre Signatur, der öffentliche Prüfschlüssel und der Assistent gehören zur selben Lieferung. Für ein bestehendes Gerät das Software-Update im Menü wählen. Beim Update das Systemlaufwerk nicht erneut beschreiben.

Strom und LAN bis zur Erfolgsmeldung angeschlossen lassen. Der Assistent schreibt die Startdateien und die Prüfliste auf den Speicher und prüft das installierte Paket. Wenn der eingerichtete CERT-Dienst ausgefallen war, startet er ihn nach der Reparatur neu.

**Bedienung prüfen**

Auf „Ready for setup“, in der Demo oder auf „Page unavailable“ über die Überschrift ziehen und den Finger kurz darauf halten. Der Text darf sich weder markieren lassen noch ein Kontextmenü öffnen. „Retry playback“ und siebenmaliges Tippen für PLAYER Config müssen weiter funktionieren. In den Einstellungen bleiben die Eingabefelder bearbeitbar.

Für die manuelle CMS-Kopplung prüft der Assistent beide Geräte vor der Änderung. SERVER und PLAYER müssen über den jeweiligen Wartungszugang erreichbar sein und denselben öffentlichen Projektschlüssel besitzen. Bei einem Fehler zuerst Geräte-ID, Wartungszugang und Projektzuordnung prüfen. Die Schritte für **trust-project** stehen in der übergeordneten Einrichtung. Die eigenständige HTTPS-Wiedergabe und der Import des HTTPS-Zertifikats bleiben getrennt verfügbar.

## Fernwartung über den SERVER

Der PLAYER bleibt am isolierten PLAYER-LAN. Am Wartungsrechner den Tunnel aktivieren und im Hauptmenü **7** oder im R1-Menü **F** wählen. SERVER-ID und PLAYER-ID eingeben, etwa **1001** und **1002**. Die IP ermittelt der SERVER bei jeder Verbindung neu.

1. **Verbindung und Version prüfen** fragt das installierte Paket und den laufenden Dienst direkt am PLAYER ab.
2. **Update** überträgt die signierte DEB und vergleicht die Installation. Die Wiedergabe startet kurz neu. Danach Version und Wiedergabe prüfen.
3. **SSH-Anmeldung** öffnet die Shell im Wartungskonto des PLAYERS.
4. **Dateivergleich** prüft die installierten Dateien gegen eine gleich versionierte signierte DEB ohne Neustart.

Voraussetzungen sind ein SERVER ab 0.1.74, eine aktuelle, eindeutige Registrierung und der persönliche SSH-Zugang an beiden Geräten. Das Setup merkt sich den am Direktanschluss geprüften öffentlichen SSH-Schlüssel unter `~/.ssh/fluxo-maintenance/players/fluxo-1002.known_hosts`. Diese Datei für die Übergabe im geschützten Geräteverzeichnis hinterlegen. Bei Bestandsgeräten die bereits geprüfte Ed25519-Zeile mit dem Hostnamen `fluxo-1002` aus der Übergabe übernehmen. Fehlt der Nachweis oder weicht der Schlüssel ab, zuerst die Gerätekennung vor Ort prüfen. Keine unbekannten Schlüssel vom Netz übernehmen. Für sudo am PLAYER gilt weiterhin dessen Wartungspasswort bzw. Touch ID.

Kommandozeile ab Paketverzeichnis

```sh
python3 player/r1/setup-r1.py --via fluxo-1001 --player-id 1002
python3 player/r1/setup-r1.py --via fluxo-1001 --player-id 1002 --operation verify
python3 player/r1/setup-r1.py --via fluxo-1001 --player-id 1002 --operation update
```

Ohne aktuelle Meldung zuerst Strom, Kabel und Registrierung prüfen. Bei einem vollständig ausgefallenen Gerät ist ein lokaler Wartungszugang nötig. Die bisherige Direktverbindung bleibt für die Werkstatt und Standalone-Geräte verfügbar.

## Bildschirmanzeigen ab 0.1.10

Der PLAYER bringt Logo, Schrift und Farben für fluxo-Statusmeldungen lokal mit.
Auch ältere fluxo-Veröffentlichungen zeigen beim Warten auf eine Seite und bei
der Geräteerkennung das neue Design. Für die optische Änderung genügt das
signierte PLAYER-Update. Die bestehende CMS-Verbindung bleibt unverändert.
Eine externe Webseite behält ihr eigenes Design. **Screen off** bleibt schwarz.

## Vorprüfung auf dem Einrichtungsrechner

`bash setup-r1.sh --preflight` prüft Python, SSH und OpenSSL 3, ohne ein Gerät zu verbinden.
Der JSON-Bericht nennt alle fehlenden Programme; Exitcode 0 bedeutet, dass die lokalen LAN-Voraussetzungen vorhanden sind.
Paket, USB-Treiber, Firmware und die reale Erreichbarkeit sind dadurch noch nicht geprüft.
`bash setup-r1.sh --check` prüft zusätzlich die lokalen Installationsdateien und ihre Signatur/Prüfsummen.
Bei der Weitergabe des Einrichtungsordners auch `preflight.py` mitnehmen.

Unter Windows `setup-r1.cmd --preflight` ausführen. Dafür muss Ubuntu unter WSL 2 installiert sein.
Für die LAN-Einrichtung in Ubuntu werden `python3`, `bash`, `openssh-client` und `openssl` benötigt.
Unter macOS wird für die Paketprüfung OpenSSL 3 benötigt (`brew install openssl@3`);
das mit älteren macOS-Versionen ausgelieferte LibreSSL wird nicht als OpenSSL 3 akzeptiert.
Windows/WSL und Ubuntu sind noch nicht als vollständiger Ablauf auf frisch installierten Rechnern abgenommen.
Die USB-Neuinstallation unter WSL benötigt zusätzlich eine gezielte USB-Weitergabe; der CMD-Starter richtet diese nicht ein.

**Keine microSD erforderlich.** Die USB-Neuinstallation verwendet [Armbian Ubuntu 26.04 Minimal für PLAYER](https://armbian.com/boards/youyeetoo-r1-v3), Vendor-Kernel 6.1.172. Die Debian-Referenz bleibt per LAN nutzbar. Die native Chromium-DEB kommt aus Armbians Desktop-Paketquelle. Bei fehlendem Paket stoppt der Assistent. Dieser Assistent ist für den vorhandenen PLAYER mit 32 GB eMMC und Armbian vorgesehen. Die PLAYER-Software startet mit der gewählten HTTPS-Seite. Für die CMS-Kopplung nach der Installation die Schritte unter **PLAYER mit Einmalcode verbinden** ausführen.

## Anschluss am Mac

Der USB-Stick ist kein Startmedium für die Installation. Das Abbild kommt vom Mac und der PLAYER startet im Betrieb von der internen eMMC. Für die USB-C-Buchse des Mac braucht man einen Adapter mit USB-A-Buchse und ein eigenes **USB-A-auf-A-Flashkabel** für den blauen OTG-Anschluss. Nur im Gerätemodus anschließen. Für einen [Mac wurde diese Anschlussart am PLAYER beschrieben](https://forum.youyeetoo.com/t/official-release-of-armbian-on-youyeetoo-r1-v3/778). Das [ALLNET 158949](https://shop.allnet.de/Rock-Pi-Kabel-USB-zbh.-USB-3.0-Male-Type-A-to-A-1-5m/158949) ist ein Kandidat für den Einkauf. Die Kombination muss am PLAYER noch getestet werden.

Der Assistent prüft das vorhandene PLAYER-Armbian-Layout. Bei fabrikneuem Android, leerem oder unbekanntem Speicher ist die automatische Geräteerkennung noch nicht freigegeben. Bei Ablehnung nichts löschen.

## Startbild und Desktop

### fluxo-Logo beim Start

Ab dem Setup für 0.1.13 wird das Startlogo auch beim Update eines bereits eingerichteten PLAYER auf interner eMMC vorbereitet. Monitor, LAN mit Zugriff auf die Paketquellen und Strom angeschlossen lassen. Auf unterstützten Armbian-Systemen installiert das Setup bei Bedarf Plymouth, setzt das fluxo-Motiv aus der signierten DEB und prüft das Startabbild. Es nutzt unter Ubuntu die Systemauswahl für das Startmotiv und unter Debian den vorhandenen Plymouth-Assistenten.

Nach der Erfolgsmeldung einmal neu starten. Ab dem ersten Grafikbild des Kernels auf das zentrierte Logo achten. Danach unter **PLAYER Config** die Version und die Wiedergabe prüfen. Bei einem Fehler im Startabbild stellt das Setup die Startdateien aus dem angezeigten Sicherungsordner unter `/boot/fluxo-start.*` wieder her. Vor einem Neustart die Fehlermeldung prüfen. Bei einem getrennten Startmedium bleibt das Startmotiv beim Update unverändert.

Die Einrichtung auf eMMC sichert die ursprüngliche Startkonfiguration unter `/boot/armbianEnv.txt.before-fluxo`. Das Setup unterdrückt die systemd-Statuszeilen wie `[ OK ]` und blendet den Textcursor aus. Beim Update greift diese Einstellung auch bei bereits installiertem fluxo-Logo. Auf unterstützten Boards mit HDMI und serieller Konsole wechselt das Setup von `console=both` auf `console=serial`. Die serielle Wartung bleibt verfügbar. Eine manuell aktivierte Statusausgabe bleibt erhalten. Bei der Abnahme beide Übergänge bis zur Wiedergabe beobachten und bei Bedarf das Startprotokoll mit `journalctl -b` prüfen. Meldungen des Bootloaders und wichtige Fehler können weiterhin sichtbar sein. Die Protokolle bleiben zugänglich. Die X11-Sitzung von `signage` setzt das fluxo-Motiv zentriert als Hintergrund. Beim Start der PLAYER-Software wird es an die aktuelle Ausrichtung angepasst. Das Startmotiv und der Hintergrund skalieren dieselbe quadratische Vorlage an der längeren Bildschirmseite und schneiden sie mittig zu. Für bestehende Geräte das aktualisierte Setup mit der signierten DEB 0.1.23 im Modus Update ausführen und neu starten. Bei gleichbleibender HDMI-Auflösung muss das Logo an derselben Stelle und in derselben Größe bleiben.

## PLAYER mit frischem Ubuntu einrichten

Den PLAYER per LAN direkt an den Mac anschließen. Für die Ersteinrichtung nur den Direktanschluss mit Internetfreigabe oder ein isoliertes Testnetz verwenden. Monitor und Netzteil anschließen. Am Mac sucht der Assistent ein persönliches Ed25519-Schlüsselpaar zuerst unter `~/.ssh/id_ed25519`, dann unter `~/.ssh/fluxo_admin`. Die zugehörige `.pub`-Datei muss vorhanden sein. Den angezeigten Schlüssel vor dem Start prüfen und dasselbe Schlüsselpaar für die Wartung behalten.

1. **R1 einrichten.command** öffnen und **Enter** drücken. Die vier Ziffern des PLAYER-Etiketts eingeben. Die Nummer muss im Geräteverzeichnis für diesen PLAYER reserviert sein. Aus den Ziffern entstehen der Gerätename und das Administratorkonto, beispielsweise `fluxo-1002`. Den Anzeigenamen kannst du mit Enter überspringen. Danach die **Start-URL** eingeben. Verwende eine erreichbare HTTPS-Adresse ohne Passwörter oder geheime Links. Bei einer neuen eMMC-Einrichtung ohne URL erscheint die lokale Einrichtung. Siebenmal auf dieselbe Stelle tippen und mit der PIN anmelden. Bei nicht erreichbarer Startadresse versucht es der PLAYER nach 15 Sekunden erneut. Bei **W** und **U** behält Enter die bisherige Adresse.
2. Der Mac sucht bis zu 90 Sekunden nach genau einem PLAYER mit erreichbarem SSH-Zugang. Die Adresse prüfen und mit Enter bestätigen. Ohne Vorschlag startet Enter eine neue Suche. Alternativ die lokale IP eingeben. Schlüssel und PLAYER bestätigen. Den SSH-Fingerabdruck des PLAYER bei der ersten Verbindung mit `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` an der Gerätekonsole vergleichen. Bei unerwarteten Änderungen abbrechen. Bei einem frischen Image das [Armbian-Startpasswort](https://docs.armbian.com/getting-started/first-boot-and-login/) `1234` eingeben.
3. **Enter** schlägt ein **Wartungspasswort** für das Konto mit der Geräte-ID und eine achtstellige **PLAYER-PIN** für die Weboberfläche vor. Mit **E** kannst du beides verdeckt eingeben. Die PIN darf 6 bis 10 Ziffern haben. Das zusätzliche Web-Adminpasswort erzeugt der Assistent automatisch. Alle drei Angaben unter der Geräte-ID getrennt in Passbolt sichern und erst dann **j** drücken. Keine Bildschirmfotos der Vorschläge teilen. Der Assistent hat keinen Zugriff auf Passbolt.
4. Der Assistent richtet die deutsche Tastatur, die Zeitzone Europe/Berlin und den öffentlichen Schlüssel des Mac ein. Das Wartungspasswort gilt für die lokale Konsole und für Administratoraufgaben mit sudo. Armbian erhält intern ein zufälliges Root-Passwort, das niemand aufbewahren muss. Nach erfolgreicher Anmeldung mit Schlüssel und sudo schaltet der Assistent SSH auf Schlüsselzugang für das Wartungskonto um. Nach einem zweiten erfolgreichen Zugangstest sperrt er das Root-Passwort und prüft die Sperre. Strom und LAN angeschlossen lassen, bis die PLAYER-Software und der Autostart installiert und geprüft sind und der PLAYER neu startet.
5. Nach dem Neustart bis zu zwei Minuten auf die neue Startkennung warten. Der Mac prüft über den bestätigten Geräteschlüssel die installierten Dateien, den Zugang, die Root-Sperre, die PIN-Datei, den Start von eMMC und den Grafikdienst. Die technische **Geräteübergabe** ins Geräteverzeichnis kopieren. Das Wartungspasswort, die PIN und den lokalen Anmeldelink nur vertraulich verwenden. Die Startseite am Monitor und die Touch-Bedienung separat testen.

**Fortsetzen** · Nach einem Verbindungsabbruch beim Neustart zuerst **4** wählen. Adresse und Wartungskonto wie `fluxo-1002` eingeben, bei der sudo-Abfrage das Wartungspasswort verwenden. Bei einer unvollständigen Installation mit bestehendem Konto und bestätigtem Schlüssel **W** wählen. Dieser Schritt wiederholt die Einrichtung der PLAYER-Software und startet das Gerät neu. Wartungspasswort und bestehende PIN bleiben erhalten. **6** öffnet die PLAYER Config. Bei einer älteren Installation ohne PIN zuerst mit **W** aktualisieren. Beim ersten Öffnen der PLAYER Config die PIN im Terminal festlegen. Die Anzeigeeinstellungen sind bereits vor der Kopplung verfügbar.

**Manuelle Anmeldung** · Der geführte Ablauf ist auf das mitgelieferte Armbian-Image beschränkt. Keine parallele Anmeldung im alten Ubuntu-Fenster starten. **M** öffnet die manuelle Anmeldung für andere unterstützte Armbian-Versionen. Dort fragt Armbian selbst nach Root und Administrator. Den Namen `signage` für den Kiosk freilassen. Mit `exit` zurückkehren. Die manuelle Variante richtet den SSH-Schlüssel, die Root-Sperre und die Zugriffsbeschränkung des geführten Ablaufs nicht ein.

## PLAYER Config öffnen

1. Am Mac **R1 einrichten.command → 6** wählen. Für Ubuntu die Frage nach dem alten Debian-Gerät mit **Enter** verneinen. IP-Adresse und Wartungskonto aus der Geräteübergabe eingeben. Im Terminal das Wartungspasswort verwenden.
2. Der Mac öffnet den Standardbrowser. Dort die **PLAYER-PIN** eingeben. Falls der Browser geschlossen bleibt, den vollständigen Link im Terminal mit **⌘ + Klick** öffnen. Der Zugang gilt zehn Minuten. Den Link vertraulich behandeln. Nach einem Neuladen die Verbindung mit **Strg+C** beenden und **6** erneut wählen.

**Am Touchscreen** auf einem geführten PLAYER siebenmal zügig auf dieselbe freie Stelle tippen. Zwischen zwei Tipps dürfen höchstens 649 ms liegen. Wischen, längeres Drücken oder ein zweiter Finger unterbrechen die Folge. Die Geräte-PIN über das Zahlenfeld eingeben. **Cancel** kehrt zum Inhalt zurück. Die Anmeldung endet nach einer Minute, die lokale Konfiguration nach drei Minuten. Über **Sign out** die Ansicht jederzeit verlassen.

- **Playback** zeigt Wiedergabestatus, Temperatur, Speicher und das Ergebnis der Paketprüfung beim Start. **Start playback** öffnet die gespeicherte Startseite, **Reload page** lädt die Seite neu.
- **Allow page scrolling** speichert die Auswahl direkt nach der PIN. Sie gilt ab der nächsten Wiedergabe. **Start demo** öffnet das Testbild. Zum Beenden wieder siebenmal tippen und nach der PIN **Start playback** wählen.
- **SERVER certificate** erlaubt nach der PIN nur den Import des im Setup bestätigten SERVER-Zertifikats.
- **Unlock admin settings** öffnet die Passwortabfrage. Am PLAYER öffnet sich beim Antippen des Felds die Bildschirmtastatur. **⇧** schaltet Großbuchstaben um, **#+=** öffnet Sonderzeichen und **Done** schließt die Tastatur. **Unlock** schaltet die Admin-Einstellungen für höchstens zehn Minuten frei. **Lock admin settings** sperrt sie sofort wieder.
- **Device settings** ändert nach Wartungsfreigabe Anzeigename, HTTPS-Startseite und Geräte-PIN. Mit **Save** speichern und die neue Startseite mit **Start playback** aufrufen. Eine neue PIN in Passbolt nachtragen. Die Geräte-ID ist an das Wartungskonto gebunden und bleibt schreibgeschützt.
- **Show mouse pointer** schaltet den standardmäßig ausgeblendeten Zeiger nach der PIN sofort um. Die Auswahl bleibt nach dem Neustart erhalten. Zum Testen im Hochformat einmal ein- und wieder ausschalten. Mit der Geräte-PIN unter **Display** die gemeldeten Auflösungen, Bildfrequenzen und die Drehung mit **Apply** testen und innerhalb von 15 Sekunden bestätigen. Sonst stellt der PLAYER die vorherige Ausgabe wieder her. Beim ersten Test alle vier Touch-Ecken prüfen. Bei aktiviertem Scrollen über Text wischen und einen Link lange berühren. Es dürfen weder Markierungen noch ein Kontextmenü erscheinen. Normales Tippen und sieben Tipps für die PIN weiter prüfen.
- Nach der Admin-Freigabe **Display → Resolution → Custom…** für Sonderformate am HDMI-Ausgang. Breite und Höhe des Eingangssignals in Pixeln sowie die Bildrate in Hz laut LED-Controller eintragen. **Apply** drücken. Nur bei korrektem Bild **Keep changes** wählen. Bei schwarzem Bild abwarten. **Automatic** wählt wieder den bevorzugten Monitormodus.
- **Screenshot** zeigt nach der Geräte-PIN am Mac die aktuelle Wiedergabe. Auf dem Touchscreen zeigt **Show last playback image** das Bild unmittelbar vor dem Öffnen der Einstellungen. Die PIN-Eingabe wird so von der Aufnahme ausgenommen.

**Ubuntu-PLAYER aktualisieren** · Bei laufendem PLAYER mit eingerichteter PIN im neuen Installationspaket **U** wählen. IP, Wartungskonto und die gewünschte Start-URL eingeben. **U** installiert dabei die mitgelieferte PLAYER-Software. Die Wiedergabe startet kurz neu. Danach öffnet sich der Zugang wie in Schritt 2. Die Installation auf der eMMC, die PIN und die Standortdaten bleiben erhalten. Bei einem Fehler mit **4** die Installation prüfen.

## Ubuntu über USB neu installieren

**Nur für einen Systemwechsel.** Läuft bereits das frische Ubuntu, direkt mit der Einrichtung oben beginnen.

1. **R1 einrichten.command** doppelklicken. **2** eingeben und die Eingabetaste drücken. Der Starter prüft das Armbian-Image, die DEB und die USB-Dateien lokal.
2. Andere Rockchip-Geräte abziehen. PLAYER herunterfahren und stromlos machen. Den OTG-Schalter unten auf **1** stellen. Den blauen USB-Anschluss mit dem [dedizierten PLAYER-Datenkabel laut Hersteller](https://wiki.youyeetoo.com/en/r1/burnemmc) an den Mac anschließen. Der Hersteller nennt für den Mac ein USB-A-auf-A-Datenkabel mit USB-C-Adapter. Bei unklarer Belegung zuerst das Kabel prüfen.
3. **Recovery** gedrückt halten, das PLAYER-Netzteil anschließen und nach zwei bis drei Sekunden loslassen. Im Starter die Eingabetaste drücken. Erwartet wird **Loader**. Bei **Maskrom** ist ein zusätzlicher RK3588-Lader im RAM nötig. Dieser alternative Weg ist auf dem Gerät ungetestet.
4. Die angezeigte Größe prüfen und die Sicherung mit **j** starten. Rund 36 GiB auf dem Mac freihalten. Der Assistent liest den eMMC-Nutzerspeicher zweimal. Dieser Vorgang kann länger dauern.
5. **Erst nach erfolgreicher Sicherung** fordert der Starter zur Eingabe von **PLAYER** auf. Das bestätigt die Neuinstallation und den Verlust des bisherigen Systems. Jede andere Eingabe bricht vor dem Schreiben ab. Strom und USB angeschlossen lassen, bis das neue Image vollständig zurückgelesen und geprüft ist.
6. Erst nach der Erfolgsmeldung das USB-Datenkabel trennen, PLAYER ausschalten, OTG wieder auf HOST stellen und mit Monitor und LAN starten. Für die Ersteinrichtung ein isoliertes Testnetz mit Internet oder einen direkt am Mac angeschlossenen Ethernet-Adapter mit Internetfreigabe verwenden.
7. Der Assistent öffnet die geführte Einrichtung oben. Bei einer Unterbrechung vor dem Anlegen der Konten mit **3**, danach mit **W** fortfahren. Nach dem Neustart die gewählte Seite, Wischen, Kapitel, Film und erneuten Start zweimal prüfen.

## Wenn etwas schiefgeht

- Bei einer unerwarteten Gerätekennung oder fehlender eMMC-Erkennung anhalten. Die USB-Kennung identifiziert nur die Chipfamilie. Der Starter verlangt zusätzlich PLAYER-Merkmale im Bootbereich und das bekannte GPT-/ext4-Layout. Leere oder anders eingerichtete Boards werden abgewiesen.
- Bei Schreib- oder Lesefehlern USB und Strom angeschlossen lassen. Meldung und Sicherung aufheben. Keine weiteren Löschversuche starten. Die Sicherung unter `~/Library/Application Support/Fluxo/R1-Backups/` enthält private Gerätedaten und Schlüssel. Sie liegt als unverschlüsseltes Rohabbild in einem privaten lokalen Ordner. Ausschließlich auf einem geschützten Mac aufbewahren. Vollständig geprüfte Sicherungen enthalten `R1-emmc.img` und `SHA256SUMS`. Eine Datei mit Endung `.partial` ist keine abgeschlossene Sicherung.
- Die Sicherung umfasst den adressierbaren eMMC-Nutzerspeicher einschließlich der dortigen Bootdaten. Separate Hardware-Bootpartitionen und SPI sind ausgenommen. Die Rücksicherung und das Aufspielen über das USB-Flashkabel stehen noch aus. Der Start von der eMMC wurde nach Installation über ein temporäres RAM-System geprüft. Das Schreiben des neuen Images ist keine sichere Löschung aller alten Speicherblöcke.
- Nach dem Start zeigt `journalctl -b -u fluxo-r1 -u lightdm -n 60` die letzten Meldungen. Kühlung vor längeren Tests montieren. Bei einer nicht erreichbaren Startseite zeigt der PLAYER die lokale Offline-Seite und versucht die Verbindung erneut.

## Lokale Prüfung und Herkunft

`./R1\ einrichten.command --check` prüft die lokalen Dateien ohne Verbindung zum Gerät. Die Tests `python3 -B test-flash.py`, `python3 -B test-first-boot.py` und `python3 -B test-setup.py` benutzen temporäre Dateien und simulierte Geräte.

Das Mac-Paket enthält den mit dem NanoPi-Buildverfahren aus [Rockchip 304f073](https://github.com/rockchip-linux/rkdeveloptool/tree/304f073752fd25c854e1bcf05d8e7f925b1f4e14) erstellten ARM64-Client, den optionalen [RK3588-Loader](https://dl.radxa.com/rock5/sw/images/loader/), den öffentlichen SSH-Schlüssel der Referenz und die über SHA-256 geprüfte, digital signierte DEB. Das zuvor signaturgeprüfte Armbian-Image für R1 V3 liegt entweder neben dem Starter oder im Mac-Archiv unter `Downloads/Fluxo-Archiv/R1-2026-12-15`. Keine NanoPi-Firmware auf den R1 schreiben.

## Gemeinsamer Mac-Start

Im Testordner **Fluxo einrichten.command** öffnen. **1** startet den PLAYER-Assistenten.
Dort startet **2** die USB-Neuinstallation mit Sicherung. **3** richtet frisches Ubuntu über LAN ein. **4** vergleicht die PLAYER-Software und die Dienstdatei mit der geprüften DEB. Beim geführten Konto `fluxo-XXXX` prüft der Assistent zusätzlich den Systemzustand und zeigt die Übergabe erneut. Bei einem abweichenden manuellen Konto bleibt es beim Dateivergleich. Die Prüfung verändert keine Dienste.

Im ersten Menü startet **2** die APK-Einrichtung auf einem Android-Gerät mit
autorisiertem USB-Debugging. Android muss bereits installiert sein. **3** führt
zum SERVER. Dort installiert **2** Debian über USB und **3** nutzt ein frisches Debian mit aktivem Werkzugang. Firmware und Anmeldedaten bleiben gerätespezifisch.

Vor der Systemwahl beide Varianten mit identischer Seite, demselben Monitor
und derselben Auflösung prüfen. Jeweils zweimal Kaltstart, Touch-Scrollen,
Animation, HDMI-Neuverbindung und Verbindungsabbruch durchspielen. Temperatur
und Bildaussetzer zusammen protokollieren. Für den Langzeittest Kühlung montieren.
Für die CMS-Abnahme zusätzlich die Verbindung und die Wartungsbefehle am Standort prüfen.

### Prüfung beim Start

Die Einrichtung erstellt die SHA-256-Prüfliste aus der geprüften DEB.
Vor jedem Start der PLAYER-Software prüft systemd die ausgelieferten Dateien.
Ergebnisse stehen in `journalctl -b -u fluxo-r1`. Eine Warnung
blockiert die PLAYER-Software nicht. Bei einer Abweichung die separate Prüfung
im Einrichtungsmenü ausführen. Die Zertifikatsseite läuft getrennt von der PLAYER-Software.

## CMS über SSH verbinden oder trennen (Alternative)

1. Im PLAYER-Assistenten **5** wählen und das Standortzertifikat wie unten beschrieben importieren. Stabile LAN-Adressen für PLAYER und SERVER reservieren. Den PLAYER ins PLAYER-Netz des SERVER umstecken. Vom Wartungsrechner müssen beide per SSH erreichbar sein. Bei einer geänderten IP die SSH-Gerätekennung erneut mit dem Gerät abgleichen.
2. **C** wählen, die vierstellige PLAYER-ID, die IP des PLAYER, die SERVER-ID und dessen LAN-IP eingeben. Die CMS-Zuordnung hat Vorrang vor der gespeicherten Startseite. Der Dienst akzeptiert auf TCP 8765 nur Anfragen von dieser SERVER-Adresse. Der Assistent registriert den Fingerabdruck des PLAYER-Zertifikats beim SERVER. Die lokale PLAYER Config bleibt über Menü **6** und sieben Berührungen erreichbar.
3. Im CMS unter **Discovered PLAYERS** den PLAYER übernehmen, eine Seite zuweisen und alle Seiten des SERVERS veröffentlichen. Wiedergabe, Seitenpfad, Version und Messwerte kontrollieren. Für die Fernwartung die zeitlich begrenzte Freigabe am SERVER aktivieren. Screenshot, Demo, Neuladen und die vom PLAYER gemeldeten HDMI-Modi prüfen.
4. Zum Trennen **C** und statt der SERVER-ID **AUS** eingeben. Der PLAYER verwendet wieder seine manuelle Startseite. Die Registrierung auf dem SERVER getrennt entfernen. Beim Standortwechsel zuerst trennen.

## Zertifikat des SERVER

1. Am SERVER unter **SERVER Config → Network and certificate → HTTPS root certificate** die öffentliche CA herunterladen oder ab SERVER 0.1.67 beim Setup bzw. mit **USER/CRT** auf einen FAT32-Stick am SERVER exportieren. Bei Altständen kann der Taster den Stick löschen. Den Fingerabdruck mit der bestätigten Übergabe abgleichen.
2. Am bereits eingerichteten PLAYER mit Debian 13 oder Ubuntu 26.04 im PLAYER-Assistenten **5** wählen. PLAYER-Adresse und SERVER-ID eingeben, den Host für die Wiedergabe prüfen und die Fingerabdrücke für HTTPS und CMS mit der SERVER-Übergabe vergleichen. Nach Bestätigung installiert der Assistent den öffentlichen CMS-Projektschlüssel vom SERVER. Fehlt der Schlüssel am SERVER oder gehört der PLAYER zu einem anderen Projekt, bricht die Einrichtung ab. Die CERT-Taste und der Webupload ändern den Projektschlüssel nicht. Die SSH-Schlüssel beider Geräte müssen bereits bestätigt sein. Der Assistent installiert bei Bedarf `libnss3-tools` und richtet den Importdienst separat von der PLAYER-Software-DEB ein.
3. Einen der beiden Wege wählen.
   - **Stick** am vollständig gestarteten PLAYER anschließen. **CERT (Recovery)** etwa eine halbe Sekunde drücken und loslassen. Der Dienst liest die Datei `fluxo-1234-ca.crt` mit der tatsächlichen SERVER-ID aus dem Hauptverzeichnis der einzigen FAT32-Partition (beliebiger Name ab PLAYER 0.1.13). Der Stick wird nur lesend eingehängt. Bereits eingehängte oder mehrdeutige Datenträger werden übersprungen.
   - **Webupload** über Menüpunkt **6** öffnen. Im Browser mit der **PLAYER-PIN** entsperren, **SERVER certificate** öffnen, die öffentliche Datei auswählen und **Verify and import** drücken. Die Verbindung läuft für bis zu zehn Minuten über SSH. Den Link vertraulich behandeln. Nach fünf falschen Eingaben ist die Anmeldung für eine Minute gesperrt. Der PLAYER speichert für die PIN nur einen gesalzenen Prüfwert unter `/etc/fluxo-r1-pin` mit Dateimodus 0600. Nach einem Neuladen oder bei Zeitablauf die Verbindung mit Strg+C schließen und **6** erneut starten.
4. Unter **6 → SERVER certificate** den Eintrag **Imported** prüfen. Bei Problemen Uhrzeit, Gerätenamen, Netzwerk und `journalctl -b -u fluxo-r1-cert` prüfen. Chromium nach dem ersten Import neu starten. Die Start-URL bleibt unverändert. Den Abruf der eigentlichen SERVER-Seite separat prüfen.

Beide Wege prüfen genau eine öffentliche CA (PEM oder DER bis 4 KiB), den freigegebenen Fingerabdruck und die HTTPS-Antwort des SERVER. Die CA gilt im [Chromium-Zertifikatsspeicher](https://chromium.googlesource.com/chromium/src/+/main/docs/linux/cert_management.md) des Kioskbenutzers `signage` für TLS. Bei Standortwechsel alte Vertrauenseinträge prüfen und die Freigabe über **5** erneuern.

Beim normalen Einschalten **Recovery freilassen**. Im laufenden System verarbeitet der Dienst nur einen kurzen Druck nach vorherigem Ruhezustand. Ohne geeigneten Stick bleibt die Taste im PLAYER ohne Funktion. Für Android gilt die [Anleitung zur Standort-APK](../README.md#zertifikatsimport-am-verwalteten-r1).

## Installation und Wartung

Bei der Abnahme mit `python3 setup-r1.py --via 1001 --player-id 1002 --operation check` die passenden IDs verwenden. Der Check vergleicht die öffentlichen Projektschlüssel direkt über die geprüften SSH-Verbindungen. Anschließend im freigegebenen Browser **Take screenshot** sowie **Start demo** und **End demo** testen. Die Freigabe einzelner USB-Eingabegeräte erfordert eine gesonderte Entscheidung in der Werkstatt. Siehe [PLAYER fernsteuern](../../EINRICHTUNG.md#player-fernsteuern).

Ein vollständiges, vertrauenswürdig bezogenes Kit enthält die DEB, die gleichnamige Datei mit Endung `.sig`, den öffentlichen Schlüssel `fluxo-r1-release.pub` und die Einrichtungsdateien. Den privaten Schlüssel niemals auf Geräte oder ins Kit kopieren. Für die Ersteinrichtung den Fingerabdruck des öffentlichen Schlüssels mit der Teamablage vergleichen. Die Paketunterschrift deckt die DEB ab. Der Assistent und das Ubuntu-Abbild werden separat bereitgestellt.

- **macOS** – `R1 einrichten.command` mit Python 3 und OpenSSL 3 starten. Die USB-Version im Kit ist für Apple Silicon.
- **Ubuntu** – `bash setup-r1.sh` mit Python 3.11 oder neuer, OpenSSH und OpenSSL 3 ausführen. Für USB ist zusätzlich ein systemweit installiertes, vertrauenswürdiges `/usr/bin/rkdeveloptool` mit Zugriff auf das Board erforderlich.
- **Windows** – `setup-r1.cmd` startet Ubuntu über WSL 2. Die gleichen Voraussetzungen wie bei Ubuntu gelten dort. Das Kit lokal speichern. Den persönlichen SSH-Schlüssel in Ubuntu verwalten. Für den USB-Schritt muss das Board auch nach der USB-Neuanmeldung in WSL erreichbar sein. Windows und Ubuntu sind noch nicht für die Auslieferung getestet.

Auf Ubuntu und Windows die IP im isolierten Einrichtungsnetz angeben. Auf allen Systemen Menü 3 für die Ersteinrichtung mit vorbereitetem Ubuntu, U für Updates, 4 für die Übergabe, 5 für das Standortzertifikat und 6 für die Wartung wählen. Den vollständigen temporären Link aus dem Terminal im Browser öffnen. Vor einem Rechnerwechsel den neuen persönlichen Wartungsschlüssel autorisieren und die bestätigte Gerätekennung übernehmen.

Der Assistent prüft die DEB lokal und der PLAYER erneut vor der Installation. Der erste signierte Lauf hinterlegt den öffentlichen Schlüssel auf dem PLAYER. Ein Schlüsselwechsel und ältere Versionen werden abgewiesen. Bei Fehlern während eines Updates versucht der PLAYER das letzte passende signierte Paket wieder zu starten. Beim ersten Wechsel von der unsignierten PLAYER-Software ist das noch nicht möglich. Der Rückfall betrifft das Softwarepaket und die Prüfliste. Ein Stromausfall oder ein defektes Betriebssystem erfordert eine separate Wiederherstellung.

## PLAYER mit Einmalcode verbinden

Ablauf mit SERVER 0.1.61 und PLAYER 0.1.8 bzw. Android 0.1.69 im isolierten PLAYER-LAN.
Am PLAYER zuerst das geprüfte Standortzertifikat importieren. Android benötigt
das Office-Profil des Standorts und eine leere manuelle Start-URL.

1. In der angemeldeten SERVER Config oder im CMS unter **Devices** beim
   gewünschten Gerät neben **Unverified** auf **Connect** klicken. Die ID wird übernommen. Alternativ am PLAYER
   siebenmal tippen, die PIN eingeben und **Show code on PLAYER** wählen.
   Nur der Bildschirm des PLAYER zeigt den Code. Die Screenshot-Funktion
   ist während der Anzeige gesperrt. Den Code nicht fotografieren oder
   an unbekannte Anrufer weitergeben.
2. In **SERVER Config** oder im CMS unter **Devices** den richtigen SERVER
   und die Geräte-ID prüfen. Den achtstelligen Code unter **Connect PLAYER**
   bestätigen. Alternativ am SERVER z. B. `sudo fluxo-server confirm-player 1002`
   ausführen und den Code bei der Abfrage eingeben.
3. Der Code gilt zwei Minuten, einmalig und für höchstens fünf Fehlversuche.
   Bei Fehlern die Geräte-ID und den Standort prüfen. Der PLAYER verbindet sich automatisch und schließt die Codeanzeige nach der Rückmeldung.
   Im CMS hat der SERVER 40 Sekunden zum Abholen der Anfrage. SERVER Config wartet nach der Codeannahme bis zu 60 Sekunden auf die Rückmeldung des PLAYER. Bleibt sie aus, Netzwerk und Gerätestatus prüfen.
4. Im CMS **Add PLAYER** wählen, unter **Screen → Page to display** die Seite auswählen und **Publish all on this SERVER**
   wählen. Das veröffentlicht alle zugewiesenen Seiten dieses SERVERS.

## Wenn die Seite nicht erreichbar ist

Bei **Page unavailable** bleibt der Hinweis sichtbar. Auch wenn der eingerichtete SERVER beim Start fehlt, steht **Retry playback** bereit. **Ready for setup** erscheint auf einem noch nicht eingerichteten PLAYER. Der PLAYER lädt die HTTPS-Seite nach 15 Sekunden in einem Hintergrundtab. Erst nach erfolgreichem Laden wechselt die Anzeige. Eine Weiterleitung allein reicht dafür nicht. **Retry playback** stößt die Prüfung sofort an. Es läuft immer nur ein Versuch, nach spätestens 20 Sekunden wird er verworfen. Für lokale Inhalte das Standortzertifikat prüfen, für externe Inhalte die Freigabe am SERVER. Die Konfiguration bleibt über sieben Berührungen und die Geräte-PIN erreichbar.

Für Wartungsänderungen nach der PIN unter **Maintenance** das separate Web-Adminpasswort eingeben. [Nachrüstung und Abnahme](../../EINRICHTUNG.md#freigaben-und-wartung)
