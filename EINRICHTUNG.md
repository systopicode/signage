# fluxo im Büro einrichten

Im vorbereiteten Mac-Ordner **Fluxo einrichten.command** öffnen. Für einen Standort zuerst die [Projektfreigabe](#projektfreigaben-für-wartung-und-veröffentlichung) im CMS vorbereiten, dann den SERVER einrichten. Der Ubuntu-PLAYER lässt sich schon ohne SERVER testen.

**Im separaten PLAYER-Paket** zuerst die Plattform wählen. Für Linux im Unterordner player/r1 die EINRICHTUNG.md öffnen, für Android im Ordner `player` die README.md. Die mitgelieferte APK dient der eigenständigen Installation. Für den Betrieb am SERVER die signierte Standort-APK aus der Projektübergabe verwenden. Das separate Paket enthält den Befehl für den öffentlichen Projektschlüssel. Für die komplette SERVER-Installation den SERVER-Assistenten verwenden.

## 1. Gerät vorbereiten

- Für einen SERVER die öffentliche Datei `fluxo-project-public.key` aus dem CMS und den unabhängig bestätigten öffentlichen Schlüssel aus der Projektübergabe bereithalten. Der Assistent vergleicht beide vor dem Flashen. Bei einem neuen Projekt zuerst den ersten Browser freigeben. Ein eigenständiger PLAYER mit externer URL braucht keinen Projektschlüssel.
- Vierstellige ID im Geräteverzeichnis reservieren, Etikett prüfen und Namen wählen. SERVER und PLAYER bekommen eigene IDs, zum Beispiel `fluxo-1001` und `fluxo-1002`.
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
| ID und Name | Vier Ziffern und optionaler Name im SERVER-Assistenten | Vier Ziffern und optionaler Name im Mac-Assistenten |
| Wartung | Passwortvorschlag auf Wunsch anzeigen, Passwort zweimal eingeben, öffentlichen Schlüssel einfügen | **Enter** schlägt Wartungspasswort und achtstellige PIN vor. Das separate Web-Adminpasswort wird automatisch vorgeschlagen. **E** erlaubt eigene Eingaben. Der Mac übernimmt den öffentlichen Schlüssel. |
| Zugang prüfen | In einem zweiten Terminal Anmeldung mit Schlüssel und sudo testen. Erst nach der Erfolgsmeldung bestätigen. | Der Assistent prüft Schlüssel und sudo vor und nach der SSH-Umstellung. Danach sperrt er das Root-Passwort. |
| Webzugang | Eigenes Passwort für **SERVER Config** bei der ersten Einrichtung sichern | **PLAYER-PIN** mit 6 bis 10 Ziffern für **PLAYER Config**. Im PLAYER-Menü **6** wählen und den lokalen Link öffnen. |

In Passbolt unter der jeweiligen Geräte-ID das Wartungspasswort für Konsole und sudo und den separaten Webzugang sichern. Ins Geräteverzeichnis gehören nur Tresorverweis und öffentliche Geräteangaben. Keine Passwörter, PINs, privaten Schlüssel, Kopplungslinks oder temporären Anmeldelinks eintragen.

**Android mit SERVER** benötigt das Office-Profil des Standorts. Den Einrichtungscode des Assistenten für die Ersteinrichtung verwenden. Am Gerät ID, Namen, PIN und separates Web-Adminpasswort setzen und die manuelle Start-URL leer lassen. PIN in Passbolt sichern. Für CERT die zum SERVER passende Standort-APK auswählen. USB-Debugging nach der Abnahme deaktivieren.

**Android ohne SERVER** über Menü **4** oder `setup-player.sh --standalone` bzw. `setup-player.cmd --standalone` installieren. Genau ein freigegebenes USB-Gerät anschließen. ID, PIN, Web-Adminpasswort und externe HTTPS-Adresse am Gerät eintragen. Diese Installation hat keine SERVER-Netztrennung, kein verwaltetes VPN, keinen Device Owner und keine direkte CMS-Kopplung. USB-Debugging danach deaktivieren.

## 4. Standort verbinden und prüfen

- **SERVER** – Netzwerk und WireGuard prüfen. SERVER Config öffnen und die CMS-Verbindung herstellen. Die kopierbare Übergabe enthält unter anderem den öffentlichen SSH-Fingerabdruck und den SHA-256-Fingerabdruck der Standort-CA. Später über `sudo fluxo-server handover` wieder anzeigen.
- **PLAYER mit Ubuntu** – Nach dem Neustart LAN und Strom angeschlossen lassen. Die Geräteübergabe erscheint nach den technischen Prüfungen. Bei Bedarf mit **4** wiederholen. Über **5** den SERVER bestätigen und den Fingerabdruck abgleichen. Bei manueller Nachinstallation über **6** mit der PIN anmelden und die öffentliche CA importieren. Alternativ die CERT-Taste am laufenden Gerät mit vorbereitetem Stick verwenden. Siehe CERT-Vorbereitung unten.
- **Android** – Die Verbindung über den SERVER, die Seitenzuweisung im CMS und den tatsächlichen Inhalt prüfen. Beim Veröffentlichen entsteht eine Version für den gesamten SERVER.

Im PLAYER-Setup die HTTPS-Startseite eingeben. Enter öffnet bei der Ersteinrichtung die lokale Einrichtung. Später unter **6 → Device settings** die Start-URL ändern. Nach der PIN **Show mouse pointer** ein- und ausschalten. Am Touchscreen siebenmal auf dieselbe Stelle tippen und mit der Geräte-PIN anmelden. Dafür ist keine SERVER-Verbindung nötig. Bei älteren eingerichteten Ubuntu-Geräten zuerst **U** im [PLAYER-Assistenten](player/r1/EINRICHTUNG.md) wählen. Der laufende Dienst bestätigt noch kein sichtbares Bild. Am Monitor zweimal Start, Touch-Scrollen, Kapitelwahl und Film prüfen. Die vollständige Standortabnahme einschließlich Ausfalltest steht noch aus.

### Werksfreigabe für neue Standorte und Ersatzgeräte

Ab SERVER 0.1.62, Ubuntu PLAYER 0.1.9 und Android 0.1.70. fluxo bereitet die Geräte vor. Der Kunde verbindet nur LAN am PLAYER-Netz des SERVER, HDMI und Strom. Es ist keine Freigabe am Bildschirm nötig.

**Einmalig in der Werkstatt**

1. Der öffentliche Werksschlüssel ist Teil des SERVER-Pakets im Signage-Repository. Ab 0.1.63 richtet das Setup ihn auf neuen isolierten SERVERN automatisch ein. Keine Datei im Kundenprojekt ablegen. Der verschlüsselte private Schlüssel bleibt im Teamordner, das Passwort in Passbolt. Für Software-Updates gilt ein eigener Schlüssel.
2. Nur bei der Migration eines Bestandsstandorts die öffentliche Datei `fluxo-assignment.pub` über den geprüften Wartungszugang übertragen. SHA-256 mit der Werkstatt abgleichen. OpenSSL 3 ist erforderlich. Auf Windows Python mit `py -3` starten.
3. Bestehende Standorte zuerst inventarisieren. Vor der Umstellung alle bisherigen PLAYER online bringen und IDs sowie Zertifikate prüfen. Erst dann `sudo fluxo-server trust-assignment-key /pfad/fluxo-assignment.pub --adopt` ausführen. Fehlt ein registrierter PLAYER, bricht der Import ab. Bei einem bereits defekten Altgerät zuerst die bisherige Zuordnung anhand der Inventarliste prüfen und gezielt entfernen. Ein Update allein stellt einen Altstandort nicht um.

**Jeder PLAYER**

1. Neue vierstellige ID vergeben und PIN in Passbolt sichern. Keine manuelle Start-URL setzen. Unter Ubuntu übernimmt **5** den öffentlichen Projektschlüssel und die öffentliche Standort-CA über die geprüfte SSH-Verbindung und zeigt anschließend den SHA-256-Wert des PLAYER. Android mit eigenem Office-Profil und passender Standort-APK vorbereiten. Die CA für die Wiedergabe in der Werkstatt prüfen und ggf. importieren. Die App muss die richtige Standort-CA auch für die Wiedergabe kennen. Keine Geräteprofile klonen.
2. Am Mac im Hauptmenü **5 · Werkstatt** wählen. Alternativ auf dem Werkstattrechner `python3 server/assign-screen.py --key /sicher/fluxo-assignment.pem` starten. SERVER-ID, neue PLAYER-ID und den PLAYER-Fingerabdruck aus dem Setup angeben. Für Ersatz die alte ID zum Sperren angeben. Sonst das Feld leer lassen. Den angezeigten SERVER und seine CA vor der Signatur vergleichen. Der SERVER muss zur Übertragung für fluxo per SSH erreichbar sein. Die private Schlüsseldatei wird nie übertragen.
3. Die alte Freigabe endet bei erfolgreicher Übertragung sofort. Bei einer erneuten Übertragung dieselben Angaben verwenden. Alte IDs bleiben gesperrt. Die Sperre verhindert eine erneute Registrierung, löscht aber keine lokal gespeicherten Inhalte auf einem verlorenen Gerät.
4. Nach Anschluss prüft der SERVER den im TLS-Verbindungsaufbau nachgewiesenen Zertifikatsfingerabdruck gegen die signierte Zuordnung. ID oder DHCP-Name allein genügen nicht. In **Signage → Devices** auf den neuen PLAYER warten. fluxo wählt **Add PLAYER**, weist die Seite unter **Screen → Page to display** zu und veröffentlicht mit **Publish all on this SERVER** alle zugewiesenen Seiten. Bei Ersatz die alte Seitenzuweisung separat prüfen. Die Kopplung überträgt keine Seite.
5. Vor Übergabe Neustart, tatsächlich dargestellte Seite, Offlinebetrieb und CMS-Status prüfen. Bei fehlender Verbindung Standort-CA, Netz, Uhrzeit, ID und Zertifikatsfingerabdruck prüfen. Keine offene Registrierung als Ausweichweg aktivieren.

**Direkte CMS-Wiedergabe ohne SERVER** benötigt HTTPS für das CMS und einen getrennten HTTPS-Host für die Inhalte. Dafür die vorhandene Vorschau mit `SIGNAGE_PREVIEW_ORIGIN` und `SIGNAGE_PREVIEW_SIGNING_KEY` einrichten. Beide Hosts müssen vom PLAYER erreichbar sein. Den Pfad des Projekts beim Proxy berücksichtigen und Zugriffsprotokolle für Wiedergabelinks deaktivieren.

1. Unter **Signage → Devices → Add standalone PLAYER** einen PLAYER am lokalen CMS-Hub anlegen.
2. **Create playback link** bestätigen und den privaten Link vollständig mit dem Teil hinter dem Rautezeichen als Website-URL am PLAYER hinterlegen. Wer den Link hat, kann die veröffentlichte Version abrufen und Wiedergabe melden. Bei Verlust den Link ersetzen oder über **Revoke link** sperren.
3. Eine Seite auswählen und **Publish to PLAYER** mit Passkey freigeben. Die grüne Wiedergabemeldung setzt eine Rückmeldung der geladenen Seite voraus.

Der Browser erhält Änderungen über Centrifugo und gleicht beim Verbindungsaufbau den Stand ab. Ohne Relay ist zum Aktualisieren ein Neuladen erforderlich. Beim Widerruf endet die Anzeige mit dem nächsten erfolgreichen Kontakt. Bereits geladene Inhalte können bei einer Netzunterbrechung sichtbar bleiben. Für einen Neustart ist eine Verbindung erforderlich. Gerätewartung, USB und Updates bleiben lokal.

**Standalone mit DEB oder APK** verwendet eine externe HTTPS-Adresse. Ohne SERVER fehlen die signierte Standortkopplung, die Netztrennung, die Gateway-Regeln und das verwaltete VPN. Eine externe URL richtet keine CMS-Geräteverwaltung ein. Lokale Verwaltung nur im vertrauenswürdigen Netz betreiben. Die Signatur der Software bleibt unabhängig davon erforderlich.

### Geräteeinstellungen aus dem CMS

Am verbundenen SERVER ab 0.1.79 im isolierten PLAYER-Netz unter **Signage → Devices** die folgenden Einstellungen mit Passkey bestätigen. Der SERVER muss online sein und die Fernsteuerung erlauben. Die Bestätigung im CMS abwarten. Bei einem abgelaufenen Auftrag zuerst den Status aktualisieren.

| Ort | Einstellung |
| --- | --- |
| SERVER → SERVER settings | Gerätename in SERVER Config. Der CMS-Anzeigename bleibt separat. |
| SERVER → Live data and website access | Öffentlichen JSON-Feed anlegen, unter gleichem Namen ersetzen oder entfernen. Intervall 5 bis 1440 Minuten. |
| SERVER → Live data and website access | Eine öffentliche HTTPS-Website und zusätzliche Hostnamen für einen verifizierten PLAYER festlegen oder die Regel entfernen. Bei einem Gerätewechsel die Zuordnung erneut prüfen. |
| SERVER → Live data and website access | Bestehende Internetfreigabe für ein anderes LAN-Gerät entziehen. |
| SERVER → CMS maintenance | Die erweiterte Wartung für den gewählten PLAYER beenden oder die gesamte Fernsteuerung aufheben. |

Nur öffentliche URLs ohne Zugangsdaten verwenden. Die Freigabe zeigt die Ziel-URL. Der laufende Status enthält nur den Hostnamen. Die Website-Regel steuert den SERVER-Proxy. Android kann diese Regel zur Wiedergabe nutzen. Ein verwalteter Linux-PLAYER bezieht seine Startseite aus der CMS-Zuordnung. Die Website-Regel überschreibt sie nicht.

**Lokale Sicherheitsgrenzen** – Eine Kopplung herstellen oder trennen, die Fernsteuerung einschalten, die erweiterte Wartung öffnen und beliebigen Geräten Internetzugang erteilen erfordert die lokale Bestätigung in SERVER Config. PINs, Admin-Passwörter, Geräteschlüssel, Zertifikatsimport und die physische Geräteidentität bleiben am Gerät. Ein manueller Start mit eigener URL kann den verwalteten Betrieb verlassen. Das Umschalten in den Standalone-Betrieb bleibt deshalb lokal. Für Bildsignale bietet das CMS die gemeldeten Modi an. Freie, unbestätigte HDMI-Timings und deren Sichtprüfung mit Behalten oder Zurücksetzen erfordern die lokale Anzeige.

### Bestandsstandorte ohne Werksfreigabe per Code koppeln

1. Nach dem Zertifikatsimport den PLAYER am LAN des SERVER anschließen. Strom und Bildschirm angeschlossen lassen.
2. In **SERVER Config** oder **CMS → Devices → SERVER** die ID mit dem Etikett vergleichen. Neben **Unverified** auf **Connect** klicken. Die ID wird übernommen. Der DHCP-Name allein bestätigt das Gerät nicht.
3. Die acht Ziffern am PLAYER ablesen und mit **Connect PLAYER** bestätigen. Der Code gilt einmalig für zwei Minuten und höchstens fünf Fehlversuche. Währenddessen sind PLAYER-Screenshots gesperrt. Keinen Code fotografieren oder versenden.
   Nach der Bestätigung ist der Code sofort ungültig. Das Formular schließt sich, die Liste aktualisiert sich automatisch und der PLAYER beendet die Codeanzeige nach der Rückmeldung vom SERVER.
4. Nach dem nächsten Statusbericht **Add PLAYER** wählen, unter **Screen → Page to display** die Seite auswählen und **Publish all on this SERVER** bestätigen. Das veröffentlicht alle zugewiesenen Seiten des SERVER. Wiedergabe am Monitor prüfen.

Fehlt der Code, zuerst Standortzertifikat, Geräte-ID und Netzwerk prüfen. Alternativ lokal nach sieben Berührungen und PIN **Show code on PLAYER** wählen. Die SSH-Registrierung bleibt für Administratoren über Ubuntu **C** oder Android `--register-via-ssh` verfügbar. Android verwendet im isolierten LAN standardmäßig den Einmalcode.

### Android aktualisieren

Unter macOS und Ubuntu `python3 update-player.py releases/fluxo-player-VERSION.apk --serial GERÄT` ausführen, unter Windows mit `py -3` beginnen. `VERSION` durch die signierte Version aus der Übergabe ersetzen. Android SDK mit adb, aapt2 und apksigner bereithalten. Für Standortgeräte die passende Standortdatei einsetzen. Erst nach erfolgreicher Prüfung mit `--apply` wiederholen. Danach ID, PIN, Startseite und gegebenenfalls CMS-Status prüfen.

### SERVER vom CMS trennen und erneut koppeln

Ab SERVER 0.1.64 mit aktualisiertem CMS den bisherigen Eintrag in Signage behalten.
In SERVER Config **CMS connection → Disconnect from CMS** wählen und mit dem
Passwort für SERVER Config bestätigen. Das CMS muss erreichbar sein. Es ersetzt
den bisherigen Zugangsschlüssel. Die Wartungsfreigabe endet. Laufende Wiedergabe,
Versionshistorie und Werksfreigaben bleiben erhalten. Bei unterbrochener Antwort
den Status neu laden und die Trennung gegebenenfalls wiederholen.

Im CMS **Signage → Devices** neu laden, beim selben SERVER **Get connection link**
wählen. Bei lokaler Freigabe den SERVER-Namen prüfen und mit dem Passkey bestätigen.
Der Link erscheint im selben Fenster. In SERVER Config einfügen, das SERVER-Webpasswort bestätigen und **Connect to CMS** drücken.
Über **Check connection** einen neuen Statusbericht prüfen. Der Wechsel zu einem
anderen Projekt oder SERVER-Eintrag erfordert eine getrennte Inhaltsmigration.

## 5. Nach einer Unterbrechung

- Vor dem Anlegen des Kontos mit dem Einstieg für das bereits installierte System weitermachen. Bei geänderter SSH-Gerätekennung zuerst den Fingerabdruck an der Gerätekonsole prüfen.
- Bei eingerichtetem SERVER den bestätigten Wartungszugang verwenden. Mit `sudo fluxo-server check` prüfen und bei Bedarf `sudo fluxo-server install` fortsetzen. Der Werkzugang ist nach der Absicherung gesperrt.
- Beim PLAYER nach einem Neustart zuerst **4** wählen. Nur bei unvollständiger Einrichtung mit **W** fortsetzen. W installiert den PLAYER erneut und startet den PLAYER neu. ID, Passwort und bestehende PIN bleiben erhalten.
- Internetfreigabe am Mac nach dem Test wieder ausschalten. Für externe Startseiten weiterhin Internet am PLAYER bereitstellen.

Die Einzelheiten stehen in den Anleitungen für [SERVER](server/README.md), [PLAYER mit Ubuntu](player/r1/EINRICHTUNG.md) und [Android](player/README.md).

### USB-Anschlüsse in der Werkstatt einrichten
Vor der Umstellung über die eingebaute LAN-Schnittstelle anmelden. Eine USB-Netzwerkkarte oder USB-Tastatur kann beim Aktivieren der Regeln ausfallen. Bestehende eigene USBGuard-Regeln vorab prüfen. fluxo verwendet eine eigene Regeldatei. Nur mit funktionierendem Wartungszugang über LAN fortfahren.

1. Auf den Linux-Geräten USBGuard installieren (sudo apt-get install usbguard). Auf dem SERVER sudo python3 -I /usr/local/lib/fluxo-server/fluxo/usb_policy.py aufrufen. Der SERVER sperrt externe Geräte.
2. Am Linux-PLAYER nur bekannte Geräte anschließen und sudo python3 -I /usr/lib/fluxo-r1/usb_policy.py starten. Anschluss und Gerät abgleichen. Nummern der benötigten Eingabegeräte und gegebenenfalls vorgeschalteten Hubs eingeben. Die Auswahl ersetzt die bisherige Liste. Zum Entziehen denselben Befehl erneut ausführen und die Nummer weglassen.
3. Regeln prüfen und mit APPLY übernehmen. Mit sudo usbguard list-devices und nach Neustart kontrollieren. Bei einem Geräte- oder Anschlusswechsel neu zuordnen. USB-Kennungen lassen sich nachbilden. Die Regel ist kein kryptografischer Identitätsnachweis.
4. CERT erlaubt vorübergehend genau einen reinen USB-Massenspeicher (08:06:50). Die Sperre wird nach dem Vorgang wieder gesetzt. Ein separater Timer fordert sie nach 115 Sekunden an. Ohne eingerichtete Richtlinie bleibt die Linux-CERT-Funktion gesperrt. Android prüft die Standortsignatur beim Import, die APK allein kontrolliert keine physischen USB-Anschlüsse.

### CERT-Stick bei der SERVER-Einrichtung
Für diesen Ablauf SERVER ab 0.1.67 und PLAYER ab 0.1.13 (Linux einschließlich Importdienst) oder 0.1.75 (verwaltetes Android) verwenden. **Bei Altständen kann CERT den Stick löschen.** Die Versionsnummern und den SHA-256-Fingerabdruck aus der SERVER-Übergabe prüfen.

1. Im SERVER-Setup nach der Übergabe **Export to a USB drive on the SERVER now** mit `yes` beantworten. Ohne Stick oder bei reinem Webdownload mit `no` überspringen.
2. Falls der Assistent USBGuard anbietet, die eingebaute LAN-Verbindung verwenden, alle USB-Geräte abziehen und die angezeigten Regeln prüfen. Erst dann mit `APPLY` übernehmen. Vorhandene abweichende USB-Regeln separat prüfen.
3. Auf Aufforderung genau einen USB-Massenspeicher mit einer beschreibbaren FAT32-Partition direkt am SERVER einstecken und mit `yes` bestätigen. Der Name ist frei wählbar. Nach erfolgreicher Prüfung und Aushängen abziehen. Nur die öffentliche Datei `fluxo-XXXX-ca.crt` wird geschrieben. Eine abweichende gleichnamige Datei bleibt erhalten und der Export bricht ab.
4. Später geht das auch mit **CERT (USER/CRT)** am laufenden SERVER oder `sudo fluxo-server export-cert`. Menü **6** erklärt den Ablauf. Drei kurze LED-Impulse bestätigen den Export, zwei lange melden einen Fehler.
5. Am vorbereiteten PLAYER den Stick einstecken und im Betrieb **CERT** kurz drücken. Den Status in **PLAYER Config → Maintenance → SERVER certificate** kontrollieren. Alternativ die Datei über die freigeschaltete PLAYER Config importieren. Der Fingerabdruck im Standortprofil und die HTTPS-Prüfung entscheiden über das Vertrauen.

### Signage in Pages

Bei einer direkt zugewiesenen Seite zeigt das Display-Symbol am Titel die letzte gemeldete Wiedergabe. Bei unterschiedlichen Meldungen steht dort die Anzahl bestätigter PLAYER. Antippen öffnet **Publishing → Signage** mit Meldung und letztem Kontakt je PLAYER. Mit dem Pfeilkreis aktualisieren. **Page release** steuert die Freigabe der Seite. Das Veröffentlichen am SERVER betrifft alle dort zugewiesenen Seiten.

### Projektfreigaben für Wartung und Veröffentlichung

1. Vor dem Update die integrierte Freigabe nach `system/approvals/README.md` vorbereiten. Im gewählten CMS-Profil unter **Sign-in & Security → Trusted people and devices → Set up approvals** einmalig die private Datei `activate.fluxo` auswählen und den ersten Browser bestätigen. Ein vorhandener CMS-Passkey lässt sich dafür verwenden. Weitere Personen über **Open approvals → Trusted people** einladen und die Browserkennung persönlich abgleichen. Die Systemuhren synchronisieren.
2. Unter **Open approvals → Public project key → Download public key** die Datei `fluxo-project-public.key` laden. Im SERVER-Assistenten den Dateipfad angeben und die 64 Zeichen des öffentlichen Schlüssels aus der unabhängig geprüften Projektübergabe einfügen. Dafür weder den SHA-256-Fingerabdruck noch die private Datei `activate.fluxo` verwenden. Ab SERVER 0.1.70 installiert und prüft der Assistent den Schlüssel und zeigt bei der Übergabe **CMS project key SHA-256**. Bei Linux-PLAYER übernimmt **5** den öffentlichen Schlüssel vom bestätigten SERVER. Beide Fingerabdrücke für CMS und HTTPS mit der Übergabe vergleichen. Bei Abweichung abbrechen. Die CERT-Taste bleibt auf HTTPS beschränkt.
3. Für Android den öffentlichen Schlüssel beim Bau der Projekt-APK mit `-PfluxoApprovalKey=<64 kleine Hexzeichen>` setzen. Bei Schlüsselwechsel alle Geräte koordiniert aktualisieren und die APK neu bauen. Ohne gültigen Schlüssel sind die signaturpflichtigen Aufträge gesperrt.
4. Zeigt **Connect this SERVER** noch **Set up approvals**, zuerst die Einrichtung im Profil abschließen. Bei lokaler Freigabe die Aktion im CMS starten, Ziel und Auftrag prüfen und im selben Fenster mit dem Passkey bestätigen. Bei getrennter Freigabe die Anfrage unter **Profil → Sign-in & Security → Trusted people and devices → Open approvals** prüfen. Wartungsaufträge gelten höchstens 40 Sekunden, Auslieferung und Veröffentlichung zwei Minuten. Nach Ablauf neu anfordern.
5. Vor Versand im Testnetz eine freigegebene und eine abgelehnte Aktion sowie die Veröffentlichung und den Neustart prüfen. Test ohne Schlüssel an einem separaten Testgerät durchführen. Bei fehlender Freigabe darf der SERVER keine neue Version aktivieren.

**Bestehender SERVER ohne Schlüssel** · Kein neues Flashen. Nach dem unabhängigen Abgleich mit `python3 server/setup-host.py trust-project SSH_ALIAS fluxo-project-public.key --expected SCHLÜSSEL` nachrüsten. Falls nötig das bestätigte SSH-Profil über `--ssh-config PFAD` angeben. Die Datei `/etc/fluxo-approval.pub` gehört root und hat Modus 0644. Ein anderes Projekt wird nicht überschrieben. Nach einem abgelaufenen Auftrag die Version im CMS erneut freigeben.

### Veröffentlichung prüfen

Unter **Signage → Devices** den PLAYER oder SERVER auswählen. **Publish** zeigt die Seitenzuordnung, die aktive SERVER-Version und die letzte bestätigte Wiedergabe. Unter **Screen → Page to display** die Seite suchen und einen Treffer auswählen. Das CMS speichert die Zuordnung sofort. Bis zur Veröffentlichung bleibt die Wiedergabe unverändert.

Die CMS-Karte unter **Publish** zeigt beim PLAYER den letzten Speicherzeitpunkt einschließlich Unterseiten, **Preview** und **Edit page**. Gelb kennzeichnet Änderungen gegenüber der aktiven SERVER-Version. Beim SERVER stehen die betroffenen Seiten einmalig über den Karten. Bei älteren Versionen dient die Erstellungszeit der Version als Vergleich. **Publish all on this SERVER** in der CMS-Karte bereitet alle gespeicherten Zuordnungen gemeinsam vor. Bei aktiver Freigabe SERVER und Version prüfen und einmal per Passkey bestätigen. X, Escape oder Abbrechen im Passkey-Fenster ziehen die offene Anfrage zurück. **Publication cancelled** bestätigt den Abbruch. Die Zuordnung bleibt gespeichert und die bisherige Version läuft weiter. Bei einer Verbindungsstörung mit **Refresh status** prüfen, ob die Anfrage noch offen ist. Relay aktualisiert den Gerätestatus bei Änderungen. **Refresh status** aktualisiert ihn sofort. Erst wenn der PLAYER die gewünschte Version meldet, ist die Wiedergabe bestätigt.

- Bei **Check project key** den öffentlichen Projektschlüssel wie in Schritt 2 prüfen. Eine bestehende abweichende Zuordnung vor Ort klären. Der SERVER übernimmt keinen Schlüssel aus dem CMS-Status.
- Mit **Publish all on this SERVER** die aktuellen Seiten aller zugewiesenen PLAYER veröffentlichen. Die Passkey-Abfrage bezieht sich auf den SERVER und die konkrete Version. Die Inhalte vorher in Pages ansehen. Bei **Awaiting passkey** lässt sich die Anfrage über **Open approvals** erneut öffnen. Die Freigabe gilt zwei Minuten.
- Nach Abbruch, Ablauf oder Ablehnung direkt im SERVER-Feld unter **Delivery status** auf **Retry saved v…** klicken. Damit wird dieselbe gespeicherte Version erneut zur Freigabe vorgelegt. Es entsteht kein neuer Build. Für spätere Änderungen erneut **Publish all on this SERVER** wählen.
- **Delivery status** zeigt den Weg vom CMS über den SERVER zum PLAYER. Der erste Pfeil bewegt sich beim gemeldeten Download. Der zweite zeigt an, dass ein erreichbarer PLAYER noch eine andere Version meldet. Bei reduzierter Bewegung bleiben die Markierungen statisch.
- In **SERVER Config** mit der zehnstelligen Geräte-PIN anmelden. Unter **Sign out** auf **Unlock admin settings** klicken und das bisherige SERVER-Passwort eingeben. **Lock admin settings** beendet die zweite Stufe sofort. Die PIN ist am SERVER mit **sudo fluxo-server config-pin** abrufbar, das Adminpasswort mit **sudo fluxo-server config-password**.

### Geräte-PIN und Admin-Freigabe

In SERVER Config und PLAYER Config öffnet **Unlock admin settings** die Passwortabfrage. **Lock admin settings** beendet die Freigabe vorzeitig. Sie gilt höchstens zehn Minuten. Am PLAYER öffnet siebenmaliges Tippen die lokale Anmeldung. Dort gilt die einfache PIN-Sitzung drei Minuten.

Mit der Geräte-PIN sind Wiedergabe, Screenshot, Drehung und die vom Monitor gemeldeten Auflösungen und Bildfrequenzen möglich, sofern das Gerät die Funktion unterstützt. Am PLAYER selbst zeigt **Show last playback image** die Wiedergabe vor dem Öffnen der Einstellungen. Die Vorschau bleibt im Arbeitsspeicher. Während der Kopplung sind Screenshots gesperrt.

Für Gerätenamen und USB-Freigaben ist die Admin-Stufe nötig. Im CMS bestätigt der berechtigte Nutzer solche Änderungen mit seinem Passkey. Für frei definierte HDMI-Signale am Debian-PLAYER ist die lokale Admin-Freigabe erforderlich. Lokale PINs und Adminpasswörter bleiben am Gerät. Das Importieren eines bereits bei der Einrichtung festgelegten SERVER-Zertifikats prüft dessen Fingerabdruck lokal.

## PLAYER fernsteuern

1. Zuerst das CMS aktualisieren. Bei einer neuen Verbindung über **SERVER Config → CMS connection** richtet die Kopplung die Fernsteuerung ein. Der öffentliche Wartungsschlüssel wird automatisch über die geprüfte HTTPS-Verbindung übertragen. Der separat installierte öffentliche Projektschlüssel bleibt erforderlich.
2. Unter **Signage → Devices → SERVER → CMS maintenance** den Status prüfen. Falls die Fernsteuerung ausgeschaltet ist, in **SERVER Config → CMS maintenance → Enable remote control** mit dem SERVER-Passwort freigeben. Im CMS unter **Signage → Devices** den PLAYER öffnen und **Check access** wählen. Nur online gemeldete, zugeordnete PLAYER der aktiven Version sind erreichbar.
3. Im integrierten CMS können berechtigte Personen am freigegebenen Browser Screenshots, Demo, Fortsetzen, Neuladen, Scrollen und reine Drehung direkt auslösen. **Display and interaction → Allow page scrolling** und bei Linux **Show mouse pointer** übertragen den Schalter sofort. Beim Wechsel zur erweiterten Wartung anschließend **Check access** wählen. Für die Drehung den Ausgabemodus beibehalten. Im strengen Modus und bei externer Freigabe jeden Auftrag per Passkey bestätigen. Aufträge verfallen nach 40 Sekunden.
4. Für Ausgabemodus und Gerätenamen in **SERVER Config → CMS maintenance → Extended maintenance** einen PLAYER wählen und mit SERVER-Passwort für zehn Minuten freigeben. Im CMS mit Passkey bestätigen. **End maintenance** schließt nur das erweiterte Fenster. Im CMS beendet **SERVER → CMS maintenance → Disable remote control** nach Passkey-Bestätigung beide Freigaben für alle angeschlossenen PLAYER, sobald der SERVER den Auftrag abholt. Den Status prüfen. Die Kopplung, die Veröffentlichung und die laufende Wiedergabe bleiben erhalten. Am SERVER selbst beendet **Disable remote control → SERVER-Passwort** ebenfalls beide Freigaben.
5. Auf dem SERVER und Linux-PLAYER **Unlock admin settings → Device settings → USB input** öffnen. Nach dem Anstecken die Liste aktualisieren, Port und Modell vergleichen und das Eingabegerät freigeben. Die Freigabe gilt bis zum Sperren oder Abziehen. Android bietet keine USBGuard-Verwaltung. Die lokale Admin-Anmeldung und die Prüfung des SERVER-Zertifikats bleiben am Gerät. Das CMS erhält keine lokalen Zugangsdaten.
6. Unter **PLAYER settings → Device settings** oder **SERVER settings → Device settings** bei **USB input devices** ein blockiertes USB-Eingabegerät auswählen. Port und Modell direkt am Gerät prüfen, mit Passkey bestätigen. **Block USB input** beendet die Freigabe. Beim Abziehen erlischt sie ebenfalls. Voraussetzung ist die in der Werkstatt eingerichtete USBGuard-Richtlinie. Dort nach Prüfung der dauerhaft erlaubten Geräte die zusätzliche Option mit `ENABLE` bestätigen. Bestehende Geräte bei einem Update nicht automatisch umstellen. Datenträger, Hubs und Geräte mit weiteren Schnittstellen sind ausgeschlossen.
6. Bei fehlendem oder abweichendem Projektschlüssel zuerst die Installation prüfen. Der Wartungscheck über den SERVER vergleicht die öffentlichen Schlüssel beider Linux-Geräte. Bei Abweichung die Projektzuordnung klären und keinen Schlüssel automatisch ersetzen. Die lokale PIN, Vertrauensanker und Netzwerkzugang bleiben Teil der Einrichtung vor Ort. Standalone-Installationen ohne SERVER bieten diese CMS-Fernsteuerung nicht.

**PLAYER controls → Take screenshot** öffnet die Vorschau. **Download JPG** speichert das Bild auf dem Gerät mit dem CMS-Browser. Die Ladeanzeige erscheint direkt nach dem Klick. Vor dem Schließen herunterladen. Jeder erneute Klick fordert ein neues Bild an. Der nächste Fernsteuerungsauftrag auf demselben SERVER ersetzt das Ergebnis. Es gibt kein Bilderarchiv.

Unter **Signage → Devices** zeigt **Software version** in **SERVER status** und **Screen** den zuletzt gemeldeten Softwarestand. Die Tabelle **PLAYERS** am SERVER zeigt ihn für jeden zugeordneten PLAYER zusammen mit dem Pakettyp (DEB oder APK). Die Versionsnummer der veröffentlichten Inhalte (z. B. v10) bleibt separat. Zuerst das CMS aktualisieren, dann den SERVER (ab 0.1.72) und die PLAYER (Ubuntu/Debian ab 0.1.21, Android ab 0.1.82). Bis zur ersten Versionsmeldung steht dort **Not reported**. Bei Offline-Geräten kann der letzte gemeldete Stand veraltet sein.

Die Farbanzeige warnt ab 70 °C oder höchstens 15 % freiem Speicherplatz bzw. verfügbarem RAM. Ab 80 °C oder höchstens 5 % wird sie rot. Die Werte dienen zur Orientierung. Es erfolgt keine automatische Abschaltung.

## Freigaben und Wartung

Diese Schritte gelten für die geänderten Quellen. Vor Auslieferung die signierten Pakete und die Projektfreigabe am Standort prüfen.

### 3. Vertrauenspersonen im CMS verwalten

- Bei der ersten Einrichtung das persönliche Konto im CMS wie oben aktivieren. Für die spätere Verwaltung ist das Recht `trust.manage` nötig. Den optionalen Mailversand mit `php office.php notify` als minütlichen Auftrag einrichten. Details und Wiederherstellung stehen im SYSTEM-Paket unter `approvals/README.md`.
- Neue Personen lassen sich jederzeit ohne Geräteeinrichtung hinzufügen. Im CMS Konto und Schreibgruppe prüfen. Im Profil **Sign-in & Security → Trusted people and devices → Open approvals → Invite a person** wählen. Bei lokaler Freigabe nach Name oder E-Mail suchen oder direkt unter **Access → Users** die Person öffnen und **General → Trusted access** verwenden. Bei getrenntem Freigabedienst Konto-ID und E-Mail abgleichen. Nur benötigte Rechte auswählen und **Create invitation** per Passkey bestätigen. Für reine Entwürfe ist das nicht erforderlich.
- Die eingeladene Person hat 24 Stunden, um unter **Security → Trusted people and devices** ihren Browser zu registrieren. Innerhalb von fünf Minuten die ersten 24 Zeichen der Browserkennung persönlich oder über eine bekannte Telefonnummer vergleichen. Unter **Verify and approve** die letzten acht Zeichen erfragen und eingeben. Mit dem eigenen Passkey bestätigen. Bei Abweichung abbrechen. Nach Freigabe öffnet die eingeladene Person **Open approvals**.
- Die Ansicht sperrt sich nach knapp fünf Minuten. Mit **Lock** sofort schließen. Eine Ablehnung oder ein abgelaufener Auftrag erfordert eine neue Anfrage.
- Bei Austritt im Freigabedienst **Revoke access** wählen und im CMS das Konto sperren. Bereits abgeholte Signaturen bleiben höchstens bis zu ihrem Ablauf gültig. Bei Schlüsselverlust zuerst entziehen und dann neu einladen.

### 4. Wartung am SERVER und PLAYER

- **Linux-PLAYER über den SERVER** — Ab SERVER 0.1.74 den Wartungstunnel einschalten und in „Fluxo einrichten.command“ die **7** wählen. Beide IDs eingeben und vor Auslieferung die Version direkt am PLAYER abfragen. Die [Anleitung zur Fernwartung](player/r1/EINRICHTUNG.md#fernwartung-über-den-server) beschreibt Gerätekennung, Dateivergleich, signiertes Update und SSH. Android verwendet weiterhin den Standort-APK-Updater über denselben SERVER.

- Je Gerät ein eigenes Web-Adminpasswort in Passbolt unter der Geräte-ID sichern. Das Geräteverzeichnis enthält nur den Tresorverweis. Das Linux-Passwort für sudo bleibt getrennt.
- Nach der PIN-Anmeldung unter **Unlock admin settings** das geräteeigene Adminpasswort eingeben. Die Freigabe endet nach spätestens zehn Minuten. Die Geräte-ID bleibt nach der Einrichtung fest. Am PLAYER reicht die PIN für Wiedergabe, Demo, Scrollen, Screenshots, unterstützte Anzeigemodi und den Import des vorab bestätigten SERVER-Zertifikats. Unter Linux lässt sich damit auch der Mauszeiger umschalten.
- Bei bestehenden Linux-Geräten ohne Adminpasswort nach dem Softwareupdate im Wartungsterminal einmalig `sudo python3 -BI /usr/local/lib/fluxo-r1-certificate.py enroll-web` ausführen. Das startet die Wiedergabe neu. Für verwaltete Android-Geräte mit Device Owner über autorisiertes USB-ADB `python3 player/setup-player.py --provision-admin` ausführen. Danach USB-Debugging abschalten. Der Updater stoppt die Migration älterer Installationen ohne Device Owner vor Versionscode 75. Vor dem Update einen Wiederherstellungsweg festlegen. Keine Geräte zurücksetzen.
- Zur Abnahme mit der Geräte-PIN einen Screenshot öffnen, Scrollen umschalten und wiederherstellen. Einen gemeldeten Anzeigemodus testen. Die Start-URL und der Gerätename müssen gesperrt bleiben. **Unlock admin settings** öffnen, abbrechen und die Sperre kontrollieren. Danach mit dem Adminpasswort entsperren und mit **Lock admin settings** sofort wieder sperren. Die Vorschau muss weiterhin ohne Adminpasswort funktionieren.
