"""Global physical component inventory, independent of printer addresses."""
import copy
import math
import uuid


def empty_registry():
    return {"schema_version": 1, "components": {}, "assignments": {},
            "assignment_history": []}


def add_component(data, kind, name, hours=0):
    if kind not in ("nozzle", "extruder"):
        raise ValueError("Unsupported component kind")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Component name required")
    if isinstance(hours, bool) or not isinstance(hours, (int, float)) or not math.isfinite(hours) or hours < 0:
        raise ValueError("Invalid lifetime")
    result = copy.deepcopy(data)
    component_id = str(uuid.uuid4())
    result["components"][component_id] = {
        "id": component_id, "kind": kind, "name": name.strip(),
        "hours": hours, "status": "in_stock", "tasks": {}}
    return result, component_id


def assign_component(data, component_id, printer_id, slot, kind, timestamp):
    """Mount only an available component; never silently displace another."""
    if not isinstance(timestamp, (int, float)) or isinstance(timestamp, bool) or not math.isfinite(timestamp):
        raise ValueError("Invalid assignment time")
    if not printer_id or not slot:
        raise ValueError("Printer and slot required")
    result = copy.deepcopy(data)
    component = result["components"][component_id]
    if component["kind"] != kind or component["status"] != "in_stock":
        raise ValueError("Component is not available for this position")
    for positions in result["assignments"].values():
        if component_id in positions.values():
            raise ValueError("Component is already mounted")
    positions = result["assignments"].setdefault(printer_id, {})
    position = kind + ":" + slot
    if positions.get(position) is not None:
        raise ValueError("Position already occupied")
    history = result["assignment_history"]
    if history and timestamp < history[-1]["time"]:
        raise ValueError("Assignment time precedes recorded history")
    positions[position] = component_id
    component["status"] = "mounted"
    history.append({"printer_id": printer_id, "position": position,
                    "component_id": component_id, "time": timestamp})
    return result


def unmount_component(data, printer_id, slot, kind, timestamp):
    if not isinstance(timestamp, (int, float)) or isinstance(timestamp, bool) or not math.isfinite(timestamp):
        raise ValueError("Invalid assignment time")
    result = copy.deepcopy(data)
    position = kind + ":" + slot
    positions = result["assignments"][printer_id]
    component_id = positions[position]
    history = result["assignment_history"]
    if history and timestamp < history[-1]["time"]:
        raise ValueError("Assignment time precedes recorded history")
    result["components"][component_id]["status"] = "in_stock"
    del positions[position]
    history.append({"printer_id": printer_id, "position": position,
                    "component_id": None, "time": timestamp})
    return result


def component_at(data, printer_id, slot, kind, timestamp):
    """Resolve historical ownership, not the component currently mounted."""
    position = kind + ":" + slot
    matches = [event for event in data["assignment_history"]
               if event["printer_id"] == printer_id and event["position"] == position
               and event["time"] <= timestamp]
    return matches[-1]["component_id"] if matches else None


def set_stock_status(data, component_id, status):
    if status not in ("in_stock", "defective", "retired", "transfer"):
        raise ValueError("Invalid stock status")
    result = copy.deepcopy(data)
    component = result["components"][component_id]
    if component["status"] == "mounted" or any(
            component_id in positions.values() for positions in result["assignments"].values()):
        raise ValueError("Unmount component before changing stock status")
    component["status"] = status
    return result


class ComponentRegistry:
    """Fixed-path atomic persistence; serialize transactions within one process."""
    def __init__(self, directory):
        import os
        import threading
        self.path = os.path.join(directory, "component_registry.json")
        self.lock = threading.RLock()

    def read(self):
        import json
        with self.lock:
            try:
                with open(self.path, encoding="utf-8") as file:
                    data = json.load(file)
            except FileNotFoundError:
                return empty_registry()
            if (not isinstance(data, dict) or data.get("schema_version") != 1
                    or not isinstance(data.get("components"), dict)
                    or not isinstance(data.get("assignments"), dict)
                    or not isinstance(data.get("assignment_history"), list)):
                raise ValueError("Invalid component registry")
            return data

    def write(self, data):
        import os
        import json
        with self.lock:
            self.read()  # Never overwrite an unreadable existing registry.
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            temporary = self.path + ".tmp"
            with open(temporary, "w", encoding="utf-8") as file:
                json.dump(data, file, indent=2, allow_nan=False)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, self.path)

    def update(self, transform):
        with self.lock:
            updated = transform(self.read())
            self.write(updated)
            return updated


