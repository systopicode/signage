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
| `/var/lib/fluxo-server/content/releases` | Aktive manuelle Inhaltsversion und bis zu eine Rückfallversion |
| `/var/lib/fluxo-server/content/current` | Atomar ausgetauschter Zeiger auf die aktive Version |
| `/var/lib/fluxo-server/device/status.html` | Server-Config unter `/config/`, unabhängig von der aktiven Inhaltsversion |
| `fluxo-firewall`, `fluxo-lan`, `fluxo-dns`, `fluxo-mdns` | Netztrennung, LAN-Adresse, DHCP/DNS und `.local` im isolierten LAN |
| `fluxo-web`, `fluxo-relay`, `fluxo-zert` | Caddy, Centrifugo und USER-Taster/USB |
| `fluxo-status.timer` | Schreibt etwa alle 30 Sekunden einen lokalen Betriebsbericht nach `/run/fluxo-status/status.json` |
| `fluxo-tls-clock.timer` | Prüft die lokale HTTPS-Kette nach dem Start und nach Sprüngen der Systemzeit |

Manuelle Veröffentlichungen und Fluxo-Softwareupdates räumen alte manuelle
Inhaltsversionen auf. Der CMS-Agent verwaltet seine Versionsdateien separat.

Die HTTPS-Sockets für die Wartung starten nach WireGuard und der Firewall.
Der TLS-Timer prüft nach dem Start und bei einem Uhrsprung die Hostnamen mit
der vorhandenen Standort-CA. Bei einem abgelaufenen Serverzertifikat
startet er Caddy neu, damit Caddy es mit der korrigierten Zeit erneuert.
Caddy prüft zusätzlich seine Zertifikate alle 30 Sekunden. Das Player-LAN
startet unabhängig vom Internet. Für einen Kaltstart ohne Zeitserver muss
die batteriegepufferte Echtzeituhr die korrekte Zeit halten.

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

### Live-Daten und externe Webseiten

Öffne **Server Config**. Beide Funktionen starten deaktiviert.

1. Unter **Server live data** vergibst du einen Namen, trägst die öffentliche
   HTTPS-URL einer JSON-Quelle und das Abrufintervall ein und aktivierst den
   Eintrag. Der Server zeigt den letzten erfolgreichen Abruf, Fehler und
   die fertige lokale URL an. Die Ausspielseite liest die Daten über
   `/.well-known/fluxo-live/<name>`. Bei einem Ausfall liefert der Server
   den letzten gültigen Wert bis zur angezeigten Gültigkeitsgrenze, danach
   HTTP 503. Die Ausspielseite kann dann ihren lokalen Ersatz anzeigen.
   Verwende öffentliche Feeds ohne Zugangsdaten. Die freigegebenen
   JSON-Inhalte sind innerhalb des Player-LANs abrufbar.
2. Unter **Players** aktivierst du **Allow external website** direkt
   am Gerät. Unter **Website access** trägst du die öffentliche
   HTTPS-Startseite und bei Bedarf exakte Hostnamen für ihre Ressourcen
   ein, etwa für ein CDN. Bestätige mit **Save website access**.
   Der Player wechselt nach dem nächsten
   Kontakt auf die Webseite. Der Server zeigt den Wiedergabemodus und den
   zuletzt blockierten Host an. Bei Widerruf, Verbindungsfehlern oder
   ausbleibender Richtlinie kehrt der Player zum lokal zugewiesenen
   Inhalt zurück. Ohne lokale Zuweisung zeigt er die integrierte Demo.

Die 16-stellige Netzwerk-Admin-PIN berechtigt dazu, Live-Datenquellen
hinzuzufügen, zu ändern oder abzuschalten und den HTTPS-Zugriff
einzelner Player freizugeben oder zu widerrufen. Änderungen werden im Journal von
`fluxo-player-settings.service` protokolliert. Die abgesicherte Verbindung
bleibt erforderlich. Beide Funktionen prüfen öffentliche IPv4-Ziele.
Der Live-Datenabruf folgt keinen HTTP-Weiterleitungen und begrenzt
Antwortgröße und Laufzeit.

Webseitenfreigaben stehen nur im isolierten Player-LAN zur Verfügung.
Der HTTPS-Proxy prüft freigegebene Hosts und die zuletzt verifizierte
LAN-Adresse des registrierten Players. Die Zuordnung setzt voraus, dass
das Player-LAN physisch kontrolliert ist. Die Freigabe gilt für den
ganzen Host auf HTTPS-Port 443. Verwende für die Ausspielung nur dafür
vorgesehene Hosts. Im Kundennetz regelt die Kunden-IT die Netzzugriffe.

### Server Config

