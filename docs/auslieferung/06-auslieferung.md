# 6 · Produktakte und Auslieferung

## Festhalten, bevor die Serie beginnt

| Merkmal | fluxo SERVER | fluxo PLAYER |
|---|---|---|
| Hardware | NanoPi R3S-LTS; tatsächliche Revision erfassen | R1 V3; tatsächliche Revision/RAM/eMMC erfassen |
| Gehäuse | freigegebene gemeinsame STEP-Baugruppe und einzelne STL-Dateien | entsprechende R1-Baugruppe; nicht NanoPi-Zubehör übernehmen |
| Kennzeichnung | Device-ID, Typ, Hersteller, elektrische Daten und zutreffende Kennzeichen | eigene Device-ID; kein Vertauschen mit Standort-/Server-ID |
| Aufkleber | bestelltes Deckelemblem, Sicherheitssiegel, selbstgedrucktes mintfarbenes Typenetikett | dieselbe Markenfamilie; eigene Positionen und Portgrafik |
| Software | Debian 13 Core, signierter fluxo-Stand | OS-Entscheidung noch offen; aktuelle Linux-Routine ist Ubuntu, alternativ Android |
| Stromversorgung | FinalCool, ASIN B0H83CVG34; laut Angebot 5 V DC / 3 A, USB-C, 15 W; Typenschild noch abgleichen | Netzteil aus dem R1-Komplettset; Hersteller nennt 12 V / 3 A und 5,5 × 2,1 mm; konkretes Netzteilmodell/Polung noch abgleichen |
| Kühlung | VooGenzek-Aluminiumkühler aus ASIN B0CSJMSDGS, mit Wärmeleitklebefolie; tatsächlich verwendete Größe noch festhalten | mitgelieferter passiver R1-Kühlkörper; kein zusätzlicher Kühlertyp vorgesehen |
| Zusatzmodule / Antennen / Batterie | laut Nutzer keine eingebaut oder mitgeliefert | laut Nutzer keine eingebaut oder mitgeliefert; Herstellerangabe zum NFC-Chip auf dem Board getrennt prüfen |

Die [Komponentenliste mit Quellen und verbleibenden Datenlücken](komponenten.md) unterscheidet
die bestätigte Auslieferungsbestückung von Angaben auf variantenabhängigen Shopseiten.
WLAN-/Bluetooth-Module und Antennen werden nicht zur Auslieferungsvariante gerechnet.

Eine Kopie der Board-Unterlagen reicht als Nachweis für das eigene fertige Gerät mit Gehäuse,
Netzteil und optionalem Funk nicht automatisch aus. Die konkrete Kombination wird beschrieben und bewertet.
Ein späterer Kühler-, Netzteil-, Funk- oder Gehäusewechsel muss auf seine Auswirkungen geprüft werden.

## Produktakte: vorbereitete Ablagestruktur

Je freigegebenem Typ/Revision eine eindeutige Akte mit folgenden Inhalten führen:

1. **Produktbeschreibung/Stückliste:** Boardrevision, Netzteilmodell, Kabel, Kühlkörper, Wärmeleitpad,
   Schrauben, Füße/Abstandshalter, Druckmaterial, Gehäuse-Dateistand und Etikettenversion.
2. **Mechanik/thermische Bewertung:** Montageabstände, freie Lüftung, Befestigung, erreichbare
   Oberflächentemperatur, thermische Stabilität mit realen 4K-Inhalten im geschlossenen Wandgehäuse.
   Temperatur-, Feuchte- und Montagegrenzen erst aus einem belastbaren Nachweis übernehmen;
   ein CAD-Abstandscheck ist keine thermische Freigabe und ein kurzes Video kein Dauerlastnachweis.
3. **Anwendbare Anforderungen:** EMV, RoHS und Produktsicherheit am tatsächlichen Endprodukt prüfen.
   Bei Funk zusätzlich die RED-Anwendbarkeit/Moduleinbindung prüfen. Netzspannungsnetzteil gesondert
   berücksichtigen; die Kleinspannungsbox nicht pauschal als unter die Niederspannungsrichtlinie fallend bezeichnen.
   Prüfverfahren und anzuwendende Normen durch die sachkundige Bewertung festlegen.
