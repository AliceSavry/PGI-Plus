# -*- coding: utf-8 -*-
"""Échange de la planification avec les agendas externes.

Ce module ne dépend que de la bibliothèque standard. Il produit et relit
l'iCalendar (RFC 5545), le format commun à Google Agenda, Microsoft
Outlook / 365, Apple Calendrier, Thunderbird et aux serveurs CalDAV. Il ajoute
aussi le CSV d'import de Google Agenda / Outlook et une page de liens
« Ajouter à Google Agenda », afin de couvrir les usages sans connexion.

Aucune donnée n'est envoyée sur le réseau : l'application écrit des fichiers
que la personne dépose elle-même dans son agenda, ou un dossier partagé
(Google Drive, OneDrive, Dropbox, dossier réseau) que les deux côtés lisent.
"""
from __future__ import annotations

import calendar as _calendar
import csv
import datetime as dt
import html
import http.server
import io
import quopri
import re
import secrets
import threading
import urllib.parse

TIMEZONE = "Europe/Paris"
UID_DOMAIN = "comptaplus.local"
PRODID = "-//Gestion Plus//Planification//FR"
CALENDAR_FILE = "gestion-plus-planning.ics"
LEGACY_CALENDAR_FILE = "compta-plus-planning.ics"
GOOGLE_TEMPLATE = "https://calendar.google.com/calendar/render"

_STATUS_TO_ICS = {
    "Réservé": "TENTATIVE",
    "Confirmé": "CONFIRMED",
    "Réalisé": "CONFIRMED",
    "Annulé": "CANCELLED",
}
_ICS_TO_STATUS = {
    "TENTATIVE": "Réservé",
    "CONFIRMED": "Confirmé",
    "CANCELLED": "Annulé",
}
_APP_STATUSES = ("Réservé", "Confirmé", "Réalisé", "Annulé")

_MONTHS = ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.",
           "août", "sept.", "oct.", "nov.", "déc.")


# ---------------------------------------------------------------------------
# temps : Paris, sans base de fuseaux externe (Windows n'en fournit pas)
# ---------------------------------------------------------------------------
def _last_sunday(year, month):
    day = _calendar.monthrange(int(year), int(month))[1]
    last = dt.date(int(year), int(month), day)
    return last - dt.timedelta(days=(last.weekday() + 1) % 7)


def paris_utc_offset(day):
    """Décalage de Paris : +2 en été, +1 en hiver (règle européenne)."""
    return 2 if _last_sunday(day.year, 3) <= day < _last_sunday(day.year, 10) else 1


def paris_to_utc(day, clock):
    """Heure murale de Paris -> datetime UTC naïf."""
    hour, minute = (int(part) for part in str(clock).split(":")[:2])
    local = dt.datetime.combine(day, dt.time(hour, minute))
    return local - dt.timedelta(hours=paris_utc_offset(day))


def utc_to_paris(value):
    """datetime UTC naïf -> heure murale de Paris."""
    offset = paris_utc_offset(value.date())
    local = value + dt.timedelta(hours=offset)
    offset = paris_utc_offset(local.date())
    return value + dt.timedelta(hours=offset)


def _local_stamp(day, clock):
    minutes = _clock_minutes(clock)
    if minutes is None:
        minutes = 0
    hour, minute = divmod(minutes, 60)
    return f"{day:%Y%m%d}T{hour:02d}{minute:02d}00"


def _utc_stamp(value):
    return value.strftime("%Y%m%dT%H%M%SZ")


def _clock_minutes(value):
    text = str(value or "").strip().replace("h", ":").replace(".", ":")
    parts = text.split(":")
    try:
        hour = int(parts[0])
        minute = int(parts[1]) if len(parts) > 1 else 0
    except (TypeError, ValueError):
        return None
    if not 0 <= hour < 24 or not 0 <= minute < 60:
        return None
    return hour * 60 + minute


