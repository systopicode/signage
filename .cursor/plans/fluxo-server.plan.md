# fluxo SERVER · Installation, Betrieb und Wiederherstellung

Stand 2026-12-09 · Konzept zur Abstimmung

Der fluxo SERVER ist die Appliance für den Standort. Fluxo CMS verwaltet
Standorte, Geräte und Freigaben. Der Server übernimmt freigegebene Pakete,
stellt sie lokal bereit und betreibt das Relay. Player und Touch-Geräte
arbeiten mit dem letzten aktiven Paket auch ohne CMS und VPN. Das
[Signage-Gesamtkonzept](signage.plan.md) beschreibt Redaktion und Export.

## 1. Softwarepaket

Der Installer, die Betriebsdokumentation und die Dienste für den
NanoPi R3S-LTS liegen im Signage-Repository unter
[`server/`](../../server/README.md). Dort gehört auch das geplante
reproduzierbare Debian-Image mit Wiederanlauf hin. Das Paket
`systopic/signage` ist für den CMS-Teil zuständig. Dort ist
`publish-local.php` zum Ablegen eines bereits fertigen Exports vorhanden.
Die Übergabe eines freigegebenen Pakets an den fluxo SERVER ist separat
zu implementieren.

| Baustein | Aufgabe |
|---|---|
| Debian-Image und Bootloader | Headless-Betrieb, schreibgeschütztes System, signierte Systemupdates und Boot-Rückfall |
| `fluxo-server install` | Geführte Einrichtung von ID, optionalem Label, Netzprofil, WireGuard und HTTPS |
| Caddy und Centrifugo | Lokale HTTPS-Auslieferung, WSS und Geräteberechtigungen |
| WireGuard, Firewall, dnsmasq und mDNS | Verbindung des Servers zum VPN-Hub, Trennung von WAN und LAN, DHCP, DNS und lokale Geräteerkennung im isolierten Player-Netz |
| Paketannahme | Nach der Freigabe Signatur und Manifest prüfen, fehlende Dateien übernehmen, vollständige Version automatisch und atomar aktivieren, Vorversion für den Inhaltsrollback behalten |
| Gerätestatus und Bedienung | Server- und Inhaltsversion, Player, freier Speicher, Systemslots und Update-Status im CMS (§6). Feste Aktionen je Player-App und Berechtigungsprüfung |
| Wiederanlauf | Automatischer Boot-Rückfall, Service-Image und Neueinrichtung aus den vorhandenen CMS-Daten |

Jede Box erzeugt und verwaltet ihre eigene lokale Caddy-CA auf dem
persistenten Datenbereich. Der **Zert-Knopf** exportiert bei Bedarf ihr
öffentliches Stammzertifikat auf den eingesteckten USB-A-Stick, etwa als
`fluxo-5873-ca.crt`. Der private Schlüssel verbleibt auf der Box. Die rote
System-LED blinkt dreimal kurz, sobald die Datei vollständig geschrieben
und der Stick ausgehängt ist. Ein fehlgeschlagener Export erhält kein
Erfolgssignal. Derselbe Stick kann anschließend für alle betroffenen
Player verwendet werden.

