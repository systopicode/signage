# Signage Phase 8 — Strukturiertes Rendering im Player (Konzept)

Stand 2026-12-09. Nur Konzept, nichts davon gebaut. Kurzfassung im Plan
[signage.plan.md](signage.plan.md) §12.4; E3 ist dafür wieder offen.
Betrifft den Client-Kern (`server.js`, `domLayer.js`, `focus.js`) — Lead
Oliver.

## 1. Ziel

Der Player soll sich verhalten wie eine normale Seite der Website: dieselben
Layer, dieselben Übergänge, dasselbe Projekt-JS mit `onLoad`/`onUpdate`,
History, Fokus, gehaltene Layer (ein laufendes Video bleibt stehen, wenn
nur die Navigation wechselt). Heute ersetzt `player.js` bei jedem Klick den
ganzen Body (`layers/<knoten>.json` = Body-HTML).

Auf der Website rechnet der **Server** den Diff zwischen dem gezeigten und
dem gewünschten Layer-Baum (`keep`/`update`/`new`, panel-diff-rendering.md,
diff-url-and-references.md). Auf dem Signage-Server gibt es kein PHP, und
alle Diffs vorzuhalten geht nicht (n Seiten → n² Paare, und der Ausgangs-
zustand hängt an Filtern und gehaltenen Layern).

Deshalb: **beide vollständigen, strukturierten Renderings im Player, den
Diff im Browser rechnen und an `server.js` geben, als käme er vom Server.**
Das ist derselbe Weg, den der User vorgeschlagen hat.

## 2. Was in die Version kommt

Je Seite statt `layers/<knoten>.json` (Body-HTML) der **volle Layer-Baum**,
wie ihn `beginLayers()` (Full Layer Render, panel-diff-rendering.md §3,
Zweig 2) erzeugt — nicht der Diff:

```jsonc
// layers/<knoten>.json, Format 2
{
  "format": 2,
  "url": "/eberle_medaille/",
  "title": "Eberle Medaille | Dekarium",
  "lang": "de",
  "commands": [                      // was ein voller GET AJAX schicken würde, OHNE die Layer
    {"command": "updateClientData", "data": [ /* route, data, onLibReady */ ]},
    {"command": "loadJS", "data": [ /* Projekt-JS, das diese Seite will */ ]}
  ],
  "tree": {                          // der Layer-Baum, jede Ebene wie im Slices-Renderer
    "data": {"method": "openRoot", "viewName": "body", "panelName": "…", "type": "new", "hash": "…"},
    "html": "<…>",                   // eigenes HTML mit Platzhaltern der Kinder
    "childLayers": [ { "data": {…}, "html": "…", "childLayers": [] } ]
  }
}
```

- `data` je Layer: das, was der Diff braucht, um zwei Layer als „dieselben“
  zu erkennen — **Opener, View, Owner (Panel/Route-Glied), Adresse** — und
  ein **Hash über das eigene HTML** (ohne Kinder). Heute entscheidet der
  Server `keep` über Owner + „nichts angefordert“; im Player ersetzt der
  Hash das „nichts angefordert“.
- Adressen sind wie heute auf `/` umgeschrieben (`Rebase`); Dateien und
  Seitenlinks schreibt die Seite beim Rendern mit (Phase 7, Sources).
- Woher: ein Export-Modus des **Pages-Stacks** (`site.php`, `Pages\*`), der
  den Baum statt Slices/HTML ausgibt. Der Builder holt ihn per HTTP wie
  heute die Seite (z. B. Header `X-Signage-Export: layers`). Voraussetzung:
  der Pages-Renderer kann den Baum vollständig liefern
  (`pages-renderer-progress.md`).
- `structure.json` bekommt `"layers": 2`; der Player kann Format 1 und 2.

## 3. Der Diff im Player

Eingang: der gezeigte Baum `A` (im Speicher, zuletzt angewandt), der
Zielbaum `B` (aus der Version). Ausgang: `B` mit `type` je Layer.

```
diff(a, b):
  if a fehlt oder a.opener/viewName/owner/address != b.*:   b.type = new  (ganzer Teilbaum new)
  elif a.hash != b.hash:                                    b.type = update
  else:                                                     b.type = keep
  Kinder paarweise in Reihenfolge des Openers (wie §6b: stabile Struktur
  über Platzhalter); überzählige in B → new, fehlende → entfallen
```

- `keep` → der Client behält das DOM und geht in die Kinder (genau wie bei
  einer Server-Antwort). Ein `keep` auf einer Ebene mit laufendem Video
  lässt das Video laufen.
