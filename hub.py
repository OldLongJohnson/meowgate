"""Hub for Meowgate integration."""

from __future__ import annotations

import asyncio
import logging
import math
import statistics
from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_change
from homeassistant.helpers.storage import Store

from .const import (
    CONF_CATS,
    CONF_DOOR_SENSOR,
    CONF_MIN_DURATION,
    CONF_MAX_DURATION,
    DEFAULT_MAX_DURATION_MS,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

class MeowgateLogHandler(logging.Handler):
    """Memory log handler for Meowgate."""

    def __init__(self, capacity: int = 1000):
        super().__init__()
        self.capacity = capacity
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)
        if len(self.records) > self.capacity:
            self.records.pop(0)

    def get_logs(self) -> list[dict]:
        return [
            {
                "time": datetime.fromtimestamp(r.created).isoformat(),
                "level": r.levelname,
                "message": self.format(r),
                "module": r.module,
            }
            for r in self.records
        ]

STORAGE_VERSION = 1
STORAGE_KEY = f"{DOMAIN}_data"

MATCH_TOLERANCE_MIN_MS = 1500
MAX_HISTORY_ITEMS = 50

def _calculate_median(durations: list[int]) -> float | None:
    if not durations:
        return None
    return statistics.median(durations)

def _calculate_tolerance(durations: list[int]) -> float:
    if not durations or len(durations) < 2:
        return MATCH_TOLERANCE_MIN_MS
    std = statistics.stdev(durations)
    return max(MATCH_TOLERANCE_MIN_MS, std * 2.5)

