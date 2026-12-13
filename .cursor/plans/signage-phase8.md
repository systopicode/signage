# Signage Phase 8 — Strukturiertes Rendering im Player (Konzept)

Stand 2026-12-11. **Gebaut und auf dem DEV-Server getestet am 2026-12-11**
(§11); Bedienung in [../docs/signage.md](../docs/signage.md). Kurzfassung im
Plan [signage.plan.md](signage.plan.md) §12.4.
Betrifft den Client-Kern (`server.js`, `domLayer.js`, `focus.js`, Lead
Oliver) und `player.js` (auch Lars' Bereich: vor dem Bau abstimmen).

Am 2026-12-11 mit dem User festgelegt: **flache Fragmente** statt des vollen
Layer-Baums je Seite (§2), Ordner wie die Adressen (§3), der Schlüssel des
Players nur beim Einstieg in der Adresse (§7). Die Fassung vom 2026-12-09
(voller Baum je Seite) ist damit ersetzt.

## 1. Ziel

Der Player soll sich verhalten wie eine normale Seite der Website: dieselben
Layer, dieselben Übergänge, dasselbe Projekt-JS mit `onLoad`/`onUpdate`,
History, Fokus, gehaltene Layer (ein laufendes Video bleibt stehen, wenn
nur die Navigation wechselt). Heute ersetzt `player.js` bei jedem Klick den
ganzen Body (`layers/<knoten>.json` = Body-HTML).

**Im Signage-Bereich läuft exakt derselbe Client-Code wie auf der Website.**
Vorgeschaltet wird nur ein Pseudo-Server in JS, der an Stelle von PHP die
Anfrage von `server.js` beantwortet. Entwicklungen am Client müssen so
nicht doppelt für Web und Signage erfolgen.

Auf der Website rechnet der Server den Diff zwischen dem gezeigten und dem
gewünschten Layer-Baum (`keep`/`update`/`new`, system
`panel-diff-rendering.md`, `diff-url-and-references.md`). Auf dem
Signage-Server gibt es kein PHP, und alle Diffs vorzuhalten geht nicht
(n Seiten → n² Paare). Der Pseudo-Server rechnet ihn deshalb im Browser,
aus den zwei Adressen der Diff-URL.

## 2. Flache Fragmente

Jeder Layer wird beim Export **einmal** gespeichert: sein eigenes HTML mit
den Platzhaltern der Kinder, **ohne** die Kinder. Statt der Kinder steht
eine Liste von Verweisen.

```jsonc
// pages/insel_02/main.json
{
  "data": {"method": "openView", "viewName": "main", "panelPath": "root.1.39", "source": "page", …},
  "html": "<main>…<template …></template>…</main>",
  "children": [
    {"method": "openFirstChild", "view": "main", "page": "/wirtschafts-_und_finanzmarktkrise/"},
    {"method": "openNextChild",  "view": "main", "page": "/bankenkrise_…/"},
    …
    {"method": "openNextChild",  "view": "main", "page": null},           // Ende der Kinder: bleibt leer
    {"method": "openSelected",   "view": "lightbox", "page": "selected"}  // hängt an der Zieladresse
  ]
}
```

- `openPage`, `openFirstChild`, `openNextChild`, `openView` stehen beim
  Export fest. Nur `openSelected` hängt an der Zieladresse: Der
  Pseudo-Server füllt den Platz mit der gewählten Unterseite aus dem Pfad
  der Zielseite, oder lässt ihn leer.
- Darum rendert der Export **jeden Layer jeder Seite, unabhängig davon, ob
  sein Öffner im gerade gerenderten Aufruf `true` oder `false` ergibt.** Der
  Platz von `openSelected('lightbox')` ist auch in `/insel_02/` verzeichnet,
  wo er leer bleibt; `lightbox.json` liegt bei der Lightbox-Seite.
- Je Seite dazu `page.json`: Titel, Body-Klassen, Sprache, die Route-Daten
  dieser Seite (`pages.root.1.39…`), Projekt-JS.

**Gemessen (2026-12-11, Dekarium Insel 02):** `/insel_02/`,
`/insel_02/jakob_goldschmidt/` und `/insel_02/max_sentz/` voll gerendert,
eigenes HTML je Layer verglichen: 15 von 16 Layern byte-gleich, verschieden
nur der Platz von `openSelected` (leer, 217, 220), dazu Body-Klassen und
Titel. Flach speichern heißt: die Insel einmal, statt in jeder der 9 Seiten.

**„Flach“ wird geprüft, nicht vorausgesetzt.** Schreibt ein Template einen
Zustand der Unterseite ins eigene HTML (aktives Kapitel, Breadcrumb), gilt
die Annahme für diesen Layer nicht. Der Builder rendert ohnehin jede
Adresse einmal voll; er vergleicht je Layer (Aufrufer, View, geöffnete
Seite) das eigene HTML über alle Renderings und meldet beim Bau „Layer X
hängt an der gewählten Unterseite“. Dann das Template korrigieren (Zustand
ins Projekt-JS) oder Varianten speichern (offen, §10).

**Inkrementell wie die Dateien.** Ein Fragment, das sich nicht geändert
hat, bleibt im Ordner seiner Version (`Builder::write()`, `$generated`).
Heute enthält `layers/<knoten>.json` jeder Lightbox-Seite die ganze Insel:
eine Änderung in der Insel macht alle ihre Seiten neu. Mit Fragmenten ist
nur die eine geänderte Datei neu. Ein Fragment gilt als geändert, wenn sich
eine Adresse darin ändert (ein ersetztes Bild liegt in `/v<n>/…`).

Woher: ein Export-Modus des Pages-Stacks (`site.php`, `Pages\*`), der den
Layer-Baum ausgibt (z. B. Header `X-Signage-Export: layers`); der Builder
holt ihn per HTTP wie heute die Seite und zerlegt ihn. Adressen sind wie
heute auf `/v<k>/…` umgeschrieben (`Rebase`).

## 3. Dateisystem

```
site/
├─ current.json
├─ player/index.html                Einstieg für Geräte, wie heute
├─ index.html                       ┐
├─ insel_02/index.html              │ überall derselbe Loader, eine Kopie je Adresse;
├─ insel_02/jakob_goldschmidt/index.html   ┘ ändert sich zwischen Versionen nicht
└─ v20/
   ├─ structure.json                Adressen → Knoten, Elternkette, Player
   ├─ player/…                      Loader-Skript, System-Client, Pseudo-Server
   ├─ pages/                        Ordner wie die Adressen
   │  ├─ insel_02/
   │  │  ├─ page.json
   │  │  ├─ body.json
   │  │  ├─ main.json
   │  │  └─ jakob_goldschmidt/
   │  │     ├─ page.json
   │  │     ├─ inlinebox.json       der Kasten im Kapitel
   │  │     └─ lightbox.json        die geöffnete Lightbox
   │  └─ bankenkrise_…/main.json    das Kapitel (liegt laut Adresse neben der Insel)
   └─ css/ js/ fonts/ img/ var/     wie heute
```

- Die Fragmente liegen **im Versionsordner**: Unverändertes bleibt in
  `v19`, Aktivieren bleibt ein Wechsel von `current.json`.
- Die `index.html` je Adresse ist eine Kopie des Loaders. Das läuft auf
  jedem statischen Webserver ohne Regel (Caddy des NanoPi, DEV-Server, vom
  USB-Stick). Der Agent legt sie beim Aktivieren für jede Adresse der
  Version an und räumt Adressen ab, die es nicht mehr gibt.

## 4. Adressen

Was der Browser als Adresse hat (wie auf der Website):

| Zweck | Adresse |
|---|---|
| Gerät startet | `/player/?key=<schlüssel>` → zeigt die zugeordnete Seite (§7) |
| Seite direkt laden (Vorschau) | `/insel_02/jakob_goldschmidt/` |
| Adresszeile nach einem Klick | `/insel_02/jakob_goldschmidt/` |

Was `server.js` anfragt (unverändert der Code der Website):

| Zweck | Anfrage |
|---|---|
| Lightbox öffnen | `GET /insel_02/~/insel_02/jakob_goldschmidt/` |
| Lightbox schließen | `GET /insel_02/jakob_goldschmidt/~/insel_02/` |

Die `~`-Adressen erreichen den Webserver nie. Der Pseudo-Server fängt sie
ab und holt Dateien:

| Fall | Was geladen wird |
|---|---|
| Volles Laden von `/insel_02/jakob_goldschmidt/` | `index.html`, `/current.json`, `/v20/structure.json`, Client-Skripte, alle 16 Fragmente des Baums und `page.json`. Alles `new`. Viele kleine Dateien sind im LAN kein Problem (User 2026-12-11). |
| Diff `/insel_02/~/insel_02/jakob_goldschmidt/` | nur `pages/insel_02/jakob_goldschmidt/lightbox.json` und dessen `page.json`; der Rest `keep`. |
| Diff zurück zur Insel | nur `pages/insel_02/page.json`; die Lightbox entfällt. |
| Wechsel zu einer anderen Insel | die Fragmente der neuen Insel; Gemeinsames `keep`. |

## 5. Die Naht in `server.js`

`sys.core.server.call.send()` baut heute fest ein `XMLHttpRequest`
(`new XMLHttpRequest()` … `xhr.onreadystatechange` → `JSON.parse` →
`call.responses` → Schleife über `sys.core.server.command`). Die Naht
trennt **Transport** und **Antwort-Verarbeitung**:

```js
// server.js: einzige Änderung im Kern
sys.core.server.transport = null;   // function (method, href, headers, body) → Promise<{status, text}> | null

// in call.send, statt direkt xhr:
const local = sys.core.server.transport?.(method, xhrRootHref, headers, payload);
if (local) {
    local.then(r => handleResponse(r.status, r.text));    // derselbe Code wie im readystatechange
    return hooks;
}
// sonst wie bisher XMLHttpRequest, dessen DONE-Zweig ruft handleResponse(xhr.status, xhr.responseText)
```

- `handleResponse` ist der heutige Körper von `xhr.readyState === DONE`,
  herausgezogen ohne Verhaltensänderung. Auf der Website ändert sich nichts.
- `diffUrl()`/`markRendered()` bleiben vor dem Transport: Der Pseudo-Server
  bekommt die Diff-URL so, wie PHP sie bekäme.
- Gibt der Transport `null` zurück (Adresse nicht in der Version, PUT,
  POST), geht der Aufruf den normalen Weg, der auf dem Signage-Server ins
  Leere läuft und als Fehler gemeldet wird.

## 6. Der Pseudo-Server

```
transport(GET, "/insel_02/~/insel_02/jakob_goldschmidt/"):
  A = tree(reference)     // Baum der gezeigten Adresse; ohne Referenz (volles Laden): leer
  B = tree(target)        // Baum der Zieladresse
  je Layer in B: gleicher Platz (Aufrufer, View, geöffnete Seite) und gleiche Datei in A → keep, sonst new
  lädt die Fragmente aller new-Layer (keep braucht kein HTML)
  antwortet wie PHP: updateClientData (Route, pages.renderer mit dem Baum und den Typen), requestResult, updateDocument
```

- `tree(url)`: Seite der Adresse aus `structure.json`, von ihrem
  Wurzel-Fragment (`body`) aus den Verweisen folgen; `openSelected` füllt
  sich aus dem Pfad der Zielseite. Braucht keine Session: Beide Bäume
  folgen aus den zwei Adressen.
- **Dieselbe Identität wie in PHP.** „Derselbe Layer“ heißt in
  `PageNavigator::confirm()` seit 2026-12-11: Aufrufer + View + geöffnete
  Seite (system `panel-diff-rendering.md` §6d). Der Pseudo-Server benutzt
  genau das; „gleiche Datei“ (Adresse `/v<k>/pages/…`) ersetzt das
  „nichts angefordert“ des Servers.
- Die genaue Form der Antwort wird **aus einer echten Antwort
  abgeschrieben** (cli-testing.md bzw. der Test in §6d) und als Muster neben
  die Tests gelegt. Nicht raten. Der Seiten-Client liest nur
  `singletons.pages.renderer` (`pagesRenderer.js`); auch `keep`-Layer
  tragen dort ihr HTML: vorher klären, ob der Client es liest (§10).
- Die Sperre für Seiten außerhalb (`players[key].pages`, heute `allowed()`
  in `player.js`) sitzt im Pseudo-Server.
- `player.js` wird dünn: Start (`current.json`, `structure.json`,
  Schlüssel, Startseite), System-Client laden, Transport setzen,
  Centrifugo (Identify, Screen, Status, Reload). Lars' Regeln bleiben:
  warten und neu versuchen, solange Inhalt fehlt (`ContentPending`); ein
  Gerät mit Schlüssel zeigt beim vollen Laden die Seite aus dem CMS
  (`assignedPlayer`).

## 7. Der Schlüssel des Players

Festgelegt mit dem User am 2026-12-11.

- Dauerhaft liegt der Schlüssel in der **Start-Adresse, die am Gerät
  eingetragen ist** (`/player/?key=…`, Kiosk-Browser oder Android-App). Sie
  ändert sich nicht; die Android-App ist nicht betroffen.
- Beim Einstieg legt der Player ihn in `sessionStorage` ab. Danach saubere
  Adressen ohne Schlüssel.
- Neuladen einer Seite ohne Schlüssel in der Adresse: aus dem Speicher. Ein
  Schlüssel in der Adresse hat immer Vorrang.
- An der Adresse einer Seite zählt die Adresse (User 2026-12-13): Ein
  Neuladen von `/insel_02/jakob_goldschmidt/` zeigt diese Seite, wenn der
  Player sie zeigen darf, sonst seine eigene. An der Start-Adresse gilt
  weiter die Seite aus dem CMS (`assignedPlayer`).
- Der Befehl *Reload* aus dem CMS geht auf `/player/?key=…` zurück (der
  Schlüssel ist im Arbeitsspeicher), nicht auf die aktuelle Adresse.
- Anmeldung am Centrifugo wie heute: `signage:hello` mit dem Schlüssel,
  eigener Kanal; der Agent meldet es dem Hub.
- `sessionStorage`, nicht `localStorage`: je Tab getrennt (zwei Player im
  selben Browser beim Testen), und kein veralteter Schlüssel nach einer
  Umwidmung. Leert ein Kiosk-Browser den Speicher, betrifft das nur ein
  Neuladen von Hand auf einer Unterseite.

## 8. Grenzen

- Nur **GET ohne Session und Formular**. Jeder Zustand, den ein Besucher
  erreichen kann (Filter, Query, Tabs mit eigener Adresse), muss als eigene
  Adresse in der Version liegen.
- PUT/POST (Actions, Formulare) bekommen keine Antwort. Was am Screen
  interaktiv sein muss, läuft im Client (Projekt-JS) oder über Centrifugo.
- Lars' USB-/Offline-Weg (`fluxo-server publish --cms-export`,
  `server/fluxo/media.py`) versteht schon Manifest-Format 2 nicht; das neue
  Layout kommt dazu. Mit Lars abstimmen.

