# Fluxo im Büro einrichten

Im vorbereiteten Mac-Ordner **Fluxo einrichten.command** öffnen. Für einen Standort zuerst den NanoPi einrichten. Der Ubuntu-Player lässt sich schon ohne Server testen.

## 1. Gerät vorbereiten

- Vierstellige ID im Geräteverzeichnis reservieren, Etikett prüfen und Namen wählen. Server und Player bekommen eigene IDs, zum Beispiel `fluxo-1001` und `fluxo-1002`.
- Nur das Zielgerät anschließen. Für die Ersteinrichtung ein getrenntes Netz verwenden. Bei einer Direktverbindung am Mac die Internetfreigabe ausschließlich für diesen Ethernet-Adapter aktivieren.
- Für Linux den persönlichen SSH-Schlüssel bereithalten. Den privaten Teil auf dem eigenen Rechner belassen. Passbolt auf einem privaten Bildschirm öffnen.

## 2. Den richtigen Einstieg wählen

| Gerät | Start im Mac-Menü | Wenn das System schon läuft |
|---|---|---|
| NanoPi R3S-LTS | **3 → 2** für Debian 13 Core über USB | **3 → 3** für frisches Debian mit aktivem Werkzugang `pi`. WAN an den Mac, LAN frei lassen. |
| R1 V3 mit Ubuntu | **1 → 2** für das unterstützte Armbian-Layout über USB | **1 → 3** für frisches Ubuntu auf der eMMC. **1 → W** nach Einrichtung des Wartungskontos. **1 → 4** für eine reine Prüfung. |
| Android-Gerät | **2** für die freigegebene APK auf vorhandenem Android | USB-Debugging für den Einrichtungsrechner autorisieren. CERT nur mit passender Standort-APK auf dem R1 V3 aktivieren. |

**USB-Neuinstallation ersetzt das bisherige System.** Nur für einen bewussten Systemwechsel oder die Erstinstallation wählen. Die Geräte benötigen unterschiedliche Images, Kabel und Tasten. Beim R1 muss der Assistent die vorhandene Armbian-Partitionierung erkennen und die Sicherung prüfen. Leere Geräte und das Android-Werkslayout sind für diesen Weg noch nicht freigegeben. Die Sicherung enthält private Daten. Die Rücksicherung auf Ersatzhardware steht aus.

## 3. Zugang anlegen

| Schritt | NanoPi | R1 mit Ubuntu |
|---|---|---|
| Erstzugang | Am WAN-Anschluss über `pi` mit dem Werkspasswort `pi` | Über LAN als `root` mit dem Armbian-Startpasswort `1234` |
| ID und Name | Vier Ziffern und optionaler Name im Server-Assistenten | Vier Ziffern und optionaler Name im Mac-Assistenten |
| Wartung | Passwortvorschlag auf Wunsch anzeigen, Passwort zweimal eingeben, öffentlichen Schlüssel einfügen | **Enter** schlägt Passwort und achtstellige PIN vor. **E** erlaubt eigene Eingaben. Der Mac übernimmt den öffentlichen Schlüssel. |
| Zugang prüfen | In einem zweiten Terminal Anmeldung mit Schlüssel und sudo testen. Erst nach der Erfolgsmeldung bestätigen. | Der Assistent prüft Schlüssel und sudo vor und nach der SSH-Umstellung. Danach sperrt er das Root-Passwort. |
| Webzugang | Eigenes Passwort für **Server Config** bei der ersten Einrichtung sichern | **Player-PIN** mit 6 bis 10 Ziffern für **Player Config**. Im R1-Menü **6** wählen und den lokalen Link öffnen. |

In Passbolt unter der jeweiligen Geräte-ID das Wartungspasswort für Konsole und sudo und den separaten Webzugang sichern. Ins Geräteverzeichnis gehören nur Tresorverweis und öffentliche Geräteangaben. Keine Passwörter, PINs, privaten Schlüssel, Kopplungslinks oder temporären Anmeldelinks eintragen.

**Android** verwendet den einmaligen Einrichtungscode des Assistenten. In **Server Config → Player awaiting setup → Open Player Config** ID, Namen und PIN setzen und mit **Save player** bestätigen. Die PIN in Passbolt sichern. Nach der Abnahme USB-Debugging deaktivieren.

## 4. Standort verbinden und prüfen

- **NanoPi** – Netzwerk und WireGuard prüfen. Server Config öffnen und die CMS-Verbindung herstellen. Die kopierbare Übergabe enthält unter anderem den öffentlichen SSH-Fingerabdruck und den SHA-256-Fingerabdruck der Standort-CA. Später über `sudo fluxo-server handover` wieder anzeigen.
- **R1 mit Ubuntu** – Nach dem Neustart LAN und Strom angeschlossen lassen. Die Geräteübergabe erscheint nach den technischen Prüfungen. Bei Bedarf mit **4** wiederholen. Über **5** den NanoPi bestätigen und den Fingerabdruck abgleichen. Über **6** mit der PIN anmelden und die öffentliche CA importieren. Alternativ die CERT-Taste am laufenden Gerät mit vorbereitetem Stick verwenden. **Der USB-Export am NanoPi löscht den Stick.**
- **Android** – Die Verbindung über den NanoPi, die Seitenzuweisung im CMS und den tatsächlichen Inhalt prüfen. Beim Veröffentlichen entsteht eine Version für den gesamten Server.

Im R1-Setup die HTTPS-Startseite eingeben. Enter öffnet bei der Ersteinrichtung die lokale Einrichtung. Für das CMS zunächst den NanoPi über **5** bestätigen, sein Zertifikat importieren und dann **C** wählen. Später unter **6 → Device settings** die Start-URL ändern. **Display → Show mouse pointer** ein- und ausschalten. Am Touchscreen siebenmal auf dieselbe Stelle tippen und mit der Geräte-PIN anmelden. Dafür ist keine NanoPi-Verbindung nötig. Bei älteren eingerichteten Ubuntu-Geräten zuerst **U** im [R1-Assistenten](player/r1/EINRICHTUNG.md) wählen. Der laufende Dienst bestätigt noch kein sichtbares Bild. Am Monitor zweimal Start, Touch-Scrollen, Kapitelwahl und Film prüfen. Die vollständige Standortabnahme einschließlich Ausfalltest steht noch aus.

## 5. Nach einer Unterbrechung

- Vor dem Anlegen des Kontos mit dem Einstieg für das bereits installierte System weitermachen. Bei geänderter SSH-Gerätekennung zuerst den Fingerabdruck an der Gerätekonsole prüfen.
- Bei eingerichtetem NanoPi den bestätigten Wartungszugang verwenden. Mit `sudo fluxo-server check` prüfen und bei Bedarf `sudo fluxo-server install` fortsetzen. Der Werkzugang ist nach der Absicherung gesperrt.
- Beim R1 nach einem Neustart zuerst **4** wählen. Nur bei unvollständiger Einrichtung mit **W** fortsetzen. W installiert den Player erneut und startet den Player neu. ID, Passwort und bestehende PIN bleiben erhalten.
- Internetfreigabe am Mac nach dem Test wieder ausschalten. Für externe Startseiten weiterhin Internet am R1 bereitstellen.

Die Einzelheiten stehen in den Anleitungen für [NanoPi](server/README.md), [R1 mit Ubuntu](player/r1/EINRICHTUNG.md) und [Android](player/README.md).
