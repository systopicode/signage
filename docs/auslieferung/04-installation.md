# 4 · Installation und Wiederherstellung

[Einrichtung, Werksfreigabe und Übergabe](../../EINRICHTUNG.md)

[Vertrauenspersonen und Wartungszugänge](../../EINRICHTUNG.md#freigaben-und-wartung) · Noch nicht für die Auslieferung freigegeben.

## Verbindliche Unterscheidung

| Ziel | System / Routine | Noch keine Freigabe für |
|---|---|---|
| fluxo SERVER | Debian 13 Core, `server/setup.sh` bzw. `server/setup.cmd` | vollständigen Erstaufbau auf frisch installiertem Windows/Ubuntu einschließlich USB-Treiber |
| fluxo PLAYER mit 32 GB eMMC | aktuell Armbian Ubuntu 26.04 Minimal, `player/r1/setup-r1.sh` bzw. `.cmd` | fabrikneues Android, leere/unbekannte eMMC, Debian-13-Serienimage |
| fluxo PLAYER, Android | bestehendes Android plus signierte APK, `player/setup-player.py` | universelles Firmware-Flashing beliebiger Android-Boards |

Der PLAYER-USB-Assistent akzeptiert nur die bekannte PLAYER-Armbian-Kennung und das passende Speicherlayout.
USB-Chip-ID und 32-GB-Speicher allein beweisen das Boardmodell nicht. Die Ablehnung eines fabrikneuen
Boards ist beabsichtigt; keine Prüfung entfernen, um trotzdem schreiben zu können.

## Einrichtungsrechner ohne vorausgesetzten Ist-Zustand

1. Vollständigen, zusammengehörigen Einrichtungsordner kopieren. Firmware, Loader, signiertes Paket,
   Signatur und öffentlicher Release-Schlüssel müssen zum vorgesehenen Modell und Softwarestand passen.
   Für den PLAYER gehören `preflight.py`, `certificate.py`, `flash_r1.py` und `first_boot.py` dazu.
2. **Windows:** SERVER über `server/setup.cmd` (OpenSSH/Python-Einrichtung enthalten).
   PLAYER über `player/r1/setup-r1.cmd`; dafür zuerst Ubuntu unter WSL 2 bereitstellen.
   WSL-LAN und USB sind getrennte Wege: Der Starter bindet kein USB-Gerät automatisch an WSL.
   Den physischen USB-Ablauf auf Windows erst nach eigener Abnahme als unterstützt ausweisen.
3. **Ubuntu:** SERVER über `server/setup.sh`; der Starter installiert nötigenfalls Python und OpenSSH.
   Für PLAYER `sudo apt install python3 bash openssh-client openssl`, dann `bash setup-r1.sh --preflight`.
   Für USB zusätzlich `rkdeveloptool` aus der Paketverwaltung und passende USB-Zugriffsrechte bereitstellen.
4. **macOS:** passende Python-Installation und SSH; PLAYER benötigt zur Signaturprüfung OpenSSL 3.
   `brew install openssl@3`, sofern Homebrew bereits eingerichtet ist. Apple-LibreSSL genügt nicht.
5. PLAYER: `bash setup-r1.sh --preflight` prüft ausschließlich lokale LAN-Werkzeuge.
   `bash setup-r1.sh --check` prüft zusätzlich die vorhandenen Pakete, Signaturen, Firmware und USB-Dateien.
   Beide Schritte verbinden kein Gerät. Bei einer fehlenden oder veränderten Datei stoppen.

## Einrichtung in der Werkstatt

- Modell, Boardrevision, Netzteil und Gerät-ID erfassen. Standort-ID und Player-ID nicht verwechseln.
- Monitor und Maus für die Android-Ersteinrichtung bereithalten. Android-Menüs in der tatsächlichen
  englischen Geräteversion dokumentieren; „Additional settings“ kann eine zweite Einstellungs-App öffnen.
  Entwickleroptionen/USB-Debugging müssen auf dem Gerät aktiviert werden. ADB-Vertrauen auf dem Gerät bestätigen.
- Passendes Datenkabel verwenden. Ladefähigkeit beweist keine USB-Datenverbindung.
  Rockchip-OTG-Flashing und normales Android-ADB sind unterschiedliche Verfahren.
- Erstzugang nur direkt oder im isolierten Einrichtungsnetz. SSH-Gerätefingerabdruck prüfen.
  Neue Device-ID, Wartungszugang und Player-PIN im Assistenten festlegen; Geheimnisse in den Passworttresor.
- Signierte Software installieren, öffentliche CA im SERVER-Setup auf FAT32-Stick exportieren und am PLAYER gegen das freigegebene Standortprofil prüfen, CMS verbinden, reale Zielseite setzen.
  Standardsystem, Konten und Zertifikate nicht von der aktuellen Referenzinstallation voraussetzen.
- Vor Versand Werkzugang schließen, temporäre Freigaben entfernen und Wartung über WireGuard prüfen.
  Ein Standortbenutzer darf nach einem normalen Kaltstart nichts bestätigen oder öffnen müssen.

## Sicherung / Wiederherstellung

Die vorhandene PLAYER-Routine sichert vor dem Überschreiben den gesamten adressierbaren eMMC-Nutzerspeicher,
prüft ihn durch erneutes Auslesen sowie SHA-256 und vergleicht das geschriebene Image durch Rücklesen.
Diese Sicherung kann Zugangsdaten und private Schlüssel enthalten: verschlüsselt, zugriffsbeschränkt
und einem eindeutigen Gerät zugeordnet verwahren. Eine SHA-256-Datei ersetzt keine Signatur oder
vertrauenswürdige Herkunft. Keine fremden Gerätesicherungen zur Kloninstallation verwenden.

Ein automatischer Rückspielweg der Vollsicherung ist noch nicht freigegeben. Bis zur separaten Abnahme
keine „Ein-Klick-Wiederherstellung“ versprechen. Die Sicherung muss erhalten bleiben, auch wenn das
Schreiben oder der erste Start fehlschlägt. Nicht bei laufendem Flashen Strom/USB abziehen.

Beim SERVER gilt: System-Neuinstallation ersetzt die Gerätekonfiguration und kann eine neue lokale CA
und neue WireGuard-Schlüssel erzeugen. Das ist keine transparente Wiederherstellung. Entweder eine
geprüfte vollständige Sicherung einschließlich geschützter CA-Daten wiederherstellen oder den Standort
neu freigeben, VPN-Peer und Player-Vertrauen erneuern; siehe CERT-Ablauf.

## Noch am realen Aufbau abzunehmen

- Je ein vollständiger Durchlauf auf einem frischen Windows- und Ubuntu-Rechner, einschließlich Treiber,
  Kabel/OTG, Signaturprüfung, Erstkonto, neuem PIN und geschlossenem Werkzugang.
- Fabrikneues PLAYER-Board statt vorhandener Armbian-Referenz: genehmigter Hersteller-Erstflashweg.
- Wiederherstellung aus Sicherung auf separat identifiziertem Testgerät und Rückkehr zur Wiedergabe.
- Kaltstart nach Stromverlust ohne Benutzeraktion, HDMI-Neuverbindung, Netz-/VPN-Unterbrechung,
  tatsächlicher Monitor und dauerhaft erreichbarer Wartungszugang.

Offline-Tests der Schutzabfragen ersetzen keinen dieser Hardware-/Betriebssystemtests.
