# fluxo SERVER · Installation auf dem NanoPi

Der Installationsassistent richtet einen **NanoPi R3S-LTS mit Debian 13 Core
(ARM64)** als fluxo SERVER ein. Nach Geräte-ID und optionalem Namen legt
er das passende Administratorkonto an. Danach übernimmt er die
Debian-Updates und richtet Netz, HTTPS, Centrifugo und WireGuard ein.
Systemd startet die Dienste bei jedem Neustart.

Für die CMS-Auslieferung auf einem separaten DEV-System gibt es den
[CMS-Auslieferungsagenten](CMS-AGENT.md). Auf dem NanoPi für den
Standortbetrieb gilt die Anleitung auf dieser Seite. Die Anbindung
des fluxo SERVER an das CMS-Auslieferungsprotokoll steht noch aus.

Der veröffentlichte Inhalt läuft im Browser des Player-Geräts. Die
optionale Android-App verwendet dieselbe HTTPS-Adresse und ergänzt
die Einrichtung, den lokalen Gerätestatus und den verwalteten Kioskmodus.

Bei einem fabrikneuen Gerät zuerst das offizielle Debian-Image auf den
internen Speicher schreiben. Danach stellt `bootstrap.sh` einmalig das
Kommando `sudo fluxo-server install` bereit. Der Assistent richtet die
Dienste ein und erzeugt die Schlüssel für diese Box.

## 1. Debian auf dem Gerät vorbereiten

### Einrichtung vom Mac, Windows oder Ubuntu

Das Setup-Paket entpacken oder einen Signage-Checkout verwenden.
Der Startbefehl prüft die Voraussetzungen und öffnet anschließend den
gemeinsamen Assistenten.

| Rechner | Start aus dem entpackten Ordner | Beim ersten Start |
|---|---|---|
| Aktuelles macOS | `sh server/setup.sh` | Im Apple-Dialog die Command Line Tools installieren und anschließend im selben Terminal Enter drücken. macOS stellt danach Python bereit. |
| Ubuntu | `sh server/setup.sh` | Fehlendes Python und OpenSSH über APT installieren. Für das USB-Werkzeug lädt der Assistent die nötigen Build-Pakete. |
| Windows 11 x64 | `server\setup.cmd` | Fehlendes Python über WinGet und OpenSSH über die Windows-Funktionen installieren. Den FriendlyELEC-Rockchip-Treiber einmalig aus `05_Tools` installieren. |

Der Befehl lädt das festgelegte FriendlyELEC-Paket bei Bedarf herunter,
prüft Größe und SHA-256 und entpackt es. Unter macOS und Ubuntu verwendet
er `rkdeveloptool` und baut das Werkzeug bei Bedarf. Auf einem neuen Mac
lädt der erste Lauf den
festgelegten Rockchip-Quellstand sowie eine per SHA-256 geprüfte
libusb-Version. Die gebaute Datei bleibt im Setup-Ordner. Im MASK-Modus muss genau ein
RK3566 angeschlossen sein. Nach Bestätigung schreibt der Assistent auf
den internen Speicher. Unter Windows öffnet er das mitgelieferte
RKDevTool. Dort den Schreibvorgang ausführen und nach Erfolg das Fenster
schließen. Die USB-Schreibfolge ist auf der jeweiligen Plattform mit
dem NanoPi abzunehmen.

**Nach dem Flashen** das Terminal offen lassen und die dort angezeigten
Schritte ausführen.

1. USB-Datenkabel abziehen und das Netzteil des NanoPi anschließen.
2. Die Buchse **WAN** per Netzwerkkabel direkt mit der Ethernet-Buchse
   oder dem Ethernet-Adapter des Einrichtungsrechners verbinden.
   Die Buchse **LAN** am NanoPi bleibt bis zum Ende der Einrichtung frei.
3. Die Internetverbindung des Einrichtungsrechners für genau diesen
   Ethernet-Anschluss freigeben. Der NanoPi bekommt darüber eine IP-Adresse
   und Internetzugang. Die Adresse zeigt die Debian-Konsole mit
   `ip -br -4 addr` an.
4. Im wartenden Terminal nur die IP-Adresse eingeben. Der Assistent
   überträgt Fluxo per SSH und öffnet die geführte Einrichtung,
   beginnend mit der Geräte-ID.

Am Mac beginnt die Suche nach der Adresse automatisch, sobald der
Schritt zum Netzwerkkabel angezeigt wird. Findet die Internetfreigabe
genau einen passenden NanoPi, wartet der Assistent bis SSH antwortet
und schlägt dessen Adresse zur Bestätigung vor. Falls er nach 90 Sekunden
keine eindeutige Adresse findet, kannst du noch einmal suchen oder eine
Adresse eingeben.