def _before_component_tracking(data, printer_id, kind, end):
    return not any(event["printer_id"] == printer_id and event["position"].startswith(kind + ":")
                   and event["component_id"] is not None and event["time"] <= end
                   for event in data["assignment_history"])


def record_component_job(data, printer_id, kind, job_id, start, end, hours_by_slot):
    """Atomically account a completed job against stable historical assignments.

    Reject ambiguous mounting changes rather than crediting the wrong component.
    Job IDs are scoped to a physical printer and component kind.
    """
    if str(uuid.UUID(printer_id)) != printer_id:
        raise ValueError("Canonical printer UUID required")
    if kind not in ("nozzle", "extruder") or not isinstance(job_id, str) or not job_id:
        raise ValueError("Invalid job identity")
    if any(type(t) not in (int, float) or not math.isfinite(t) for t in (start, end)) or not 0 <= start <= end:
        raise ValueError("Invalid job times")
    if printer_id not in data["assignments"]:
        raise ValueError("Unknown printer assignments")
    # Imported extruder checkpoints cover every job through the recorded cutoff.
    # Do not credit those jobs again, even if the global ledger starts empty.
    legacy = data.get("legacy_accounting", {}).get(printer_id, {})
    if kind == "nozzle":
        snapshot = legacy.get("nozzles", {})
        checkpoint = snapshot.get("history_checkpoints", {}).get(printer_id)
        if checkpoint is not None:
            cutoff = checkpoint["last_processed_end_time"]
            last_id = checkpoint["last_processed_job_id"]
            if type(cutoff) not in (int, float) or not math.isfinite(cutoff) or not isinstance(last_id, str):
                raise ValueError("Invalid imported nozzle checkpoint")
            if (end, job_id) <= (cutoff, last_id):
                return copy.deepcopy(data)
        if any(job.get("job_key") == printer_id + ":" + job_id
               for job in snapshot.get("usage_jobs", [])):
            return copy.deepcopy(data)
    if kind == "extruder":
        checkpoint = legacy.get("extruders", {}).get("checkpoint")
        if checkpoint is not None:
            if (not isinstance(checkpoint, (list, tuple)) or len(checkpoint) != 2
                    or type(checkpoint[0]) not in (int, float)
                    or not math.isfinite(checkpoint[0]) or not isinstance(checkpoint[1], str)):
                raise ValueError("Invalid imported extruder checkpoint")
            if (end, job_id) <= tuple(checkpoint):
                return copy.deepcopy(data)
    if _before_component_tracking(data, printer_id, kind, end):
        hours_by_slot = {}
    result = copy.deepcopy(data)
    jobs = result.setdefault("accounted_jobs", {}).setdefault(printer_id, {}).setdefault(kind, {})
    if job_id in jobs:
        if jobs[job_id] != {"start": start, "end": end, "hours_by_slot": hours_by_slot}:
            raise ValueError("Conflicting job accounting")
        return result
    for slot, hours in hours_by_slot.items():
        if slot not in ("S1", "S2", "S3", "S4") or type(hours) not in (int, float) or not math.isfinite(hours) or not 0 <= hours <= (end-start)/3600:
            raise ValueError("Invalid component job duration")
        if not hours:
            continue
        position = kind + ":" + slot
        if any(event["printer_id"] == printer_id and event["position"] == position
               and start < event["time"] <= end for event in result["assignment_history"]):
            raise ValueError("Component changed during job")
        cid = component_at(result, printer_id, slot, kind, start)
        if cid is None or result["components"][cid]["kind"] != kind:
            raise ValueError("Unknown historical component")
        item = result["components"][cid]
        item["hours"] += hours
        gear = item.get("tasks", {}).get("feed_gear")
        if kind == "extruder" and gear and end <= gear.get("baseline_time", 0):
            gear["baseline_hours"] += hours
    jobs[job_id] = {"start": start, "end": end, "hours_by_slot": copy.deepcopy(hours_by_slot)}
    return result


