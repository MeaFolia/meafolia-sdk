"""Offline scheduling example for MeaFolia. No account, storage or network."""
import json
from pathlib import Path


def find_slots(windows, duration_minutes):
    """Return the earliest interval shared by 2–8 windows in one UTC day."""
    if type(duration_minutes) is not int or not 1 <= duration_minutes <= 240:
        raise ValueError("duration_minutes must be an integer from 1 to 240")
    if type(windows) is not list or not 2 <= len(windows) <= 8:
        raise ValueError("provide two to eight windows")
    start, stop = 0, 1440
    for w in windows:
        if type(w) is not dict or set(w) != {"start_minute", "end_minute"}:
            raise ValueError("only minute offsets are accepted")
        a, b = w["start_minute"], w["end_minute"]
        if type(a) is not int or type(b) is not int or not 0 <= a < b <= 1440:
            raise ValueError("invalid interval")
        start, stop = max(start, a), min(stop, b)
    slot = None
    if start + duration_minutes <= stop:
        slot = {"start_minute": start, "end_minute": start + duration_minutes}
    return {"module": "schedule.find_slots", "version": "1.0.0", "slot": slot,
            "reason": "found" if slot else "no_overlap", "fee_minor": 0}


if __name__ == "__main__":
    demo = Path(__file__).with_name("request.json")
    value = json.loads(demo.read_text(encoding="utf-8"))
    print(json.dumps(find_slots(**value["input"])))
