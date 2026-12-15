# R1 V3 · Vom Mac direkt auf die eMMC

**Keine microSD erforderlich.** Dieser Testassistent ist für den vorhandenen R1 V3 mit 32 GB eMMC und Armbian vorgesehen. Das Ziel ist die Grafikvorschau von Insel 02. Für die vollständige Player Config, CMS-Kopplung und Offline-Wiedergabe ist weitere Entwicklung nötig.

## Morgen starten

1. **R1 einrichten.command** doppelklicken. **2** eingeben und die Eingabetaste drücken. Der Starter prüft das Armbian-Image, die DEB und die USB-Dateien lokal.
2. Andere Rockchip-Geräte abziehen. R1 herunterfahren und stromlos machen. Den OTG-Schalter unten auf **1** stellen. Den blauen USB-Anschluss mit dem [dedizierten R1-Datenkabel laut Hersteller](https://wiki.youyeetoo.com/en/r1/burnemmc) an den Mac anschließen. Der Hersteller nennt für den Mac ein USB-A-auf-A-Datenkabel mit USB-C-Adapter. Bei unklarer Belegung zuerst das Kabel prüfen.
3. **Recovery** gedrückt halten, das R1-Netzteil anschließen und nach zwei bis drei Sekunden loslassen. Im Starter die Eingabetaste drücken. Erwartet wird **Loader**. Bei **Maskrom** ist ein zusätzlicher RK3588-Lader im RAM nötig. Dieser alternative Weg ist auf dem Gerät ungetestet.
4. Die angezeigte Größe prüfen und die Sicherung mit **j** starten. Rund 36 GiB auf dem Mac freihalten. Der Assistent liest den eMMC-Nutzerspeicher zweimal. Dieser Vorgang kann länger dauern.
5. **Erst nach erfolgreicher Sicherung** fordert der Starter zur Eingabe von **R1** auf. Das bestätigt die Neuinstallation und den Verlust des bisherigen Systems. Jede andere Eingabe bricht vor dem Schreiben ab. Strom und USB angeschlossen lassen, bis das neue Image vollständig zurückgelesen und geprüft ist.
6. Erst nach der Erfolgsmeldung das USB-Datenkabel trennen, R1 ausschalten, OTG wieder auf HOST stellen und mit Monitor und LAN starten. Für die Ersteinrichtung ein isoliertes Testnetz mit Internet oder einen direkt am Mac angeschlossenen Ethernet-Adapter mit Internetfreigabe verwenden.
7. Die neue IP-Adresse im Starter eingeben. Ohne Tastatur am Board die [Armbian-Erstanmeldung](https://docs.armbian.com/getting-started/first-boot-and-login/) auf dem Mac mit **j** öffnen. Die Geräteidentität am direkten Anschluss prüfen. Das Armbian-Initialpasswort beim ersten Login sofort ändern. Einen Administrator anlegen, den Namen **signage** für den Kiosk freilassen. Mit **exit** zum Assistenten zurückkehren. Bei einer Unterbrechung mit **3** fortsetzen.
8. Den neuen Administrator angeben und die Installation bestätigen. Das Passwort kann für sudo erneut erforderlich sein. Der Assistent prüft, dass Debian auf der internen eMMC läuft, und richtet die Grafik, Chromium und den Autostart ein. Nach **4/4** kontrolliert neu starten. Insel 02, Wischen, Kapitel, Film und erneuten Start zweimal prüfen.

**Option 1** startet nur die Vorschau auf dem ursprünglichen R1 mit laufender X11-Sitzung und bekanntem SSH-Schlüssel. **Option 3** führt nur den LAN-Teil für das frisch installierte System aus. Beide Wege kommen ohne USB-Schreibzugriff aus.

## Wenn etwas schiefgeht

- Bei einer unerwarteten Gerätekennung oder fehlender eMMC-Erkennung anhalten. Die USB-Kennung identifiziert nur die Chipfamilie. Der Starter verlangt zusätzlich R1-Merkmale im Bootbereich und das bekannte GPT-/ext4-Layout. Leere oder anders eingerichtete Boards werden abgewiesen.
- Bei Schreib- oder Lesefehlern USB und Strom angeschlossen lassen. Meldung und Sicherung aufheben. Keine weiteren Löschversuche starten. Die Sicherung unter `~/Library/Application Support/Fluxo/R1-Backups/` enthält private Gerätedaten und Schlüssel. Sie liegt als unverschlüsseltes Rohabbild in einem privaten lokalen Ordner. Ausschließlich auf einem geschützten Mac aufbewahren. Vollständig geprüfte Sicherungen enthalten `R1-emmc.img` und `SHA256SUMS`. Eine Datei mit Endung `.partial` ist keine abgeschlossene Sicherung.
- Die Sicherung umfasst den adressierbaren eMMC-Nutzerspeicher einschließlich der dortigen Bootdaten. Separate Hardware-Bootpartitionen und SPI sind ausgenommen. Eine echte Rücksicherung und der erste Start stehen noch aus. Das Schreiben des neuen Images ist keine sichere Löschung aller alten Speicherblöcke.
- Nach dem Start zeigt `journalctl -b -u fluxo-r1-preview -u lightdm -n 60` die letzten Meldungen. Kühlung vor längeren Tests montieren. Die Vorschau erfordert die erreichbare Staging-Seite.

## Lokale Prüfung und Herkunft

`./R1\ einrichten.command --check` prüft die lokalen Dateien ohne Verbindung zum Gerät. Die Tests `python3 -B test-flash.py` und `python3 -B test-setup.py` benutzen temporäre Dateien und simulierte Geräte.

Das Mac-Paket enthält den mit dem NanoPi-Buildverfahren aus [Rockchip 304f073](https://github.com/rockchip-linux/rkdeveloptool/tree/304f073752fd25c854e1bcf05d8e7f925b1f4e14) erstellten ARM64-Client, den optionalen [RK3588-Loader](https://dl.radxa.com/rock5/sw/images/loader/), den öffentlichen SSH-Schlüssel der Referenz und die über SHA-256 geprüfte, separat unsignierte DEB. Das zuvor signaturgeprüfte Armbian-Image für R1 V3 liegt entweder neben dem Starter oder im Mac-Archiv unter `Downloads/Fluxo-Archiv/R1-2026-12-15`. Keine NanoPi-Firmware auf den R1 schreiben.
