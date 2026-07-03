# IT Vendor Health Dashboard

Zeigt **aktuell aktive Incidents** von mehreren Herstellern in einem
gemeinsamen, nach Anbieter/Dienst gruppierten Karten-Dashboard, plus
aktuelle **Security Advisories**. Läuft als einzelner, isolierter
Docker-Container ohne externe Abhängigkeiten (keine DB, kein Cron-Daemon).

## Enthaltene Quellen (config.json)

| Anbieter | Typ | Quelle | Status |
|---|---|---|---|
| Microsoft 365 / Azure | RSS | aguidetocloud.com | ✅ läuft |
| SentinelOne | Statuspage JSON | status.sentinelone.com | ✅ läuft |
| Bitdefender | Statuspage JSON | status.gravityzone.bitdefender.com | ✅ läuft (URL korrigiert, siehe unten) |
| Barracuda | Statuspage JSON | status.barracuda.com | ✅ läuft |
| UniFi | Statuspage JSON | status.ui.com | ✅ läuft |
| Fortinet PSIRT | RSS (Security Advisories) | fortiguard.com | ✅ läuft |
| Hornetsecurity | – | – | ❌ bewusst nicht enthalten, siehe unten |

### Bitdefender-URL-Korrektur

Die ursprüngliche URL `status.bitdefender.com` existiert nicht (DNS-Fehler).
Die echte Statusseite von Bitdefender GravityZone läuft unter
`status.gravityzone.bitdefender.com` und ist ebenfalls Atlassian Statuspage
– bereits korrigiert in `config.json`.

### Warum Hornetsecurity fehlt

Hornetsecurity nutzt **status.io**, nicht Atlassian Statuspage – anderes
JSON-Schema, andere URL-Struktur (`<page-id>.status.io` bzw. eine
API unter `api.status.io/1.0/status/{page_id}`). Der bestehende
`statuspage`-Collector passt hier nicht, und ich konnte die korrekte
Page-ID nicht zuverlässig verifizieren (mein Sandbox-Netzwerk kann die
Domain nicht erreichen).

