# Fluxo Server · Ablauf und Fehlersuche

## Was bei der Einrichtung passiert

1. **Vorprüfung.** Das Programm prüft Debian 13, ARM64 und die NanoPi-Kennung,
   liest die Netzwerkschnittstellen aus und prüft das gewählte LAN-Subnetz.
2. **Pakete.** Apt installiert die Debian-Dienste. Der Assistent stellt
   die voreingestellten FriendlyELEC-Debian-Quellen auf `deb.debian.org` um
   und sichert die ursprüngliche `sources.list`. Centrifugo wird in der
   festgelegten Release-Version als offizielles ARM64-Archiv geladen und
   mit SHA-256 gegen die veröffentlichte Prüfsummenliste geprüft.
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
5. **Dienststart.** dnsmasq vergibt im isolierten Modus Adressen. Caddy
   liefert ausschließlich auf der gewählten LAN-IP über HTTPS aus.
   Centrifugo lauscht nur auf Loopback. Caddy leitet den WebSocket-Pfad
   `/connection/websocket` dorthin. Die Centrifugo-Verwaltungs-API bleibt
   lokal. Player-Tokens und Gerätekanäle werden in der späteren
   CMS-Integration zugeordnet.
6. **VPN-Kopplung.** Der Assistent zeigt nach dem Start der lokalen Dienste
   den öffentlichen Geräteschlüssel. Der Betreiber registriert damit einen
   Peer am Hub, bestätigt den gespeicherten Peer und gibt Hub-Schlüssel und
   Tunnel-IPs ein. `sudo fluxo-server wireguard` setzt den Schritt bei
   Bedarf später fort. Handshake und Tunnel-Ping werden getrennt geprüft.
7. **Zertifikatsexport.** Der Tasterdienst übernimmt den USER-Taster.
   Jeder Tastendruck löscht genau einen ausgehängten USB-Stick, legt eine
   FAT32-Partition mit dem Namen `fluxo` an und exportiert das öffentliche Stammzertifikat. Ein
   Formatierungs-, Schreib- oder Aushängefehler wird im Journal gemeldet.
8. **Neustart.** Eingeschaltete Fluxo-Dienste sind in systemd registriert.
   WireGuard startet automatisch, sobald seine Konfiguration hinterlegt
   und aktiviert wurde. Systemupdates selbst werden nicht automatisch
   installiert.

## Dateien und Dienste

| Ort oder Dienst | Bedeutung |
|---|---|
| `/etc/fluxo-server/site.json` | Geräte-ID, Namen und Netzeinstellungen |
| `/etc/fluxo-server/wireguard.key` | Privater Geräteschlüssel, nur für root |
| `/etc/wireguard/fluxo.conf` | Aktive Tunnelkonfiguration, nur für root |
| `/etc/fluxo-server/Caddyfile` und `relay.json` | HTTPS und Centrifugo. Relay-Konfiguration enthält Secrets. |
| `/var/lib/fluxo-server/caddy` | Persistente CA samt Schlüsseln und Server-Zertifikaten |
| `/var/lib/fluxo-server/content/releases` | Vollständig kopierte Inhaltsversionen |
| `/var/lib/fluxo-server/content/current` | Atomar ausgetauschter Zeiger auf die aktive Version |
| `/var/lib/fluxo-server/device/status.html` | Gerätedaten unter `/status.html`, unabhängig von der aktiven Inhaltsversion |
| `fluxo-firewall`, `fluxo-lan`, `fluxo-dns` | Netztrennung, LAN-Adresse und lokaler DHCP/DNS |
| `fluxo-web`, `fluxo-relay`, `fluxo-zert` | Caddy, Centrifugo und USER-Taster/USB |
| `fluxo-status.timer` | Aktualisiert den VPN-Status der Geräteseite im flüchtigen `/run` anhand des letzten WireGuard-Handshakes und der WAN-Route |