Der Zert-Knopf verwendet den per Software belegbaren USER-Taster des
NanoPi R3S-LTS (GPIO0_C2). Das Originalgehäuse bezeichnet den zugehörigen
Taster als „RST“. Das Fluxo-Image weist ihm den Export zu und entfernt
eine eventuell vorhandene Neustartbelegung. Abnahme am Gerät: Druck
löst den Export aus, der NanoPi läuft dabei weiter und die LED bestätigt
das Aushängen. [FriendlyELEC · USER-Taster](https://wiki.friendlyelec.com/wiki/index.php/NanoPi_R3S#Configure_the_function_of_the_user_button)
[FriendlyELEC · Schaltplan, Blatt 20](https://wiki.friendlyelec.com/wiki/images/f/fd/NanoPi_R3S_LTS_2411_SCH.pdf#page=20)
[Caddy · Lokales HTTPS](https://caddyserver.com/docs/automatic-https#local-https)

## 2. Inbetriebnahme

1. Signiertes Grundimage auf das eMMC schreiben. Beim ersten Start prüfen,
   welche physische Buchse WAN und welche LAN ist.
2. Vergebene vierstellige Geräte-ID hinterlegen. Bei Wiederholung des
   Installers bleibt sie erhalten. Label und DNS-Alias sind optional.
3. LAN-Modus festlegen. Am eigenen Switch bietet der Server DHCP, lokales
   DNS und mDNS. Dort lauten die Offline-Adressen beispielsweise
   `https://fluxo-5873.local/` und `https://led-wand-foyer.local/`.
   Im Kundennetz richtet die Standort-IT DHCP und DNS ein.
4. WireGuard-Schlüssel auf dem Gerät erzeugen und den öffentlichen
   Schlüssel für die Kopplung ausgeben. Der Assistent führt über die
   Registrierung des Peers am Hub bis zur Prüfung von Handshake und Ping.
   Im CMS unter **Screens → fluxo SERVER** die ID ihrem VPN-Peer und der
   Installation zuordnen. Danach HTTPS, DHCP oder Kundennetz sowie die
   lokale Wiedergabe prüfen.
5. **Einrichtung abschließen.** Die Box speichert die wirksame
   Konfiguration dauerhaft. Bei der Kopplung erhält sie das Standortprofil
   und die Spielerzuordnungen aus dem CMS. Für den Standardstandort
   reichen die vorgegebene ID, optional ein Name und die VPN-Kopplung.

## 3. System und Daten auf dem eMMC

Das Produktionsimage soll das Speicherlayout von Anfang an mitbringen.
Zwei schreibgeschützte Systemslots A und B und ein gemeinsamer
beschreibbarer Datenbereich sind die Zielarchitektur. Das Produktionsimage
liefert auf beiden Slots einen startfähigen Systemstand aus. Der Hersteller
dokumentiert eMMC-Betrieb für das Board. Das konkrete Bootlayout und der
automatische Slot-Wechsel müssen auf der ausgelieferten Board- und
Bootloader-Version validiert werden. RAUC ist dafür der bevorzugte
Update-Kandidat.
[FriendlyELEC · NanoPi R3S](https://wiki.friendlyelec.com/wiki/index.php/NanoPi_R3S)
[RAUC · Integration](https://rauc.readthedocs.io/en/latest/integration.html)

Die Installation eines Systemupdates wird immer manuell ausgelöst. Sie
schreibt ein signiertes Image in den inaktiven Slot. Der neue Slot wird
nach erfolgreichem Start und lokalen Dienstprüfungen bestätigt. Ist der
gewählte Slot nicht startfähig oder scheitert die Bestätigung nach den
zulässigen Startversuchen, bootet der Bootloader den anderen Slot.
Die lokale Prüfung setzt keinen funktionierenden VPN-Tunnel voraus.
Beide Slots arbeiten mit denselben Standortdaten. Schemaänderungen müssen
mit der Rückfallversion lesbar sein oder eine getestete, reversible
Migration haben. Ein Slotsprung ändert den aktiven Standortstand nicht.
[RAUC · Boot bestätigen](https://rauc.readthedocs.io/en/latest/using.html#marking-a-boot-as-successful-or-failed)

Der Datenbereich enthält Geräte- und Netzkonfiguration, TLS- und
WireGuard-Material, den zuletzt bestätigten Stand der Spielerzuordnung
sowie die freigegebenen Inhalte. Für die spätere Erweiterung im laufenden
Betrieb ist ausschließlich microSD für Medien vorgesehen. USB-A dient
dem Zertifikatsexport. Das System
und die Standortkonfiguration bleiben auf dem eMMC. Ein Speicherwechsel
wird erst nach Prüfung des vollständigen aktiven Pakets wirksam. Fehlt
ein Medium, meldet der Server den Zustand, statt am falschen Pfad weiter
zu schreiben. Neuinstallation und Wiederanlauf des Systems verwenden
den internen eMMC.

## 4. Standortdaten und Inhaltsfreigabe

Das CMS hält als Teil der Geräteverwaltung das wirksame Standortprofil
mit Label, Alias, LAN-Modus, abweichenden IP-Einstellungen sowie
Spielerzuordnungen und Sperren. Die Box übernimmt den bestätigten Stand
lokal, damit sie nach einem Neustart auch ohne VPN weiterläuft. Der
Betriebsablauf verwendet diese beiden vorhandenen Datenstände. Eine
zusätzliche Konfigurationssicherung oder ein manueller Sicherungsschritt
ist dafür nicht vorgesehen.

Die Box validiert Konfigurationsänderungen als zusammengehörigen Stand,
speichert sie dauerhaft und schaltet sie atomar wirksam. Für eine
Dateispeicherung werden Dateien und Verzeichnis synchronisiert. Die
tatsächliche Haltbarkeit bei Stromverlust muss auf dem Board geprüft werden.
[Linux · fsync](https://man7.org/linux/man-pages/man2/fsync.2.html)

Die Freigabe im CMS ist zugleich der Auslöser für die Liveschaltung.
Sobald das Paket vollständig vorliegt und die Signatur- und
Manifestprüfung bestanden hat, aktiviert der Server es automatisch.
Bei unterbrochener Übertragung oder fehlgeschlagener Prüfung läuft die
vorherige Version weiter. Der Server meldet die tatsächlich aktive
Version an das CMS zurück.

## 5. Wiederherstellung und Abnahme

- **Strom weg, eMMC intakt.** Der Server bootet mit der letzten vollständigen
  Standortkonfiguration und liefert das aktive, geprüfte Medienpaket.
  Ein zuvor bestätigter neuer Player bleibt erhalten.
- **Aktive Systempartition defekt oder Systemupdate fehlerhaft.** Beim
  Neustart bootet der andere Slot automatisch, sofern er und der gemeinsame
  Datenbereich intakt sind. Die Box verwendet ihre gespeicherte
  Konfiguration und die lokalen Inhalte.
- **Datenbereich verloren, eMMC weiter verwendbar.** Das Gerät per
  Service-Image neu einrichten und erneut mit dem CMS koppeln.
  Standortprofil, aktuelle Spielerzuordnungen und die freigegebene
  Inhaltsversion von dort übernehmen.
- **eMMC oder Gerät defekt.** Die Ersatzbox wird vorab mit eigener
  Geräte-ID, ihren VPN-Schlüsseln und dem Standortprofil im Schrank
  bereitgelegt. Vor Ort die alte Box vom Netz nehmen, die Ersatzbox
  anschließen und den bestehenden Standort im CMS auf sie umstellen.
  Der alte VPN-Peer wird deaktiviert. Die Alias-URL kann für die
  Player bestehen bleiben. Als Nächstes USB-Stick an der Ersatzbox
  einstecken, Zert-Knopf drücken und nach der LED-Bestätigung das
  exportierte Stammzertifikat auf den Playern als vertrauenswürdig
  installieren. Nutzen die Player die Geräte-ID als Startadresse,
  wird diese beim Tausch ebenfalls auf die Ersatzbox umgestellt.
  Für die Wiederaufnahme der Ausspielung muss das aktive Inhaltspaket
  übertragen oder vorab auf die Ersatzbox geladen sein.

Vor der Freigabe auf Hardware prüfen: harter Stromverlust während einer
Konfigurationsänderung, Neustart nach Aufnahme eines neuen Players,
Wiedergabe ohne VPN, Versionswechsel mit unterbrochener Übertragung,
fehlgeschlagenes Systemupdate, volles oder fehlendes Datenmedium und
Wiederherstellung auf einer Ersatzbox. Dazu gehören die DNS-Auflösung und
das Zertifikatsvertrauen der eingesetzten Player.

Offen für die Umsetzung sind das bestätigte Image- und Bootlayout samt
Speicherbudget, der Hardwaretest für Taster und LED, die Paketprüfung
und die Schnittstellen für Provisionierung, Status und feste
Player-Befehle.

## 6. Serverstatus im CMS

Unter **Screens → fluxo SERVER** zeigt die Geräteliste die laufende
Serverversion, verfügbare Updates und auffällige Zustände. Die
Gerätedetails zeigen die zugehörigen Prüfwerte und Zeitpunkte.

| Anzeige | Inhalt |
|---|---|
| Serverversion | Tatsächlich laufende Version der Fluxo-Server-Software. Die aktive Inhaltsversion wird separat angezeigt. |
| Systemupdate | „Aktuell“, „Update verfügbar“ mit Zielversion oder „Update-Status unbekannt“. Vergleich mit den freigegebenen, für das Gerät passenden Systemversionen. Die Anzeige löst keine Installation aus. |
| Systempartitionen A und B | Aktiver Slot und soweit bekannt Version und Bootstatus je Slot. Einen fehlgeschlagenen Start oder eine nicht vorliegende Prüfung als solchen Zustand anzeigen. |
| Automatischer Rückfall | Sichtbare Meldung wie „Start von B fehlgeschlagen. Server läuft auf A.“ Der letzte gemeldete Rückfall bleibt mit Zeitpunkt in der Historie sichtbar. |
| Speicher | Freier Platz im Datenbereich. Erkannte Ein-/Ausgabe- oder Dateisystemfehler separat melden. Ein fehlgeschlagener Start allein sagt noch nichts über die physische Ursache aus. |
| Erreichbarkeit | „Erreichbar“ oder „Keine aktuelle Rückmeldung“ mit Zeitpunkt des letzten erfolgreichen Kontakts. Zuletzt bekannte Werte als solche kennzeichnen. |

Das CMS ruft den Status authentifiziert über die VPN-Verbindung ab.
Beim vorgeschlagenen RAUC-Setup stammen aktiver Slot und Bootstatus aus
der Update-Integration. Der Server meldet einen erkannten Rückfall auch
nach Neustart und erneuter Verbindung. Wenn keine aktuelle Rückmeldung
vorliegt, bleibt die Ursache offen. Die Statusansicht ist von der
Berechtigung zum manuellen Start eines Systemupdates getrennt.
[RAUC · Systemstatus](https://rauc.readthedocs.io/en/latest/using.html#accessing-the-system-status)

In der Abnahme prüfen, dass ein kompatibles Update sichtbar wird,
ohne automatisch zu starten, und dass nach einem provozierten
Fehlstart der laufende Ersatzslot und der Rückfall im CMS erscheinen.
Ein getrennter VPN-Tunnel muss als ausbleibende Rückmeldung sichtbar
werden.

## 7. Was vor der ersten Auslieferung nachzuweisen ist

1. **Installation und Kopplung am echten NanoPi.** Das reproduzierbare
   Image startet auf beiden Slots. Der Installer ordnet WAN und LAN
   richtig zu, richtet den vorgesehenen LAN-Modus ein und koppelt die
   Box über ihren registrierten WireGuard-Peer mit genau einer
   Installation im CMS. Wir prüfen auch einen erneuten Installer-Aufruf
   und die Sperre eines ausgemusterten Peers.
2. **Vom freigegebenen Export zur laufenden Ausspielung.** Das CMS
   übergibt ein bereits erzeugtes, freigegebenes und signiertes Paket
   an die richtige Box. Die Signatur muss die Inhaltsversion und ihre
   Zielinstallation binden. Die Box übernimmt eine Version erst nach
   vollständiger Prüfung und meldet zurück, was tatsächlich läuft.
   Die Abnahme verwendet mindestens ein echtes HTML-Paket mit Video
   und einen tatsächlich eingesetzten Player. Zusätzlich prüfen wir
   ein manipuliertes Paket, ein Paket für einen anderen Standort,
   einen Verbindungsabbruch und zu wenig freien Speicher. Die letzte
   vollständige Ausspielung bleibt dabei aktiv. Der freie Platz wird
   vor der Übernahme gegen aktive Version, Vorversion und fehlende
   Dateien geprüft.
3. **Wartung und Wiederanlauf.** Ein manuell gestartetes Systemupdate
   läuft einmal erfolgreich und einmal mit erzwungenem Fehlstart durch.
   Der Rückfall muss automatisch erfolgen und im CMS sichtbar werden.
   Die Box spielt bei getrennter VPN-Verbindung und nach einem
   Stromausfall weiter, sofern die lokalen Daten intakt sind. Eine
   vorkonfigurierte Ersatzbox übernimmt Standortprofil und Inhalte
   und wird von den vorhandenen Playern über die Standortadresse
   erreicht. Den dafür benötigten HTTPS-Vertrauensweg prüfen wir am
   tatsächlich eingesetzten Player.

Die Zuständigkeiten für die finale Inhaltsfreigabe und die Signatur
werden im CMS-Workflow geregelt. Der Aufgabenbereich des NanoPi beginnt
mit der Prüfung und Übernahme des freigegebenen Pakets. Für seine
Abnahme dient ein bereits fertiger Export als Eingang. Das CMS-Paket
bleibt für Export und Freigabe zuständig.
