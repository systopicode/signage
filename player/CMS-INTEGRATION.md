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
2. Die signierte APK mit dem [Büroassistenten](README.md#orbsmart-im-büro-einrichten)
   auf dem Android-Player installieren. Der Assistent hinterlegt beim NanoPi
   die Adresse und den SHA-256-Fingerabdruck des Player-Zertifikats.
3. In **Server Config** den vorbereiteten Player öffnen, die vierstellige
   Geräte-ID und die Player-PIN setzen. Für CMS-gesteuerte Wiedergabe die manuelle
   Start-URL leer lassen.
4. Im CMS unter **Discovered players → Add player** den gemeldeten Player
   hinzufügen. Eine Seite wählen und mit **Publish to players** ausspielen.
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
**Screen → Screenshot** und **Screen → Test pattern** im CMS öffnen die
entsprechenden Bereiche der geschützten Player-Config in einem eigenen Tab.
Für den Browser ist Zugang zum Player-LAN oder ein zugelassener Wartungstunnel
erforderlich.

Die Player-Kontaktmeldung überträgt die vierstellige Geräte-ID lokal per
HTTPS. Der Android-Player fragt zusätzlich die Funktionen des Servers ab
und meldet bei unterstützten Servern auch Auflösung und Bildrate. Verifizierte
Player können ihre Displaywerte, Rotation und Seitenscrollen im CMS anzeigen.
Unter **Advanced → Display and interaction** stehen die gemeldeten Werte des
jeweiligen Players. **Change display output** und **Change page scrolling**
führen zur passenden Einstellung in Player Config. Änderungen gelten direkt
auf dem Player. **Page navigation** bestimmt, welche verlinkten Seiten das CMS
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
