# fluxo SERVER · Ablauf und Fehlersuche

## Zugriff in SERVER Config

Mit der Geräte-PIN anmelden. **Unlock admin settings** öffnet die Abfrage für das SERVER-Adminpasswort. Nach **Unlock** sind unter anderem USB-Freigaben und die Kopplung mit dem CMS für höchstens zehn Minuten verfügbar. **Lock admin settings** sperrt die Funktionen sofort. **Sign out** beendet die Sitzung. Die Freigabe gilt nur für diesen SERVER. Über **Open PLAYER Config** meldet man sich mit der jeweiligen PLAYER-PIN an.

## Was bei der Einrichtung passiert

1. **Vorprüfung.** Das Programm prüft Debian 13, ARM64 und die SERVER-Kennung,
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
   SERVER und werden bei Wiederholung weiterverwendet.
4. **Aktivierung.** Der Paketfilter startet vor den fluxo-Netzdiensten.
   Der WAN-Pfad bleibt der Debian-Standardroute vorbehalten. fluxo setzt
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
   lokal. PLAYER-Tokens und Gerätekanäle werden in der späteren
   CMS-Integration zugeordnet.
6. **VPN-Kopplung.** Bei der ersten Einrichtung vom Rechner aus zeigt der
   Assistent nach Installation der WireGuard-Werkzeuge den öffentlichen
   Geräteschlüssel. Er prüft Handshake und Tunnel-Ping, bevor er Debian
   aktualisiert, den bisherigen Zugang abschaltet oder die fluxo-Firewall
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
   Der Taster gibt genau einen USB-Massenspeicher vorübergehend frei und exportiert das öffentliche Stammzertifikat auf die einzige FAT32-Partition. Ein
   Prüf-, Schreib- oder Aushängefehler wird im Journal gemeldet.
8. **Neustart.** Eingeschaltete fluxo-Dienste sind in systemd registriert.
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
| `/var/lib/fluxo-server/caddy` | Persistente CA samt Schlüsseln und SERVER-Zertifikaten |
| `/var/lib/fluxo-server/content/releases` | Aktive manuelle Inhaltsversion und bis zu eine Rückfallversion |
| `/var/lib/fluxo-server/content/current` | Atomar ausgetauschter Zeiger auf die aktive Version |
| `/var/lib/fluxo-server/device/status.html` | SERVER-Config unter `/config/`, unabhängig von der aktiven Inhaltsversion |
| `fluxo-firewall`, `fluxo-lan`, `fluxo-dns`, `fluxo-mdns` | Netztrennung, LAN-Adresse, DHCP/DNS und `.local` im isolierten LAN |
| `fluxo-web`, `fluxo-relay`, `fluxo-zert` | Caddy, Centrifugo und USER-Taster/USB |
| `fluxo-status.timer` | Schreibt etwa alle 30 Sekunden einen lokalen Betriebsbericht nach `/run/fluxo-status/status.json` |
| `fluxo-tls-clock.timer` | Prüft die lokale HTTPS-Kette nach dem Start und nach Sprüngen der Systemzeit |

Manuelle Veröffentlichungen und fluxo-Softwareupdates räumen alte manuelle
Inhaltsversionen auf. Der CMS-Agent verwaltet seine Versionsdateien separat.

Die HTTPS-Sockets für die Wartung starten nach WireGuard und der Firewall.
Der TLS-Timer prüft nach dem Start und bei einem Uhrsprung die Hostnamen mit
der vorhandenen Standort-CA. Bei einem abgelaufenen SERVER-Zertifikat
startet er Caddy neu, damit Caddy es mit der korrigierten Zeit erneuert.
Caddy prüft zusätzlich seine Zertifikate alle 30 Sekunden. Das PLAYER-LAN
startet unabhängig vom Internet. Für einen Kaltstart ohne Zeitserver muss
die batteriegepufferte Echtzeituhr die korrekte Zeit halten.

