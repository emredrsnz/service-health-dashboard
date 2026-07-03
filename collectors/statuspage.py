"""
Generischer Collector für alle Anbieter, die auf Atlassian Statuspage laufen
(SentinelOne, Hornetsecurity, Bitdefender, Barracuda, UniFi, ...).

Statuspage bietet standardisiert unter <base_url>/api/v2/incidents/unresolved.json
eine JSON-API, die bereits NUR aktive/ungelöste Incidents zurückgibt -> kein
eigenes Filtern nötig, im Gegensatz zum RSS-basierten Microsoft-Feed.

Doku des Formats: https://status.io/api oder generell "Atlassian Statuspage API v2"
"""

import json
import urllib.request
from datetime import datetime

from .util import retry, strip_html

IMPACT_DISPLAY = {
    "critical": ("Critical", "status-red"),
    "major": ("Major Outage", "status-red"),
    "minor": ("Degraded", "status-orange"),
    "none": ("Update", "status-grey"),
}


def _parse_dt(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def fetch(vendor, url, timeout=10, **kwargs):
    endpoint = url.rstrip("/") + "/api/v2/incidents/unresolved.json"
    req = urllib.request.Request(endpoint, headers={"User-Agent": "service-health-dashboard/1.0"})

    def _load():
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.load(resp)

    data = retry(_load)

    incidents = []
    for inc in data.get("incidents", []):
        label, css_class = IMPACT_DISPLAY.get(inc.get("impact", "none"), ("Update", "status-grey"))

        components = [c.get("name", "") for c in inc.get("components", []) if c.get("name")]
        service = components[0] if components else vendor
        labels = components[1:]

        updates = inc.get("incident_updates", [])
        description = updates[0].get("body", "") if updates else ""

        incidents.append(
            {
                "vendor": vendor,
                "service": service,
                "status_label": label,
                "status_class": css_class,
                "labels": labels,
                "title": strip_html(inc.get("name", "(ohne Titel)")),
                "description": strip_html(description),
                "link": inc.get("shortlink") or url,
                "published": _parse_dt(inc.get("created_at")),
            }
        )
    return incidents
