# Fluxo Player · PLAYER

Für die [Einrichtung](EINRICHTUNG.md) zuerst Ubuntu auf dem PLAYER testen.
Android bleibt als APK für bestehende Geräte verfügbar. Die Wahl des
Produktionssystems folgt nach dem Vergleich auf demselben Bildschirm.

Die signierte DEB enthält die Player Config und den CMS-Dienst für den SERVER. Der Assistent richtet Autostart und Wartungszugang ein. Ohne Start-URL und CMS-Zuordnung erscheint die lokale Einrichtung. Die Kundenabnahme einschließlich Ausfalltest steht aus.

Paket lokal mit `dpkg-deb` bauen und ohne Zugriff auf ein Board prüfen. Aus `player/r1/` in einem frischen Ausgabeverzeichnis ausführen.

```sh
out=$(mktemp -d)
SOURCE_DATE_EPOCH=1797379200 sh build-deb.sh "$out"
dpkg-deb --extract "$out"/*.deb "$out/root"
python3 -B test-package.py "$out/root"
```

Zur Installation den [Assistenten](EINRICHTUNG.md) mit der signierten DEB verwenden. Menü **U** prüft die Signatur vor der Übertragung und auf dem PLAYER. Die direkte Installation mit apt oder dpkg umgeht diese Prüfung. Menü **4** vergleicht den installierten Stand mit der signierten Vorlage.

Beim Start stehen die CPU-/SoC-Temperatur und der Speicher des Root-Dateisystems im Journal. Die Übersetzungsrichtlinie wird nur für den Dienst eingebunden. Für ein Ende des Tests `sudo systemctl stop fluxo-r1` ausführen. Die X11-Einstellungen für Bildschirmschoner und DPMS bleiben bis zum Ende der Sitzung geändert. Vor Paketwechsel oder Entfernen den Dienst stoppen.

### Player Config

