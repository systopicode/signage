# fluxo PLAYER für Android

Für die Grundausspielung genügt der Browser auf dem Player-Gerät. Dort
die veröffentlichte HTTPS-Kiosk-URL öffnen, etwa
`https://fluxo-5873.local/player/?key=CMS_PLAYER_KEY`. Die App öffnet
dieselbe Ausspielung und ergänzt unter anderem PIN-geschützte
Einstellungen, lokalen Gerätestatus und verwalteten Kioskmodus.
[Server-Einrichtung](../server/README.md)

fluxo PLAYER verwendet für Telefone, Tablets, Android TV, Google TV und Android-Boxen dieselbe APK. Die Mindestversion ist Android 9 (API 28). Für die Ausspielung braucht das Gerät einen funktionsfähigen Android-WebView-Anbieter. Ein Touchscreen und Google Play-Dienste sind optional. Welche Auflösungen und Codecs flüssig laufen, hängt vom Gerät, dem WebView-Anbieter und dem Inhalt ab. Für 4K die vorgesehenen Videos und Animationen auf dem konkreten Gerät testen.

[Signierte APK und Einrichtungsanleitung](https://fluxo.systems/player-app/)

## Bauen und installieren

Android Studio verwenden oder JDK 17 oder neuer, Android SDK 36, Build Tools 35.0.0 und Platform Tools bereitstellen. `JAVA_HOME` und `ANDROID_HOME` auf deren Installationspfade setzen.

```sh
./gradlew :app:assembleDebug :app:lintDebug
adb devices
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

Für die USB-Installation das Gerät entsperren, USB-Debugging aktivieren und den Mac am Gerät bestätigen. Die Debug-App trägt die Android-Paketkennung `systems.fluxo.player.debug`. Eine bereits installierte Fluxo-Produktiv-App behält ihre eigene Paketkennung und Daten.

## Release als Download bereitstellen

1. In Android Studio **Build → Generate Signed Bundle / APK → APK** öffnen, den Build-Typ **release** und den vorhandenen Release-Keystore für den fluxo PLAYER auswählen. Paketkennung und Signaturschlüssel bleiben bei Updates gleich, der `versionCode` steigt. Keystore und Zugangsdaten gehören in den Team-Tresor.
2. Die APK als `fluxo-player.apk` bereitstellen. Mit `apksigner verify --print-certs fluxo-player.apk` das Signaturzertifikat gegen die letzte veröffentlichte APK prüfen. Ein Update über die alte Version installieren und kontrollieren, dass die gespeicherte Einrichtung erhalten bleibt. Den SHA-256-Dateihash mit `shasum -a 256 fluxo-player.apk` für die Release-Notizen ermitteln.
3. Die APK an einen GitHub-Release-Entwurf anhängen. Das Release mit dem passenden Quell-Commit verbinden, veröffentlichen und als aktuell markieren. Der [feste Download-Link](https://github.com/systopicode/signage/releases/latest/download/fluxo-player.apk) zeigt auf das aktuelle Release.
4. Die Versionsnummer im Download-Button auf [fluxo.systems](https://fluxo.systems/player-app/) und im Sites-Quellstand aktualisieren. Die Beschriftung übernimmt die `versionName` der Release-APK. Anschließend die Datei über den Button abrufen und ihren SHA-256-Dateihash mit dem geprüften Build vergleichen.

Die Release-Paketkennung ist `systems.fluxo.player`. Die Debug-App hat eigene App-Daten. Vor der Abnahme mit einer privaten Standort-CA prüfen, ob der Produktions-Player die CA im Android-Systemvertrauensspeicher hat. Die Debug-App akzeptiert auch CA-Zertifikate aus dem Nutzervertrauensspeicher.

Die APK wird für den Direktdownload lokal signiert. Google führt für zertifizierte Geräte zusätzlich eine Entwicklerverifizierung mit Registrierung von Paketname und Signaturzertifikat ein. Für den Vertrieb ausschließlich per Download ist die Android Developer Console vorgesehen. Ein vorhandenes Play-Console-Konto kann bei der Identitätsverifizierung helfen. Die Verifizierung und eine Veröffentlichung im Play Store sind getrennte Vorgänge. [Android-Entwicklerverifizierung](https://developer.android.com/developer-verification)

Zur Einrichtung den HTTPS-Link im Browser des Players öffnen, herunterladen und im Android-Paketinstaller bestätigen. Android kann vorher die Freigabe zur Installation aus dieser Quelle verlangen. In einem bereits isolierten Player-LAN muss die APK lokal erreichbar sein oder vorher auf das Gerät übertragen werden. Die Installation und die Freigabe für den verwalteten Kiosk sind zwei Einrichtungsschritte.

[App-Verteilung über eine Website](https://developer.android.com/distribute/marketing-tools/alternative-distribution) · [Android-App-Signierung](https://developer.android.com/studio/publish/app-signing)

## Am Gerät ausprobieren

1. **Demo abspielen** ist in der Einrichtung und unter **Wartung** im PIN-Menü verfügbar. Die weiße Linie markiert den Bildrand, die gestrichelte Linie liegt fünf Prozent innen. Das Quadrat soll am Bildschirm quadratisch erscheinen. Fehlt eine Kante, am verwendeten HDMI-Eingang Bildformat ohne Zoom oder Overscan einstellen. Falls nötig, auch am Player die HDMI-Ausgabeauflösung und Bildgröße prüfen. Die Demo zeigt den Android-Ausgabemodus in physischen Pixeln und die Browserfläche in CSS-Pixeln. Sie funktioniert auch ohne Internet in Hoch- und Querformat. **Demo beenden** oben im Bild oder einmal **Zurück** führt zur Einrichtung beziehungsweise zur eingerichteten Ausspielung.
2. Die vierstellige Player-ID, optional ein Gerätelabel, die Start-URL und eine Geräte-PIN hinterlegen. Bei der Ersteinrichtung sucht der Player im angeschlossenen LAN oder WLAN nach dem lokalen fluxo SERVER. Im isolierten Player-LAN schlägt die App den festen Namen `fluxo-<ID>.local` vor, sofern Android ihn auflösen kann und HTTPS verifiziert ist. Aus `Foyer links` wird zum Beispiel `https://fluxo-5873.local/foyer-links/`. Ohne Label schlägt sie `https://fluxo-5873.local/` vor. Den optionalen Standortalias kannst du manuell eintragen. Es muss einen entsprechenden veröffentlichten Inhaltspfad geben. Ohne erkannten Server bleibt das Feld leer. Eine manuelle Eingabe bleibt beim Ändern des Labels oder beim Netzwechsel erhalten. Kurzformen wie `google.de` oder `fluxo-5873.local/wall/` ergänzt die App um `https://`. Die Adresse wird erst nach erfolgreichem Laden gespeichert. Bei einer HTTPS-Weiterleitung zur zugehörigen `www`-Adresse oder von `google.de` zu `www.google.com` bindet die App die Wiedergabe an den Zielhost.
3. Während der Wiedergabe **siebenmal rasch auf dieselbe freie Stelle** tippen. Die Geste funktioniert auf der ganzen Ausspielfläche. Mit einer Fernbedienung **Zurück etwa eine Sekunde gedrückt halten** oder die **Menütaste** verwenden, sofern das Gerät eine hat. Nach Eingabe der Geräte-PIN stoppt die Wiedergabe und die Einstellungen öffnen sich. **Speichern und schließen** übernimmt die Änderungen und lädt die Start-URL. **Zurück** lädt die bisherige Start-URL. **Player beenden** schließt die App nach einer Bestätigung.
4. **Server-Zertifikat** öffnet die Anleitung zur Installation der Standort-CA vom USB-Stick und prüft nach Eingabe der Start-URL TLS und den Fluxo-Statusdienst am selben Host. Für die signierte App 0.1.25 muss die CA im Android-Systemvertrauensspeicher liegen. Ein gewöhnlicher USB-Import installiert sie im Benutzervertrauensspeicher. Diese CAs berücksichtigt der Debug-Build. Für die Grundausspielung genügt ein Browser, der der installierten CA vertraut. Der Name in der URL muss im Zertifikat stehen. Den geräteabhängigen USB-Import und die Verwaltung des Vertrauensspeichers beschreibt der [Player-Plan](../.cursor/plans/fluxo-player.plan.md#3-kopplung-und-zertifikate).
5. **Kioskmodus prüfen** zeigt den aktuellen Android-Status und den Einrichtungsschritt für eine dedizierte Box. Der Aufruf ist in der Ersteinrichtung und im PIN-Menü unter **Wartung** verfügbar.

Im PIN-Menü lassen sich Player-ID, Gerätelabel und Start-URL zusammen speichern sowie die PIN ändern. Bei einer Änderung der Start-URL speichert der Player das Formular nach erfolgreichem Laden. Unter **Wartung** stehen das Server-Zertifikat, die Demo und die Gerätedaten. Die feste Fußzeile in der Einrichtung und im PIN-Menü zeigt den Anbieter, den Link **fluxo.systems** und die APK-Version. Der Link öffnet `https://fluxo.systems/player-app` im Player. Während der Ausspielung bleibt die Oberfläche frei von App-Steuerelementen. Die Geräte-PIN wird vor der Übergabe gesetzt und bei einer Änderung im Team-Tresor aktualisiert. Der PIN-Wert gehört weder in den Quellcode noch in diese Anleitung.

### CMS-Ausspielung einrichten

In der Einrichtung oder im PIN-Menü **CMS-Start-URL einrichten** öffnen. Das Formular übernimmt den Host aus der gefundenen oder eingetragenen Start-URL. Die HTTPS-Serveradresse lässt sich ändern. Den Key unter **Signage → Devices → Player → Kiosk** im CMS kopieren und in der App einfügen. **Start-URL übernehmen** setzt beispielsweise `https://fluxo-5873.local/player/?key=0123456789abcdef` in das Start-URL-Feld. Dann wie gewohnt speichern und die Ausspielung starten.

Der CMS-Player-Key bestimmt die zugewiesene Webseite. Die vierstellige Player-ID bleibt die Gerätekennung für die lokale Kontaktmeldung. Der HTTPS-Server muss eine aktive Fassung des CMS-Exports mit dem Web-Player bereitstellen. Nach einer neuen Seitenzuweisung im CMS den Export neu bauen und aktivieren. Der Web-Player verwendet beim nächsten vollständigen Laden die Zuweisung aus der aktiven Fassung. Über die Start-URL lässt sich weiterhin jede freigegebene HTTPS-Seite direkt einrichten.

## Verwalteter Kioskmodus

fluxo PLAYER nutzt Androids **Lock Task** für den gesperrten Kiosk. Auf einer dedizierten Box kann Fluxo selbst die Geräteverwaltung als **Device Owner** übernehmen. Bei einer vorhandenen Geräteverwaltung gibt diese den Player für Lock Task frei und richtet bei Bedarf den automatischen Start ein. [Android-Dokumentation zu Lock Task](https://developer.android.com/work/dpc/dedicated-devices/lock-task-mode)

### Eine neue Box als verwaltetes Gerät einrichten

1. Die Box als dediziertes Gerät ohne Android-Konten, weitere Benutzer oder Arbeitsprofil bereitstellen. Auf einer frisch eingerichteten Box ohne Konten kann die Einrichtung per ADB ohne Werksreset funktionieren. [Android-Dokumentation zur Einrichtung](https://developer.android.com/work/guide#fully_managed_device)
2. USB-Debugging aktivieren, den Rechner am Gerät bestätigen und die APK installieren. Sind mehrere Geräte verbunden, mit `adb -s <Seriennummer>` die richtige Box auswählen.

   ```sh
   adb install -r app/build/outputs/apk/debug/app-debug.apk
   adb shell dpm set-device-owner systems.fluxo.player.debug/systems.fluxo.player.FluxoDeviceAdmin
   ```

   Für die Release-App ist die Komponente `systems.fluxo.player/systems.fluxo.player.FluxoDeviceAdmin`.

3. fluxo PLAYER öffnen und Geräte-ID, Name, Start-URL und eine individuelle PIN einrichten. ID, Name und Start-URL im Geräteverzeichnis dokumentieren. Die PIN im Team-Tresor ablegen. Die App hat keinen vorgegebenen Master-PIN und lehnt bei der Einrichtung und bei PIN-Änderungen einfache Zahlenfolgen und wiederkehrende Muster ab. Anschließend im PIN-Menü **Verwalteter Kioskmodus aktiv** prüfen. Nach einem Neustart ohne manuelle Android-Entsperrung startet der konfigurierte Player automatisch.

APKs als Update mit derselben Paketkennung und Signatur installieren. Geräte-ID, Label, Start-URL und PIN bleiben in den lokalen App-Daten erhalten. Die Geräte-PIN gehört in den Team-Tresor. Als Device Owner ist die App vor normaler Deinstallation durch den Gerätenutzer geschützt. Ist die PIN verloren, hängt der Wiederzugang vom vorgesehenen Administrations- oder Wiederherstellungsverfahren ab. Ein Werksreset löscht die lokale Konfiguration. [Android-Dokumentation zu Device Owner](https://developer.android.com/reference/android/app/admin/DevicePolicyManager)

### Ausspielung ohne Geräteverwaltung

Die App startet im Vollbild, sobald sie geöffnet wird. Android-Navigation und Deinstallation bleiben verfügbar. Seit Android 10 kann eine gewöhnliche App nach der Boot-Meldung ihre Oberfläche grundsätzlich nur in den vom Betriebssystem erlaubten Fällen in den Vordergrund holen. Auf dem Orbsmart DS Player S89L kann die Firmware laut Hersteller eine ausgewählte App automatisch starten. In den App-Einstellungen der Box dazu fluxo PLAYER für den App-Autostart auswählen. Der Start und die Sperre von Home, App-Übersicht und Schnelleinstellungen sind auf der jeweiligen Firmware separat zu prüfen. [Android-Dokumentation zum Start aus dem Hintergrund](https://developer.android.com/guide/components/activities/secure-bal) · [Orbsmart S89L und App-Autostart](https://www.orbsmart.de/en/produkte/orbsmart-ds-player/)

### Unbeaufsichtigter Dauerbetrieb

| Funktion | Verhalten |
|---|---|
| Android-Standby und TV-Ambient-Modus | Der Player hält das Display während der Wiedergabe, beim Laden und bei Wiedergabefehlern wach. Im verwalteten Kiosk gilt das auch in den Einstellungen und in Dialogen. |
| Geräteweite Einstellung am Strom | Als Device Owner aktiviert der Player Androids Wachhalten am Netzteil, USB-Ladegerät, drahtlosen Ladegerät oder Dock. Beim PIN-geschützten Beenden stellt er den vorherigen Android-Wert wieder her. Das PIN-Menü zeigt, ob die geräteweite Einstellung aktiv ist. |
| Sperrbildschirm und Systemoberfläche | Als Device Owner deaktiviert fluxo PLAYER per Lock Task Home, die App-Übersicht, Uhrzeit und Benachrichtigungsleiste. Die Sperre gilt während Wiedergabe, Ladefehlern und im PIN-Menü. **Player beenden** im PIN-Menü gibt die Android-Oberfläche frei. Für den unbeaufsichtigten Neustart muss das Gerät ohne manuelle Android-Entsperrung bis zur Boot-Meldung kommen. |
| Eingaben in der Wiedergabe | Browserzoom, Verschieben der Ausspielfläche, Vor und Zurück, Neuladen und Mediensteuerung über Hardwaretasten sind gesperrt. Touch, Richtungstasten und OK können die Webseite bedienen. Scrollbare Bereiche im Inhalt und von der Webseite gesteuerte Animationen bleiben nutzbar. Langes Zurück öffnet die PIN-Abfrage. |
| Lautstärke und Power | fluxo PLAYER fängt Lauter, Leiser und Stumm im verwalteten Kiosk bis zur PIN-Freigabe ab, sofern Android die Tasten an die App weitergibt. Lock Task sperrt das Android-Ausschaltmenü. Kurzer Power-Druck, Infrarot und HDMI-CEC können von Firmware oder Bildschirm verarbeitet werden und sind an der Installation zu prüfen. |
| Wiederanlauf | Als Device Owner kehrt der Player nach Android-Start und APK-Update zur gespeicherten Start-URL zurück. Nach einem vorübergehenden Verbindungsfehler versucht die App die Ausspielung erneut. |
| Externer Bildschirm und Stromverlust | Am Zielgerät den Hardware-Autostart nach Stromzufuhr prüfen. Am Display den eigenen Abschalttimer, Energiesparmodus bei fehlendem Signal und gegebenenfalls HDMI-CEC prüfen. Diese Funktionen gehören zur Box-Firmware oder zum Bildschirm. |

Für die Abnahme auf der Zielfirmware von oben und unten ins Bild wischen, Home, App-Übersicht und Zurück im Kiosk prüfen und den PIN-Ausstieg testen. Dazu Standby mit kurzem Android-Bildschirmtimeout und Wiederanlauf nach APK-Update und einem echten Stromausfall prüfen. Die Ausspielung auch mindestens über den längsten am Display eingestellten Inaktivitätszeitraum laufen lassen. Vor dem Entfernen der Geräteverwaltung den Player über das PIN-Menü beenden.

[Android-Dokumentation zu Lock Task](https://developer.android.com/work/dpc/dedicated-devices/lock-task-mode) · [Display wach halten](https://developer.android.com/develop/background-work/background-tasks/awake/screen-on) · [Geräteweite Android-Einstellungen](https://developer.android.com/reference/android/app/admin/DevicePolicyManager#setGlobalSetting(android.content.ComponentName,java.lang.String,java.lang.String))

## CMS und Betrieb

Für die lokale Kontaktprüfung meldet der Player ab 0.1.24 seine Geräte-ID an einen unterstützten fluxo SERVER im selben LAN. Die Statusseite des Servers zeigt den Zeitpunkt der letzten Meldung. Voraussetzung sind eine gespeicherte HTTPS-Start-URL und eine auf dem Player vertrauenswürdige Standort-CA. Auf Servern ohne Kontakt-Endpunkt läuft die Ausspielung wie gewohnt.

Die manuell konfigurierte Ausspielung und die lokalen Gerätedaten sind in dieser APK verfügbar. Die geplante Registrierung, Telemetrie und Fernsteuerung sind in [CMS-INTEGRATION.md](CMS-INTEGRATION.md) beschrieben. Der [Player-Plan](../.cursor/plans/fluxo-player.plan.md) enthält den Paketabgleich, die Zertifikatsumstellung und die Abnahme auf der Box.
