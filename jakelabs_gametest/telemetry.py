"""Versioned gameplay observations in the existing session timeline."""

import csv
import json

SCHEMA_VERSION = 1
TIMELINE_EVENT = 'telemetry'


def encode_event(kind, fields):
    return json.dumps({'version': SCHEMA_VERSION, 'kind': kind, 'data': fields},
                      separators=(',', ':'), allow_nan=False)


def read_events(path):
    """Yield elapsed seconds and structured events from a session CSV."""
    with open(path, newline='', encoding='utf-8-sig') as timeline:
        for row in csv.DictReader(timeline):
            if row['event'] != TIMELINE_EVENT:
                continue
            event = json.loads(row['detail'])
            if event['version'] != SCHEMA_VERSION:
                raise ValueError(f'Unsupported telemetry version {event["version"]}')
            yield float(row['elapsed_seconds']), event
