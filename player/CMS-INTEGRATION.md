# fluxo PLAYER · CMS-Anbindung und Wartung

[Werksfreigabe und Gerätetausch](../EINRICHTUNG.md) · Neue isolierte Standorte nutzen die signierte Zuordnung. Ein Ersatzgerät erhält eine eigene ID und eine separate CMS-Zuweisung. Der Einmalcode gilt nur für Bestandsstandorte ohne Werksfreigabe.


Vor der ersten Wartung [Projektfreigaben einrichten](../EINRICHTUNG.md#projektfreigaben-für-wartung-und-veröffentlichung). Den öffentlichen Projektschlüssel am SERVER und Ubuntu-PLAYER hinterlegen und in die Android-Standort-APK einbinden. Die universelle APK enthält keinen Projektschlüssel. Die Geräte-PIN allein erlaubt keine Administration.

Der SERVER verbindet sich ausgehend über geprüftes HTTPS mit dem CMS-Hub. Der
PLAYER arbeitet im Standortnetz mit dem SERVER und spielt dessen aktive
Inhaltsversion ab.

## Statusanzeigen

Ab DEB 0.1.10 und APK 0.1.71 bringen beide PLAYER das fluxo-Design für
Wartezustände und Geräteerkennung auch für ältere fluxo-Seiten mit.
Beim nächsten regulären Veröffentlichen liefert das CMS die aktualisierte
Vorlage auch für Browser ohne PLAYER-App. **Screen off** bleibt schwarz.

## Betriebsarten und Schutz

**SERVER mit PLAYER** ist die Standardinstallation. Das isolierte Standortnetz,
die Zugriffsregeln am Gateway und der eingerichtete Wartungszugang über VPN
gehören zum SERVER. Die Geräteerkennung allein erteilt keine Berechtigung.
[PLAYER über den Bildschirm koppeln](r1/EINRICHTUNG.md#player-mit-einmalcode-verbinden).

**Einzelner PLAYER** kann eine externe HTTPS-Startseite anzeigen.
Ohne SERVER entfallen dessen Netztrennung, Gateway-Regeln und VPN.
Die Geräte-PIN und die Signaturprüfung bleiben erforderlich. Die lokale
Verwaltung darf nicht ins Internet weitergeleitet werden. Eine externe
Startseite stellt noch keine Verbindung zur Geräteverwaltung im CMS her.

Für die CMS-Wiedergabe erhält jeder Standalone-PLAYER einen eigenen,
widerrufbaren HTTPS-Link. Die Einrichtung ist in EINRICHTUNG.md beschrieben.
Der Browser meldet Kontakt und geladene Version. Der Link erlaubt keine
Geräteverwaltung. Der Wechsel vom verwalteten Betrieb bleibt lokal und
erfolgt nie automatisch bei einer Verbindungsstörung.

## Verbindung und Identität

1. Im CMS unter **Signage → Devices** bei der Ersteinrichtung einen SERVER im lokalen Hub anlegen.
   Bei erneuter Kopplung den bisherigen Eintrag beibehalten, damit die
   Versionshistorie erhalten bleibt. Nach **Disconnect from CMS** die Ansicht
   neu laden und denselben SERVER öffnen.
   **Get connection link → Copy connection link** wählen und den kompletten
   Einmallink in **SERVER Config → Connect to CMS** einfügen. Der Link gilt
   zehn Minuten und kann einmal verwendet werden. Danach speichert der SERVER
   die Zugangsdaten des Hubs für Inhaltsabruf und Statusmeldungen.
2. Die signierte APK mit dem [Büroassistenten](README.md#android-im-büro-einrichten)
   mit dem Standortprofil installieren. Für Linux das signierte DEB verwenden.
   Geräte-ID und PIN im PLAYER-Setup festlegen. Die manuelle Start-URL leer lassen.
3. Bei neuen isolierten Standorten in der Werkstatt die Zuordnung von SERVER,
   Standort-CA, PLAYER-ID und Zertifikatsfingerabdruck signieren. Der SERVER
   erkennt den angeschlossenen PLAYER automatisch. Die erneute CMS-Kopplung
   erfordert keine neue Werksfreigabe.
4. Im CMS unter **Discovered PLAYERS → Add PLAYER** den gemeldeten PLAYER
   hinzufügen. Eine Seite wählen und mit **Publish all on this SERVER** ausspielen.
   Der PLAYER-Dialog ändert die Zuweisung eines PLAYERS. Der Build umfasst alle
   zugewiesenen Seiten dieses SERVERS, deren Unterseiten und gemäß Navigation
   verlinkte Inhalte. Die Übertragung verwendet vorhandene Dateien wieder.
   **Last edited** zeigt das Bearbeitungsdatum des zugewiesenen Seiteneintrags
   in der Standardsprache. Medien und Unterseiten haben eigene Änderungszeiten.
   **Observed since** beginnt mit der ersten zusammenhängenden CMS-Meldung.
   Nach einer längeren Meldelücke beginnt eine neue Beobachtung. Beim PLAYER
   gilt das auch für Seitenwechsel, Versionswechsel, Fehler und ausgeschaltete Bildschirme.
   Unter **Screen** Seite, Version und letzten Kontakt prüfen.

Für einen älteren PLAYER oder Kiosk-Browser zeigt **Manual kiosk setup**
die **Kiosk URL**. Deren Zuordnungsschlüssel ist Teil der Inhaltsversion. Eine
manuell gespeicherte Start-URL hat Vorrang vor der automatischen Zuordnung.
Die SERVER-Anmeldung, die PLAYER-PIN und die CMS-Hub-Zugangsdaten haben
verschiedene Aufgaben. [SERVER-Kopplung und Testablauf](../server/CMS-AGENT.md)

## Temperatur und Speicher

Unter **Signage → Devices** stehen die Messwerte für den SERVER in **SERVER status**
und für jeden PLAYER in **Screen**. Die Spalte **Device health** in der PLAYER-Liste
zeigt CPU-Temperatur sowie den freien Anteil von RAM und Speicher. Auf schmalen
Bildschirmen die Zeile aufklappen. Gelb gilt ab 70 °C oder höchstens 15 % frei,
Rot ab 80 °C oder höchstens 5 % frei. Die übrigen gültigen Werte sind grün.
Bei Offline-Geräten kennzeichnen Uhr und **Last reported** den letzten Stand.
Die Farben beziehen sich dann auf diesen Zeitpunkt und lösen keine neuen
Warnungen aus. Der nächste Bericht ersetzt die alten Werte. Die Meldung erfolgt unabhängig
von einer Veröffentlichung. Lokal stehen die Werte in **SERVER Config → SERVER
and diagnostics**, **PLAYER Config → Playback** und auf Android unter
**Maintenance → Device details**.

Die Temperatur ist der höchste gültige CPU-Wert, unter Linux einschließlich
SoC. Android benötigt dafür Geräteinhaberrechte und eine Firmware mit
zugänglichen CPU-Sensoren. Bei fehlendem Messwert erscheint **Unavailable**.
Der Speicher bezieht sich auf das Dateisystem der Inhalte bzw. App-Daten.
Reservierter Platz kann die verfügbare Menge verringern. Für ältere SERVER
ohne Belegungswert schätzt das CMS die Belegung aus Gesamtgröße minus freiem Platz.

Der PLAYER ergänzt die bestehende Antwort auf `/health` optional um
`temperatureC` (ganze °C) und `disk` mit `total`, `used` und `free` (Bytes).
Der SERVER übernimmt diese Felder für verifizierte PLAYER im isolierten Netz.
Im CMS-Bericht stehen dieselben Felder für den SERVER und unter dem jeweiligen
PLAYER-Schlüssel. Der Debian-PLAYER kann dafür die Funktionen
`temperature_c()` und `storage(datenverzeichnis)` aus
[device_metrics.py](../server/fluxo/device_metrics.py) direkt übernehmen.

## Lokales Webinterface am PLAYER

Die APK stellt **PLAYER Config** über HTTPS bereit. **Open PLAYER Config**
öffnet den bestätigten Pfad über den Standortserver. Die Geräte-PIN schützt
die PLAYER-Config und das lokale Menü. Eine Änderung der PIN beendet die
bestehende Websitzung.

**Take screenshot** zeigt nach der Anmeldung ein JPEG der sichtbaren
App-Ausgabe oder des Testbilds. Das Bild bleibt bis zum Verlassen oder
Neuladen der Seite in der Vorschau. Die Aufnahme bestätigt die
gerenderte App-Ausgabe. Das tatsächliche HDMI-Signal wird am Display geprüft.
Ab SERVER 0.1.71 wird die Fernsteuerung bei der Kopplung über SERVER Config eingerichtet. Bestehende Verbindungen einmalig in **SERVER Config → CMS maintenance → Enable remote control** freigeben. Im CMS **Check access** wählen. Die [Anleitung zur Fernsteuerung](../EINRICHTUNG.md#player-fernsteuern) gilt für Android und Ubuntu mit SERVER.

Am freigegebenen Browser können berechtigte Personen die Wiedergabe als Screenshot abrufen, die Demo starten oder beenden, Scrollen umschalten und die Anzeige bei gleichbleibendem Ausgabemodus drehen. Im strengen Modus und bei externer Freigabe bleibt der Passkey erforderlich. Für weitere Funktionen **Extended maintenance** am SERVER für den jeweiligen PLAYER öffnen und den Auftrag per Passkey bestätigen.

Das Ergebnis sieht der anfordernde Administrator direkt im CMS. Die gemeldete Adresse steht unter **Screen**. Mit der neuen
APK und dem neuen Agenten kommen **Resume playback** und **Reload** hinzu.
**PLAYER settings → Send saved name to PLAYER** überträgt den
gespeicherten CMS-Namen und zeigt den zuletzt vom PLAYER gemeldeten Namen.
Änderungen an Startadresse, Geräte-ID und PIN erfordern weiter die lokale
PLAYER Config im Standortnetz oder über den zugelassenen Wartungstunnel.

Die PLAYER-Kontaktmeldung überträgt die vierstellige Geräte-ID lokal per
HTTPS. Der Android-PLAYER fragt zusätzlich die Funktionen des SERVERS ab
und meldet bei unterstützten SERVER auch Auflösung und Bildrate. Verifizierte
PLAYER können ihre Displaywerte, Rotation und Seitenscrollen im CMS anzeigen.
Unter **Display and interaction** stehen die gemeldeten Werte des
jeweiligen PLAYERS. Im Wartungsfenster stehen dort die vom Gerät
angebotenen Ausgabemodi, gegebenenfalls Systemrotation und bei gemeldeter
Unterstützung das Ein- und Ausschalten des Scrollens bereit. Der SERVER
prüft die Fähigkeiten nochmals am Gerät. Änderungen benötigen keinen Publish.
Mit **Output mode → Custom…** Breite, Höhe und Bildrate eingeben. Das CMS übernimmt nur einen vom PLAYER gemeldeten Modus. Die Android-App prüft den Modus beim Anwenden erneut. Eine zusätzliche HDMI-Auflösung lässt sich im PLAYER unter Ubuntu lokal über **Display → Resolution → Custom…** testen. Der [PLAYER-Assistent](r1/EINRICHTUNG.md#cms-verbinden) koppelt Ubuntu über Menü C mit dem SERVER. Die CMS-Fernwartung verwendet dieselben zeitlich begrenzten Aufträge wie Android. Die PLAYER Config des PLAYER öffnet sich direkt am Gerät oder im SSH-Tunnel über Menü 6.

Ab SERVER 0.1.52 und Android 0.1.63 zeigen die Statusansichten zusätzlich die Betriebszeit, den verfügbaren und gesamten Arbeitsspeicher sowie erkannte USB-Geräteklassen. Die Angaben zum PLAYER erfordern eine verifizierte Verbindung. USB-Klassen beschreiben die vom System erkannten Geräte. Auch intern angeschlossene Komponenten können erscheinen. Ein Ladekabel, ein Gerät ohne Datenverbindung und eine freie Buchse sind nicht zuverlässig unterscheidbar. Die Übersicht enthält weder Seriennummern noch Dateinamen.

Bei älteren Geräten bleibt der lokale Zugang zur PLAYER Config erhalten. **Page navigation** bestimmt, welche verlinkten Seiten das CMS
in die Inhaltsversion übernimmt. Diese Auswahl greift beim nächsten Publizieren.

## Abnahme vor dem Einsatz

- Den eingerichteten PLAYER über LAN finden und die Seite, Version und
  Displaywerte im CMS mit der tatsächlichen Ausgabe vergleichen.
- Den Start auf der eingesetzten Android-Firmware mit und ohne HDMI prüfen.
- Während der Wiedergabe den WAN-Zugang trennen. Die zuletzt aktivierte
  Version und ihre Medien müssen über das lokale Netz weiter erreichbar sein.
- Den PLAYER bei getrenntem WAN neu starten. Danach im CMS einen Rollback
  auslösen und prüfen, dass der SERVER nach Wiederherstellung der Verbindung
  die fehlenden Dateien lädt und zur gewünschten Version wechselt.
- Prüfen, dass abgelaufene PLAYER-Sitzungen und falsch zugeordnete Zertifikate
  keine geschützte Config-Aktion ausführen können.

Nach Freigabe in SERVER Config kann das CMS direkt einen Screenshot aufnehmen,
das Testbild starten oder beenden und von Android gemeldete Ausgabemodi wählen.
Die gemessene Wiedergabefläche erscheint separat. Systemrotation ist auf Geräten
mit der erforderlichen Android-Berechtigung verfügbar.
[Fernwartung und Abnahmekriterien](../server/REMOTE-MAINTENANCE-SECURITY.md)

## PLAYER mit Einmalcode verbinden

Ablauf mit SERVER 0.1.61 und PLAYER 0.1.8 bzw. Android 0.1.69 im isolierten PLAYER-LAN.
Am PLAYER zuerst das geprüfte Standortzertifikat importieren. Android benötigt
das Office-Profil des Standorts und eine leere manuelle Start-URL.

1. In SERVER Config oder CMS → Devices neben der geprüften ID **Connect** wählen. Alternativ PLAYER Config öffnen (am Gerät siebenmal tippen), PIN eingeben und
   **Show code on PLAYER** wählen.
2. In **SERVER Config** oder im CMS unter **Devices** den richtigen SERVER
   und die Geräte-ID prüfen. Den achtstelligen Code unter **Connect PLAYER**
   bestätigen. Alternativ am SERVER z. B. `sudo fluxo-server confirm-player 1002`
   ausführen und den Code bei der Abfrage eingeben.
3. Der Code gilt zwei Minuten, einmalig und für höchstens fünf Fehlversuche.
   Bei Fehlern die Geräte-ID und den Standort prüfen. Der PLAYER verbindet sich automatisch und schließt die Codeanzeige nach der Rückmeldung.
   Im CMS hat der SERVER 40 Sekunden zum Abholen der Anfrage. SERVER Config wartet nach der Codeannahme bis zu 60 Sekunden auf die Rückmeldung des PLAYER. Bleibt sie aus, Netzwerk und Gerätestatus prüfen.
4. Im CMS **Add PLAYER** wählen, Seite zuweisen und **Publish all on this SERVER**
   wählen. Das veröffentlicht alle zugewiesenen Seiten dieses SERVERS.

Auf Altstandorten ohne Werksfreigabe verwendet Android den Einmalcode. Für die direkte Registrierung über SSH explizit `--register-via-ssh` wählen. Die Ersteinrichtung des Office-Profils benötigt weiterhin den Wartungszugang.
