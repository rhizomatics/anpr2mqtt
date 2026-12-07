import datetime as dt
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import structlog
import tzlocal

from anpr2mqtt.normalizers import Normalizer, fuzzy_match
from anpr2mqtt.settings import (
    Target,
    TargetSettings,
    TrackerSettings,
    is_valid_name,
    is_valid_target_id,
)

log = structlog.get_logger()


@dataclass
class Sighting:
    target: Target
    uncorrected: str | None = None
    ignore: bool = False
    previous_sightings: list[str] | None = None

    def as_dict(self) -> dict[str, Any]:
        result = self.target.as_dict()
        result.update({"orig_target": self.uncorrected, "ignore": self.ignore})
        return result


class Tracker:
    def __init__(
        self,
        target_type: str,
        tracker_config: TrackerSettings,
        region: str | None = None,
        target_config: TargetSettings | None = None,
        auto_match_tolerance: int = 0,
    ) -> None:
        self.target_type: str = target_type
        self.tracker_config: TrackerSettings = tracker_config
        self.entities: dict[str, list[Target]] = {}
        self.ids: dict[str, Target] = {}
        self._target_config: TargetSettings | None = None
        self.target_config = target_config
        self.auto_match_tolerance = auto_match_tolerance
        self.region: str | None = region
        self.normalizer: Normalizer | None = None
        if region and target_type:
            self.normalizer = Normalizer(target_type=target_type, region=region)

    @property
    def target_config(self) -> TargetSettings | None:
        return self._target_config

    @target_config.setter
    def target_config(self, value: TargetSettings | None) -> None:
        self._target_config = value
        self.ids = {}
        self.entities = {}
        if value:
            for target_group in value.groups:
                for target in target_group.members:
                    self.ids[target.id] = target
                    entity_id: str | None = target.entity_id
                    if entity_id is not None:
                        self.entities.setdefault(entity_id, [])
                        self.entities[entity_id].append(target)

    def _target_file(self, target_id: str, target_type: str) -> Path | None:
        """Sighting history file, or None for a target or type that can't safely name one (a forged message)"""
        if not is_valid_target_id(target_id) or not is_valid_name(target_type):
            log.warning("Not tracking sightings of %r, not a valid %s", target_id, target_type)
            return None
        data_dir: Path = self.tracker_config.data_dir.resolve()
        target_file: Path = (data_dir / target_type / f"{target_id}.json").resolve()
        if not target_file.is_relative_to(data_dir):
            log.warning("Not tracking sightings of %r, outside %s", target_id, data_dir)
            return None
        target_file.parent.mkdir(exist_ok=True)
        return target_file

    def history(self, target_id: str, target_type: str) -> list[str]:
        target_id = target_id or "UNKNOWN"
        target_file: Path | None = self._target_file(target_id, target_type)
        if target_file is None:
            return []

        try:
            if target_file.exists():
                with target_file.open("r") as f:
                    return cast("list[str]", json.load(f))

        except Exception as e:
            log.exception("Failed to find sightings for %s:%s", target_id, e)
        return []

    def record(self, target: str, target_type: str, event_dt: dt.datetime | None) -> dict[str, Any]:
        target = target or "UNKNOWN"
        target_file: Path | None = self._target_file(target, target_type)
        if target_file is None:
            return {**compute_time_analysis([], event_dt), "is_new_visit": True}
        sightings = self.history(target, target_type)
        time_analysis: dict[str, Any] = {}
        try:
            time_analysis = compute_time_analysis(sightings, event_dt)
            min_gap = self.tracker_config.min_visit_gap_seconds
            if min_gap > 0 and sightings:
                try:
                    last_ts = dt.datetime.fromisoformat(sightings[-1])
                    current_ts = event_dt if event_dt is not None else dt.datetime.now(tz=tzlocal.get_localzone())
                    if last_ts.tzinfo is None:
                        last_ts = last_ts.replace(tzinfo=tzlocal.get_localzone())
                    if current_ts.tzinfo is None:
                        current_ts = current_ts.replace(tzinfo=tzlocal.get_localzone())
                    elapsed = (current_ts - last_ts).total_seconds()
                    if 0 <= elapsed < min_gap:
                        log.info("Visit gap: %s seen %.1fs ago (gap=%ds), not recording", target, elapsed, min_gap)
                        time_analysis["is_new_visit"] = False
                        return time_analysis
                except Exception as gap_err:
                    log.warning("Visit gap check failed for %s: %s", target, gap_err)
            sightings.append(
                event_dt.isoformat() if event_dt else dt.datetime.now(tz=tzlocal.get_localzone()).isoformat()
            )
            with target_file.open("w") as f:
                json.dump(sightings, f)
            time_analysis["is_new_visit"] = True
        except Exception as e:
            log.exception("Failed to record sightings for %s:%s", target, e)
        return time_analysis

    def find(self, target_id: str) -> Sighting:
        result: Sighting = Sighting(
            target=Target(id=target_id, target_type=self.target_type, priority="high", lookup=True),
            uncorrected=target_id,
        )
        if not target_id or self.target_config is None:
            # empty dict to make home assistant template logic easier
            return result

        if self.normalizer:
            normalised = self.normalizer.normalize(target_id)
            if normalised:
                log.info("%s %s normalised %s -> %s", self.region, self.target_type, target_id, normalised)
                target_id = normalised
                result.target.id = normalised

        lookup_id = target_id
        for corrected_target, patterns in self.target_config.correction.items():
            if any(re.match(pat, target_id) for pat in patterns) and corrected_target != target_id:
                result.target.id = corrected_target
                lookup_id = corrected_target
                log.info("Corrected target %s -> %s", target_id, lookup_id)
                break
        if lookup_id == target_id:
            for registered_target in self.ids.values():
                if any(re.match(pat, target_id) for pat in registered_target.correction):
                    lookup_id = registered_target.id
                    result.target.id = registered_target.id
                    log.info("Corrected target %s -> %s (per-target)", target_id, lookup_id)
                    break
        for pat in self.target_config.ignore:
            if re.match(pat, target_id):
                log.info("Ignoring %s matching ignore pattern %s", target_id, pat)
                result.ignore = True
                result.target.priority = "low"
                if result.target.group is None:  # not yet found in registered lists
                    result.target.description = "Ignored"
                break
        max_dist = self.auto_match_tolerance
        target: Target | None = None
        registered_match: str | None = (
            lookup_id
            if lookup_id in self.ids
            else (fuzzy_match(lookup_id, max_dist, list(self.ids.keys())) if max_dist > 0 else None)
        )
        if registered_match:
            target = self.ids[registered_match]

        if target:
            if registered_match != lookup_id:
                log.info("Fuzzy-matched %s to registered plate %s", lookup_id, registered_match)
            result.target = target
        return result