class MeowgateHub:
    """Represent a Meowgate hub."""

    def __init__(self, hass: HomeAssistant, config_entry: ConfigEntry) -> None:
        self.hass = hass
        self.config_entry = config_entry

        self._door_sensor_entity_id: str = config_entry.data[CONF_DOOR_SENSOR]
        self._min_duration_ms: int = config_entry.data.get(CONF_MIN_DURATION, 500)
        self._max_duration_ms: int = config_entry.data.get(CONF_MAX_DURATION, DEFAULT_MAX_DURATION_MS)
        self._cats_config: list[str] = config_entry.data[CONF_CATS]

        self._door_open_start_time: datetime | None = None
        self._door_state_unsub = None
        self._optimization_unsub = None
        self._last_door_event: dict | None = None

        self._data: dict[str, dict] = {}
        self._events: list[dict] = []
        self._store = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._data_lock = asyncio.Lock()

        self.update_signal = f"{DOMAIN}_{config_entry.entry_id}_update"

        self._debug_mode = config_entry.data.get("debug_mode", False)
        self._log_handler = MeowgateLogHandler()
        self._log_handler.setFormatter(logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s'))
        
        if self._debug_mode:
            _LOGGER.addHandler(self._log_handler)
            _LOGGER.setLevel(logging.DEBUG)

    def get_debug_logs(self) -> list[dict]:
        return self._log_handler.get_logs()

    async def async_load_data(self) -> None:
        async with self._data_lock:
            stored_data = await self._store.async_load()
            if stored_data:
                # Support migrating from old data format
                if "cats" in stored_data:
                    self._data = stored_data["cats"]
                    self._events = stored_data.get("events", [])
                else:
                    self._data = stored_data
                    self._events = []
            
            cats_to_remove = [c for c in self._data if c not in self._cats_config]
            for c in cats_to_remove:
                del self._data[c]
                
            for cat_name in self._cats_config:
                if cat_name not in self._data:
                    self._data[cat_name] = {
                        "in_durations": [],
                        "out_durations": [],
                        "state": "unknown",
                        "passes_today": 0,
                        "last_state_change": None,
                        "inside_sessions": [],
                        "outside_sessions": [],
                        "total_inside_time_today": 0,
                        "total_outside_time_today": 0,
                        "last_reset_date": datetime.now().date().isoformat(),
                    }
                else:
                    cd = self._data[cat_name]
                    cd.setdefault("last_state_change", None)
                    cd.setdefault("inside_sessions", [])
                    cd.setdefault("outside_sessions", [])
                    cd.setdefault("total_inside_time_today", 0)
                    cd.setdefault("total_outside_time_today", 0)
                    cd.setdefault("last_reset_date", datetime.now().date().isoformat())

    async def async_save_data(self) -> None:
        async with self._data_lock:
            await self._store.async_save({
                "cats": self._data,
                "events": self._events[-100:]
            })

    async def async_start(self) -> None:
        await self.async_load_data()
        self._door_state_unsub = async_track_state_change_event(
            self.hass,
            self._door_sensor_entity_id,
            self._async_door_state_listener,
        )
        self._optimization_unsub = async_track_time_change(
            self.hass,
            self._async_nightly_optimization,
            hour=3, minute=0, second=0
        )

    async def async_stop(self) -> None:
        if self._door_state_unsub:
            self._door_state_unsub()
            self._door_state_unsub = None
        if self._optimization_unsub:
            self._optimization_unsub()
            self._optimization_unsub = None

    def notify_update(self) -> None:
        async_dispatcher_send(self.hass, self.update_signal)

    async def _async_nightly_optimization(self, now: datetime) -> None:
        """Nightly routine to clean up and optimize learned data."""
        _LOGGER.info("Running nightly Meowgate data optimization.")
        changed = False
        async with self._data_lock:
            for cat_name, cat_data in self._data.items():
                for key in ["in_durations", "out_durations"]:
                    durations = cat_data.get(key, [])
                    if len(durations) > 5:
                        median = statistics.median(durations)
                        std = statistics.stdev(durations) if len(durations) > 1 else 0
                        # Filter outliers beyond 2.0 std devs
                        if std > 0:
                            filtered = [d for d in durations if abs(d - median) <= std * 2.0]
                            if len(filtered) < len(durations):
                                _LOGGER.info("Optimization: Removed %s outlier(s) for %s (%s).", 
                                             len(durations) - len(filtered), cat_name, key)
                                cat_data[key] = filtered
                                changed = True
            
            # Clean up ancient unassigned events older than 7 days
            cutoff = datetime.now() - timedelta(days=7)
            events_to_keep = []
            for e in self._events:
                try:
                    ts = datetime.fromisoformat(e["timestamp"])
                    if ts > cutoff or e.get("cat_name") is not None:
                        events_to_keep.append(e)
                except ValueError:
                    events_to_keep.append(e)
            
            if len(events_to_keep) < len(self._events):
                self._events = events_to_keep
                changed = True

        if changed:
            await self.async_save_data()
            self.notify_update()

    async def _async_door_state_listener(self, event) -> None:
        new_state: State | None = event.data.get("new_state")
        old_state: State | None = event.data.get("old_state")

        if new_state is None:
            return

        if new_state.state == "on" and (old_state is None or old_state.state == "off"):
            self._door_open_start_time = datetime.now()
        elif new_state.state == "off" and old_state and old_state.state == "on":
            if self._door_open_start_time:
                duration = datetime.now() - self._door_open_start_time
                duration_ms = int(duration.total_seconds() * 1000)

                if self._min_duration_ms <= duration_ms <= self._max_duration_ms:
                    await self._process_door_event(duration_ms)
                elif duration_ms > self._max_duration_ms:
                    _LOGGER.info("Door open duration (%sms) exceeded maximum (%sms). Ignoring.", duration_ms, self._max_duration_ms)
                    self._add_event(None, None, duration_ms, auto_detected=False, message="Door held open (ignored)")
                    self.notify_update()

                self._door_open_start_time = None

    def _reset_daily_stats_if_needed(self, cat_data: dict, current_date_iso: str) -> None:
        if cat_data.get("last_reset_date") != current_date_iso:
            cat_data["passes_today"] = 0
            cat_data["total_inside_time_today"] = 0
            cat_data["total_outside_time_today"] = 0
            cat_data["last_reset_date"] = current_date_iso

    def _calc_gaussian_prob(self, val: float, median: float | None, std: float) -> float:
        if median is None:
            return 0.000001
        std = max(std, MATCH_TOLERANCE_MIN_MS / 2.5)
        variance = std ** 2
        return math.exp(-0.5 * ((val - median) ** 2) / variance) / std

    async def _process_door_event(self, duration_ms: int) -> None:
        best_match = {"cat_names": [], "score": 0.0, "direction": None, "tolerance_met": False}
        
        # 1. Single Cat Pass Probabilities
        for cat_name, cat_data in self._data.items():
            current_state = cat_data.get("state", "unknown")

            # P(Direction | State)
            p_dir_in = 0.5 if current_state == "unknown" else (0.1 if current_state == "inside" else 0.9)
            p_dir_out = 0.5 if current_state == "unknown" else (0.9 if current_state == "inside" else 0.1)

            # IN Score
            avg_in = _calculate_median(cat_data["in_durations"])
            std_in = statistics.stdev(cat_data["in_durations"]) if len(cat_data["in_durations"]) > 1 else MATCH_TOLERANCE_MIN_MS / 2.5
            prob_in = self._calc_gaussian_prob(duration_ms, avg_in, std_in) * p_dir_in
            
            if prob_in > best_match["score"]:
                best_match = {"cat_names": [cat_name], "score": prob_in, "direction": "in", "tolerance_met": True}

            # OUT Score
            avg_out = _calculate_median(cat_data["out_durations"])
            std_out = statistics.stdev(cat_data["out_durations"]) if len(cat_data["out_durations"]) > 1 else MATCH_TOLERANCE_MIN_MS / 2.5
            prob_out = self._calc_gaussian_prob(duration_ms, avg_out, std_out) * p_dir_out

            if prob_out > best_match["score"]:
                best_match = {"cat_names": [cat_name], "score": prob_out, "direction": "out", "tolerance_met": True}

        # Threshold for single cat detection (rough heuristic based on gaussian peak)
        SINGLE_CAT_THRESHOLD = 0.00005 

        if best_match["score"] < SINGLE_CAT_THRESHOLD:
            _LOGGER.debug("No cat matched well enough (score: %s < %s)", best_match["score"], SINGLE_CAT_THRESHOLD)

        if best_match["cat_names"] and best_match["score"] >= SINGLE_CAT_THRESHOLD:
            direction = best_match["direction"]
            winner_cat = best_match["cat_names"][0]
            self._last_door_event = {"duration_ms": duration_ms, "assigned_to": winner_cat, "direction": direction}
            await self.assign_pass(winner_cat, direction, duration_ms, auto_detected=True)
        else:
            self._last_door_event = {"duration_ms": duration_ms, "assigned_to": None, "direction": None}
            event_id = self._add_event(None, None, duration_ms, auto_detected=False, message="Unassigned door event")
            self._last_door_event["id"] = event_id
            self.notify_update()

    def _add_event(self, cat_name, direction, duration_ms, auto_detected, message="", event_id=None):
        if event_id is None:
            event_id = f"evt_{int(datetime.now().timestamp() * 1000)}"
        event = {
            "id": event_id,
            "timestamp": datetime.now().isoformat(),
            "cat_name": cat_name,
            "direction": direction,
            "duration_ms": duration_ms,
            "auto_detected": auto_detected,
            "message": message
        }
        self._events.append(event)
        self._events = self._events[-100:]
        return event_id

    def _cleanup_old_unassigned_events(self) -> None:
        now = datetime.now()
        to_keep = []
        changed = False
        for e in self._events:
            if e.get("cat_name") is None:
                try:
                    ts = datetime.fromisoformat(e["timestamp"])
                    if (now - ts).total_seconds() > 8 * 3600:
                        changed = True
                        continue
                except ValueError:
                    pass
            to_keep.append(e)
        if changed:
            self._events = to_keep

    def get_unassigned_events(self) -> list[dict]:
        self._cleanup_old_unassigned_events()
        return [e for e in self._events if e.get("cat_name") is None]

    async def assign_unassigned_event(self, event_id: str, cat_name: str, direction: str) -> None:
        event = next((e for e in self._events if e.get("id") == event_id), None)
        if not event or event.get("cat_name") is not None:
            return

        duration_ms = event["duration_ms"]
        
        # Remove the unassigned event, as assign_pass will add a new one or we can just update it
        self._events = [e for e in self._events if e.get("id") != event_id]

        await self.assign_pass(cat_name, direction, duration_ms, auto_detected=False)

    async def set_cat_state(self, cat_name: str, state: str) -> None:
        if cat_name in self._data:
            self._data[cat_name]["state"] = state
            self._data[cat_name]["last_state_change"] = datetime.now().isoformat()
            await self.async_save_data()
            self.notify_update()

    async def reset_cat_data(self, cat_name: str) -> None:
        if cat_name in self._data:
            self._data[cat_name] = {
                "in_durations": [],
                "out_durations": [],
                "state": "unknown",
                "passes_today": 0,
                "last_state_change": None,
                "inside_sessions": [],
                "outside_sessions": [],
                "total_inside_time_today": 0,
                "total_outside_time_today": 0,
                "last_reset_date": datetime.now().date().isoformat(),
            }
            await self.async_save_data()
            self.notify_update()

    async def _undo_pass(self, cat_name: str, direction: str, duration_ms: int) -> None:
        """Undo a previously assigned pass if reassigned."""
        if cat_name in self._data:
            cd = self._data[cat_name]
            if direction == "in":
                if cd["in_durations"] and cd["in_durations"][-1] == duration_ms:
                    cd["in_durations"].pop()
                cd["state"] = "outside"
            elif direction == "out":
                if cd["out_durations"] and cd["out_durations"][-1] == duration_ms:
                    cd["out_durations"].pop()
                cd["state"] = "inside"
            
            if cd["passes_today"] > 0:
                cd["passes_today"] -= 1
                
            self._add_event(cat_name, direction, duration_ms, auto_detected=False, message="Event assignment reverted")

    async def assign_pass(
        self,
        cat_name: str,
        direction: str,
        duration_ms: int | None = None,
        auto_detected: bool = False,
    ) -> None:
        if not auto_detected and duration_ms is None:
            unassigned = self.get_unassigned_events()
            if unassigned:
                last_unassigned = unassigned[-1]
                duration_ms = last_unassigned["duration_ms"]
                event_id = last_unassigned["id"]
                self._events = [e for e in self._events if e.get("id") != event_id]
            else:
                if not self._last_door_event:
                    _LOGGER.warning("No recent door event to assign.")
                    return
                duration_ms = self._last_door_event["duration_ms"]

                wrong_cat = self._last_door_event.get("assigned_to")
                wrong_dir = self._last_door_event.get("direction")
                if wrong_cat:
                    if wrong_cat != cat_name or wrong_dir != direction:
                        await self._undo_pass(wrong_cat, wrong_dir, duration_ms)
                else:
                    event_id = self._last_door_event.get("id")
                    if event_id:
                        self._events = [e for e in self._events if e.get("id") != event_id]

                self._last_door_event["assigned_to"] = cat_name
                self._last_door_event["direction"] = direction

        if not duration_ms:
            return

        if cat_name in self._data:
            now = datetime.now()
            current_date_iso = now.date().isoformat()
            cd = self._data[cat_name]
            
            self._reset_daily_stats_if_needed(cd, current_date_iso)

            last_change = cd.get("last_state_change")
            if last_change:
                try:
                    last_time = datetime.fromisoformat(last_change)
                    session_duration = (now - last_time).total_seconds()
                    
                    if cd["state"] == "inside":
                        cd["inside_sessions"].append(session_duration)
                        cd["inside_sessions"] = cd["inside_sessions"][-50:]
                        if cd.get("last_reset_date") == last_time.date().isoformat():
                            cd["total_inside_time_today"] += session_duration
                    elif cd["state"] == "outside":
                        cd["outside_sessions"].append(session_duration)
                        cd["outside_sessions"] = cd["outside_sessions"][-50:]
                        if cd.get("last_reset_date") == last_time.date().isoformat():
                            cd["total_outside_time_today"] += session_duration
                except ValueError:
                    pass

            if direction == "in":
                cd["in_durations"].append(duration_ms)
                cd["in_durations"] = cd["in_durations"][-MAX_HISTORY_ITEMS:]
                cd["state"] = "inside"
            elif direction == "out":
                cd["out_durations"].append(duration_ms)
                cd["out_durations"] = cd["out_durations"][-MAX_HISTORY_ITEMS:]
                cd["state"] = "outside"

            cd["passes_today"] += 1
            cd["last_state_change"] = now.isoformat()

            if not auto_detected:
                self._add_event(cat_name, direction, duration_ms, auto_detected, "Manually assigned pass")
            else:
                self._add_event(cat_name, direction, duration_ms, auto_detected, "Auto detected pass")

            await self.async_save_data()
            self.notify_update()

    def get_cat_data(self, cat_name: str) -> dict:
        now = datetime.now()
        current_date_iso = now.date().isoformat()
        
        cd = self._data.get(cat_name, {})
        if cd:
            res = dict(cd)
            self._reset_daily_stats_if_needed(res, current_date_iso)
            
            last_change = res.get("last_state_change")
            if last_change:
                try:
                    last_time = datetime.fromisoformat(last_change)
                    if last_time.date() == now.date():
                        ongoing = (now - last_time).total_seconds()
                        if res["state"] == "inside":
                            res["total_inside_time_today"] += ongoing
                        elif res["state"] == "outside":
                            res["total_outside_time_today"] += ongoing
                except ValueError:
                    pass
            return res
        return {}
        
    def get_events(self) -> list[dict]:
        self._cleanup_old_unassigned_events()
        return self._events
