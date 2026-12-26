"""Physical extruder inventory and Moonraker-based maintenance accounting."""
import datetime
import json
import math
import os
import secrets
import threading
import time
import urllib.parse
import urllib.request

SLOTS = ("S1", "S2", "S3", "S4")
TASKS = ("feed_gear", "cooling_fan", "heatsink_fan")
DAY = 86400
WINDOW = 30 * DAY
PAGE_SIZE = 50
MAX_PAGES = 100


def moonraker(printer, path, **params):
    query = "?" + urllib.parse.urlencode(params) if params else ""
    request = urllib.request.Request(
        "http://" + printer + ":7125" + path + query,
        headers={"User-Agent": "FFZ Sync"})
    with urllib.request.urlopen(request, timeout=4) as response:
        return json.load(response)["result"]


def number(value):
    if isinstance(value, str):
        value = value.strip()
        if not __import__("re").fullmatch(r"[+]?(?:\d+(?:[.,]\d*)?|[.,]\d+)", value):
            return False
        value = float(value.replace(",", "."))
    return type(value) in (float, int) and math.isfinite(value) and value >= 0


def decimal_number(value):
    if isinstance(value, str):
        value = value.strip()
        if not __import__("re").fullmatch(r"[+]?(?:\d+(?:[.,]\d*)?|[.,]\d+)", value):
            raise ValueError("Enter a nonnegative number using a comma or period for decimals")
        value = float(value.replace(",", "."))
    if not number(value):
        raise ValueError("Enter a nonnegative number using a comma or period for decimals")
    return float(value)


def factory_intervals():
    return {"feed_gear": 3000, "load_thresholds": [5, 10],
            "cooling_fan": [9, 6, 3], "heatsink_fan": [9, 6, 3]}


def validate_intervals(values):
    if not isinstance(values, dict) or set(values) != set(factory_intervals()):
        raise ValueError("Invalid maintenance defaults")
    gear = decimal_number(values["feed_gear"])
    thresholds = values["load_thresholds"]
    if not isinstance(thresholds, list) or len(thresholds) != 2:
        raise ValueError("Enter two load thresholds")
    thresholds = [decimal_number(value) for value in thresholds]
    if not 0 < thresholds[0] < thresholds[1] <= 24:
        raise ValueError("Load thresholds must be increasing and within 24 hours")
    result = {"feed_gear": gear, "load_thresholds": thresholds}
    for task in ("cooling_fan", "heatsink_fan"):
        months = values[task]
        if not isinstance(months, list) or len(months) != 3 or not all(
                type(value) is int and 1 <= value <= 120 for value in months):
            raise ValueError("Enter three whole month intervals between 1 and 120")
        if not months[0] >= months[1] >= months[2]:
            raise ValueError("Higher usage must not increase the maintenance interval")
        result[task] = months
    return result


def effective_interval(data, task, service, activity):
    defaults = data.get("maintenance_defaults", factory_intervals())
    if service.get("interval") is not None:
        return service["interval"]
    if task == "feed_gear":
        return defaults[task]
    hours = activity.get("hours_per_day")
    if not number(hours):
        return None
    low, high = defaults["load_thresholds"]
    return defaults[task][0 if hours < low else 1 if hours < high else 2]


def fan_interval(hours_per_day):
    if hours_per_day < 5:
        return 9
    return 6 if hours_per_day < 10 else 3


def history(printer, since, before):
    seen = set()
    for page in range(MAX_PAGES):
        jobs = moonraker(printer, "/server/history/list", since=since, before=before,
                         order="asc", start=page * PAGE_SIZE, limit=PAGE_SIZE)["jobs"]
        for job in jobs:
            key = job.get("job_id")
            if not key or key in seen:
                raise ValueError("Moonraker history changed during pagination")
            seen.add(key)
            yield job
        if len(jobs) < PAGE_SIZE:
            return
    raise ValueError("Moonraker history exceeded the scan limit")


