#!/usr/bin/env python3
"""
Holt Incidents/Advisories aus mehreren Quellen (siehe config.json) und
rendert eine statische index.html mit Karten-Layout, gruppiert nach Anbieter.
"""

import argparse
import importlib
import json
import logging
import os
import sys
import time
from datetime import datetime, timezone

from jinja2 import Environment, FileSystemLoader

CONFIG_PATH = os.environ.get("CONFIG_PATH", "/app/config.json")
REFRESH_SECONDS = int(os.environ.get("REFRESH_SECONDS", "600"))
OUTPUT_DIR = os.environ.get("OUTPUT_DIR", "/app/public")
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "index.html")
TEMPLATE_DIR = os.environ.get("TEMPLATE_DIR", "/app/templates")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    stream=sys.stdout,
)
log = logging.getLogger("service-health-dashboard")

# type-Feld aus config.json -> Python-Modul in collectors/
COLLECTOR_MODULES = {
    "ms365_rss": "collectors.ms365_rss",
    "statuspage": "collectors.statuspage",
    "fortinet_psirt": "collectors.fortinet_psirt",
}


def load_config():
    with open(CONFIG_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def run_source(source):
    """Ruft den passenden Collector für eine Quelle auf. Gibt bei Fehlern eine
    leere Liste zurück und protokolliert den Fehler, statt den gesamten Lauf
    abzubrechen - eine kaputte Quelle darf die anderen nicht mitreißen."""
    source_type = source["type"]
    module_name = COLLECTOR_MODULES.get(source_type)
    if not module_name:
        log.warning("Unbekannter Quellen-Typ '%s', überspringe", source_type)
        return [], None

    module = importlib.import_module(module_name)
    try:
        items = module.fetch(
            vendor=source["vendor"],
            url=source["url"],
            limit=source.get("limit"),
        )
        log.info("OK  [%s] %d Eintrag/Einträge", source["vendor"], len(items))
        return items, None
    except Exception as exc:
        log.warning("FEHLER [%s] %s", source["vendor"], exc)
        return [], f"{source['vendor']}: {exc}"


def group_by_vendor_and_service(incidents):
    grouped = {}
    for inc in incidents:
        vendor_group = grouped.setdefault(inc["vendor"], {})
        vendor_group.setdefault(inc["service"], []).append(inc)

    # innerhalb jedes Service nach Zeit absteigend sortieren
    for vendor_group in grouped.values():
        for service_list in vendor_group.values():
            service_list.sort(
                key=lambda i: i["published"] or datetime.min.replace(tzinfo=timezone.utc),
                reverse=True,
            )

    return dict(sorted(grouped.items(), key=lambda kv: kv[0]))


def render(incidents, advisories, errors, quiet_vendors):
    env = Environment(loader=FileSystemLoader(TEMPLATE_DIR), autoescape=True)
    template = env.get_template("index.html.j2")

    grouped = group_by_vendor_and_service(incidents)
    affected_vendors = len(grouped)
    affected_services = sum(len(services) for services in grouped.values())

    advisories_sorted = sorted(
        advisories,
        key=lambda a: a["published"] or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )

    html = template.render(
        grouped=grouped,
        active_count=len(incidents),
        affected_vendors=affected_vendors,
        affected_services=affected_services,
        advisories=advisories_sorted,
        errors=errors,
        quiet_vendors=quiet_vendors,
        generated_at=datetime.now(timezone.utc),
    )

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    tmp_path = OUTPUT_FILE + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        f.write(html)
    os.replace(tmp_path, OUTPUT_FILE)


def run_once():
    try:
        config = load_config()
    except Exception:
        log.exception("Konnte config.json nicht laden")
        if not os.path.exists(OUTPUT_FILE):
            render([], [], ["config.json konnte nicht geladen werden"], [])
        return

    all_incidents = []
    all_advisories = []
    errors = []
    source_status = []  # [{"vendor": ..., "count": int, "ok": bool}]

    for source in config.get("incident_sources", []):
        items, error = run_source(source)
        all_incidents.extend(items)
        source_status.append(
            {"vendor": source["vendor"], "count": len(items), "ok": error is None}
        )
        if error:
            errors.append(error)

    for source in config.get("advisory_sources", []):
        items, error = run_source(source)
        all_advisories.extend(items)
        if error:
            errors.append(error)

    # Quellen, die erfolgreich geprüft wurden aber gerade 0 aktive Incidents
    # melden - separat ausweisen, damit sichtbar ist "geprüft, alles grün"
    # statt dass diese Hersteller einfach spurlos aus der Seite verschwinden.
    quiet_vendors = sorted(
        s["vendor"] for s in source_status if s["ok"] and s["count"] == 0
    )

    render(all_incidents, all_advisories, errors, quiet_vendors)
    log.info(
        "Fertig: %d aktive Incident(s), %d Advisory/Advisories, %d Fehler, %d Quelle(n) ohne Incidents",
        len(all_incidents),
        len(all_advisories),
        len(errors),
        len(quiet_vendors),
    )


def main_loop():
    while True:
        run_once()
        time.sleep(REFRESH_SECONDS)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true", help="Nur einmal rendern und beenden")
    args = parser.parse_args()

    if args.once:
        run_once()
    else:
        main_loop()
