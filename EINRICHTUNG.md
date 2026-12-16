# Fluxo im Büro einrichten

Im vorbereiteten Mac-Ordner **Fluxo einrichten.command** öffnen. Für einen Standort zuerst den SERVER einrichten. Der Ubuntu-Player lässt sich schon ohne Server testen.

## 1. Gerät vorbereiten

- Vierstellige ID im Geräteverzeichnis reservieren, Etikett prüfen und Namen wählen. Server und Player bekommen eigene IDs, zum Beispiel `fluxo-1001` und `fluxo-1002`.
- Nur das Zielgerät anschließen. Für die Ersteinrichtung ein getrenntes Netz verwenden. Bei einer Direktverbindung am Mac die Internetfreigabe ausschließlich für diesen Ethernet-Adapter aktivieren.
- Für Linux den persönlichen SSH-Schlüssel bereithalten. Den privaten Teil auf dem eigenen Rechner belassen. Passbolt auf einem privaten Bildschirm öffnen.

## 2. Den richtigen Einstieg wählen

| Gerät | Start im Mac-Menü | Wenn das System schon läuft |
|---|---|---|
| SERVER | **3 → 2** für Debian 13 Core über USB | **3 → 3** für frisches Debian mit aktivem Werkzugang `pi`. WAN an den Mac, LAN frei lassen. |
| PLAYER mit Ubuntu | **1 → 2** für das unterstützte Armbian-Layout über USB | **1 → 3** für frisches Ubuntu auf der eMMC. **1 → W** nach Einrichtung des Wartungskontos. **1 → 4** für eine reine Prüfung. |
| Android-Gerät | **2** für die freigegebene APK auf vorhandenem Android | USB-Debugging für den Einrichtungsrechner autorisieren. CERT nur mit passender Standort-APK auf dem PLAYER aktivieren. |

**USB-Neuinstallation ersetzt das bisherige System.** Nur für einen bewussten Systemwechsel oder die Erstinstallation wählen. Die Geräte benötigen unterschiedliche Images, Kabel und Tasten. Beim PLAYER muss der Assistent die vorhandene Armbian-Partitionierung erkennen und die Sicherung prüfen. Leere Geräte und das Android-Werkslayout sind für diesen Weg noch nicht freigegeben. Die Sicherung enthält private Daten. Die Rücksicherung auf Ersatzhardware steht aus.

## 3. Zugang anlegen

| Schritt | SERVER | PLAYER mit Ubuntu |
|---|---|---|
| Erstzugang | Am WAN-Anschluss über `pi` mit dem Werkspasswort `pi` | Über LAN als `root` mit dem Armbian-Startpasswort `1234` |
| ID und Name | Vier Ziffern und optionaler Name im Server-Assistenten | Vier Ziffern und optionaler Name im Mac-Assistenten |
| Wartung | Passwortvorschlag auf Wunsch anzeigen, Passwort zweimal eingeben, öffentlichen Schlüssel einfügen | **Enter** schlägt Passwort und achtstellige PIN vor. **E** erlaubt eigene Eingaben. Der Mac übernimmt den öffentlichen Schlüssel. |
| Zugang prüfen | In einem zweiten Terminal Anmeldung mit Schlüssel und sudo testen. Erst nach der Erfolgsmeldung bestätigen. | Der Assistent prüft Schlüssel und sudo vor und nach der SSH-Umstellung. Danach sperrt er das Root-Passwort. |
| Webzugang | Eigenes Passwort für **Server Config** bei der ersten Einrichtung sichern | **Player-PIN** mit 6 bis 10 Ziffern für **Player Config**. Im PLAYER-Menü **6** wählen und den lokalen Link öffnen. |

In Passbolt unter der jeweiligen Geräte-ID das Wartungspasswort für Konsole und sudo und den separaten Webzugang sichern. Ins Geräteverzeichnis gehören nur Tresorverweis und öffentliche Geräteangaben. Keine Passwörter, PINs, privaten Schlüssel, Kopplungslinks oder temporären Anmeldelinks eintragen.