**Um es doch einzubinden:**
1. Auf `https://www.hornetsecurity.com` nach dem Link zur Status-Seite
   suchen (oder in Hornetsecurity-Support-Artikeln nach "System Status
   Webseite"). Meist verlinkt im Footer oder Control Panel.
2. Auf der Statusseite nach einem "RSS Feed"-Link/Icon suchen (laut
   Hornetsecurity-KnowledgeBase gibt es einen Abo-Mechanismus inkl.
   RSS-Option).
3. Die gefundene RSS-URL in `config.json` mit `"type": "ms365_rss"`
   eintragen (der Collector-Name ist historisch gewachsen, funktioniert
   aber für jeden Standard-RSS/Atom-Feed – ignoriert nur ggf. die
   Kategorie-Logik, falls der Feed keine `<category>`-Tags im
   Service+Status-Format hat; zeigt dann einfach alle Einträge ohne
   Status-Filterung).

Alternativ, falls du lieber die status.io-JSON-API sauber einbindest:
sag Bescheid, dann bau ich einen eigenen `collectors/statusio.py` mit dem
richtigen Schema, sobald du mir die Page-ID/Sub-Domain bestätigt hast.

## Bugfix: transiente Netzwerkfehler ("Remote end closed connection")

Manche Feeds (v. a. der Fortinet-PSIRT-Feed) killen gelegentlich die
Verbindung ohne Antwort – meist weil Requests ohne (oder mit dem generischen
Python-)User-Agent abgewiesen werden, teils auch einfach ein kurzer Hickup.

Behoben über `collectors/util.py`:

- **Eigener User-Agent** (`DEFAULT_USER_AGENT`) statt des Standard-Python-UA
  bei allen RSS-Requests (`feedparser.parse(..., request_headers=...)`).
- **`retry()`-Helper**: wiederholt einen fehlgeschlagenen Abruf bis zu 3x mit
  steigender Wartezeit (2s, 4s, 8s), bevor der Fehler als "Quelle nicht
  erreichbar" ins Fehler-Banner wandert. Wird in allen drei Collectors
  (`ms365_rss`, `statuspage`, `fortinet_psirt`) um den eigentlichen
  Netzwerk-Call gelegt – dauerhaft falsche URLs (z. B. DNS-Fehler) scheitern
  trotzdem an allen 3 Versuchen und landen weiterhin korrekt im Fehler-Banner.

## Bugfix: HTML-Tags in Advisory-Texten

Der Fortinet-PSIRT-Feed liefert seine Beschreibungen als HTML-Fragment
(`<p>`, `<strong>`, `<em>`, ...). Ohne Bereinigung wurden diese Tags als
sichtbarer Text auf der Seite angezeigt (`<p> <strong> CVSSv3 Score...`).

Behoben über `collectors/util.py::strip_html()` – entfernt HTML-Tags und
dekodiert Entities, bevor der Text ins Template geht. Bewusst **kein**
`|safe` mit rohem HTML, da das bei einem extern kontrollierten Feed ein
XSS-Risiko wäre. Wird jetzt in allen drei Collectors angewendet (Titel und
Beschreibung).

## Architektur

- **`config.json`** – Liste aller Quellen. Neue Quelle hinzufügen = neuer
  Eintrag, kein Code-Änderung nötig (solange der Typ schon existiert).
- **`collectors/`** – ein Python-Modul pro Quellen-Typ, jedes mit einer
  `fetch(vendor, url, **kwargs)`-Funktion, die eine Liste normalisierter
  Dicts zurückgibt:
  - `ms365_rss.py` – für Feeds wie aguidetocloud.com (Service+Status als
    `<category>`-Tags im RSS), funktioniert notfalls auch als generischer
    RSS-Reader für andere Feeds
  - `statuspage.py` – generisch für **jeden** Anbieter auf Atlassian
    Statuspage (fragt automatisch nur unresolved/aktive Incidents ab)
  - `fortinet_psirt.py` – für reine Advisory-Feeds ohne "aktiv/erledigt"-Konzept
  - `util.py` – gemeinsame Hilfsfunktionen (aktuell: `strip_html`)
- **`fetch_and_render.py`** – lädt `config.json`, ruft für jede Quelle den
  passenden Collector auf, fängt Fehler pro Quelle einzeln ab (eine kaputte
  Quelle reißt die anderen nicht mit runter) und rendert eine statische
  `index.html`.
- **`entrypoint.sh`** – rendert beim Start einmal sofort, startet danach
  einen Hintergrund-Loop (Standard: alle 10 Minuten) und liefert das
  Ergebnis über `python -m http.server` aus.
- Die Seite selbst hat ein `<meta http-equiv="refresh">`, aktualisiert sich
  im Browser deiner Kollegen also automatisch alle 2 Minuten.

## Deployment über Dockhand

Dockhand kann Stacks entweder aus einem lokalen Compose-Editor **oder** aus
einem Git-Repository (mit Auto-Sync via Webhook) deployen.

**Empfehlung:** Diesen Ordner in ein kleines eigenes Git-Repo pushen
(GitHub/eigener Gitea) und in Dockhand unter *Compose Stacks → Deploy from
Git* einbinden. Dann kannst du künftig einfach `git push` machen und
Dockhand synct/redeployed automatisch.

Alternativ: Stack manuell in Dockhand anlegen und den Inhalt von
`docker-compose.yml` einfügen. `build: .` setzt voraus, dass die Dateien
(inkl. Dockerfile) auf dem Zielhost liegen, auf dem der Docker-Daemon läuft.
Läuft dein Docker-Host nicht auf demselben Rechner wie Dockhand selbst
(remote environment via TCP oder Hawser), funktioniert Build-Context nur
zuverlässig über den **Hawser Agent** (überträgt die Dateien vorher auf den
Zielhost).

## Vor dem ersten Deploy anpassen

In `docker-compose.yml`:

- `ports`: Host-Port `8088` bei Bedarf ändern
- `REFRESH_SECONDS`: Abfrage-Intervall aller Quellen

In `config.json`:

- Quellen entfernen/hinzufügen/URLs korrigieren

## Caddy-Integration (Beispiel)

Caddy läuft bei dir auf der Synology, der Container auf dem Mini-PC – also
kein gemeinsames Docker-Netzwerk, sondern Ansprache per IP:Port über den
gemappten Host-Port (`8088` in der compose-Datei):

```
status.deinefirma.local {
    reverse_proxy <ip-des-mini-pc>:8088
}
```

## Lokal testen (ohne Dockhand)

```bash
docker build -t service-health-dashboard .
docker run --rm -p 8088:8080 service-health-dashboard
```

Danach im Browser: `http://localhost:8088`

## Neue Quelle hinzufügen

**Weiterer Statuspage-Anbieter** (z. B. ein neues Sicherheitsprodukt): in
`config.json` einfach einen neuen Eintrag mit `"type": "statuspage"` und der
Basis-URL der Statusseite ergänzen – kein Code nötig. Tipp zum Prüfen: die
Statusseite im Browser öffnen und ganz unten nach "Powered by Atlassian
Statuspage" schauen.

**Ganz neuer Feed-Typ** (z. B. status.io wie bei Hornetsecurity, oder eine
JSON-API mit anderem Schema): neues Modul in `collectors/` mit einer
`fetch(vendor, url, **kwargs)`-Funktion anlegen, die eine Liste im gleichen
Dict-Format wie die bestehenden Collectors zurückgibt, und in
`fetch_and_render.py` im Dict `COLLECTOR_MODULES` eintragen.