Für den direkten Mac-Anschluss geht das Kabel von der **WAN**-Buchse
zum Ethernet-Adapter am Mac. In **Systemeinstellungen → Allgemein →
Freigabe** die Internetfreigabe öffnen. Bei **Verbindung teilen** den
aktiven Internetanschluss und bei **Für Geräte mit** ausschließlich den
betreffenden Ethernet-Adapter wählen. Nach der Einrichtung die Freigabe
wieder ausschalten. [Apple-Anleitung zur Internetfreigabe](https://support.apple.com/de-de/guide/mac-help/mchlp1540/mac)

Alternativ kann **WAN** an einen Router angeschlossen werden, mit dem
auch der Einrichtungsrechner verbunden ist. In diesem Fall steht die
IPv4-Adresse des NanoPi in der Geräteliste des Routers.

Eine vorhandene ZIP lässt sich mit `--archive PFAD_ZUR_ZIP` verwenden.
Bei einem Abbruch steht die heruntergeladene ZIP für einen weiteren Versuch
bereit. Nach erfolgreicher Einrichtung entfernt `setup` die eigene ZIP
und die entpackten Kopien im Setup-Ordner. Mit `--archive` angegebene
ZIP-Dateien und das einmal gebaute USB-Werkzeug bleiben verfügbar.
Für die einzelnen Schritte stehen `prepare` und, bei installiertem
`rkdeveloptool`, die reine USB-Erkennung `probe` zur Verfügung.

Sobald das frisch geflashte Debian am WAN-Port per SSH erreichbar ist,
das lokale Serverpaket übertragen und den Fluxo-Assistenten starten.
Die IP des NanoPi einsetzen. Für Windows ist auch der OpenSSH-Client
erforderlich.

Mit diesem Befehl kannst du nach einem Verbindungsfehler an der
Einrichtung weiterarbeiten. Das bereits geschriebene Debian bleibt auf dem Gerät.

```sh
python3 server/setup-host.py install NANOPI_IP
```

### Herstellerweg und manuelle Einrichtung

Der NanoPi startet Debian und Fluxo vom internen eMMC. microSD ist als
spätere Erweiterung für Inhalte vorgesehen. USB-A dient dem
Zertifikatsexport. Am USB-C-Anschluss wird bei der Einrichtung das
Herstellerimage per USB übertragen.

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
   `ip -br -4 addr`. Die Erstanmeldung erfolgt auf der Konsole oder am
   direkt angeschlossenen Rechner im Einrichtungsnetz. FriendlyELEC
   dokumentiert `pi` als Erstkonto. Das Herstellerkonto ausschließlich im
   getrennten Einrichtungsnetz verwenden. Das individuelle Passwort
   richtet der Fluxo-Assistent ein.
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

### Dekarium nach dem Löschen wieder einrichten

- Für dieselbe Box wieder ID `1001`, Label **Dekarium** und Alias
  `dekarium` verwenden. Am getrennten Player-Switch gilt das Profil
  **isoliert**.
- Ein neu geflashtes Gerät hat einen neuen SSH-Hostschlüssel. Bei einer
  Warnung den neuen Fingerabdruck über einen vertrauenswürdigen Weg
  prüfen, etwa an der lokalen Konsole mit
  `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`. Anschließend
  den alten Eintrag für die Geräteadresse gezielt mit
  `ssh-keygen -R NANOPI_IP` entfernen und den neuen Schlüssel abgleichen.
- Den vorhandenen Peer `fluxo-1001` am Hub mit dem neuen öffentlichen
  Geräteschlüssel hinterlegen. Die zugewiesene IP `10.213.67.2`
  beibehalten. Wenn das Portal keinen Schlüsseltausch zulässt, den alten
  Peer entfernen und mit derselben IP neu anlegen.
- Die neu erzeugte Stamm-CA am Zert-Knopf exportieren und die bisherige
  CA auf den Testrechnern und angeschlossenen Playern ersetzen. Das gilt
  auch dann, wenn die beiden `.local`-Adressen identisch bleiben.

### Geräte-IDs für Server und Player

fluxo SERVER und fluxo PLAYER verwenden projektübergreifend dieselbe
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

Installer-Archiv und zugehörige `.sha256`-Datei auf dem Mac im gleichen
Ordner ablegen und vor dem Kopieren prüfen.

```sh
shasum -a 256 -c fluxo-server-installer-0.1.19.tar.gz.sha256
```

Nach erfolgreicher Prüfung das Archiv vom Mac auf den NanoPi kopieren.
`NANOPI_IP` durch
seine aktuelle IP ersetzen. Beim direkten Anschluss an Dekarium war es
`192.168.2.2`. Die Adresse vor dem Kopieren prüfen.

```sh
scp fluxo-server-installer-0.1.19.tar.gz pi@NANOPI_IP:~/
ssh pi@NANOPI_IP
setup_dir=$(mktemp -d)
tar -xzf ~/fluxo-server-installer-0.1.19.tar.gz -C "$setup_dir"
sudo sh "$setup_dir/server/bootstrap.sh"
sudo fluxo-server --version
sudo SSH_CONNECTION="$SSH_CONNECTION" fluxo-server install
```

Alternativ auf dem NanoPi direkt aus einem Signage-Checkout
`sudo sh server/bootstrap.sh` ausführen. Die getestete Archivversion
0.1.19 stammt aus [Commit `f64da9f`](https://github.com/systopicode/signage/commit/f64da9f).
Für eine manuelle Aktualisierung das neue
Paket kopieren, entpacken und `bootstrap.sh` erneut ausführen. Mit
`sudo fluxo-server install` die vorhandene Einrichtung prüfen und anwenden,
damit neue Dienste und Einstellungen aktiv werden. Die Geräte-ID bleibt
erhalten. Anschließend Version und `sudo fluxo-server check` prüfen.

**Direkt am Mac per WAN-SSH** zeigt
`printf '%s\n' "$SSH_CONNECTION"` auf dem NanoPi als erstes Feld die
Quelladresse des Macs. Wer nach der Einrichtung noch einmal direkt
verbinden muss, ergänzt beim letzten Befehl
`--provision-ssh MAC_ETHERNET_IP`. Die Firewall akzeptiert neue
Verbindungen für 30 Minuten ab Start der Fluxo-Firewall und nur von
dieser Adresse. Die übrigen Fluxo-Dienste starten anschließend.
`sudo fluxo-server close-wan` schließt das Fenster früher. Neustart oder
Neuladen der Fluxo-Firewall schließt es ebenfalls. Bereits aufgebaute
SSH-Sitzungen enden, sobald sie getrennt werden.

**Optionaler Paketcache** für denselben Debian-Stand. Das Cache-Archiv
zusammen mit dem Installer kopieren und vor dem letzten Befehl entpacken.
Anschließend `--package-cache "$setup_dir/packages"` ergänzen.

```sh
mkdir "$setup_dir/packages"
tar -xzf ~/fluxo-debian-trixie-arm64-cache-2026-12-09.tar.gz -C "$setup_dir/packages"
```

Der Assistent lädt die signierten Debian-Paketlisten und installiert die
regulären Updates und benötigten Dienste automatisch. Am Ende meldet er
noch anstehende Paketänderungen und einen von Debian gemeldeten
Neustartbedarf. Bei verbleibenden Paketänderungen sind die Paketlisten
für die Prüfung mit `apt-get --simulate dist-upgrade` noch vorhanden.
Ansonsten räumt der Assistent die regenerierbaren APT-Caches auf. Beim
optionalen Paketcache werden nur Pakete wiederverwendet, deren Prüfsumme
zum aktuellen Debian-Index passt.
Internet wird für die Paketlisten und gegebenenfalls zusätzliche
Downloads benötigt.

### SSH- und sudo-Zugang

`pi` ist beim Herstellerimage das Konto für den ersten Einstieg.
Aus der Geräte-ID bildet der Assistent den neuen Benutzernamen,
beispielsweise `fluxo-1001`. Für dieses Konto vergibst du ein
individuelles Passwort. Optional zeigt der Assistent einmalig einen
Zufallsvorschlag an. Das gewählte Passwort gehört in den Team-Tresor.

1. Am Mac einen vorhandenen persönlichen SSH-Schlüssel verwenden. Bei
   Bedarf mit `ssh-keygen -t ed25519 -f ~/.ssh/fluxo_admin` einen neuen
   Schlüssel mit Passphrase anlegen und mit
   `ssh-add ~/.ssh/fluxo_admin` laden. Eine vorhandene Schlüsseldatei
   beim Erzeugen unangetastet lassen.
2. Im Assistenten den **öffentlichen** Schlüssel einfügen, beispielsweise
   den Inhalt von `~/.ssh/fluxo_admin.pub`. Im zweiten Terminal als
   `fluxo-1001` per Schlüssel anmelden, anschließend `sudo -v` ausführen
   und das neue Gerätepasswort prüfen. Die erste Sitzung offen halten.
   Nach dem Anwenden lässt OpenSSH nur das neue Konto per Schlüssel zu.
   Die Passwörter von `pi` und `root` werden gesperrt. Das neue Passwort
   bleibt für `sudo` und die lokale Gerätekonsole gültig.
3. Für die Wartung den vorgesehenen Zugang über den WireGuard-Hub
   prüfen und erst danach den NanoPi beim Kunden anschließen. Im
   Geräteverzeichnis stehen SSH-Benutzer, Zugangsstatus und Tresorverweis.
   Player-PINs gehören ebenfalls in den Team-Tresor.

Nach der WireGuard-Abfrage zeigt der Assistent die kopierbare Geräteübergabe
für das Geräteverzeichnis. Sie enthält Geräte-ID, Name, Alias, Status-URL,
LAN/DHCP, VPN-Peer, Endpunkt und Tunnel-IPs, Softwareversion, SSH-Konto
und Port, WAN-Wartungsstatus, CA-Dateiname und einen Tresorverweis.
Sie lässt sich jederzeit mit
`sudo fluxo-server uebergabe` erneut anzeigen.

Das Fluxo-Logo erscheint beim Start des Installers und bei der
interaktiven SSH-Anmeldung. Die SSH-Anmeldung zeigt zusätzlich den Hostnamen.
Dateikopien und einzelne SSH-Kommandos behalten ihre normale Ausgabe.

### Was der Assistent fragt

| Eingabe | Beispiel und Bedeutung |
|---|---|
| Geräte-ID | `5873` → `fluxo-5873`. Bei erneuter Einrichtung bleibt die ID erhalten. |
| Anzeigename | „LED-Wand Foyer“ ergibt den Alias `led-wand-foyer`. Beide lokalen HTTPS-Adressen führen zum selben Gerät. |
| Zugang | Ein Gerätepasswort vergeben und den öffentlichen SSH-Schlüssel einfügen. Zweite Anmeldung und `sudo` prüfen. |
| Netzwerkdetails manuell einstellen | Normalerweise Enter für **nein**. Der Assistent erkennt WAN und LAN und verwendet **isoliert**, `172.27.73.1/24` und DHCP `172.27.73.50–172.27.73.199`. Im Kundennetz **ja** wählen und die freigegebenen Netzwerte eingeben. |
| WireGuard-Endpunkt | Vorgabe `vpn.fluxo.systems:51820`, bei Bedarf überschreiben. |
| Einrichtung anwenden | Erst die ausdrückliche Bestätigung installiert Pakete und aktiviert die Dienste. |
| WireGuard | Nach der Grundinstallation zeigt der Assistent den öffentlichen Geräteschlüssel und wartet auf die Registrierung am Hub. |

Bei der Paketinstallation stellt der Assistent den im FriendlyELEC-Image
vorkonfigurierten Debian-Spiegel in `/etc/apt/sources.list` auf
`deb.debian.org` um. Er legt die ursprüngliche Datei als
`/etc/apt/sources.list.friendlyelec` ab. Andere Paketquellen werden übernommen.

Im isolierten Player-LAN empfiehlt der Installer
`https://fluxo-5873.local/` und bei vergebenem Alias
`https://led-wand-foyer.local/`. Beide Namen werden automatisch per mDNS
am LAN-Port angekündigt. Player mit mDNS erreichen sie im selben Netz
auch ohne WAN, Standardgateway oder externen DNS. dnsmasq liefert
zusätzlich die bisherigen Kurznamen `fluxo-5873` und `led-wand-foyer`.
Die Player erhalten keine Standardroute per DHCP. Der NanoPi leitet
zwischen LAN und WAN keinen Verkehr weiter.

Im Kundennetz legt die IT die DNS-Einträge für die gewählten Servernamen an.
DHCP und die `.local`-Ankündigungen der Box sind in diesem Modus aus.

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
   wählen. Den **öffentlichen Schlüssel des Hubs** aus der
   Schnittstellenübersicht von `wg0`, die vergebene Tunnel-IP der Box und
   die Hub-Adresse `10.213.67.1` eingeben. Die beiden IPs im Assistenten
   ohne Netzmaske eingeben. Der private Geräteschlüssel bleibt auf der Box.
5. **Tunnel prüfen.** Der Assistent zeigt getrennte Ergebnisse für Handshake
   und Ping. Bei einer frischen SSH-Einrichtung pausiert er bei einem Fehler,
   sodass der Einrichtungszugang verfügbar bleibt. Den aktuellen öffentlichen
   Geräteschlüssel und das leere Pre-Shared-Key-Feld am gespeicherten Peer
   prüfen. Schlägt der Handshake nach dem Leeren weiter fehl, nur diesen Peer
   deaktivieren und speichern, dann wieder aktivieren und speichern. Im
   offenen Terminal bei `[testen]` Enter drücken.

```sh
sudo fluxo-server status
sudo fluxo-server ping
sudo fluxo-server check --expect-vpn
```

`ping` sendet Prüfpakete zum WAN-Gateway und bei gekoppeltem VPN zum
Hub. `status` zeigt auch den letzten WireGuard-Handshake. Gibt es einen
Handshake ohne Ping-Antwort, ist die Gegenstelle auf ICMP-Freigabe zu prüfen.
Die Freigabe braucht eine neue Schlüsselanmeldung über den VPN-Wartungsweg.
In dieser SSH-Sitzung prüft `sudo SSH_CONNECTION="$SSH_CONNECTION" fluxo-server check --from-vpn`
das Gerätekonto, die Adressen und die bestehende TCP-Verbindung im Tunnel.
Anschließend `sudo fluxo-server close-wan` ausführen und
`--expect-closed-wan` zum Prüfbefehl ergänzen. Die Ausnahme
läuft auch ohne den manuellen Befehl automatisch ab.

## 4. HTTPS, Player und USB-Zertifikat

- Die Geräteseite mit ID, Namen, aktiver Inhaltsversion und Betriebsprüfungen
  ist im isolierten LAN unter `https://fluxo-5873.local/status.html` erreichbar. Der Assistent
  speichert sie außerhalb der Inhaltsversionen. Die Startadresse `/` ist
  für den jeweils aktiven Export vorgesehen.
- Unter **fluxo PLAYER im LAN** stehen Geräte-IDs aus aktuellen
  Kontaktmeldungen der eingerichteten Android-App. Die Start-URL der App
  muss zum Server im direkt erreichbaren LAN führen. Ab zwei Minuten ohne
  Meldung entfernt die nächste Serverprüfung die ID aus der Liste.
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

Der Assistent wiederholt den USB-Hinweis in der Abschlussübersicht.
Danach kann er die Anleitung für die USB-Wiederherstellung anzeigen.
Später ist sie mit `sudo fluxo-server recovery` verfügbar. Der Befehl
zeigt die Schritte an. Der USB-Modus wird am NanoPi mit MASK gestartet.
- Das exportierte öffentliche Stammzertifikat auf dem Player als
  vertrauenswürdig installieren. Bestehende Geräte können dieselbe CA
  nach dem Update weiterverwenden. Danach im isolierten LAN
  `https://fluxo-5873.local/` oder `https://led-wand-foyer.local/` öffnen.
  Vor der ersten Veröffentlichung die Adresse mit `/status.html` prüfen.
- Für die erste Abnahme den Browser verwenden, der die importierte CA
  als vertrauenswürdig anzeigt. Die signierte Android-App 0.1.25 benötigt
  die Standort-CA im Android-Systemvertrauensspeicher. Der gewöhnliche
  USB-Import legt sie im Benutzervertrauensspeicher ab. Die App-Abnahme
  hängt deshalb vom Verwaltungsverfahren der konkreten Box ab.
- `sudo fluxo-server check` prüft zusätzlich von der Box aus Caddy mit
  dem öffentlichen CA-Zertifikat für alle Namen, Centrifugo und die aktiven
  Dienste. Am echten Player mit abgezogenem WAN prüfen, dass sein System
  `.local` auflöst und HTTPS nach dem CA-Import öffnet. Bei Geräten ohne
  mDNS bleibt der Kurzname über den lokalen DHCP-DNS verfügbar.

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

Für eine aus **Signage → Packages** gebaute CMS-Version den vollständigen
Versionsordner einschließlich `manifest.json` übertragen und die
CMS-Prüfung explizit anfordern. Eindeutige CMS-Exporte prüft der
Server auch beim Aufruf ohne `--cms-export`.

```sh
sudo fluxo-server publish --cms-export /pfad/zur/cms-version paket-24-v3
```

Der Server prüft Dateiliste, Dateigrößen, SHA-256, Startseite, Layer und
Player-Zuordnungen vor dem Umschalten. Eine fehlerhafte Lieferung lässt die
bisherige Version aktiv. Anschließend die Kiosk-URL im Browser des
Player-Geräts öffnen, zum Beispiel
`https://fluxo-1001.local/player/?key=CMS_PLAYER_KEY`. Die optionale
Android-App nimmt dieselbe URL als Start-Adresse. Der CMS-Player-Key
wählt die zugewiesene Ausspielung. Die vierstellige ID gehört zur
Geräteverwaltung und App-Kontaktmeldung.

[Betrieb, Dienste und Abnahme](BETRIEB.md)