4. **Nachweise:** Lieferantenerklärungen, Materialnachweise, Prüfberichte, Risikobeurteilung,
   Abweichungen und deren Behebung nachvollziehbar ablegen. Keine Prüfwerte oder Siegel erfinden.
5. **Konformitätserklärung:** erst nach Bewertung der Anforderungen und Nachweise ausstellen und
   unterschreiben; vorher keine Freigabe-/CE-Zusage aus diesem Arbeitsdokument ableiten.
6. **Hersteller-/Entsorgungsdaten:** verantwortliche juristische Person und Kontakt, zutreffende
   ElektroG-Registrierung für Marke/Geräteart, Rücknahmeweg und korrekte Kennzeichnung belegen.
   B2B-Einstufung folgt nicht allein daraus, dass wir an Gewerbekunden verkaufen.
7. **Softwareakte:** OS-/Kernel-/Browser-/App-Versionen, signierte Pakete und Prüfsummen,
   Drittanbieterlizenzen und gegebenenfalls Quellcode-/Angebotspflichten, Updateverfahren, Sicherheitskontakt
   und zugesagten Unterstützungszeitraum festhalten. Keine noch nicht zugesagten Supportjahre nennen.
8. **Geräteakte:** ausgefülltes [Abnahmeprotokoll](geraeteabnahme.md), Übergabe ohne Geheimnisse,
   CA-Fingerabdruck/Ablaufdatum und Verweis auf verschlüsselte Sicherung und Passworttresor.

