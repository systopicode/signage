# R1 einrichten · Grafiktest Insel 02

**Für den vorhandenen R1 reicht der Mac.** Den R1 mit dem Büro-LAN, Monitor und Strom verbinden. Bildschirm einschalten und warten, bis der Desktop oder die Insel zu sehen ist.

1. Im Ordner `r1` auf **R1 einrichten.command** doppelklicken.
2. Zweimal die Eingabetaste drücken. Damit bleiben Option **1** und die bisherige IP eingestellt.
3. Die angezeigte Adresse prüfen. **j** und die Eingabetaste drücken. Falls gefragt, das Gerätepasswort des R1 eingeben. Beim Tippen sieht man keine Zeichen.
4. Bei **4/4** auf dem Bildschirm wischen, Menü öffnen und einen Film testen. Bleibt die Seite leer oder erscheint ein Fehler, die letzte Meldung fotografieren.

Auf dem Referenzgerät ersetzt der Starter einen laufenden temporären Insel-02-Test. Der Start bleibt dort manuell. Bei einer geänderten DHCP-Adresse die neue lokale IP eingeben. Der Starter prüft weiterhin den bisherigen SSH-Schlüssel. Wenn die Gerätekennung nicht passt, abbrechen und die Zuordnung prüfen.

## Frischer Aufbau auf einer zweiten Karte

Für diesen Weg sind eine leere microSD, ein Kartenleser für den Mac, ein Bildschirm, eine USB-Tastatur für den Erststart und Internet erforderlich. Die Karte wird beim Schreiben gelöscht. Die funktionierende eMMC für den Vergleich erhalten. Auf dem einzigen Gerät erst nach einem erfolgreichen Start und einer geprüften Wiederherstellung über ein späteres Überschreiben der eMMC entscheiden.

1. **R1 einrichten.command → 2** prüft das lokale Armbian-Image und den [Armbian Imager](https://github.com/armbian/imager/releases/tag/v2.5.1). Der Finder markiert die Image-Datei. Falls nötig die App in Programme ziehen und starten.
2. Im [Imager](https://docs.armbian.com/getting-started/writing-the-image/) das markierte lokale Image für **Youyeetoo R1 V3** und ausschließlich die leere microSD wählen. Größe und Namen prüfen. Schreiben und Verifikation abwarten. Die Karte auswerfen. Eine macOS-Rückfrage zum Initialisieren der Linux-Karte ablehnen.
3. R1 herunterfahren, stromlos machen, Karte einstecken und wieder einschalten. Falls der bisherige Desktop erscheint, anhalten. Der SD-Start auf diesem Board ist noch zu bestätigen.
4. Beim [Armbian-Erststart](https://docs.armbian.com/getting-started/first-boot-and-login/) einen eigenen Administrator anlegen. Den Namen **signage** für den Kiosk freilassen. Am R1 mit `hostname -I` die LAN-Adresse anzeigen und mit `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` den Fingerabdruck ablesen.
5. Am Mac **R1 einrichten.command → 3** wählen. IP und Administrator eingeben. Den SSH-Fingerabdruck mit der Anzeige am R1 vergleichen und nur bei Übereinstimmung bestätigen. Der Starter prüft das Startmedium und installiert die Grafikpakete. Für sudo kann das Passwort erneut erforderlich sein.
6. Erst bei **4/4** den R1 über `sudo reboot` neu starten. Die Vorschau soll nach der grafischen Anmeldung automatisch erscheinen. Zweimal testen. Die eMMC bleibt als bisheriges System erhalten. Für die Rückkehr herunterfahren, Strom trennen, Karte entnehmen und einschalten.

## Testumfang

Der Starter richtet die **Grafikvorschau** ein. Sie benötigt die erreichbare Staging-Seite. Die Vorschau hat noch keine eigene CMS-Kopplung, Player Config oder Offline-Wiedergabe. Die DEB wird über eine feste SHA-256-Prüfsumme geprüft. Sie ist noch nicht separat signiert. Nur im Testnetz verwenden.

Die SD-Einrichtung lädt Pakete aus den konfigurierten Armbian- und Debian-Quellen. Vor dem Vergleich Kernel, Mesa, Chromium und GPU-Beschleunigung mit der Referenz in README.md abgleichen. Für den Langzeittest erst die Kühlung montieren. Bei Problemen am R1 mit `journalctl -b -u fluxo-r1-preview -u lightdm -n 60` die letzten Meldungen prüfen.

## Lokale Prüfung

`./R1\ einrichten.command --check` prüft das DEB und die Syntax des Installers ohne SSH. Die Simulation `python3 -B test-setup.py` verwendet temporäre Verzeichnisse. Die Datei `r1.known_hosts` enthält den öffentlichen SSH-Schlüssel des Referenzgeräts. Die Dateien für SSH, DEB, Image und Imager werden separat im lokalen Testpaket abgelegt. Das Image kann alternativ im vorhandenen Mac-Archiv unter `Downloads/Fluxo-Archiv/R1-2026-12-15` bleiben.
