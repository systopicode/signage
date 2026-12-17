# fluxo und Touch ID am Mac

Einmal im Projekt `bash macos/install.sh` ausführen. Erforderlich sind die
Apple-Entwicklerwerkzeuge, die Secure Enclave und eingerichtete Touch ID.
Die Einrichtung betrifft nur dieses Benutzerkonto auf diesem Mac.

- **Signieren** — `Fluxo signieren.command` öffnen und das fertige Paket auswählen.
  SERVER und PLAYER erhalten eine separate .sig, Android eine neue -signed.apk.
  Bei abweichendem Schlüsselordner FLUXO_KEYS setzen. Für die APK werden
  Android Build Tools 36.0.0 und Java benötigt. Für die anderen Pakete OpenSSL 3.
- **Wartung** — Beim signierten SERVER-Update, beim PLAYER-Update und beim Öffnen
  der PLAYER PLAYER Config über SSH wird das Wartungspasswort einmalig abgefragt.
  Der Mac prüft es am Gerät. Anschließend den Touch-ID-Dialog für das angezeigte
  Gerät bestätigen. Der Zugang setzt ein bekanntes SSH-Gerät mit Ed25519,
  IPv4, direktem SSH-Zugriff und passendem Wartungskonto voraus.
- **Manuell** — Bei Bedarf die bisherige Einrichtung mit `FLUXO_MANUAL=1`
  starten, etwa für die erste PLAYER-PIN. Nach einem Abbruch gibt es keinen
  automatischen zweiten Versuch. Web-PIN und CMS-Anmeldung bleiben getrennt.

Die verschlüsselten Einträge liegen in
`~/Library/Application Support/Fluxo/TouchID/`. Die Gerätezuordnung verwendet
Wartungskonto und SSH-Geräteschlüssel. Bei Passwortwechsel die entsprechende
.box im Finder entfernen und den Vorgang wiederholen. Nach Änderungen an den
registrierten Fingerabdrücken kann eine Neueinrichtung erforderlich sein.
Passbolt bleibt für die Wiederherstellung erforderlich. Vorhandene separate
Schlüsselbundeinträge für SERVER und Android werden beim ersten Signieren
gelesen und bleiben unverändert. Die Freigabe gilt für den fluxo-Helfer.
Andere Werkzeuge können die ursprünglichen Einträge weiterhin verwenden.
Nur selbst ausgelöste Touch-ID-Anfragen bestätigen.
