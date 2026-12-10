# fluxo SERVER · Ablauf und Fehlersuche

## Was bei der Einrichtung passiert

1. **Vorprüfung.** Das Programm prüft Debian 13, ARM64 und die NanoPi-Kennung,
   richtet das Konto `fluxo-####` ein und führt durch den SSH- und
   sudo-Zugangstest. Danach prüft er die Ports und das gewählte
   LAN-Subnetz. Beim Anwenden werden die Herstellerkennwörter gesperrt.
2. **Pakete.** APT installiert Debian-Updates und die benötigten Dienste. Der Assistent stellt
   die voreingestellten FriendlyELEC-Debian-Quellen auf `deb.debian.org` um
   und sichert die ursprüngliche `sources.list`. Centrifugo wird in der
   festgelegten Release-Version als offizielles ARM64-Archiv geladen und
   mit der im Installer hinterlegten Hersteller-Prüfsumme geprüft.
3. **Konfiguration.** Das Programm erzeugt Dienstdateien, validiert
   Anbieter-Konfigurationen und speichert Geräte- und Netzparameter. Der
   private WireGuard-Schlüssel und die Relay-Schlüssel bleiben auf dem
   NanoPi und werden bei Wiederholung weiterverwendet.
4. **Aktivierung.** Der Paketfilter startet vor den Fluxo-Netzdiensten.
   Der WAN-Pfad bleibt der Debian-Standardroute vorbehalten. Fluxo setzt
   die feste LAN-Adresse. Auf unterstützten Debian-Basissystemen bleibt
   diese eine LAN-Schnittstelle dafür aus NetworkManager beziehungsweise
   systemd-networkd ausgenommen. Ein bereits aktiv eingerichtetes
   ifupdown-LAN wird vor Veränderung gemeldet.
5. **Dienststart.** dnsmasq vergibt im isolierten Modus Adressen.
   `fluxo-mdns` veröffentlicht Geräte-ID und optionalen Standortalias als
   `.local`-Namen auf der LAN-IP. Caddy stellt Zertifikate für beide
   Namensformen über dieselbe lokale CA aus und liefert ausschließlich
   auf der gewählten LAN-IP über HTTPS aus.
   Der Installer prüft beim ersten Abruf der festgelegten Zeroconf-Version
   deren SHA-256-Prüfsumme. Der Dienst lädt die Bibliothek beim Start lokal.
   Centrifugo lauscht nur auf Loopback. Caddy leitet den WebSocket-Pfad
   `/connection/websocket` dorthin. Die Centrifugo-Verwaltungs-API bleibt
   lokal. Player-Tokens und Gerätekanäle werden in der späteren
   CMS-Integration zugeordnet.
6. **VPN-Kopplung.** Bei der ersten Einrichtung vom Rechner aus zeigt der
   Assistent nach Installation der WireGuard-Werkzeuge den öffentlichen
   Geräteschlüssel. Er prüft Handshake und Tunnel-Ping, bevor er Debian
   aktualisiert, den bisherigen Zugang abschaltet oder die Fluxo-Firewall
   lädt. Scheitert der Test, bleibt der Einrichtungszugang verfügbar.
   Nach der Korrektur am Hub testet der Assistent im selben Fenster
   erneut über das angeschlossene WAN-Kabel. An der lokalen
   Konsole erscheint die Kopplung nach dem Start der lokalen Dienste.
   Der Betreiber registriert mit dem Geräteschlüssel einen
   Peer am Hub, bestätigt den gespeicherten Peer und gibt Hub-Schlüssel und
   Tunnel-IPs ein. `sudo fluxo-server wireguard` setzt den Schritt bei
   Bedarf später fort. Handshake und Tunnel-Ping werden getrennt geprüft.
   Ein fehlgeschlagener WireGuard-Start ist zeitlich begrenzt. Nach einem
   Startfehler versucht systemd den Start in 30-Sekunden-Abständen erneut.
   Bei einem Offline-Kaltstart bleiben die LAN-Dienste davon unabhängig.
7. **Zertifikatsexport.** Der Tasterdienst übernimmt den USER-Taster.
   Jeder Tastendruck löscht genau einen ausgehängten USB-Stick, legt eine
   FAT32-Partition mit dem Namen `fluxo` an und exportiert das öffentliche Stammzertifikat. Ein
   Formatierungs-, Schreib- oder Aushängefehler wird im Journal gemeldet.
