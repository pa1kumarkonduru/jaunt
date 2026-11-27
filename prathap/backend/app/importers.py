"""CSV and GPX observation importers with shared validation."""
from io import StringIO
import csv
from xml.etree import ElementTree as ET
from fastapi import HTTPException
from .models import Observation

def observations_from_rows(rows):
    result = []
    errors = []
    for index, row in enumerate(rows, start=1):
        try:
            result.append(Observation(
                id=str(row.get('id') or index),
                latitude=float(row['latitude']),
                longitude=float(row['longitude']),
                timestamp=row.get('timestamp') or None,
                accuracy_m=float(row['accuracy_m']) if row.get('accuracy_m') else None,
                heading=float(row['heading']) if row.get('heading') else None,
            ))
        except (KeyError, ValueError, TypeError) as exc:
            errors.append({'row': index, 'error': str(exc)})
    if errors:
        raise HTTPException(422, {'message': 'Invalid GPS input', 'errors': errors})
    if not result:
        raise HTTPException(422, 'No observations found')
    return result

def parse_csv_bytes(raw: bytes) -> list[Observation]:
    text = raw.decode('utf-8-sig')
    return observations_from_rows(csv.DictReader(StringIO(text)))

def parse_gpx_bytes(raw: bytes) -> list[Observation]:
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise HTTPException(422, f'Invalid GPX XML: {exc}') from exc
    rows = []
    for i, node in enumerate(root.findall('.//{*}trkpt') + root.findall('.//{*}rtept'), 1):
        # GPX HDOP is dimensionless dilution of precision, not horizontal metres.
        rows.append({
            'id': str(i),
            'latitude': node.get('lat'),
            'longitude': node.get('lon'),
            'timestamp': node.findtext('{*}time'),
        })
    return observations_from_rows(rows)