# ---------------------------------------------------------------------------
# texte iCalendar
# ---------------------------------------------------------------------------
def escape_text(value):
    text = str(value if value is not None else "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = text.replace("\\", "\\\\")
    text = text.replace(";", "\\;").replace(",", "\\,")
    return text.replace("\n", "\\n")


def unescape_text(value):
    text = str(value if value is not None else "")
    result = []
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text):
            following = text[index + 1]
            result.append({"n": "\n", "N": "\n", ",": ",", ";": ";",
                           "\\": "\\"}.get(following, following))
            index += 2
        else:
            result.append(char)
            index += 1
    return "".join(result)


def fold_line(line):
    """Plie une ligne à 75 octets UTF-8, comme le demande la RFC 5545."""
    if len(line.encode("utf-8")) <= 75:
        return line
    pieces = []
    current = ""
    for char in line:
        candidate = current + char
        if len(candidate.encode("utf-8")) > 75:
            pieces.append(current)
            current = " " + char
        else:
            current = candidate
    pieces.append(current)
    return "\r\n".join(pieces)


def _property(name, value, params=""):
    return fold_line(f"{name}{params}:{escape_text(value)}")


def _split_escaped(value, separator=","):
    """Découpe sur un séparateur non échappé (CATEGORIES, EXDATE...)."""
    parts = []
    current = []
    escaped = False
    for char in str(value or ""):
        if escaped:
            current.append("\\" + char)
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == separator:
            parts.append("".join(current))
            current = []
        else:
            current.append(char)
    if escaped:
        current.append("\\")
    parts.append("".join(current))
    return [part for part in parts if part != ""]


def _categories_line(values):
    escaped = [escape_text(value) for value in values if value]
    return fold_line("CATEGORIES:" + ",".join(escaped))


def build_calendar(events, calendar_name="Gestion Plus — Planification", now=None):
    """Construit un VCALENDAR complet à partir d'événements normalisés."""
    now = now or dt.datetime.utcnow()
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:{PRODID}",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        _property("X-WR-CALNAME", calendar_name),
        f"X-WR-TIMEZONE:{TIMEZONE}",
        _property("X-WR-CALDESC",
                  "Sessions planifiées dans Gestion Plus (clients, produits et formateurs)."),
        "BEGIN:VTIMEZONE",
        f"TZID:{TIMEZONE}",
        "X-LIC-LOCATION:Europe/Paris",
        "BEGIN:DAYLIGHT",
        "TZOFFSETFROM:+0100",
        "TZOFFSETTO:+0200",
        "TZNAME:CEST",
        "DTSTART:19700329T020000",
        "RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU",
        "END:DAYLIGHT",
        "BEGIN:STANDARD",
        "TZOFFSETFROM:+0200",
        "TZOFFSETTO:+0100",
        "TZNAME:CET",
        "DTSTART:19701025T030000",
        "RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU",
        "END:STANDARD",
        "END:VTIMEZONE",
    ]
    stamp = _utc_stamp(now)
    for event in events or []:
        day = event.get("date")
        start = event.get("start")
        end = event.get("end")
        if not day or not start or not end:
            continue
        if isinstance(day, str):
            try:
                day = dt.date.fromisoformat(day)
            except ValueError:
                continue
        if _clock_minutes(end) is None or _clock_minutes(start) is None:
            continue
        status = _STATUS_TO_ICS.get(event.get("stable_status") or event.get("status"),
                                    "CONFIRMED")
        lines.extend([
            "BEGIN:VEVENT",
            _property("UID", event.get("uid") or ""),
            f"DTSTAMP:{stamp}",
            f"DTSTART;TZID={TIMEZONE}:{_local_stamp(day, start)}",
            f"DTEND;TZID={TIMEZONE}:{_local_stamp(day, end)}",
            _property("SUMMARY", event.get("summary") or "Session Gestion Plus"),
            _property("DESCRIPTION", event.get("description") or ""),
        ])
        if event.get("location"):
            lines.append(_property("LOCATION", event["location"]))
        lines.extend([
            f"STATUS:{status}",
            "TRANSP:OPAQUE",
            "CLASS:PUBLIC",
            "X-MICROSOFT-CDO-BUSYSTATUS:BUSY",
        ])
        categories = event.get("categories") or []
        if categories:
            lines.append(_categories_line(categories))
        for name, key in (("X-COMPTA-PLUS-ID", "id"),
                          ("X-COMPTA-PLUS-NUMBER", "number"),
                          ("X-COMPTA-PLUS-CLIENT", "client_id"),
                          ("X-COMPTA-PLUS-ITEM", "item_id"),
                          ("X-COMPTA-PLUS-STATUS", "status"),
                          ("X-COMPTA-PLUS-TYPE", "event_type"),
                          ("X-COMPTA-PLUS-MODE", "mode"),
                          ("X-COMPTA-PLUS-INVOICE", "invoice_number")):
            value = event.get(key)
            if value:
                lines.append(_property(name, value))
        if event.get("quantity") not in (None, ""):
            lines.append(_property("X-COMPTA-PLUS-QUANTITY", event.get("quantity")))
        if event.get("unit_price") not in (None, ""):
            lines.append(_property("X-COMPTA-PLUS-PRICE", event.get("unit_price")))
        alarm = event.get("alarm") or {}
        if alarm.get("enabled") and alarm.get("trigger"):
            # VALARM reprend la règle d'EBP : début du créneau moins Reminder
            # dans l'unité de ReminderType (ScheduleEventEntity.UpdateNextReminder,
            # 0x0600FFAA / RVA 0x73A2F8). Google, Outlook et Apple l'affichent
            # comme un rappel de l'événement.
            lines.extend([
                "BEGIN:VALARM",
                "ACTION:DISPLAY",
                _property("DESCRIPTION", event.get("summary") or "Rappel de session"),
                f"TRIGGER:{alarm['trigger']}",
                _property("X-COMPTA-PLUS-ALARM-TYPE", alarm.get("type", 1)),
                _property("X-COMPTA-PLUS-ALARM-VALUE", alarm.get("value", 0)),
                "END:VALARM",
            ])
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


