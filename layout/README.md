# Fluxo Player für Android

Dieses Gradle-Projekt enthält die Android-App für den Fluxo Player. Die Test-APK ist für Android 9 und neuer gebaut. Sie nutzt die Chromium-basierte Android System WebView mit Hardwarebeschleunigung. Telefon, Tablet und TV verwenden dieselbe APK. Welche Auflösungen und Codecs flüssig laufen, hängt vom Gerät, dem WebView-Anbieter und dem konkreten Inhalt ab.

## Bauen und installieren

Die [Debug-APK 0.1.4](releases/fluxo-player-0.1.4-debug.apk) liegt als
installierbarer Teststand im Repository.

Android Studio verwenden oder JDK 17 oder neuer, Android SDK 36, Build Tools 35.0.0 und Platform Tools bereitstellen. `JAVA_HOME` und `ANDROID_HOME` auf deren Installationspfade setzen.

```sh
./gradlew :app:assembleDebug :app:lintDebug
adb devices
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

Für die USB-Installation das Gerät entsperren, USB-Debugging aktivieren und den Mac am Gerät bestätigen. Die Debug-App trägt die Android-Paketkennung `systems.fluxo.player.debug`. Eine bereits installierte Fluxo-Produktiv-App behält ihre eigene Paketkennung und Daten.

## Release als Download bereitstellen

Für die Auslieferung die Release-APK mit dem verwalteten Fluxo-Signaturschlüssel signieren. Paketkennung und Signaturidentität bleiben über Updates hinweg gleich. Die Downloadseite führt die freigegebene Version, Android-Mindestversion und SHA-256-Prüfsumme. Sie verlinkt auf die versionierte APK und kann zusätzlich einen festen Link zur jeweils freigegebenen Version anbieten.

Zur Einrichtung den HTTPS-Link im Browser des Players öffnen, herunterladen und im Android-Paketinstaller bestätigen. Android kann vorher die Freigabe zur Installation aus dieser Quelle verlangen. In einem bereits isolierten Player-LAN muss die APK lokal erreichbar sein oder vorher auf das Gerät übertragen werden. Die Installation und die Freigabe für den verwalteten Kiosk sind zwei Einrichtungsschritte.

[App-Verteilung über eine Website](https://developer.android.com/distribute/marketing-tools/alternative-distribution) · [Android-App-Signierung](https://developer.android.com/studio/publish/app-signing)

## Am Gerät ausprobieren

1. **Demo abspielen** zeigt eine Canvas-Animation über einem eingebauten 1080p-H.264-Video. Die weiße Linie markiert den Bildrand. Die gestrichelte Linie liegt fünf Prozent innen. Der Android-Ausgabemodus steht in physischen Pixeln darunter, zusammen mit der aktuellen Browserfläche in CSS-Pixeln. Sind die äußeren Linien angeschnitten, den Bildausschnitt am Display prüfen. Die Demo funktioniert auch ohne Internet und passt sich an Hoch- und Querformat an. Über Zurück gelangt man wieder zur Einrichtung.
2. Für einen eigenen Test die vierstellige Player-ID, optional einen Anzeigenamen, eine vollständige HTTPS-Start-URL und eine Geräte-PIN hinterlegen. Die Adresse wird erst nach erfolgreichem Laden gespeichert. Das Gerätelabel kann später geändert werden. Die zugewiesene ID bleibt gleich.
3. Während der Wiedergabe **dreimal rasch Zurück** auf der Fernbedienung drücken oder **siebenmal rasch oben rechts** tippen. Dadurch öffnet sich die PIN-Abfrage. Ist ein HTML-Video selbst im Vollbild, beendet Zurück erst dessen Vollbild. Anschließend die Folge für die PIN-Abfrage eingeben.
4. **Server-Zertifikat** öffnet die Anleitung zur Installation der Standort-CA vom USB-Stick und prüft nach Eingabe der Start-URL TLS und den Fluxo-Statusdienst am selben Host. Für den Test die CA im Android-System installieren. Die Debug-App berücksichtigt Android-Nutzer-CAs bei der normalen Zertifikatsprüfung. Der Name in der URL muss im Zertifikat stehen. Den geräteabhängigen USB-Import und die Verwaltung des Vertrauensspeichers beschreibt der [Player-Plan](../.cursor/plans/fluxo-player.plan.md#3-kopplung-und-zertifikate).

Im PIN-Menü steht die APK-Version direkt oberhalb der Player-ID. Hier lassen sich Label und Start-URL ändern oder die Seite beziehungsweise die Ausspielung neu starten. **Screenshot anzeigen** nimmt die Ausspielung auf und zeigt sie im Player-Menü an. Android-Gerätedaten, WebView, Ausgabemodus und der Hinweis zum Anbieter stehen weiter unten. **Player beenden** erscheint erst nach erfolgreicher PIN-Eingabe und verlangt eine Bestätigung. Während der Ausspielung bleibt die Oberfläche frei von App-Steuerelementen. Die Geräte-PIN wird vor der Übergabe gesetzt und bei einer Änderung im Team-Tresor aktualisiert. Der PIN-Wert gehört weder in den Quellcode noch in diese Anleitung.

## Verwalteter Kioskmodus

Auf gewöhnlich installierten Telefonen und Tablets startet die App im Vollbild. Für den geschützten Dauerbetrieb muss Android die App für **Lock Task** freigeben. Die App kann auf einem blanken dedizierten Gerät selbst der Device Owner sein. Bestehende Geräteverwaltung kann die App stattdessen für Lock Task zulassen. Der Status steht im PIN-Menü.

Für ein eigens vorbereitetes Testgerät ohne Benutzerkonten die Debug-APK installieren und die Verwaltung einrichten. Dieser Schritt gehört auf ein freigegebenes dediziertes Gerät oder einen Wegwerf-Emulator. Auf einem regulär genutzten Telefon reicht der Vollbildtest.

```sh
adb shell dpm set-device-owner systems.fluxo.player.debug/systems.fluxo.player.FluxoDeviceAdmin
```

Danach die App öffnen und den Player einrichten. Nach der Einrichtung aktiviert die App Lock Task automatisch, wenn Android es erlaubt. Wenn der Player selbst Device Owner ist, startet er nach der Android-Boot-Meldung und nach einem APK-Update wieder und fordert einen eingeschalteten Bildschirm an. Bei externer Verwaltung oder Herstellerautostart wird der automatische Start dort eingerichtet.

### Unbeaufsichtigter Dauerbetrieb

| Funktion | Verhalten |
|---|---|
| Android-Standby und TV-Ambient-Modus | Der Player hält das Display während der Wiedergabe, beim Laden und bei Wiedergabefehlern wach. Im verwalteten Kiosk gilt das auch in den Einstellungen und in Dialogen. |
| Geräteweite Einstellung am Strom | Als Device Owner aktiviert der Player Androids Wachhalten am Netzteil, USB-Ladegerät, drahtlosen Ladegerät oder Dock. Beim PIN-geschützten Beenden stellt er den vorherigen Android-Wert wieder her. Das PIN-Menü zeigt, ob die geräteweite Einstellung aktiv ist. |
| Sperrbildschirm und Systemoberfläche | Lock Task blendet die Systemfunktionen aus, die Android im Kiosk sperren kann. Für unbeaufsichtigten Start nach einem Neustart muss das bereitgestellte Gerät ohne manuelle Android-Entsperrung bis zur Boot-Meldung kommen. Die PIN der Player-App bleibt aktiv. |
| Wiederanlauf | Android-Start und APK-Update führen zurück zur gespeicherten Start-URL. Nach einem vorübergehenden Verbindungsfehler versucht die App die Ausspielung erneut. |
| Externer Bildschirm und Stromverlust | Am Zielgerät den Hardware-Autostart nach Stromzufuhr prüfen. Am Display den eigenen Abschalttimer, Energiesparmodus bei fehlendem Signal und gegebenenfalls HDMI-CEC prüfen. Diese Funktionen gehören zur Box-Firmware oder zum Bildschirm. |

Für die Abnahme Home und Zurück im Kiosk, PIN-Ausstieg, Standby mit kurzem Android-Bildschirmtimeout, Wiederanlauf nach APK-Update und nach einem echten Stromausfall testen. Dazu die Ausspielung auch mindestens über den längsten am Display eingestellten Inaktivitätszeitraum laufen lassen. Vor dem Entfernen der Geräteverwaltung den Player über das PIN-Menü beenden.

[Android-Dokumentation zu Lock Task](https://developer.android.com/work/dpc/dedicated-devices/lock-task-mode) · [Display wach halten](https://developer.android.com/develop/background-work/background-tasks/awake/screen-on) · [Geräteweite Android-Einstellungen](https://developer.android.com/reference/android/app/admin/DevicePolicyManager#setGlobalSetting(android.content.ComponentName,java.lang.String,java.lang.String))

## CMS und Betrieb

Die manuell konfigurierte Ausspielung und die lokalen Gerätedaten sind in dieser APK verfügbar. Die geplante Registrierung, Telemetrie und Fernsteuerung sind in [CMS-INTEGRATION.md](CMS-INTEGRATION.md) beschrieben. Der [Player-Plan](../.cursor/plans/fluxo-player.plan.md) enthält den Paketabgleich, die Zertifikatsumstellung und die Abnahme auf der Box.
