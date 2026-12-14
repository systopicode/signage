# fluxo PLAYER · Geräteverwaltung und Fernsteuerung

The CMS can deliver and activate verified content versions on a connected Fluxo Server. The Android app plays its assigned kiosk URL. Authenticated device pairing, fleet telemetry and remote commands in the sections below are a design proposal. [Set up CMS delivery](../server/CMS-AGENT.md)

## Verbindung und Identität

Die HTTPS-Kiosk-URL aus **Signage → Devices → Player → Kiosk** funktioniert im normalen Browser und als Start-URL der optionalen Android-App. Der Key steht in `structure.json` des Exports und ordnet die Ausspielung zu. Die vierstellige Player-ID dient der Geräteverwaltung und der Kontaktmeldung der App. Die authentifizierte Gerätekopplung verwendet später eigene Zugangsdaten.

```text
Fluxo CMS ── WireGuard ── fluxo SERVER ── lokales HTTPS / WSS ── fluxo PLAYER
 Auftrag/Status           lokale Vermittlung                    Ausführung/Ergebnis
```

Die sichtbare Player-ID stammt aus dem gemeinsamen Fluxo-Geräteverzeichnis. Beim Einrichten ordnet das CMS sie einem Standort und einer Rolle zu. Ein kurzlebiger Einmalcode autorisiert die Paarung. Danach verwendet der Player eigene widerrufbare Zugangsdaten am NanoPi. Der fluxo SERVER bleibt der lokale Ansprechpartner für den Player. Das CMS braucht keine direkte Verbindung ins Player-LAN.

Bei der ersten Kopplung liefert die Start-URL die Serveradresse als Vorgabe. Bei `https://fluxo-5873.local/kiosk1/` ist `https://fluxo-5873.local` der Server und `/kiosk1/` der Inhaltspfad. Der Name kann ebenso der konfigurierte Standortalias sein. Die App prüft am Server eine definierte Fluxo-Kennung über HTTPS, bevor sie Kopplungsdaten sendet. Nach erfolgreicher Zuordnung speichert sie den bestätigten Server getrennt von der Start-URL. Ein Wechsel der Seite oder einer Weiterleitung verschiebt Statusmeldungen und Zugangsdaten erst nach einer kontrollierten neuen Kopplung zu einem anderen Server.

Für die Vorbereitung im Büro die signierte APK per USB-Stick oder über einen lokalen HTTPS-Download installieren. Der Einmalcode und das bestätigte Server-Zertifikat reichen beim ersten App-Start für die Kopplung. Label und Ausspielung sollen danach aus dem CMS übernommen werden, auch wenn am Einsatzort kein Display anzeigt. Zur Abnahme den Orbsmart nach dem Einrichten ohne HDMI starten und prüfen, ob er über LAN erreichbar ist und ein geändertes Profil übernimmt. Dabei auch den automatischen App-Start auf der konkreten Firmware prüfen.

## Lokales Webinterface am Player

