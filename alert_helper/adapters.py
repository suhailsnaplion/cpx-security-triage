"""Where alerts come from. Today: a CSV or JSON file.

To connect a live tool later, add another class with the same load() method.
Nothing else in the project needs to change.
"""

import csv
import io
import json
from pathlib import Path
from typing import Protocol

from pydantic import ValidationError

from alert_helper import config
from alert_helper.schemas import RawAlert

ID_COLUMNS = ("id", "alert_id")
SOURCE_COLUMNS = ("source", "tool")


class UploadError(Exception):
    """A problem with the file, explained in plain English for the user."""


class AlertSource(Protocol):
    def load(self) -> list[RawAlert]: ...


class FileSource:
    def __init__(self, path):
        self.path = Path(path)

    def load(self) -> list[RawAlert]:
        return parse_alerts(self.path.name, self.path.read_bytes())


def parse_alerts(filename: str, content: bytes) -> list[RawAlert]:
    """Read a CSV or JSON file. Any column names are fine: the collector works them out."""
    if len(content) > config.MAX_UPLOAD_BYTES:
        raise UploadError(f"The file is over the {config.MAX_UPLOAD_BYTES // 1000} KB limit.")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252", errors="replace")  # older Excel files

    kind = Path(filename).suffix.lower()
    if kind == ".csv":
        alerts = rows_to_alerts(read_csv(text), Path(filename).stem)
    elif kind == ".json":
        alerts = read_json(text, Path(filename).stem)
    else:
        raise UploadError("Please use a .csv or .json file.")

    if not alerts:
        raise UploadError("No alerts found in the file.")
    if len(alerts) > config.MAX_ALERTS_PER_UPLOAD:
        raise UploadError(
            f"The file has {len(alerts)} alerts. The limit is {config.MAX_ALERTS_PER_UPLOAD}."
        )
    for alert in alerts:
        check_size(alert)
    return alerts


def check_size(alert: RawAlert):
    if len(alert.model_dump_json()) > config.MAX_ALERT_CHARACTERS:
        raise UploadError(
            f"Alert {alert.id[:20]} is over {config.MAX_ALERT_CHARACTERS} characters. Shorten it."
        )


def read_csv(text):
    first_line = text.split("\n", 1)[0]
    delimiter = max(",;\t", key=first_line.count)  # Excel uses ; in some countries
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter)
        rows = [row for row in reader if any(row.values())]
    except csv.Error as error:
        raise UploadError(f"The CSV file could not be read: {error}.") from error
    for number, row in enumerate(rows, start=1):
        if None in row:
            raise UploadError(
                f"Alert {number} has more values than there are columns. "
                "Put quotes around text that contains commas."
            )
    return rows


def read_json(text, default_source):
    try:
        items = json.loads(text)
    except json.JSONDecodeError as error:
        raise UploadError(f"The JSON file is not valid (line {error.lineno}).") from error
    if not isinstance(items, list) or not all(isinstance(item, dict) for item in items):
        raise UploadError("The JSON file must be a list of alerts.")
    if items and all("payload" in item for item in items):
        try:
            return [RawAlert.model_validate(item) for item in items]
        except ValidationError as error:
            raise UploadError("Every alert needs an id, a source and a payload.") from error
    return rows_to_alerts(items, default_source)


def rows_to_alerts(rows, default_source):
    """Turn table rows into alerts. A missing id or source gets a sensible default."""
    alerts = []
    for number, row in enumerate(rows, start=1):
        row = {str(name).strip(): value for name, value in row.items()}
        alert_id = take(row, ID_COLUMNS) or f"ROW-{number:03d}"
        source = take(row, SOURCE_COLUMNS) or default_source
        if not row:
            raise UploadError("The file needs at least one column that describes the alert.")
        alerts.append(RawAlert(id=str(alert_id), source=str(source), payload=row))
    if len({alert.id for alert in alerts}) < len(alerts):
        raise UploadError("Two alerts share the same id. Every id must be different.")
    return alerts


def take(row, names):
    """Remove and return the first column whose name matches, ignoring upper and lower case."""
    for name in list(row):
        if name.lower() in names:
            return row.pop(name)
    return None