def account_print_job(registry, printer_id, job_id, start, end, seconds_by_tool):
    """Credit nozzle and extruder usage in a single persistent transaction.

    The caller supplies verified physical identity and estimated tool durations.
    Neither component kind is committed if the other fails validation.
    """
    if not isinstance(seconds_by_tool, dict):
        raise ValueError("Invalid tool durations")
    hours = {}
    for tool, seconds in seconds_by_tool.items():
        if type(tool) is not int or tool not in range(4):
            raise ValueError("Invalid tool index")
        if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds < 0:
            raise ValueError("Invalid tool duration")
        hours["S" + str(tool + 1)] = seconds / 3600
    if sum(seconds_by_tool.values()) > end - start + 1e-6:
        raise ValueError("Tool durations exceed job duration")

    def apply(data):
        if not data.get("legacy_imports", {}).get(printer_id):
            raise ValueError("Printer component migration required")
        for kind in ("nozzle", "extruder"):
            data = record_component_job(data, printer_id, kind, job_id, start, end, hours)
        data.get("unresolved_jobs", {}).get(printer_id, {}).pop(job_id, None)
        return data
    return registry.update(apply)


def scan_global_history(registry, printer_id, jobs, estimate, verify_identity):
    """Process completed jobs in order, stopping at an uncertain boundary.

    Interrupted jobs require separate verified progress evidence and are not
    silently credited or skipped. The caller supplies transport-only callbacks.
    """
    if str(uuid.UUID(printer_id)) != printer_id:
        raise ValueError("Canonical printer UUID required")
    saved = registry.read().get("unresolved_jobs", {}).get(printer_id, {})
    jobs = list(jobs)
    visible = {str(job["job_id"]) for job in jobs}
    for jid, row in saved.items():
        if jid not in visible and row.get("filename"):
            jobs.append(dict(job_id=jid, start_time=row["start"], end_time=row["end"],
                             status=row["status"], filename=row["filename"]))
    ordered = sorted((job for job in jobs if job.get("status") in
                      ("completed", "cancelled", "error")),
                     key=lambda job: (job["end_time"], str(job["job_id"])))
    count = 0
    for job in ordered:
        data = registry.read()
        if not data.get("legacy_imports", {}).get(printer_id):
            raise ValueError("Printer component migration required")
        start, end, jid = job["start_time"], job["end_time"], str(job["job_id"])
        ledger = data.get("accounted_jobs", {}).get(printer_id, {})
        legacy = data.get("legacy_accounting", {}).get(printer_id, {})
        nozzle = legacy.get("nozzles", {})
        cp = nozzle.get("history_checkpoints", {}).get(printer_id)
        nozzle_done = (jid in ledger.get("nozzle", {}) or
                       (cp is not None and (end, jid) <=
                        (cp["last_processed_end_time"], cp["last_processed_job_id"])) or
                       any(row.get("job_key") == printer_id + ":" + jid
                           for row in nozzle.get("usage_jobs", [])))
        cp = legacy.get("extruders", {}).get("checkpoint")
        extruder_done = (jid in ledger.get("extruder", {}) or
                         (cp is not None and (end, jid) <= tuple(cp)))
        if ((nozzle_done or _before_component_tracking(data, printer_id, "nozzle", end)) and
                (extruder_done or _before_component_tracking(data, printer_id, "extruder", end))):
            continue
        if not verify_identity():
            raise ValueError("Printer identity changed during history scan")
        durations = estimate(job)
        reason = None
        if durations is None or (job["status"] != "completed" and not durations):
            reason = "missing_verified_progress" if job["status"] != "completed" else "job_duration_unavailable"
        if not verify_identity():
            raise ValueError("Printer identity changed during history scan")
        if reason is None:
            try:
                account_print_job(registry, printer_id, jid, start, end, durations)
            except ValueError as exc:
                if str(exc) not in ("Unknown historical component", "Component changed during job"):
                    raise
                reason = "unverified_component_assignment"
        if reason:
            def defer(data):
                pending = data.setdefault("unresolved_jobs", {}).setdefault(printer_id, {})
                pending[jid] = {"start": start, "end": end, "status": job["status"],
                                "filename": job.get("filename"), "reason": reason}
                return data
            registry.update(defer)
            continue
        count += 1
    return count