**Android mit SERVER** benötigt das Office-Profil des Standorts. Den Einrichtungscode des Assistenten für die Ersteinrichtung verwenden. Am Gerät ID, Namen und PIN setzen und die manuelle Start-URL leer lassen. PIN in Passbolt sichern. Für CERT die zum SERVER passende Standort-APK auswählen. USB-Debugging nach der Abnahme deaktivieren.

**Android ohne SERVER** über Menü **4** oder `setup-player.sh --standalone` bzw. `setup-player.cmd --standalone` installieren. Genau ein freigegebenes USB-Gerät anschließen. ID, PIN und externe HTTPS-Adresse am Gerät eintragen. Diese Installation hat keine SERVER-Netztrennung, kein verwaltetes VPN, keinen Device Owner und keine direkte CMS-Kopplung. USB-Debugging danach deaktivieren.

## 4. Standort verbinden und prüfen

- **SERVER** – Netzwerk und WireGuard prüfen. Server Config öffnen und die CMS-Verbindung herstellen. Die kopierbare Übergabe enthält unter anderem den öffentlichen SSH-Fingerabdruck und den SHA-256-Fingerabdruck der Standort-CA. Später über `sudo fluxo-server handover` wieder anzeigen.
- **PLAYER mit Ubuntu** – Nach dem Neustart LAN und Strom angeschlossen lassen. Die Geräteübergabe erscheint nach den technischen Prüfungen. Bei Bedarf mit **4** wiederholen. Über **5** den SERVER bestätigen und den Fingerabdruck abgleichen. Bei manueller Nachinstallation über **6** mit der PIN anmelden und die öffentliche CA importieren. Alternativ die CERT-Taste am laufenden Gerät mit vorbereitetem Stick verwenden. **Der USB-Export am SERVER löscht den Stick.**
- **Android** – Die Verbindung über den SERVER, die Seitenzuweisung im CMS und den tatsächlichen Inhalt prüfen. Beim Veröffentlichen entsteht eine Version für den gesamten Server.

Im PLAYER-Setup die HTTPS-Startseite eingeben. Enter öffnet bei der Ersteinrichtung die lokale Einrichtung. Später unter **6 → Device settings** die Start-URL ändern. **Display → Show mouse pointer** ein- und ausschalten. Am Touchscreen siebenmal auf dieselbe Stelle tippen und mit der Geräte-PIN anmelden. Dafür ist keine SERVER-Verbindung nötig. Bei älteren eingerichteten Ubuntu-Geräten zuerst **U** im [PLAYER-Assistenten](player/r1/EINRICHTUNG.md) wählen. Der laufende Dienst bestätigt noch kein sichtbares Bild. Am Monitor zweimal Start, Touch-Scrollen, Kapitelwahl und Film prüfen. Die vollständige Standortabnahme einschließlich Ausfalltest steht noch aus.

### Werksfreigabe für neue Standorte und Ersatzgeräte

Ab SERVER 0.1.62, Ubuntu PLAYER 0.1.9 und Android 0.1.70. Fluxo bereitet die Geräte vor. Der Kunde verbindet nur LAN am PLAYER-Netz des SERVER, HDMI und Strom. Es ist keine Freigabe am Bildschirm nötig.

**Einmalig in der Werkstatt**

