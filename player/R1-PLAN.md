# fluxo PLAYER auf dem youyeetoo R1 V3

Planungsstand 15. Dezember 2026. Die folgenden Schritte sind ein Vorschlag. Die Freigabe für Kundenhardware steht aus.

## Ziel

Wir entwickeln den [Android-Player (APK)](README.md#android) und den Debian-Player (DEB) parallel. Beide verwenden dieselbe [CMS-Anbindung](CMS-INTEGRATION.md) über **Hub → Server → Player**. Die Wahl des Betriebssystems für den R1 bleibt bis zum Vergleich auf dem Gerät offen.

Der NanoPi behält seine Aufgaben für Standortnetz, Kopplung, Inhaltsverteilung und Fernwartung. Der R1 startet selbstständig, spielt die zuletzt bestätigte Insel auch ohne erreichbaren NanoPi ab und meldet den tatsächlich dargestellten Stand zurück.

Wir liefern ein geprüftes Basisimage, einen Einrichtungsassistenten und ein ARM64-Paket `fluxo-player`. Eine Erstinstallation darf das Image schreiben. Ein normales Softwareupdate muss ohne erneutes Flashen, Koppeln oder Eingeben der PIN möglich sein.

## 1. Referenzgerät sichern und Grafik abnehmen

- Den funktionierenden Versuchsaufbau dokumentieren und sichern. Boardrevision, Bootmedium, Bootloader, Kernel, Device Tree, GPU-Overlay, Mesa, Chromium, Startparameter und HDMI-Modi erfassen. Wiederherstellung auf einem zweiten Gerät oder Ersatzmedium prüfen.
- Mit [Armbian 26.11.3 Minimal für R1 V3](https://armbian.com/boards/youyeetoo-r1-v3) beginnen. Debian 13 Trixie, ARM64 und Vendor-Kernel 6.1.172 entsprechen dem Testverlauf. Image, Prüfsumme und Signatur archivieren und gegen einen vorher bestätigten Schlüssel prüfen.
- Den getesteten Stand mit `panthor-gpu` und Mesa 25.0.7 reproduzieren. Die beschleunigte Ausgabe in Chromium selbst belegen. Ein erfolgreiches `glxinfo` allein genügt nicht. WebGL, Canvas, Videos, Touch und Bildschirmschoner auf den echten Inselseiten messen.
- Den beobachteten Chromium-GPU-Absturz untersuchen. Temperatur, Takt, Speicher, Bildzeiten und Fehler mit montierter Kühlung im geplanten Gehäuse protokollieren. Gegen den bisherigen Android-Test und einen frischen Linux-Aufbau vergleichen.

**Freigabe** Erst nach reproduzierbarem Boot, funktionierender Wiederherstellung und einem 24-Stunden-Lauf ohne unerklärte Hänger, GPU-Abstürze oder Bildaussetzer das Basisimage festlegen. Bei Problemen zuerst Grafikstack und Kühlung isoliert vergleichen.

## 2. Minimalen Kiosk aufbauen

- **Eine Player Config für beide Zugänge.** Siebenmaliges Tippen in der vorgesehenen Ecke öffnet am R1 dieselbe Weboberfläche wie der Zugriff über den NanoPi. Die Geste lässt sich abschalten. Der Player-Dienst erkennt sie unabhängig von der angezeigten Seite. Vor den Einstellungen erscheint die Player-PIN. Die lokale Sitzung läuft getrennt von der Wiedergabe. Bei Abmeldung oder Inaktivität endet sie und die Insel erscheint wieder. Auch ohne Netzwerk muss die lokale Anmeldung funktionieren.
- Xorg und Chromium unter einem eigenen Benutzer ohne Administrationsrechte starten. Chromium-Sandbox aktiv lassen. Keine Desktop-Sitzung, Wiederherstellungsdialoge, Benachrichtigungen oder öffentlich erreichbare Debug-Schnittstelle. Tastaturausstieg, virtuelle Konsolen und externe Links am Gerät testen.
- Ein kleiner Player-Dienst verwaltet lokale Konfiguration, Status und Inhalte. Ein separater Kioskprozess verwaltet die grafische Sitzung. [systemd](https://manpages.debian.org/trixie/systemd/systemd.service.5.en.html) überwacht beide. Ein absichtlicher Stopp darf keine Neustartschleife auslösen.
- Der Wiedergabeprozess meldet die geladene Version und reagiert auf einen lokalen Funktionstest. Bei einem Hänger zuerst die Seite neu laden, dann Chromium, danach die grafische Sitzung neu starten. Wiederholungen begrenzen. Im Fehlerfall lokales Testbild und Diagnose anbieten. Den Hardware-Watchdog erst nach einem eigenen Ausfalltest aktivieren.
- **Stopp** zeigt eine schwarze Fläche und lässt Verwaltung und Status aktiv. **Start** nimmt die zugewiesene Seite wieder auf. **Player neu starten** startet die Wiedergabe neu. **Gerät neu starten** bootet das Board. Standardvorschlag für eine vorübergehende Pause ist die automatische Rückkehr zur Wiedergabe nach Stromwiederkehr. Eine dauerhafte Abschaltung braucht einen eigenen, ausdrücklich gespeicherten Zustand.

## 3. Display, Touch und Mauszeiger

- Beim Start und bei HDMI-Wechseln Anschluss, EDID und tatsächlich angebotene Modi per [RandR](https://manpages.debian.org/trixie/x11-xserver-utils/xrandr.1.en.html) ermitteln. Kein fest verdrahtetes HDMI-1. Erst den bevorzugten Bildschirmmodus verwenden, danach bestätigte Einstellungen pro Monitor.
- Nur unterstützte Kombinationen aus Auflösung und Hz anbieten. Rotation um 0, 90, 180 und 270 Grad sowie [Touch-Zuordnung](https://manpages.debian.org/trixie/xinput/xinput.1.en.html) gemeinsam anwenden. Alle vier Ecken und die Mitte prüfen. Physisches Signal, Rotation und Browserfläche getrennt melden.
- Neue Modi auf Probe anwenden. Ohne Bestätigung nach 15 Sekunden automatisch zurückschalten. Unbestätigte Einstellungen nach Stromverlust verwerfen. Nach HDMI-Verlust weiter verwaltbar bleiben.
- In der Player Config unter „Display and interaction“ den Mauszeiger pro Gerät einstellen und mit dem CMS synchronisieren. „Aus“ ist der Standard für Touch. „Automatisch“ zeigt den Zeiger bei Mausbewegung bis zur nächsten Ruhephase. „Ein“ lässt ihn sichtbar. Die [X11-Sitzung](https://manpages.debian.org/trixie/xserver-common/Xserver.1.en.html) übernimmt die Einstellung unabhängig vom Seiteninhalt.
- Browsergesten in Chromium konfigurieren. Ein-Finger-Scrollen, Tippen und animierte Kapitelwahl bleiben aktiv. Keine Gestensperre über Seiten-CSS. Pinch, Doppeltipp, Zurückwischen und Neuladen am oberen Rand auf dem angeschlossenen Touchscreen prüfen.
- Betriebssystem-Bildschirmschoner und automatische Displayabschaltung deaktivieren. Den Insel-Bildschirmschoner beibehalten.

## 4. Einrichtung und CMS integrieren

1. Büroassistent für macOS, Windows und Linux starten. Board und Zielmedium erkennen. Bei unklarer Zuordnung abbrechen. Vor dem Überschreiben Modell, Speichergröße und Ziel bestätigen lassen. Der NanoPi-Flasher in `server/setup-host.py` prüft das RK3566-Layout und braucht einen eigenen R1-Pfad. SD-Boot und Recovery über USB zunächst getrennt am R1 nachweisen.
2. Geprüftes Image und lokale Paketquelle vorbereiten. Installation wiederholbar gestalten. Für den Einsatz ohne Internet alle benötigten Pakete vorhalten. Vorhandene Geräte-ID, Schlüssel und Einstellungen beim erneuten Ausführen erhalten. Jede Neuinstallation erzeugt eigene Geräteschlüssel.
3. Am NanoPi autorisieren, Geräte-ID mit festem Präfix `fluxo-`, Name und Player-PIN setzen. Server-CA und Player-Fingerabdruck über den verifizierten Einrichtungsweg austauschen. Keine standortspezifischen privaten Schlüssel oder Passwörter ins Image übernehmen.
4. Den bestehenden [Player-Vertrag](CMS-INTEGRATION.md) für Erkennung, HTTPS, Status, Zuordnung und Player Config übernehmen. Im CMS erscheint der R1 unter dem Server. Seite zuweisen, veröffentlichen und die bestätigte Ausgabe prüfen. Bei Ersatz von 1002 das alte Gerät zuerst außer Betrieb nehmen und die neue Identität ausdrücklich bestätigen.
5. Den vorhandenen [Wartungsbriefkasten](../server/REMOTE-MAINTENANCE-SECURITY.md) für Screenshot, Demo und Display übernehmen. Start, Stopp und Neustart separat in CMS, Server und Player freigeben. Nur definierte Aktionen, keine Shellbefehle. Zeitfenster, Zielbindung, Signatur, Ablauf und Schutz vor Wiederholung beibehalten. Kein zusätzlicher WAN-Port.

## 5. Inhalt und Software unabhängig aktualisieren

| Ebene | Ablauf | Verhalten bei Fehlern |
|---|---|---|
| Inselinhalt | Der R1 erhält eine Änderungsmeldung vom NanoPi. Beim Start und nach Wiederverbindung gleicht er die Version ab. Fehlende Dateien über HTTPS laden, Größen und Hashes prüfen, lokal bereitstellen. | Aktive Dateien bis zur erfolgreichen Darstellung behalten. Bei Fehlern zur vorherigen Ausgabe zurückkehren. Danach unreferenzierte Dateien löschen. Ältere Versionen bleiben im CMS. |
| Player | `fluxo-player` als ARM64-DEB mit Versionsnummer und Abhängigkeiten über eine [signierte APT-Quelle](https://manpages.debian.org/trixie/apt/apt-secure.8.en.html) am Standort oder ein verifiziertes Offlinepaket installieren. Ein stabiler Starter schaltet zwischen zwei vorbereiteten Programmständen um. | Vorab Platz und Kompatibilität prüfen. Vorigen Stand und kompatible Konfiguration bis zur Bestätigung behalten. Fehlgeschlagene Starts automatisch zurücknehmen. Unterbrochene Paketinstallation beim Boot erkennen und reparieren. |
| Debian, Kernel und Grafik | Sicherheitsupdates auf einem Referenzgerät prüfen und gestaffelt ausrollen. Bootloader, Kernel, Mesa und Chromium als getestete Kombination freigeben. | Für Systemupdates zwei bootfähige Systempartitionen mit Bootzähler und bestätigtem Start prüfen, etwa mit [RAUC](https://rauc.readthedocs.io/en/latest/integration.html). Ohne nachgewiesene Bootloader-Unterstützung nur betreute Imagewechsel mit geprüftem Rettungsmedium. |

Der lokale Inhaltsspeicher braucht ein vollständiges, für den jeweiligen Player autorisiertes Manifest. Dafür die vorhandenen Exportdaten wiederverwenden. Eine lokale Auslieferung muss Pfade, Medienbereiche, Navigation und den getrennten Zugriff auf die Verwaltung korrekt behandeln. Externe Websites und Live-Daten benötigen einen erreichbaren Ursprung oder eine festgelegte Ersatzanzeige. Ein unerreichbarer Hub darf kein funktionierendes lokales Update zurückrollen.

## 6. Pilot und Freigabe

Jeden Fall mindestens zweimal auf dem Testaufbau ausführen. Daten und Kopplung des Kundenaufbaus erhalten. Destruktive Tests nur mit Ersatzmedium und gesicherter Wiederherstellung.

| Fall | Bestehenskriterium |
|---|---|
| Strom weg, Strom wieder da | R1 zuerst, NanoPi zuerst und gemeinsamer Kaltstart funktionieren ohne Eingriff. Letzte gültige Insel erscheint auch beim Kaltstart ohne Server. |
| Monitor aus, später eingesteckt, Modellwechsel | Richtige Auflösung, Touch-Zuordnung, kein abgeschnittener Rand. Testmonitor 1920 × 1200 und echter iiyama jeweils geprüft. |
| WAN aus, NanoPi aus, Verbindung wieder da | Lokale Medien und Navigation bleiben verfügbar. Genau die aktuelle Version wird nachgeholt. Keine periodischen Versionsabfragen. |
| Browserabsturz, hängende Seite, absichtlicher Stopp | Automatische Erholung bei Fehlern. Stopp bleibt bis zum Start oder vereinbarten Neustart wirksam. |
| Falsche Signatur, voller Speicher, Stromausfall während Update | Alter oder neuer bestätigter Stand bootet. Geräte-ID, Zertifikate, PIN und Zuordnung bleiben erhalten. |
| CMS und lokale Verwaltung | Screenshot, Demo, Moduswechsel und freigegebene Steueraktionen funktionieren. Abgelaufene oder fremde Aufträge werden abgewiesen. Siebenmaliges Tippen online und offline, deaktivierte Geste, PIN-Abfrage, Sitzungsablauf und Rückkehr zur Insel prüfen. |

Abnahme mit Gerätekennung, Softwareständen, Bootzeit bis zum Bild, Protokollen und Fotos des tatsächlichen Displays dokumentieren. Erst einen R1 als Pilot freigeben. APK und DEB getrennt bauen und ihre Updatewege jeweils von der letzten freigegebenen Version aus prüfen. Bei Änderungen an den gemeinsam genutzten Dateien in `player/app/src/main/assets` auch die Server Config und den Server-Paketbau testen.
