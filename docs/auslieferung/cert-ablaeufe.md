# CERT · Standortvertrauen und Lebensdauer

Ab SERVER 0.1.67, Ubuntu-PLAYER 0.1.13 mit aktualisiertem Importdienst und Android 0.1.75 dient der USB-Stick ausschließlich dem Transport. Vorher den Softwarestand prüfen. Ältere SERVER können den Stick löschen.

## Entscheidung zur Laufzeit

Die vorhandene Konfiguration verwendet Caddy `tls internal`, ohne eigene Laufzeitverlängerung.
Laut [Caddy-Dokumentation](https://caddyserver.com/docs/caddyfile/directives/tls) ist die Stamm-CA
standardmäßig 3600 Tage gültig, die Zwischen-CA sieben Tage und das HTTPS-Serverzertifikat zwölf Stunden.
Caddy erneuert die kurzlebigen Zertifikate automatisch. Ein Player vertraut dem freigegebenen
CA-Zertifikat; er muss deshalb nicht jedes neue Serverzertifikat importieren. Für den lokalen Aussteller
ist keine öffentliche ACME-CA erforderlich.

Eine selbst verwaltete CA lässt sich grundsätzlich länger ausstellen. **100 Jahre werden hier nicht
eingestellt:** Dadurch bleibt ein möglicherweise entwendeter CA-Schlüssel sehr lange einsetzbar;
Schlüsselwechsel, Ersatzgeräte und künftige Kryptografie-/Plattformwechsel bleiben trotzdem nötig.
Ein langes Datum behebt auch keine falsche Systemuhr. Ein über Jahre praktisch nie geübter Austauschweg
ist kein Ersatz für einen beherrschten Wartungsprozess.

Die kurzen Laufzeitregeln öffentlicher Browser-CAs dürfen nicht pauschal auf private Vertrauensanker
übertragen werden. Beispielsweise nimmt [Apple benutzer-/administratorinstallierte Root-CAs von seiner
hier beschriebenen Laufzeitbeschränkung aus](https://support.apple.com/en-us/102028).
Das ist keine Zusicherung, dass jede Android-Version beliebige 100-Jahre-Ketten akzeptiert.

Die tatsächlichen Zertifikatsdaten sind maßgeblich. `sudo fluxo-server cert-status` liefert JSON mit
Status, Ablaufdatum in UTC, verbleibenden Tagen und SHA-256-Fingerabdruck:

| Exitcode | Status | Handlung |
|---|---|---|
| 0 | `ok` | mehr als ein Jahr Restlaufzeit |
| 1 | `renewal_due` | höchstens ein Jahr Restlaufzeit; Standortwechsel planen |
| 2 | `expired`, `not_yet_valid`, `unavailable` | Uhrzeit und CA prüfen, HTTPS nicht umgehen |

`fluxo-server check` und `handover` berücksichtigen dieselbe Prüfung. Der Ein-Jahr-Hinweis ist im
Gesamtcheck eine Warnung und blockiert keine Wartungsupdates; ungültige oder fehlende CAs schlagen fehl.
Damit ist eine prüfbare
Wartungsschnittstelle vorhanden; eine zentrale CMS-Benachrichtigung ist damit noch nicht eingerichtet.
Den Befehl über den bestehenden VPN-Wartungsweg überwachen, bevor unbeaufsichtigte Langzeitstandorte
freigegeben werden. Ein geplanter CA-Austausch beginnt spätestens beim Ein-Jahr-Hinweis.

## 1 · Server erstmals einrichten

1. Standortgerät und seine tatsächliche Uhrzeit bestätigen. `fluxo-server handover` dokumentieren:
   Server-ID, HTTPS-Name, CA-Fingerabdruck, CA-Ablaufdatum und SSH-Fingerabdruck. Keine privaten Schlüssel
   oder PINs in die Übergabe kopieren.
2. Öffentliches CA-Zertifikat aus dem bestätigten Wartungszugang beziehen und Fingerabdruck abgleichen.
   Eine bloß heruntergeladene Datei oder ein Buttondruck beweist noch nicht die Standortidentität.
3. Im Setup den Export nach der Übergabe wählen. Bei Bedarf USBGuard über das eingebaute LAN mit abgezogenen USB-Geräten einrichten und die Regeln prüfen. Auf Aufforderung genau einen USB-Massenspeicher mit einer FAT32-Partition direkt am SERVER anschließen. Ein bestimmter Name ist nicht erforderlich.
4. Für spätere Exporte **CERT** kurz drücken oder `sudo fluxo-server export-cert` verwenden. Drei kurze LED-Impulse bestätigen den Export von `fluxo-XXXX-ca.crt`, zwei lange melden einen Fehler. Die Datei wird zurückgelesen. Eine abweichende gleichnamige Datei bleibt erhalten.
5. Nach dem Aushängen abziehen. Bei einem Wechsel der CA das unabhängige Standortprofil des PLAYER aktualisieren und den Fingerabdruck abgleichen.

## 2 · PLAYER-Player mit Linux freigeben

1. Im PLAYER-Assistenten **5** wählen. SERVER-Hostname und CA-Fingerabdruck über den bereits bestätigten
   Wartungsweg verifizieren. Erst dann das Standortprofil im Player festlegen.
2. USB-Stick vom SERVER am PLAYER einstecken; dort **CERT kurz drücken und loslassen**.
   Der Linux-Import erwartet genau einen noch nicht gemounteten FAT32-Stick mit einer Partition.
   Er liest schreibgeschützt nur den im Profil erwarteten Dateinamen und formatiert nichts.
3. Import prüft Größe, einzelne Zertifikatsdatei, SHA-256-Freigabe, CA-Eignung sowie eine echte
   HTTPS-Verbindung zum erwarteten SERVER. Fremde CAs und falsche Standorte werden nicht übernommen.
4. Das Vertrauen landet im NSS-Profil des Kiosk-Benutzers `signage`, nicht pauschal bei allen Benutzern.
   Chromium nach erfolgreichem Import neu starten und reale Wiedergabe prüfen. Eine bloße Erfolgsmeldung
   ohne abschließenden Browseraufruf ist keine End-to-End-Abnahme.
5. Alternativ über die per SSH weitergeleitete Player Config mit Geräte-PIN anmelden, **Server certificate** öffnen und über **Verify and import** das vorab bestätigte Zertifikat importieren. Den einmaligen
   lokalen Link nicht weitergeben; er ersetzt die Player-PIN nicht.

## 3 · Android-Player freigeben

Der automatische Import ist **kein allgemeines Feature jedes Android-Geräts**. Er benötigt den dafür
gebauten Import-Release, ein bestätigtes Standortprofil und die App als Device Owner.
Die App prüft CA-Hash, Gültigkeit, Eigen-Signatur und Ziel-HTTPS, bevor sie die CA über Androids
Geräteverwaltung installiert. Bei anschließend gescheiterter Wiedergabeprüfung entfernt sie ein gerade
neu installiertes Zertifikat wieder. Der CERT-Taster benötigt zusätzlich das passende freigegebene
PLAYER-ADC-Profil und Zugriff auf die Hardware; keine Unterstützung für beliebige Box-Taster versprechen.
Der konkrete Android-Release samt Hardware-/Berechtigungsweg ist vor Versand separat abzunehmen.

## 4 · Normalbetrieb / falsche Uhr

- Für die automatische Erneuerung der HTTPS-Zertifikate ist kein USB-Stick nötig.
- Caddys persistente CA-Daten nicht bei Updates oder beim Aufräumen löschen.
- Der vorhandene TLS-Recovery-Timer läuft kurz nach dem Boot und bei Uhrzeitsprüngen.
  Bei abgelaufenem HTTPS-Blattzertifikat kann er Caddy neu starten. Eine abgelaufene Stamm-CA ersetzt er nicht.
- Bei Fehlern erst UTC-Zeit/NTP, DNS-Name, Erreichbarkeit und `cert-status` prüfen, anschließend
  `journalctl -b -u fluxo-web -u fluxo-tls-clock`. Keine SSL-Fehler unterdrücken und keine Uhr zurückdrehen.

## 5 · Servertausch / CA-Ablauf / Schlüsselverlust

Geplanter Tausch: alte Identität und neues Gerät separat bestätigen. Neue CA mit Fingerabdruck und
Ablaufdatum erfassen, Player-Standortprofil kontrolliert auf die neue CA freigeben, öffentliches Zertifikat
importieren, Chromium neu starten und Wiedergabe über den endgültigen HTTPS-Namen prüfen.
Erst nach erfolgreicher Umstellung alte Vertrauensanker aus den tatsächlich verwendeten Profilen entfernen.
Eine automatische überlappende CA-Rotation ist derzeit nicht implementiert; das Wartungsfenster muss
den Wechsel der Server- und Player-Seite abdecken. Alte USB-Sticks ersetzen bzw. veraltete CA-Dateien entfernen.

Bei gestohlenem CA-Schlüssel gilt die alte CA als kompromittiert: nicht auf das Ablaufdatum warten.
Neue Schlüssel/CA erzeugen, betroffene Vertrauensanker ersetzen und alte Berechtigungen entziehen.
Ein Entfernen der Datei vom Server widerruft bereits importiertes Vertrauen auf den Playern nicht.
Ein unverändertes Hardware-Ersatzgerät darf dieselbe Standort-CA nur aus einer geschützten, geprüften
Sicherung erhalten, wenn kein Kompromittierungsverdacht besteht. Schlüssel nicht auf USB-CERT-Sticks speichern.