8. **Neustart.** Eingeschaltete Fluxo-Dienste sind in systemd registriert.
   WireGuard startet automatisch, sobald seine Konfiguration hinterlegt
   und aktiviert wurde. Spätere Systemupdates starten mit einem
   manuellen Aufruf des Installers.

## Dateien und Dienste

| Ort oder Dienst | Bedeutung |
|---|---|
| `/etc/fluxo-server/site.json` | Geräte-ID, Namen und Netzeinstellungen |
| `/etc/fluxo-server/wireguard.key` | Privater Geräteschlüssel, nur für root |
| `/etc/wireguard/fluxo.conf` | Aktive Tunnelkonfiguration, nur für root |
| `/etc/fluxo-server/Caddyfile` und `relay.json` | HTTPS und Centrifugo. Relay-Konfiguration enthält Secrets. |
| `/etc/fluxo-server/mdns.env` | LAN-Adresse und die angekündigten `.local`-Namen |
| `/var/lib/fluxo-server/caddy` | Persistente CA samt Schlüsseln und Server-Zertifikaten |
| `/var/lib/fluxo-server/content/releases` | Vollständig kopierte Inhaltsversionen |
| `/var/lib/fluxo-server/content/current` | Atomar ausgetauschter Zeiger auf die aktive Version |
| `/var/lib/fluxo-server/device/status.html` | Gerätedaten unter `/status.html`, unabhängig von der aktiven Inhaltsversion |
| `fluxo-firewall`, `fluxo-lan`, `fluxo-dns`, `fluxo-mdns` | Netztrennung, LAN-Adresse, DHCP/DNS und `.local` im isolierten LAN |
| `fluxo-web`, `fluxo-relay`, `fluxo-zert` | Caddy, Centrifugo und USER-Taster/USB |
| `fluxo-status.timer` | Schreibt etwa alle 30 Sekunden einen lokalen Betriebsbericht nach `/run/fluxo-status/status.json` |

Die Firewall lässt am isolierten LAN DHCP, DNS, mDNS über UDP 5353,
HTTPS und Ping zu. Antworten von mDNS bleiben an diesem LAN-Port.
Am WAN bleibt die Datenverbindung, einschließlich DHCP-Antworten und
Antworten an den bereits gestarteten WireGuard-Client, möglich. Neue
WAN-SSH-Verbindungen brauchen während der Einrichtung die ausdrücklich
gesetzte IPv4-Ausnahme. Sie gilt höchstens 30 Minuten ab Aktivierung und
erlischt beim Neustart oder Neuladen der Fluxo-Firewall. Im
WireGuard-Tunnel sind SSH und Ping erlaubt.
Die Schnittstellen werden nicht gebrückt, und IP-Weiterleitung zwischen
Netzen ist per Paketfilter gesperrt.

### Geräteseite

`/status.html` zeigt die aktive Inhaltsversion sowie den Stand der letzten
lokalen Prüfung. Die Box prüft ihre LAN-Adresse, HTTPS auf TCP 443 mit
der lokalen CA und allen eingerichteten Namen sowie den Centrifugo-Health-Endpunkt.
Beide Centrifugo-Listener müssen auf Loopback bleiben. Im isolierten Netz
prüft sie für DHCP, DNS und mDNS den Dienst, die vorgesehene Konfiguration und
die lauschenden Ports. Im Kundennetz sind diese drei Dienste deaktiviert.
Der Bericht zeigt auch den geladenen Paketfilter, die Bereitschaft des
Zertifikatstasters, eine eingerichtete WAN-SSH-Wartungsfreigabe und den
WireGuard-Status anhand von WAN-Link, Standardroute und letztem Handshake.

Die Statusdaten kommen über denselben HTTPS-Ursprung wie die Geräteseite.
Nach rund anderthalb Minuten ohne frischen Bericht zeigt die Seite
die Prüfdaten als nicht verfügbar an. Der Bericht enthält keine Schlüssel
oder Zugangsdaten. Für die Abnahme am Player bleiben DHCP-Adressvergabe,
Namensauflösung, Zertifikatsvertrauen und Wiedergabe separat zu prüfen.