## 9. Schritte

0. Erledigt 2026-12-11 (lokal, cms): Identität der Seiten-Layer im Diff
   (`PageNavigator::confirm()`), sonst baut schon die Website die Insel bei
   jeder Lightbox neu.
1. Pages-Stack: Layer-Baum als Export (`X-Signage-Export`). Prüfen per CLI.
2. `server.js`: `handleResponse` herausziehen, `transport`-Hook. Website
   unverändert (Panels und Seiten im Browser durchklicken).
3. Builder: Baum zerlegen, Fragmente und `page.json` schreiben, Prüfung
   „flach“ (§2), `structure.json` mit Format-Kennung.
4. Agent und DEV-Server: Loader-Kopie je Adresse beim Aktivieren.
5. `player.js`: System-Client laden, Pseudo-Server, Schlüssel (§7); das
   heutige Format als Rückfall.
6. Test auf dem DEV-Server: Lightbox öffnen/wechseln/schließen mit
   laufendem Video, Fokus, History (zurück), Projekt-JS `onUpdate`.

## 10. Offene Fragen

- Ein Layer, dessen HTML an der gewählten Unterseite hängt: nur melden und
  das Template ändern, oder Varianten je Zielseite speichern?
- `keep`-Layer tragen in der Antwort der Website ihr HTML (40 KB für eine
  Lightbox von 2,8 KB). Liest der Client es? Sonst weglassen, auf der
  Website wie im Pseudo-Server. Der doppelte Layer-Baum ist seit 2026-12-11
  behoben (lokal, system `DomRenderer::clientData_export()`).
