# Fluxo Player · Geräteverwaltung und Fernsteuerung

Schnittstellenentwurf für die Anbindung an **Screens → Player**. Der heutige Android-Build zeigt das Geräteprofil lokal an. Die Kopplung, der Transport der Statusmeldungen und die CMS-Oberfläche sind noch umzusetzen.

## Verbindung und Identität

```text
Fluxo CMS ── WireGuard ── Fluxo Server ── lokales HTTPS / WSS ── Fluxo Player
 Auftrag/Status           lokale Vermittlung                    Ausführung/Ergebnis
```

Die sichtbare Player-ID stammt aus dem gemeinsamen Fluxo-Geräteverzeichnis. Beim Einrichten ordnet das CMS sie einem Standort und einer Rolle zu. Ein kurzlebiger Einmalcode autorisiert die Paarung. Danach verwendet der Player eigene widerrufbare Zugangsdaten am NanoPi. Der Fluxo Server bleibt der lokale Ansprechpartner für den Player. Das CMS braucht keine direkte Verbindung ins Player-LAN.

Bei der ersten Kopplung liefert die Start-URL die Serveradresse als Vorgabe. Bei `https://fluxo-5873/kiosk1/` ist `https://fluxo-5873` der Server und `/kiosk1/` der Inhaltspfad. Der Name kann ebenso der konfigurierte Standortalias sein. Die App prüft am Server eine definierte Fluxo-Kennung über HTTPS, bevor sie Kopplungsdaten sendet. Nach erfolgreicher Zuordnung speichert sie den bestätigten Server getrennt von der Start-URL. Ein Wechsel der Seite oder einer Weiterleitung verschiebt Statusmeldungen und Zugangsdaten erst nach einer kontrollierten neuen Kopplung zu einem anderen Server.

## Geräteprofil und Zustand

| Daten im CMS | Bedeutung |
|---|---|
| Player-ID, Gerätelabel, Standort, Rolle | Fest vergebene ID und frei änderbarer Anzeigename aus der Einrichtung |
| Hersteller, Modell, Fernseher-Modus | Erkennbare Hardware und Android-Gerätekategorie |
| Android-Version, API-Level, Sicherheitsstand | Tatsächlicher Software- und Patchstand |
| App-Version, WebView-Paket und WebView-Version | Installierte Laufzeit und Browser-Engine |
| Ausgabeauflösung und Bildrate | Gemeldeter Android-Ausgabemodus. Die reale Renderauflösung wird für die 4K-Abnahme zusätzlich geprüft. |
| Ausspielzustand, Inhaltsversion, letzter Kontakt, Fehlerkategorie | Letzter beobachteter Zustand mit Zeitstempel des Servers |
| Freier Platz, Kioskstatus, Standby-Schutz, verfügbare Aktionen | Standortbetrieb und Kompatibilität der Gerätefunktionen. Der Player meldet, ob Android das Wachhalten nur am sichtbaren Fenster oder auch geräteweit am Strom aktiviert. |

Das Gerät sendet Status bei der Kopplung, nach Wiederverbindung, bei relevanten Änderungen und als sparsames Lebenszeichen. Nach länger ausbleibendem Kontakt zeigt das CMS die zuletzt bestätigten Werte und deren Alter. Zugangsdaten, PINs, Geräte-Seriennummern, persönliche Konten und MAC-Adressen werden nicht übertragen.

Das Lebenszeichen ist eine authentifizierte HTTPS-Meldung an die bestätigte Serveradresse. Als lokale Echtzeitverbindung nutzt die App `wss://<server>/connection/websocket`. Der Fluxo Server führt den letzten gemeldeten Zustand und vermittelt ihn über WireGuard an das CMS. Dazu braucht der Player weder eine öffentliche CMS-Adresse noch einen eigenen WireGuard-Peer.

## Feste Aktionen

| Aktion | Ergebnis für das CMS |
|---|---|
| Start-URL ändern | Adresse übernommen oder konkreter Ladefehler. Bei einem Fehler bleibt die vorherige Adresse gespeichert. |
| Seite neu laden | Aktuelle Seite neu geladen oder Ladefehler. |
| Ausspielung neu starten | WebView neu aufgebaut und Startseite geladen. |
| Gerät neu starten | Android-Neustart angefordert und spätere Wiederanmeldung bestätigt, sofern das Gerät ihn unterstützt. |
| Screenshot anfordern | Einzelbild der Ausspielung oder Fehlermeldung. PIN-Abfrage und Konfiguration sind von der Aufnahme ausgeschlossen. |

Die App meldet unterstützte Aktionen. Das CMS zeigt sie entsprechend der Benutzerrolle an. Jeder Auftrag ist an Installation, Player-ID, eine eindeutige Auftrags-ID, eine feste Aktion und eine Gültigkeit gebunden. Der Player quittiert die Annahme und meldet anschließend das Ergebnis. Doppelte und abgelaufene Aufträge führen zu keiner zweiten Ausführung. Ein Neustart wird erst mit der Wiederanmeldung als bestätigt angezeigt. Screenshots erhalten eine eigene CMS-Berechtigung, eine kurze Aufbewahrung und einen Audit-Eintrag.

Centrifugo signalisiert neue Aufträge. Der Player holt sie authentifiziert beim Fluxo Server ab und kann nach einer Unterbrechung noch gültige Aufträge nachholen. Die Kanäle für Gerätesteuerung und Status sind getrennt von den Webkanälen für die Interaktion zwischen Wand und Touch. Für Inhaltsupdates bleibt die bestätigte Release-Version die maßgebliche Anzeige.

## Abnahme vor dem Einsatz

Ein Player testweise koppeln und entziehen. Status nach App-Neustart, nach Verbindungsabbruch und bei fehlendem VPN prüfen. Jede unterstützte Aktion aus dem CMS auslösen. Zusätzlich einen falschen Zielplayer, einen abgelaufenen Auftrag, eine wiederholte Nachricht und eine Benutzerrolle ohne Aktionsrecht prüfen. Bei Screenshot und Geräteneustart die tatsächlich eingesetzte Firmware verwenden.

[Android-Plan](../.cursor/plans/fluxo-player.plan.md#5-steuerung-über-das-cms)
