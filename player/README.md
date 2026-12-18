# fluxo PLAYER

[Einrichtung, Werksfreigabe und Übergabe](../EINRICHTUNG.md)

## Welcher Assistent passt?

- **Android ohne SERVER** – Im Ordner `player` unter Windows `setup-player.cmd --standalone` oder unter macOS und Ubuntu `bash setup-player.sh --standalone` starten. Die Universal-APK 0.1.87 enthält keinen Projektschlüssel. Geräte-ID, externe HTTPS-Adresse, PIN und separates Adminpasswort einrichten. USB-Debugging anschließend ausschalten.
- **Android mit SERVER** – Zuerst den SERVER einrichten. Ab SERVER 0.1.70 hinterlegt der Assistent dabei den geprüften öffentlichen Projektschlüssel. Eine dafür gebaute und signierte Standort-APK auswählen. Ab 0.1.78 prüft das Setup vor der Installation den Projektschlüssel, den Wiedergabenamen und den Fingerabdruck der HTTPS-Stamm-CA. Alte Standort-APKs ohne diese Angaben neu bauen. Beim Aufruf mit `--apk` die freigegebene SHA-256-Prüfsumme bereithalten. Für den Import per CERT die Importvariante verwenden.
- **Linux** – Der [PLAYER-Assistent](r1/EINRICHTUNG.md) verwendet die signierte DEB für das unterstützte ARM64-Gerät. Die [CMS-Anbindung](CMS-INTEGRATION.md) setzt eine passende Standortkonfiguration voraus.

Bei erneuter Android-Einrichtung prüft der Assistent auch die installierte Standort-APK gegen Projekt, SERVER-Name und HTTPS-Zertifikat. Bei Abweichung die Zuordnung prüfen. Ein Wechsel von der mitgelieferten Universal-APK ist mit dem bestätigten SERVER möglich.

Bei Updates vorhandene Standortbindung und Signatur beibehalten. Über den SERVER prüft `update-player.py --via` den neuen Projektschlüssel auch gegen den SERVER. Für einen Wechsel von der Universal- zur Standort-APK zuerst den SERVER vorbereiten und den Updateassistenten mit `--via` verwenden. Bei abweichendem Schlüssel die Gerätezuordnung prüfen. Ein Überschreiben des Schlüssels ist im normalen Update nicht vorgesehen.

Der [Büroablauf für alle Geräte](../EINRICHTUNG.md) beschreibt die Geräte-ID, die Zugänge in Passbolt und die Prüfung vor der Übergabe. Für die [Einrichtung des PLAYER](r1/EINRICHTUNG.md) mit bereits installiertem Ubuntu im gemeinsamen Menü **1 → 3** wählen.