- Reicht „gleiche Datei“ für `keep`, oder braucht es wie auf dem Server ein
  „Template will neu rendern“ (`updateView`)?
- Welche `updateClientData`-Daten sind seitenabhängig (in `page.json`) und
  welche global (einmal in `structure.json`)? `panels`, `panels.auth`,
  `singletons.users` aus der echten Antwort entfallen vermutlich.
- Lädt der Player den vollen System-Client oder eine schlanke Teilmenge
  (`domLayer.js`, `server.js`, `focus.js`)?

## 11. Stand der Umsetzung (2026-12-11)

Gebaut wie geplant, mit diesen Abweichungen:

- **Keine Änderung an `server.js`** (§5 entfällt). `player.js` ersetzt in
  seinem Fenster `XMLHttpRequest`: Der Kern benutzt davon nur `open`,
  `setRequestHeader`, `send`, `readyState`, `status`, `responseText`,
  `onreadystatechange`, `loadend` und `upload`. Die Website ist damit
  unberührt.
- **Kein Export-Modus im Pages-Stack** (§9 Schritt 1). Der Builder ruft
  jede Seite ein zweites Mal als Ajax-Aufruf ab; die Antwort ohne Session
  ist der volle Baum, alles `new`. Startrezept (`settings`, Skripte) liest
  er aus dem HTML der Seite.
