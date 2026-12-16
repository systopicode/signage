# fluxo PLAYER · CMS-Anbindung und Wartung

Der NanoPi verbindet sich ausgehend über geprüftes HTTPS mit dem CMS-Hub. Der
Player arbeitet im Standortnetz mit dem NanoPi und spielt dessen aktive
Inhaltsversion ab.

## Verbindung und Identität

1. Im CMS unter **Signage → Devices** einen Server im lokalen Hub anlegen.
   **Get connection link → Copy connection link** wählen und den kompletten
   Einmallink in **Server Config → Connect to CMS** einfügen. Der Link gilt
   zehn Minuten und kann einmal verwendet werden. Danach speichert der NanoPi
   die Zugangsdaten des Hubs für Inhaltsabruf und Statusmeldungen.
2. Die signierte APK mit dem [Büroassistenten](README.md#android-im-büro-einrichten)
   auf dem Android-Player installieren. Der Assistent hinterlegt beim NanoPi
   die Adresse und den SHA-256-Fingerabdruck des Player-Zertifikats.
3. In **Server Config** den vorbereiteten Player öffnen, die vierstellige
   Geräte-ID und die Player-PIN setzen. Für CMS-gesteuerte Wiedergabe die manuelle
   Start-URL leer lassen.
4. Im CMS unter **Discovered players → Add player** den gemeldeten Player
   hinzufügen. Eine Seite wählen und mit **Publish all on this server** ausspielen.
   Der Player-Dialog ändert die Zuweisung eines Players. Der Build umfasst alle
   zugewiesenen Seiten dieses Servers, deren Unterseiten und gemäß Navigation
   verlinkte Inhalte. Die Übertragung verwendet vorhandene Dateien wieder.
   **Last edited** zeigt das Bearbeitungsdatum des zugewiesenen Seiteneintrags
   in der Standardsprache. Medien und Unterseiten haben eigene Änderungszeiten.
   **Observed since** beginnt mit der ersten zusammenhängenden CMS-Meldung.
   Nach einer längeren Meldelücke beginnt eine neue Beobachtung. Beim Player
   gilt das auch für Seitenwechsel, Versionswechsel, Fehler und ausgeschaltete Bildschirme.
   Unter **Screen** Seite, Version und letzten Kontakt prüfen.

Für einen älteren Player oder Kiosk-Browser zeigt **Advanced → Manual kiosk setup**
die **Kiosk URL**. Deren Zuordnungsschlüssel ist Teil der Inhaltsversion. Eine
manuell gespeicherte Start-URL hat Vorrang vor der automatischen Zuordnung.
Die Server-Anmeldung, die Player-PIN und die CMS-Hub-Zugangsdaten haben
verschiedene Aufgaben. [Server-Kopplung und Testablauf](../server/CMS-AGENT.md)

## Temperatur und Speicher

Unter **Signage → Devices** stehen die Messwerte für den Server in **Server status**
und für jeden Player in **Screen**. Offline zeigt das CMS die zuletzt gemeldeten
Werte mit dem Zeitpunkt des letzten Kontakts. Die Meldung erfolgt unabhängig
von einer Veröffentlichung. Lokal stehen die Werte in **Server Config → Server
and diagnostics**, **Player Config → Playback** und auf Android unter
**Maintenance → Device details**.

Die Temperatur ist der höchste gültige CPU-Wert, unter Linux einschließlich
SoC. Android benötigt dafür Geräteinhaberrechte und eine Firmware mit
zugänglichen CPU-Sensoren. Bei fehlendem Messwert erscheint **Unavailable**.
Der Speicher bezieht sich auf das Dateisystem der Inhalte bzw. App-Daten.
Reservierter Platz kann die verfügbare Menge verringern. Für ältere Server
ohne Belegungswert schätzt das CMS die Belegung aus Gesamtgröße minus freiem Platz.

Der Player ergänzt die bestehende Antwort auf `/health` optional um
`temperatureC` (ganze °C) und `disk` mit `total`, `used` und `free` (Bytes).
Der NanoPi übernimmt diese Felder für verifizierte Player im isolierten Netz.
Im CMS-Bericht stehen dieselben Felder für den Server und unter dem jeweiligen
Player-Schlüssel. Der Debian-Player kann dafür die Funktionen
`temperature_c()` und `storage(datenverzeichnis)` aus
[device_metrics.py](../server/fluxo/device_metrics.py) direkt übernehmen.

## Lokales Webinterface am Player

Die APK stellt **Player Config** über HTTPS bereit. **Open Player Config**
öffnet den bestätigten Pfad über den Standortserver. Die Geräte-PIN schützt
die Player-Config und das lokale Menü. Eine Änderung der PIN beendet die
bestehende Websitzung.

**Take screenshot** zeigt nach der Anmeldung ein JPEG der sichtbaren
App-Ausgabe oder des Testbilds. Das Bild bleibt bis zum Verlassen oder
Neuladen der Seite in der Vorschau. Die Aufnahme bestätigt die
gerenderte App-Ausgabe. Das tatsächliche HDMI-Signal wird am Display geprüft.
Im CMS unter **Screen** erscheinen **Take screenshot**, **Start demo** und
**End demo** im [freigegebenen Wartungsfenster](../server/REMOTE-MAINTENANCE-SECURITY.md).
Das Ergebnis sieht der anfordernde Administrator direkt im CMS. Mit der neuen
APK und dem neuen Agenten kommen **Resume playback** und **Reload** hinzu.
**Advanced → Player settings → Send saved name to player** überträgt den
gespeicherten CMS-Namen und zeigt den zuletzt vom Player gemeldeten Namen.
Änderungen an Startadresse, Geräte-ID und PIN erfordern weiter die lokale
Player Config im Standortnetz oder über den zugelassenen Wartungstunnel.

Die Player-Kontaktmeldung überträgt die vierstellige Geräte-ID lokal per
HTTPS. Der Android-Player fragt zusätzlich die Funktionen des Servers ab
und meldet bei unterstützten Servern auch Auflösung und Bildrate. Verifizierte
Player können ihre Displaywerte, Rotation und Seitenscrollen im CMS anzeigen.
Unter **Advanced → Display and interaction** stehen die gemeldeten Werte des
jeweiligen Players. Im Wartungsfenster stehen dort die vom Gerät
angebotenen Ausgabemodi, gegebenenfalls Systemrotation und bei gemeldeter
Unterstützung das Ein- und Ausschalten des Scrollens bereit. Der Server
prüft die Fähigkeiten nochmals am Gerät. Änderungen benötigen keinen Publish.
Mit **Output mode → Custom…** Breite, Höhe und Bildrate eingeben. Das CMS übernimmt nur einen vom Player gemeldeten Modus. Die Android-App prüft den Modus beim Anwenden erneut. Eine zusätzliche HDMI-Auflösung lässt sich im R1 unter Ubuntu lokal über **Display → Resolution → Custom…** testen. Der [R1-Assistent](r1/EINRICHTUNG.md#cms-verbinden) koppelt Ubuntu über Menü C mit dem NanoPi. Die CMS-Fernwartung verwendet dieselben zeitlich begrenzten Aufträge wie Android. Die Player Config des R1 öffnet sich direkt am Gerät oder im SSH-Tunnel über Menü 6.

Ab Server 0.1.52 und Android 0.1.63 zeigen die Statusansichten zusätzlich die Betriebszeit, den verfügbaren und gesamten Arbeitsspeicher sowie erkannte USB-Geräteklassen. Die Angaben zum Player erfordern eine verifizierte Verbindung. USB-Klassen beschreiben die vom System erkannten Geräte. Auch intern angeschlossene Komponenten können erscheinen. Ein Ladekabel, ein Gerät ohne Datenverbindung und eine freie Buchse sind nicht zuverlässig unterscheidbar. Die Übersicht enthält weder Seriennummern noch Dateinamen.

Bei älteren Geräten bleibt der lokale Zugang zur Player Config erhalten. **Page navigation** bestimmt, welche verlinkten Seiten das CMS
in die Inhaltsversion übernimmt. Diese Auswahl greift beim nächsten Publizieren.

## Abnahme vor dem Einsatz

- Den eingerichteten Player über LAN finden und die Seite, Version und
  Displaywerte im CMS mit der tatsächlichen Ausgabe vergleichen.
- Den Start auf der eingesetzten Android-Firmware mit und ohne HDMI prüfen.
- Während der Wiedergabe den WAN-Zugang trennen. Die zuletzt aktivierte
  Version und ihre Medien müssen über das lokale Netz weiter erreichbar sein.
- Den Player bei getrenntem WAN neu starten. Danach im CMS einen Rollback
  auslösen und prüfen, dass der NanoPi nach Wiederherstellung der Verbindung
  die fehlenden Dateien lädt und zur gewünschten Version wechselt.
- Prüfen, dass abgelaufene Player-Sitzungen und falsch zugeordnete Zertifikate
  keine geschützte Config-Aktion ausführen können.

Nach Freigabe in Server Config kann das CMS direkt einen Screenshot aufnehmen,
das Testbild starten oder beenden und von Android gemeldete Ausgabemodi wählen.
Die gemessene Wiedergabefläche erscheint separat. Systemrotation ist auf Geräten
mit der erforderlichen Android-Berechtigung verfügbar.
[Fernwartung und Abnahmekriterien](../server/REMOTE-MAINTENANCE-SECURITY.md)

## Player mit Einmalcode verbinden

Ab Server 0.1.55 und R1 0.1.1 bzw. Android 0.1.64 im isolierten Player-LAN.
Am R1 zuerst das geprüfte Standortzertifikat importieren. Android benötigt
das Office-Profil des Standorts und eine leere manuelle Start-URL.

1. Player Config öffnen (am Gerät siebenmal tippen), PIN eingeben und
   **Get connection code** wählen.
2. In **Server Config** oder im CMS unter **Devices** den richtigen Server
   und die Geräte-ID prüfen. Den achtstelligen Code unter **Connect player**
   bestätigen. Alternativ am Server z. B. `sudo fluxo-server confirm-player 1002`
   ausführen und den Code bei der Abfrage eingeben.
3. Der Code gilt fünf Minuten, einmalig und für höchstens fünf Fehlversuche.
   Bei Fehlern die Geräte-ID und den Standort prüfen. Die Bestätigung am R1
   schaltet die Wiedergabe auf das CMS um. Bis zum nächsten Statusbericht
   kann etwa eine Minute vergehen.
4. Im CMS **Add player** wählen, Seite zuweisen und **Publish all on this server**
   wählen. Das veröffentlicht alle zugewiesenen Seiten dieses Servers.

Für Android beim Einrichten mit dem Office-Rechner `--pair-by-code` wählen. Ohne diese Option bleibt die direkte Registrierung über SSH erhalten. Die Ersteinrichtung des Office-Profils benötigt weiterhin den Wartungszugang.