# ---------------------------------------------------------------------------
# lecture iCalendar (tolérante : Google, Outlook, Apple, vCalendar 1.0)
# ---------------------------------------------------------------------------
_PROPERTY_RE = re.compile(r"^([A-Za-z0-9-]+)((?:;[^:]*)?):(.*)$", re.S)
_DATE_RE = re.compile(r"^(\d{4})(\d{2})(\d{2})(?:T(\d{2})(\d{2})(\d{2})?)?(Z)?$")


def _unfold(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = []
    for raw in text.split("\n"):
        if raw.startswith((" ", "\t")) and lines:
            lines[-1] += raw[1:]
        else:
            lines.append(raw)
    return lines


def _parse_property(line):
    match = _PROPERTY_RE.match(line)
    if not match:
        return None
    name = match.group(1).upper()
    params = {}
    for chunk in match.group(2).split(";")[1:]:
        if "=" in chunk:
            key, value = chunk.split("=", 1)
            params[key.strip().upper()] = value.strip().strip('"')
    return name, params, match.group(3)


def _parse_dt(value, params):
    raw = str(value or "").strip()
    if not raw:
        return None
    match = _DATE_RE.match(raw)
    if not match:
        return None
    day = dt.date(int(match.group(1)), int(match.group(2)), int(match.group(3)))
    if not match.group(4) or params.get("VALUE", "").upper() == "DATE":
        return {"date": day, "clock": None, "all_day": True}
    hour, minute = int(match.group(4)), int(match.group(5))
    clock = f"{hour:02d}:{minute:02d}"
    utc = bool(match.group(7)) or params.get("TZID", "").upper() in ("UTC", "GMT", "Z")
    if utc:
        local = utc_to_paris(dt.datetime.combine(day, dt.time(hour, minute)))
        return {"date": local.date(), "clock": local.strftime("%H:%M"),
                "all_day": False}
    return {"date": day, "clock": clock, "all_day": False}


def _first(properties, name):
    values = properties.get(name) or []
    return values[0] if values else (None, {})


_TRIGGER_RE = re.compile(
    r"^([+-])P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?$")


def _parse_trigger(value, params):
    """Lit un TRIGGER de VALARM relatif au début, comme le rappel d'EBP.

    Seules les durées négatives (avant le début) sont reprises : l'original
    calcule NextReminder depuis StartDateTime. Un déclencheur absolu ou
    RELATED=END ne peut pas être transposé sans changer le sens du rappel.
    """
    text = str(value or "").strip().upper()
    if not text:
        return None
    if params.get("RELATED", "").upper() == "END":
        return None
    if params.get("VALUE", "").upper() == "DATE-TIME":
        return None
    match = _TRIGGER_RE.match(text)
    if not match:
        return None
    sign, weeks, days, hours, minutes, seconds = match.groups()
    if sign != "-" or not any((weeks, days, hours, minutes, seconds)):
        return None
    weeks = int(weeks or 0)
    days = int(days or 0)
    hours = int(hours or 0)
    minutes = int(minutes or 0)
    seconds = int(seconds or 0)
    total_minutes = weeks * 7 * 1440 + days * 1440 + hours * 60 + minutes
    if seconds:
        total_minutes += (seconds + 59) // 60
    if weeks and not (days or hours or minutes or seconds):
        return {"type": 4, "value": weeks, "minutes": total_minutes}
    if days and not (hours or minutes or seconds):
        return {"type": 3, "value": days, "minutes": total_minutes}
    if hours and not (minutes or seconds):
        return {"type": 2, "value": hours, "minutes": total_minutes}
    return {"type": 1, "value": total_minutes, "minutes": total_minutes}


def _parse_alarm(alarms):
    """Premier VALARM DISPLAY relatif au début, avec son type EBP."""
    for properties in alarms or []:
        action, _params = _first(properties, "ACTION")
        if action and unescape_text(action).strip().upper() != "DISPLAY":
            continue
        trigger, params = _first(properties, "TRIGGER")
        parsed = _parse_trigger(trigger, params)
        if not parsed:
            continue
        type_value, _params = _first(properties, "X-COMPTA-PLUS-ALARM-TYPE")
        amount_value, _params = _first(properties, "X-COMPTA-PLUS-ALARM-VALUE")
        try:
            custom_type = int(unescape_text(type_value).strip())
            custom_amount = int(unescape_text(amount_value).strip())
        except (TypeError, ValueError):
            custom_type, custom_amount = 0, -1
        if 1 <= custom_type <= 5 and custom_amount >= 0:
            parsed = {"type": custom_type, "value": custom_amount,
                      "minutes": parsed["minutes"]}
        return {"enabled": True, "type": parsed["type"],
                "value": parsed["value"], "minutes": parsed["minutes"]}
    return {"enabled": False, "type": 1, "value": 0}


def _build_event(properties, index, warnings):
    uid, _ = _first(properties, "UID")
    summary, _ = _first(properties, "SUMMARY")
    description, _ = _first(properties, "DESCRIPTION")
    location, _ = _first(properties, "LOCATION")
    status, _ = _first(properties, "STATUS")
    rrule, _ = _first(properties, "RRULE")
    recurrence_id, _ = _first(properties, "RECURRENCE-ID")
    start_raw, start_params = _first(properties, "DTSTART")
    end_raw, end_params = _first(properties, "DTEND")
    start = _parse_dt(start_raw, start_params)
    if not start:
        warnings.append(f"Événement {index + 1} ignoré : date de début absente.")
        return None
    end = _parse_dt(end_raw, end_params)
    all_day = bool(start["all_day"])
    if all_day:
        start_clock, end_clock = "08:00", "20:00"
        day = start["date"]
    else:
        start_clock = start["clock"]
        day = start["date"]
        if end and end.get("clock"):
            end_clock = end["clock"]
            if end["date"] > day:
                end_clock = "20:00"
                warnings.append(
                    f"Événement « {unescape_text(summary)} » à cheval sur deux jours : "
                    "fin ramenée à 20:00.")
        else:
            minutes = min(23 * 60 + 59, (_clock_minutes(start_clock) or 540) + 60)
            end_clock = f"{minutes // 60:02d}:{minutes % 60:02d}"
    if _clock_minutes(end_clock) <= _clock_minutes(start_clock):
        minutes = min(23 * 60 + 59, (_clock_minutes(start_clock) or 540) + 60)
        end_clock = f"{minutes // 60:02d}:{minutes % 60:02d}"

    app_status = None
    custom, _ = _first(properties, "X-COMPTA-PLUS-STATUS")
    if custom:
        candidate = unescape_text(custom).strip()
        if candidate in _APP_STATUSES:
            app_status = candidate
    ics_status = unescape_text(status or "").upper()
    if app_status is None:
        app_status = _ICS_TO_STATUS.get(ics_status, "Réservé")

    def custom_value(key):
        value, _params = _first(properties, key)
        return unescape_text(value).strip() if value else ""

    event = {
        "uid": unescape_text(uid or f"externe-{index + 1}@{UID_DOMAIN}").strip(),
        "date": day.isoformat(),
        "start": start_clock,
        "end": end_clock,
        "all_day": all_day,
        "summary": unescape_text(summary or "").strip(),
        "description": unescape_text(description or "").strip(),
        "location": unescape_text(location or "").strip(),
        "status": app_status,
        "ics_status": ics_status,
        "categories": [unescape_text(part).strip()
                       for value, _params in (properties.get("CATEGORIES") or [])
                       for part in _split_escaped(value) if unescape_text(part).strip()],
        "client_id": custom_value("X-COMPTA-PLUS-CLIENT"),
        "item_id": custom_value("X-COMPTA-PLUS-ITEM"),
        "number": custom_value("X-COMPTA-PLUS-NUMBER"),
        "event_type": custom_value("X-COMPTA-PLUS-TYPE"),
        "mode": custom_value("X-COMPTA-PLUS-MODE"),
        "invoice_number": custom_value("X-COMPTA-PLUS-INVOICE"),
        "quantity": custom_value("X-COMPTA-PLUS-QUANTITY"),
        "unit_price": custom_value("X-COMPTA-PLUS-PRICE"),
        "rrule": unescape_text(rrule or "").strip(),
        "recurrence_id": "",
        "alarm": _parse_alarm(properties.get("_ALARMS") or []),
    }
    if recurrence_id:
        parsed = _parse_dt(recurrence_id[0], recurrence_id[1])
        if parsed:
            event["recurrence_id"] = parsed["date"].isoformat()
    return event


def _add_months(day, months):
    year = day.year + (day.month - 1 + months) // 12
    month = (day.month - 1 + months) % 12 + 1
    last = _calendar.monthrange(year, month)[1]
    return dt.date(year, month, min(day.day, last))


def _expand_one(event, warnings):
    rrule = event.get("rrule")
    if not rrule:
        return [event]
    parts = {}
    for chunk in rrule.upper().split(";"):
        if "=" in chunk:
            key, value = chunk.split("=", 1)
            parts[key.strip()] = value.strip()
    frequency = parts.get("FREQ", "")
    if frequency not in ("DAILY", "WEEKLY", "MONTHLY"):
        warnings.append(f"Récurrence « {rrule} » non prise en charge : "
                        "seule la première occurrence est reprise.")
        return [event]
    try:
        interval = max(1, int(parts.get("INTERVAL", "1")))
        count = int(parts.get("COUNT", "0")) if parts.get("COUNT") else 0
    except ValueError:
        interval, count = 1, 0
    until = None
    if parts.get("UNTIL"):
        parsed = _parse_dt(parts["UNTIL"], {})
        if parsed:
            until = parsed["date"]
    if count <= 0:
        count = 12
    count = min(count, 52)

    start_day = dt.date.fromisoformat(event["date"])
    start_clock = event["start"]
    end_clock = event["end"]
    occurrences = []
    current = start_day
    index = 0
    byday = [day.strip() for day in parts.get("BYDAY", "").split(",") if day.strip()]
    weekday_map = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
    weekly_days = [weekday_map[day[-2:]] for day in byday
                   if day[-2:] in weekday_map] or [start_day.weekday()]

    while len(occurrences) < count:
        candidates = []
        if frequency == "WEEKLY" and len(weekly_days) > 1:
            week_start = current - dt.timedelta(days=current.weekday())
            for weekday in sorted(set(weekly_days)):
                candidate = week_start + dt.timedelta(days=weekday)
                if candidate >= start_day:
                    candidates.append(candidate)
        else:
            candidates = [current]
        for candidate in candidates:
            if until and candidate > until:
                return occurrences or [event]
            if len(occurrences) >= count:
                break
            if candidate < start_day:
                continue
            copy = dict(event)
            copy["date"] = candidate.isoformat()
            copy["start"] = start_clock
            copy["end"] = end_clock
            if occurrences:
                copy["uid"] = f"{event['uid']}#{candidate:%Y%m%d}"
            occurrences.append(copy)
        index += 1
        if frequency == "DAILY":
            current = start_day + dt.timedelta(days=index * interval)
        elif frequency == "WEEKLY":
            if len(weekly_days) > 1:
                current = (start_day - dt.timedelta(days=start_day.weekday())
                           + dt.timedelta(weeks=index * interval))
            else:
                current = start_day + dt.timedelta(weeks=index * interval)
        else:
            current = _add_months(start_day, index * interval)
        if until and current > until:
            break
    return occurrences or [event]


def parse_calendar(text):
    """Lit un fichier iCalendar et renvoie les événements + avertissements."""
    if isinstance(text, bytes):
        text = text.decode("utf-8-sig", errors="replace")
    if str(text).lstrip().startswith("\ufeff"):
        text = str(text).lstrip("\ufeff")
    warnings = []
    properties_list = []
    current = None
    sub_component = None
    alarm_props = None
    for line in _unfold(str(text)):
        stripped = line.strip()
        if not stripped:
            continue
        upper = stripped.upper()
        if upper == "BEGIN:VEVENT":
            current = {}
            sub_component = None
            alarm_props = None
            continue
        if upper == "END:VEVENT":
            if current is not None:
                properties_list.append(current)
            current = None
            sub_component = None
            alarm_props = None
            continue
        if current is None:
            continue
        if upper == "BEGIN:VALARM":
            sub_component = "VALARM"
            alarm_props = {}
            continue
        if upper == "END:VALARM":
            if alarm_props is not None:
                current.setdefault("_ALARMS", []).append(alarm_props)
            sub_component = None
            alarm_props = None
            continue
        if upper.startswith("BEGIN:"):
            sub_component = upper[6:]
            continue
        if upper.startswith("END:"):
            sub_component = None
            continue
        parsed = _parse_property(stripped)
        if not parsed:
            continue
        name, params, value = parsed
        if params.get("ENCODING", "").upper() == "QUOTED-PRINTABLE":
            try:
                value = quopri.decodestring(value.encode("utf-8")).decode(
                    "utf-8", errors="replace")
            except Exception:
                pass
        target = alarm_props if sub_component == "VALARM" and alarm_props is not None else current
        target.setdefault(name, []).append((value, params))

    raw_events = []
    for index, properties in enumerate(properties_list):
        event = _build_event(properties, index, warnings)
        if event:
            raw_events.append(event)

    expanded = []
    for event in raw_events:
        if event.get("recurrence_id"):
            copy = dict(event)
            copy["uid"] = f"{event['uid']}#{event['recurrence_id'].replace('-', '')}"
            copy["date"] = event["recurrence_id"]
            expanded.append(copy)
        else:
            expanded.extend(_expand_one(event, warnings))

    deduped = {}
    for event in expanded:
        deduped[event["uid"]] = event
    events = sorted(deduped.values(), key=lambda value: (value["date"], value["start"]))
    return {"events": events, "warnings": warnings,
            "calendar_name": _calendar_name(str(text))}


def _calendar_name(text):
    for line in _unfold(text):
        if line.upper().startswith("X-WR-CALNAME:"):
            return unescape_text(line.split(":", 1)[1]).strip()
    return ""


# ---------------------------------------------------------------------------
# abonnement local (Calendrier macOS)
# ---------------------------------------------------------------------------
class CalendarFeed:
    """Publie le planning sur 127.0.0.1 pour un abonnement Calendrier.

    Apple Calendrier ne sait pas s'abonner à un fichier posé dans un dossier :
    il lui faut une adresse. Ce petit serveur, limité à la boucle locale et à
    un jeton secret, renvoie l'iCalendar à jour à chaque requête ; Calendrier
    l'actualise ensuite tout seul. Rien ne sort de l'ordinateur.
    """

    def __init__(self, builder, token=None):
        self._builder = builder
        self.token = str(token or secrets.token_urlsafe(18)).strip("/")
        self.httpd = None
        self.thread = None
        self.port = 0
        self.error = ""

    def start(self, port=0):
        """Démarre le serveur ; lève OSError si le port demandé est occupé."""
        if self.httpd is not None:
            return self
        feed = self
        token = self.token

        class Handler(http.server.BaseHTTPRequestHandler):
            server_version = "GestionPlus"
            sys_version = ""

            def log_message(self, *args):
                pass

            def _serve(self, head_only=False):
                path = urllib.parse.urlsplit(self.path).path
                allowed = {
                    f"/{token}/planning.ics",
                    f"/{token}/gestion-plus.ics",
                    f"/{token}.ics",
                }
                if path not in allowed:
                    self.send_error(404)
                    return
                try:
                    text = feed._builder() or ""
                    body = text.encode("utf-8")
                except Exception:
                    self.send_error(503, "Planning indisponible")
                    return
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "text/calendar; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "no-store, max-age=0")
                    self.send_header("Content-Disposition",
                                     'inline; filename="gestion-plus-planning.ics"')
                    self.send_header("Connection", "close")
                    self.end_headers()
                    if not head_only:
                        self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError, OSError):
                    return

            def do_GET(self):
                self._serve(False)

            def do_HEAD(self):
                self._serve(True)

        class Server(http.server.ThreadingHTTPServer):
            daemon_threads = True
            allow_reuse_address = True

        try:
            self.httpd = Server(("127.0.0.1", int(port or 0)), Handler)
        except OSError as exc:
            self.error = str(exc)
            self.httpd = None
            raise
        self.port = int(self.httpd.server_address[1])
        self.thread = threading.Thread(target=self.httpd.serve_forever,
                                       name="gestion-plus-calendar", daemon=True)
        self.thread.start()
        return self

    def stop(self):
        httpd, thread = self.httpd, self.thread
        self.httpd = None
        self.thread = None
        self.port = 0
        try:
            if httpd is not None:
                httpd.shutdown()
                httpd.server_close()
        except Exception:
            pass
        try:
            if thread is not None:
                thread.join(timeout=2)
        except Exception:
            pass

    @property
    def running(self):
        return self.httpd is not None

    @property
    def path(self):
        return f"/{self.token}/planning.ics"

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}{self.path}" if self.running else ""

    @property
    def webcal_url(self):
        return (f"webcal://127.0.0.1:{self.port}{self.path}"
                if self.running else "")