- Gehaltene Layer (heute `hold` in `server.js`, Bereiche, die nicht neu
  gerendert werden dürfen) bleiben, was sie sind: der Diff fasst sie nicht
  an, wenn `A` sie als gehalten führt.

## 4. Die Naht in `server.js`

`sys.core.server.call.send()` baut heute fest ein `XMLHttpRequest`
(server.js, `call.send`, `new XMLHttpRequest()` … `xhr.onreadystatechange`
→ `JSON.parse` → `call.responses` → Schleife über `sys.core.server.command`).
Die Naht trennt **Transport** und **Antwort-Verarbeitung**:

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

- `handleResponse` ist der heutige Körper von `xhr.readyState === DONE`
  (stripDebug, BOM, JSON.parse, sortCommands, Commands, History, Scroll,
  Fokus, `done`), herausgezogen ohne Verhaltensänderung. Auf der Website
  ändert sich damit nichts.
- `diffUrl()`/`markRendered()` bleiben vor dem Transport: der lokale
  Transport liest daraus, welcher Baum gerade gezeigt wird.
- Der Player setzt `sys.core.server.transport` auf seinen lokalen
  Transport; gibt der `null` zurück (Adresse nicht in der Version, PUT,
  POST), geht der Aufruf den normalen Weg — der auf dem Signage-Server ins
  Leere läuft und als Fehler gemeldet wird.

## 5. Der lokale Transport

```js
transport(method, href) {
  if (method !== 'get') return null;                 // PUT/POST: keine Antwort in einer Version
  const node = structure.urls[pathOf(href)];
  if (node === undefined || !allowed(node)) return null;
  return load(`layers/${node}.json`).then(page => {
    const tree = diff(shown, page.tree);
    shown = page.tree;
    return {status: 200, text: JSON.stringify([
      ...page.commands,
      {command: 'updateDocument', data: tree},      // so, wie updateDocument die Layer heute bekommt
      {command: 'done', data: {}}
    ])};
  });
}
```

- Die genaue Form der Antwort (welcher Command die Layer trägt, Reihenfolge,
  `updateClientData`-Routen) wird **aus einer echten Antwort abgeschrieben**:
  einmal eine Seite per CLI mit `ajax` rendern (cli-testing.md) und als
  Muster neben die Tests legen. Nicht raten.
- `player.js` wird dünn: Start (structure.json, Player-Key, Startseite),
  System-Client laden (wie eine normale Seite), Transport setzen,
  Centrifugo (Identify, Screen, Status, Reload). Die Sperre für Seiten
  außerhalb (`allowed`) bleibt hier.

## 6. Grenzen

- Nur **GET ohne Session und Formular**. Jeder Zustand, den ein Besucher
  erreichen kann (Filter, Query, Tabs mit eigener Adresse), muss als eigene
  Adresse in der Version liegen. Der Builder sammelt sie wie Seitenlinks
  (Sources::page mit Query) — oder die Templates verzichten am Screen
  darauf.
- PUT/POST (Actions, Formulare) bekommen keine Antwort. Was am Screen
  interaktiv sein muss, läuft im Client (Projekt-JS) oder über Centrifugo.
- Größe: der Layer-Baum je Seite ist größer als heute der Body (Struktur
  + Platzhalter). Für Dekarium (5 Seiten) belanglos; bei großen Versionen
  messen.

## 7. Schritte

1. Pages-Stack: vollständiger Layer-Baum als Export (`X-Signage-Export`),
   mit `hash` je Layer. Prüfen per CLI.
2. `server.js`: `handleResponse` herausziehen, `transport`-Hook. Website
   unverändert (Panels und Seiten im Browser durchklicken).
3. Builder: Format 2 schreiben (`layers/<knoten>.json`), `structure.json`
   `"layers": 2`.
4. `player.js`: System-Client laden, lokaler Transport mit Diff, Format 1
   als Rückfall.
5. Test auf dem DEV-Server: Navigation mit laufendem Video in einem
   gehaltenen Layer, Fokus, History (zurück), Projekt-JS `onUpdate`.

## 8. Offene Fragen

- Reicht Owner + Hash für `keep`, oder braucht es wie auf dem Server ein
  „Template will neu rendern“ (`$alwaysUpdateViews`)? Dann gehört das Flag
  in `data`.
- Welche `updateClientData`-Daten sind seitenabhängig (müssen pro Seite in
  die Version) und welche global (einmal in `structure.json`)?
- Lädt der Player den vollen System-Client (Größe, Start auf schwacher
  Hardware) oder eine schlanke Teilmenge (`domLayer.js`, `server.js`,
  `focus.js`)?
