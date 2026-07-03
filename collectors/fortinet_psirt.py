"""
Collector für den Fortinet PSIRT RSS-Feed (Sicherheitsadvisories/CVEs).

Anders als die anderen Collectors: kein "aktiv vs. erledigt"-Konzept, ein
Advisory ist einfach eine Meldung zu einem Zeitpunkt. Wir zeigen nur die
neuesten `limit` Einträge, damit die Seite nicht mit Jahren an CVEs zumüllt.
"""

from datetime import datetime, timezone

import feedparser

from .util import DEFAULT_USER_AGENT, retry, strip_html


def fetch(vendor, url, limit=15, **kwargs):
    def _parse():
        parsed = feedparser.parse(url, request_headers={"User-Agent": DEFAULT_USER_AGENT})
        if getattr(parsed, "bozo", False) and not parsed.entries:
            raise RuntimeError(f"Feed konnte nicht gelesen werden: {parsed.bozo_exception}")
        return parsed

    feed = retry(_parse)

    advisories = []
    for entry in feed.entries[:limit]:
        published_struct = getattr(entry, "published_parsed", None)
        published_dt = (
            datetime(*published_struct[:6], tzinfo=timezone.utc)
            if published_struct
            else None
        )
        advisories.append(
            {
                "vendor": vendor,
                "title": strip_html(entry.get("title", "(ohne Titel)")),
                "description": strip_html(entry.get("summary", "")),
                "link": entry.get("link", "#"),
                "published": published_dt,
            }
        )
    return advisories
