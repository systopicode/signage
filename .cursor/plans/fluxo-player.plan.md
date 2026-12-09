# Fluxo Player · Android-App

Stand 2026-12-09 · Konzept zur Abstimmung

Eine signierte APK spielt Fluxo-Inhalte auf Android-Boxen, Telefonen und Tablets ab. Die App übernimmt Wiedergabe, Einrichtung und Gerätesteuerung. Die HTML-Ansichten für Wand und Touch bleiben Teil des Signage-Exports. Die Geräteverwaltung liegt im CMS unter **Screens → Player**.

## 1. Anschluss an den aktuellen Stand

Der Fluxo Server liefert fertige Exporte lokal per Caddy aus und wechselt erst nach vollständigem Kopieren auf die neue Version. Der Installer richtet internes HTTPS, DNS für `fluxo-####` und einen optionalen Standortalias sowie den Centrifugo-WebSocket ein. Im isolierten Netz erhalten die Geräte DHCP und DNS vom Fluxo Server. Der Android-Player muss in diesem Netz auch ohne Standardroute und ohne Internet zuverlässig arbeiten.

Die App braucht zusätzlich eine Schnittstelle für die Player-Kopplung, eine maschinenlesbare aktive Inhaltsversion und einen authentifizierten Rückkanal für Status und Aktionsresultate. Caddy veröffentlicht bisher die atomar umgeschalteten Inhalte und die Server-Geräteseite. Centrifugo-Installation und WSS-Pfad sind im Code vorhanden. Das Player-Onboarding, der CMS-Befehlsweg und die automatische Übernahme signierter CMS-Pakete sind noch umzusetzen.

[Server-Installation und USB-Export](../../server/README.md) · [Serverbetrieb](../../server/BETRIEB.md) · [Signage-Gesamtkonzept](signage.plan.md) · [Server-Konzept](fluxo-server.plan.md)

## 2. Wiedergabe und Einrichtung

- **Gekoppelter Player.** Der Betreiber übernimmt die vierstellige ID vom Geräteetikett und verbindet den Player mit seiner Installation. Die Serveradresse ist `https://fluxo-5873/` oder der eigenständige Alias `https://led-wand-foyer/`. Für fest installierte Geräte ist der Standortalias die bevorzugte Adresse. Die Start-URL ergänzt den Ansichtspfad, zum Beispiel `/wall/` oder `/touch/`.
- **Eigenständiger Player.** Der Betreiber gibt eine zugelassene HTTPS-Startseite ein. Vollbild, lokales Menü und Wiederanlauf der App stehen auch in diesem Betrieb zur Verfügung. CMS-Aktionen erscheinen nach der Kopplung mit einem Fluxo Server.
- **Wiedergabe.** Eine Android-App in Kotlin öffnet die Inhalte in der hardwarebeschleunigten Chromium-basierten Android System WebView. Sie hält den Bildschirm während der Wiedergabe wach, unterstützt HTML-Video ohne Benutzergeste und bietet eine definierte Ausrichtung. Touch und Fernbedienung müssen das Menü erreichen können. Bei Renderer-Absturz baut die App die WebView neu auf. Bei einem Ladefehler versucht sie die Verbindung mit wachsendem Abstand erneut und nutzt, soweit vorhanden, den letzten vollständigen lokalen Stand.
- **Lokales Menü.** Es zeigt Player-ID, Start-URL, Serververbindung, aktive Inhaltsversion und App-Version. Aktionen sind Start-URL ändern, Seite neu laden, Player beenden und abhängig vom Gerät App oder Gerät neu starten. Eine Geräte-PIN schützt den Zugang. Sie wird bei der Einrichtung gesetzt und lässt sich im entsperrten Menü ändern. Fehlversuche werden begrenzt. Die App speichert einen gesalzenen PIN-Prüfwert. Künftige Geräteanmeldedaten werden im Android Keystore beziehungsweise damit geschützt gehalten.
- **Betriebsarten.** Auf dem Testtelefon reicht eine reguläre Vollbild-App. Für fest installierte Player prüfen wir verwalteten Lock-Task-Modus, Standby-Schutz und Autostart über die Android-Geräteverwaltung oder den Herstellermechanismus. Der Kiosk hält das Display auch im PIN-Dialog, bei einem Ladefehler und im Einstellungsmenü wach. Wenn Fluxo selbst Device Owner ist, hält Android das Gerät zusätzlich am Netzstrom wach. Beim PIN-Ausstieg stellt die App den vorherigen Android-Wert wieder her. Ein vollständiger Android-Neustart per regulärer Schnittstelle setzt Device Owner voraus. App-Neustart, Seiten-Reload und Geräteneustart bleiben eigene Funktionen.