Open `https://fluxo-1001.local/config/` or use the site's local alias.
The browser follows the link to the existing maintenance HTTPS port 8443
and prompts for the Server password. Fresh setups generate a dedicated
password, as well as a 16-digit Network Admin PIN to authorize changes to
internet access. A previous 12-digit Server PIN remains valid as the
password after updating. A first interactive setup displays both credentials
as soon as Config is ready. Store them in the team password vault. Authorized administrators
retrieve them with `sudo fluxo-server config-password` and
`sudo fluxo-server config-password --network-admin`. Add `--set` to choose
a Server Config password interactively or `--rotate` to generate a new
credential. Both end existing Config sessions. The separate SSH password
controls operating system access. The service reads the credentials from
root-only files. Incorrect attempts are rate limited and sessions expire
after 15 minutes. Both web interfaces show **Sign out** beside the Config heading.
The Player uses its own 6–10 digit Device PIN for browser sign-in and for
unlocking Config with the remote at the display. **Back to playback**
ends local access to that Player’s Android Config.
**Device settings** in Server Config edits the display name. The **Device ID**
is fixed at installation. It determines the host name and maintenance access.
The bare server address opens Config
until a homepage is published. Config shows service checks, WireGuard,
Player contact and display mode, content delivery and free disk space.
The report refreshes automatically.
On the isolated Player LAN it also shows devices from dnsmasq leases and
the system's IPv4 neighbor table. Names come from DHCP and may be absent.
The server does not scan the network or publish MAC addresses. A lease
or neighbor entry may remain after the device disconnects.

A Player app check-in carries the configured four-digit Player ID and,
when available, the Android display mode. It is an informational signal.
A clickable configuration entry requires a Player IP and TLS certificate
fingerprint registered by the Player setup tool or by an administrator:

    sudo fluxo-server register-player PLAYER_IP PLAYER_CERTIFICATE_SHA256

The server verifies the registered Player certificate before forwarding
settings requests. Choose **Open Player Config** in Server Config from
WireGuard or the isolated Player LAN. The browser keeps the server name
shown in Config. The entry at
`https://fluxo-1001.local/config/1002/` redirects to the HTTPS login on
port 8443. The LAN alias
also works. Use the site CA and sign in with the Player setup code or PIN.
The settings port is limited to the Player LAN and the approved WireGuard
relay. Repeat Player setup for each box with its own device ID and
a stable LAN address. Move or remove the registration if its LAN address
changes. Use `sudo fluxo-server remove-player PLAYER_IP` when retiring one.

The **HTTPS certificate** section downloads the public server CA as
`fluxo-NNNN-ca.crt`. It is independent of the current content package.
Compare its SHA-256 fingerprint with `sudo fluxo-server handover` before
trusting it. Use the USER/CRT USB export or a verified SSH connection
to obtain a first copy if the browser cannot yet establish HTTPS.
The USB button erases the inserted drive. The private key stays on
the server.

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

## Troubleshooting

| Check | Expected outcome |
|---|---|
| `sudo fluxo-server status` | Device ID, LAN address, services, content version and last WireGuard handshake. |
| `sudo fluxo-server check` | HTTPS, public CA download and the relay pass. It also checks the certificate button. |
| `sudo fluxo-server ping` | The WAN gateway and, when configured, the VPN hub respond. |
| Player LAN | The Player gets an address from the pool with no DHCP default route. Both `.local` names resolve with WAN disconnected. HTTPS works after importing the CA. |
| USB export | The red LED flashes quickly during export. Three flashes confirm that the drive is ready to remove. Two long flashes indicate a failure. |
| Reboot | Boot with WAN disconnected and verify LAN playback. Reconnect WAN and test the tunnel and a new SSH session. |

```sh
sudo journalctl -b -u fluxo-lan -u fluxo-dns -u fluxo-mdns -u fluxo-firewall --no-pager
sudo journalctl -b -u fluxo-web -u fluxo-relay -u fluxo-zert --no-pager
sudo journalctl -b -u wg-quick@fluxo --no-pager
sudo wg show fluxo
```

If the kernel does not expose the USER button, check the certificate
service logs and use the manual USB export. If Caddy reports a
certificate error, confirm the Player trusts this box's root CA and
uses a configured HTTPS hostname.

## Remote maintenance

The [macOS and Windows maintenance guide](FERNWARTUNG.md) covers the
WireGuard profile, SSH aliases, HTTPS, adding colleagues and isolating
device peers. SSH uses personal public keys. The box disables root
login, password login and SSH forwarding. Use the local console if
the VPN is unavailable.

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
Die separate Seite `/config/` zeigt die Gerätedaten und Betriebsprüfungen. Für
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