1. Der öffentliche Werksschlüssel ist Teil des SERVER-Pakets im Signage-Repository. Ab 0.1.63 richtet das Setup ihn auf neuen isolierten SERVERN automatisch ein. Keine Datei im Kundenprojekt ablegen. Der verschlüsselte private Schlüssel bleibt im Teamordner, das Passwort in Passbolt. Für Software-Updates gilt ein eigener Schlüssel.
2. Nur bei der Migration eines Bestandsstandorts die öffentliche Datei `fluxo-assignment.pub` über den geprüften Wartungszugang übertragen. SHA-256 mit der Werkstatt abgleichen. OpenSSL 3 ist erforderlich. Auf Windows Python mit `py -3` starten.
3. Bestehende Standorte zuerst inventarisieren. Vor der Umstellung alle bisherigen PLAYER online bringen und IDs sowie Zertifikate prüfen. Erst dann `sudo fluxo-server trust-assignment-key /pfad/fluxo-assignment.pub --adopt` ausführen. Fehlt ein registrierter PLAYER, bricht der Import ab. Bei einem bereits defekten Altgerät zuerst die bisherige Zuordnung anhand der Inventarliste prüfen und gezielt entfernen. Ein Update allein stellt einen Altstandort nicht um.

**Jeder PLAYER**

1. Neue vierstellige ID vergeben und PIN in Passbolt sichern. Keine manuelle Start-URL setzen. Unter Ubuntu übernimmt **5** die öffentliche Standort-CA über die geprüfte SSH-Verbindung und zeigt den SHA-256-Wert des PLAYER. Android mit eigenem Office-Profil und passender Standort-APK vorbereiten. Die CA für die Wiedergabe in der Werkstatt prüfen und ggf. importieren. Die App muss die richtige Standort-CA auch für die Wiedergabe kennen. Keine Geräteprofile klonen.
2. Am Mac im Hauptmenü **5 · Werkstatt** wählen. Alternativ auf dem Werkstattrechner `python3 server/assign-screen.py --key /sicher/fluxo-assignment.pem` starten. SERVER-ID, neue PLAYER-ID und den PLAYER-Fingerabdruck aus dem Setup angeben. Für Ersatz die alte ID zum Sperren angeben. Sonst das Feld leer lassen. Den angezeigten SERVER und seine CA vor der Signatur vergleichen. Der SERVER muss zur Übertragung für Fluxo per SSH erreichbar sein. Die private Schlüsseldatei wird nie übertragen.
3. Die alte Freigabe endet bei erfolgreicher Übertragung sofort. Bei einer erneuten Übertragung dieselben Angaben verwenden. Alte IDs bleiben gesperrt. Die Sperre verhindert eine erneute Registrierung, löscht aber keine lokal gespeicherten Inhalte auf einem verlorenen Gerät.
4. Nach Anschluss prüft der SERVER den im TLS-Verbindungsaufbau nachgewiesenen Zertifikatsfingerabdruck gegen die signierte Zuordnung. ID oder DHCP-Name allein genügen nicht. In **Signage → Devices** auf den neuen PLAYER warten. Fluxo wählt **Add player**, weist die Seite zu und veröffentlicht mit **Publish all on this server** alle zugewiesenen Seiten. Bei Ersatz die alte Seitenzuweisung separat prüfen. Die Kopplung überträgt keine Seite.
5. Vor Übergabe Neustart, tatsächlich dargestellte Seite, Offlinebetrieb und CMS-Status prüfen. Bei fehlender Verbindung Standort-CA, Netz, Uhrzeit, ID und Zertifikatsfingerabdruck prüfen. Keine offene Registrierung als Ausweichweg aktivieren.

**Standalone mit DEB oder APK** verwendet eine externe HTTPS-Adresse. Ohne SERVER fehlen die signierte Standortkopplung, die Netztrennung, die Gateway-Regeln und das verwaltete VPN. Eine externe URL richtet keine CMS-Geräteverwaltung ein. Lokale Verwaltung nur im vertrauenswürdigen Netz betreiben. Die Signatur der Software bleibt unabhängig davon erforderlich.

### Bestandsstandorte ohne Werksfreigabe per Code koppeln

