from dataclasses import dataclass
from datetime import UTC, date, timedelta

from django.utils import timezone
from django.utils.crypto import salted_hmac

from planner.models import PersonalTask

from .calendar_items import dated_planner_items
from .models import GoogleCalendarConnection


ExportSource = GoogleCalendarConnection.Source


@dataclass(frozen=True)
class CalendarEvent:
    key: str
    title: str
    due_date: date
    description: str

    @property
    def end_date(self):
        return self.due_date + timedelta(days=1) if self.due_date < date.max else None


def calendar_events(user, source=ExportSource.ALL):
    for item in dated_planner_items(user):
        personal = isinstance(item, PersonalTask)
        category = ExportSource.PERSONAL if personal else ExportSource.COURSES
        if source not in {ExportSource.ALL, category}:
            continue
        description = "Personal assignment" if personal else item.get_item_type_display()
        if item.course:
            description = f"{item.course.code} - {description}"
        yield CalendarEvent(f"{category}-{item.pk}", item.title, item.due_date, description)


def escape_text(value):
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = "".join(char for char in value if char in "\n\t" or ord(char) >= 32 and ord(char) != 127)
    return value.replace("\\", "\\\\").replace("\n", "\\n").replace(";", "\\;").replace(",", "\\,")


def fold_line(line):
    chunks = []
    chunk = bytearray()
    for char in line:
        encoded = char.encode("utf-8")
        if len(chunk) + len(encoded) > 75:
            chunks.append(bytes(chunk))
            chunk = bytearray(b" ")
        chunk.extend(encoded)
    chunks.append(bytes(chunk))
    return b"\r\n".join(chunks)


def icalendar(events):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Spartan Planner//Assignments//EN", "CALSCALE:GREGORIAN"]
    stamp = timezone.now().astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    for event in events:
        uid = salted_hmac("spartan.calendar.uid", event.key, algorithm="sha256").hexdigest()
        lines += [
            "BEGIN:VEVENT",
            f"UID:{uid}@spartan-planner",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{event.due_date.isoformat().replace('-', '')}",
            f"SUMMARY:{escape_text(event.title)}",
            f"DESCRIPTION:{escape_text(event.description)}",
            "CLASS:PRIVATE",
        ]
        if event.end_date:
            lines.append(f"DTEND;VALUE=DATE:{event.end_date.isoformat().replace('-', '')}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return b"\r\n".join(map(fold_line, lines)) + b"\r\n"