def recent_print_usage(printer, now):
    """Treat the window as unknown unless retained history reaches its start."""
    today = datetime.datetime.fromtimestamp(now).date()
    since = datetime.datetime.combine(today - datetime.timedelta(days=30), datetime.time.min).timestamp()
    now = datetime.datetime.combine(today, datetime.time.min).timestamp()
    # Moonraker filters "before" by end time and "since" by start time.
    previous = moonraker(printer, "/server/history/list", before=since,
                         order="desc", limit=1)["jobs"]
    if not previous or not number(previous[0].get("start_time")):
        raise ValueError("Moonraker history does not cover 30 days")
    seconds = 0
    for job in history(printer, previous[0]["start_time"], now):
        start, end, duration = (job.get(key) for key in ("start_time", "end_time", "print_duration"))
        if job.get("status") == "in_progress":
            continue
        if not all(map(number, (start, end, duration))) or end < start or duration > end - start + 5:
            raise ValueError("Moonraker history has incomplete print durations")
        if end <= since:
            continue
        if end > now or start < since:
            raise ValueError("A print crosses the 30-day boundary; active time within the window is unknown")
        seconds += duration
    hours_per_day = seconds / (30 * 3600)
    return {"hours_per_day": hours_per_day, "months": fan_interval(hours_per_day)}