1. Nach dem Zertifikatsimport den PLAYER am LAN des SERVER anschließen. Strom und Bildschirm angeschlossen lassen.
2. In **Server Config** oder **CMS → Devices → SERVER** die ID mit dem Etikett vergleichen. Neben **Unverified** auf **Connect** klicken. Die ID wird übernommen. Der DHCP-Name allein bestätigt das Gerät nicht.
3. Die acht Ziffern am PLAYER ablesen und mit **Connect player** bestätigen. Der Code gilt einmalig für zwei Minuten und höchstens fünf Fehlversuche. Währenddessen sind PLAYER-Screenshots gesperrt. Keinen Code fotografieren oder versenden.
   Nach der Bestätigung ist der Code sofort ungültig. Das Formular schließt sich, die Liste aktualisiert sich automatisch und der PLAYER beendet die Codeanzeige nach der Rückmeldung vom SERVER.
4. Nach dem nächsten Statusbericht **Add player** wählen, Seite zuweisen und **Publish all on this server** bestätigen. Das veröffentlicht alle zugewiesenen Seiten des SERVER. Wiedergabe am Monitor prüfen.

Fehlt der Code, zuerst Standortzertifikat, Geräte-ID und Netzwerk prüfen. Alternativ lokal nach sieben Berührungen und PIN **Show code on PLAYER** wählen. Die SSH-Registrierung bleibt für Administratoren über Ubuntu **C** oder Android `--register-via-ssh` verfügbar. Android verwendet im isolierten LAN standardmäßig den Einmalcode.

### Android aktualisieren

Unter macOS und Ubuntu `python3 update-player.py releases/fluxo-player-0.1.71.apk --serial GERÄT` ausführen, unter Windows mit `py -3` beginnen. Android SDK mit adb, aapt2 und apksigner bereithalten. Für Standortgeräte die passende Standortdatei einsetzen. Erst nach erfolgreicher Prüfung mit `--apply` wiederholen. Danach ID, PIN, Startseite und gegebenenfalls CMS-Status prüfen.

### SERVER vom CMS trennen und erneut koppeln

Ab SERVER 0.1.64 mit aktualisiertem CMS den bisherigen Eintrag in Signage behalten.
In Server Config **CMS connection → Disconnect from CMS** wählen und mit dem
Passwort für Server Config bestätigen. Das CMS muss erreichbar sein. Es ersetzt
den bisherigen Zugangsschlüssel. Die Wartungsfreigabe endet. Laufende Wiedergabe,
Versionshistorie und Werksfreigaben bleiben erhalten. Bei unterbrochener Antwort
den Status neu laden und die Trennung gegebenenfalls wiederholen.

Im CMS **Signage → Devices** neu laden, beim selben SERVER **Get connection link**
wählen, den Link in Server Config einfügen und **Connect to CMS** drücken.
Über **Check connection** einen neuen Statusbericht prüfen. Der Wechsel zu einem
anderen Projekt oder SERVER-Eintrag erfordert eine getrennte Inhaltsmigration.

## 5. Nach einer Unterbrechung

- Vor dem Anlegen des Kontos mit dem Einstieg für das bereits installierte System weitermachen. Bei geänderter SSH-Gerätekennung zuerst den Fingerabdruck an der Gerätekonsole prüfen.
- Bei eingerichtetem SERVER den bestätigten Wartungszugang verwenden. Mit `sudo fluxo-server check` prüfen und bei Bedarf `sudo fluxo-server install` fortsetzen. Der Werkzugang ist nach der Absicherung gesperrt.
- Beim PLAYER nach einem Neustart zuerst **4** wählen. Nur bei unvollständiger Einrichtung mit **W** fortsetzen. W installiert den Player erneut und startet den Player neu. ID, Passwort und bestehende PIN bleiben erhalten.
- Internetfreigabe am Mac nach dem Test wieder ausschalten. Für externe Startseiten weiterhin Internet am PLAYER bereitstellen.

Die Einzelheiten stehen in den Anleitungen für [SERVER](server/README.md), [PLAYER mit Ubuntu](player/r1/EINRICHTUNG.md) und [Android](player/README.md).
