from datetime import date, datetime, timezone
from typing import List, Tuple

from icalendar import Calendar, Event as ICalEvent
from sqlalchemy.orm import Session

from backend.models import Event


def export_events_to_ical(events: List[Event]) -> bytes:
    cal = Calendar()
    cal.add("prodid", "-//FECODAS//Calendrier Officiel WDSF & National//FR")
    cal.add("version", "2.0")
    cal.add("X-WR-CALNAME", "FECODAS — Danses Sportives RDC & WDSF")

    for ev in events:
        item = ICalEvent()
        item.add("uid", ev.external_uid or f"fecodas-event-{ev.id}@fecodas.cd")
        item.add("summary", f"[{ev.source}] {ev.title}")
        item.add("dtstart", ev.start_date)
        if ev.end_date:
            item.add("dtend", ev.end_date)
        item.add("location", f"{ev.location}, {ev.country}")
        desc = ev.description or ""
        if ev.disciplines_text:
            desc = f"Disciplines: {ev.disciplines_text}\n{desc}"
        if ev.fee_amount:
            desc += f"\nFrais d'inscription: {ev.fee_amount} {ev.currency}"
        item.add("description", desc.strip())
        cal.add_component(item)

    return cal.to_ical()


def _coerce_datetime(dt_val) -> datetime:
    if isinstance(dt_val, datetime):
        if dt_val.tzinfo is not None:
            return dt_val.astimezone(timezone.utc).replace(tzinfo=None)
        return dt_val
    if isinstance(dt_val, date):
        return datetime(dt_val.year, dt_val.month, dt_val.day, 9, 0, 0)
    return datetime.utcnow()


def import_ical_bytes(db: Session, raw_ics: bytes, source: str = "WDSF", created_by: int = None) -> Tuple[int, int]:
    """Parses an iCal (.ics) file/feed and upserts events into the database."""
    cal = Calendar.from_ical(raw_ics)
    created = 0
    updated = 0

    for component in cal.walk():
        if component.name != "VEVENT":
            continue
        summary = str(component.get("summary", "")).strip()
        if not summary:
            continue
        uid = str(component.get("uid", f"{source.lower()}-{abs(hash(summary))}")).strip()
        dtstart_prop = component.get("dtstart")
        if not dtstart_prop:
            continue
        start_dt = _coerce_datetime(dtstart_prop.dt)
        dtend_prop = component.get("dtend")
        end_dt = _coerce_datetime(dtend_prop.dt) if dtend_prop else None
        location = str(component.get("location", "International")).strip() or "International"
        description = str(component.get("description", "")).strip()

        existing = db.query(Event).filter(Event.external_uid == uid).first()
        if existing:
            existing.title = summary[:200]
            existing.start_date = start_dt
            existing.end_date = end_dt
            existing.location = location[:200]
            existing.description = description or existing.description
            updated += 1
        else:
            ev = Event(
                title=summary[:200],
                event_type="wdsf_international" if source.upper() == "WDSF" else "competition",
                source=source.upper(),
                external_uid=uid[:180],
                start_date=start_dt,
                end_date=end_dt,
                location=location[:200],
                country="International" if source.upper() == "WDSF" else "RDC",
                description=description,
                is_public=True,
                created_by=created_by,
            )
            db.add(ev)
            created += 1

    db.commit()
    return created, updated
