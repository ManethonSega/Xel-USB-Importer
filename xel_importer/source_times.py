"""Preparatory timestamp evidence for Run 22.5.

A native filesystem wall timestamp and a kernel-reported epoch timestamp are
not interchangeable. This module does not choose a filesystem's timezone or
precision, modify timestamps, infer integrity, or persist a manifest.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


@dataclass(frozen=True)
class WallTimeEvidence:
    wall: str
    zone: str | None
    status: Literal['unknown-zone', 'unique', 'ambiguous', 'nonexistent']
    epochs_ns: tuple[int, ...]


def wall_time_evidence(wall, *, zone=None):
    """Return all reversible instants for an explicitly selected timezone.

    Retain the local wall representation even when no instant is known.
    A DST ambiguity produces both candidates; neither is selected here.
    """
    if type(wall) is not datetime or wall.tzinfo is not None:
        raise ValueError('Expected an unzoned native wall timestamp')
    label = wall.isoformat()
    if zone is None:
        return WallTimeEvidence(label, None, 'unknown-zone', ())
    if type(zone) is not str or not 1 <= len(zone) <= 128:
        raise ValueError('Expected an explicit IANA timezone')
    try:
        selected = ZoneInfo(zone)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError('Explicit timezone unavailable') from exc
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    times = set()
    for fold in (0, 1):
        instant = wall.replace(tzinfo=selected, fold=fold).astimezone(timezone.utc)
        if instant.astimezone(selected).replace(tzinfo=None) == wall:
            delta = instant - epoch
            times.add(((delta.days * 86400 + delta.seconds) * 1000000 + delta.microseconds) * 1000)
    values = tuple(sorted(times))
    return WallTimeEvidence(label, zone, 'nonexistent' if not values else 'unique' if len(values) == 1 else 'ambiguous', values)


@dataclass(frozen=True)
class ReadbackEvidence:
    status: Literal['exact', 'within-measured-precision', 'different']
    delta_ns: int
    destination_quantum_ns: int | None


def compare_readback(requested_ns, observed_ns, *, destination_quantum_ns=None):
    """Describe metadata difference, never content verification.

    The caller may supply a measured, epoch-aligned destination time quantum.
    A value on that quantum within one tick is reported as a precision loss,
    not as exact equality. With no measurement, every difference is explicit.
    """
    if type(requested_ns) is not int or type(observed_ns) is not int:
        raise ValueError('Expected integer nanosecond timestamps')
    if destination_quantum_ns is not None and (type(destination_quantum_ns) is not int or destination_quantum_ns <= 0):
        raise ValueError('Invalid measured destination precision')
    delta = observed_ns - requested_ns
    if not delta:
        status = 'exact'
    elif (destination_quantum_ns is not None and observed_ns % destination_quantum_ns == 0
          and abs(delta) < destination_quantum_ns):
        status = 'within-measured-precision'
    else:
        status = 'different'
    return ReadbackEvidence(status, delta, destination_quantum_ns)