| Plattform | Stand | Einrichtung und Tests |
|---|---|---|
| Android · APK | Aktiver PLAYER mit WebView und PLAYER Config | [APK bauen und installieren](#bauen-und-installieren) |
| Ubuntu ARM64 · DEB | Signierter PLAYER für PLAYER mit CMS-Anbindung über den SERVER. Standortabnahme offen. | [Installation und Grafiktests](r1/README.md) und [Entwicklungsplan](PLAYER-PLAN.md) |

Änderungen an Kopplung, Statusmeldungen und Wartungsaktionen für beide Plattformen prüfen. Welche Version am Standort eingesetzt wird, entscheidet der Test auf der jeweiligen Hardware.

## Android

[Projektfreigabe und Wartungszugang](../EINRICHTUNG.md#projektfreigaben-für-wartung-und-veröffentlichung) vor dem Wechsel prüfen. Die signierte universelle APK ist für den Standalone-Betrieb. Für verwaltete Installationen eine passende Standort-APK mit dem geprüften Projektschlüssel bauen. Ältere Geräte ohne Device Owner vor der Migration einzeln prüfen.

Das Büroprofil setzt auf verwalteten Geräten beim ersten App-Start und nach dem Drehen ein zentriertes fluxo-Hintergrundbild. Es wird aus dem Vektorlogo für die sichtbare Fläche erzeugt, bei 16:9 mit 3840 × 2160 oder 2160 × 3840 Pixeln. Auf privaten Geräten ohne Geräteverwaltung bleibt der Hintergrund unverändert. Beim App-Start erscheint zunächst die petrolfarbene Fläche. Während die Demo oder die konfigurierte Wiedergabe lädt, zeichnet der PLAYER das Logo mit derselben Größe und Zentrierung wie auf dem Hintergrund. Beim Prüfen des Kaltstarts auf einen Größenwechsel achten. Hersteller-Bootlogo und Android-Bootanimation bleiben unverändert.

Für die Grundausspielung genügt der Browser auf dem PLAYER-Gerät. Dort
die veröffentlichte HTTPS-Kiosk-URL öffnen, etwa
`https://fluxo-5873.local/player/?key=CMS_PLAYER_KEY`. Die App öffnet
dieselbe Ausspielung und ergänzt unter anderem PIN-geschützte
Einstellungen, lokalen Gerätestatus und verwalteten Kioskmodus.
[SERVER-Einrichtung](../server/README.md)

fluxo PLAYER verwendet für Telefone, Tablets, Android TV, Google TV und Android-Boxen dieselbe APK. Die Mindestversion ist Android 9 (API 28). Für die Ausspielung braucht das Gerät einen funktionsfähigen Android-WebView-Anbieter. Ein Touchscreen und Google Play-Dienste sind optional. Welche Auflösungen und Codecs flüssig laufen, hängt vom Gerät, dem WebView-Anbieter und dem Inhalt ab. Für 4K die vorgesehenen Videos und Animationen auf dem konkreten Gerät testen.

[Signierte APK herunterladen](https://github.com/systopicode/signage/releases/latest/download/fluxo-player.apk)

Die öffentliche APK ist für den eigenständigen Betrieb vorgesehen. Für die signierte Wartung über den SERVER braucht die Projekt-APK zusätzlich den geprüften Standort und den öffentlichen Projektschlüssel. Eine eingerichtete Projekt-APK nur durch das passende Projektupdate ersetzen.

Das [PLAYER-Release](https://github.com/systopicode/signage/releases/latest) enthält außerdem das Ubuntu-Paket für ARM64, seine Signatur und den öffentlichen Prüfschlüssel. [Einrichtung und Aktualisierung](r1/EINRICHTUNG.md)

## Bauen und installieren

Android Studio verwenden oder JDK 17 oder neuer, Android SDK 36, Build Tools 35.0.0 und Platform Tools bereitstellen. `JAVA_HOME` und `ANDROID_HOME` auf deren Installationspfade setzen.

```sh
./gradlew :app:assembleDebug :app:lintDebug
adb devices
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

Für die USB-Installation das Gerät entsperren, **USB debugging** aktivieren und den Mac am Gerät bestätigen. Die Debug-App trägt die Android-Paketkennung `systems.fluxo.player.debug`. Eine bereits installierte fluxo-Produktiv-App behält ihre eigene Paketkennung und Daten.

## Release als Download bereitstellen

1. In Android Studio **Build → Generate Signed Bundle / APK → APK** öffnen, den Build-Typ **release** und den vorhandenen Release-Keystore für den fluxo PLAYER auswählen. Paketkennung und Signaturschlüssel bleiben bei Updates gleich, der `versionCode` steigt. Keystore und Zugangsdaten gehören in den Team-Tresor.
2. Die APK als `fluxo-player.apk` bereitstellen. Mit `apksigner verify --print-certs fluxo-player.apk` das Signaturzertifikat gegen die letzte veröffentlichte APK prüfen. Ein Update über die alte Version installieren und kontrollieren, dass die gespeicherte Einrichtung erhalten bleibt. Den SHA-256-Dateihash mit `shasum -a 256 fluxo-player.apk` für die Release-Notizen ermitteln.
3. Die APK an einen GitHub-Release-Entwurf anhängen. Das Release mit dem passenden Quell-Commit verbinden, veröffentlichen und als aktuell markieren. Der [feste Download-Link](https://github.com/systopicode/signage/releases/latest/download/fluxo-player.apk) zeigt auf das aktuelle Release.
4. Die Datei über den festen GitHub-Download-Link abrufen. `versionName` und SHA-256-Dateihash mit dem geprüften Build vergleichen.

Die Release-Paketkennung ist `systems.fluxo.player`. Die Debug-App hat eigene App-Daten und akzeptiert auch CA-Zertifikate aus dem Nutzervertrauensspeicher.

### Sign releases as a team

Keep the encrypted Android release keystore in the signing folder shared
with the approved release signers. Store its password separately in the
team vault. Copy the keystore to a private local folder for signing and
enter the password in the signing tool's prompt.

```sh
apksigner sign --ks /path/to/fluxo-player-release.p12 \
  --out fluxo-player.apk app/build/outputs/apk/release/app-release-unsigned.apk
apksigner verify --print-certs fluxo-player.apk
```

The signing certificate SHA-256 must match the installed release:
`ed9c7d44b24326bd3b98d8d0562b085a88e5639e745fbb897a6a520114392e96`.

Die APK wird für den Direktdownload lokal signiert. Google führt für zertifizierte Geräte zusätzlich eine Entwicklerverifizierung mit Registrierung von Paketname und Signaturzertifikat ein. Für den Vertrieb ausschließlich per Download ist die Android Developer Console vorgesehen. Ein vorhandenes Play-Console-Konto kann bei der Identitätsverifizierung helfen. Die Verifizierung und eine Veröffentlichung im Play Store sind getrennte Vorgänge. [Android-Entwicklerverifizierung](https://developer.android.com/developer-verification)

Zur Einrichtung den HTTPS-Link im Browser des PLAYERS öffnen, herunterladen und im Android-Paketinstaller bestätigen. Android kann vorher die Freigabe zur Installation aus dieser Quelle verlangen. In einem bereits isolierten PLAYER-LAN muss die APK lokal erreichbar sein oder vorher auf das Gerät übertragen werden. Die Installation und die Freigabe für den verwalteten Kiosk sind zwei Einrichtungsschritte.

[App-Verteilung über eine Website](https://developer.android.com/distribute/marketing-tools/alternative-distribution) · [Android-App-Signierung](https://developer.android.com/studio/publish/app-signing)

### Build a release for a site with a private CA

Use the site's verified **public CA certificate** and the exact HTTPS
hostname from the PLAYER URL. Compare the public key from the CMS activation with the independently verified project record. Save its 64 lowercase hex characters as `public.key`. Run from `player/` in the Signage source checkout, including the shared `public/player/index.html` template.

```sh
./gradlew :app:assembleRelease \
  -PfluxoSiteHost=fluxo-1001.local -PfluxoSiteCa=/path/to/site-root.crt \
  -PfluxoApprovalKey="$(cat /path/to/public.key)"
```

The APK accepts the site CA for this hostname only. Android still
verifies the certificate chain and hostname. The standard release build
uses the Android system trust store. Sign the site APK with the existing
PLAYER release key, then verify HTTPS discovery, playback and contact
with the appliance before shipping. Build and sign a fresh site APK when
the site's CA or PLAYER hostname changes.

Use the site build for updates to this PLAYER as well. The updater
checks the existing APK's exact HTTPS hostname and refuses updates
that drop its site CA. With a SERVER maintenance connection it compares
the new CA with the public root certificate retrieved through verified SSH.

### Zertifikatsimport am verwalteten PLAYER

1. Die öffentliche Stamm-CA aus **SERVER Config → Network and certificate → HTTPS root certificate** oder vom Exportstick nehmen und SHA-256 mit der bestätigten SERVER-Übergabe vergleichen. Ab SERVER 0.1.67 ist der Export direkt beim Setup oder später per CERT auf einen USB-Stick mit einer FAT32-Partition möglich. Bei Altständen kann CERT den Stick löschen. Ab APK 0.1.75 genügt ein einzelner USB-Massenspeicher. Standortprofil und HTTPS-Prüfung bleiben erforderlich.
2. Für den Import eine Standort-APK mit dem exakten Wiedergabenamen bauen. Im obigen Buildbefehl zusätzlich `-PfluxoSiteImport=true` angeben. Wie gewohnt signieren und die APK-Prüfsumme bestätigen. Diese Variante enthält den erwarteten Fingerabdruck und eine Bindung an den öffentlichen CA-Schlüssel. Die reguläre Standort-APK mit eingebauter CA benötigt keinen Import.
3. Im gemeinsamen Starter **2 → Android** wählen und die CERT-Frage nur für einen geprüften PLAYER mit dieser APK bejahen. Alternativ `./setup-player.sh --r1-cert-button --apk /Pfad/zur/fluxo-player.apk` verwenden. Der Assistent vergleicht Standortname und CA mit dem über SSH bestätigten SERVER. Die App muss Device Owner sein. Für den Webupload allein kann die Taste deaktiviert bleiben.
4. Bei laufendem PLAYER den Stick einstecken und **CERT (Recovery)** etwa eine halbe Sekunde drücken und loslassen. Beim Einschalten freilassen. Alternativ in **PLAYER Config** mit Einrichtungscode oder PIN anmelden, **SERVER certificate** öffnen, `fluxo-1234-ca.crt` auswählen und **Verify and import** drücken. Die Geräte-ID im Dateinamen muss beim USB-Import zum SERVER passen. Eine einzelne öffentliche CA in PEM oder DER bis 4 KiB ist zulässig.
5. Meldung prüfen, Wiedergabe neu laden und die echte Startseite in der WebView kontrollieren. Bei neuem SERVER-Namen oder neuer Stamm-CA die Freigabe und den Standort-Build erneuern. Der normale Updater verhindert einen unbeabsichtigten Wechsel zur Importvariante.

Der automatische USB-Weg braucht ab Android 11 Zugriff auf SARADC-Kanal 1 und die Datei auf einem einzelnen eingehängten USB-Speicher. Wenn das Image den Zugriff blockiert, den Webupload verwenden. Nur die freigegebene CA wird nach erfolgreicher HTTPS-Prüfung über [Android-Geräteverwaltung](https://developer.android.com/reference/android/app/admin/DevicePolicyManager#installCaCert(android.content.ComponentName,%20byte%5B%5D)) in den Benutzerspeicher aufgenommen. Andere Apps mit Vertrauen in diesen Speicher können sie ebenfalls verwenden. Die [Netzwerkkonfiguration](https://developer.android.com/privacy-and-security/security-config) der Import-APK erlaubt ihn nur für den hinterlegten Host mit passendem Schlüssel. Falls die zweite Prüfung fehlschlägt, fordert der PLAYER die Entfernung der gerade neu installierten CA an. Bereits vorhandene Zertifikate bleiben erhalten.

## Update a deployed PLAYER

Use the [maintenance update procedure](../server/FERNWARTUNG.md#update-fluxo-player)
to verify and install a newer APK over an existing fluxo release. The
script checks the installed signer, version and site trust before it
installs the update in place. For a registered site PLAYER it waits for
a new HTTPS contact after installation and for an existing CMS playback
page to return. Check the page and version under
**Screen → On screen** and confirm the physical display before updating
more PLAYERS.

## Am Gerät ausprobieren

1. **Demo abspielen** ist in der Einrichtung und unter **Wartung** im PIN-Menü verfügbar. Der orangefarbene Rahmen markiert den Bildrand. Das Referenzquadrat hat dieselbe Rahmenstärke und soll am Bildschirm quadratisch erscheinen. Fehlt eine Kante, am verwendeten HDMI-Eingang Bildformat ohne Zoom oder Overscan einstellen. Falls nötig, auch am PLAYER die HDMI-Ausgabeauflösung und Bildgröße prüfen. Die Demo zeigt den Android-Ausgabemodus in physischen Pixeln und die Browserfläche in CSS-Pixeln. Sie funktioniert auch ohne Internet in Hoch- und Querformat. **Demo beenden** oben im Bild oder einmal **Zurück** führt zur Einrichtung beziehungsweise zur eingerichteten Ausspielung.
2. Die vierstellige PLAYER-ID, optional ein Gerätelabel, die Start-URL und eine Geräte-PIN hinterlegen. Bei der Ersteinrichtung sucht der PLAYER im angeschlossenen LAN oder WLAN nach dem lokalen fluxo SERVER. Im isolierten PLAYER-LAN schlägt die App den festen Namen `fluxo-<ID>.local` vor, sofern Android ihn auflösen kann und HTTPS verifiziert ist. Aus `Foyer links` wird zum Beispiel `https://fluxo-5873.local/foyer-links/`. Ohne Label schlägt sie `https://fluxo-5873.local/` vor. Den optionalen Standortalias kannst du manuell eintragen. Es muss einen entsprechenden veröffentlichten Inhaltspfad geben. Ohne erkannten SERVER bleibt das Feld leer. Eine manuelle Eingabe bleibt beim Ändern des Labels oder beim Netzwechsel erhalten. Kurzformen wie `google.de` oder `fluxo-5873.local/wall/` ergänzt die App um `https://`. Die Adresse wird erst nach erfolgreichem Laden gespeichert. Bei einer HTTPS-Weiterleitung zur zugehörigen `www`-Adresse oder von `google.de` zu `www.google.com` bindet die App die Wiedergabe an den Zielhost.
3. Während der Wiedergabe **siebenmal rasch auf dieselbe freie Stelle** tippen. Die Geste funktioniert auf der ganzen Ausspielfläche. Mit einer Fernbedienung **Zurück etwa eine Sekunde gedrückt halten** oder die **Menütaste** verwenden, sofern das Gerät eine hat. Nach Eingabe der Geräte-PIN stoppt die Wiedergabe und die Einstellungen öffnen sich. **Speichern und schließen** übernimmt die Änderungen und lädt die Start-URL. **Zurück** lädt die bisherige Start-URL. **PLAYER beenden** schließt die App nach einer Bestätigung.
4. **SERVER-Zertifikat** zeigt die Anleitung und prüft nach Eingabe der Start-URL die HTTPS-Verbindung zum SERVER. Auf einem vorbereiteten PLAYER den [Import per CERT oder Webupload](#zertifikatsimport-am-verwalteten-r1) verwenden. Für die Standard-APK muss Android der SERVER-CA bereits über den Systemvertrauensspeicher vertrauen.
5. **Kioskmodus prüfen** zeigt den aktuellen Android-Status und den Einrichtungsschritt für eine dedizierte Box. Der Aufruf ist in der Ersteinrichtung und im PIN-Menü unter **Wartung** verfügbar. Wenn fluxo PLAYER selbst Androids Device Owner ist, steht dort ab 0.1.28 auch **Gerät neu starten**. Nach der Bestätigung startet Android neu und öffnet die gespeicherte Ausspielung im verwalteten Kiosk. [Android-API für den Geräteneustart](https://developer.android.com/reference/android/app/admin/DevicePolicyManager#reboot(android.content.ComponentName))

Die PLAYER-ID bleibt nach der Einrichtung fest. Nach der Admin-Freigabe lassen sich Gerätelabel, Start-URL und PIN ändern. Bei einer Änderung der Start-URL speichert der PLAYER das Formular nach erfolgreichem Laden. Unter **Wartung** stehen das SERVER-Zertifikat, die Demo und die Gerätedaten. Die feste Fußzeile in der Einrichtung und im PIN-Menü zeigt den Anbieter, den Link **fluxo.systems** und die APK-Version. Der Link öffnet `https://fluxo.systems/fluxo-signage/` im PLAYER. Während der Ausspielung bleibt die Oberfläche frei von App-Steuerelementen. Die Geräte-PIN wird vor der Übergabe gesetzt und bei einer Änderung im Team-Tresor aktualisiert. Der PIN-Wert gehört weder in den Quellcode noch in diese Anleitung.

### CMS-Ausspielung einrichten

Ein für den Standort vorab eingerichteter PLAYER im isolierten PLAYER-LAN
erscheint im CMS unter **Signage → Devices → SERVER → Discovered PLAYERS**.
Dort **Add PLAYER** wählen, am PLAYER-Eintrag **Choose a page** öffnen und
unter **Screen → Page to display** eine Seite auswählen. Das CMS speichert die Zuordnung automatisch. Dann unter **Publish**
**Publish all on this SERVER** wählen. Das CMS zeigt, welche
Version auf dem SERVER aktiv ist und welche der PLAYER anzeigt. Ohne manuell gespeicherte
Start-URL startet die App mit der CMS-Zuweisung. Bei einem im Büro eingerichteten
PLAYER kannst du die Start-URL auch im PIN-Menü unter **Geräteeinstellungen** leeren
und speichern, um zur CMS-Zuweisung zurückzukehren. Der PLAYER versucht es auch dann
erneut, wenn die erste Veröffentlichung noch aussteht.

Für ältere APKs und für Geräte mit eigener Kiosk-Adresse bleibt die
manuelle Einrichtung verfügbar.

In der Einrichtung oder im PIN-Menü **CMS-Start-URL einrichten** öffnen. Das Formular übernimmt den Host aus der gefundenen oder eingetragenen Start-URL. Die HTTPS-SERVER-Adresse lässt sich ändern. Den Key unter **Signage → Devices → PLAYER → Manual kiosk setup** im CMS kopieren und in der App einfügen. **Start-URL übernehmen** setzt eine Adresse nach dem Muster `https://fluxo-5873.local/player/?key=<PLAYER-Key>` in das Start-URL-Feld. Dann wie gewohnt speichern und die Ausspielung starten.

Der CMS-PLAYER-Key bestimmt die zugewiesene Webseite. Die vierstellige PLAYER-ID bleibt die Gerätekennung für die lokale Kontaktmeldung. Der HTTPS-SERVER muss eine aktive Fassung des CMS-Exports mit dem Web-PLAYER bereitstellen. Nach einer neuen Seitenzuweisung im CMS den Export neu bauen und aktivieren. Der Web-PLAYER verwendet beim nächsten vollständigen Laden die Zuweisung aus der aktiven Fassung. Über die Start-URL lässt sich weiterhin jede freigegebene HTTPS-Seite direkt einrichten.

## Verwalteter Kioskmodus

fluxo PLAYER nutzt Androids **Lock Task** für den gesperrten Kiosk. Auf einer dedizierten Box kann fluxo selbst die Geräteverwaltung als **Device Owner** übernehmen. Bei einer vorhandenen Geräteverwaltung gibt diese den PLAYER für Lock Task frei und richtet bei Bedarf den automatischen Start ein. [Android-Dokumentation zu Lock Task](https://developer.android.com/work/dpc/dedicated-devices/lock-task-mode)

### Eine neue Box als verwaltetes Gerät einrichten

1. Die Box als dediziertes Gerät ohne Android-Konten, weitere Benutzer oder Arbeitsprofil bereitstellen. Auf einer frisch eingerichteten Box ohne Konten kann die Einrichtung per ADB ohne Werksreset funktionieren. [Android-Dokumentation zur Einrichtung](https://developer.android.com/work/guide#fully_managed_device)
2. **USB debugging** aktivieren, den Rechner am Gerät bestätigen und die APK installieren. Sind mehrere Geräte verbunden, mit `adb -s <Seriennummer>` die richtige Box auswählen.

   ```sh
   adb install -r app/build/outputs/apk/debug/app-debug.apk
   adb shell dpm set-device-owner systems.fluxo.player.debug/systems.fluxo.player.FluxoDeviceAdmin
   ```

   Für die Release-App ist die Komponente `systems.fluxo.player/systems.fluxo.player.FluxoDeviceAdmin`.

3. fluxo PLAYER öffnen und Geräte-ID, Name, Start-URL und eine individuelle PIN einrichten. ID, Name und Start-URL im Geräteverzeichnis dokumentieren. Die PIN im Team-Tresor ablegen. Die App hat keinen vorgegebenen Master-PIN und lehnt bei der Einrichtung und bei PIN-Änderungen einfache Zahlenfolgen und wiederkehrende Muster ab. Anschließend im PIN-Menü **Verwalteter Kioskmodus aktiv** prüfen. Nach einem Neustart ohne manuelle Android-Entsperrung startet der konfigurierte PLAYER automatisch.

APKs als Update mit derselben Paketkennung und Signatur installieren. Geräte-ID, Label, Start-URL und PIN bleiben in den lokalen App-Daten erhalten. Die Geräte-PIN gehört in den Team-Tresor. Als Device Owner ist die App vor normaler Deinstallation durch den Gerätenutzer geschützt. Ist die PIN verloren, hängt der Wiederzugang vom vorgesehenen Administrations- oder Wiederherstellungsverfahren ab. Ein Werksreset löscht die lokale Konfiguration. [Android-Dokumentation zu Device Owner](https://developer.android.com/reference/android/app/admin/DevicePolicyManager)

### Bildschirm und Offline-Betrieb

**Display → Output mode → Custom…** gleicht Breite, Höhe und Frequenz mit den Android-Modi ab. Für einen abweichenden LED-Aufbau das Eingangssignal am Controller prüfen. Der PLAYER zeigt bei einer nicht verfügbaren Kombination eine Meldung und behält die Ausgabe bei.

Ohne gespeicherte Einrichtung startet eine neue App im Setup. Ein Büroprofil ohne Wiedergabeziel kann die Demo starten. Die PIN-Seite öffnet sich nach sieben schnellen Berührungen derselben Stelle bei eingerichtetem PLAYER. Bei einem WAN-Ausfall bleiben die auf dem SERVER aktivierten Inhalte im Standortnetz erreichbar. Bei nicht erreichbarer Startadresse kann eine bereits geladene Seite sichtbar bleiben. Der Browsercache garantiert keine vollständige Offline-Kopie. Schlägt das Laden fehl, zeigt der PLAYER eine Meldung und versucht die konfigurierte Adresse mit zunehmendem Abstand erneut.

## Android im Büro einrichten

Der Büroassistent installiert die APK, aktiviert die Geräteverwaltung,
richtet das HTTPS-Webinterface ein und trägt den PLAYER in der SERVER-Config ein.

1. **Android für die erste Einrichtung vorbereiten.** Das Gerät ins PLAYER-LAN bringen. Auf einem Smartphone oder Tablet USB-Debugging in den Entwickleroptionen aktivieren, mit einem Datenkabel verbinden und den Einrichtungsrechner am entsperrten Gerät bestätigen. Die folgenden Menüpfade sind ein Beispiel für die frühere Orbsmart-Box.
   - Netzteil an USB-C, Bildschirm an HDMI und Ethernet ins PLAYER-LAN
     stecken. Eine USB-Maus kommt an die **USB-Host-Buchse**. Die
     Orbsmart-Fernbedienung geht ebenfalls.
   - **Settings → Device Preferences → Inputs & Devices → USB** öffnen.
     **USB Mode** auf **Device** stellen.
   - **Settings → Device Preferences → Additional settings** öffnet eine
     zweite Einstellungs-App. Fehlt dort unter **System** der Eintrag
     **Developer options**, zurück zur Hauptliste gehen. Unter **About device** oder
     **About tablet** den Eintrag **Build number** siebenmal anklicken. Danach
     unter **System → Developer options** den Schalter **USB debugging** einschalten.
   - Die **USB-OTG-Buchse** per Datenkabel direkt mit dem Rechner verbinden und
     **Allow USB debugging?** auf der Box bestätigen. Falls kein Dialog
     erscheint, **USB Mode** prüfen, das Kabel neu einstecken und bei Bedarf
     ein anderes Datenkabel verwenden.
   - Die Box braucht eine feste oder reservierte IPv4-Adresse. Der fluxo SERVER
     braucht den aktuellen Softwarestand und einen erreichbaren SSH-Zugang.

   [Orbsmart-Anleitung für USB und OTG](https://www.orbsmart.de/en/produkte/orbsmart-ds-player/#support) · [Android-Anleitung für Developer options](https://developer.android.com/studio/debug/dev-options)
2. **Assistent starten.** Den Starter für dein Betriebssystem aus der
   Tabelle unten öffnen. Wenn der Assistent noch keine autorisierte Box sieht,
   zeigt er die Schritte für Maus und HDMI an. Nach der Freigabe mit Enter
   erneut nach der Box suchen.
   Beim ersten Durchlauf das SSH-Ziel und den freigegebenen SHA-256-Wert
   der signierten APK angeben. Der Assistent findet die SERVER-Config selbst
   und speichert das SSH-Ziel und den Hash der geprüften APK. Für weitere
   Boxen denselben Starter öffnen und die gewünschte Box auswählen, falls
   mehrere angeschlossen sind. Der Assistent registriert den PLAYER und
   prüft, ob der Link bis zur PIN-Anmeldung funktioniert. Wenn der SERVER
   nach seinem Gerätepasswort fragt, dieses im Starter eingeben.
3. **PLAYER öffnen.** Die Einrichtung öffnet sich direkt. Optional unten
   **Add to home screen** wählen und die Verknüpfung am Gerät bestätigen. Falls der Launcher keinen Dialog anbietet oder
   die Box schon eingerichtet ist, das App-Symbol aus der App-Übersicht auf
   den Startbildschirm ziehen, sofern der Launcher diese Funktion anbietet.
   Wenn Android einen Vollbildhinweis anzeigt, diesen bei der Einrichtung am
   Display mit **Got it** bzw. **Verstanden** bestätigen.
   Die vom Assistenten geöffnete SERVER-Config mit dem SERVER-Config-Passwort entsperren.
   Beim Eintrag **PLAYER awaiting setup** auf **Open PLAYER Config** klicken. Zugangscode aus dem
   Assistenten für die erste Anmeldung verwenden. Im Browser Geräte-ID,
   Gerätenamen und Geräte-PIN eingeben und **Save PLAYER** wählen.
   Die Seite anschließend im CMS zuweisen und veröffentlichen.
   Browser und lokales Menü verwenden danach dieselbe
   Geräte-PIN. Die Fehlversuche werden gemeinsam gezählt.

Unter **Use a custom start URL** lässt sich bei Bedarf eine eigene
freigegebene Webseite hinterlegen. [CMS-Verbindung und erste Auslieferung](../server/CMS-AGENT.md)

Im Browser beendet **Sign out** oben in der PLAYER Config die Sitzung.
Direkt am Display sperrt **Back to playback** die Config und startet die
eingerichtete Ausspielung. Mit der Geräte-PIN sind Demo, Scrollen, Screenshots und die von Android gemeldeten Anzeigemodi verfügbar. Im Browser zeigt **Take screenshot** die aktuelle Wiedergabe. Nach sieben Tipps öffnet **Show last playback image** das letzte Bild vor dem Wechsel in die lokale Konfiguration, sofern eine Aufnahme verfügbar ist.

**Unlock admin settings** öffnet die Passwortabfrage für Gerätename, Start-URL und PIN. **Unlock** gibt die Einstellungen für maximal zehn Minuten frei. Mit **Lock admin settings** lässt sich die Freigabe vorzeitig beenden. Die Geräte-ID bleibt nach der Einrichtung fest. Der Zertifikatsimport setzt ein passendes Standortprofil und die freigegebene Import-APK voraus.

Im PLAYER-LAN und über WireGuard öffnet **Open PLAYER Config** die Box
über den SERVER in einem neuen Tab. Der Link verwendet denselben SERVER-Namen wie die
SERVER-Config und einen Pfad wie `/1002/config/`. Von dort geht es
zur HTTPS-Anmeldung auf Port 8443. Das funktioniert auch bei abgezogenem
HDMI-Kabel. Der Einrichtungsrechner benötigt das Standortzertifikat einmal
pro SERVER. Auf dem Mac den
[Wartungszugang mit Safari einrichten](../server/FERNWARTUNG.md#open-server-config-over-wireguard).
Für den manuellen Direktzugriff auf die PLAYER-IP wird die geprüfte
Büro-CA `office-ca.crt` benötigt. Im Webinterface stehen Testbild,
Ausspielung starten und Seite neu laden zur Verfügung.
[Apple-Anleitung zum Zertifikatsvertrauen](https://support.apple.com/en-euro/guide/keychain-access/kyca11871/mac)

Während das Webinterface eine Aktion verarbeitet, sind die Formulare kurz gesperrt.
Die PLAYER-Config prüft bei jedem Schreibzugriff die PLAYER-Sitzung und die
Herkunft des HTTPS-Formulars. Die Anmeldung an der SERVER-Config gilt für
SERVER-Einstellungen wie Webseitenfreigaben und Live-Datenquellen. Geräteoptionen
speicherst du in der PLAYER-Config nach der Anmeldung mit der Geräte-PIN.
Wenn ein Browser dieselbe Anfrage wiederholt, führt der PLAYER die Aktion nur einmal aus.
Nach dem Absenden lädt der Browser die Einstellungen neu. Die Rückmeldung erscheint einmalig.
Beim Aktualisieren der Browserseite wird das Formular nicht erneut gesendet.

Unter **Anzeige** zeigt **Aktives Signal** die laufende Ausgabeauflösung
und Bildwiederholrate.
Die Auswahl basiert auf den Modi, die Android für das aktuelle Display meldet.
Im Webinterface **Auflösung** und **Bildwiederholrate** auswählen und
**Übernehmen** drücken. Android kann den gewünschten Modus ablehnen. In diesem
Fall stellt der PLAYER die vorherige Einstellung wieder her. Über
**Automatisch** lässt sich die Ausgabe jederzeit wieder Android überlassen.
Lokal ist dieselbe Auswahl unter **Wartung → Anzeige** verfügbar, auch auf
Geräten ohne Geräteverwaltung. Bei nur einem gemeldeten Modus zeigt die App
den aktuellen Wert an. Die geräteweite **Systemrotation** im Webinterface
setzt Geräteverwaltung und die beim Büro-Setup erteilte Android-Freigabe voraus.

Die Liste enthält die vom Android-Ausgabetreiber freigegebenen Modi für den
angeschlossenen Bildschirm. Das Datenblatt des Monitors kann zusätzliche
Auflösungen nennen. Unter **Webseite** ist **Seite scrollen erlauben**
standardmäßig aktiv. Browserzoom bleibt gesperrt.

Die Büro-CA für das PLAYER-Webinterface und die CA der Start-URL können
verschieden sein. Für Ausspielungen mit Standort-CA muss Android dieser
weiterhin vertrauen.

#### Einrichtung per Ethernet am S89L

Der S89L nimmt nach dem Einschalten von **USB debugging** auch ADB-Verbindungen
über Ethernet an. Im Bürotest lief das über ein Ethernet-Kabel direkt am Mac.
Beide Geräte brauchen erreichbare IPv4-Adressen im selben Netz. Bei einer
direkten Verbindung kann die macOS-Internetfreigabe der Box eine Adresse geben.

1. Die IPv4-Adresse der Box unter **Settings → Device Preferences → About → Status** ablesen.
2. Den Starter mit `--adb-address <IPv4-Adresse>` aufrufen. Beispiel für macOS:

   ```sh
   ./Player\ einrichten.command --adb-address 192.168.2.3
   ```

3. **Allow USB debugging?** auf der Box bestätigen und am Rechner Enter
   drücken. Android verwendet dieselbe Meldung auch für Ethernet. Danach
   läuft der Assistent mit der signierten APK und dem Büroprofil weiter.

#### Erststart auf einem neuen Einrichtungsrechner

| Betriebssystem | Assistent | Was beim Erststart benötigt wird |
|---|---|---|
| Windows 11 | `setup-player.cmd` doppelklicken | Der Starter richtet bei Bedarf den OpenSSH-Client, Python und OpenSSL ein. Fehlendes ADB lädt er von Google. Windows fragt bei Bedarf nach der Installationsfreigabe. |
| Ubuntu | Im Terminal `sh setup-player.sh` | Fehlende Pakete installiert der Starter über APT. Die Ubuntu-Pakete für ADB und USB-Geräteregeln müssen in den Paketquellen verfügbar sein. |
| macOS | `Player einrichten.command` doppelklicken | Python 3.9 oder neuer muss verfügbar sein. OpenSSH und OpenSSL werden auf Verfügbarkeit geprüft. Fehlendes ADB lädt der Starter von Google. |

Der Ordner `player` muss die signierte APK unter `releases` enthalten.
Der Assistent prüft jede Installation erneut gegen den freigegebenen
SHA-256-Wert. Hat sich die APK geändert, fragt der Starter den Hash aus
der neuen Freigabe ab. Bei automatisierter Einrichtung den Hash mit
`--apk-sha256` übergeben. Mit `--verify-only` kann der
Einstellungslink später ohne Änderung an der Box geprüft werden. Bei
mehreren registrierten Boxen zusätzlich `--address IP-DER-BOX` angeben. Die SSH-Verbindung zur Registrierung
verwendet den bereits verifizierten und hinterlegten SERVER-Hostschlüssel.
Ein Android Studio oder bereits eingerichtet gewesener Mac ist für den Ablauf
über ADB nicht erforderlich. Um die Werkzeuge vor dem Anschließen der Box
zu prüfen, den jeweiligen Starter im Terminal mit `--check-host` ausführen.
Unter Windows bei Bedarf im Geräte-Manager den vom Hersteller vorgesehenen
USB-Treiber installieren oder autorisiertes ADB über WLAN verwenden.
[Android Platform Tools](https://developer.android.com/tools/releases/platform-tools) · [Android-USB-Treiber für Windows](https://developer.android.com/studio/run/oem-usb)

Der Büroassistent bereitet Gerätebenennung und Hintergrund vor. Vor der
Einrichtung heißt die Box **fluxo PLAYER**. Danach folgt der Android-Name
der Geräte-ID, etwa **fluxo-5873**. Hierfür erteilt der Assistent der
verwalteten App einmal per ADB die Android-Berechtigung für Gerätename und
Systemrotation. Bei bereits eingerichteten Boxen den Büroassistenten mit
der neuen APK erneut ausführen, um diese Freigabe zu ergänzen. Zum Branding
des S89L gehört der petrolfarbene Android-Hintergrund mit fluxo-Logo.
Der PLAYER erzeugt ihn passend zur aktuellen Hoch- oder Querformatausrichtung.
Der Launcher muss Android-Hintergrundbilder unterstützen, damit er ihn anzeigt.

#### Abnahme für den Betrieb nach Stromausfall

1. Am Orbsmart die Stromwiederkehr auf **Power on** stellen und unter
   **Autorun apps** den fluxo PLAYER auswählen. Einen vorgesehenen
   Abschalttimer und konkurrierenden Video-Autoplay während der Einrichtung
   deaktivieren. Die Bezeichnungen hängen von der Firmware ab.
   [Orbsmart-Anleitung zur Stromwiederkehr und zum App-Autostart](https://www.orbsmart.de/en/produkte/orbsmart-ds-player/)
2. Die freigegebene Ausspielung am Standortserver aktivieren. Die dazugehörige
   HTTPS-Start-URL am PLAYER speichern und die zugewiesene Seite am Bildschirm
   prüfen. Auf einem verwalteten Gerät darf der Start keine Android-Entsperrung
   erfordern.
3. WAN trennen, beide Geräte stromlos machen und wieder einschalten. Einmal
   den SERVER zuerst starten und einmal den PLAYER zuerst. Die zugewiesene
   Ausspielung muss jeweils ohne Klick oder PIN erscheinen. Prüfen, dass der
   Bildschirm bei Stromwiederkehr ebenfalls selbständig ein Bild zeigt.
4. Bei laufender Ausspielung das PLAYER-LAN kurz trennen und wieder verbinden.
   Die Anzeige muss sich automatisch erholen. Bei unerreichbarer Startseite
   bleibt die Meldung während der automatischen Versuche sichtbar. **Retry playback**
   prüft die Webseitenfreigabe und startet den nächsten Versuch sofort.
   Erst nach erfolgreichem Laden erscheint die Seite. **Open PLAYER Config** soll sich wieder öffnen lassen.
   Die Prüfung mit den Versionen und dem tatsächlichen Standortaufbau festhalten.

Der Büroassistent kann vor der Übergabe die aktive Inhaltsversion, den
aktuellen PLAYER-Kontakt und die HTTPS-Einstellungen direkt aus dem PLAYER-LAN
prüfen. Die Bildschirmprobe bleibt Teil der Abnahme. Beispiel mit der zuvor
verifizierten Standort-CA und abgezogenem WAN:

```sh
python3 setup-player.py --handover-check \
  --status-url https://fluxo-1001.local/config/ --site-ca /pfad/fluxo-1001-ca.crt
```

Bei der Abfrage das SERVER-Webpasswort eingeben. Bei mehreren PLAYER `--address IP-DER-BOX` ergänzen.

#### Erster Test am Orbsmart S89L

1. Auf der Statusseite den neuen PLAYER öffnen und über **Testbild anzeigen**
   die Anzeige am Monitor prüfen.
2. Mit einer Test-ID und einer erreichbaren HTTPS-Testseite einrichten.
   Danach prüfen, ob der Android-Name der ID folgt und dieselbe Geräte-PIN
   das Webinterface und das lokale Menü öffnet. Dort **PLAYER beenden**
   wählen und den Hintergrund auf der Android-Startoberfläche prüfen.
3. Die Box neu starten. Die Ausspielung muss automatisch wieder anlaufen.
   Bei abgezogenem HDMI-Kabel prüfen, ob das Webinterface erreichbar bleibt.
   Für den Betrieb **USB debugging** deaktivieren. Unter **USB Mode** die Option **Host** wählen,
   wenn die OTG-Buchse später für einen USB-Stick oder Touchscreen verwendet wird.

#### Manuelle Einrichtung am Mac

Für diesen Ablauf muss der Mac bereits per ADB autorisiert sein. `adb devices`
muss den Orbsmart als `device` führen. Bei `unauthorized` ist zunächst die
Bestätigung am Android-Gerät nötig. Auf einer frischen Box ohne autorisierten
Zugang ist dafür ein funktionierendes Display oder eine vom Hersteller
bereitgestellte Vorprovisionierung erforderlich. [Android Debug Bridge](https://developer.android.com/tools/adb)

Auf einer dedizierten Box ohne bestehende Geräteverwaltung die signierte
Release-APK installieren und die App als Device Owner einrichten. `SERIAL`
steht für die zuvor geprüfte Kennung des Orbsmart.

```sh
adb -s SERIAL install -r fluxo-player.apk
adb -s SERIAL shell dpm set-device-owner systems.fluxo.player/.FluxoDeviceAdmin
adb -s SERIAL shell am start -n systems.fluxo.player/.PlayerActivity
scrcpy -s SERIAL --no-audio
```

In der Spiegelung am Mac das lokale Setup mit ID, Start-URL und PIN
abschließen. Nach dem Neustart `adb -s SERIAL shell dumpsys activity activities`
prüfen. Es muss `mLockTaskModeState=LOCKED` melden und die App muss ohne
Eingriff gestartet sein. Danach im PLAYER-LAN am fluxo SERVER die
Statusseite prüfen und den Test mit abgezogenem HDMI-Kabel wiederholen.
Den Orbsmart für den späteren Betrieb mit deaktiviertem Debugging
übergeben. [scrcpy für macOS](https://github.com/Genymobile/scrcpy/blob/master/doc/macos.md)

### Ausspielung ohne Geräteverwaltung

Die App startet im Vollbild, sobald sie geöffnet wird. Android-Navigation und Deinstallation bleiben verfügbar. Seit Android 10 kann eine gewöhnliche App nach der Boot-Meldung ihre Oberfläche grundsätzlich nur in den vom Betriebssystem erlaubten Fällen in den Vordergrund holen. Auf dem Orbsmart DS PLAYER S89L kann die Firmware laut Hersteller eine ausgewählte App automatisch starten. In den App-Einstellungen der Box dazu fluxo PLAYER für den App-Autostart auswählen. Der Start und die Sperre von Home, App-Übersicht und Schnelleinstellungen sind auf der jeweiligen Firmware separat zu prüfen. [Android-Dokumentation zum Start aus dem Hintergrund](https://developer.android.com/guide/components/activities/secure-bal) · [Orbsmart S89L und App-Autostart](https://www.orbsmart.de/en/produkte/orbsmart-ds-player/)

### Unbeaufsichtigter Dauerbetrieb

| Funktion | Verhalten |
|---|---|
| Android-Standby und TV-Ambient-Modus | Der PLAYER hält das Display während der Wiedergabe, beim Laden und bei Wiedergabefehlern wach. Im verwalteten Kiosk gilt das auch in den Einstellungen und in Dialogen. |
| Geräteweite Einstellung am Strom | Als Device Owner aktiviert der PLAYER Androids Wachhalten am Netzteil, USB-Ladegerät, drahtlosen Ladegerät oder Dock. Beim PIN-geschützten Beenden stellt er den vorherigen Android-Wert wieder her. Das PIN-Menü zeigt, ob die geräteweite Einstellung aktiv ist. |
| Sperrbildschirm und Systemoberfläche | Als Device Owner deaktiviert fluxo PLAYER per Lock Task Home, die App-Übersicht, Uhrzeit und Benachrichtigungsleiste. Die Sperre gilt während Wiedergabe, Ladefehlern und im PIN-Menü. **PLAYER beenden** im PIN-Menü gibt die Android-Oberfläche frei. Für den unbeaufsichtigten Neustart muss das Gerät ohne manuelle Android-Entsperrung bis zur Boot-Meldung kommen. |
| Eingaben in der Wiedergabe | Browserzoom, Verschieben der Ausspielfläche, Vor und Zurück, Neuladen und Mediensteuerung über Hardwaretasten sind gesperrt. Touch, Richtungstasten und OK können die Webseite bedienen. Beim Wischen über Text und langen Drücken auf Bilder oder Links bleiben Auswahl, Ziehen und Kontextmenü in der Wiedergabe gesperrt. Scrollbare Bereiche im Inhalt und von der Webseite gesteuerte Animationen bleiben nutzbar. Langes Zurück öffnet die PIN-Abfrage. |
| Lautstärke und Power | fluxo PLAYER fängt Lauter, Leiser und Stumm im verwalteten Kiosk bis zur PIN-Freigabe ab, sofern Android die Tasten an die App weitergibt. Lock Task sperrt das Android-Ausschaltmenü. Kurzer Power-Druck, Infrarot und HDMI-CEC können von Firmware oder Bildschirm verarbeitet werden und sind an der Installation zu prüfen. |
| Wiederanlauf | Als Device Owner kehrt der PLAYER nach Android-Start und APK-Update zur gespeicherten Start-URL zurück. Nach einem vorübergehenden Verbindungsfehler versucht die App die Ausspielung erneut. |
| Externer Bildschirm und Stromverlust | Am Zielgerät den Hardware-Autostart nach Stromzufuhr prüfen. Am Display den eigenen Abschalttimer, Energiesparmodus bei fehlendem Signal und gegebenenfalls HDMI-CEC prüfen. Diese Funktionen gehören zur Box-Firmware oder zum Bildschirm. |

Für die Abnahme auf der Zielfirmware von oben und unten ins Bild wischen, Home, App-Übersicht und Zurück im Kiosk prüfen und den PIN-Ausstieg testen. Dazu Standby mit kurzem Android-Bildschirmtimeout und Wiederanlauf nach APK-Update und einem echten Stromausfall prüfen. Die Ausspielung auch mindestens über den längsten am Display eingestellten Inaktivitätszeitraum laufen lassen. Vor dem Entfernen der Geräteverwaltung den PLAYER über das PIN-Menü beenden.

[Android-Dokumentation zu Lock Task](https://developer.android.com/work/dpc/dedicated-devices/lock-task-mode) · [Display wach halten](https://developer.android.com/develop/background-work/background-tasks/awake/screen-on) · [Geräteweite Android-Einstellungen](https://developer.android.com/reference/android/app/admin/DevicePolicyManager#setGlobalSetting(android.content.ComponentName,java.lang.String,java.lang.String))

## CMS und Betrieb

Für die lokale Kontaktprüfung meldet der PLAYER ab 0.1.24 seine Geräte-ID an einen unterstützten fluxo SERVER im selben LAN. Die Statusseite des SERVERS zeigt den Zeitpunkt der letzten Meldung. Voraussetzung sind eine gespeicherte HTTPS-Start-URL und eine auf dem PLAYER vertrauenswürdige Standort-CA. Auf SERVER ohne Kontakt-Endpunkt läuft die Ausspielung wie gewohnt.

Der SERVER meldet eingerichtete PLAYER und ihre laufende CMS-Version. Für die Zuweisung und Auslieferung gilt der [CMS-Ablauf](../server/CMS-AGENT.md). Der [PLAYER-Plan](../.cursor/plans/fluxo-player.plan.md) enthält den Paketabgleich, die Zertifikatsumstellung und die Abnahme auf der Box.
