"""
Collector für den aguidetocloud.com RSS-Feed (Microsoft 365 / Azure).

Konvention dieses Feeds: pro Eintrag mehrere <category>-Tags.
Erster Tag = Service-Name, letzter Tag = Status, alles dazwischen = Zusatz-Label.
Nur Einträge zurückgeben, deren Status NICHT "erledigt" bedeutet.
"""

from datetime import datetime, timezone

import feedparser

from .util import DEFAULT_USER_AGENT, retry, strip_html

RESOLVED_STATUSES = {"serviceRestored", "postIncidentReviewPublished", "falsePositive"}

STATUS_DISPLAY = {
    "investigating": ("Investigating", "status-red"),
    "confirmed": ("Confirmed", "status-red"),
    "serviceInterruption": ("Interruption", "status-red"),
    "serviceDegradation": ("Degraded", "status-orange"),
    "restoringService": ("Restoring", "status-orange"),
    "extendedRecovery": ("Extended Recovery", "status-orange"),
}


def _display_status(raw_status):
    return STATUS_DISPLAY.get(raw_status, (raw_status or "Update", "status-grey"))


def _extract_service_and_status(entry):
    tags = [t.get("term", "").strip() for t in getattr(entry, "tags", []) if t.get("term")]
    if not tags:
        return "Unbekannt", None, []
    service = tags[0]
    status = tags[-1] if len(tags) > 1 else None
    labels = tags[1:-1] if len(tags) > 2 else []
    return service, status, labels


def fetch(vendor, url, **kwargs):
    def _parse():
        parsed = feedparser.parse(url, request_headers={"User-Agent": DEFAULT_USER_AGENT})
        if getattr(parsed, "bozo", False) and not parsed.entries:
            raise RuntimeError(f"Feed konnte nicht gelesen werden: {parsed.bozo_exception}")
        return parsed

    feed = retry(_parse)

    incidents = []
    for entry in feed.entries:
        service, status, labels = _extract_service_and_status(entry)
        if status in RESOLVED_STATUSES:
            continue  # nur aktive Incidents

        label, css_class = _display_status(status)
        published_struct = getattr(entry, "published_parsed", None)
        published_dt = (
            datetime(*published_struct[:6], tzinfo=timezone.utc)
            if published_struct
            else None
        )

        incidents.append(
            {
                "vendor": vendor,
                "service": service,
                "status_label": label,
                "status_class": css_class,
                "labels": labels,
                "title": strip_html(entry.get("title", "(ohne Titel)")),
                "description": strip_html(entry.get("summary", "")),
                "link": entry.get("link", "#"),
                "published": published_dt,
            }
        )
    return incidents