Der eingerichtete Android-Player meldet im Vordergrund etwa alle 30 Sekunden
seine ID per HTTPS an die Adresse der Startseite, falls diese direkt im LAN
erreichbar ist. Caddy nimmt die Meldung über den bestehenden LAN-Port 443
entgegen. Der Statusdienst liest die Zeitstempel aus dem begrenzten flüchtigen
Kontaktprotokoll in `/run/fluxo-web`. Die Geräteseite zeigt Kontakte aus den
letzten zwei Minuten. Wenn Player und Server die Displaymeldung unterstützen,
steht dort zusätzlich der von Android gemeldete Modus mit Auflösung und
Bildrate. Die Meldung lässt sich auch bei einer fehlerhaften Ausspielung
empfangen, solange die App und ihre LAN-Verbindung laufen. Sie dient der
lokalen Diagnose. Das Bild am Panel wird separat geprüft.
Für die Zuordnung und Steuerung im CMS ist die authentifizierte Kopplung
vorgesehen.

Ab fluxo PLAYER 0.1.27 kann die Statusseite zusätzlich **Konfigurieren**
anzeigen. Der [Büroassistent](../player/README.md#orbsmart-im-büro-einrichten)
registriert dafür die feste Player-IP und den Fingerabdruck des
Gerätezertifikats. Der Server prüft beides beim Statuslauf. Er verlinkt
erreichbare registrierte Boxen direkt über HTTPS. Beim Entfernen einer Box
`sudo fluxo-server remove-player PLAYER_IP` ausführen. Nach einem IP-Wechsel
den Player mit dem Assistenten erneut registrieren.

### Zertifikatsrotation

Firefox und andere Clients vertrauen der öffentlichen Stamm-CA, die der
Zertifikatstaster als `fluxo-####-ca.crt` exportiert. Caddy stellt damit
kurzlebige Serverzertifikate für die eingerichteten Namen aus und erneuert
sie automatisch im lokalen Netz. Die Stamm-CA bleibt für reguläre
Erneuerungen gültig. Eine im Browser gespeicherte Ausnahme bezieht sich
auf ein einzelnes Zertifikat und eignet sich daher nur für das aktuelle
Zertifikat. Für den Dauerbetrieb die Stamm-CA importieren und eine
vorhandene Ausnahme für die Adresse entfernen.

`/var/lib/fluxo-server/caddy` enthält den dauerhaften Zertifikatsspeicher
einschließlich der Schlüssel der Box. Bei Updates und beim Wechsel der
Systempartition muss dieser Speicher erhalten bleiben. Beim geplanten
Tausch der Stamm-CA zuerst die neue öffentliche CA zusätzlich auf den
Clients installieren, dann den Server umstellen. Beide lokalen Namen
mit der neuen CA prüfen und danach die alte CA aus den Vertrauensspeichern
der Clients entfernen.

[Caddy · Lokales HTTPS und automatische Erneuerung](https://caddyserver.com/docs/automatic-https#local-https)

`df -h / /var/lib/fluxo-server` zeigt nach der Einrichtung, wie viel
Platz das konkrete Herstellerimage für Dienste und Inhalte bereitstellt.
Bei großen späteren Paketen diese Belegung vor der Übernahme prüfen.
Beim nächsten Import räumt der Server unvollständige Kopien eines
abgebrochenen Imports auf. Vollständige Inhaltsversionen sammeln sich
auf dem Gerät an. Dafür ist eine Aufbewahrungsregel vor der Serie offen.

## In welcher Reihenfolge prüfen

| Beobachtung | Erwartung / nächster Blick |
|---|---|
| `sudo fluxo-server status` | Geräte-ID, LAN-IP, Dienste, Inhaltsversion und ggf. letzter Handshake. |
| `sudo fluxo-server check` | HTTPS für alle Namen und Relay-Health bestehen. Ein fehlender Taster wird sichtbar. |
| `sudo fluxo-server ping` | WAN-Gateway erreichbar. Bei konfiguriertem VPN antwortet zusätzlich die Tunnel-IP des Hubs. |
| LAN-Test am angeschlossenen Client | IPv4 aus dem Pool, keine DHCP-Standardroute, beide `.local`-Namen zeigen mit abgezogenem WAN auf die LAN-IP. HTTPS funktioniert nach CA-Import. |
| USB-Test am Gerät | Die rote LED blinkt beim Export schnell. Drei Pulse bestätigen das Aushängen, zwei lange Pulse zeigen einen Fehler an. |
| Neustart | Zuerst mit abgezogenem WAN starten und im LAN ausspielen. Danach WAN verbinden und Handshake, Tunnel-Ping und eine neue Schlüsselanmeldung prüfen. |

```sh
sudo journalctl -b -u fluxo-lan -u fluxo-dns -u fluxo-mdns -u fluxo-firewall --no-pager
sudo journalctl -b -u fluxo-web -u fluxo-relay -u fluxo-zert --no-pager
sudo journalctl -b -u wg-quick@fluxo --no-pager
sudo wg show fluxo
```

Wird der USER-Taster vom Kernel nicht gemeldet, bleibt der manuelle
USB-Export verfügbar. Der Tasterdienst protokolliert den Befund. Zeigt
Caddy draußen einen Zertifikatfehler, muss der Player genau der
Stamm-CA dieser Box vertrauen und den eingerichteten Hostnamen verwenden.

## Fernwartung

Im Betrieb baut der Server WireGuard ausgehend zum Fluxo-Hub auf. SSH
ist über die Tunnel-IP erreichbar. Der Server akzeptiert für SSH
persönliche öffentliche Schlüssel. Root-Anmeldung, Passwort-SSH und
SSH-Weiterleitung am NanoPi sind gesperrt. Am Player-LAN und am
öffentlichen WAN gibt es keine dauerhafte SSH-Freigabe.

Der vorgesehene Fernwartungsweg führt vom Techniker über einen
abgesicherten SSH-Sprungserver zur Tunnel-IP. Die Verbindungsquelle am
NanoPi muss die Tunnel-IP des WireGuard-Hubs sein, da sie die einzige
erlaubte Gegenadresse ist. Ein Ping zum Hub prüft den Tunnel. Zur
Abnahme gehört zusätzlich eine erfolgreiche SSH-Anmeldung von einem
Technikerrechner über den vorgesehenen Weg. Der Zugang zur
WireGuard-Webverwaltung allein stellt diesen Weg nicht her.

Für die Prüfung am Technikerrechner verbindet sich SSH über den
eingerichteten Sprungserver mit der Tunnel-IP der Box. Beim aktuellen
Hub liegen die WireGuard-Schnittstellen im Container. Der Sprungserver
braucht daher einen freigegebenen Pfad, der den SSH-Verkehr aus Sicht
des NanoPi von der Tunnel-IP des Hubs kommen lässt. Ein eigener
Techniker-Peer allein genügt bei der aktuellen Gegenstellenroute am
NanoPi nicht.

```sh
ssh -J TECHNIKER@SPRUNGSERVER fluxo-1001@10.213.67.2
sudo SSH_CONNECTION="$SSH_CONNECTION" fluxo-server check --from-vpn
sudo fluxo-server close-wan
sudo SSH_CONNECTION="$SSH_CONNECTION" fluxo-server check --from-vpn --expect-closed-wan
```

In der Ersteinrichtung die Prüfung im zweiten Terminal durchführen und
die Schließung im laufenden Assistenten bestätigen. Der separate
`close-wan`-Aufruf ist für die Zeit nach Abschluss des Assistenten.

Für befristete Fernwartung bietet sich eine Freigabe am Sprungserver an,
die zentral pro Techniker und Ziel gesetzt, protokolliert und nach
Ablauf automatisch entfernt werden kann. Damit bleiben die Firewall
des NanoPi und seine LAN-Statusseite unverändert. Der Sprungserver und
seine zeitlich begrenzten Freigaben sind ein eigener Arbeitsschritt.
Wenn WireGuard oder die Internetverbindung ausfallen, erfordert
Fernwartung einen separaten, vom Standort freigegebenen Zugangsweg.

## Freigabe am Einsatzort

1. WireGuard-Handshake und Ping durch den Tunnel prüfen. Vom vorgesehenen
   Administrationszugang aus eine neue Schlüsselanmeldung testen und
   nach dem Zugangstest die direkte WAN-Ausnahme mit
   `sudo fluxo-server close-wan` schließen. Die Ausnahme läuft auch
   ohne diesen Befehl nach 30 Minuten ab.
2. Am Player-Gerät DHCP oder die Kundennetzkonfiguration und die lokale
   DNS-Auflösung prüfen. Einen entbehrlichen Stick für den Zert-Knopf
   verwenden, da die Taste den Stick formatiert. LED und
   Aushängen prüfen, die CA importieren und den Server über HTTPS öffnen.
3. Einen echten Inhaltsexport mit der Kiosk-URL im Browser abspielen.
   WAN kurz trennen, die URL neu laden und lokale Medien sowie die
   Eingaben des Inhalts prüfen. Falls die Android-App vorgesehen ist,
   denselben Test in der App durchführen. WAN wieder anschließen und
   prüfen, ob der Tunnel von selbst zurückkommt.
4. Am Prüfaufbau einmal den üblichen Betriebsablauf simulieren. Während
   der Wiedergabe die Stromversorgung trennen und wieder einschalten. Den
   Power-Knopf dabei unberührt lassen. Prüfen, ob NanoPi und Player von
   selbst starten, der Tunnel zurückkommt und dieselbe Inhaltsversion
   wieder abgespielt wird. Einen weiteren Durchlauf bei getrenntem WAN
   durchführen und prüfen, ob der Player lokal starten kann.

Das offizielle Debian-Image ermöglicht den Neustart der Fluxo-Dienste.
Für automatische Wiederherstellung per A/B und die automatische Übernahme
signierter CMS-Pakete stehen eigene Umsetzungsschritte aus. Lokale
Inhaltspakete können mit `sudo fluxo-server publish` eingespielt werden.

## Vorbereitung des Serienimages

Heute besteht der wiederholbare Stand aus dem offiziellen Debian-13-Core-
Image, dem Fluxo-Installer und einem optionalen Debian-Paketcache. Das
Update ist Teil der Installation. Beim künftigen Serienimage wird der
freigegebene Debian-Paketstand bereits beim Erstellen des Images
installiert und zusammen mit Basis-Image, Prüfsummen und Fluxo-Version
festgehalten. Der Bootloader und der Board-Kernel werden für das
Zielmodell separat freigegeben.

Ein Serienimage wird aus einer sauberen Herstellerbasis gebaut. ID,
Anzeigename, Maschinenkennung, SSH-Hostschlüssel, Standort-CA und
WireGuard-Schlüssel werden pro Gerät erzeugt. Das Image enthält keine
Kennwörter, DHCP-Leases, Standortdaten oder Kundendateien. Vor der
Freigabe auf einem frisch geflashten Board einmal den kompletten Ablauf
mit Internet, Neustart und anschließendem Offlinebetrieb abnehmen.

System und Gerätekonfiguration liegen auf dem internen eMMC. Für
zusätzlichen Medienspeicher ist microSD vorgesehen. Der Wechsel im
laufenden Betrieb braucht eine eigene geprüfte Datenmigration. USB-A
dient dem Zertifikatsexport, der den angeschlossenen Stick formatiert.

## Ohne CMS-Oberfläche testen

Mit `sudo fluxo-server status` die aktive Version und mit
`sudo fluxo-server check --expect-vpn` HTTPS, Centrifugo und WireGuard
prüfen. Anschließend eine kleine HTML-Datei als eigenes Paket über
`sudo fluxo-server publish` einspielen und im Browser am Player-LAN öffnen.
Die separate Seite `/status.html` zeigt weiterhin die Gerätedaten und Betriebsprüfungen. Für
Centrifugo lassen sich Anmeldung, Abonnement und eine
Testnachricht über einen eigenen Testkanal prüfen. Der Token- und
Freigabeablauf des CMS wird bei der späteren Integration abgenommen.

## Prüfungen im Projekt ausführen

Die Python-Prüfungen brauchen Python 3.11 oder neuer. Die Laufzeittests
bekommen ausschließlich temporäre Dateien und lokale Loopback-Ports.

```sh
python3 -m unittest discover -s tests -v
PYTHONPATH=. python3 tests/smoke_https.py
PYTHONPATH=. python3 tests/smoke_relay.py /pfad/zum/verifizierten/centrifugo
```