- **Der Baum steht in `page.json`**, nicht als Verweise in jeder
  Layer-Datei (§2): je Seite der ganze Baum als Verweise auf die
  Layer-Dateien, mit den Daten jedes Layers. Der Pseudo-Server muss so
  keinen Öffner kennen (`openSelected`), er vergleicht zwei Bäume. Eine
  Layer-Datei enthält nur `node`, `view`, `html`.
- **Antwortform** abgeschrieben aus einer echten Antwort:
  `updateClientData`, `requestResult`, `updateDocument`, `loadJS`.
- **`keep`-Layer ohne HTML**: `pagesRenderer.js` liest es nur, wenn sich
  die Zahl der Kinder geändert hat; das kann hier nicht vorkommen.
- **Skripte des Systems** liegen als `_sys/`, `_pkg/<paket>/` in der
  Version, alle im selben Ordner (eine Gruppe), damit `settings.sysRoot`
  eine Adresse ist. Nachgeladene Klassen bekommen den Ordner ihrer Datei
  als eigene Wurzel.
- **Ohne `systopic/relay`** (2026-12-13): Ist relay im Projekt an, lädt die
  Website `relay.js` und bekommt `singletons.relay` mit einem Token des
  CMS-Hubs. Beides lässt `Client` weg — sonst meldet sich der Client der
  Website am Centrifugo des Servers an und das Token liegt in jeder
  `page.json` (die sich dann bei jedem Build ändert).

Getestet (DEV-Server, headless Edge): Einstieg mit Schlüssel, Lightbox
öffnen (2 Abrufe, `main` und Kapitel bleiben dieselben Knoten), zurück (kein
Abruf), wechseln, Neuladen auf einer Unterseite, gesperrter Link, Link
außerhalb der Version, zweiter Player, `mode=body`, unbekannter Schlüssel,
Vorschau ohne Schlüssel, Lightbox-Adresse direkt, Status am Hub, *Identify*,
*Reload*, *Consolidate*. Nicht getestet: echtes Gerät, Android-App, NanoPi,
laufendes Video über einen Seitenwechsel, die Vorschau im CMS im Browser
(nur per CLI: Loader und `player.js` kommen unverändert, Syntax gültig).

Offen aus §10: Varianten für nicht-flache Layer (entschieden: nur melden),
`updateView`, schlanke Teilmenge des Clients (heute: alles, was die Seite
lädt, 563 KB), Client-Modus in der Vorschau.