[Android WebView](https://developer.android.com/develop/ui/views/layout/webapps/webview) · [Videowiedergabe](https://developer.android.com/reference/android/webkit/WebSettings#setMediaPlaybackRequiresUserGesture(boolean)) · [Kioskmodus](https://developer.android.com/work/dpc/dedicated-devices/lock-task-mode) · [Android-Geräteneustart](https://developer.android.com/work/dpc/device-management#remotely_reboot_an_android_device) · [Orbsmart DS Player](https://www.orbsmart.de/produkte/orbsmart-ds-player/)

## 3. Kopplung und Zertifikate

1. Im CMS wird die vergebene Player-ID unter **Screens** dem Standort und einer Rolle zugeordnet. Ein kurzer gültiger, einmal verwendbarer Kopplungscode autorisiert die Einrichtung. Die aufgedruckte Geräte-ID bleibt eine sichtbare Kennung. Der Player erhält eigene widerrufbare Zugangsdaten, gebunden an Installation und freigegebene Rolle. Bei einer erneuten Einrichtung bleiben Geräte-ID und CMS-Zuordnung erhalten. Die Zugangsdaten werden bei Bedarf neu ausgestellt.
2. Der Betreiber exportiert die öffentliche Stamm-CA am NanoPi auf einen Stick. Das Menü lässt die Datei über den Android-Dateidialog auswählen, sofern die Firmware das USB-Laufwerk dort anbietet. Beim Einrichten zeigt die App Servername und CA-Fingerabdruck für den Abgleich mit der vertrauenswürdigen Quelle an. Danach prüft sie eine HTTPS-Verbindung zum eingetragenen Servernamen, bevor sie den Kopplungscode verwendet.
3. Für eine gewöhnliche Android-Installation testen wir die nutzerbestätigte CA-Installation in den Android-Einstellungen. Im verwalteten Betrieb kann ein zuständiger Device Owner die CA installieren. Für Live-URLs muss auch die WebView dem Android-seitig importierten Vertrauensanker ausdrücklich vertrauen. Die Android-Konfiguration und erlaubten Hosts werden so eng wie für den gewählten Betriebsmodus möglich gesetzt. Auf den verwalteten Produktionsgeräten wird der Truststore bei der Einrichtung kontrolliert. Für native Verbindungen zum Fluxo Server soll die App zusätzlich die ausgewählte Standort-CA und den Hostnamen prüfen. TLS-Fehler brechen die Verbindung ab.
4. Beim Servertausch bleibt die Start-URL mit Standortalias erhalten. Die neue Stamm-CA wird nach Abgleich bewusst übernommen. Die alte CA wird entsprechend der Geräteverwaltung entfernt. Die Player-Zuordnung bleibt am Standort und eventuell nötige neue Zugangsdaten werden kontrolliert provisioniert. Die Umsetzung muss den Ablauf mit einer tatsächlich anderen CA nachweisen.

Der Player akzeptiert Steueraufträge über die eigene authentifizierte Verbindung. HTML darf die nativen App-Befehle nicht ausführen. Navigation bleibt auf den freigegebenen Zielen, Klartext-HTTP und Mixed Content bleiben deaktiviert. Im isolierten Netz prüfen wir, dass WebView und native Verbindungen das lokale Netz und dessen DNS tatsächlich verwenden. Auf dem Telefon gehört ein Test mit gleichzeitig aktivem Mobilfunk dazu. Bei Ziel-SDK 37 ist die Android-LAN-Freigabe in der Einrichtung zu berücksichtigen.

[Android-Dateiauswahl](https://developer.android.com/training/data-storage/shared/documents-files) · [Android CA-Installation](https://developer.android.com/reference/android/app/admin/DevicePolicyManager#installCaCert(android.content.ComponentName,byte%5B%5D)) · [Android TLS-Konfiguration](https://developer.android.com/privacy-and-security/security-config) · [Android WebView-Zertifikatsfehler](https://developer.android.com/reference/android/webkit/WebViewClient) · [Android LAN-Zugriff](https://developer.android.com/privacy-and-security/local-network-permission)

## 4. Inhaltswechsel und Offline-Betrieb

1. Der Fluxo Server meldet über einen kleinen HTTPS-Endpunkt die aktive Version und ihren Manifest-Hash. Er stellt die Dateien einer Version unter einem festen Versionspfad bereit. Dadurch bezieht ein Player während einer Veröffentlichung zusammengehörige Dateien. Die Version wird auch bei einem Rollback als aktiver Stand gemeldet.
2. Centrifugo meldet einen Inhaltswechsel sofort. Die App fragt zusätzlich bei Start, Wiederverbindung und in einem kleinen Intervall mit zufälliger Streuung nach dem aktiven Stand. Sie vergleicht Versionskennung und Manifest-Hash mit dem zuletzt erfolgreich geladenen Stand. Unveränderte Versionen lösen keinen Reload und keine Mediendownloads aus.
3. **Vorgeschlagener Standard für verwaltete Ausspielungen:** Die App legt die benötigten Dateien eines Fluxo-Exports im internen Speicher ab, prüft Größe und Hash und schaltet erst nach vollständiger Übernahme um. Medien mit identischem Hash werden wiederverwendet. Bei wenig Speicher oder Übertragungsabbruch bleibt die bisherige Version aktiv. Das ist bei sieben Playern und großen Videos auch für statische Ausspielungen sinnvoll. Laden und Aktualisieren überfordern den NanoPi bei abgestimmter Parallelität und Verteilung der Starts weniger. Die tatsächliche Last ist im Standorttest zu messen.
4. **Zwei unterschiedliche Ausfälle.** Bei WAN- oder VPN-Ausfall bleiben Inhalte und lokale Wand-/Touch-Steuerung über den erreichbaren Fluxo Server verfügbar. Fällt auch der Fluxo Server aus, kann ein heruntergeladener und dafür vorgesehener Export weiterlaufen. Live-Funktionen einer beliebigen Startseite und die Abstimmung mehrerer Geräte hängen weiterhin vom erreichbaren Gegenüber ab. Auf dem Zielgerät prüfen wir die lokale WebView-Auslieferung mit MP4-Range-Anfragen, Vor- und Zurückspulen und relativen Pfaden. Bei lokal abgespielten interaktiven Ansichten ist auch der authentifizierte WSS-Zugriff von deren Web-Origin zu prüfen.

Für den ersten Funktionstest reicht ein fertiger HTML-Export auf dem vorhandenen NanoPi. Der Download ganzer Exporte, die nötigen Versionspfade und die Freigabe über CMS-Signaturen gehören zur späteren Integration.

[Signage-Export und Aktivierung](signage.plan.md#6-export-das-paket) · [Centrifugo-Wiederverbindung](https://centrifugal.dev/docs/server/history_and_recovery) · [Lokale Inhalte in Android WebView](https://developer.android.com/develop/ui/views/layout/webapps/load-local-content)

## 5. Steuerung über das CMS

```text
Fluxo CMS ── WireGuard ── Fluxo Server ── lokales HTTPS / WSS ── Fluxo Player
 Auftrag/Status           lokale Vermittlung                    Wiedergabe/Ergebnis
```

Der Fluxo Server holt autorisierte Aufträge ab und gibt sie an den angemeldeten Player weiter. Das CMS verwaltet Rechte und Zuordnungen. Die App meldet Fähigkeiten, App- und WebView-Version, zuletzt aktiven Inhaltsstand, letzten Kontakt und Fehlerzustände. Wand-/Touch-Nachrichten bleiben in ihren eigenen Kanälen. Centrifugo dient für die schnelle Benachrichtigung, während bestätigungspflichtige Aufgaben eine kurzlebige, abfragbare Ablage und einen Rückkanal bekommen.

Das Geräteprofil meldet bei Kopplung, Wiederverbindung und Zustandsänderung die Player-ID, Hersteller und Modell, Android-Version und Sicherheitsstand, App-Version, WebView-Anbieter und -Version, aktuellen Ausgabemodus mit Auflösung und Bildrate, Fernseher-Modus sowie die tatsächlich unterstützten Geräteaktionen. Zur Betriebsdiagnose kommen aktiver Inhaltsstand, Ausspielzustand mit Fehlerkategorie, freier Platz für Inhalte und der letzte Kontakt hinzu. Der Server versieht Berichte mit seiner Empfangszeit und leitet sie der zugeordneten Installation im CMS zu. Geräte-PIN, Seriennummern, MAC-Adressen, persönliche Android-Konten und Zugangsdaten gehören nicht ins Geräteprofil.

Die App definiert die feste Liste der Aktionen. Geplant sind **Start-URL setzen**, **Seite neu laden**, **App neu starten**, **Gerät neu starten** und **Screenshot der Ausspielung**. Ein Auftrag hat Ziel-ID, eindeutige Auftrags-ID, Gültigkeit und ein Ergebnis. Der Player prüft Auftrag und erlaubte Parameter und führt Wiederholungen derselben ID kontrolliert zusammen. Die Start-URL bleibt nach fehlgeschlagenem Wechsel auf dem letzten funktionsfähigen Stand. Ein Reboot erhält nach Wiederanmeldung eine gesonderte Rückmeldung. Für Screenshots werden das Ausspielfenster, eine gesonderte CMS-Berechtigung, eine kurze Aufbewahrung und ein Audit-Eintrag vorgesehen. Die App blendet PIN-Eingabe und Einrichtung aus der Erfassung aus, indem sie Screenshots nur im Wiedergabemodus annimmt.

[Android PixelCopy](https://developer.android.com/reference/android/view/PixelCopy) · [Centrifugo-Kanalrechte](https://centrifugal.dev/docs/server/channel_permissions)

## 6. Projekt, Auslieferung und Abnahme

Das Gradle-Projekt liegt unter `signage/player/` neben `signage/server/`. In `player/app/` liegen die Kotlin-App und ihre Testinhalte. Die [Betriebsanleitung](../../player/README.md) liegt im Projektordner. Die freigegebene APK ist ein versioniertes Release-Artefakt. Für Updates bleiben Paketname und Signaturidentität stabil. Schlüsselmaterial bleibt außerhalb des Repositorys. APK-Updates werden bewusst eingespielt. Das CMS kann verfügbare und installierte Versionen anzeigen.

| Prüfung | Gerät und Erwartung |
|---|---|
| **1. Arbeitsumgebung und Basis-App** | Android-SDK und Gerät für Debug-Installation verfügbar. Auf dem Telefon Start, PIN-Menü, URL-Wechsel, Vollbild, Touch, Drehung und Wiedergabe eines vorhandenen Exports prüfen. Ablehnung falscher PINs und Wiederanlauf des Renderers prüfen. |
| **2. Fluxo-Anschluss** | Telefon und Orbsmart mit einem realen NanoPi im Player-LAN. Beide DNS-Namen, privates HTTPS, falsche CA, Kopplung, Sperren, Wiederverbindung nach VPN-Ausfall und Ersatzbox mit neuer CA prüfen. Am Orbsmart den USB-Dateidialog und den CA-Import auf der konkreten Firmware testen. |
| **3. Inhaltsversion und CMS-Bedienung** | Eine reale Veröffentlichung, verpasste WSS-Nachricht, identische Version, Rollback, zu wenig Speicher und Abbruch während der Übernahme prüfen. Jede unterstützte CMS-Aktion einmal ausführen und ihre Rückmeldung verifizieren. Doppelten Auftrag, falsches Ziel und abgelaufenen Auftrag mit Testgeräten prüfen. |
| **4. Orbsmart-Auslieferung** | Fernbedienung, 4K-Ausgabemodus, tatsächliche Renderauflösung, reale 4K-Videos mit CSS-/Canvas-Animationen und Überblendungen, Audio, 24-Stunden-Dauerlauf und Screenshot während des Videos prüfen. Den Android-Standby, den eigenen Timer des externen Displays, HDMI-CEC, den Kiosk-Ausstieg und den Wiederanlauf nach Update, Android-Neustart und Stromausfall abnehmen. Verhalten mit mehreren gleichzeitig aktualisierenden Playern messen. Der Hersteller nennt 4K und Autostart. Die Eignung für eure Inhalte entscheidet der Gerätetest. |

Auf dem vorhandenen Mac ist Android Studio installiert. Im Standardpfad ist noch kein Android-SDK sichtbar und `adb` war beim Nachsehen nicht im Suchpfad. Handy-Modell, Android-Version, verfügbare WebView und die konkrete Orbsmart-Firmware werden beim Start des Baus erfasst. Ein fertiger Standort-Export mit repräsentativem Video und einer anspruchsvollen Animation dient als Testinhalt.

[Android Debug Bridge](https://developer.android.com/tools/adb) · [APK-Signierung](https://developer.android.com/studio/publish/app-signing)