def compute_time_analysis(sightings: list[str], current_dt: dt.datetime | None = None) -> dict[str, Any]:
    """Derive visit history and time-of-day statistics from previous sightings.

    Called before the current visit is appended, so all counts/times reflect prior history only.

    Returns a dict with:
      - previous_sightings: int — number of times seen before the current visit
      - last_seen: ISO datetime string of the most recent prior sighting, or None
      - hourly_counts: dict[int,int] of 24 ints, index = hour (0-23)
      - earliest_time: "HH:MM:SS" of the earliest time-of-day previously seen, or None
      - latest_time:   "HH:MM:SS" of the latest time-of-day previously seen, or None
      - within_time_range: bool — current time falls within [earliest, latest], or None if no history
    """
    hourly_counts: dict[int, int] = {}
    times: list[dt.time] = []
    last_seen: str | None = sightings[-1] if sightings else None
    for s in sightings:
        try:
            ts: dt.datetime = dt.datetime.fromisoformat(s)
            hourly_counts.setdefault(ts.hour, 0)
            hourly_counts[ts.hour] += 1
            times.append(ts.replace(tzinfo=None).time())
        except Exception as e:
            log.warning("Skipping unparsable sighting timestamp %r: %s", s, e)

    earliest = min(times) if times else None
    latest = max(times) if times else None

    result = {
        "previous_sightings": len(sightings),
        "last_seen": last_seen,
        "hourly_counts": hourly_counts,
        "earliest_time": earliest.isoformat() if earliest else None,
        "latest_time": latest.isoformat() if latest else None,
    }
    if current_dt is not None:
        if earliest is not None and latest is not None:
            current_t = current_dt.replace(tzinfo=None).time()
            result["within_time_range"] = earliest <= current_t <= latest
        else:
            result["within_time_range"] = None

    return result
