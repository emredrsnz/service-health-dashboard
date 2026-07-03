"""Gemeinsame Hilfsfunktionen für alle Collectors."""

import html
import logging
import re
import time

_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")

# Viele Server blocken Requests ohne (oder mit dem generischen Python-)
# User-Agent. Ein "normaler" Browser/Feedreader-User-Agent wird deutlich
# seltener abgewiesen.
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (compatible; service-health-dashboard/1.0; "
    "+https://github.com/)"
)

log = logging.getLogger("service-health-dashboard")


def strip_html(text):
    """Entfernt HTML-Tags aus Feed-Inhalten und dekodiert Entities.

    Viele RSS-Feeds (z. B. Fortinet PSIRT) liefern ihre Description als
    HTML-Fragment (<p>, <strong>, <em>, ...). Ohne Bereinigung landen diese
    Tags als sichtbarer Text auf der Seite, da wir Jinja2-Autoescaping nutzen
    (aus gutem Grund: rohes HTML aus einem externen Feed ungefiltert mit
    |safe einzubinden wäre ein XSS-Risiko). Deshalb hier sauber zu Klartext
    konvertieren, bevor der Text ins Template geht.
    """
    if not text:
        return ""
    without_tags = _TAG_RE.sub(" ", text)
    decoded = html.unescape(without_tags)
    return _WHITESPACE_RE.sub(" ", decoded).strip()


def retry(fn, attempts=3, delay=2.0, backoff=2.0):
    """Führt fn() aus und wiederholt bei Exceptions bis zu `attempts` mal
    mit steigender Wartezeit (delay, delay*backoff, delay*backoff^2, ...).

    Für transiente Netzwerkfehler (Server killt Connection, kurzer Timeout,
    DNS-Hickup) gedacht - nicht für dauerhaft falsche URLs, die schlagen
    bei jedem Versuch gleich fehl und geben nach `attempts` Versuchen den
    letzten Fehler weiter.
    """
    last_exc = None
    wait = delay
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except Exception as exc:
            last_exc = exc
            if attempt < attempts:
                log.info(
                    "Versuch %d/%d fehlgeschlagen (%s), erneuter Versuch in %.1fs...",
                    attempt, attempts, exc, wait,
                )
                time.sleep(wait)
                wait *= backoff
    raise last_exc
