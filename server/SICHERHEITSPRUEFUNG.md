# Sicherheitsprüfung der Gerätefreigabe

Stand 15.12.2026 · Fluxo Server 0.1.52 · Entwicklungsstand vor Geräteabnahme

## Entscheidung für den Pilotbetrieb

Die Funktion kann im abgetrennten Testnetz geprüft werden. Für Behörden
und Finanzinstitute empfehlen wir die Standortsperre, bis die zuständige IT
den konkreten Aufbau, die Datenflüsse und die Betriebsprozesse freigegeben hat.
Die Prüfungen betreffen den Server, die zugehörige Weboberfläche und
ausgewählte Schnittstellen. Eine vollständige Produktprüfung, unabhängige
Zertifizierung und Abnahme am Standort stehen aus.

## Standortsperre

Die folgenden Schritte sind für die autorisierte Standortadministration
auf dem SERVER vorgesehen. Vor dem Anschluss an das Kundennetz durchführen.

1. In **Server Config → Network and certificate → Other devices on the
   Player LAN** alle Haken entfernen, auch bei inaktiven Geräten.
2. Die Sperrdatei mit Root-Rechten anlegen und den Status aktualisieren.
   Damit dürfen auch angemeldete Webadministratoren keine neue allgemeine
   Internetfreigabe erteilen. Der Widerruf bleibt möglich.

   ```sh
   sudo touch /etc/fluxo-server/internet-disabled
   sudo systemctl start fluxo-status.service
   sudo fluxo-server check --expect-closed-wan --expect-no-device-internet
   ```

3. Die Ausgabe für die Standortakte sichern. Bei einem Fehler keine Freigabe
   erteilen. Den Test nach Neustart und nach jedem Update wiederholen.
   Zusätzlich mit einem separaten Testgerät die Sperre und die lokale
   Wiedergabe prüfen.

Der Zusatztest gilt ausschließlich im isolierten Player-LAN. Er verlangt eine
wirksame Sperrdatei, einen aktuellen Status, leere gespeicherte Berechtigungen
und leere aktive Gerätemengen in nftables. Er prüft die verwaltete
Firewall-Datei, die Standardregeln für eingehende und weitergeleitete Pakete
sowie die globalen und schnittstellenbezogenen Weiterleitungsschalter für
IPv4 und IPv6. Er ersetzt keine Prüfung des gesamten laufenden Regelwerks.
Im Modus **Kundennetz** verantwortet die Standort-IT das Routing.

Eine nachträglich angelegte Sperrdatei unterbindet vorhandene Freigaben mit
dem nächsten erfolgreichen Statuslauf. Gespeicherte Einträge bleiben
sichtbar und können nach Aufhebung der Sperre wieder aktiv werden. Vor einer
genehmigten Aufhebung deshalb alle Einträge widerrufen und den Zusatztest
erfolgreich abschließen. Nur die Systemadministration darf die Sperrdatei
entfernen. Anschließend den Statusdienst erneut starten.

## Prüfprotokoll

| Bereich | Ergebnis und Nachweis |
|---|---|
| Weboberfläche | Anmeldung, Abbruch, Bestätigung, Neuladen und Widerruf mit Testdaten in Chrome bei 1320, 820 und 375 Pixeln geprüft. Die beiden kleineren Ansichten nutzten Touch-Eingabe. Keine unerwarteten Browserfehler. |
| Rechte | HTTPS-Tests mit Caddy prüfen Anmeldung und Herkunft der Anfrage. Eine aktive Sitzung allein reicht für eine neue Freigabe nicht aus. Eine gesperrte Passworteingabe verhindert keinen Widerruf. |
| Trennung | Debian 13 ARM64 in einer virtuellen Maschine ohne externe Netzkarte. Echte Dienste für DHCP, nftables und den lokalen Unix-Socket, simulierte LAN- und WAN-Segmente. Nur das freigegebene Gerät erreicht das Testziel. Private Ziele, eine separat geroutete öffentliche Testadresse und eine abweichende Quell-IP bleiben gesperrt. |
| Entzug | Eine bestehende TCP-Verbindung über NAT konnte nach dem Widerruf keine Daten mehr übertragen. DHCP entfernte Gateway und externe DNS-Server bei der nächsten Lease des Testclients. |
| Ausfälle | Bei ausgebliebener Erneuerung waren nach 92 Sekunden die auf 90 Sekunden begrenzten Einträge leer. Die temporäre VM nutzte für den Statusdienst den Aufruf der Freigabelogik unter dessen Dienstbeschränkungen. Beschädigte Regeln und Dienstfehler wurden zusätzlich mit Testdateien geprüft. |
| Update | Migration der geprüften Firewall-Vorlagen, Abbruch bei fremden oder unsicheren Dateien und Wiederherstellung der alten Firewall bei fehlgeschlagenem Dienststart mit Testdaten geprüft. Die explizite Neueinrichtung ist ein eigener Vorgang. |
| CMS und Player | Acht signierte Testaufträge mit Ziel- und Signaturprüfung, Empfangsbestätigung, CMS-Protokollbereinigung und Offline-Neustart mit Versionsrückkehr geprüft. Player-Proxy mit TLS-Testgerät geprüft. PLAYER-Einrichtung, Flash und Zertifikatsimport verwendeten Testdaten. Android Release-Lint ergab 0 Fehler und 8 Warnungen zu API-Nutzung, Ressourcen und Darstellung. |

