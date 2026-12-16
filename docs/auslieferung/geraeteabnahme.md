# Einzelgeräteabnahme · ausfüllbare Vorlage

**Ergebnis: OFFEN** · Gerät noch nicht mit dieser Vorlage abgenommen.

| Feld | Eintrag |
|---|---|
| Prüfer / Datum | offen |
| SERVER oder PLAYER / Device-ID | offen |
| Boardmodell / Revision / RAM / eMMC | offen |
| Netzteilmodell / Ausgangsdaten / Polung | offen |
| Zusatzmodule / Antennen / Batterie | laut Nutzer nicht eingebaut oder mitgeliefert; am Einzelgerät bestätigen; PLAYER-onboard-NFC gesondert beachten |
| Gehäuse-STEP / Dateihash / Material / Kühlkörper | offen |
| Abstandshalter / Wandorientierung / freie Lüftung | offen |
| OS / Kernel / Browser / fluxo-Release / signierter Pakethash | offen |
| Tatsächlicher Monitor / Auflösung / Hz / Orientierung | offen |
| Standort-SERVER / CA-SHA-256 / gültig bis UTC | offen |
| SSH-Fingerabdruck / VPN-Peer | offen |
| Tresorreferenz / geschützte Sicherungsreferenz | offen; keine Passwörter oder privaten Schlüssel eintragen |
| Digitalmanual / Typenetikett / Verpackungstext-Version | offen |

Für jede Zeile PASS / FAIL / BLOCKED und tatsächlichen Nachweis ergänzen:

- Mechanik: Board ohne Druck auf Taster, Anschlüsse/Stecker erreichbar, Deckel sicher, Lüftung frei.
- Frischer Einrichtungsrechner: Voraussetzungen, Signaturen, Modellprüfung und Einrichtung bestanden.
- Werkzugang geschlossen; Wartung funktioniert über VPN mit dem vorgesehenen individuellen Konto.
- Kaltstart sowie Neustart nach Stromausfall: Wiedergabe ohne Bestätigung, PIN-Eingabe oder Mausaktion.
- Reale Zielseite und Medien: korrekte Auflösung/Hz/Rotation, Netzwerkunterbrechung und HDMI-Neuverbindung.
- CERT-Export im SERVER-Setup und per Taste ab 0.1.67 mit einem FAT32-Teststick prüfen. Nur die öffentliche CA darf hinzukommen. Gleiche Datei erneut prüfen, abweichende Datei erhalten, mehrere Datenträger ablehnen, LED und erneute USB-Sperre prüfen.
- CERT-Import am PLAYER: richtige CA, falsche CA abgelehnt, erneuter Import, Browserneustart, echte HTTPS-Wiedergabe.
- Systemzeit nach stromlosem Start plausibel; TLS-Recovery und CA-Ablaufprüfung ohne Prüfungsumgehung.
- PIN-Schutz, Speichern/Neuladen der Konfiguration ohne erneutes Formularabsenden.
- Dauerbetrieb im geschlossenen Zielgehäuse und vorgesehener Wandmontage: Messdauer, Raum-/Chip-/Oberflächentemperatur,
  Drosselung, Wiedergabeaussetzer und Protokolle erfassen; mit freigegebenen Grenzen vergleichen.
- Wiederherstellung: nur am vorgesehenen Testgerät; Identität, Datenstand, CA/VPN, Wiedergabe und Wartung danach prüfen.
- Speicherbelegung/Protokollbegrenzung, Updatepfad, Rückfallverfahren und Lizenzunterlagen geprüft.
- Typenetikett und Sicherheitssiegel sitzen korrekt; QR führt mit dieser ID zum richtigen Manual.
- Schriftliche Pflichtinformationen und die freigegebene Gerätekombination stimmen mit der Produktakte überein.

**Freigabe:** erst nach Auflösung aller FAIL/BLOCKED und dokumentierter Bewertung der Produktanforderungen.