Die [EU-Hinweise zur CE-Kennzeichnung](https://europa.eu/youreurope/business/product-rules-compliance/general-product-compliance/ce-marking/indexamp_en.htm)
und die [EMV-Richtlinie, insbesondere Artikel 7 und 18](https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX%3A02014L0030-20260530)
beschreiben Herstellerpflichten, technische Dokumentation, Konformität und Begleitinformationen.
Die technische Akte und Erklärung sind entsprechend der anwendbaren Vorschriften aufzubewahren;
die EMV-Richtlinie nennt zehn Jahre nach Inverkehrbringen.
Die [stiftung ear](https://www.stiftung-ear.de/anleitungen/weee-registrierung-beantragen/)
erläutert die Registrierung nach Marke/Geräteart vor dem Inverkehrbringen.

## Möglichst wenig Papier, vollständige digitale Anleitung

Vorgabe: keine gedruckte Vollanleitung und keine Anleitung als PDF erzeugen. Die bestehenden QR-Ziele
`/manuals/server/?device-id=XXXX` und `/manuals/player/?device-id=XXXX` bleiben der Einstieg für
Anschlussgrafiken, Inbetriebnahme, Statusanzeigen, Konfiguration, CERT, Wartung und ausführliche Entsorgung.
Ergänzende Komponenten-/Prüfunterlagen gehören in die interne Akte, nicht als Stückliste auf den Beipackzettel.

In der Sendung bleibt nur ein lesbarer kurzer Sicherheits-/Entsorgungsblock mit Produkt-/Herstellerbezug
und QR/Klartextadresse. Die vorhandenen Schilder und Aufkleber sind fertig und bleiben unverändert.
Die nötige schriftliche Information wird als separater kleiner Einleger vorbereitet. Ob diese Ausführung alle nötigen Sicherheitsinformationen
abdeckt, ist am konkreten Endprodukt zu bestätigen; ein großes Faltblatt wird nicht vorausgesetzt.
Die [Minimaltext-Arbeitsfassung](versand-minimaltext.md) ist für diesen Zweck vorbereitet.

Nach dem [Blue Guide 2022, Abschnitt 3.1/Fußnote 114](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3A52022XC0629%2804%29)
kann die vollständige Anleitung grundsätzlich auf einer Website stehen, sofern keine speziellere Vorgabe
entgegensteht. Sicherheitsinformationen sind davon zu unterscheiden und nach dieser Leitlinie auf Papier
bereitzustellen. Ein QR-Code ersetzt sie nicht. Die volle Anleitung muss für einen angemessenen Zeitraum
erreichbar bleiben; Verbraucher sollen auf Anfrage eine kostenlose Papierfassung erhalten können.
Die Formatvorgabe des Nutzers betrifft die laufende Erstellung; solche Einzelfallpflichten bleiben zu beachten.

Das Digitalisierungsverfahren [2025/0133(COD)](https://oeil.europarl.europa.eu/oeil/en/document-summary?id=1925018)
hat am 24.11.2026 einen Parlamentsbeschluss erreicht. Daraus allein wird hier keine bereits anwendbare
Ausnahme von Sicherheits- oder Versandpflichten abgeleitet. Vor der Serienfreigabe den dann geltenden
Rechtsstand nochmals kontrollieren.

Die Device-ID wählt auf der bestehenden statischen Website noch nicht automatisch Boardrevision,
Hardwarebestückung oder Anleitungsversion. Bei Variantenwechsel die Zuordnung und dauerhafte
Erreichbarkeit alter Anleitungen vor der Auslieferung klären. Keine neue Anschlussbelegung ungeprüft
für bereits ausgelieferte Geräte veröffentlichen.

## Entwurf für Versand-/Verpackungsinformationen

Die Bedienungsanleitungen bleiben digital. Bei gewerblichen Elektroaltgeräten verlangt
[§ 19a ElektroG](https://www.gesetze-im-internet.de/elektrog_2015/__19a.html) zusätzlich schriftliche
Informationen in der Warensendung. Dafür kommt ein lesbarer Verpackungsaufdruck oder zusätzliches
Etikett infrage; QR-Code allein erfüllt diese ausdrücklich schriftliche Information nicht.
Die finale Ausführung muss genügend Platz bieten und darf nicht in der Öffnungs-/Schnittzone liegen.

**Textentwurf – noch mit dem festgelegten Rücknahmeweg und Herstellerkontakt zu vervollständigen:**

> Elektroaltgeräte gehören nicht in den unsortierten Hausmüll. Geben Sie dieses Gerät einer getrennten
> Sammlung zu. Die durchgestrichene Mülltonne kennzeichnet diese Pflicht. Für das Löschen
> personenbezogener Daten auf dem Gerät sind Sie selbst verantwortlich.
> Rückgabe und fachgerechte Entsorgung: **[verbindlichen Rücknahmeweg und Kontakt eintragen]**.

Der Text beruht auf [§ 10 Absatz 1 ElektroG](https://www.gesetze-im-internet.de/elektrog_2015/__10.html).
Die hier beschriebene Variante enthält laut Nutzer weder Batterie noch austauschbare Lampe; deshalb
enthält ihr Kurztext keine Batterie-/Lampen-Entnahmeanweisung. Bei Bestückungsänderung erneut prüfen.
Gerätespezifische Sicherheitsinformationen müssen zusätzlich aus der abgeschlossenen Bewertung folgen.
Nicht mit unbestätigten Netzteil-, Temperatur- oder Akkudaten drucken.

## Vor Serienfreigabe tatsächlich fehlend

- Tatsächliche Netzteil-Typenschilder einschließlich R1-Steckerpolung und konkret verwendete Größe des Server-Kühlers.
- Herstellerangabe zum onboard NFC-Chip des R1 mit tatsächlicher Boardrevision abgleichen; keine externe Antenne vorgesehen.
- Verbindliche finale PLAYER-Systemvariante, Hardware-/Software-Release und tatsächliche Montagegrenzen.
- Nachweise für thermischen Dauerbetrieb, Produktsicherheit, EMV und Stoffanforderungen der konkreten Kombination.
- Hersteller-/Registrierungs-/Rücknahmedaten, vollständiger Kennzeichnungsentwurf und unterschriebene Erklärung.
- Vollständiger Erstinstallations-/Wiederherstellungsnachweis und ausgefüllte Einzelgeräteabnahme.

Diese Punkte lassen sich nicht durch die reine Erstellung von Unterlagen als bestanden erklären.