Die APK liefert die Konfigurationsoberfläche unter `/config/` über HTTPS direkt auf der Android-Box aus. Beim ersten Start zeigt der Player auf HDMI das Testbild, während das Webinterface im Player-LAN erreichbar ist. Der [Büroassistent](README.md#orbsmart-im-büro-einrichten) installiert die APK per ADB und hinterlegt die reservierte IPv4-Adresse und den Zertifikatsfingerabdruck am fluxo SERVER. In der Server-Config erscheint das verifizierte Gerät als neuer Player. Die endgültige vierstellige Player-ID wird im Webinterface vergeben.

Unter `/config/` zeigt der fluxo SERVER nach der Server-Anmeldung registrierte Player an. **Open Player Config** öffnet die Anmeldung für den ausgewählten Player über die verifizierte Verbindung zur Android-Box. Für den ersten Start meldet sich der Techniker mit dem Zugangscode des Büroassistenten an. Nach dem Einrichten verwenden das Webinterface und das lokale Menü dieselbe Geräte-PIN. Eine PIN-Änderung beendet die bisherige Websitzung. Techniker ändern die Geräte-ID im Webinterface, und die Box übernimmt die ID in den Android-Namen. Das lokale Menü zeigt die ID an. Nach erfolgreicher Übernahme startet die Ausspielung auf HDMI. Der fluxo SERVER bleibt der Einstieg für Techniker im Player-LAN.

Für den ersten Test am S89L die [Hardware-Checkliste](README.md#erster-test-am-orbsmart-s89l) verwenden. Zusätzlich prüfen, dass abgelaufene Websitzungen und falsch zugeordnete Geräteadressen keinen Zugang gewähren.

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

Bei einem schwarzen Display helfen letzter Kontakt, Android-Ausgabemodus und ein Screenshot der Ausspielung bei der Diagnose. Ein Screenshot bestätigt das gerenderte App-Bild. Ob das Panel tatsächlich ein HDMI-Signal anzeigt, wird am Display geprüft. Die physische HDMI-Auflösung lässt sich aus einer Android-App nur anfragen. Ob die Firmware sie übernimmt, hängt vom Gerät ab. Einen fernbedienten Wechsel erst nach einem Test auf der konkreten Orbsmart-Firmware anbieten. Bei einem Wechsel auf Zeit bleibt die vorherige Einstellung bis zur Bestätigung als Rückfall erhalten. [Android-API für die Wahl des Ausgabemodus](https://developer.android.com/reference/android/view/WindowManager.LayoutParams#preferredDisplayModeId)

Die lokale Statusseite zeigt Diagnosewerte an. Schreibende Geräteaktionen gehören hinter die authentifizierte Player-Kopplung. Für die Systemausgabe wird zuerst am konkreten Orbsmart geprüft, ob ein Hersteller- oder verwalteter Systemzugang den HDMI-Modus lesen, umstellen und auch ohne Bild wiederherstellen kann. Die Abnahme erfordert einen Neustart ohne sichtbares Bild, den Wechsel auf 1080p und eine Rückkehr zum vorherigen Modus bei ausbleibender Bestätigung.

Das Lebenszeichen ist eine authentifizierte HTTPS-Meldung an die bestätigte Serveradresse. Als lokale Echtzeitverbindung nutzt die App `wss://<server>/connection/websocket`. Der fluxo SERVER führt den letzten gemeldeten Zustand und vermittelt ihn über WireGuard an das CMS. Dazu braucht der Player weder eine öffentliche CMS-Adresse noch einen eigenen WireGuard-Peer.

Seit 0.1.24 meldet der Player für die lokale Server-Statusseite im direkt
angeschlossenen LAN seine vierstellige Geräte-ID. Im Vordergrund prüft die App
den Server beim Start und danach alle 30 Sekunden. Sie sendet die ID per HTTPS
an den Host der gespeicherten Start-URL, wenn dessen Zertifikat gültig ist und
er die Kontaktfunktion ausdrücklich ankündigt. Auf der Statusseite zeigt der
Server die zuletzt gemeldeten IDs für zwei Minuten an. Diese lokale Anzeige
dient der Kontaktprüfung. Die authentifizierte CMS-Anbindung ist davon unabhängig.

Ab 0.1.26 ergänzt die App in derselben Meldung die von Android gemeldete
Auflösung und Bildrate, wenn der Server diese Erweiterung ankündigt. Auf
einem älteren Server bleibt die bisherige Kontaktanzeige verfügbar.

## Feste Aktionen

| Aktion | Ergebnis für das CMS |
|---|---|
| Einstellungen lesen | Geräte-ID, Label und Start-URL. Die Geräte-PIN und ihr Prüfwert fehlen in der Antwort. |
| Label ändern | Anzeigename gespeichert. Die vierstellige ID bleibt die Gerätekennung. |
| Start-URL ändern | Adresse übernommen oder konkreter Ladefehler. Bei einem Fehler bleibt die vorherige Adresse gespeichert. |
| Geräte-PIN ändern | Neuer Prüfwert gespeichert. Die Übermittlung der PIN erfordert eine gesonderte Berechtigung und darf weder im Auftragsprotokoll noch in der Rückmeldung im Klartext erscheinen. |
| Seite neu laden | Der Player nimmt den Reload an und meldet das Ergebnis der Ausspielung im Standortstatus. |
| Ausspielung neu starten | Der Player nimmt den Auftrag zum Neuaufbau der WebView an und meldet anschließend den Ausspielzustand. |
| Gerät neu starten | Für einen späteren privilegierten Befehl vorgesehen. Die Wiederanmeldung bestätigt das Ergebnis. |
| Screenshot anfordern | Einzelbild der Ausspielung oder Fehlermeldung. PIN-Abfrage und Konfiguration sind von der Aufnahme ausgeschlossen. |

Die App meldet unterstützte Aktionen. Das CMS zeigt sie entsprechend der Benutzerrolle an. Jeder Auftrag ist an Installation, Player-ID, eine eindeutige Auftrags-ID, eine feste Aktion und eine Gültigkeit gebunden. Der Player quittiert die Annahme und meldet anschließend das Ergebnis. Doppelte und abgelaufene Aufträge führen zu keiner zweiten Ausführung. Ein Neustart wird erst mit der Wiederanmeldung als bestätigt angezeigt. Screenshots erhalten eine eigene CMS-Berechtigung, eine kurze Aufbewahrung und einen Audit-Eintrag.

**Screenshot in der Player-Config.** Nach der Anmeldung mit der Geräte-PIN
liefert **Take screenshot** ein Einzelbild der aktuellen App-Ausgabe als
JPEG (längste Seite 1600 px). Die Vorschau wird beim Neuladen oder Verlassen
der Seite entfernt. App, Standortserver und CMS speichern das Bild nicht.
Die Aufnahme setzt eine sichtbare Ausspielung oder ein sichtbares Testbild
voraus. Der Android-Framebuffer kann die tatsächliche HDMI-Ausgabe am
angeschlossenen Monitor nicht bestätigen.

**Einstieg über das CMS.** Ist die Start-URL des Android-Players die
Kiosk-URL eines Players der aktiven CMS-Ausgabe und ist seine Geräte-ID am
Standortserver eindeutig registriert, zeigt **Devices → Player → Screen**
den Link **Take screenshot on Player**. Der Standortagent meldet dafür nur
die verifizierte Gerätezuordnung. Der Link öffnet die geschützte Vorschau
auf dem Standortserver. Der Browser braucht Zugang zum Player-LAN oder zum
freigegebenen Wartungszugang. Die Anmeldung und das Bild bleiben in der
Player-Config.

Für einen späteren Auftrag mit Ergebnis im CMS ist die gemeinsame
App-Aktion `PlayerCommand.Screenshot` die Aufnahmegrenze. Sie gibt ein
begrenztes JPEG oder eine Fehlermeldung zurück. Der CMS-Hub speichert für
den aktuellen Link ausschließlich die Standort- und Gerätezuordnung.

Centrifugo signalisiert neue Aufträge. Der Player holt sie authentifiziert beim fluxo SERVER ab und kann nach einer Unterbrechung noch gültige Aufträge nachholen. Die Kanäle für Gerätesteuerung und Status sind getrennt von den Webkanälen für die Interaktion zwischen Wand und Touch. Für Inhaltsupdates bleibt die bestätigte Release-Version die maßgebliche Anzeige.

## Abnahme vor dem Einsatz

Im isolierten Test mit signierter Android-App 0.1.25, Server-Agent, Caddy und Centrifugo blieb die bisherige Seite während der Auslieferung weiter sichtbar. Erst die Aktivierung wechselte die Seite im Kiosk. Der Agent meldete die neue Zuordnung zurück. Ein Ausfall des Test-Hubs ließ die Ausspielung weiterlaufen. Beim Rollback erschien die vorige Seite erneut. Der Test-Hub hat die CMS-Freigaben mit Testdaten nachgebildet.

Für die Abnahme am Standort zuerst die Kiosk-URL im Browser am
Player-LAN prüfen. Nach dem Aktivieren die URL erneut laden und bei
getrenntem WAN auch die lokalen Medien prüfen. Die App soll mit
derselben URL dieselbe zugewiesene Seite zeigen. Gerätestatus und
Kioskfunktionen werden separat in der App geprüft.

The appliance agent reports staged and active content versions to the CMS.
Authenticated Android device telemetry is still separate from the local
Player status. [CMS delivery and handover checks](../server/CMS-AGENT.md)

Ein Player testweise koppeln und entziehen. Status nach App-Neustart, nach Verbindungsabbruch und bei fehlendem VPN prüfen. Jede unterstützte Aktion aus dem CMS auslösen. Zusätzlich einen falschen Zielplayer, einen abgelaufenen Auftrag, eine wiederholte Nachricht und eine Benutzerrolle ohne Aktionsrecht prüfen. Bei Screenshot und Geräteneustart die tatsächlich eingesetzte Firmware verwenden.

[Android-Plan](../.cursor/plans/fluxo-player.plan.md#5-steuerung-über-das-cms)
