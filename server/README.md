# Fluxo Server · Installation auf dem NanoPi

Der Installationsassistent richtet einen **NanoPi R3S-LTS mit Debian 13 Core
(ARM64)** als Fluxo Server ein. Er fragt die vorgegebene Geräte-ID, einen
optionalen Namen sowie Netz- und VPN-Daten ab. Nach der Einrichtung startet
systemd die Dienste bei jedem Neustart.

Bei einem fabrikneuen Gerät zuerst das offizielle Debian-Image auf den
internen Speicher schreiben. Danach stellt `bootstrap.sh` einmalig das
Kommando `sudo fluxo-server install` bereit. Der Assistent richtet die
Dienste ein und erzeugt die Schlüssel für diese Box.

## 1. Debian auf dem Gerät vorbereiten

Der NanoPi startet Debian und Fluxo vom internen eMMC. microSD und
USB-Laufwerke bleiben für eine spätere Speichererweiterung verfügbar.
Das USB-Datenkabel dient bei der Einrichtung zur Übertragung des Images.

1. Das offizielle **Debian 13 Core USB-Upgrade-Paket** für den NanoPi R3S
   herunterladen und entpacken.
   [FriendlyELEC · Debian-13-USB-Upgrade](https://drive.google.com/file/d/1VfDdDBXfs18_QL_0vZgBXlX6y5ms9MZX/view)
2. Den ausgeschalteten NanoPi bei gedrückter MASK-Taste über ein
   USB-Datenkabel mit dem Rechner verbinden. Die Taste laut FriendlyELEC
   mindestens drei Sekunden halten und bei leuchtender Status-LED loslassen.
   Die Herstelleranleitung verwendet `RKDevTool.exe` unter Windows.
   Die Installation **überschreibt den internen eMMC**. Nach dem Flashen
   den NanoPi vom eMMC starten und über das 5-V-Netzteil versorgen.
   [FriendlyELEC · Installation per USB](https://wiki.friendlyelec.com/wiki/index.php/NanoPi_R3S#Option_3:_Install_OS_via_USB)
3. WAN mit dem Router oder direkt mit dem Mac verbinden. Beim Mac muss die
   Internetfreigabe vom aktiven Internetanschluss auf den verwendeten
   Ethernet-Adapter laufen. Das versorgt den NanoPi mit DHCP und Internet
   für die Paketinstallation. LAN während der Grundinstallation physisch
   vom Kundennetz getrennt lassen.
4. IP-Adresse im Router, über die lokale Debian-Konsole oder an der
   Mac-Internetfreigabe ermitteln. Die Debian-Konsole zeigt sie mit
   `ip -br -4 addr`. Per SSH am NanoPi anmelden. FriendlyELEC dokumentiert
   `pi` als Erstkonto. Vor dem Einsatz das Herstellerpasswort ändern und
   den vorgesehenen Administrationszugang prüfen.
   [FriendlyELEC · Debian Core](https://wiki.friendlyelec.com/wiki/index.php/NanoPi_R3S#Work_with_Debian_Core)

Für den direkten Mac-Anschluss zuerst auf dem NanoPi prüfen:

```sh
cat /etc/os-release
ip -br link
ip -4 route
```

Die Schnittstelle in der Zeile mit `default via` ist der WAN-Kandidat.
Die Buchsenbezeichnungen am Gerät gehen vor. Bei Unsicherheit hilft
Ein- und Ausstecken des LAN-Kabels und ein erneutes `ip -br link`.

### Geräte-IDs für Server und Player

Fluxo Server und Fluxo Player verwenden projektübergreifend dieselbe
vierstellige Nummernreihe ab `1001`. Vor der Einrichtung die nächste freie
Nummer im internen Geräteverzeichnis eintragen und am Gerät als `ID ####`
anbringen. Das Verzeichnis wird außerhalb des Repositories geführt. Es
enthält ID, Gerätetyp, Projekt, Label und Status.

Die ID bleibt der Hardware zugeordnet. Sie bleibt auch bei einer erneuten
Installation oder einem Projektwechsel erhalten. Ausgemusterte Nummern bleiben
vergeben. Ein Ersatzgerät erhält eine eigene ID und kann das Standortlabel
übernehmen. Beim Server ergibt die Nummer den festen Hostnamen `fluxo-####`.
Der optionale DNS-Alias aus dem Label funktioniert als eigener Hostname.

## 2. Assistenten installieren und starten

Das Installer-Archiv vom Rechner auf den NanoPi kopieren. `NANOPI_IP` durch
seine aktuelle IP ersetzen.

```sh
scp fluxo-server-installer-0.1.6.tar.gz pi@NANOPI_IP:~/
ssh pi@NANOPI_IP
setup_dir=$(mktemp -d)
tar -xzf ~/fluxo-server-installer-0.1.6.tar.gz -C "$setup_dir"
sudo sh "$setup_dir/server/bootstrap.sh"
sudo fluxo-server --version
sudo fluxo-server install
```

Aus einem Signage-Checkout kann `sudo sh server/bootstrap.sh` direkt auf
dem NanoPi ausgeführt werden. Für eine manuelle Aktualisierung das neue
Paket kopieren, entpacken und `bootstrap.sh` erneut ausführen. Mit
`sudo fluxo-server install` die vorhandene Einrichtung prüfen und anwenden,
damit neue Dienste und Einstellungen aktiv werden. Die Geräte-ID bleibt
erhalten. Anschließend Version und `sudo fluxo-server check` prüfen.

**Direkt am Mac per WAN-SSH:** Wenn die SSH-Verbindung während der
Einrichtung auch nach einem Verbindungsabbruch erneut möglich sein soll,
beim letzten Kommando mit `--provision-ssh MAC_ETHERNET_IP` die exakte
IPv4-Adresse des Macs angeben. Auf dem NanoPi zeigt
`printf '%s\n' "$SSH_CONNECTION"` sie als erstes Feld. Die Ausnahme
gilt nur für diese Quelladresse und bleibt bis zu
`sudo fluxo-server close-wan` bestehen. Erst schließen, nachdem SSH über
das VPN oder die lokale Konsole erreichbar ist.

### Was der Assistent fragt

| Eingabe | Beispiel und Bedeutung |
|---|---|
| Geräte-ID | `5873` → `fluxo-5873`. Bei erneuter Einrichtung bleibt die ID erhalten. |
| Anzeigename und optionaler DNS-Alias | „LED-Wand Foyer“ → `led-wand-foyer`. Beide lokalen HTTPS-Adressen führen zum selben Gerät. |
| WAN und LAN | Beispiel `eth0` für WAN, `eth1` für LAN. Die tatsächliche Reihenfolge am Gerät prüfen. |
| LAN-Modus | **isoliert** für einen eigenen Player-Switch mit Fluxo-DHCP, **kundennetz** für vorhandene Kunden-Dienste mit fester LAN-IP. |
| LAN-IP und DHCP-Pool | Standard `172.27.73.1/24`, Pool `172.27.73.50–172.27.73.199`. Der Installer prüft Überschneidungen mit vorhandenen Routen. |
| Einrichtung anwenden | Erst die ausdrückliche Bestätigung installiert Pakete und aktiviert die Dienste. |
| WireGuard | Nach der Grundinstallation zeigt der Assistent den öffentlichen Geräteschlüssel und wartet auf die Registrierung am Hub. |

Bei der Paketinstallation stellt der Assistent den im FriendlyELEC-Image
vorkonfigurierten Debian-Spiegel in `/etc/apt/sources.list` auf
`deb.debian.org` um. Er legt die ursprüngliche Datei als
`/etc/apt/sources.list.friendlyelec` ab. Andere Paketquellen werden übernommen.

Im Kundennetz legt die IT die DNS-Einträge für die gewählten Servernamen an.
Im isolierten Netz beantwortet dnsmasq diese Namen. Die Player erhalten
keine Standardroute per DHCP. WAN und LAN werden durch den NanoPi nicht
verbunden.

## 3. WireGuard mit dem Hub koppeln

1. **Assistent geöffnet lassen.** Nach der Grundinstallation zeigt
   `sudo fluxo-server install` den öffentlichen Schlüssel der Box an.
   Wenn der Assistent schon beendet wurde, mit `sudo fluxo-server wireguard`
   an derselben Stelle fortfahren. `sudo fluxo-server peer-info` zeigt den
   öffentlichen Schlüssel bei Bedarf erneut an.
2. **WireGuard Portal öffnen.** Als zuständiger Betreiber unter
   [Fluxo WireGuard](https://vpn.fluxo.systems/) zu **Schnittstellen → wg0 →
   Peer hinzufügen** gehen. Unter **Anzeigename** den Gerätenamen eintragen,
   etwa `fluxo-5873`. Das Feld **Verknüpfter Benutzer** ordnet den Peer einem
   Betreiberkonto zu. Für die Box selbst genügt der eigene Peer.
3. **Gerät und Route setzen.** Unter **Öffentlicher Schlüssel** den vom
   NanoPi angezeigten Schlüssel einsetzen. Ein automatisch vorausgefülltes
   **Pre-Shared Key**-Feld leeren. Unter **IP-Adressen** eine freie Tunnel-IP
   aus dem Hub-Subnetz als `/32` vergeben und notieren. Unter **Erlaubte
   IP-Adressen** die Hub-Adresse als `/32` setzen, am Fluxo-Hub
   `10.213.67.1/32`. **Zusätzliche erlaubte IP-Adressen** bleiben leer.
   Der Hub ordnet dem Peer dadurch nur dessen eigene Tunnel-IP zu.
4. **Peer speichern und zum Terminal zurückkehren.** Im Assistenten `ja`
   wählen. Den vorbelegten Endpunkt `vpn.fluxo.systems:51820` übernehmen oder
   passend ändern. Den **öffentlichen Schlüssel des Hubs** aus der
   Schnittstellenübersicht von `wg0`, die vergebene Tunnel-IP der Box und
   die Hub-Adresse `10.213.67.1` eingeben. Die beiden IPs im Assistenten
   ohne Netzmaske eingeben. Der private Geräteschlüssel bleibt auf der Box.
5. **Tunnel prüfen.** Der Assistent startet WireGuard dauerhaft und zeigt
   getrennte Ergebnisse für Handshake und Ping durch den Tunnel. Bei einem
   Fehler den Peer am Hub prüfen und anschließend erneut testen.

```sh
sudo fluxo-server status
sudo fluxo-server ping
sudo fluxo-server check --expect-vpn
```

`ping` sendet Prüfpakete zum WAN-Gateway und bei gekoppeltem VPN zum
Hub. `status` zeigt auch den letzten WireGuard-Handshake. Gibt es einen
Handshake ohne Ping-Antwort, ist die Gegenstelle auf ICMP-Freigabe zu prüfen.
Erst nach Prüfung des regulären Administrationszugangs die temporäre
WAN-SSH-Freigabe mit `sudo fluxo-server close-wan` schließen.

## 4. HTTPS, Player und USB-Zertifikat

- Die Fluxo-Geräteseite mit ID, Hostname, Alias, Version und WireGuard-Status
  ist im LAN unter `https://fluxo-5873/status.html` erreichbar. Der Assistent
  speichert sie außerhalb der Inhaltsversionen. Die Startadresse `/` ist
  für den jeweils aktiven Export vorgesehen.
- Am isolierten LAN einen Rechner als DHCP-Client anschließen. Er sollte
  eine Adresse aus dem gewählten Pool erhalten und den NanoPi anpingen
  können. Internetzugriff über die Box ist im isolierten Modus nicht vorgesehen.
- Einen entbehrlichen USB-Stick in USB-A stecken und den **Zert-Knopf**
  drücken. **Jeder Tastendruck löscht alle Partitionen und Daten des Sticks.**
  Die Box legt eine FAT32-Partition mit dem Namen `fluxo` an und schreibt das öffentliche
  Zertifikat als `fluxo-5873-ca.crt` für die Beispiel-ID `5873`.
  Die rote System-LED blinkt schnell während des Exports. Drei deutliche
  rote Pulse nach dem Aushängen zeigen den Erfolg an. Zwei lange Pulse
  melden einen Fehler. Das Einstecken allein löst keine Formatierung aus.
- Nur das exportierte öffentliche Stammzertifikat wird auf dem Player als
  vertrauenswürdig installiert. Danach die vollständige Eingabe
  `https://fluxo-5873/` oder `https://led-wand-foyer/` öffnen.
- `sudo fluxo-server check` prüft zusätzlich von der Box aus Caddy mit
  dem echten öffentlichen CA-Zertifikat, Centrifugo und die aktiven Dienste.
  Der Menüimport und das Öffnen im tatsächlichen Player bleiben
  separate Hardware-Prüfschritte.

### USB-Stick per Terminal prüfen oder vorbereiten

Für die Vorbereitung am Terminal zuerst Gerätename, Größe und vorhandene
Partitionen prüfen. Den USB-Stick vor dem Formatieren aushängen.

```sh
lsblk -o NAME,PATH,SIZE,FSTYPE,TRAN,MOUNTPOINTS
sudo fluxo-server format-usb /dev/sda
sudo fluxo-server export-cert
```

`/dev/sda` ist ein Beispiel für den gesamten Stick. Die Eingabe
`FORMAT /dev/sda` bestätigt das Löschen aller Partitionen und Daten darauf.
Der Befehl erzeugt eine FAT32-Partition mit dem Namen `fluxo`.
`export-cert` schreibt die öffentliche CA-Datei auf einen vorbereiteten
Stick, wenn du am Terminal gezielt ohne weitere Formatierung exportieren
möchtest. Bereits vorbereitete Sticks mit dem früheren Namen `FLUXO`
funktionieren weiter. Über den Zertifikatstaster wird der Stick bei jedem Tastendruck
neu vorbereitet. Die Box verarbeitet jeweils nur ein ausgehängtes USB-Gerät.

### Ein fertiges Inhaltspaket ausliefern

Einen Ordner mit `index.html`, `wall/index.html` oder `touch/index.html`
samt aller benötigten Dateien auf dem NanoPi bereitstellen. Dann lokal
als Administrator ausführen:

```sh
sudo fluxo-server publish /pfad/zum/fertigen-export 2026-12-09.1
```

Der Server kopiert die Dateien vollständig und wechselt erst danach auf
die neue Version. Der Versionsname ist eindeutig. Identische Pakete
lassen sich mit derselben Version erneut anwenden. Für den lokalen
`publish`-Befehl ist der Administrator die Freigabestelle. Die
automatische Annahme signierter CMS-Pakete ist ein eigener
Anschlussbaustein.

[Betrieb, Dienste und Abnahme](BETRIEB.md)