Die Firewall lässt am isolierten LAN DHCP, DNS, mDNS über UDP 5353,
HTTPS und Ping zu. Antworten von mDNS bleiben an diesem LAN-Port.
Am WAN bleibt die Datenverbindung, einschließlich DHCP-Antworten und
Antworten an den bereits gestarteten WireGuard-Client, möglich. Neue
WAN-SSH-Verbindungen brauchen während der Einrichtung die ausdrücklich
gesetzte IPv4-Ausnahme. Sie gilt höchstens 30 Minuten ab Aktivierung und
erlischt beim Neustart oder Neuladen der fluxo-Firewall. Im
WireGuard-Tunnel sind SSH und Ping erlaubt.
Die Schnittstellen werden nicht gebrückt. Die Firewall sperrt die
Weiterleitung standardmäßig.

### Internet für einzelne Geräte freigeben

1. In **SERVER Config → Network and certificate → Other devices on the
   PLAYER LAN** das Gerät anhand von Name und Adresse prüfen.
2. **Allow internet** anhaken. Name und IP im Dialog kontrollieren und
   die Freigabe mit dem SERVER-Passwort bestätigen. Abbrechen ändert nichts.
   DHCP-Geräte kurz neu verbinden. Sie erhalten den SERVER als Gateway
   und die öffentlichen DNS-SERVER `1.1.1.1` und `9.9.9.9`. Dadurch
   können lokale Kurznamen entfallen. Bei fester IP das Gateway und einen
   öffentlichen DNS-SERVER am Gerät eintragen.
3. Zum Sperren den Haken entfernen. Die Firewall sperrt die Weiterleitung
   sofort, auch für bestehende Verbindungen. DHCP erneut beziehen, um den
   lokalen DNS wieder zu verwenden. Gespeicherte Freigaben lassen sich
   auch bei abwesenden Geräten entfernen.

Die Freigabe gilt im **isolierten PLAYER-LAN** für ausgehenden öffentlichen
IPv4-Verkehr auf allen Ports. Sie öffnet keine eingehenden Ports. Private
Zielnetze, direkt angeschlossene Netze, weitere spezifische Routen, VPN und
IPv6 bleiben von der Weiterleitung ausgeschlossen. Im Kundennetz regelt
die Standort-IT den Zugang. Für registrierte PLAYER gelten weiterhin die
eigenen Regeln. Die Freigabe wird ausschließlich in SERVER Config verwaltet.

Die Berechtigung bleibt beim Neustart gespeichert. Sie greift nur bei
passender IP- und MAC-Adresse. Nach einem Adresswechsel die alte Freigabe
löschen und das Gerät erneut freigeben. Die Adressen können nachgeahmt
werden. Deshalb nur in einem vertrauenswürdigen, getrennten LAN einsetzen.
Der Statusdienst prüft die Zuordnung alle 30 Sekunden. Ohne Erneuerung
verfallen die aktiven Firewall-Einträge nach 90 Sekunden.