# ---------------------------------------------------------------------------
# Google Agenda / Outlook
# ---------------------------------------------------------------------------
def google_csv(events):
    """CSV d'import Google Agenda (également accepté par Outlook)."""
    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow(["Subject", "Start Date", "Start Time", "End Date", "End Time",
                     "All Day Event", "Description", "Location", "Private"])
    for event in events or []:
        try:
            day = dt.date.fromisoformat(event["date"])
        except (KeyError, ValueError):
            continue
        details = event.get("description") or ""
        if event.get("number"):
            details = f"{details}\nGestion Plus : {event['number']}".strip()
        writer.writerow([
            event.get("summary") or "Session Gestion Plus",
            day.strftime("%m/%d/%Y"),
            _google_clock(event.get("start", "")),
            day.strftime("%m/%d/%Y"),
            _google_clock(event.get("end", "")),
            "True" if event.get("all_day") else "False",
            details,
            event.get("location") or "",
            "False",
        ])
    return output.getvalue()


def _google_clock(clock):
    minutes = _clock_minutes(clock)
    if minutes is None:
        return ""
    hour, minute = divmod(minutes, 60)
    suffix = "AM" if hour < 12 else "PM"
    display = hour % 12 or 12
    return f"{display:02d}:{minute:02d} {suffix}"