Der Geräteabgleich nutzt IP- und MAC-Adressen. Ein gültiger DHCP-Eintrag
oder eine aktuell erreichbare statische Adresse ermöglicht die Erteilung.
Eine widersprüchliche Zuordnung verhindert die Freigabe. Die Registrierung
als Player entfernt bestehende Freigaben für diese IP. Die Freigabe gilt
für ausgehende öffentliche IPv4-Verbindungen über den WAN-Port, auch auf
unüblichen Ports. Die DHCP-Optionen verwenden `1.1.1.1` und `9.9.9.9`.
Wenn diese externen DNS-Server am Standort unzulässig sind, muss die
Administration die allgemeine Freigabe gesperrt lassen.

## Offene Nachweise vor einem Produktiveinsatz

- **Identitäten und Verwaltung.** Die Server Config verwendet ein gemeinsames
  Passwort. Die erneute Eingabe ist kein zweiter Faktor. Für sensible
  Standorte personenbezogene Konten, rollenbezogene Rechte, MFA und
  einen getrennten Verwaltungszugang durchsetzen. Derzeit teilen sich
  Server und weitergeleitete Player dieselbe Browser-Origin. Die
  Browserrichtlinien begrenzen die erlaubten Skripte und Ziele.
- **Netz.** IP und MAC sind nachahmbar. Geräteidentität am Switch und
  Netzsegmentierung unabhängig absichern. Kommunikation im selben
  LAN verläuft unter Umständen direkt zwischen Geräten. Die Sperrdatei
  umfasst weder den eigenen Verkehr des Servers noch die separat
  konfigurierten Live-Daten, Player-Webseiten, CMS- und VPN-Verbindungen.
  Diese Datenflüsse einschließlich DNS bei der Standort-Firewall freigeben
  oder unterbinden. Änderungen am Routing werden erst beim Abgleich erfasst.
- **Protokolle.** Im Systemjournal verknüpft die Kennung `device` die
  Webanfrage mit dem Eintrag des lokalen Dienstes. Zur Auswertung dient
  `sudo journalctl -u fluxo-player-settings.service -u 'fluxo-internet@*.service' --since today`.
  Quelladresse, Aktion, Zielkennung, Zeitpunkt und Ergebnis erlauben eine
  technische Zuordnung. Eine persönliche Zuordnung ist damit nicht belegt.
  Das CMS übernimmt ausgewählte abgewiesene Zugriffe für 90 Tage. Das lokale
  Journal für Änderungen unterliegt eigenen Größen- und Zeitgrenzen. Vor Ort
  verschlüsselte, manipulationsgeschützte zentrale Ablage, Auswertung und
  datenschutzgerechte Löschfristen vereinbaren.
- **Geräte und Lieferkette.** Signiertes Paket, Versionsstand, Schlüsselverwaltung,
  Firmware, Betriebssystem, Abhängigkeiten und Integritätsprüfung auf der
  Zielhardware verifizieren. Der lokale Dateiabgleich kann gegen einen
  privilegierten Angreifer keinen unabhängigen Bootnachweis liefern.
  Vor der Freigabe auch Stromunterbrechung, Offlinebetrieb und Wiederanlauf
  auf Testgeräten nachweisen.

## Prüfmaßstab

Ausgewählte Kontrollen orientieren sich an
[BSI IT-Grundschutz NET.3.2 Firewall](https://www.bsi.bund.de/SharedDocs/Downloads/DE/BSI/Grundschutz/IT-GS-Kompendium_Einzel_PDFs_2023/09_NET_Netze_und_Kommunikation/NET_3_2_Firewall_Edition_2023.pdf?__blob=publicationFile&v=4),
[OWASP ASVS 5.0](https://owasp.org/projects/ASVS) und für
Finanzunternehmen an [Verordnung (EU) 2024/1774, insbesondere Art. 12, 13 und 21](https://eur-lex.europa.eu/eli/reg_del/2024/1774/oj/eng).
Die zuständige Stelle legt die anwendbaren Anforderungen und akzeptablen
Restrisiken für die konkrete Installation fest.