Für Standorte mit restriktiven Netzvorgaben empfiehlt sich die
[Standortsperre mit Abnahmeprüfung](SICHERHEITSPRUEFUNG.md#standortsperre).
Sie betrifft nur die allgemeine Weiterleitung für weitere LAN-Geräte.
Freigaben für Live-Daten und PLAYER-Webseiten separat prüfen.

### Live-Daten und externe Webseiten

Öffne **SERVER Config**. Beide Funktionen starten deaktiviert.

1. Unter **SERVER live data** vergibst du einen Namen, trägst die öffentliche
   HTTPS-URL einer JSON-Quelle und das Abrufintervall ein und aktivierst den
   Eintrag. Der SERVER zeigt den letzten erfolgreichen Abruf, Fehler und
   die fertige lokale URL an. Die Ausspielseite liest die Daten über
   `/.well-known/fluxo-live/<name>`. Bei einem Ausfall liefert der SERVER
   den letzten gültigen Wert bis zur angezeigten Gültigkeitsgrenze, danach
   HTTP 503. Die Ausspielseite kann dann ihren lokalen Ersatz anzeigen.
   Verwende öffentliche Feeds ohne Zugangsdaten. Die freigegebenen
   JSON-Inhalte sind innerhalb des PLAYER-LANs abrufbar.
2. Unter **PLAYERS** aktivierst du **Allow external website** direkt
   am Gerät. Unter **Website access** trägst du die öffentliche
   HTTPS-Startseite und bei Bedarf exakte Hostnamen für ihre Ressourcen
   ein, etwa für ein CDN. Bestätige mit **Save website access**.
   Der PLAYER wechselt nach dem nächsten
   Kontakt auf die Webseite. Der SERVER zeigt den Wiedergabemodus und den
   zuletzt blockierten Host an. Bei Widerruf, Verbindungsfehlern oder
   ausbleibender Richtlinie kehrt der PLAYER zum lokal zugewiesenen
   Inhalt zurück. Ohne lokale Zuweisung zeigt er die integrierte Demo.

Die Anmeldung in der SERVER Config berechtigt dazu, Live-Datenquellen
hinzuzufügen, zu ändern oder abzuschalten und den HTTPS-Zugriff einzelner
PLAYER freizugeben oder zu widerrufen. Der SERVER speichert die Regeln
auch bei einem ausgeschalteten PLAYER. Die Änderungen werden im Journal
von `fluxo-player-settings.service` protokolliert. Beide Funktionen prüfen
öffentliche IPv4-Ziele.
Der Live-Datenabruf folgt keinen HTTP-Weiterleitungen und begrenzt
Antwortgröße und Laufzeit.

Webseitenfreigaben stehen nur im isolierten PLAYER-LAN zur Verfügung.
Der HTTPS-Proxy prüft freigegebene Hosts und die zuletzt verifizierte
LAN-Adresse des registrierten PLAYERS. Die Zuordnung setzt voraus, dass
das PLAYER-LAN physisch kontrolliert ist. Die Freigabe gilt für den
ganzen Host auf HTTPS-Port 443. Verwende für die Ausspielung nur dafür
vorgesehene Hosts. Im Kundennetz regelt die Kunden-IT die Netzzugriffe.

### SERVER Config

Open `https://fluxo-1001.local/config/` or use the site's local alias.
The browser follows the link to the existing maintenance HTTPS port 8443
and prompts for the **SERVER Config password**. The first interactive
setup displays it as soon as Config is ready. Save it in the team
password vault. Authorized administrators retrieve it with
`sudo fluxo-server config-password`. Add `--set` to choose it
interactively or `--rotate` to generate a new password. Both end existing
SERVER Config sessions.

The **SERVER device password** is used by `sudo` and the local console.
SSH sign-in uses an SSH key. Each **PLAYER PIN** has 6–10 digits and
unlocks that PLAYER’s Config in the browser or at the display. **Back to
playback** locks the local Android Config again.

**Device settings → USB input** lists eligible keyboards and mice when
USBGuard and the input service have been configured during installation.
Confirm each change with the SERVER Config password. A grant ends when the
device is unplugged or blocked. The CMS uses its existing signed passkey
approval for the same devices.

**CMS maintenance** shows whether trusted operators can control playback.
Confirm device names with a passkey. Trusted browsers can select supported display modes directly.
It does not sign you in to PLAYER Config.

SERVER and proxied PLAYER browser sessions expire after ten minutes. **Sign out**
ends the respective session. Config changes require a same-origin HTTPS
POST with a valid session for the corresponding interface. GET requests
read data or redirect to Config. The authenticated SERVER Config session
also authorizes edits to network rules.
**Device settings** in SERVER Config edits the display name. The **Device ID**
is fixed at installation. It determines the host name and maintenance access.
The bare SERVER address opens Config
until a homepage is published. Config shows service checks, WireGuard,
PLAYER contact and display mode, content delivery and free disk space.
The report refreshes automatically.
On the isolated PLAYER LAN it also shows devices from dnsmasq leases and
the system's IPv4 neighbor table. Names come from DHCP and may be absent.
The SERVER does not scan the network or publish MAC addresses. A lease
or neighbor entry may remain after the device disconnects.

A PLAYER app check-in carries the configured four-digit PLAYER ID and,
when available, the Android display mode. It is an informational signal.
A clickable configuration entry requires a PLAYER IP and TLS certificate
fingerprint registered by the PLAYER setup tool or by an administrator:

    sudo fluxo-server register-player PLAYER_IP PLAYER_CERTIFICATE_SHA256

The SERVER verifies the registered PLAYER certificate before forwarding
settings requests. Choose **Open PLAYER Config** in SERVER Config from
WireGuard or the isolated PLAYER LAN. The link opens a new tab and uses the
same SERVER name. The entry at
`https://fluxo-1001.local/1002/config/` redirects to the HTTPS login on
port 8443. The LAN alias
also works. Use the site CA and sign in with the PLAYER setup code or PIN.
The settings port is limited to the PLAYER LAN and the approved WireGuard
relay. Repeat PLAYER setup for each box with its own device ID and
a stable LAN address. Move or remove the registration if its LAN address
changes. Use `sudo fluxo-server remove-player PLAYER_IP` when retiring one.

The **HTTPS root certificate** section downloads the public SERVER CA as
`fluxo-NNNN-ca.crt`. It is independent of the current content package.
Compare its SHA-256 fingerprint with `sudo fluxo-server handover` before
trusting it. Use the USER/CRT USB export or a verified SSH connection
to obtain a first copy if the browser cannot yet establish HTTPS.
From SERVER 0.1.67, use a single FAT32 partition. Select USB export during setup or press CERT later with USB protection enabled. Older versions can erase the drive. The private key stays on
the SERVER.

### Zertifikat auf den PLAYER übertragen

Am laufenden PLAYER den exportierten Stick einstecken und **CERT (Recovery)** kurz drücken. Beim Einschalten die Taste frei lassen. Alternativ dieselbe öffentliche Datei in **PLAYER Config → SERVER certificate** hochladen. Der PLAYER vergleicht den Fingerabdruck mit der Freigabe aus der Einrichtung und prüft den konfigurierten SERVER über HTTPS. Private Schlüssel bleiben auf dem SERVER. Die Einrichtung unterscheidet sich für [Debian und Ubuntu](../player/r1/EINRICHTUNG.md#zertifikat-des-nanopi) und [verwaltetes Android](../player/README.md#zertifikatsimport-am-verwalteten-r1).

### Zertifikatsrotation

Firefox und andere Clients vertrauen der öffentlichen Stamm-CA, die der
Zertifikatstaster als `fluxo-####-ca.crt` exportiert. Caddy stellt damit
kurzlebige SERVER-Zertifikate für die eingerichteten Namen aus und erneuert
sie automatisch im lokalen Netz. Die Stamm-CA bleibt für reguläre
Erneuerungen gültig. Eine im Browser gespeicherte Ausnahme bezieht sich
auf ein einzelnes Zertifikat und eignet sich daher nur für das aktuelle
Zertifikat. Für den Dauerbetrieb die Stamm-CA importieren und eine
vorhandene Ausnahme für die Adresse entfernen.

`/var/lib/fluxo-server/caddy` enthält den dauerhaften Zertifikatsspeicher
einschließlich der Schlüssel der Box. Bei Updates und beim Wechsel der
Systempartition muss dieser Speicher erhalten bleiben. Beim geplanten
Tausch der Stamm-CA zuerst die neue öffentliche CA zusätzlich auf den
Clients installieren, dann den SERVER umstellen. Beide lokalen Namen
mit der neuen CA prüfen und danach die alte CA aus den Vertrauensspeichern
der Clients entfernen.

[Caddy · Lokales HTTPS und automatische Erneuerung](https://caddyserver.com/docs/automatic-https#local-https)

`df -h / /var/lib/fluxo-server` zeigt nach der Einrichtung, wie viel
Platz das konkrete Herstellerimage für Dienste und Inhalte bereitstellt.
Bei großen späteren Paketen diese Belegung vor der Übernahme prüfen.
Beim nächsten Import räumt der SERVER unvollständige Kopien eines
abgebrochenen Imports auf. Vollständige Inhaltsversionen sammeln sich
auf dem Gerät an. Dafür ist eine Aufbewahrungsregel vor der Serie offen.

## Troubleshooting

| Check | Expected outcome |
|---|---|
| `sudo fluxo-server status` | Device ID, LAN address, services, content version and last WireGuard handshake. |
| `sudo fluxo-server check` | HTTPS, public CA download and the relay pass. It also checks the certificate button. |
| `sudo fluxo-server ping` | The WAN gateway and, when configured, the VPN hub respond. |
| PLAYER LAN | The PLAYER gets an address from the pool with no DHCP default route. Both `.local` names resolve with WAN disconnected. HTTPS works after importing the CA. |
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
certificate error, confirm the PLAYER trusts this box's root CA and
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
2. Am PLAYER-Gerät DHCP oder die Kundennetzkonfiguration und die lokale
   DNS-Auflösung prüfen. Einen FAT32-Teststick für den Zert-Knopf verwenden. LED und
   Aushängen prüfen, die CA importieren und den SERVER über HTTPS öffnen.
3. Einen echten Inhaltsexport mit der Kiosk-URL im Browser abspielen.
   WAN kurz trennen, die URL neu laden und lokale Medien sowie die
   Eingaben des Inhalts prüfen. Falls die Android-App vorgesehen ist,
   denselben Test in der App durchführen. WAN wieder anschließen und
   prüfen, ob der Tunnel von selbst zurückkommt.
4. Am Prüfaufbau einmal den üblichen Betriebsablauf simulieren. Während
   der Wiedergabe die Stromversorgung trennen und wieder einschalten. Den
   Power-Knopf dabei unberührt lassen. Prüfen, ob SERVER und PLAYER von
   selbst starten, der Tunnel zurückkommt und dieselbe Inhaltsversion
   wieder abgespielt wird. Einen weiteren Durchlauf bei getrenntem WAN
   durchführen und prüfen, ob der PLAYER lokal starten kann.

Das offizielle Debian-Image ermöglicht den Neustart der fluxo-Dienste.
Für automatische Wiederherstellung per A/B und die automatische Übernahme
signierter CMS-Pakete stehen eigene Umsetzungsschritte aus. Lokale
Inhaltspakete können mit `sudo fluxo-server publish` eingespielt werden.

## Vorbereitung des Serienimages

Heute besteht der wiederholbare Stand aus dem offiziellen Debian-13-Core-
Image, dem fluxo-Installer und einem optionalen Debian-Paketcache. Das
Update ist Teil der Installation. Beim künftigen Serienimage wird der
freigegebene Debian-Paketstand bereits beim Erstellen des Images
installiert und zusammen mit Basis-Image, Prüfsummen und fluxo-Version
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
dient dem Zertifikatsexport, der einen USB-Stick mit einer FAT32-Partition benötigt.

## Ohne CMS-Oberfläche testen

Mit `sudo fluxo-server status` die aktive Version und mit
`sudo fluxo-server check --expect-vpn` HTTPS, Centrifugo und WireGuard
prüfen. Anschließend eine kleine HTML-Datei als eigenes Paket über
`sudo fluxo-server publish` einspielen und im Browser am PLAYER-LAN öffnen.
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

## Abgewiesene Zugriffe und Speicher

Ab SERVER 0.1.52 protokolliert der SERVER neue abgewiesene TCP- und
UDP-Zugriffe auf eigene Adressen am WAN mit Quell-IP im Systemjournal.
Die Firewall begrenzt diese Meldungen auf sechs pro Minute mit einer
anfänglichen Reserve von zehn Paketen. Mehrfachversuche können mehrere
Einträge erzeugen. Pakete, die bereits der Router verwirft, sieht der
SERVER nicht. Unter Last bleibt die Sperre auch ohne weiteren Logeintrag aktiv.

Für SERVER Config und die über den SERVER aufgerufene PLAYER Config erfasst
der Dienst HTTP 401, 403, 429 und erfolglose Android-Login-Weiterleitungen.
Er speichert die vom lokalen Proxy gesetzte Gegenstelle und den Statuscode,
höchstens zwölf Meldungen pro Minute je Dienstprozess. Bei einem vorgeschalteten
Tunnel kann die Gegenstelle der Tunnelendpunkt sein. Direkte Anmeldungen am
Android-Gerät und Abbrüche vor der HTTP-Anfrage fallen nicht darunter.

```sh
sudo journalctl --since "24 hours ago" --grep='fluxo-(wan|config)-denied'
sudo journalctl -u ssh --since "24 hours ago"
sudo journalctl --disk-usage
```

Die bestehende Journal-Konfiguration setzt 14 Tage Aufbewahrung, 64 MiB
für das persistente Journal, 16 MiB im RAM und 128 MiB freien Speicher als
Reserve. Die Werte gelten gemeinsam für alle Dienste. Einträge können früher
rotieren, aktive Journaldateien können bis zur Rotation länger bestehen.
Die IT sollte Aufbewahrungsfrist und Zugriff auf IP-Adressen vor dem Einsatz
mit den Standortvorgaben abgleichen.

### Zugriff im CMS

Nach der Kopplung sendet der SERVER über die bestehende HTTPS-Verbindung
höchstens 48 Einträge pro Meldung. Übertragen werden Zeitpunkt, Quelle
(WAN, Config oder fehlgeschlagene SSH-Anmeldung) und Gegenstellen-IP.
Journaltexte, Benutzernamen und Passwörter bleiben außen vor. Die lokalen
Grenzen gelten weiter. Bei längeren Ausfällen oder vollem Journal können
noch ausstehende Einträge verloren gehen.

Superuser sehen unter **Signage → Devices → SERVER → Activity → Denied access**
die letzten 40 gemeldeten Zugriffe. „Clear log“ betrifft nur allgemeine
Ereignisse. Die Tagesdateien unter `var/signage/denials` im privaten
Projektverzeichnis sind auf 4 MiB pro SERVER und UTC-Tag begrenzt.
Die Systemwartung `signage-access` entfernt Tagesdateien älter als 90 Tage.
Den Wartungslauf und seine letzte erfolgreiche Ausführung im CMS kontrollieren.
Bei Schreibfehlern oder vollem Tageskontingent bleibt die Bestätigung aus.
Die Inhaltsauslieferung läuft weiter.

## Programmdateien prüfen

Bei Einrichtung und Update entsteht ein lokaler SHA-256-Vergleichswert
für die statischen SERVER-Dateien. Der erste Statuslauf nach einem Start
oder Installationswechsel prüft ihn. SERVER Config zeigt das Ergebnis unter
**SERVER and diagnostics**, das CMS unter **Devices** am Gerät. Abweichungen
erscheinen zusätzlich in der Übersicht, auf dem Dashboard und als Ereignis.
„Unverified“ bedeutet, dass die Prüfung fehlt oder nicht möglich war.
Ältere Installationen erhalten die Referenz beim nächsten Update.

Der Android-PLAYER prüft beim Prozessstart das Zertifikat gegen den
freigegebenen Fingerabdruck. Beim ersten Start einer neuen Versionsnummer
speichert er den Hash der APK-Dateien lokal. Weitere Starts vergleichen
diesen Wert. Bei gelöschten App-Daten entfällt die bisherige Referenz.
PLAYER Config zeigt den Status unter **Playback**. Der SERVER übernimmt ihn
von den verbundenen, verifizierten PLAYER im isolierten LAN.

Eine Warnung unterbricht die Wiedergabe nicht. Für die unabhängige Kontrolle
die freigegebene Version aus dem Release-Archiv verwenden.


Auf dem SERVER ab 0.1.52 die zur installierten Version gehörenden Dateien
verwenden. Der Prüfbefehl kontrolliert die Signatur mit dem hinterlegten
öffentlichen Schlüssel und vergleicht die ausgelieferten Verzeichnisse
`fluxo`, `agent`, `systemd` und `status.html`. Eine Abweichung beendet die Prüfung
mit einem Fehler. Es erfolgt kein Update oder Neustart.

```sh
sudo fluxo-server verify-release server.tar.gz server.tar.gz.sig
```

Beim Android-PLAYER das freigegebene APK derselben Version mit
`player/update-player.py` ohne `--apply` vergleichen. Nur die Bestätigung
der bereits installierten identischen Version zählt als Dateiabgleich.
Beim PLAYER die [Prüfung der Vorschau](../player/r1/EINRICHTUNG.md) nutzen.

Das sind punktuelle Vergleiche mit einer vertrauenswürdigen Vorlage. System,
Startkette, generierte Dateien, Abhängigkeiten, laufender Speicher, Python-Caches
und Einstellungen sind davon ausgenommen. Bei Verdacht auf einen kompromittierten
Administratorzugang die Prüfung von einem unabhängigen System aus durchführen.