class ExtruderRegistry:
    def __init__(self, directory):
        self.directory = directory
        self.lock = threading.RLock()
        self.proposal = None
        self.activity = {}
        self.scan_status = {}

    def read_raw(self):
        """Read validated snapshots without triggering maintenance migrations."""
        try:
            with open(os.path.join(self.directory, "extruder_registry.json"), encoding="utf-8") as file:
                data = json.load(file)
        except FileNotFoundError:
            return {}
        if not isinstance(data, dict) or data.get("schema_version") != 1 or not isinstance(data.get("printers"), dict):
            raise ValueError("Invalid extruder registry")
        return data["printers"]

    @staticmethod
    def normalize_feed_gear_baselines(printers):
        migrated = False
        for printer_data in printers.values():
            for component in printer_data.get("extruders", []):
                gear = component.get("tasks", {}).get("feed_gear")
                if not isinstance(gear, dict) or gear.get("baseline_version") == 2:
                    continue
                # Before baseline_version 2, an empty service history means no
                # service was recorded. Count the component's full lifetime.
                if not gear.get("history"):
                    gear["baseline_hours"] = 0
                gear["baseline_version"] = 2
                migrated = True
        return migrated

    def read(self):
        printers = self.read_raw()
        if self.normalize_feed_gear_baselines(printers):
            self.write(printers)
        return printers

    def migration_snapshot(self):
        printers = self.read_raw()
        self.normalize_feed_gear_baselines(printers)
        return printers

    def write(self, printers):
        os.makedirs(self.directory, exist_ok=True)
        path = os.path.join(self.directory, "extruder_registry.json")
        pending = os.path.join(self.directory, ".extruder_registry.pending.json")
        with open(pending, "w", encoding="utf-8") as file:
            json.dump({"schema_version": 1, "printers": printers}, file,
                      ensure_ascii=False, indent=2, allow_nan=False)
            file.flush()
            os.fsync(file.fileno())
        os.replace(pending, path)

    def view(self, printer):
        with self.lock:
            data = self.read().get(printer)
            activity = self.activity.get(printer, (0, (data or {}).get("activity", {})))[1]
            return {"printer": printer, "registry": data, "activity": activity,
                    "scan_status": self.scan_status.get(printer, "")}

    def prepare(self, printer, reachable, *, address=None):
        with self.lock:
            if printer in self.read():
                raise ValueError("Extruders have already been initialized")
        hours = None
        if reachable:
            try:
                totals = moonraker(address if address is not None else printer, "/server/history/totals")["job_totals"]
                seconds = totals.get("total_print_time")
                if number(seconds):
                    hours = seconds / 3600
            except (OSError, ValueError, KeyError, TypeError):
                pass
        proposal = {"token": secrets.token_hex(16), "printer": printer,
                    "cutoff": time.time(), "total_hours": hours}
        with self.lock:
            self.proposal = proposal
        return proposal

    @staticmethod
    def component(name, hours, now):
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 40:
            raise ValueError("Extruder name must be 1–40 characters")
        if not number(hours):
            raise ValueError("Lifetime must be a nonnegative number")
        return {"id": secrets.token_hex(8), "name": name.strip(), "hours": hours,
                "commissioned_at": now, "tasks": {
                    task: {"interval": None,
                           "baseline_hours": 0 if task == "feed_gear" else hours,
                           "baseline_time": now, "history": [],
                           **({"baseline_version": 2} if task == "feed_gear" else {})}
                    for task in TASKS}}

    @staticmethod
    def assign(data, slot, component_id, now):
        assignments = data["assignments"]
        changes = {key: None for key, value in assignments.items()
                   if value == component_id and key != slot and component_id is not None}
        changes[slot] = component_id
        for key, value in changes.items():
            if assignments.get(key) == value:
                continue
            assignments[key] = value
            data["assignment_history"].append({"slot": key, "id": value, "time": now})

    def update(self, printer, request):
        with self.lock:
            printers = self.read()
            data = self.apply_edit(printers.get(printer), printer, request, time.time())
            printers[printer] = data
            self.write(printers)
            return data

    def apply_edit(self, data, printer, request, now):
        action = request.get("action")
        if action == "initialize":
            if data is not None:
                raise ValueError("Extruders have already been initialized")
            proposal = self.proposal
            if not proposal or proposal["printer"] != printer or request.get("token") != proposal["token"]:
                raise ValueError("Load a fresh starting estimate for this printer")
            entries = request.get("extruders")
            if not isinstance(entries, list) or not 1 <= len(entries) <= len(SLOTS):
                raise ValueError("Enter one to four physical extruders")
            total_hours = request.get("total_hours", proposal["total_hours"])
            if total_hours is not None:
                total_hours = decimal_number(total_hours)
            data = {"reference": {"time": proposal["cutoff"], "approved_at": now,
                                  "total_hours": total_hours,
                                  "source": "manual_printer_counter" if request.get("total_hours") is not None
                                  else "moonraker_history"},
                    "extruders": [], "assignments": {}, "assignment_history": []}
            for slot, entry in zip(SLOTS, entries):
                component = self.component(entry["name"], decimal_number(entry["hours"]), proposal["cutoff"])
                data["extruders"].append(component)
                self.assign(data, slot, component["id"], proposal["cutoff"])
        elif data is None:
            raise ValueError("Initialize Extruder Manager first")
        elif action == "maintenance_defaults":
            data["maintenance_defaults"] = validate_intervals(request.get("defaults"))
        elif action == "reset_maintenance_defaults":
            data.pop("maintenance_defaults", None)
        elif action == "add":
            data["extruders"].append(self.component(request.get("name"), 0, now))
        else:
            component_id = request.get("id")
            component = next((item for item in data["extruders"] if item["id"] == component_id), None)
            if component is None and (action != "assign" or component_id is not None):
                raise ValueError("Extruder not found")
            if action == "assign":
                slot = request.get("slot")
                if slot not in SLOTS:
                    raise ValueError("Invalid extruder slot")
                self.assign(data, slot, component_id, now)
            elif action == "edit":
                name, hours = request.get("name"), decimal_number(request.get("hours"))
                if not isinstance(name, str) or not 1 <= len(name.strip()) <= 40:
                    raise ValueError("Enter a valid extruder name and lifetime")
                original = request.get("original_hours")
                if original != hours:
                    if original != component["hours"]:
                        raise ValueError("Lifetime updated while editing. Close and reopen the editor to review it.")
                    gear = component["tasks"]["feed_gear"]
                    # A lifetime correction must preserve the amount already
                    # consumed since a recorded service. With no service
                    # history, the full lifetime remains the service usage.
                    if gear.get("history"):
                        gear["baseline_hours"] += hours - component["hours"]
                    component["hours"] = hours
                component["name"] = name.strip()
            elif action in ("interval", "service"):
                task = request.get("task")
                if task not in TASKS:
                    raise ValueError("Invalid maintenance task")
                service = component["tasks"][task]
                if action == "service":
                    service.update(baseline_hours=component["hours"], baseline_time=now)
                    service["history"].append({"time": now, "hours": component["hours"]})
                else:
                    interval = request.get("interval")
                    if task == "feed_gear":
                        interval = None if interval is None else decimal_number(interval)
                        valid = True
                    else:
                        valid = interval is None or type(interval) is int and 1 <= interval <= 120
                    if not valid:
                        raise ValueError("Invalid service interval")
                    service["interval"] = interval
            else:
                raise ValueError("Unknown extruder action")
        return data

    def retention_cutoffs(self):
        with self.lock:
            cutoffs = {printer: data.get("checkpoint", [data["reference"]["time"]])[0]
                       for printer, data in self.read().items()}
            if self.proposal:
                cutoffs.setdefault(self.proposal["printer"], self.proposal["cutoff"])
            return cutoffs

    def refresh_activity(self, printer, *, address=None):
        now = time.time()
        today = datetime.date.fromtimestamp(now).isoformat()
        with self.lock:
            data = self.read().get(printer)
            if data is None:
                return
            saved = data.get("activity", {})
            if saved.get("calculation_date") == today:
                return
            last = self.activity.get(printer)
            if last and now - last[0] < 300:
                return
        try:
            result = recent_print_usage(address if address is not None else printer, now)
            result.update(calculation_date=today, calculated_at=now)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            with self.lock:
                self.activity[printer] = (now, {**saved, "error": str(exc)})
            return
        with self.lock:
            printers = self.read()
            if printer not in printers:
                return
            printers[printer]["activity"] = result
            self.write(printers)
            self.activity[printer] = (now, result)

    @staticmethod
    def assignments_for_job(data, start, end):
        assignments = {}
        for event in data["assignment_history"]:
            if event["time"] <= start:
                assignments[event["slot"]] = event["id"]
            elif event["time"] <= end:
                assignments.pop(event["slot"], None)
        return assignments

    def scan(self, printer, estimate_job, *, address=None):
        transport = address if address is not None else printer
        with self.lock:
            data = self.read().get(printer)
        if data is None:
            return
        cutoff = data["reference"]["time"]
        checkpoint = data.get("checkpoint", [cutoff, ""])
        # Keep a rolling overlap for same-second completion times. The ordered
        # checkpoint and increments are committed in the same registry write.
        jobs = sorted(
            (job for job in history(transport, checkpoint[0] - 1, time.time())
             if job.get("status") != "in_progress" and number(job.get("end_time"))
             and number(job.get("start_time")) and cutoff <= job["start_time"] <= job["end_time"]),
            key=lambda job: (job["end_time"], str(job["job_id"])))
        for job in jobs:
            start, end = job["start_time"], job["end_time"]
            point = [end, str(job["job_id"])]
            if point <= checkpoint:
                continue
            assignments = self.assignments_for_job(data, start, end)
            estimate = estimate_job(transport, job) if any(assignments.values()) else {}
            if estimate is None:
                raise ValueError("G-code unavailable or unsupported for job " + point[1])
            duration = job.get("print_duration")
            seconds = sum(seconds for seconds, _ in estimate.values())
            if estimate and (not number(duration) or not 0 < seconds <= duration):
                raise ValueError("G-code estimate exceeds print duration for job " + point[1])
            with self.lock:
                printers = self.read()
                data = printers[printer]
                if point <= data.get("checkpoint", checkpoint):
                    continue
                assignments = self.assignments_for_job(data, start, end)
                components = {item["id"]: item for item in data["extruders"]}
                for tool, (seconds, _) in estimate.items():
                    component = components.get(assignments.get("S" + str(tool + 1)))
                    if component:
                        hours = seconds / 3600
                        component["hours"] += hours
                        gear = component["tasks"]["feed_gear"]
                        if end <= gear["baseline_time"]:
                            gear["baseline_hours"] += hours
                data["checkpoint"] = checkpoint = point
                self.write(printers)
