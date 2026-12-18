# fluxo SERVER · Installation auf dem SERVER

[Einrichtung, Werksfreigabe und Übergabe](../EINRICHTUNG.md)

**Wechsel der PLAYER-Adresse ab SERVER 0.1.68**

Im isolierten LAN bleibt die Werksfreigabe nach einem DHCP-Wechsel erhalten. Der SERVER prüft die alte Adresse und ordnet die neue erst nach Prüfung der Geräte-ID und des Zertifikats zu. Bei einem bereits gekoppelten PLAYER dient der DHCP-Name nur als Hinweis. Bei einer erneuten Anmeldung prüft der SERVER das Clientzertifikat. Ein belegtes Ziel oder ein noch erreichbarer identischer PLAYER an der bisherigen Adresse stoppt den Wechsel. Eine Internetfreigabe wird nicht übertragen.

Bei „Unverified“ zunächst den nächsten Statusbericht abwarten und im CMS **Check for players** wählen. Bleibt die Anzeige bestehen, Strom, LAN, doppelte Geräte-IDs und Werkszuordnung prüfen. Ein erneutes Koppeln des SERVER mit dem CMS ist dafür nicht nötig.

Ab SERVER 0.1.66 vor der ersten CMS-Wartung [Projektfreigabe und Schlüsselzuordnung](../EINRICHTUNG.md#projektfreigaben-für-wartung-und-veröffentlichung) durchführen. Die Erstfreigabe erfolgt im CMS-Profil. Der SERVER erhält nur den öffentlichen Schlüssel.

Der Installationsassistent richtet einen **SERVER mit Debian 13 Core
(ARM64)** als fluxo SERVER ein. Nach Geräte-ID und optionalem Namen legt
er das passende Administratorkonto an. Danach übernimmt er die
Debian-Updates und richtet Netz, HTTPS, Centrifugo und WireGuard ein.
Systemd startet die Dienste bei jedem Neustart.

Der SERVER kann CMS-Inhalte automatisch per HTTPS abrufen. Den SERVER
nach der Einrichtung einmal im CMS unter **Signage → Devices → Add SERVER**
anlegen. Den dort erzeugten Verbindungslink in **SERVER Config → Connect to CMS**
einfügen. [CMS-Auslieferung und DEV-Installation](CMS-AGENT.md)

Der veröffentlichte Inhalt läuft im Browser des PLAYER-Geräts. Die
optionale Android-App verwendet dieselbe HTTPS-Adresse und ergänzt
die Einrichtung, den lokalen Gerätestatus und den verwalteten Kioskmodus.

Bei einem fabrikneuen Gerät zuerst das offizielle Debian-Image auf den
internen Speicher schreiben. Danach stellt `bootstrap.sh` einmalig das
Kommando `sudo fluxo-server install` bereit. Der Assistent richtet die
Dienste ein und erzeugt die Schlüssel für diese Box.

Im [gemeinsamen Büroablauf](../EINRICHTUNG.md) am Mac **3 → 2** für die USB-Neuinstallation wählen. Läuft bereits frisches Debian mit aktivem Werkzugang `pi`, mit **3 → 3** oder `sh server/setup.sh install` direkt zur Netzwerkeinrichtung gehen. Der Mac sucht die IP-Adresse. Eine bekannte IP kannst du mit `sh server/setup.sh install 192.168.2.4` direkt übergeben. Die Beispieladresse durch die Adresse des SERVER ersetzen. Bei bereits gesperrtem Werkzugang über das Wartungskonto mit `sudo fluxo-server check` prüfen und bei Bedarf mit `sudo fluxo-server install` fortsetzen.

### Vor dem Flashen

Ab SERVER 0.1.70 fragt der Assistent bei Neuinstallation und Fortsetzung auf frischem Debian nach der öffentlichen Datei `fluxo-project-public.key` und dem separat bestätigten öffentlichen Schlüssel aus der Projektübergabe. [Im CMS vorbereiten](../EINRICHTUNG.md#projektfreigaben-für-wartung-und-veröffentlichung). Beide Werte lassen sich auch mit `--public-key PFAD --expected SCHLÜSSEL` übergeben. Ohne übereinstimmende Angaben startet der Flashvorgang nicht. Zur reinen Vorbereitung des Debian-Pakets steht `python3 server/setup-host.py prepare` zur Verfügung.

Bei direktem `sudo fluxo-server install` ohne vorhandenen Schlüssel den öffentlichen Schlüssel aus dem CMS und den Vergleichswert aus der Übergabe eingeben. Ein bereits eingerichtetes Gerät behält seinen Schlüssel. Unter `sudo fluxo-server handover` **CMS project key SHA-256** mit der Projektübergabe abgleichen. Die spätere CMS-Kopplung bleibt ein eigener Schritt. Vor Versand eine neue Veröffentlichung am Bildschirm prüfen.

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
dem SERVER abzunehmen.

**Nach dem Flashen** das Terminal offen lassen und die dort angezeigten
Schritte ausführen.

1. USB-Datenkabel abziehen und das Netzteil des SERVER anschließen.
2. Die Buchse **WAN** per Netzwerkkabel direkt mit der Ethernet-Buchse
   oder dem Ethernet-Adapter des Einrichtungsrechners verbinden.
   Die Buchse **LAN** am SERVER bleibt bis zum Ende der Einrichtung frei.
3. Die Internetverbindung des Einrichtungsrechners für genau diesen
   Ethernet-Anschluss freigeben. Der SERVER bekommt darüber eine IP-Adresse
   und Internetzugang. Die Adresse zeigt die Debian-Konsole mit
   `ip -br -4 addr` an.
4. Im wartenden Terminal nur die IP-Adresse eingeben. Der Assistent
   überträgt fluxo per SSH und öffnet die geführte Einrichtung,
   beginnend mit der Geräte-ID.

Am Mac beginnt die Suche nach der Adresse automatisch, sobald der
Schritt zum Netzwerkkabel angezeigt wird. Findet die Internetfreigabe
genau einen passenden SERVER, wartet der Assistent bis SSH antwortet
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
IPv4-Adresse des SERVER in der Geräteliste des Routers.

Eine vorhandene ZIP lässt sich mit `--archive PFAD_ZUR_ZIP` verwenden.
Bei einem Abbruch steht die heruntergeladene ZIP für einen weiteren Versuch
bereit. Nach erfolgreicher Einrichtung entfernt `setup` die eigene ZIP
und die entpackten Kopien im Setup-Ordner. Mit `--archive` angegebene
ZIP-Dateien und das einmal gebaute USB-Werkzeug bleiben verfügbar.
Für die einzelnen Schritte stehen `prepare` und, bei installiertem
`rkdeveloptool`, die reine USB-Erkennung `probe` zur Verfügung.

Sobald das frisch geflashte Debian am WAN-Port per SSH erreichbar ist,
das lokale SERVER-Paket übertragen und den fluxo-Assistenten starten.
Die IP des SERVER einsetzen. Für Windows ist auch der OpenSSH-Client
erforderlich.

Unter Windows auf frischem Debian mit `server\setup.cmd install NANOPI_IP` fortsetzen, unter macOS und Ubuntu mit `sh server/setup.sh install NANOPI_IP`. Beide Einstiege prüfen denselben Projektschlüssel.

Mit diesem Befehl kannst du nach einem Verbindungsfehler an der
Einrichtung weiterarbeiten. Das bereits geschriebene Debian bleibt auf dem Gerät.

```sh
python3 server/setup-host.py install NANOPI_IP
```

### Herstellerweg und manuelle Einrichtung

Der SERVER startet Debian und fluxo vom internen eMMC. microSD ist als
spätere Erweiterung für Inhalte vorgesehen. USB-A dient dem
Zertifikatsexport. Am USB-C-Anschluss wird bei der Einrichtung das
Herstellerimage per USB übertragen.

1. Das offizielle **Debian 13 Core USB-Upgrade-Paket** für den SERVER
   herunterladen und entpacken.
   [FriendlyELEC · Debian-13-USB-Upgrade](https://drive.google.com/file/d/1VfDdDBXfs18_QL_0vZgBXlX6y5ms9MZX/view)
2. Den ausgeschalteten SERVER bei gedrückter MASK-Taste über ein
   USB-Datenkabel mit dem Rechner verbinden. Die Taste laut FriendlyELEC
   mindestens drei Sekunden halten und bei leuchtender Status-LED loslassen.
   Die Herstelleranleitung verwendet `RKDevTool.exe` unter Windows.
   Die Installation **überschreibt den internen eMMC**. Nach dem Flashen
   den SERVER vom eMMC starten und über das 5-V-Netzteil versorgen.
   [FriendlyELEC · Installation per USB](https://wiki.friendlyelec.com/wiki/index.php/NanoPi_R3S#Option_3:_Install_OS_via_USB)
3. WAN mit dem Router oder direkt mit dem Mac verbinden. Beim Mac muss die
   Internetfreigabe vom aktiven Internetanschluss auf den verwendeten
   Ethernet-Adapter laufen. Das versorgt den SERVER mit DHCP und Internet
   für die Paketinstallation. LAN während der Grundinstallation physisch
   vom Kundennetz getrennt lassen.
4. IP-Adresse im Router, über die lokale Debian-Konsole oder an der
   Mac-Internetfreigabe ermitteln. Die Debian-Konsole zeigt sie mit
   `ip -br -4 addr`. Die Erstanmeldung erfolgt auf der Konsole oder am
   direkt angeschlossenen Rechner im Einrichtungsnetz. FriendlyELEC
   dokumentiert `pi` als Erstkonto. Das Herstellerkonto ausschließlich im
   getrennten Einrichtungsnetz verwenden. Das individuelle Passwort
   richtet der fluxo-Assistent ein.
   [FriendlyELEC · Debian Core](https://wiki.friendlyelec.com/wiki/index.php/NanoPi_R3S#Work_with_Debian_Core)

Für den direkten Mac-Anschluss zuerst auf dem SERVER prüfen:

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
  `dekarium` verwenden. Am getrennten PLAYER-Switch gilt das Profil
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
  CA auf den Testrechnern und angeschlossenen PLAYER ersetzen. Das gilt
  auch dann, wenn die beiden `.local`-Adressen identisch bleiben.

### Geräte-IDs für SERVER und PLAYER

fluxo SERVER und fluxo PLAYER verwenden projektübergreifend dieselbe
vierstellige Nummernreihe ab `1001`. Vor der Einrichtung die nächste freie
Nummer im internen Geräteverzeichnis eintragen und am Gerät als `ID ####`
anbringen. Das Verzeichnis wird außerhalb des Repositories geführt. Es
enthält ID, Gerätetyp, Projekt, Label und Status.

Die ID bleibt der Hardware zugeordnet. Sie bleibt auch bei einer erneuten
Installation oder einem Projektwechsel erhalten. Ausgemusterte Nummern bleiben
vergeben. Ein Ersatzgerät erhält eine eigene ID und kann das Standortlabel
übernehmen. Beim SERVER ergibt die Nummer den festen Hostnamen `fluxo-####`.
Der optionale DNS-Alias aus dem Label funktioniert als eigener Hostname.

## 2. Assistenten installieren und starten

Installer-Archiv und zugehörige `.sha256`-Datei auf dem Mac im gleichen
Ordner ablegen und vor dem Kopieren prüfen.

```sh
shasum -a 256 -c fluxo-server-installer-0.1.19.tar.gz.sha256
```

Nach erfolgreicher Prüfung das Archiv vom Mac auf den SERVER kopieren.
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

Alternativ auf dem SERVER direkt aus einem Signage-Checkout
`sudo sh server/bootstrap.sh` ausführen. Die getestete Archivversion
0.1.19 stammt aus [Commit `f64da9f`](https://github.com/systopicode/signage/commit/f64da9f).
Für eine manuelle Aktualisierung das neue
Paket kopieren, entpacken und `bootstrap.sh` erneut ausführen. Mit
`sudo fluxo-server install` die vorhandene Einrichtung prüfen und anwenden,
damit neue Dienste und Einstellungen aktiv werden. Die Geräte-ID bleibt
erhalten. Anschließend Version und `sudo fluxo-server check` prüfen.

**Direkt am Mac per WAN-SSH** zeigt
`printf '%s\n' "$SSH_CONNECTION"` auf dem SERVER als erstes Feld die
Quelladresse des Macs. Wer nach der Einrichtung noch einmal direkt
verbinden muss, ergänzt beim letzten Befehl
`--provision-ssh MAC_ETHERNET_IP`. Die Firewall akzeptiert neue
Verbindungen für 30 Minuten ab Start der fluxo-Firewall und nur von
dieser Adresse. Die übrigen fluxo-Dienste starten anschließend.
`sudo fluxo-server close-wan` schließt das Fenster früher. Neustart oder
Neuladen der fluxo-Firewall schließt es ebenfalls. Bereits aufgebaute
SSH-Sitzungen enden, sobald sie getrennt werden.

**Optionaler Paketcache** für denselben Debian-Stand. Das Cache-Archiv
zusammen mit dem Installer kopieren und vor dem letzten Befehl entpacken.
Anschließend `--package-cache "$setup_dir/packages"` ergänzen.

```sh
mkdir "$setup_dir/packages"
tar -xzf ~/fluxo-debian-trixie-arm64-cache-2026-12-09.tar.gz -C "$setup_dir/packages"
```

Der Assistent lädt die signierten Debian-Paketlisten ohne übersetzte
Paketbeschreibungen. Er installiert die regulären Updates und benötigten
Dienste automatisch. Am Ende meldet er
noch anstehende Paketänderungen und einen von Debian gemeldeten
Neustartbedarf. Bei verbleibenden Paketänderungen sind die Paketlisten
für die Prüfung mit `apt-get --simulate dist-upgrade` noch vorhanden.
Ansonsten räumt der Assistent die regenerierbaren APT-Caches auf. Beim
optionalen Paketcache werden nur Pakete wiederverwendet, deren Prüfsumme
zum aktuellen Debian-Index passt.
Internet wird für die Paketlisten und gegebenenfalls zusätzliche
Downloads benötigt.

SERVER-Updates nutzen unveränderte Laufzeitdateien von Centrifugo und
Zeroconf während der Installation und beim Rollback gemeinsam. Neue Dateien
ersetzen sie im vorbereiteten Update-Verzeichnis atomar.

Der Assistent richtet die automatische HTTPS-Prüfung beim Start und nach
einer Korrektur der Systemzeit ein. Sie prüft die vorhandene Zertifikatskette
und lässt Caddy bei einem abgelaufenen Zertifikat neu starten. Die Standort-CA bleibt
installiert.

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
   prüfen und erst danach den SERVER beim Kunden anschließen. Im
   Geräteverzeichnis stehen SSH-Benutzer, Zugangsstatus und Tresorverweis.
   PLAYER-PINs gehören ebenfalls in den Team-Tresor.

Nach der WireGuard-Abfrage zeigt der Assistent die kopierbare Geräteübergabe
für das Geräteverzeichnis. Sie enthält Geräte-ID, Name, Alias, Status-URL,
LAN/DHCP, VPN-Peer, Endpunkt und Tunnel-IPs, Softwareversion, SSH-Konto
und Port, WAN-Wartungsstatus, CA-Dateiname und einen Tresorverweis.
Sie lässt sich jederzeit mit
`sudo fluxo-server uebergabe` erneut anzeigen.

Das fluxo-Logo erscheint beim Start des Installers und bei der
interaktiven SSH-Anmeldung. Die SSH-Anmeldung zeigt zusätzlich den Hostnamen.
Dateikopien und einzelne SSH-Kommandos behalten ihre normale Ausgabe.

### What setup asks for

| Prompt | What to enter |
|---|---|
| Four-digit device ID from the label | `5873` becomes `fluxo-5873`. Re-running setup keeps the current ID. |
| Display name | A name such as “Lobby display” suggests `lobby-display` as a local alias. Both SERVER names lead to the same device. |
| Account | Choose the device password for `sudo` and the local console. Add your public SSH key for SSH sign-in. Test a new SSH session with `sudo`. |
| Configure network settings manually | Press Enter for **no** to use the detected ports, the **isolated** LAN, `172.27.73.1/24` and DHCP `172.27.73.50–172.27.73.199`. For a managed customer network, choose **yes** and enter the values issued by site IT. |
| WireGuard endpoint | Accept `vpn.fluxo.systems:51820` or enter the correct endpoint. |
| Start setup | Confirm the cable assignments and settings before applying them. |
| WireGuard peer | Register the device public key on the hub and test the tunnel. |
| Allow HTTPS from the WireGuard hub | Choose **yes** if the hub is configured for maintenance HTTPS. The default on a new SERVER is **no**. |

The first interactive setup displays the **Device PIN** and the **SERVER Config
password**. Save both in the team vault under the SERVER ID. Sign in with
the PIN (`sudo fluxo-server config-pin`). Choose **Unlock admin settings** and
enter the password (`sudo fluxo-server config-password`) for device changes,
CMS pairing, USB input, external website rules and live data sources.
The password dialog grants admin access for up to ten minutes. Use **Lock admin settings** to return to basic access immediately. The **PLAYER PIN** unlocks the individual PLAYER’s Config, which
is also accessible from the SERVER Config.
Copy the connection link from the CMS and paste it into **Connect to CMS**
in SERVER Config. [CMS setup steps](CMS-AGENT.md)
You can change the name shown in SERVER Config under **Device settings**.
The installed Device ID and the existing network names also appear in Config.

Setup changes the FriendlyELEC package mirror in `/etc/apt/sources.list`
to `deb.debian.org` and keeps the original as
`/etc/apt/sources.list.friendlyelec`. It preserves other package sources.

An isolated PLAYER LAN advertises `https://fluxo-5873.local/` and any
site alias such as `https://lobby-display.local/` through mDNS. The
short names are also available through dnsmasq. Android DHCP clients
receive the SERVER as a router so their mDNS resolver can reach the
multicast address. By default, other DHCP clients receive no default route
and forwarding is blocked. In SERVER Config, **Other devices on the PLAYER LAN**
allows individual non-PLAYER devices to reach the public IPv4 Internet.
[Enable and revoke access](BETRIEB.md#internet-für-einzelne-geräte-freigeben).
Local playback works with WAN disconnected. In customer-network mode, site IT
supplies DNS and the box disables its DHCP and mDNS services.

## 3. Pair WireGuard with the hub

1. Keep the setup window open. The device shows its public WireGuard key.
   On an already installed device, use `sudo fluxo-server wireguard` to
   continue pairing or `sudo fluxo-server peer-info` to show the key again.
2. Open the [WireGuard portal](https://vpn.fluxo.systems/) and select
   **Interfaces → wg0**. Add the peer or edit the existing peer with the
   device name, for example `fluxo-5873`. The portal can associate the
   peer with an operator account.
3. Enter the device public key. Clear the pre-shared key if the form
   fills it in. Give the peer a free tunnel IP with a `/32` prefix.
   Configure its client Allowed IPs as the hub address only
   (`10.213.67.1/32` on the fluxo hub). Leave additional allowed IPs blank.
4. Save the peer, reopen it to confirm the pre-shared key is empty and
   return to setup. Choose **yes**. Enter the hub public key, the box
   tunnel IP and the hub tunnel IP. Enter both IPs without a prefix here.
   The box keeps its private WireGuard key.
5. Check the handshake and tunnel ping. If the handshake fails, verify
   the device public key and saved pre-shared key field. If it still
   fails after clearing the field, disable and save only this peer,
   then enable and save it again. Press Enter at **retry** to test again.
   A working handshake with a failed ping can indicate a tunnel address
   or ICMP filtering problem at the hub.

```sh
sudo fluxo-server status
sudo fluxo-server ping
sudo fluxo-server check --expect-vpn
```

The box-to-hub tunnel test is one part of handover. Open a separate SSH
session from the maintenance computer through the approved relay and run
`sudo SSH_CONNECTION="$SSH_CONNECTION" fluxo-server check --from-vpn`
on the box. After verifying access, close the WAN exception with
`sudo fluxo-server close-wan` or confirm it in setup. Test again with
`--expect-closed-wan`. The temporary WAN SSH allowance expires automatically.

## 4. HTTPS, PLAYERS and remote maintenance

The installer offers **Allow HTTPS from the WireGuard hub** once the
box is paired. Accept it only where the hub relay and maintenance peer
allowlist are configured. Follow [Remote maintenance on macOS and Windows](FERNWARTUNG.md)
to test the actual SSH and HTTPS paths before closing temporary WAN SSH.
Run `sudo fluxo-server handover` to record the device, tunnel addresses,
status URL, public certificate filename and SHA-256 fingerprint.

On the PLAYER LAN, open SERVER Config and choose **Download the SERVER
root certificate**. For first-time trust, use the USB export or obtain the
public certificate over verified SSH. See [SERVER Config](BETRIEB.md#server-config)
for PLAYER detection, adding another PLAYER and certificate verification.


- Die Geräteseite mit ID, Namen, aktiver Inhaltsversion und Betriebsprüfungen
  ist im isolierten LAN unter `https://fluxo-5873.local/config/` erreichbar. Der Assistent
  speichert sie außerhalb der Inhaltsversionen. Die Startadresse `/` ist
  für den jeweils aktiven Export vorgesehen.
- Unter **fluxo PLAYER im LAN** stehen Geräte-IDs aus aktuellen
  Kontaktmeldungen der eingerichteten Android-App. Die Start-URL der App
  muss zum SERVER im direkt erreichbaren LAN führen. Ab zwei Minuten ohne
  Meldung entfernt die nächste SERVER-Prüfung die ID aus der Liste.
- Am isolierten LAN einen Rechner als DHCP-Client anschließen. Er sollte
  eine Adresse aus dem gewählten Pool erhalten und den SERVER anpingen
  können. Ohne Freigabe muss der Internetzugriff über die Box gesperrt sein.
  Nur im freigegebenen Testnetz **Allow internet** für den Testrechner
  mit dem SERVER-Passwort bestätigen, DHCP erneuern und den Internetzugriff
  testen. Haken entfernen und sofortige Sperre prüfen. Für restriktive
  Standorte die [Standortsperre](SICHERHEITSPRUEFUNG.md#standortsperre) prüfen.
- Im Setup nach der Übergabe den Export wählen. Falls nötig USBGuard bei abgezogenen USB-Geräten über eingebautes LAN einrichten und die Regeln nach Prüfung mit `APPLY` bestätigen. Einen USB-Stick mit genau einer FAT32-Partition direkt am SERVER anschließen. Später den **Zert-Knopf** drücken oder `sudo fluxo-server export-cert` verwenden. Der SERVER schreibt das öffentliche
  Zertifikat als `fluxo-5873-ca.crt` für die Beispiel-ID `5873`.
  Die rote System-LED blinkt schnell während des Exports. Drei deutliche
  rote Pulse nach dem Aushängen zeigen den Erfolg an. Zwei lange Pulse
  melden einen Fehler. Das Einstecken allein löst keine Formatierung aus.

Ab SERVER 0.1.67 ist der Stickname frei. Bei älteren Ständen kann CERT den Stick löschen.
Danach kann er die Anleitung für die USB-Wiederherstellung anzeigen.
Später ist sie mit `sudo fluxo-server recovery` verfügbar. Der Befehl
zeigt die Schritte an. Der USB-Modus wird am SERVER mit MASK gestartet.
- Das exportierte öffentliche Stammzertifikat auf dem PLAYER als
  vertrauenswürdig installieren. Bestehende Geräte können dieselbe CA
  nach dem Update weiterverwenden. Danach im isolierten LAN
  `https://fluxo-5873.local/` oder `https://led-wand-foyer.local/` öffnen.
  Vor der ersten Veröffentlichung die Adresse mit `/config/` prüfen.
- Für die erste Abnahme den Browser verwenden, der die importierte CA
  als vertrauenswürdig anzeigt. Für die signierte Android-App mit privater
  CA den [Standort-Build](../player/README.md#build-a-release-for-a-site-with-a-private-ca)
  oder den verwalteten Android-Systemvertrauensspeicher verwenden.
  Ein gewöhnlicher USB-Import legt die CA im Benutzervertrauensspeicher ab.
- `sudo fluxo-server check` prüft zusätzlich von der Box aus Caddy mit
  dem öffentlichen CA-Zertifikat für alle Namen, Centrifugo und die aktiven
  Dienste. Am echten PLAYER mit abgezogenem WAN prüfen, dass sein System
  `.local` auflöst und HTTPS nach dem CA-Import öffnet. Bei Geräten ohne
  mDNS bleibt der Kurzname über den lokalen DHCP-DNS verfügbar.

### USB-Stick per Terminal prüfen oder vorbereiten

Für die Vorbereitung am Terminal zuerst Gerätename, Größe und vorhandene
Partitionen prüfen. Den USB-Stick vor dem Formatieren aushängen.

```sh
lsblk -o NAME,PATH,SIZE,FSTYPE,TRAN,MOUNTPOINTS
sudo fluxo-server format-usb /dev/sda
```

`/dev/sda` ist ein Beispiel für den gesamten Stick. Die Eingabe
`FORMAT /dev/sda` bestätigt das Löschen aller Partitionen und Daten darauf.
Der Befehl erzeugt eine FAT32-Partition mit dem Namen `fluxo`.
`export-cert` schreibt die öffentliche CA-Datei auf einen vorbereiteten
Stick, wenn du am Terminal gezielt ohne weitere Formatierung exportieren
möchtest. Für den Export genügt eine ausgehängte FAT32-Partition ohne besondere Bezeichnung. Nur einen reinen USB-Massenspeicher anschließen. Bei einer gleichnamigen Datei mit anderem Inhalt bricht der Export ab. Die Signatur der Software und die Prüfung der Standort-CA am PLAYER bleiben erforderlich.

### Deliver content on the SERVER

For an appliance connected to the CMS, open **Signage → Devices** and
select the SERVER. Open each PLAYER and set **Page to play**. Back on the
SERVER, choose **Publish to PLAYERS**. This publishes all assigned pages
for that SERVER. The SERVER fetches and checks the content before switching,
and the PLAYER checks for the active version every minute.

Use **Versions** to build without publishing, preview a version
on an isolated browser origin configured for the CMS, or roll back.
[Connect the SERVER to the CMS](CMS-AGENT.md)

### Publish content manually on a standalone SERVER

In **Signage → Devices → SERVER**, select the CMS page and navigation scope
for each PLAYER. Run **Build** under **Versions** and use
**Open** to preview the version with the intended PLAYER key. A Phase 7 version can reference files in earlier
versions. If it does, use **Consolidate** before taking it to a site that
uses manual publishing.

Copy the complete version folder from
`var/signage/hub/servers/<server>/v<number>/` to the SERVER via the
maintenance SSH alias. Include the manifest. Then publish it on the SERVER.

```sh
sudo fluxo-server publish --cms-export /path/to/cms-version dekarium-v7
```

The SERVER checks the manifest, sizes, hashes, page layers and PLAYER
assignments. It serves the verified files under their versioned paths and
switches to the new version only after validation. The active release stays
available if import fails. The appliance retains previously published
releases. Re-publishing the same unchanged input with its previous release
name restores that content. Keep the approved source folder to repeat the
operation.

Each PLAYER opens its own kiosk URL, for example
`https://fluxo-1001.local/player/?key=CMS_PLAYER_KEY`. The Android app and browser accept the same URL once each trusts the site
certificate. The Android release app uses system trust or a CA included in
the [site build](../player/README.md#build-a-release-for-a-site-with-a-private-ca)
for the exact hostname. Importing the root certificate in Android security
settings may only add it to user trust.
For the first test, verify browser playback first, then use **Check HTTPS**
inside the Android app before switching to kiosk mode. The four-digit device ID identifies
the Android device. The CMS key selects its content.

For a plain static package, supply a folder containing `index.html`,
`wall/index.html` or `touch/index.html` with its local assets:

```sh
sudo fluxo-server publish /path/to/static-content 2026-12-11.1
```

After a successful manual publication, the SERVER keeps the new active
version and the previous active version for rollback. Keep the approved
original exports outside the SERVER for any older rollback.

## Update an installed SERVER

Use the maintenance SSH update command for an installed SERVER. The
first-install flow flashes or prepares a new appliance, while the
[maintenance update](FERNWARTUNG.md#software-updates-over-the-maintenance-tunnel)
preserves its role, data and network configuration. Update the PLAYER
through [its signed APK workflow](FERNWARTUNG.md#update-fluxo-player)
before pairing it with a real project for the first acceptance test.

## First site acceptance test

Use one approved test version, one SERVER and one PLAYER before adding
more devices. Check the prepared kiosk URL and the assigned page on the
Android app. Verify navigation, display settings and contact under `/config/`.

For unattended handover, disconnect WAN and remove power from both devices.
Test starting the SERVER first and the PLAYER first. Verify the previously
activated content starts without an operator, including a fresh HTTPS page
load and navigation from the PLAYER LAN. The SERVER needs its RTC
backup battery to retain the correct time while powered off. Check the clock
before reconnecting WAN. [FriendlyELEC R3S-LTS hardware specifications](https://www.friendlyelec.com/index.php?path=69&product_id=311&route=product%2Fproduct)

Use `sudo fluxo-server check --lan-only --expect-closed-wan` at the local
console to check the services without testing the maintenance tunnel. Follow
the [PLAYER handover procedure](../player/README.md#abnahme-für-den-betrieb-nach-stromausfall)
to verify the assigned screen and that playback recovers after a LAN interruption.
Reconnect WAN afterward to test approved maintenance HTTPS and SSH separately.
Use the previous approved content to test rollback after a second publish.

For CMS-managed sites, test **Deliver**, **Activate** and **Roll back** on
the SERVER using the [CMS delivery guide](CMS-AGENT.md). The optional DEV
relay provides browser commands in its separate environment. Follow the
[operating guide](BETRIEB.md) and [remote maintenance guide](FERNWARTUNG.md)
for the network acceptance checks.