Die geführte Installation richtet die Geräte-PIN als systemd-Credential ein. Der Kiosk läuft unter `signage`. Der Controller startet Chromium über eine private Pipe und erkennt sieben Tipps in einer isolierten Skriptumgebung. Die lokale Webansicht öffnet nur für diesen Vorgang einen Loopback-Port mit einmaligem Link und PIN-Prüfung. Der Mac-Assistent aktiviert über einen privaten Unix-Socket den zweiten, per SSH weitergeleiteten Zugang. Ohne Sitzung ist kein HTTP-Port erforderlich. Für die Abnahme den [Ablauf am Gerät](EINRICHTUNG.md#player-config-öffnen) verwenden.

Logo, Stylesheet und Testmuster stammen beim Paketbau direkt aus den Android-Assets. Der Assistent überträgt das größere Paket über die Standardeingabe des SSH-Prozesses. Das Installationsskript prüft vor dem Paketwechsel den SHA-256-Wert. Die Integritätsanzeige bezieht sich auf die installierten Paketdateien beim Start. Sie ist keine Attestierung von Bootloader und Betriebssystem.

Die bestehende Player-Software behält Insel 02. Neue eMMC-Einrichtungen ohne URL zeigen eine lokale Einrichtungsseite. Die Einrichtung kann sie in `/etc/fluxo-r1-start-url` überschreiben. Spätere Änderungen, ein geänderter PIN-Prüfwert und bestätigte Displaymodi liegen unter `~/.config/fluxo-r1/settings.json` des Kiosk-Kontos. Ein neuer expliziter URL-Eintrag im Assistenten hat Vorrang. Keine Zugangsdaten in URLs eintragen. Für eigene HDMI-Modi erzeugt der Player progressive [CVT-RBv2-Timings](https://glenwing.github.io/docs/VESA-CVT-1.2.pdf) mit xrandr und prüft den aktiven Modus. Eingabegrenzen der Player-Software sind 1–8192 Pixel pro Achse, 10–240 Hz und 25–600 MHz Pixeltakt. Treiber und Empfänger müssen das Timing akzeptieren. Bei einer LED-Wand zählt das Eingangssignal des Controllers. Ohne Bestätigung nach 15 Sekunden wird zurückgeschaltet. Projektspezifische Layoutregeln bleiben auf Insel 02 beschränkt.

Der Mauszeiger ist standardmäßig ausgeblendet. In Player Config steht **Show mouse pointer** direkt nach der PIN bereit. Der Schalter steuert X11 und Chromium gemeinsam, auch im Weston-Hochformat. Der Benutzer `signage` speichert die explizite Freigabe über `~/.config/fluxo-r1/cursor-visible`. Ohne diese Datei bleibt der Zeiger verborgen.

Die Wiedergabe verwendet dieselben Gestenregeln wie Android. Langes Drücken öffnet kein Kontextmenü, Textauswahl und das Ziehen von Links oder Bildern sind gesperrt. Zum Testen mit einem temporären Browserprofil `python3 -B test-touch.py "$out/root/usr/lib/fluxo-r1" /pfad/zu/chromium` ausführen.

## 1. Referenz und Grafik

Stand 15.12.2026 · **BLOCKED** für den Kundeneinsatz. Messungen auf dem bereits installierten PLAYER, kein neu geflashtes System. Dies ist ein Testwerkzeug für die Entwicklung. Es gehört weder in das Player-Paket noch in den Autostart.

### Referenzgerät

- Armbian meldet `youyeetoo-r1-v3`, Debian 13 ARM64, eMMC 29,1 GiB, Kernel `6.1.172-vendor-rk35xx`. Der laufende Bootloader meldet `2026.10_armbian-2026.10-S5508-P3b3f-H64e0-V2bf4-Bd800-R448a`. Device Tree kompatibel mit `youyeetoo,r1` und `rockchip,rk3588`. Das Archiv enthält die PLAYER-DTB aus /boot und den Hash des laufenden Device Trees.
- Overlay `panthor-gpu`, Mesa 25.0.7, Mali-G610 (Panfrost), Chromium 156.0.8078.149. Xorg auf :0, Benutzer signage. Beim Erstkontakt lief kein Chromium und HDMI war verbunden, aber inaktiv. Der frühere Chromium-Aufruf ist damit nicht rekonstruierbar.
- [Armbian PLAYER](https://armbian.com/boards/youyeetoo-r1-v3), Trixie vendor minimal 26.11.3. SHA-256 der XZ-Datei `3f89a3ce4436294e1ae5ce4e2d6e6d0fe744eb438efea131a2bfb9b3b2337747`. XZ-Test und Signatur gegen [Armbians veröffentlichten Fingerabdruck](https://docs.armbian.com/getting-started/choosing-an-image/) `DF00 FAF1 C577 104B 50BF 1D00 93D6 889F 9F0E 78D5` erfolgreich.
- Im privaten Mac-Archiv liegen Image, Signatur, Prüfsummen, Paketliste und ausgewählte Systemdateien. Alle elf Konfigurations- und Bootdateien wurden testweise entpackt und einzeln gegen das Gerät geprüft. Das ist keine bootfähige Kopie der eMMC. Bei einem Neuaufbau Gerätekennungen und Root-Dateisystem in armbianEnv.txt prüfen. Keine alten Partitions-UUIDs blind übernehmen.

### Kurztest wiederholen

Nur mit einem abgeschlossenen, vertrauenswürdigen Testexport ohne Zugangsdaten arbeiten. Unter dem unprivilegierten Benutzer der laufenden X11-Sitzung im Ordner mit benchmark.py und frames.js starten. Der Bildschirm muss aktiv sein. Vorher mit `xrandr --current` Auflösung und Rotation dokumentieren. Getestet wurde HDMI 1920 × 1080 bei 60 Hz mit Rotation nach rechts, Browser 1080 × 1920. Zwischen Läufen abkühlen lassen.

```sh
python3 -B benchmark.py /pfad/zum/site default referenz > referenz.jsonl 2> referenz.log
python3 -B benchmark.py /pfad/zum/site gles vergleich > vergleich.jsonl 2> vergleich.log
```

Der Test nutzt ein temporäres Chromium-Profil mit Sandbox, eine lokale HTTP-Auslieferung auf Loopback und eine Diagnose-Pipe. Er setzt für die Testseite den Leerlauf auf eine Sekunde, wechselt Kapitel, spielt das stummgeschaltete 4K-Medium kurz ab und weckt den Bildschirmschoner mit einem simulierten Touch. Die PNG-Datei zeigt den Bildschirmschoner. Das Werkzeug bricht bei erfassten 65 °C ab. Dieser vorsichtige Grenzwert gilt nur für den Kurztest.

Die erste JSON-Zeile enthält die Chromium-Grafikfunktionen. In der zweiten stehen `metrics.presentation_ms` für Hinweg, Rückweg und Bildschirmschoner sowie Videostatistik, Decoder, Temperatur, Takt und freier Speicher. Die Abstände stammen aus Chromium-Traces, sie messen keine physischen HDMI-Signale. Der Test meldet Funktionsfehler per Exitcode. Bildzeiten und Systemprotokolle separat beurteilen.

### Befunde

- Chromium bestätigt GPU-Compositing, Canvas und WebGL. Der Standardstart versucht zunächst erfolglos Desktop-OpenGL, dann funktioniert GLES. Mit `--use-gl=angle --use-angle=gles` entfällt dieser Fehler. Der Versuch mit Zero-Copy brachte keinen belegbaren Vorteil. Im Protokoll stehen außerdem eine fehlende sram-supply-Eigenschaft im Device Tree und ein fehlender UPower-Dienst. Ein Zusammenhang mit einem früheren Absturz ist nicht belegt.
- Im Testexport mit den Staging-Assets betrug der größte Bildabstand im Schoner mit GLES in zwei Läufen 99,93 und 66,58 ms. Die verdeckte Einblendung des Startbilds entfällt jetzt im lokalen Stylesheet. Mit der entsprechenden Korrektur im Testexport sanken die Maxima auf 16,71 und 16,73 ms. Mit Standardstart sank der Wert von 99,91 auf 16,75 ms. Messdauer je Schonerfenster 1,6 Sekunden ab 250 ms nach dem Auslösen.
- Gelegentliche längere Bildabstände beim Zurückscrollen bleiben. Ein Test ohne Menüübergang beseitigte sie nicht zuverlässig. Die Navigation bleibt unverändert. Chromium nutzte für das Video den FFmpeg-Softwaredecoder. Eine kurze fehlerfreie Sequenz reicht für die Abnahme eines ganzen Films nicht aus.

### Abschlussprüfung auf der lokalen Fassung

Zwei Läufe mit lokalen Dekarium-Dateien und GLES auf dem PLAYER. Beide zeigten einen bewegten Schoner über die ganze Browserfläche, erfolgreiches Aufwecken per emuliertem Touch und keine Seitenfehler. In den Kernelprotokollen des aktuellen Starts fand sich kein GPU-Reset. Die vorigen Bootprotokolle decken den historischen Fehler nicht ab.

| Messung | Lauf 1 | Lauf 2 |
|---|---:|---:|
| Größter Bildabstand beim Hinweg | 17,22 ms | 17,66 ms |
| Größter Bildabstand beim Rückweg | 50,00 ms | 33,33 ms |
| Größter Bildabstand im Schoner | 16,74 ms | 16,70 ms |
| Verlorene Videobilder in ca. 1,8 s | 0 von 48 | 0 von 48 |
| Höchste erfasste Sensortemperatur | 48,1 °C | 49,9 °C |

Im lokalen Chrome-Test wurden die Startseite, das Erreichen der unteren rechten Ecke, die verdeckte Startseite im Schoner und die Rückkehr per Klick oder Touch bei 1080 × 1920, 1600 × 900, 820 × 1180 und 390 × 844 geprüft. Die Kapitelwahl inklusive reduzierter Bewegung wurde zusätzlich bei 390 × 650 geprüft.

### Noch offen

Wiederherstellung und Start auf separatem Medium prüfen. Den bestehenden PLAYER unverändert als Referenz behalten. Ein Touchpanel anschließen, die physische Eingabe messen und denselben Ablauf auf Android und einem frischen Linux-Aufbau vergleichen. Ein gekühltes Gerät im Zielgehäuse mindestens 24 Stunden mit echten Inhalten testen. Den früheren GPU-Absturz weiter untersuchen. Ohne diese Nachweise bleibt Block 1 offen.

### Nachtest mit Insel 02 auf Staging

Für den Vergleich mit dem ursprünglichen Android-Browser ist [Insel 02 auf Staging](https://staging.systopic.net/projects.signage/dekarium.screens/public/insel_02/) die Referenz. Der Test öffnet die Seite direkt per HTTPS. Der lokale HTTP-Server wird nur für den Export von Insel 03 gebraucht.

```sh
python3 -B benchmark.py staging02 gles original-1 --video 1 > original-1.jsonl 2> original-1.log
python3 -B benchmark.py staging02 gles optimiert-1 --video 1 --optimized > optimiert-1.jsonl 2> optimiert-1.log
```

Die drei Videos sind in Seitenreihenfolge mit 1, 2 und 3 auswählbar. Bei jedem Lauf einen neuen Ausgabenamen verwenden. Die Testseite bleibt auf Staging unverändert. `--optimized` ergänzt nur in der laufenden Seite zwei Regeln. Der verdeckte Startbildschirm bleibt während des Schoners unsichtbar und Chromium kann die Inhaltsebene für die Überblendung vorbereiten. Nach einer Veröffentlichung der CSS-Änderungen die Referenz neu bestimmen.

Das Werkzeug springt über die Kapitellinks ans Ende und zurück. Nach dem Schoner prüft es das Aufwecken. Vor dem Video gilt wieder der reguläre Leerlauf. Der Test tippt per Chromium-Touchemulation auf das gewählte Video und dessen Schließen-Knopf, prüft dabei die Trefferflächen und erwartet die Rückkehr zur Insel. Die rund zwei Sekunden lange Videostichprobe läuft stumm. Der Test dokumentiert den separaten HTTP-404 für das fehlende favicon.ico unter notices.

Der zusätzliche Chrome-Test mit dem lokalen Stylesheet umfasste alle vier Kapitel, Öffnen und Schließen des ersten Films, den Logo-Anschlag am unteren rechten Rand und Aufwecken. Geprüfte Größen waren 1600 × 900, 820 × 1180, 390 × 844 und 1080 × 1920. Für die Videoansicht der Staging-Seite müssen die bestehenden Regeln für `data-dekarium-box` mitgeliefert werden.

| PLAYER, Hochformat, GLES | Staging, drei erste Läufe | Testvariante, drei abschließende Läufe |
|---|---:|---:|
| Längster Bildabstand beim Kapitelwechsel | 66,67 ms | 33,40 ms |
| Bildabstände über 25 ms beim Zurückscrollen je Lauf | 11 / 8 / 5 | 2 / 0 / 1 |
| Längster Bildabstand im Schoner | 33,33 ms | 16,75 ms |
| Verlorene Videobilder in drei Stichproben | 0 von 164 | 0 von 166 |

Stichproben vom 15.12.2026 mit frischen Browserprofilen. Der Aufruf der Videos wurde nach den ersten Läufen von programmatischem Klick auf simulierten Touch umgestellt. Die Filme starten erst nach der Messung von Navigation und Schoner. Die Werte schwanken zwischen Läufen. In einem weiteren Kontrolllauf auf der unveränderten Seite gab es beim Zurückscrollen drei Abstände über 25 ms. Ein direkter Vergleich mit Android steht aus.

### Laufende Bildschirmvorschau von Insel 02

Für diesen Vergleich wurde die Staging-URL als Startseite eingerichtet. Die Player-Software läuft mit Ton, ohne Diagnose-Port, mit eigenem flüchtigem Profil und abgeschalteten Übersetzungsangeboten. Sie ändert keine systemweiten Chromium- oder Aktualisierungsrichtlinien. Der normale Bildschirmschoner der Insel bleibt aktiv. X11-Bildschirmschoner und DPMS sind für die laufende X-Sitzung aus.

Der Test vom 15.12.2026 lief als temporäre System-Unit `fluxo-insel02-test.service` unter `signage`. Der Browser bleibt beim Abmelden von SSH offen. Die Unit wird beim Neustart des Boards verworfen. Ein manueller Stopp entfernt die temporäre Unit. Zum erneuten Start auf dem Referenzgerät muss die grafische Sitzung bereits laufen und der angeschlossene Bildschirm eingerichtet sein. Im Verzeichnis mit `player.sh`, `hide-cursor.py`, `kiosk/` und `policies/` starten. Diese Dateien müssen für signage lesbar sein. Die Player-Software benötigt Python 3, libX11 und libXfixes. Der private Mount stellt nur dieser Unit die Richtlinie `TranslateEnabled=false` bereit. Den Befehl nur auf dem Testgerät mit leerem Chromium-Richtlinienverzeichnis verwenden, damit keine anderen Vorgaben überdeckt werden.

```sh
systemd-run --unit=fluxo-insel02-test --collect --uid=signage \
  --working-directory=/home/signage -p RuntimeDirectory=fluxo-insel02-test \
  -p RuntimeDirectoryMode=0700 -p Restart=on-failure -p RestartSec=5s \
  -p StartLimitIntervalSec=120 -p StartLimitBurst=3 \
  -p "BindReadOnlyPaths=$PWD/policies:/etc/chromium/policies" \
  --setenv=DISPLAY=:0 --setenv=XAUTHORITY=/home/signage/.Xauthority \
  --setenv=XDG_RUNTIME_DIR=/run/user/$(id -u signage) \
  --setenv=DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u signage)/bus \
  /bin/sh "$PWD/player.sh"
```

Der vollständige X11-Bildschirm wurde bei 1080 × 1920 am oberen Rand, beim Überfahren von Links, nach der Kapitelwahl und nach einem Neustart kontrolliert. Eine zweite, kurzlebige Instanz mit `--simulate-outdated-no-au` zeigte dasselbe Startbild. Der Test umfasst keine echten Paketupdates. Im ersten Lauf protokollierte Chromium zweimal `GetVSyncParametersIfAvailable`. Ein DNS-, TLS- oder Ladefehler kann weiterhin eine Chromium-Fehlerseite auslösen. Die direkte Player-Software ist kein Offline-Player.

Die Querformat-Player-Software verwendet das Chromium-Kioskfenster im Vollbild. Beim Start als App war kurz eine Openbox-Titelleiste sichtbar. XFixes blendet den Zeiger während der Sitzung aus. Die Gesteneinstellungen liegen im Chromium-Start. Die Erweiterung setzt weder `touch-action` noch `overscroll-behavior`. Ein vertikaler Wisch soll die Insel scrollen. Für den Test auch die Mitte eines langen Kapitels ansteuern, dann im Menü zurück zum Anfang springen.

Im lokalen Chrome-Test mit simulierten Berührungen funktionierten Ein-Finger-Scrollen und Kapitelwahl bei 1920 × 1080, 820 × 1180 und 390 × 844. Der Doppeltipp änderte den Zoom nicht. Ein simulierter Pinch vergrößerte trotz `--disable-pinch` auf das Dreifache. Auf dem PLAYER nach dem nächsten Start der geänderten Player-Software direkt am Touchscreen prüfen, ob der Zoom bei 100 Prozent bleibt, der horizontale Wisch keine Browsernavigation auslöst und das Ziehen am Seitenanfang die Seite nicht neu lädt.

Der auf dem Monitor fotografierte Punkt oben rechts war im X11-Bild nicht sichtbar.

### PLAYER im Querformat, 15.12.2026

Für die Kioskvariante mit eigenem, flüchtigem Profil auf dem Board im Verzeichnis `r1/` ausführen. Die Messung benötigt einen schreibbaren Ausgabepfad. Zwischen den kurzen Läufen abkühlen lassen. Die Auswahl der Videostichprobe beeinflusst die vorherige Scrollmessung nicht.

```sh
python3 -B benchmark.py staging02 gles "$HOME/insel02-preview-1" --preview --video 1
```

Die Player-Software lädt die acht Inselbilder frühzeitig und bereitet die Kapitel als separate Ebenen vor. Das Menü blendet über die Deckkraft aus. Das Logo bewegt sich mit zwei unabhängigen Transformationen. Der Browser behält das native animierte Scrollen bei. Die Erweiterung greift nur auf dem Testpfad. Die Inhalte auf Staging bleiben unverändert.

| 1920 × 1080, 60 Hz, GLES, je ein frisches Profil | Vorher, nur Gestensperre | Player-Software mit Optimierungen |
|---|---:|---:|
| Bildabstände über 25 ms, beide Richtungen zusammen | 8 / 9 | 4 / 5 / 4 |
| Größter Bildabstand beim Kapitelwechsel in ms | 66,63 / 50,00 | 33,33 / 33,33 / 33,38 |
| Größter Bildabstand im Schoner in ms | 16,74 / 16,71 | 19,66 / 18,23 / 17,85 |
| Verlorene Videobilder | 0 von 107 (Film 1 zweimal) | 0 von 161 (Filme 1, 2 und 3) |

Hin- und Rückweg über jeweils 4795 px. Jeder Weg wird 1,3 Sekunden lang gemessen. Diese Messreihe stammt aus der früheren Player-Software mit gesperrtem Touch-Scrollen. Die Sprünge wurden über das Kapitelmenü ausgelöst. Die Werte beschreiben kein manuelles Wischen. Die Optimierungen verringerten die längsten Pausen beim Scrollen. Im Schoner wurden beide Male keine Abstände über 25 ms beobachtet. Die Tests bestätigen keine durchgehenden 60 fps. Die höchste gemessene Temperatur in den drei abschließenden Läufen betrug 54,54 °C. Keine dauerhafte Taktänderung. Die drei Filme laufen hier per FFmpeg-Softwaredecoder. Nur rund zwei Sekunden je Film geprüft. Vor der Plattformentscheidung mit Kühlung komplette Filme und dieselben Bewegungen unter Android vergleichen. Keine Freigabe auf Basis dieser Kurztests.

### Scrollmonitor für Insel 02

Nur für die 60-Hz-Player-Software. Das Verzeichnis `probe/` neben `player.sh` auf dem Testgerät ablegen und beim obigen `systemd-run` zusätzlich `--setenv=FLUXO_FRAME_PROBE=1` vor `/bin/sh` angeben. Ohne diese Variable bleibt die Diagnose aus. Im Terminal auf dem PLAYER oder über die bestehende SSH-Verbindung mitlesen.

```sh
journalctl -b -u fluxo-insel02-test -o cat --no-pager --grep='^R1-RAF ' -n 12 -f
```

Der Browser meldet pro Scrollbewegung die Zahl der `requestAnimationFrame`-Intervalle, deren Maximum und die Anzahl über 25 ms. Ein einzelnes Intervall über 25 ms löst eine zusätzliche Zeile aus. Die GPU-Angabe „vorher“ ist der letzte Messwert bis 24 ms vor Intervallbeginn. „Im Intervall“ zeigt den beobachteten Bereich und die Zahl der Messwerte. Fehlende Werte erscheinen als `?`. Die Uhrzeit vorne ist die lokale Meldezeit des PLAYER. Die Zuordnung erfolgt anhand der Frame-Zeitstempel mit `performance.timeOrigin` und der Systemzeit des Boards.

Der Monitor arbeitet lokal ohne Debug-Port. Er öffnet keinen Netzwerkdienst und verändert weder den GPU-Takt noch die Touch-Eingaben. Pointerdown, Mausrad oder Scrollen starten die Messung. Nach 160 ms Ruhe endet sie. Das Hilfsprogramm liest `cur_freq` während der Messung ungefähr alle 8 ms. Es stoppt die Abfrage auch bei fehlendem Endsignal nach 1,1 Sekunden ohne Lebenszeichen. Im Leerlauf wartet es auf der lokalen Pipe. Die Messung selbst kostet etwas Rechenzeit. Bei Browserneustart wechselt die Pipe mit dem temporären Profil.

Die Werte beschreiben Callback-Abstände. Der Compositor kann unabhängig scrollen. Weder tatsächlich verlorene HDMI-Bilder noch die Ursache des Ruckelns lassen sich allein aus den Abständen und dem GPU-Takt bestimmen. Bei Bedarf denselben Weg mit und ohne Diagnose vergleichen.

### Manuelles Wischen und langer Druck, Insel 02 am 15.12.2026

| GPU-Untergrenze | Gesten | rAF-Intervalle über 25 ms | Maximum |
|---|---:|---:|---:|
| 200 MHz ab 16:06:21, gesamte Referenz | 32 | 82 / 1948 (4,21 %) | 74,1 ms |
| davon nach dem Neuladen um 16:08:59 | 15 | 33 / 1020 (3,24 %) | 66,6 ms |
| 600 MHz ab 16:10:24 | 14 | 42 / 1332 (3,15 %) | 72,4 ms |

Beim Versuch mit höherer Untergrenze meldete der Treiber weiterhin 200 bis 600 MHz. In 19 der 42 langen Intervalle lagen alle Stichproben bei 600 MHz, darunter die längste Pause. Die Gesten waren unterschiedlich. Kein belastbarer Vorteil für eine dauerhafte Taktänderung. Höchste gemessene Temperatur im Versuch 41,6 °C. Untergrenze um 16:12:06 wieder bei 200 MHz.

Die Player-Software unterbindet im Chromium-Inhaltsskript Kontextmenü, Auswahl und Ziehen. Bei Berührung eines Links ab 500 ms unterdrückt sie zusätzlich den Klick beim Loslassen. Auf dem PLAYER im separaten Chromium-Profil mit simulierter Berührung geprüft. Bild- und Videolink blieben nach 950 ms geschlossen, ein kurzer Tipp spielte das Video ab. Am Touchscreen noch zwei Gesten prüfen. Erst lange drücken und loslassen, dann lange drücken und seitlich ziehen. Es darf kein Menü oder geteiltes Fenster erscheinen. Danach mit einem Finger scrollen und das Video kurz antippen.

### Wischvergleich mit und ohne Scrollbalken, 15.12.2026

Die Messung vom 15.12. verwendete `--hide-scrollbars`. Beim Nachtest am 16.12. blieb der projektspezifische Scrollbalken damit sichtbar. Erst mit zusätzlichem `--blink-settings=hideScrollbars=true` belegte er in Chrome auf Insel 02 0 statt 3 Pixel. Die früheren Laufzeiten belegen daher keinen ursächlichen Zusammenhang zwischen Scrollbalken und Ruckeln. Die Seite erhält weiterhin normale Touch-Ereignisse. Keine Änderungen an Staging, CPU- oder GPU-Vorgaben.

PLAYER im Querformat, 1920 × 1080 bei 60 Hz. Je ein frisches Chromium-Profil mit der Kiosk-Erweiterung, fünf Wischbewegungen ab (930, 860) um 630 px nach oben mit nominell 120 Eingaben/s über die lokale DevTools-Pipe. Das Nachlaufen variiert. Nur Intervalle innerhalb der Gesten zählen. Angegeben sind Abstände über 25 ms bezogen auf alle gemessenen Intervalle derselben Art.

| Lauf | requestAnimationFrame | AnimationFrame::Presentation | Display::DrawAndSwap |
|---|---:|---:|---:|
| Mit Scrollbalken | 30/222 | 28/220 | 29/218 |
| Ohne Scrollbalken | 2/251 | 4/251 | 10/238 |
| Ohne Scrollbalken | 2/251 | 6/252 | 13/236 |
| Mit Scrollbalken | 43/210 | 41/208 | 42/206 |

Die Häufigkeit langer Intervalle sank in beiden Läufen. Das längste Präsentationsintervall blieb bei knapp 55 ms. Die Eingaberate des Simulators hat erheblichen Einfluss. Die Zahlen sind keine Messung der HDMI-Ausgabe und lassen sich nicht mit den manuellen Gesten oben gleichsetzen. Kürzere CPU-Abtastung, höhere Mindestfrequenzen, Beschränkung auf die großen Kerne und Software-Rasterung brachten in den Einzelversuchen keinen überzeugenden Vorteil.

Im separaten Funktionstest mit dem Schalter öffnete und schloss sich der erste Film per Touch. 55 Videobilder in rund zwei Sekunden, keine verworfen. Kapitelwechsel von 0 auf 4795 px und zurück mit maximal 47,94 bzw. 47,20 ms, Bildschirmschoner maximal 17,74 ms. Vor der Plattformwahl das Wischen am Touchpanel nach einer Pause, wiederholte Wischbewegungen mitten im Kapitel und die Menüfahrt mit der Android-Referenz bei gleicher Auflösung und Bildfrequenz vergleichen.

### Wischen mit Animationen, Insel 02 am 15.12.2026

Flüchtige Player-Software mit zwei bereits geladenen Inselbildern. Die Bilder zoomen, verschieben und überblenden sich. Eine Beschriftung bewegt sich separat. Keine Änderung der veröffentlichten Seite. Chromium mit `--hide-scrollbars`, 1920 × 1080 bei 60 Hz. Pro Lauf fünf simulierte Wischbewegungen ab (460, 860) neben der 1280 × 720 px großen Animation. Zeitabstände über 25 ms im Chromium-Trace.

| Lauf | AnimationFrame::Presentation | Maximum | Display::DrawAndSwap |
|---|---:|---:|---:|
| Mit Animation | 4/249 | 56,1 ms | 0/251 |
| Ohne Animation | 4/251 | 56,2 ms | 12/238 |
| Mit Animation | 4/252 | 38,9 ms | 2/253 |

Alle drei Läufe erreichten mehr als 3600 px. Im gesonderten ersten Versuch ab (930, 860) blieb die Seite nach dem dritten Wischen bei 1864 px stehen, während die Animation weiterlief. Ursache ungeklärt. Die Wiederholung derselben Spur erreichte 3739 px mit 5/250 langen Präsentationsintervallen. Die Kurztests zeigen keine erkennbare Verschlechterung durch diese Animationen. Sie belegen weder durchgehende 60 fps noch Reserven für andere Inhalte. Am gekühlten Gerät mit echten Touch-Gesten, dem anspruchsvollsten geplanten Inhalt und Android gegenprüfen.

### Release PLAYER

Mit OpenSSL 3 auf dem autorisierten Build-Rechner `bash sign-r1.sh SCHLÜSSELORDNER PAKET.deb` ausführen. Nur zur einmaligen Einrichtung eines neuen Produktschlüssels dient die zusätzliche Option `--init`. Den öffentlichen Schlüssel im Quellstand belassen. Die Prüfsumme in setup-r1.py muss zur exakt signierten DEB passen. Aufbau und Grenzen sind in EINRICHTUNG.md beschrieben.

### HDMI-Synchronisation ab 0.1.2

In der Openbox-Sitzung startet der Player vor Chromium den X11-Compositor
picom. Die Datei `picom.conf` aktiviert VSync mit XRender und lässt auch
Vollbildfenster über den Compositor laufen. Die HDMI-Auflösung, Drehung,
Bildfrequenz und Animationszeiten bleiben erhalten. Der Installer installiert
picom über die Systempaketquelle vor dem ersten Neustart der Wiedergabe.
Ist picom bereits vorhanden, braucht dieser Schritt keine Internetverbindung.

In der laufenden Sitzung mit `systemctl status fluxo-r1` und `pgrep -a -u signage -x picom`
prüfen, dass der Compositor weiterhin läuft. Wenn picom beim Start ausfällt,
läuft die Wiedergabe weiter. Im Journal steht dann „could not start picom“.
Für einen Vergleich kann ein temporäres systemd-Drop-in der Player-Unit
`Environment=FLUXO_VSYNC=0` setzen. Nach dem Vergleich nur dieses Drop-in
entfernen, die Unit neu laden und die Wiedergabe neu starten.

Zur Abnahme den Schoner im Hochformat mindestens zwei Minuten beobachten.
Auf die Außenkante, die Innenkante und die Jahreszahl achten, auch nach
Richtungswechseln. Danach per Touch aufwecken, scrollen und das Video öffnen.
Ein Browser-Screenshot allein erfasst keine Fehler bei der HDMI-Ausgabe.

### Hochformat am PLAYER ab 0.1.3

Bei Bildrissen im Hochformat auf einem HDMI-Display ohne Touch kann der
Wartungsdienst Weston aus der Ubuntu-Paketquelle verwenden. Zuerst den
gewünschten HDMI-Modus und die Drehung im Player bestätigen. Mit
`systemctl edit fluxo-r1` unter `[Service]` die Zeile
`Environment=FLUXO_PORTRAIT=weston` ergänzen und den Dienst neu starten.
Im Journal muss bei Rechtsdrehung `Fluxo HDMI` mit `rotate-270` erscheinen.
Das CMS zeigt weiterhin die logische Drehung an. Nach einem Wechsel der
Ausrichtung die Wiedergabe über den Dienst neu starten.

Ohne Weston, bei erkanntem direktem Touchscreen oder im Querformat bleibt
die X11-Ausgabe aktiv. Zum Zurückstellen nur diese Umgebungsvariable
entfernen und den Dienst neu starten. Der Website-Timer bleibt unverändert.