def google_template_url(event):
    """Lien « Ajouter à Google Agenda » pré-rempli, sans connexion."""
    day = dt.date.fromisoformat(event["date"])
    start = paris_to_utc(day, event["start"])
    end = paris_to_utc(day, event["end"])
    text = event.get("summary") or "Session Gestion Plus"
    details = event.get("description") or ""
    if event.get("number"):
        details = f"{details}\nGestion Plus : {event['number']}".strip()
    query = urllib.parse.urlencode({
        "action": "TEMPLATE",
        "text": text,
        "dates": f"{_utc_stamp(start)}/{_utc_stamp(end)}",
        "details": details,
        "location": event.get("location") or "",
        "ctz": TIMEZONE,
    }, quote_via=urllib.parse.quote)
    return f"{GOOGLE_TEMPLATE}?{query}"


def google_html(events, calendar_name="Gestion Plus — Planification"):
    """Page autonome avec un bouton « Ajouter » par session."""
    rows = []
    for event in events or []:
        try:
            day = dt.date.fromisoformat(event["date"])
        except (KeyError, ValueError):
            continue
        start = event.get("start", "")
        end = event.get("end", "")
        status = event.get("stable_status") or event.get("status") or ""
        description = html.escape(event.get("description") or "").replace("\n", "<br>")
        rows.append(f"""
        <article class="event">
          <div class="when"><b>{day.day:02d} {_MONTHS[day.month - 1]} {day.year}</b>
            <span>{html.escape(start)} – {html.escape(end)}</span></div>
          <div class="body">
            <h2>{html.escape(event.get('summary') or 'Session Gestion Plus')}</h2>
            <p class="meta">{html.escape(status)}
              · {html.escape(event.get('client_name') or event.get('client_id') or '')}
              · {html.escape(event.get('item_name') or event.get('item_id') or '')}</p>
            <p>{description}</p>
            <a class="button" target="_blank" rel="noreferrer"
               href="{html.escape(google_template_url(event), quote=True)}">Ajouter à Google Agenda</a>
          </div>
        </article>""")
    return f"""<!DOCTYPE html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(calendar_name)} — Google Agenda</title>
<style>
:root {{ color-scheme: light; }}
* {{ box-sizing: border-box; }}
body {{ margin: 0; background: #F2F5F9; color: #1D2B3A;
  font-family: "Segoe UI", Arial, sans-serif; }}
header {{ background: #14263D; color: #fff; padding: 26px 34px; }}
header h1 {{ margin: 0; font-size: 24px; letter-spacing: .2px; }}
header p {{ margin: 7px 0 0; color: #B9C9D9; font-size: 14px; }}
main {{ max-width: 860px; margin: 26px auto 50px; padding: 0 18px; }}
.event {{ display: flex; gap: 20px; background: #fff; border: 1px solid #DCE3EB;
  border-left: 5px solid #F5821F; border-radius: 10px; padding: 18px;
  margin-bottom: 14px; box-shadow: 0 3px 10px rgba(20,38,61,.05); }}
.when {{ min-width: 132px; color: #14263D; font-size: 15px; line-height: 1.5; }}
.when span {{ display: block; color: #6F7F91; font-size: 13px; }}
.body {{ flex: 1; }}
.body h2 {{ margin: 0 0 5px; font-size: 17px; color: #14263D; }}
.body p {{ margin: 4px 0 9px; color: #405063; font-size: 14px; line-height: 1.45; }}
.meta {{ color: #6F7F91 !important; font-size: 12.5px !important; }}
.button {{ display: inline-block; background: #2F6FED; color: #fff; text-decoration: none;
  border-radius: 6px; padding: 8px 13px; font-size: 13px; font-weight: 600; }}
.button:hover {{ background: #1D5BD4; }}
.note {{ background: #FFF6DF; border: 1px solid #F0DDA9; color: #6B4B0B;
  padding: 12px 15px; border-radius: 8px; font-size: 13.5px; margin-bottom: 18px; }}
footer {{ color: #6F7F91; text-align: center; font-size: 12px; margin: 30px 0; }}
</style></head><body>
<header><h1>{html.escape(calendar_name)}</h1>
<p>Choisissez une session, puis ajoutez-la à votre Google Agenda en un clic.</p></header>
<main>
<div class="note">Cette page ne se connecte à aucun compte : chaque bouton ouvre
Google Agenda avec l'événement déjà rempli. Pour une synchronisation automatique,
utilisez le fichier iCalendar (.ics) dans Google Agenda → Paramètres → Importer et exporter.</div>
{''.join(rows) or '<p>Aucun créneau à afficher.</p>'}
<footer>Gestion Plus · généré localement · aucune donnée envoyée</footer>
</main></body></html>
"""