Die Firewall lässt am isolierten LAN DHCP, DNS, HTTPS und Ping zu.
Am WAN bleibt die Datenverbindung, einschließlich DHCP-Antworten und
Antworten an den bereits gestarteten WireGuard-Client, möglich. Neue
WAN-SSH-Verbindungen brauchen während der Einrichtung die ausdrücklich
gesetzte MAC-IP-Ausnahme. Im WireGuard-Tunnel sind SSH und Ping erlaubt.
Die Schnittstellen werden nicht gebrückt, und IP-Weiterleitung zwischen
Netzen ist per Paketfilter gesperrt.

`df -h / /var/lib/fluxo-server` zeigt nach der Einrichtung, wie viel
Platz das konkrete Herstellerimage für Dienste und Inhalte bereitstellt.
Bei großen späteren Paketen diese Belegung vor der Übernahme prüfen.

## In welcher Reihenfolge prüfen

| Beobachtung | Erwartung / nächster Blick |
|---|---|
| `sudo fluxo-server status` | Geräte-ID, LAN-IP, Dienste, Inhaltsversion und ggf. letzter Handshake. |
| `sudo fluxo-server check` | HTTPS für alle Namen und Relay-Health bestehen. Ein fehlender Taster wird sichtbar. |
| `sudo fluxo-server ping` | WAN-Gateway erreichbar. Bei konfiguriertem VPN antwortet zusätzlich die Tunnel-IP des Hubs. |
| LAN-Test am angeschlossenen Client | IPv4 aus dem Pool, DNS zeigt beide Namen auf die LAN-IP, HTTPS nach CA-Import erreichbar. |
| USB-Test am Gerät | Die rote LED blinkt beim Export schnell. Drei Pulse bestätigen das Aushängen, zwei lange Pulse zeigen einen Fehler an. |
| Neustart | WAN/LAN, DHCP, HTTPS, Relay und nach Peer-Kopplung WireGuard wieder aktiv. |

```sh
sudo journalctl -b -u fluxo-lan -u fluxo-dns -u fluxo-firewall --no-pager
sudo journalctl -b -u fluxo-web -u fluxo-relay -u fluxo-zert --no-pager
sudo journalctl -b -u wg-quick@fluxo --no-pager
sudo wg show fluxo
```

Wird der USER-Taster vom Kernel nicht gemeldet, bleibt der manuelle
USB-Export verfügbar. Der Tasterdienst protokolliert den Befund. Zeigt
Caddy draußen einen Zertifikatfehler, muss der Player genau der
Stamm-CA dieser Box vertrauen und den eingerichteten Hostnamen verwenden.

## Freigabe am Einsatzort

1. WireGuard-Handshake und Ping durch den Tunnel prüfen. Vom vorgesehenen
   Administrationszugang aus eine neue Verbindung zum NanoPi testen. Das
   Herstellerpasswort ersetzen und nach dem Zugangstest die temporäre
   WAN-SSH-Freigabe mit `sudo fluxo-server close-wan` schließen.
2. Am echten Player DHCP oder die Kundennetzkonfiguration und die lokale
   DNS-Auflösung prüfen. Einen entbehrlichen Stick für den Zert-Knopf
   verwenden, da die Taste den Stick formatiert. LED und
   Aushängen prüfen, die CA importieren und den Server über HTTPS öffnen.
3. Einen echten Inhaltsexport abspielen. WAN kurz trennen und prüfen, ob
   die lokale Ausspielung weiterläuft. WAN wieder anschließen und prüfen,
   ob der Tunnel von selbst zurückkommt.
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

## Ohne CMS-Oberfläche testen

Mit `sudo fluxo-server status` die aktive Version und mit
`sudo fluxo-server check --expect-vpn` HTTPS, Centrifugo und WireGuard
prüfen. Anschließend eine kleine HTML-Datei als eigenes Paket über
`sudo fluxo-server publish` einspielen und im Browser am Player-LAN öffnen.
Die separate Seite `/status.html` zeigt weiterhin die Gerätedaten. Für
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
