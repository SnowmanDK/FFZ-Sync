import math
import copy
import datetime
# /// script
# [tool.orcaslicer.plugin]
# name = "FFZ Sync"
# description = "Automatic pairing of filament profiles based on AFC lane data with integrated config UI"
# version = "1.5.0-beta.26-diag.26"
# ///

import orca
import orca.script
import orca.pages
import threading
import time
import os
import json
import re
import urllib.error
import urllib.request
import urllib.parse
import tempfile
import secrets
import hashlib
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .extruders import ExtruderRegistry, moonraker, recent_print_usage, number as valid_extruder_number
from .printer_identity import (PrinterRegistry, MigrationJournal, MigrationCoordinator,
                               maintenance_identity, read_hardware_identity)
from .components import (ComponentRegistry, scan_global_history, component_at,
                         assign_component, unmount_component, set_stock_status)
from .component_migration import legacy_nozzle_view, legacy_extruder_view, import_from_readers

PLUGIN_DIR = os.path.dirname(os.path.abspath(__file__))
# Stable, version-independent settings location outside the installed plugin folder.
USER_CONFIG_DIR = os.path.join(os.getenv("APPDATA") or os.path.expanduser("~"), "OrcaSlicer", "FFZ Sync")
PERSISTENT_CONFIG_PATH = os.path.join(USER_CONFIG_DIR, "settings.json")
PERSISTENT_CONFIG_PENDING_PATH = os.path.join(USER_CONFIG_DIR, ".settings-pending.json")
NOZZLE_REGISTRY_PATH = os.path.join(USER_CONFIG_DIR, "nozzle_registry.json")
NOZZLE_PENDING_PATH = os.path.join(USER_CONFIG_DIR, ".nozzle_registry.pending.json")
NOZZLE_BACKUP_PATH = os.path.join(USER_CONFIG_DIR, "nozzle_registry.backup.json")
PRINT_PROGRESS_PATH = os.path.join(USER_CONFIG_DIR, "print_progress_checkpoints.json")
PRINT_PROGRESS_PENDING_PATH = os.path.join(USER_CONFIG_DIR, ".print_progress_checkpoints.pending.json")
# Diagnostic-only append log. Does not affect nozzle hours or filament settings.
CHECKPOINT_HISTORY_DIR = os.path.join(USER_CONFIG_DIR, "Diagnostics", "checkpoints")
_checkpoint_sessions = {}
_live_estimate_cache = {}
_global_activity_failures = {}
_global_history_lock = threading.RLock()

_progress_lock = threading.RLock()
_nozzle_lock = threading.RLock()
_extruders = ExtruderRegistry(USER_CONFIG_DIR)
_printer_registry = PrinterRegistry(USER_CONFIG_DIR)
_component_registry = ComponentRegistry(USER_CONFIG_DIR)
PLUGIN_VERSION = "1.5.0-beta.26-diag.26"
# Hosts captured when permissions are requested; saving a new host does not grant access.
_declared_http_hosts = set()
SETTINGS_SCHEMA_VERSION = 1
_settings_lock = threading.RLock()
LEGACY_CONFIG_PATH = os.path.join(PLUGIN_DIR, "ffzsync_config.json")
status_path = os.path.join(USER_CONFIG_DIR, "ffzsync_status.json")
_status_publish_lock = threading.Lock()

def publish_lane_status(snapshot):
    """Atomically publish a complete JSON snapshot for the loopback status reader."""
    os.makedirs(os.path.dirname(status_path), exist_ok=True)
    # One writer is expected, but protect the replacement and temporary filename.
    with _status_publish_lock:
        temporary = status_path + ".pending"
        try:
            with open(temporary, "w", encoding="utf-8") as fh:
                json.dump(snapshot, fh, indent=4)
                fh.flush()
            os.replace(temporary, status_path)
        finally:
            if os.path.exists(temporary):
                try:
                    os.unlink(temporary)
                except OSError:
                    pass

ui_template_path = os.path.join(PLUGIN_DIR, "ui.html")
diagnostic_path = os.path.join(USER_CONFIG_DIR, "ffzsync_preset_diagnostic.json")
apply_result_path = os.path.join(USER_CONFIG_DIR, "ffzsync_apply_result.json")
debug_log_path = os.path.join(USER_CONFIG_DIR, "ffzsync_debug_log.json")
_debug_lock = threading.Lock()
TEXT_LOG_PATH = os.path.join(USER_CONFIG_DIR, "ffzsync.log")
TEXT_LOG_ARCHIVES = [os.path.join(USER_CONFIG_DIR, f"ffzsync{i}.log") for i in range(1, 4)]
TEXT_LOG_MAX_BYTES = 250 * 1024
# Independent connection state; only transitions are logged, not every poll.
_transport_lock = threading.Lock()
_transport_states = {}


def _transport_result(service, available, exc=None, host=None):
    """Deduplicate outages per endpoint, never report another host as restored."""
    now = time.monotonic()
    category = (type(getattr(exc, "reason", exc)).__name__ if exc is not None else "HTTPError")
    detail = str(exc)[:240] if exc is not None else "Unexpected HTTP response"
    events = []
    with _transport_lock:
        state = _transport_states.get(service)
        # An endpoint switch closes the previous incident without asserting recovery.
        if state is not None and host is not None and state["host"] != host:
            events.append(("INFO", service + "_endpoint_changed", {
                "previous_host": state["host"], "current_host": host,
                "previous_downtime_seconds": round(now - state["start"], 1),
                "suppressed_errors": state["suppressed"]}))
            del _transport_states[service]
            state = None
        if available:
            if state is not None:
                del _transport_states[service]
                events.append(("INFO", service + "_connection_restored", {
                    "host": state["host"], "downtime_seconds": round(now - state["start"], 1),
                    "suppressed_errors": state["suppressed"], "last_error_type": state["category"]}))
        elif state is None:
            _transport_states[service] = {"start": now, "category": category,
                                          "suppressed": 0, "host": host}
            events.append(("WARN", service + "_connection_failed", {
                "host": host, "error_type": category, "error": detail}))
        elif state["category"] != category:
            state["category"] = category
            events.append(("WARN", service + "_connection_error_changed", {
                "host": host, "error_type": category, "error": detail}))
        else:
            state["suppressed"] += 1
    for level, event, fields in events:
        debug_event(level, event, **fields)


def _spoolman_transport_result(available, exc=None):
    config = read_persistent_config()
    _transport_result("spoolman", available, exc, config.get("spoolman_url", ""))


def _spoolman_transport_is_down():
    with _transport_lock:
        return "spoolman" in _transport_states


def _append_rotating_text_log(entry):
    """Best-effort human-readable log, separate from the UI's JSON event feed."""
    try:
        details = {k: v for k, v in entry.items() if k not in ("time", "level", "event")}
        # Forward slashes avoid doubled JSON-escaped Windows path separators.
        detail_text = json.dumps(details, ensure_ascii=False, separators=(",", ":")).replace("\\\\", "/")
        line = f"{entry['time']} [{entry['level']}] {entry['event']} {detail_text}\n"
        encoded = line.encode("utf-8")
        size = os.path.getsize(TEXT_LOG_PATH) if os.path.exists(TEXT_LOG_PATH) else 0
        if size and size + len(encoded) > TEXT_LOG_MAX_BYTES:
            # Keep exactly three archives; os.replace works on Windows.
            for i in range(len(TEXT_LOG_ARCHIVES) - 1, 0, -1):
                source = TEXT_LOG_ARCHIVES[i - 1]
                if os.path.exists(source):
                    os.replace(source, TEXT_LOG_ARCHIVES[i])
            os.replace(TEXT_LOG_PATH, TEXT_LOG_ARCHIVES[0])
        with open(TEXT_LOG_PATH, "a", encoding="utf-8") as log_file:
            log_file.write(line)
    except OSError:
        # Log file issues must never prevent syncing or saving settings.
        pass


def debug_event(level, event, **details):
    if _active_core_service is not None and getattr(_active_core_service, "_stopping", False):
        return
    os.makedirs(USER_CONFIG_DIR, exist_ok=True)
    entry = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "level": level,
             "event": event, **details}
    with _debug_lock:
        _append_rotating_text_log(entry)
        try:
            with open(debug_log_path, "r", encoding="utf-8") as f:
                history = json.load(f)
            if not isinstance(history, list): history = []
        except (OSError, ValueError):
            history = []
        history.insert(0, entry)
        try:
            with open(debug_log_path, "w", encoding="utf-8") as f:
                json.dump(history[:100], f, ensure_ascii=False, indent=2)
        except OSError:
            pass



def read_nozzle_registry_raw():
    """Strict snapshot reader for migration; never treat corruption as empty."""
    try:
        with open(NOZZLE_REGISTRY_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        return {"schema_version": 1, "nozzles": [], "assignments": {}}
    if not (isinstance(data, dict) and isinstance(data.get("nozzles"), list)
            and isinstance(data.get("assignments"), dict)):
        raise ValueError("Invalid nozzle registry")
    return data


def read_nozzle_registry():
    """Preserve existing inventory display behavior outside migration."""
    try:
        return read_nozzle_registry_raw()
    except (OSError, ValueError):
        return {"schema_version": 1, "nozzles": [], "assignments": {}}


def write_nozzle_registry(data):
    """Write via fixed, predeclared staging path; keep last validated backup.

    Never use tempfile.mkstemp: Orca audits it as FsCreate, which can cause
    per-write prompts. All three names are stable and within the plugin's
    requested FsReadWrite directory. A backup failure aborts the write.
    """
    os.makedirs(USER_CONFIG_DIR, exist_ok=True)
    serialized = json.dumps(data, ensure_ascii=False, indent=2)
    # Validate before any I/O and preserve an existing good backup when the
    # active registry is missing or malformed.
    json.loads(serialized)
    if os.path.exists(NOZZLE_REGISTRY_PATH):
        with open(NOZZLE_REGISTRY_PATH, "r", encoding="utf-8") as fh:
            existing = json.load(fh)
        if not (isinstance(existing, dict) and isinstance(existing.get("nozzles"), list)
                and isinstance(existing.get("assignments"), dict)):
            raise ValueError("Refusing to replace an invalid nozzle registry")
        # Fixed backup path; no random file creation or silent backup failure.
        with open(NOZZLE_BACKUP_PATH, "w", encoding="utf-8") as fh:
            json.dump(existing, fh, ensure_ascii=False, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
    for attempt in range(4):
        try:
            with open(NOZZLE_PENDING_PATH, "w", encoding="utf-8") as fh:
                fh.write(serialized)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(NOZZLE_PENDING_PATH, NOZZLE_REGISTRY_PATH)
            return
        except OSError as exc:
            if getattr(exc, "winerror", None) not in (32, 33) or attempt == 3:
                raise
            time.sleep(0.10 * (attempt + 1))


def _maintenance_migration_coordinator():
    """Bind the on-disk registries to the journaled migration coordinator."""
    return MigrationCoordinator(
        MigrationJournal(USER_CONFIG_DIR),
        (_printer_registry.lock, _nozzle_lock, _extruders.lock, _component_registry.lock),
        {"printer_registry": _printer_registry.read,
         "nozzles": read_nozzle_registry_raw,
         "extruders": _extruders.migration_snapshot,
         "components": _component_registry.read},
        {"printer_registry": _printer_registry._write,
         "nozzles": write_nozzle_registry,
         "extruders": _extruders.write,
         "components": _component_registry.write},
    )


def _progress_session(key, snapshot):
    """Track a contiguous observation of a print."""
    now = snapshot["captured_at"]
    duration = snapshot.get("print_duration")
    progress = snapshot.get("progress")
    previous = _checkpoint_sessions.get(key)
    restart = previous is None or previous["filename"] != snapshot["filename"]
    if not restart and isinstance(duration, (int, float)) and isinstance(previous["duration"], (int, float)):
        restart = duration + 5 < previous["duration"]
    if not restart and isinstance(progress, (int, float)) and isinstance(previous["progress"], (int, float)):
        restart = progress + 0.05 < previous["progress"]
    if not restart and now - previous["last_seen"] > 600:
        restart = True  # Ambiguous after a long outage: start a new diagnostic segment.
    if not restart and snapshot.get("moonraker_job_id"):
        restart = (snapshot["moonraker_job_id"], snapshot["moonraker_job_start"]) != previous.get("job")
    if not restart and "file_size" in previous:
        elapsed = snapshot.get("total_duration")
        previous_elapsed = previous["total_duration"]
        restart = (snapshot["file_size"] != previous["file_size"] or
                   snapshot["file_position"] < previous["file_position"] or
                   (isinstance(elapsed, (int, float)) and
                    isinstance(previous_elapsed, (int, float)) and elapsed < previous_elapsed))
    if restart:
        stamp = datetime.datetime.fromtimestamp(now, datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        digest = hashlib.sha256((key + "\0" + snapshot["filename"]).encode("utf-8")).hexdigest()[:12]
        session = stamp + "_" + digest + "_" + secrets.token_hex(3)
        previous = {"filename": snapshot["filename"], "session": session,
                    "duration": None, "progress": None, "last_seen": now,
                    "last_signature": None}
        _checkpoint_sessions[key] = previous
    previous.update(duration=duration, progress=progress, last_seen=now,
                    file_size=snapshot["file_size"], file_position=snapshot["file_position"],
                    total_duration=snapshot.get("total_duration"))
    if snapshot.get("moonraker_job_id"):
        previous["job"] = snapshot["moonraker_job_id"], snapshot["moonraker_job_start"]
    return previous


def _append_progress_diagnostic(key, snapshot, previous):
    """Append one JSONL entry per distinct observation."""
    signature = (snapshot["file_position"], snapshot.get("channel"),
                 snapshot.get("print_duration"), snapshot.get("filament_used"),
                 snapshot.get("gcode_sha256"))
    if signature == previous["last_signature"]:
        previous["last_seen"] = now
        return
    os.makedirs(CHECKPOINT_HISTORY_DIR, exist_ok=True)
    path = os.path.join(CHECKPOINT_HISTORY_DIR, "print_" + previous["session"] + ".jsonl")
    entry = dict(snapshot)
    entry["session_id"] = previous["session"]
    entry["printer_key"] = hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
    entry["schema_version"] = 1
    # Bound the diagnostic file size. Never interfere with printer control.
    if os.path.exists(path) and os.path.getsize(path) >= 5 * 1024 * 1024:
        return
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n")
    previous["last_signature"] = signature


def _live_session_cache(key, session, snapshot):
    sid = session["session"]
    cached = _live_estimate_cache.get(key)
    if not cached or cached["session"] != sid:
        # Keep at most one bounded G-code cache.
        _live_estimate_cache.clear()
        cached = {"session": sid, "filename": snapshot["filename"],
                  "first_seen": snapshot["captured_at"], "raw": None,
                  "last_position": None, "last_attempt": -1e9}
        _live_estimate_cache[key] = cached
    return cached


def _checkpoint_file_revision(printer_ip, filename, size):
    directory, _, basename = filename.lstrip("/").rpartition("/")
    path = "gcodes/" + directory if directory else "gcodes"
    result = moonraker(printer_ip, "/server/files/directory", path=path)
    for entry in result.get("files", []):
        if entry.get("filename") == basename:
            modified = entry.get("modified")
            if entry.get("size") == size and type(modified) in (float, int) and math.isfinite(modified) and modified > 0:
                return modified
    return None


def _checkpoint_active_job(printer_ip, filename):
    result = moonraker(printer_ip, "/server/history/list", limit=1, order="desc")
    jobs = result.get("jobs", [])
    if jobs:
        job = jobs[0]
        if (job.get("filename") == filename and job.get("status") == "in_progress"
                and job.get("job_id") and type(job.get("start_time")) in (float, int)
                and math.isfinite(job["start_time"])):
            return str(job["job_id"]), job["start_time"]
    return None


def _verify_checkpoint_gcode(printer_ip, snapshot, session, cached):
    size = snapshot["file_size"]
    if session.get("gcode_changed") or size > 30 * 1024 * 1024:
        return
    filename = snapshot["filename"]
    try:
        revision = _checkpoint_file_revision(printer_ip, filename, size)
    except (OSError, ValueError):
        revision = None
    if (revision is not None and snapshot.get("moonraker_job_id")
            and revision == cached.get("file_revision")):
        return cached["gcode_sha256"]

    url = urllib.parse.quote(filename.lstrip("/"), safe="/")
    request = urllib.request.Request("http://" + printer_ip + ":7125/server/files/gcodes/" + url,
                                     headers={"User-Agent": "FFZ Sync", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(request, timeout=4) as response:
        raw = response.read(size + 1)
    if snapshot.get("moonraker_job_id") and _checkpoint_active_job(printer_ip, filename) != (
            snapshot["moonraker_job_id"], snapshot["moonraker_job_start"]):
        return
    if revision is not None and revision != _checkpoint_file_revision(printer_ip, filename, size):
        session["gcode_changed"] = True
        return
    if len(raw) != size:
        session["gcode_changed"] = True
        return
    digest = cached["gcode_sha256"] if raw == cached["raw"] else hashlib.sha256(raw).hexdigest()
    if session.get("gcode_sha256", digest) != digest:
        session["gcode_changed"] = True
        return
    session["gcode_sha256"] = digest
    cached.update(raw=raw, gcode_sha256=digest, file_revision=revision)
    return digest


def capture_print_progress_checkpoint(printer_ip, *, printer_id=None, verify_identity=None):
    """Persist progress snapshots for provisional and interrupted-job estimates.

    Snapshots persist independently of the nozzle registry, so an Orca shutdown
    or printer outage cannot accidentally alter permanent usage counters.
    The last printing snapshot is retained when the printer returns to standby.
    """
    if printer_id is None:
        _require_legacy_maintenance_writable()
    elif verify_identity is None or not verify_identity():
        raise ValueError("Unverified progress identity")
    key = printer_id if printer_id is not None else printer_ip
    base = "http://" + printer_ip + ":7125"
    query = "/printer/objects/query?virtual_sdcard&print_stats"
    request = urllib.request.Request(base + query, headers={"User-Agent": "FFZ Sync"})
    with urllib.request.urlopen(request, timeout=4) as response:
        status = json.load(response).get("result", {}).get("status", {})
    sd = status.get("virtual_sdcard", {})
    stats = status.get("print_stats", {})
    if stats.get("state") == "paused":
        return _checkpoint_sessions.get(key, {}).get("filename") == stats.get("filename")
    if stats.get("state") != "printing" or sd.get("is_active") is not True:
        _checkpoint_sessions.pop(key, None)
        _live_estimate_cache.pop(key, None)
        return False
    filename = stats.get("filename")
    position = sd.get("file_position")
    size = sd.get("file_size")
    if (not isinstance(filename, str) or not filename or
            type(position) is not int or type(size) is not int or
            size <= 0 or not 0 <= position <= size):
        return False
    snapshot = {
        "filename": filename,
        "file_position": position,
        "file_size": size,
        "progress": sd.get("progress"),
        "channel": sd.get("channel"),
        "print_duration": stats.get("print_duration"),
        "total_duration": stats.get("total_duration"),
        "filament_used": stats.get("filament_used"),
        "captured_at": time.time(),
        "note": "Diagnostic only; file_position is not proven to equal executed motion"
    }
    if printer_id is not None:
        try:
            job = _checkpoint_active_job(printer_ip, filename)
        except (OSError, ValueError):
            job = None
        if job:
            snapshot["moonraker_job_id"], snapshot["moonraker_job_start"] = job
    with _progress_lock:
        session = _progress_session(key, snapshot)
        if printer_id is not None:
            cached = _live_session_cache(key, session, snapshot)
            try:
                digest = _verify_checkpoint_gcode(printer_ip, snapshot, session, cached)
                if digest:
                    snapshot["gcode_sha256"] = digest
            except (OSError, ValueError):
                cached["valid"] = False
            if not snapshot.get("gcode_sha256"):
                cached.update(valid=False, last_position=None)
            if not verify_identity():
                _checkpoint_sessions.pop(key, None)
                _live_estimate_cache.pop(key, None)
                raise ValueError("Printer identity changed during progress capture")
        try:
            with open(PRINT_PROGRESS_PATH, "r", encoding="utf-8") as fh:
                document = json.load(fh)
            if not isinstance(document, dict):
                document = {}
        except (OSError, ValueError):
            document = {}
        document[key] = snapshot
        os.makedirs(USER_CONFIG_DIR, exist_ok=True)
        with open(PRINT_PROGRESS_PENDING_PATH, "w", encoding="utf-8") as fh:
            json.dump(document, fh, ensure_ascii=False, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(PRINT_PROGRESS_PENDING_PATH, PRINT_PROGRESS_PATH)
        try:
            _append_progress_diagnostic(key, snapshot, session)
        except Exception as exc:
            # Diagnostics must never interrupt existing checkpoint or nozzle logic.
            kind = type(exc).__name__
            if getattr(_append_progress_diagnostic, "_last_error", None) != kind:
                debug_event("WARN", "checkpoint_history_write_failed", error_type=kind)
            _append_progress_diagnostic._last_error = kind
        else:
            _append_progress_diagnostic._last_error = None
    try:
        if printer_id is None:
            capture_live_nozzle_estimate(printer_ip, snapshot)
        else:
            capture_live_nozzle_estimate(printer_ip, snapshot, printer_id=printer_id, verify_identity=verify_identity)
        cached = _live_estimate_cache.get(key)
        if cached and cached.get("first_seen") == snapshot["captured_at"]:
            elapsed = snapshot["total_duration"]
            if valid_extruder_number(elapsed):
                # Allow for Moonraker/Klipper reporting and polling latency.
                cached["estimated_start"] = snapshot["captured_at"] - elapsed - 5
    except Exception as exc:
        # Best effort only; never interrupt completed-job accounting.
        try:
            debug_event("INFO", "live_nozzle_estimate_unavailable", error_type=type(exc).__name__)
        except Exception:
            pass
    return True


def _history_checkpoint(registry, printer_ip):
    """Migrate beta.16's recorded jobs without replaying them."""
    checkpoints = registry.setdefault("history_checkpoints", {})
    existing = checkpoints.get(printer_ip)
    if isinstance(existing, dict) and isinstance(existing.get("last_processed_end_time"), (int, float)):
        return existing
    previous = [j for j in registry.get("usage_jobs", [])
                if j.get("job_key", "").startswith(printer_ip + ":")
                and isinstance(j.get("end_time"), (int, float))]
    if previous:
        newest = max(previous, key=lambda j: (j["end_time"], j.get("job_key", "")))
        return {"last_processed_end_time": newest["end_time"],
                "last_processed_job_id": newest["job_key"].split(":", 1)[-1]}
    return None


def _initial_nozzle_history_checkpoint(registry, printer_ip, ordered):
    """Find a safe first-install boundary without skipping trackable jobs.

    The first recorded physical-nozzle assignment is the earliest instant at
    which this registry could attribute a print. Only terminal jobs which
    FINISHED strictly before it are unambiguously pre-tracking. An overlapping
    job must remain blocked for investigation, not silently discarded.
    Existing checkpoints and previously credited jobs are never reset.
    """
    if _history_checkpoint(registry, printer_ip) is not None:
        return None
    assignment_times = [
        event["time"] for event in registry.get("assignment_history", [])
        if isinstance(event, dict) and event.get("printer_ip") == printer_ip
        and type(event.get("time")) in (int, float)
        and math.isfinite(event["time"])
    ]
    if not assignment_times:
        return None
    first_assignment = min(assignment_times)
    historical = [job for job in ordered if job["end_time"] < first_assignment]
    if not historical:
        return None
    last = historical[-1]  # ordered by (end_time, job_id)
    return {"last_processed_end_time": last["end_time"],
            "last_processed_job_id": str(last["job_id"])}


def _checkpoint_after(job, checkpoint):
    """Deterministic ordering by end_time, then job_id."""
    position = (job["end_time"], str(job["job_id"]))
    if checkpoint is None:
        return True
    return position > (checkpoint["last_processed_end_time"], str(checkpoint["last_processed_job_id"]))


def _parse_decimal_input(value):
    """Accept JSON numbers and localized decimal strings containing comma or period."""
    if isinstance(value, str):
        value = value.strip()
        if not re.fullmatch(r"[+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+)", value):
            raise ValueError("Invalid decimal number")
        value = float(value.replace(",", "."))
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Invalid decimal number")
    return float(value)


def _require_legacy_maintenance_writable():
    """Prevent old writers from diverging after global import or interrupted migration."""
    if MigrationJournal(USER_CONFIG_DIR).read() is not None:
        raise ValueError("Maintenance migration pending")
    if _component_registry.read().get("legacy_imports"):
        raise ValueError("Legacy maintenance writes disabled after global import")


def _apply_nozzle_edit(data, request, timestamp, owner):
    action = request.get("action")
    hours_correction = None
    assignment_change = None
    sync_nozzle_profile = False
    nozzles = data["nozzles"]
    assignments = data["assignments"]
    if action == "add":
        name = request.get("name")
        diameter = request.get("diameter")
        hours = request.get("hours", 0)
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 40:
            raise ValueError("Nozzle name must be 1-40 characters")
        diameter = _parse_decimal_input(diameter)
        hours = _parse_decimal_input(hours)
        if not 0.1 <= diameter <= 2.0:
            raise ValueError("Nozzle diameter must be 0.1-2.0 mm")
        if not 0 <= hours:
            raise ValueError("Invalid starting hours")
        nozzle_id = secrets.token_hex(8)
        nozzles.append({"id": nozzle_id, "name": name.strip(), "diameter": diameter,
                        "hours": round(float(hours), 4)})
    elif action == "edit":
        nozzle = next((n for n in nozzles if n.get("id") == request.get("id")), None)
        if nozzle is None:
            raise ValueError("Nozzle not found")
        name, diameter, hours = request.get("name"), request.get("diameter"), request.get("hours")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 40:
            raise ValueError("Invalid nozzle name")
        diameter = _parse_decimal_input(diameter)
        hours = _parse_decimal_input(hours)
        if not 0.1 <= diameter <= 2.0:
            raise ValueError("Invalid nozzle diameter")
        if not 0 <= hours:
            raise ValueError("Invalid nozzle hours")
        old_hours = float(nozzle.get("hours", 0))
        old_diameter = float(nozzle.get("diameter", 0))
        new_hours = round(float(hours), 4)
        nozzle.update(name=name.strip(), diameter=diameter, hours=new_hours)
        if (nozzle["id"] in assignments.values()
                and not math.isclose(old_diameter, diameter, rel_tol=0.0, abs_tol=1e-9)):
            sync_nozzle_profile = True
        if new_hours != old_hours:
            hours_correction = (nozzle["id"], old_hours, new_hours)
    elif action == "assign":
        slot, nozzle_id = request.get("slot"), request.get("id")
        if slot not in ("S1", "S2", "S3", "S4"):
            raise ValueError("Invalid slot")
        if nozzle_id is not None and not any(n.get("id") == nozzle_id for n in nozzles):
            raise ValueError("Nozzle not found")
        if nozzle_id is not None and any(k != slot and v == nozzle_id for k, v in assignments.items()):
            raise ValueError("Nozzle is already mounted in another slot")
        previous_id = assignments.get(slot)
        if previous_id == nozzle_id:
            # No actual assignment change: do not grow history or write/log.
            return None
        names_by_id = {n["id"]: n.get("name") for n in nozzles}
        if nozzle_id is None:
            assignments.pop(slot, None)
        else:
            assignments[slot] = nozzle_id
        data.setdefault("assignment_history", []).append({"slot": slot, "nozzle_id": nozzle_id,
            "time": timestamp, **owner})
        data["assignment_history"] = data["assignment_history"][-10000:]
        assignment_change = {
            "slot": slot,
            "previous": names_by_id.get(previous_id),
            "current": names_by_id.get(nozzle_id),
            "previous_nozzle_id": previous_id,
            "new_nozzle_id": nozzle_id,
        }
        sync_nozzle_profile = nozzle_id is not None
    elif action in ("service_interval", "record_service"):
        nozzle = next((n for n in nozzles if n.get("id") == request.get("id") and not n.get("archived")), None)
        if nozzle is None:
            raise ValueError("Nozzle not found")
        task = request.get("task", "cold_pull")
        if task not in ("cold_pull", "tip_cleaning"):
            raise ValueError("Invalid maintenance task")
        prefix = "" if task == "cold_pull" else "tip_"
        if action == "service_interval":
            interval = _parse_decimal_input(request.get("interval"))
            if interval < 0:
                raise ValueError("Invalid service interval")
            nozzle[prefix + "service_interval_hours"] = interval
        else:
            hours = float(nozzle.get("hours", 0))
            nozzle[prefix + "service_baseline_hours"] = hours
            nozzle.setdefault(prefix + "service_history", []).append({"time": time.time(), "hours": hours})
    elif action == "archive":
        nozzle_id = request.get("id")
        nozzle = next((n for n in nozzles if n.get("id") == nozzle_id), None)
        if nozzle is None or nozzle_id in assignments.values():
            raise ValueError("Nozzle not found or currently mounted")
        nozzle["archived"] = True
    else:
        raise ValueError("Unsupported nozzle action")
    return hours_correction, assignment_change, sync_nozzle_profile


def _global_nozzle_manager_view(data, printer_id):
    view = legacy_nozzle_view(data, printer_id)
    if view is None:
        raise ValueError("Confirm maintenance ownership for this printer")
    view["printer_id"] = printer_id
    for nozzle in view["nozzles"]:
        nozzle["archived"] = nozzle["status"] == "retired"
    return view


def update_nozzle_registry(request):
    action = request.get("action")
    now = time.time()
    if _component_registry.read().get("legacy_imports"):
        address, printer_id = _selected_maintenance_printer()
        if request.get("printer_id") != printer_id:
            raise ValueError("Reload Nozzle Manager for the selected printer")
        changes = None

        def apply(registry):
            nonlocal changes
            data = _global_nozzle_manager_view(registry, printer_id)
            changes = _apply_nozzle_edit(data, request, now, {"printer_id": printer_id})
            if changes is None:
                return registry
            if action == "assign":
                slot, nozzle_id = request["slot"], request.get("id")
                position = "nozzle:" + slot
                if position in registry["assignments"].get(printer_id, {}):
                    registry = unmount_component(registry, printer_id, slot, "nozzle", now)
                if nozzle_id is not None:
                    registry = assign_component(registry, nozzle_id, printer_id, slot, "nozzle", now)
            elif action == "archive":
                registry = set_stock_status(registry, request["id"], "retired")
            else:
                nozzle_id = data["nozzles"][-1]["id"] if action == "add" else request["id"]
                nozzle = next(item for item in data["nozzles"] if item["id"] == nozzle_id)
                if action == "add":
                    if nozzle_id in registry["components"]:
                        raise ValueError("Duplicate component ID")
                    nozzle.update(kind="nozzle", status="in_stock", tasks={})
                registry["components"][nozzle_id] = nozzle
            if _selected_maintenance_printer() != (address, printer_id):
                raise ValueError("Selected printer changed")
            return registry

        with _printer_registry.lock:
            data = _global_nozzle_manager_view(_component_registry.update(apply), printer_id)
    else:
        with _nozzle_lock:
            _require_legacy_maintenance_writable()
            if request.get("printer_id"):
                raise ValueError("Reload Nozzle Manager")
            data = read_nozzle_registry()
            changes = _apply_nozzle_edit(data, request, now, {"printer_ip": active_printer_connection()[1]})
            if changes is not None:
                write_nozzle_registry(data)
    if changes is None:
        return data
    hours_correction, assignment_change, sync_nozzle_profile = changes
    if hours_correction is not None:
        debug_event("INFO", "nozzle_hours_corrected", nozzle_id=hours_correction[0],
                    old_hours=hours_correction[1], new_hours=hours_correction[2])
    if assignment_change is not None:
        debug_event("INFO", "nozzle_assignment_changed", **assignment_change)
    else:
        debug_event("INFO", "nozzle_registry_updated", action=action)
    if sync_nozzle_profile:
        try:
            if data.get("printer_id") and _selected_maintenance_printer() != (address, printer_id):
                raise ValueError("Selected printer changed")
            sync_result = sync_orca_nozzle_diameters_from_registry(data)
            debug_event("INFO", "orca_nozzle_profile_synced", **sync_result)
            service = _active_core_service
            if service is not None and sync_result.get("changed"):
                service.nozzle_sync_pending = True
                service.settings_changed_event.set()
        except Exception as exc:
            # The FFZ registry remains authoritative. Never start filament sync
            # when Orca rejected the corresponding printer-preset update.
            debug_event("ERROR", "orca_nozzle_profile_sync_failed",
                        error=f"{type(exc).__name__}: {exc}",
                        auto_filament_sync_skipped=True)
    return data


# Experimental: nominal extrusion motion time per tool, not measured hot-nozzle hours.
_GCODE_PARAMS = re.compile(r"([XYZEFIJRP])\s*(-?(?:\d+(?:\.\d*)?|\.\d+))", re.I)

def estimate_multitool_extrusion(gcode_text, allow_empty=False):
    """Conservative G-code estimator. Return {tool: (seconds, moves)} or None.

    Reject incomplete/unsupported motion rather than silently miscrediting a nozzle.
    This measures commanded positive-extrusion motion only, not heating or idle time.
    """
    xyz = {"X": 0., "Y": 0., "Z": 0.}
    feed, tool, absolute_xyz, relative_e, e_position = 0., None, True, True, 0.
    by_tool = {}
    for raw in gcode_text.splitlines():
        line = raw.split(";", 1)[0].strip()
        if not line:
            continue
        cmd = line.split(None, 1)[0].upper()
        if re.fullmatch(r"T\d+", cmd):
            tool = int(cmd[1:])
            if tool not in range(4):
                return None
            continue
        if cmd == "G90": absolute_xyz = True; continue
        if cmd == "G91": absolute_xyz = False; continue
        if cmd == "M82": relative_e = False; continue
        if cmd == "M83": relative_e = True; continue
        if cmd == "G92":
            params = {k.upper(): float(v) for k,v in _GCODE_PARAMS.findall(line[len(cmd):])}
            for axis in xyz:
                if axis in params: xyz[axis] = params[axis]
            if "E" in params: e_position = params["E"]
            continue
        if cmd not in ("G0", "G1", "G2", "G3"):
            continue
        params = {k.upper(): float(v) for k,v in _GCODE_PARAMS.findall(line[len(cmd):])}
        if "F" in params: feed = params["F"]
        dest = {axis: (params[axis] if absolute_xyz else xyz[axis]+params[axis]) if axis in params else xyz[axis] for axis in xyz}
        de = (params["E"] if relative_e else params["E"]-e_position) if "E" in params else 0.
        if "E" in params and not relative_e: e_position = params["E"]
        dx,dy,dz = (dest[axis]-xyz[axis] for axis in ("X","Y","Z"))
        length = math.sqrt(dx*dx+dy*dy+dz*dz)
        if cmd in ("G2", "G3"):
            if "I" not in params and "J" not in params:
                return None
            cx,cy = xyz["X"]+params.get("I",0), xyz["Y"]+params.get("J",0)
            sx,sy,ex,ey = xyz["X"]-cx,xyz["Y"]-cy,dest["X"]-cx,dest["Y"]-cy
            radius = math.hypot(sx,sy)
            if radius < 1e-8: return None
            start,end = math.atan2(sy,sx),math.atan2(ey,ex)
            angle = ((end-start)%(2*math.pi)) if cmd == "G3" else ((start-end)%(2*math.pi))
            if angle < 1e-9: angle = 2*math.pi
            angle += 2*math.pi*max(0,int(params.get("P",1))-1)
            length = math.hypot(radius*angle,dz)
        if de > 1e-7:
            if tool is None or feed <= 0 or not math.isfinite(feed):
                return None
            seconds = (length if length > 1e-9 else de)/(feed/60.)
            if not math.isfinite(seconds) or seconds <= 0:
                return None
            total,moves = by_tool.get(tool,(0.,0))
            by_tool[tool] = (total+seconds,moves+1)
        xyz = dest
    return by_tool if allow_empty else (by_tool or None)


def estimate_gcode_prefix(raw, position, allow_empty=False):
    """Only complete lines; same estimator as completed-job accounting."""
    if type(position) is not int or not 0 <= position <= len(raw):
        return None
    prefix = raw[:position]
    if position < len(raw) and not prefix.endswith(b"\n"):
        prefix = prefix[:prefix.rfind(b"\n") + 1]
    return estimate_multitool_extrusion(prefix.decode("utf-8", "replace"), allow_empty=allow_empty)


def capture_live_nozzle_estimate(printer_ip, snapshot, *, printer_id=None, verify_identity=None):
    key = printer_id if printer_id is not None else printer_ip
    if printer_id is not None and (verify_identity is None or not verify_identity()):
        raise ValueError("Unverified live estimate identity")
    session = _checkpoint_sessions.get(key)
    if not session or session["filename"] != snapshot["filename"]:
        return
    sid = session["session"]
    cached = _live_session_cache(key, session, snapshot)
    if printer_id is not None and not snapshot.get("gcode_sha256"):
        cached["valid"] = False
        cached["last_position"] = None
        return
    if cached["raw"] is None:
        if time.monotonic() - cached["last_attempt"] < 60:
            return
        cached["last_attempt"] = time.monotonic()
        limit = 30 * 1024 * 1024
        if snapshot["file_size"] > limit:
            return
        filename = urllib.parse.quote(snapshot["filename"].lstrip("/"), safe="/")
        req = urllib.request.Request("http://" + printer_ip + ":7125/server/files/gcodes/" + filename,
                                     headers={"User-Agent": "FFZ Sync"})
        with urllib.request.urlopen(req, timeout=4) as response:
            raw = response.read(limit + 1)
        if len(raw) != snapshot["file_size"]:
            return
        cached["raw"] = raw
    if len(cached["raw"]) != snapshot["file_size"]:
        cached["valid"] = False
        return
    position = snapshot["file_position"]
    if position == cached["last_position"]:
        return
    # Recalculate from the beginning, never accumulate overlapping prefixes.
    estimate = estimate_gcode_prefix(cached["raw"], position)
    if printer_id is not None:
        if not verify_identity():
            _live_estimate_cache.pop(key, None)
            raise ValueError("Printer identity changed during live estimate")
        positions = _component_registry.read()["assignments"].get(printer_id, {})
        assignments = {p.split(":", 1)[1]: cid for p, cid in positions.items()
                       if p.startswith("nozzle:")}
    else:
        with _nozzle_lock:
            registry = read_nozzle_registry()
            assignments = dict(registry.get("assignments", {}))
    if "assignments" not in cached:
        cached["assignments"] = assignments
    if assignments != cached["assignments"]:
        cached["assignment_changed"] = True
    tools = {"S" + str(tool + 1): {"estimated_hours": round(seconds / 3600., 6),
             "moves": moves, "observed_nozzle_id": None if cached.get("assignment_changed") else assignments.get("S" + str(tool + 1))}
             for tool, (seconds, moves) in sorted((estimate or {}).items())}
    cached.update(last_position=position, last_seen=snapshot["captured_at"], tools=tools, valid=estimate is not None)
    if read_persistent_config().get("verbose_live_nozzle_diagnostics") is True:
        debug_event("INFO", "live_nozzle_estimate", session_id=sid, file_position=position,
                file_size=snapshot["file_size"], valid=estimate is not None, tools=tools,
                note="Provisional G-code prefix; observed assignments only; not executed motion or credited hours")


def compare_live_nozzle_estimate(printer_ip, job_id, filename, start, end, planned):
    cached = _live_estimate_cache.get(printer_ip)
    if not cached or cached["filename"] != filename or not start <= cached["first_seen"] <= cached.get("last_seen", 0) <= end:
        return
    final = {slot: {"nozzle_id": nozzle["id"], "estimated_hours": round(seconds / 3600., 6), "moves": moves}
             for slot, nozzle, seconds, moves in planned}
    debug_event("INFO", "live_nozzle_final_comparison", job_id=job_id, session_id=cached["session"],
                file_position=cached["last_position"], provisional=cached["tools"], final=final)
    _live_estimate_cache.pop(printer_ip, None)


def estimate_single_tool_extrusion(gcode_text):
    """Backward-compatible wrapper for legacy callers."""
    result = estimate_multitool_extrusion(gcode_text)
    if result is None or len(result) != 1:
        return None
    tool,(seconds,moves) = next(iter(result.items()))
    return tool,seconds,moves


def interrupted_checkpoint(printer_ip, job):
    """Find the newest persisted observation within this exact job window."""
    key = hashlib.sha256(printer_ip.encode("utf-8")).hexdigest()[:12]
    candidates = []
    def consider(row):
        if (row.get("moonraker_job_id", str(job.get("job_id"))) == str(job.get("job_id")) and
                row.get("moonraker_job_start", job["start_time"]) == job["start_time"] and
                row.get("filename") == job["filename"] and
                job["start_time"] <= row.get("captured_at", -1) <= job["end_time"] and
                type(row.get("file_position")) is int and type(row.get("file_size")) is int and
                0 <= row["file_position"] <= row["file_size"]):
            candidates.append(row)
    with _progress_lock:
        try:
            with open(PRINT_PROGRESS_PATH, encoding="utf-8") as fh:
                consider(json.load(fh).get(printer_ip, {}))
        except (OSError, ValueError, TypeError):
            pass
        for name in os.listdir(CHECKPOINT_HISTORY_DIR) if os.path.isdir(CHECKPOINT_HISTORY_DIR) else []:
            if not name.startswith("print_") or not name.endswith(".jsonl"):
                continue
            with open(os.path.join(CHECKPOINT_HISTORY_DIR, name), encoding="utf-8") as fh:
                for line in fh:
                    try:
                        row = json.loads(line)
                        if row.get("printer_key") == key:
                            consider(row)
                    except (ValueError, TypeError):
                        continue
    return max(candidates, key=lambda r:r["captured_at"], default=None)


def _global_checkpoint_covered(row, owners, registry):
    printer_id = owners.get(row["printer_key"])
    if printer_id is None:
        return False
    captured = row["captured_at"]
    pending = registry.get("unresolved_jobs", {}).get(printer_id, {})
    if any(job["start"] <= captured <= job["end"] for job in pending.values()):
        return False
    ledger = registry.get("accounted_jobs", {}).get(printer_id, {})
    nozzles, extruders = ledger.get("nozzle", {}), ledger.get("extruder", {})
    job_id = row.get("moonraker_job_id")
    shared = [job_id] if job_id else nozzles.keys() & extruders.keys()
    for jid in shared:
        nozzle, extruder = nozzles.get(jid), extruders.get(jid)
        if nozzle and extruder and (nozzle["start"], nozzle["end"]) == (extruder["start"], extruder["end"]):
            if nozzle["start"] <= captured <= nozzle["end"] and row.get("moonraker_job_start", nozzle["start"]) == nozzle["start"]:
                return True
    return False


def cleanup_checkpoints():
    """Only remove diagnostic files covered by both component ledgers."""
    if MigrationJournal(USER_CONFIG_DIR).read() is not None:
        raise ValueError("Maintenance migration pending")
    config = normalize_config(read_persistent_config())
    global_registry = _component_registry.read()
    owners = {hashlib.sha256(pid.encode("utf-8")).hexdigest()[:12]: pid
              for pid in global_registry.get("legacy_imports", {})}
    checkpoints = {}
    extruder_checkpoints = {}
    if not owners:
        with _nozzle_lock:
            registry = read_nozzle_registry()
            checkpoints = {hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]: cp
                           for key, cp in registry.get("history_checkpoints", {}).items()}
        extruder_checkpoints = {
            hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]: cutoff
            for key, cutoff in _extruders.retention_cutoffs().items()
        }
    with _progress_lock:
        if not os.path.isdir(CHECKPOINT_HISTORY_DIR):
            return 0
        active = {v["session"] for v in _checkpoint_sessions.values()}
        files = []
        for name in os.listdir(CHECKPOINT_HISTORY_DIR):
            if not name.startswith("print_") or not name.endswith(".jsonl"):
                continue
            path = os.path.join(CHECKPOINT_HISTORY_DIR, name)
            if not os.path.isfile(path):
                continue
            safe = False
            try:
                with open(path, encoding="utf-8") as fh:
                    rows = [json.loads(line) for line in fh]
                if rows and name[6:-6] not in active:
                    if owners:
                        safe = all(_global_checkpoint_covered(row, owners, global_registry) for row in rows)
                    else:
                        safe = all(
                            row["captured_at"] <= checkpoints.get(row["printer_key"], {}).get("last_processed_end_time", -1)
                            and row["captured_at"] <= extruder_checkpoints.get(row["printer_key"], float("inf"))
                            for row in rows)
            except (OSError, ValueError, KeyError, TypeError):
                pass
            files.append((os.path.getmtime(path), path, safe))
        remaining = len(files)
        removed = 0
        for modified, path, safe in sorted(files):
            if safe and (time.time()-modified > config["checkpoint_days"]*86400 or remaining > config["checkpoint_count"]):
                os.remove(path); remaining -= 1; removed += 1
        return removed


def _estimate_history_job(printer_ip, job, coverage=True, *, printer_id=None):
    """Use one G-code estimation path for physical nozzles and extruders."""
    partial = job["status"] != "completed"
    observation = interrupted_checkpoint(printer_id if printer_id is not None else printer_ip, job) if partial else None
    if partial and (not coverage or not observation or job.get("filament_used") == 0):
        return {}
    if not coverage:
        return None
    filename = urllib.parse.quote(job["filename"].lstrip("/"), safe="/")
    request = urllib.request.Request(
        "http://" + printer_ip + ":7125/server/files/gcodes/" + filename,
        headers={"User-Agent": "FFZ Sync"})
    limit = 30 * 1024 * 1024
    with urllib.request.urlopen(request, timeout=10) as response:
        raw = response.read(limit + 1)
    if len(raw) > limit:
        return None
    if partial:
        if printer_id is not None and observation.get("gcode_sha256") != hashlib.sha256(raw).hexdigest():
            return None
        if len(raw) == observation["file_size"]:
            return estimate_gcode_prefix(raw, observation["file_position"], allow_empty=True)
        return None
    return estimate_multitool_extrusion(raw.decode("utf-8", "replace"))


def _global_live_extruder_tools(printer_id, tools):
    if not tools:
        return {}
    cached = _live_estimate_cache.get(printer_id, {})
    start = cached.get("estimated_start")
    if start is None:
        return {}
    data = _component_registry.read()
    end = time.time()
    result = {}
    for slot, tool in tools.items():
        position = "extruder:" + slot
        if any(event["printer_id"] == printer_id and event["position"] == position
               and start < event["time"] <= end for event in data["assignment_history"]):
            continue
        cid = component_at(data, printer_id, slot, "extruder", start)
        if cid and data["assignments"].get(printer_id, {}).get(position) == cid:
            result[cid] = tool["estimated_hours"]
    return result


def _live_extruder_tools(printer_ip, tools):
    if not tools:
        return {}
    cached = _live_estimate_cache.get(printer_ip, {})
    start = cached.get("estimated_start")
    data = _extruders.view(printer_ip)["registry"]
    if not data or start is None or start < data["reference"]["time"]:
        return {}
    assignments = _extruders.assignments_for_job(data, start, time.time())
    return {component_id: tools[slot]["estimated_hours"]
            for slot, component_id in assignments.items() if component_id and slot in tools}


def _maintenance_moonraker_request(address, endpoint):
    request = urllib.request.Request(
        "http://" + address + ":7125" + endpoint,
        headers={"User-Agent": "FFZ Sync"})
    with urllib.request.urlopen(request, timeout=4) as response:
        return json.load(response)


def _maintenance_migration_options():
    name, address = active_printer_connection()
    if not address or not printer_host_declared(address):
        raise ValueError("Select a printer with Moonraker access")
    if MigrationJournal(USER_CONFIG_DIR).read() is not None:
        raise ValueError("Maintenance migration recovery is pending")
    evidence = read_hardware_identity(address, _maintenance_moonraker_request)
    decision = _printer_registry.resolve(evidence)
    data = _component_registry.read()
    pid = decision.get("printer_id")
    if decision["status"] == "matched":
        decision["status"] = "ready" if pid in data.get("legacy_imports", {}) else "migration_required"
    sources = {}
    needs_nozzle_owner = False
    if decision["status"] in ("unregistered", "migration_required"):
        for key, snapshot in _extruders.read_raw().items():
            sources[key] = {"extruders": len(snapshot.get("extruders", [])), "nozzles": 0}
        if not data.get("legacy_imports"):
            nozzles = read_nozzle_registry_raw()
            keys = {event["printer_ip"] for event in nozzles.get("assignment_history", [])
                    if event.get("printer_ip")}
            keys.update(nozzles.get("history_checkpoints", {}))
            keys.update(job["job_key"].rsplit(":", 1)[0] for job in nozzles.get("usage_jobs", [])
                        if ":" in job.get("job_key", ""))
            if len(keys) > 1:
                raise ValueError("Legacy nozzle records have mixed ownership. Review the source records before migration.")
            if nozzles["nozzles"]:
                needs_nozzle_owner = True
                nozzle_source = next(iter(keys), None)
                if nozzle_source:
                    sources.setdefault(nozzle_source, {"extruders": 0})["nozzles"] = len(nozzles["nozzles"])
                else:
                    for source in sources.values():
                        source["nozzles"] = len(nozzles["nozzles"])
                    if not sources:
                        sources["local-nozzle-inventory"] = {"extruders": 0, "nozzles": len(nozzles["nozzles"])}
                if nozzle_source:
                    sources = {nozzle_source: sources[nozzle_source]}
        claimed = {key for record in _printer_registry.read().values()
                   for key in record.get("migrated_legacy_keys", [])}
        sources = {key: counts for key, counts in sources.items() if key not in claimed}
    return address, evidence, {"printer_name": name, "sources": sources,
                               "allow_new": not needs_nozzle_owner, **decision}


def _maintenance_migration_request(server, request):
    action = request.get("action")
    with server.maintenance_migration_lock:
        address, evidence, options = _maintenance_migration_options()
        if action == "review":
            token = secrets.token_urlsafe(24)
            server.maintenance_migration_proposal = (token, address, evidence, options)
            return {**options, "token": token}
        if action != "confirm" or request.get("confirmed") is not True:
            raise ValueError("Confirm ownership before changing the registry")
        proposal = getattr(server, "maintenance_migration_proposal", None)
        if proposal != (request.get("token"), address, evidence, options):
            raise ValueError("The printer or legacy records changed. Review ownership again.")
        server.maintenance_migration_proposal = None
        status, pid = options["status"], options.get("printer_id")
        if status == "confirmation_required":
            _printer_registry.confirm_identity(pid, evidence)
            return {"status": "identity_confirmed"}
        if status not in ("unregistered", "migration_required"):
            raise ValueError("Maintenance identity: " + status)
        key = request.get("source")
        if not isinstance(key, str) or (key not in options["sources"] and
                                        (key != "" or not options["allow_new"])):
            raise ValueError("Select the legacy records owned by this printer")
        with _printer_registry.lock:
            if active_printer_connection()[1] != address or read_hardware_identity(
                    address, _maintenance_moonraker_request) != evidence:
                raise ValueError("Selected printer changed")
            resolved = _printer_registry.resolve(evidence, register=True)
            if resolved["status"] not in ("matched", "registered"):
                raise ValueError("Maintenance identity: " + resolved["status"])
            pid = resolved["printer_id"]
            result = import_from_readers(_maintenance_migration_coordinator(), pid,
                                         key or "new:" + pid, confirmed=True)
        if result != "completed":
            raise ValueError("Maintenance migration: " + result)
        return {"status": "ready", "printer_id": pid}


def _selected_maintenance_printer():
    address = active_printer_connection()[1]
    if not address or not printer_host_declared(address):
        raise ValueError("Select a printer with Moonraker access")
    decision = maintenance_identity(_printer_registry, address, _maintenance_moonraker_request,
                                    _component_registry, MigrationJournal(USER_CONFIG_DIR))
    if decision["status"] != "ready":
        raise ValueError("Maintenance identity: " + decision["status"])
    return address, decision["printer_id"]


def _global_extruder_manager_view(registry, printer_id):
    view = legacy_extruder_view(registry, printer_id)
    if view is None:
        raise ValueError("Confirm maintenance ownership for this printer")
    view["extruders"] = [dict(item) for item in registry["components"].values()
                         if item["kind"] == "extruder" and item["status"] in ("mounted", "in_stock")]
    activity = view.get("activity", {})
    failure = _global_activity_failures.get(printer_id)
    if failure and failure[0] == datetime.date.today().isoformat():
        activity = {**activity, "error": failure[2]}
    return {"printer": printer_id, "registry": view if "reference" in view else None,
            "activity": activity, "scan_status": ""}


def _update_global_extruders(address, printer_id, request):
    now = time.time()
    action = request.get("action")
    if action == "prepare":
        if _global_extruder_manager_view(_component_registry.read(), printer_id)["registry"]:
            raise ValueError("Extruders have already been initialized")
        proposal = _extruders.prepare(printer_id, True, address=address)
        if _selected_maintenance_printer() != (address, printer_id):
            raise ValueError("Selected printer changed")
        return {"proposal": proposal}

    activity = None
    if action == "activity":
        view = _global_extruder_manager_view(_component_registry.read(), printer_id)
        today = datetime.date.fromtimestamp(now).isoformat()
        failure = _global_activity_failures.get(printer_id)
        if (not view["registry"] or view["activity"].get("calculation_date") == today or
                (failure and failure[0] == today and time.monotonic() - failure[1] < 300)):
            return view
        try:
            activity = recent_print_usage(address, now)
            activity.update(calculation_date=today, calculated_at=now)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            _global_activity_failures[printer_id] = (today, time.monotonic(), str(exc))
            view["activity"] = {**view["activity"], "error": str(exc)}
            return view
        _global_activity_failures.pop(printer_id, None)

    def apply(registry):
        if _selected_maintenance_printer() != (address, printer_id):
            raise ValueError("Selected printer changed")
        accounting = registry["legacy_accounting"][printer_id]["extruders"]
        if activity is not None:
            accounting["activity"] = activity
            return registry
        # The projection is detached before applying the same edits as the legacy manager.
        view = legacy_extruder_view(registry, printer_id)
        view["extruders"] = [copy.deepcopy(item) for item in registry["components"].values()
                             if item["kind"] == "extruder" and item["status"] in ("mounted", "in_stock")]
        original = dict(view["assignments"])
        count = len(view["extruders"])
        data = _extruders.apply_edit(view if "reference" in view else None, printer_id, request, now)
        if action in ("initialize", "add"):
            fresh = data["extruders"] if action == "initialize" else data["extruders"][count:]
            for item in fresh:
                if item["id"] in registry["components"]:
                    raise ValueError("Duplicate component ID")
                registry["components"][item["id"]] = dict(item, kind="extruder", status="in_stock")
        elif action in ("edit", "service", "interval"):
            item = next(item for item in data["extruders"] if item["id"] == request["id"])
            registry["components"][item["id"]] = item
        desired = data["assignments"]
        for slot, old_id in original.items():
            if old_id is not None and old_id != desired.get(slot):
                registry = unmount_component(registry, printer_id, slot, "extruder", now)
        for slot, new_id in desired.items():
            if new_id is not None and new_id != original.get(slot):
                stamp = data["reference"]["time"] if action == "initialize" else now
                registry = assign_component(registry, new_id, printer_id, slot, "extruder", stamp)
        registry["legacy_accounting"][printer_id]["extruders"] = {
            key: value for key, value in data.items()
            if key not in ("extruders", "assignments", "assignment_history")}
        return registry

    with _printer_registry.lock, _extruders.lock:
        registry = _component_registry.update(apply)
    return _global_extruder_manager_view(registry, printer_id)


def _scan_migrated_component_history(address, *, expected_printer_id=None):
    with _global_history_lock:
        return _scan_verified_component_history(address, expected_printer_id)


def _scan_verified_component_history(address, expected_printer_id):
    """Use only fresh hardware identity for global accounting."""
    def resolve():
        return maintenance_identity(_printer_registry, address,
                                    _maintenance_moonraker_request,
                                    _component_registry, MigrationJournal(USER_CONFIG_DIR))
    decision = resolve()
    if decision["status"] != "ready":
        raise ValueError("Maintenance identity: " + decision["status"])
    pid = decision["printer_id"]
    if expected_printer_id is not None and pid != expected_printer_id:
        raise ValueError("Selected printer changed")
    def verify():
        current = resolve()
        return current.get("status") == "ready" and current.get("printer_id") == pid
    jobs = _maintenance_moonraker_request(address, "/server/history/list?limit=50")["result"]["jobs"]
    def estimate(job):
        if job["status"] != "completed" and not interrupted_checkpoint(pid, job):
            return None
        try:
            result = _estimate_history_job(address, job, printer_id=pid)
        except urllib.error.HTTPError as error:
            if error.code in (404, 410):
                return None
            raise
        return None if result is None else {tool: value[0] for tool, value in result.items()}
    if not verify():
        raise ValueError("Printer identity changed during history retrieval")
    return scan_global_history(_component_registry, pid, jobs, estimate, verify)


def update_nozzle_usage_from_history(printer_ip):
    """Scan completed jobs in completion order with a per-printer checkpoint.

    The nozzle-hour increment and checkpoint are written to the SAME JSON
    snapshot. An unreadable job or failed save halts advancement for this scan.
    """
    _require_legacy_maintenance_writable()
    with _nozzle_lock:
        registry = read_nozzle_registry()
        events = registry.get("assignment_history", [])
        if not events:
            _nozzle_history_diagnostic(printer_ip, "no_assignment_history")
            return
        checkpoint = _history_checkpoint(registry, printer_ip)
        # Persist a legacy beta.16 checkpoint immediately, even when there are
        # no newer jobs. Keep the legacy usage_jobs list intact for recovery.
        # This write changes checkpoint metadata only, never nozzle hours.
        if checkpoint is not None and printer_ip not in registry.get("history_checkpoints", {}):
            registry.setdefault("history_checkpoints", {})[printer_ip] = dict(checkpoint)
            write_nozzle_registry(registry)
            debug_event("INFO", "nozzle_history_checkpoint_migrated", printer_ip=printer_ip,
                        last_job_id=checkpoint["last_processed_job_id"],
                        last_end_time=checkpoint["last_processed_end_time"])
    base = "http://" + printer_ip + ":7125"
    req = urllib.request.Request(base + "/server/history/list?limit=50", headers={"User-Agent":"FFZ Sync"})
    with urllib.request.urlopen(req, timeout=4) as response:
        jobs = json.load(response).get("result", {}).get("jobs", [])
    completed = sum(1 for j in jobs if j.get("status") == "completed")
    eligible = assigned = recorded = 0
    ordered = sorted((j for j in jobs if j.get("status") in ("completed", "cancelled", "error")
                      and isinstance(j.get("end_time"), (int, float))
                      and isinstance(j.get("start_time"), (int, float))
                      and j.get("job_id") and isinstance(j.get("filename"), str)),
                     key=lambda j: (j["end_time"], str(j["job_id"])))
    # On a fresh installation, obsolete terminal jobs must not prevent the
    # first trackable job from being credited. Establish a per-printer baseline
    # only for jobs ending BEFORE the first recorded nozzle assignment.
    # Persist the boundary atomically and never replace an existing checkpoint.
    with _nozzle_lock:
        registry = read_nozzle_registry()
        if _history_checkpoint(registry, printer_ip) is None:
            baseline = _initial_nozzle_history_checkpoint(registry, printer_ip, ordered)
            if baseline is not None:
                registry.setdefault("history_checkpoints", {})[printer_ip] = baseline
                write_nozzle_registry(registry)
                checkpoint = baseline
                debug_event("INFO", "nozzle_history_baseline_initialized",
                            printer_ip=printer_ip,
                            last_job_id=baseline["last_processed_job_id"],
                            last_end_time=baseline["last_processed_end_time"])
    if checkpoint and ordered and (ordered[0]["end_time"], str(ordered[0]["job_id"])) > (checkpoint["last_processed_end_time"], str(checkpoint["last_processed_job_id"])):
        # The last 50 history records do not contain the checkpoint. This is
        # normal for busy printers, but cannot prove no jobs fell off the list.
        debug_event("WARN", "nozzle_history_checkpoint_outside_window", printer_ip=printer_ip,
                    last_job_id=checkpoint["last_processed_job_id"])
    for job in ordered:
        job_id, start, end, filename = str(job["job_id"]), job["start_time"], job["end_time"], job["filename"]
        with _nozzle_lock:
            registry = read_nozzle_registry()
            checkpoint = _history_checkpoint(registry, printer_ip)
            if not _checkpoint_after(job, checkpoint):
                continue
            eligible += 1
            events = registry.get("assignment_history", [])
            coverage = any(isinstance(e.get("time"), (int, float)) and e["time"] <= start
                           and e.get("printer_ip") == printer_ip for e in events)
            if coverage:
                assigned += 1
        partial = job.get("status") != "completed"
        try:
            estimate = _estimate_history_job(printer_ip, job, coverage)
        except OSError as exc:
            debug_event("WARN", "nozzle_history_scan_blocked", job_id=job_id,
                        reason="gcode_unavailable", error=str(exc)[:140])
            break
        if estimate is None:
            debug_event("WARN", "nozzle_history_scan_blocked", job_id=job_id,
                        reason="no_assignment_coverage_or_unsupported_gcode")
            break  # Do not skip uncredited jobs by advancing the checkpoint.
        with _nozzle_lock:
            registry = read_nozzle_registry()
            checkpoint = _history_checkpoint(registry, printer_ip)
            if not _checkpoint_after(job, checkpoint):
                continue
            key = printer_ip + ":" + job_id
            if any(j.get("job_key") == key for j in registry.get("usage_jobs", [])):
                # Already credited by a previous version or an explicit backfill.
                registry.setdefault("history_checkpoints", {})[printer_ip] = {
                    "last_processed_end_time": end, "last_processed_job_id": job_id}
                write_nozzle_registry(registry)
                continue
            planned = []
            for tool,(seconds,moves) in sorted(estimate.items()):
                slot = "S" + str(tool+1)
                slot_events = sorted((e for e in registry.get("assignment_history", [])
                    if e.get("slot") == slot and e.get("printer_ip") == printer_ip
                    and isinstance(e.get("time"),(int,float))),key=lambda e:e["time"])
                before = [e for e in slot_events if e["time"] <= start]
                during = [e for e in slot_events if start < e["time"] <= end]
                nozzle_id = before[-1].get("nozzle_id") if before else None
                nozzle = next((n for n in registry["nozzles"] if n.get("id") == nozzle_id),None)
                if (during or nozzle is None or registry["assignments"].get(slot) != nozzle_id
                        or not 0 < seconds <= job.get("print_duration",0)):
                    planned = []
                    break
                planned.append((slot,nozzle,seconds,moves))
            if (not planned and estimate != {}) or sum(x[2] for x in planned) > job.get("print_duration",0):
                debug_event("WARN", "nozzle_history_scan_blocked", job_id=job_id,
                            reason="physical_nozzle_assignment_or_duration_invalid")
                break
            # One atomic registry snapshot: all nozzle hours, per-job dedup and checkpoint.
            for slot,nozzle,seconds,moves in planned:
                hours = round(seconds/3600.,6)
                nozzle["hours"] = round(float(nozzle.get("hours",0))+hours,4)
                registry.setdefault("usage_jobs", []).append({
                    "job_key":key,"filename":filename,"nozzle_id":nozzle["id"],
                    "slot":slot,"estimated_hours":hours,"start_time":start,
                    "end_time":end,"method":"nominal_gcode_prefix_v1" if partial else "nominal_gcode_multitool_v1","moves":moves})
            registry.setdefault("history_checkpoints", {})[printer_ip] = {
                "last_processed_end_time":end,"last_processed_job_id":job_id}
            write_nozzle_registry(registry)
        recorded += 1
        for slot,nozzle,seconds,moves in planned:
            debug_event("INFO", "nozzle_usage_recorded", job_id=job_id, slot=slot,
                        nozzle_id=nozzle["id"], estimated_hours=round(seconds/3600.,6), moves=moves)
        try:
            compare_live_nozzle_estimate(printer_ip, job_id, filename, start, end, planned)
        except Exception:
            pass  # Never affect committed history.
    _nozzle_history_diagnostic(printer_ip, "scan", jobs=len(jobs), completed=completed,
                               candidates=eligible, assignment_coverage=assigned,
                               newly_recorded=recorded)


def _nozzle_history_diagnostic(printer_ip, state, **details):
    """Bounded scan summary for debugging silent nozzle-history checks."""
    key = (printer_ip, state, tuple(sorted(details.items())))
    now = time.monotonic()
    seen = getattr(_nozzle_history_diagnostic, "_successful", set())
    first = state == "scan" and printer_ip not in seen
    if first:
        seen.add(printer_ip)
        _nozzle_history_diagnostic._successful = seen
    previous = getattr(_nozzle_history_diagnostic, "_last", None)
    if not first and previous is not None and previous[0] == key and now - previous[1] < 300:
        return
    _nozzle_history_diagnostic._last = (key, now)
    # Routine empty scans are expected; keep INFO for meaningful changes.
    if not first and state == "scan" and not details.get("candidates") and not details.get("newly_recorded"):
        return
    debug_event("INFO", "nozzle_history_checked", state=state, **details)

# A loopback-only, read-only status bridge for the embedded Config UI.
# The server is created once per capability instance and uses an OS-selected port.
class _ApplyStatusHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        endpoint = self.path.split("?", 1)[0]
        if endpoint not in ("/apply-result", "/debug-log", "/lane-status", "/spoolman-test", "/nozzles", "/extruders"):
            self.send_error(404)
            return
        if endpoint in ("/extruders", "/nozzles"):
            try:
                _, printer_id = _selected_maintenance_printer()
                registry = _component_registry.read()
                view = (_global_extruder_manager_view(registry, printer_id)
                        if endpoint == "/extruders" else _global_nozzle_manager_view(registry, printer_id))
                self._settings_reply(200, view)
            except (OSError, ValueError, KeyError) as exc:
                self._settings_reply(400, {"ok": False, "error": str(exc)})
            return
        if endpoint == "/spoolman-test":
            try:
                url = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("url", [""])[0]
                url = validate_spoolman_url(url)
                payload_obj = fetch_spoolman_json(url + "/api/v1/spool?limit=1", timeout=3)
                result = {"ok": True, "message": "Spoolman responded", "response": payload_obj}
            except Exception as exc:
                result = {"ok": False, "message": str(exc)}
            payload = json.dumps(result, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        source = (debug_log_path if endpoint == "/debug-log" else
                  status_path if endpoint == "/lane-status" else apply_result_path)
        try:
            with open(source, "r", encoding="utf-8") as fh:
                result = json.load(fh)
        except (OSError, ValueError) as exc:
            if endpoint == "/lane-status":
                result = {"status": "Local Status Unavailable", "error": type(exc).__name__,
                          "mapped_slots": {}, "transient_local_read_error": True}
            else:
                result = [] if endpoint == "/debug-log" else {"status": "No apply request processed yet"}
        payload = json.dumps(result, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store, max-age=0")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_OPTIONS(self):
        if self.path.split("?", 1)[0] not in ("/save-settings", "/sync-now", "/request-printer-access", "/request-spoolman-access", "/nozzles", "/edit-spool", "/cleanup-checkpoints", "/refresh-diagnostic", "/extruders", "/unresolved-jobs", "/maintenance-migration"):
            self.send_error(404)
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-FFZSync-Token")
        self.end_headers()

    def do_POST(self):
        if self.path.split("?", 1)[0] == "/maintenance-migration":
            if not secrets.compare_digest(self.headers.get("X-FFZSync-Token", ""), self.server.settings_token):
                self._settings_reply(403, {"ok": False, "error": "Unauthorized maintenance request"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 4096:
                    raise ValueError("Invalid migration request size")
                request = json.loads(self.rfile.read(length))
                if not isinstance(request, dict):
                    raise ValueError("Invalid migration request")
                result = _maintenance_migration_request(self.server, request)
                self._settings_reply(200, {"ok": True, **result})
            except (OSError, ValueError, KeyError, TypeError) as exc:
                self._settings_reply(400, {"ok": False, "error": str(exc)})
            return
        if self.path.split("?", 1)[0] == "/unresolved-jobs":
            if not secrets.compare_digest(self.headers.get("X-FFZSync-Token", ""), self.server.settings_token):
                self._settings_reply(403, {"ok": False, "error": "Unauthorized maintenance request"})
                return
            try:
                address, printer_id = _selected_maintenance_printer()
                action = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("action", ["list"])[0]
                if action == "retry":
                    _scan_migrated_component_history(address, expected_printer_id=printer_id)
                elif action != "list":
                    raise ValueError("Unknown maintenance action")
                if _selected_maintenance_printer() != (address, printer_id):
                    raise ValueError("Selected printer changed")
                jobs = _component_registry.read().get("unresolved_jobs", {}).get(printer_id, {})
                rows = [{"job_id": jid, **job} for jid, job in sorted(
                    jobs.items(), key=lambda entry: (entry[1]["end"], entry[0]), reverse=True)]
                self._settings_reply(200, {"ok": True, "jobs": rows})
            except (OSError, ValueError, KeyError) as exc:
                self._settings_reply(400, {"ok": False, "error": str(exc)})
            return
        if self.path.split("?", 1)[0] == "/extruders":
            if not secrets.compare_digest(self.headers.get("X-FFZSync-Token", ""), self.server.settings_token):
                self._settings_reply(403, {"ok": False, "error": "Unauthorized extruder request"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 4096:
                    raise ValueError("Invalid extruder request size")
                request = json.loads(self.rfile.read(length))
                if not isinstance(request, dict):
                    raise ValueError("Invalid extruder request")
                address, printer_id = _selected_maintenance_printer()
                if request.get("printer") != printer_id:
                    raise ValueError("Reload Extruder Manager for the selected printer")
                result = _update_global_extruders(address, printer_id, request)
                self._settings_reply(200, {"ok": True, **result})
            except (ValueError, KeyError, TypeError) as exc:
                self._settings_reply(400, {"ok": False, "error": str(exc)})
            except OSError:
                self._settings_reply(500, {"ok": False, "error": "Could not save extruder registry"})
            return
        if self.path.split("?", 1)[0] == "/refresh-diagnostic":
            if not secrets.compare_digest(self.headers.get("X-FFZSync-Token", ""), self.server.settings_token):
                self._settings_reply(403, {"ok": False, "error": "Unauthorized"}); return
            try:
                self._settings_reply(200, {"ok": True, "diagnostic": FFZSyncCapability._collect_preset_diagnostic(None)})
            except Exception as exc:
                self._settings_reply(500, {"ok": False, "error": str(exc)})
            return
        if self.path.split("?", 1)[0] == "/cleanup-checkpoints":
            if not secrets.compare_digest(self.headers.get("X-FFZSync-Token", ""), self.server.settings_token):
                self._settings_reply(403, {"ok": False, "error": "Unauthorized"}); return
            try:
                removed = cleanup_checkpoints()
                debug_event("INFO", "checkpoint_cleanup_completed", source="manual", removed=removed)
                self._settings_reply(200, {"ok": True, "removed": removed})
            except OSError as exc:
                debug_event("WARN", "checkpoint_cleanup_failed", source="manual", reason=str(exc))
                self._settings_reply(500, {"ok": False, "error": str(exc)})
            return
        if self.path.split("?", 1)[0] == "/edit-spool":
            if not secrets.compare_digest(self.headers.get("X-FFZSync-Token", ""), self.server.settings_token):
                self._settings_reply(403, {"ok": False, "error": "Unauthorized spool edit"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 1024:
                    raise ValueError("Invalid spool edit size")
                request = json.loads(self.rfile.read(length))
                if not isinstance(request, dict):
                    raise ValueError("Invalid spool edit request")
                slot = request.get("slot")
                spool_id = request.get("spool_id")
                grams = request.get("remaining_weight")
                if slot not in ("S1", "S2", "S3", "S4") or type(spool_id) is not int or spool_id <= 0:
                    raise ValueError("Invalid channel or spool ID")
                if type(grams) not in (int, float) or not math.isfinite(grams) or grams < 0:
                    raise ValueError("Remaining weight must be a nonnegative number")
                # Guard against editing a stale card after the spool was swapped.
                with open(status_path, "r", encoding="utf-8") as fh:
                    snapshot = json.load(fh)
                lane = (snapshot.get("mapped_slots") or {}).get("E" + str(int(slot[1:]) - 1)) or {}
                if snapshot.get("status") != "Connected" or lane.get("spool_id") != spool_id:
                    raise ValueError("Active spool changed or printer disconnected; refresh before editing")
                base = validate_spoolman_url(read_persistent_config().get("spoolman_url"))
                if not spoolman_host_declared(base):
                    raise PermissionError("Spoolman host permission is not active")
                url = base + "/api/v1/spool/" + str(spool_id)
                # Verify the spool still exists before writing; only the spool's
                # own remaining_weight is modified, never a shared filament definition.
                existing = fetch_spoolman_json(url, timeout=4)
                if int(existing.get("id", -1)) != spool_id:
                    raise ValueError("Spool identity mismatch")
                body = json.dumps({"remaining_weight": round(float(grams), 2)}).encode("utf-8")
                req = urllib.request.Request(url, data=body, method="PATCH",
                    headers={"Content-Type": "application/json", "Accept": "application/json",
                             "User-Agent": "FFZ Sync"})
                with urllib.request.urlopen(req, timeout=5) as response:
                    if not 200 <= response.status < 300:
                        raise RuntimeError("Spoolman HTTP " + str(response.status))
                debug_event("INFO", "spool_remaining_weight_updated", slot=slot,
                            spool_id=spool_id, remaining_weight=round(float(grams), 2))
                self._settings_reply(200, {"ok": True})
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                self._settings_reply(400, {"ok": False, "error": str(exc)})
            except PermissionError as exc:
                self._settings_reply(403, {"ok": False, "error": str(exc)})
            except (OSError, urllib.error.URLError, RuntimeError) as exc:
                _spoolman_transport_result(False, exc)
                self._settings_reply(502, {"ok": False, "error": type(exc).__name__ + ": " + str(exc)[:180]})
            return
        if self.path.split("?", 1)[0] == "/nozzles":
            if not secrets.compare_digest(self.headers.get("X-FFZSync-Token", ""), self.server.settings_token):
                self._settings_reply(403, {"ok": False, "error": "Unauthorized nozzle request"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 4096:
                    raise ValueError("Invalid nozzle request size")
                request = json.loads(self.rfile.read(length))
                if not isinstance(request, dict):
                    raise ValueError("Invalid nozzle request")
                if not request.get("printer_id"):
                    raise ValueError("Confirm maintenance ownership before editing nozzles")
                data = update_nozzle_registry(request)
                self._settings_reply(200, {"ok": True, "registry": data})
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                self._settings_reply(400, {"ok": False, "error": str(exc)})
            except OSError:
                self._settings_reply(500, {"ok": False, "error": "Could not save nozzle registry"})
            return
        if self.path.split("?", 1)[0] == "/request-spoolman-access":
            if not secrets.compare_digest(self.headers.get("X-FFZSync-Token", ""),
                                          self.server.settings_token):
                self._settings_reply(403, {"ok": False, "error": "Unauthorized request"})
                return
            # Only the URL saved by the user may be probed; no arbitrary URL payload.
            try:
                saved_url = read_persistent_config().get("spoolman_url", "")
                base = validate_spoolman_url(saved_url)
                parsed = urllib.parse.urlsplit(base)
                if parsed.scheme not in ("http", "https") or not parsed.hostname:
                    raise ValueError("Save a Spoolman URL first")
                if spoolman_host_declared(base):
                    self._settings_reply(200, {"ok": True, "message": "Spoolman host already approved"})
                    return
                # Request a bare scheme://hostname, not an API path or port.
                # Orca documents path/query/port URLs as exact-URL grants.
                # This is a permission probe only, NOT a Spoolman health check.
                probe = f"{parsed.scheme}://{parsed.hostname}"
                req = urllib.request.Request(probe, headers={"User-Agent": "FFZSync/1.5.0-beta.26-diag.26"})
                outcome = "reachable"
                try:
                    with urllib.request.urlopen(req, timeout=3) as response:
                        response.read(128)
                except urllib.error.HTTPError:
                    outcome = "http_error"
                except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
                    if "audit permission required" in str(exc).lower() or "without permission" in str(exc).lower():
                        raise PermissionError(str(exc))
                    outcome = "unreachable"
                # Only record an audited, host-only attempt that did not raise
                # an audit denial. Orca remains the authority for each request.
                _declared_http_hosts.add(f"{parsed.scheme}://{parsed.hostname}")
                service = _active_core_service
                if service is not None and not service._stopping:
                    service.settings_changed_event.set()
                debug_event("INFO", "spoolman_access_probe_audit_passed", host=parsed.hostname, outcome=outcome)
                self._settings_reply(200, {"ok": True, "message":
                    "Spoolman host permission verified. Refreshing filament data."})
            except (ValueError, OSError, PermissionError) as exc:
                debug_event("INFO", "spoolman_access_probe_unconfirmed", error=str(exc))
                self._settings_reply(200, {"ok": False, "message":
                    "Permission pending. Approve Orca's dialog, then click Verify URL. If approval remains unavailable, reactivate the plugin."})
            return
        if self.path.split("?", 1)[0] == "/request-printer-access":
            if not secrets.compare_digest(self.headers.get("X-FFZSync-Token", ""),
                                          self.server.settings_token):
                self._settings_reply(403, {"ok": False, "error": "Unauthorized request"})
                return
            # The host comes exclusively from Orca's active printer profile,
            # never from an arbitrary browser-supplied URL.
            name, host = active_printer_connection()
            if not host:
                self._settings_reply(400, {"ok": False, "error": "No active printer host"})
                return
            if printer_host_declared(host):
                self._settings_reply(200, {"ok": True, "message": "Host already declared", "host": host})
                return
            try:
                parsed = urllib.parse.urlsplit("http://" + host)
                if not parsed.hostname or parsed.username or parsed.password or parsed.path not in ("", "/") or parsed.query or parsed.fragment:
                    raise ValueError("Invalid printer host")
                target = "http://" + parsed.hostname + ":7125/server/database/item?namespace=lane_data"
                debug_event("INFO", "printer_access_probe_requested", host=parsed.hostname)
                req = urllib.request.Request(target, headers={"User-Agent": "FFZ Sync/1.5.0-beta.26-diag.26"})
                outcome = "reachable"
                try:
                    with urllib.request.urlopen(req, timeout=3) as response:
                        response.read(128)
                except urllib.error.HTTPError:
                    outcome = "http_error"
                except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as exc:
                    # Network failure after audit is distinct from audit denial.
                    # A manual retry after accepting Orca's popup reaches here.
                    if "audit permission required" in str(exc).lower() or "without permission" in str(exc).lower():
                        raise
                    outcome = "unreachable"
                # This is only an in-memory, per-activation allowance for the
                # selected host. Orca still audits each URL; no security bypass.
                _declared_http_hosts.add("http://" + parsed.hostname)
                # Wake the backend immediately after an audited request is
                # allowed, rather than waiting for the next scheduled poll.
                service = _active_core_service
                if service is not None and not service._stopping:
                    service.settings_changed_event.set()
                debug_event("INFO", "printer_access_probe_audit_passed", host=parsed.hostname, outcome=outcome)
                self._settings_reply(200, {"ok": True, "host": parsed.hostname,
                                            "message": "Permission check passed; printer " + ("unavailable" if outcome == "unreachable" else "reachable") + ". Refreshing printer status now."})
            except (ValueError, OSError, PermissionError) as exc:
                debug_event("INFO", "printer_access_probe_unconfirmed", host=host,
                            error=str(exc))
                self._settings_reply(200, {"ok": False, "host": host,
                                            "message": "Access not confirmed: " + str(exc)})
            return
        if self.path.split("?", 1)[0] == "/sync-now":
            if not secrets.compare_digest(self.headers.get("X-FFZSync-Token", ""),
                                          self.server.settings_token):
                self._settings_reply(403, {"ok": False, "error": "Unauthorized sync request"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 512:
                    raise ValueError("Invalid request size")
                data = json.loads(self.rfile.read(length))
                request_id = data.get("request_id") if isinstance(data, dict) else None
                if not isinstance(request_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", request_id):
                    raise ValueError("Invalid sync request ID")
                with self.server.sync_lock:
                    self.server.sync_request = request_id
                # Wake the polling worker immediately for manual sync requests.
                # The worker still performs its normal validation and mapping.
                service = _active_core_service
                if service is not None and not service._stopping:
                    service.settings_changed_event.set()
                debug_event("INFO", "manual_sync_queued", request_id=request_id)
                self._settings_reply(200, {"ok": True, "request_id": request_id})
            except (ValueError, TypeError) as exc:
                self._settings_reply(400, {"ok": False, "error": str(exc)})
            return
        if self.path.split("?", 1)[0] == "/save-settings":
            # Loopback is not sufficient authentication: other local pages may
            # attempt cross-origin requests. Require the UI session token.
            if not secrets.compare_digest(self.headers.get("X-FFZSync-Token", ""),
                                          self.server.settings_token):
                self._settings_reply(403, {"ok": False, "error": "Unauthorized settings request"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 4096:
                    raise ValueError("Invalid request size")
                request = json.loads(self.rfile.read(length))
                if not isinstance(request, dict) or not isinstance(request.get("changes"), dict):
                    raise ValueError("Invalid settings patch")
                patch = request["changes"]
                if not patch or any(k not in ("interval", "auto_apply_enabled", "low_stock_percent", "color_indicator_size", "spoolman_url", "stretch_channels", "show_api_diagnostic", "diagnostics_start_collapsed", "sync_on_printer_profile_change", "verbose_live_nozzle_diagnostics", "maintenance_open", "log_level", "checkpoint_days", "checkpoint_count") for k in patch):
                    raise ValueError("Unsupported settings field")
                if "interval" in patch and (type(patch["interval"]) is not int or not 5 <= patch["interval"] <= 300):
                    raise ValueError("Interval must be an integer between 5 and 300")
                if "low_stock_percent" in patch and (type(patch["low_stock_percent"]) is not int or not 0 <= patch["low_stock_percent"] <= 100):
                    raise ValueError("Low-stock threshold must be an integer between 0 and 100")
                if "color_indicator_size" in patch and (type(patch["color_indicator_size"]) is not int or not 16 <= patch["color_indicator_size"] <= 48 or patch["color_indicator_size"] % 2):
                    raise ValueError("Color indicator size must be an even integer between 16 and 48")
                if "stretch_channels" in patch and type(patch["stretch_channels"]) is not bool:
                    raise ValueError("Stretch channels must be a boolean")
                if "show_api_diagnostic" in patch and type(patch["show_api_diagnostic"]) is not bool:
                    raise ValueError("Show API diagnostic must be a boolean")
                if "diagnostics_start_collapsed" in patch and type(patch["diagnostics_start_collapsed"]) is not bool:
                    raise ValueError("Diagnostics startup preference must be a boolean")
                if "sync_on_printer_profile_change" in patch and type(patch["sync_on_printer_profile_change"]) is not bool:
                    raise ValueError("Sync on Printer Profile Change must be a boolean")
                if "verbose_live_nozzle_diagnostics" in patch and type(patch["verbose_live_nozzle_diagnostics"]) is not bool:
                    raise ValueError("Verbose live diagnostics must be a boolean")
                if "auto_apply_enabled" in patch and type(patch["auto_apply_enabled"]) is not bool:
                    raise ValueError("Auto Apply must be a boolean")
                if "spoolman_url" in patch:
                    if not isinstance(patch["spoolman_url"], str):
                        raise ValueError("Spoolman URL must be a string")
                    url = patch["spoolman_url"].strip()
                    # An empty URL is allowed when Spoolman is not configured yet.
                    patch["spoolman_url"] = validate_spoolman_url(url) if url else ""
                with _settings_lock:
                    old = read_persistent_config()
                    merged = normalize_config({**old, **patch})
                    changes = {key: {"old": old.get(key), "new": merged[key]}
                               for key in patch if old.get(key) != merged[key]}
                    # No-op saves must not touch the settings file or wake the worker.
                    # Preserve the watermark on real changes so old host requests cannot replay.
                    if changes:
                        write_persistent_config(merged)
                if changes:
                    debug_event("INFO", "settings_saved", source="user", changes=changes)
                    if "auto_apply_enabled" in changes:
                        # Confirm the persisted toggle immediately; the worker will
                        # still establish its lane baseline before applying presets.
                        debug_event("INFO", "auto_apply_setting_changed",
                                    enabled=merged["auto_apply_enabled"])
                    service = _active_core_service
                    if service is not None and not service._stopping:
                        service.settings_changed_event.set()
                self._settings_reply(200, {"ok": True, "changes": changes,
                                           "settings": {k: merged[k] for k in patch}})
            except (ValueError, TypeError, json.JSONDecodeError) as exc:
                self._settings_reply(400, {"ok": False, "error": str(exc)})
            except OSError as exc:
                debug_event("ERROR", "settings_save_failed", error=str(exc))
                self._settings_reply(500, {"ok": False, "error": "Could not write settings.json"})
            return
        if self.path.split("?", 1)[0] != "/clear-debug-log":
            self.send_error(404)
            return
        try:
            with _debug_lock:
                with open(debug_log_path, "w", encoding="utf-8") as fh:
                    json.dump([], fh)
            payload = b'{"ok":true}'
            status = 200
        except OSError:
            payload = b'{"ok":false}'
            status = 500
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _settings_reply(self, status, data):
        payload = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format, *args):
        pass


def start_apply_status_server():
    try:
        server = ThreadingHTTPServer(("127.0.0.1", 0), _ApplyStatusHandler)
        server.settings_token = secrets.token_urlsafe(32)
        server.maintenance_migration_lock = threading.RLock()
        server.sync_lock = threading.Lock()
        server.sync_request = None
        server.worker_thread = threading.Thread(target=server.serve_forever, daemon=True,
                         name="FFZ Sync-ApplyStatus")
        server.worker_thread.start()
        return server
    except OSError:
        return None


DEFAULT_INTERVAL = 15
DEFAULT_FILAMENT_MAPPING = {
    "PLA-WOOD": "Generic PLA-Wood",
    "PLA": "Generic PLA @Orca",
    "PETG": "Generic PETG @Orca",
    "ABS": "Generic ABS @Orca",
    "TPU": "Generic TPU @Orca",
    "ASA": "Generic ASA @Orca"
}


def normalize_config(raw_config):
    """Return a safe config while preserving user-defined mapping entries."""
    if isinstance(raw_config, str):
        try:
            raw_config = json.loads(raw_config)
        except (TypeError, ValueError):
            raw_config = {}
    if not isinstance(raw_config, dict):
        raw_config = {}

    config = dict(raw_config)  # Preserve future/unknown settings.
    try:
        interval = int(config.get("interval", DEFAULT_INTERVAL))
    except (TypeError, ValueError):
        interval = DEFAULT_INTERVAL
    config["interval"] = max(5, min(300, interval))

    mapping = config.get("filament_mapping", {})
    if not isinstance(mapping, dict):
        mapping = {}
    merged_mapping = dict(DEFAULT_FILAMENT_MAPPING)
    merged_mapping.update(mapping)
    config["filament_mapping"] = merged_mapping
    config["dummy_e3_enabled"] = config.get("dummy_e3_enabled") is True
    config["verbose_live_nozzle_diagnostics"] = config.get("verbose_live_nozzle_diagnostics") is True
    config["auto_apply_enabled"] = config.get("auto_apply_enabled") is True
    config["sync_on_printer_profile_change"] = config.get("sync_on_printer_profile_change", True) is True
    config["stretch_channels"] = config.get("stretch_channels") is True
    config["show_api_diagnostic"] = config.get("show_api_diagnostic") is True
    config["maintenance_open"] = config.get("maintenance_open") is True
    config["log_level"] = config.get("log_level") if config.get("log_level") in ("ALL EVENTS", "WARN & ERROR", "ERROR ONLY") else "WARN & ERROR"
    for key, default in (("checkpoint_days", 30), ("checkpoint_count", 100)):
        try:
            config[key] = max(1, min(100000, int(config.get(key, default))))
        except (TypeError, ValueError):
            config[key] = default
    config["diagnostics_start_collapsed"] = config.get("diagnostics_start_collapsed") is True
    try:
        threshold = int(config.get("low_stock_percent", 20))
    except (TypeError, ValueError):
        threshold = 20
    config["low_stock_percent"] = max(0, min(100, threshold))
    try:
        indicator_size = int(config.get("color_indicator_size", 32))
    except (TypeError, ValueError):
        indicator_size = 32
    config["color_indicator_size"] = max(16, min(48, indicator_size // 2 * 2))
    config["spoolman_url"] = str(config.get("spoolman_url") or "").strip().rstrip("/")
    config["settings_schema_version"] = SETTINGS_SCHEMA_VERSION
    return config


def read_persistent_config():
    try:
        with _settings_lock, open(PERSISTENT_CONFIG_PATH, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def request_sequence(request_id):
    """Extract timestamp from UI request IDs (milliseconds-suffix).

    An unknown format cannot be safely ordered against an existing ID.
    """
    try:
        prefix = str(request_id).split("-", 1)[0]
        return int(prefix) if prefix.isdigit() and len(prefix) >= 12 else None
    except (TypeError, ValueError):
        return None


def is_new_settings_request(request_id, last_id):
    """Reject processed or older host requests after a worker restart."""
    if not request_id:
        return False
    if not last_id:
        return True
    if request_id == last_id:
        return False
    incoming, previous = request_sequence(request_id), request_sequence(last_id)
    # Old-format IDs cannot be proven newer; fail closed instead of replaying.
    return incoming is not None and previous is not None and incoming > previous


def write_persistent_config(config):
    """Atomically save settings using predeclared, stable audited file paths.

    Orca's FsCreate audit category (including tempfile.mkstemp) is not
    persistently grantable. A fixed staging path instead uses FsReadWrite
    for open() and os.replace(), which can be granted at plugin activation.
    The settings lock serializes writes within this plugin process.
    """
    normalized = normalize_config(config)
    normalized.pop("settings_change_request", None)
    os.makedirs(USER_CONFIG_DIR, exist_ok=True)
    with _settings_lock:
        for attempt in range(4):
            try:
                with open(PERSISTENT_CONFIG_PENDING_PATH, "w", encoding="utf-8") as fh:
                    json.dump(normalized, fh, ensure_ascii=False, indent=2)
                    fh.flush()
                    os.fsync(fh.fileno())
                os.replace(PERSISTENT_CONFIG_PENDING_PATH, PERSISTENT_CONFIG_PATH)
                return
            except OSError as exc:
                # Permission denials are not sharing violations and must not retry.
                if getattr(exc, "winerror", None) not in (32, 33) or attempt == 3:
                    raise
                time.sleep(0.10 * (attempt + 1))


def validate_spoolman_url(url):
    parsed = urllib.parse.urlsplit(str(url or "").strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ValueError("Enter a valid http:// or https:// Spoolman URL")
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, parsed.path.rstrip("/"), "", ""))


# A denied audited URL must not trigger another permission dialog every poll.
# Reset on the next plugin activation; never cache a denial across sessions.
_denied_spoolman_urls = set()
_denied_spoolman_lock = threading.Lock()


def declared_network_permissions():
    """Request host-scoped permissions for configured Moonraker and Spoolman.

    A bare scheme://host permission is intended to cover subsequent endpoints
    and spool IDs on that host, unlike a path/port-specific permission.
    No network requests occur during capability registration.
    """
    http_targets = set()
    socket_targets = {"('127.0.0.1', 0)"}
    try:
        printer_host = get_orca_printer_ip_from_system()
        if printer_host and printer_host != "127.0.0.1":
            # print_host may be an IP, hostname, or a full URL with a port.
            candidate = str(printer_host).strip()
            parsed = urllib.parse.urlsplit(candidate if "://" in candidate else "http://" + candidate)
            if parsed.hostname:
                http_targets.add(f"{parsed.scheme}://{parsed.hostname}")
    except (ValueError, TypeError, OSError):
        pass
    # The active Orca printer may not be available yet during capability
    # registration (notably on Orca 2.5 Stable cold starts). Request the last
    # successfully contacted printer host as a fallback. This is still a
    # permission *request*, not an authorization bypass; Orca audits access.
    try:
        config = read_persistent_config()
        saved_host = config.get("last_connected_printer_host")
        if isinstance(saved_host, str) and saved_host.strip():
            parsed = urllib.parse.urlsplit(saved_host.strip())
            if (parsed.scheme in ("http", "https") and parsed.hostname
                    and not parsed.username and not parsed.password
                    and not parsed.path and not parsed.query and not parsed.fragment):
                http_targets.add(f"{parsed.scheme}://{parsed.hostname}")
    except (OSError, ValueError, TypeError):
        pass
    try:
        config = read_persistent_config()
        base = validate_spoolman_url(config.get("spoolman_url"))
        parsed = urllib.parse.urlsplit(base)
        if parsed.hostname:
            http_targets.add(f"{parsed.scheme}://{parsed.hostname}")
    except (OSError, ValueError, TypeError):
        pass
    return sorted(http_targets), sorted(socket_targets)


def remember_connected_printer_host(printer_ip):
    """Persist only a verified reachable host, once per host change.

    No new network permissions are granted here. The saved host is requested
    from Orca at the *next* activation, when the active preset may be late.
    """
    if not printer_ip or not printer_host_declared(printer_ip):
        return
    parsed = urllib.parse.urlsplit("http://" + printer_ip)
    if not parsed.hostname or parsed.username or parsed.password:
        return
    canonical = f"http://{parsed.hostname}"
    with _settings_lock:
        current = read_persistent_config()
        if current.get("last_connected_printer_host") == canonical:
            return
        current["last_connected_printer_host"] = canonical
        try:
            write_persistent_config(current)
        except (OSError, ValueError, PermissionError) as exc:
            debug_event("WARN", "printer_host_cache_save_failed", error=str(exc))


def spoolman_host_declared(url):
    """Whether the Spoolman host was included in this activation's permission request.

    Compare only scheme and hostname: Orca's host-level permission covers all
    ports and endpoints on that host. Saving settings never expands this set.
    """
    try:
        parsed = urllib.parse.urlsplit(validate_spoolman_url(url))
        return f"{parsed.scheme}://{parsed.hostname}" in _declared_http_hosts
    except (ValueError, TypeError):
        return False


def fetch_spoolman_json(url, timeout=3):
    if not spoolman_host_declared(url):
        raise PermissionError("Spoolman host requires plugin reactivation and network approval")
    request = urllib.request.Request(url, headers={"User-Agent": "FFZ Sync/1.4.22", "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def safe_weight(value):
    """Nonnegative finite gram value, or None for missing/invalid Spoolman data."""
    try:
        if value is None or isinstance(value, bool):
            return None
        number = float(value)
        return round(number, 2) if math.isfinite(number) and number >= 0 else None
    except (TypeError, ValueError, OverflowError):
        return None


def spoolman_lane_data(spoolman_url, spool_id):
    """Return Spoolman filament identity; never invent an identity from lane_data."""
    try:
        spool_id = int(spool_id)
        if spool_id <= 0:
            return None
        base = validate_spoolman_url(spoolman_url)
        if not spoolman_host_declared(base):
            return None
        url = base + "/api/v1/spool/" + str(spool_id)
        with _denied_spoolman_lock:
            if url in _denied_spoolman_urls:
                return None
        spool = fetch_spoolman_json(url)
        _spoolman_transport_result(True)
        filament = spool.get("filament") or {}
        if not isinstance(filament, dict):
            filament = {}
        vendor = filament.get("vendor") or {}
        if isinstance(vendor, dict):
            vendor = vendor.get("name") or ""
        material = str(filament.get("material") or "").strip()
        # Spoolman's filament name carries variants like PLA-Lite.
        name = str(filament.get("name") or "").strip()
        subtype = name or material
        color = str(filament.get("color_hex") or "").strip().lstrip("#")
        if not re.fullmatch(r"[0-9a-fA-F]{6}", color):
            color = "FFFFFF"
        return {"spool_id": spool_id, "material": material, "vendor": str(vendor),
                "subtype": subtype, "color": "#" + color,
                "remaining_weight": safe_weight(spool.get("remaining_weight")),
                "initial_weight": safe_weight(spool.get("initial_weight")), "filament_name": name}
    except PermissionError as exc:
        # Orca can display permission prompts asynchronously for audited calls.
        # Do not keep retrying the same denied URL every ten seconds.
        with _denied_spoolman_lock:
            first_denial = url not in _denied_spoolman_urls
            _denied_spoolman_urls.add(url)
        if first_denial:
            debug_event("ERROR", "spoolman_permission_required", spool_id=spool_id,
                        error=str(exc), action="Approve the permission and reactivate FFZ Sync")
        return None
    except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as exc:
        _spoolman_transport_result(False, exc)
        return None
    except Exception as exc:
        # Malformed or incomplete spool metadata is distinct from server downtime.
        debug_event("ERROR", "spoolman_fetch_failed", spool_id=spool_id,
                    error_type=type(exc).__name__, error=str(exc))
        return None


def read_capability_config(capability):
    """Use stable settings.json, never mirror runtime state into Orca config."""
    try:
        capability._ensure_settings_migrated()
    except Exception as exc:
        debug_event("WARN", "settings_migration_check_failed", error=str(exc))
    return normalize_config(read_persistent_config())


def active_printer_connection():
    """Read only the active Orca preset; never scan stored machine profiles.

    Return (preset_name, print_host). If Orca has not exposed the active
    preset/config yet, fail closed rather than choosing an unrelated printer.
    """
    try:
        bundle = orca.host.preset_bundle()
        current = getattr(bundle, "current_printer_preset", None)
        if not callable(current):
            return None, None
        preset = current()
        if preset is None:
            return None, None
        name = getattr(preset, "name", None)
        if callable(name):
            name = name()
        name = str(name or "").strip()
        if not name:
            return None, None
        # Prefer the active preset's own config, not a machine file selected
        # by directory traversal order. API return types vary by Orca build.
        host = None
        for obj in (preset, bundle):
            for method_name in ("config_value", "full_config_value"):
                method = getattr(obj, method_name, None)
                if not callable(method):
                    continue
                try:
                    value = method("print_host")
                    if isinstance(value, (list, tuple)):
                        value = value[0] if len(value) == 1 else None
                    if isinstance(value, str) and value.strip():
                        host = value.strip()
                        break
                except Exception:
                    continue
            if host:
                break
        if not host:
            return name, None
        parsed = urllib.parse.urlsplit(host if "://" in host else "http://" + host)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username or parsed.password:
            return name, None
        return name, parsed.hostname
    except Exception:
        return None, None


def get_orca_printer_ip_from_system():
    """Compatibility wrapper: active printer only; never scan other profiles."""
    return active_printer_connection()[1]


def printer_host_declared(host):
    """Prevent permission prompts for undeclared hosts on background polls."""
    if not host:
        return False
    return any(f"{scheme}://{host}" in _declared_http_hosts
               for scheme in ("http", "https"))


def _match_key(value):
    """Normalize casing for comparison only; preserve original Orca names."""
    return str(value or "").strip().casefold()


def _unique_existing_preset(bundle, desired):
    """Find an exact name, or one unambiguous case-insensitive name.

    Never guess when multiple actual presets differ only by capitalization.
    """
    collection = bundle.filaments
    exact = collection.find_preset(desired)
    if exact is not None:
        return desired
    matches = [str(name) for name in collection.preset_names()
               if _match_key(name) == _match_key(desired)]
    if len(matches) == 1 and collection.find_preset(matches[0]) is not None:
        return matches[0]
    if len(matches) > 1:
        raise RuntimeError("Ambiguous case-insensitive Orca preset: " + desired)
    return None


def _preset_name_parts(name):
    """Split an Orca preset into material name, optional nozzle size and source."""
    value = str(name or "").strip()
    source_match = re.search(r"\s+@(User|System|Orca)$", value, re.I)
    source = source_match.group(1).casefold() if source_match else ""
    if source_match:
        value = value[:source_match.start()].rstrip()
    diameter_match = re.search(
        r"\(\s*(\d+(?:[.,]\d+)?)\s*(?:mm)?\s*\)", value, re.I
    )
    diameter = None
    if diameter_match:
        try:
            diameter = float(diameter_match.group(1).replace(",", "."))
        except (TypeError, ValueError, OverflowError):
            diameter = None
        value = (value[:diameter_match.start()] + value[diameter_match.end():]).strip()
    source_rank = 1 if source in ("system", "orca") else 0
    user_suffix_rank = 0 if source == "user" else 1
    return value, diameter, source_rank, user_suffix_rank


def _coerce_nozzle_diameters(value):
    """Convert Orca's active printer nozzle_diameter option to finite mm values."""
    if hasattr(value, "value"):
        try:
            value = value.value
        except Exception:
            pass
    if isinstance(value, (list, tuple)):
        result = []
        for item in value:
            result.extend(_coerce_nozzle_diameters(item))
        return result
    if isinstance(value, bool) or value is None:
        return []
    if isinstance(value, (int, float)):
        number = float(value)
        return [number] if math.isfinite(number) and number > 0 else []
    if isinstance(value, str):
        numbers = re.findall(r"(?<![\w.])(?:\d+(?:[.,]\d+)?|[.,]\d+)", value)
        result = []
        for item in numbers:
            try:
                number = float(item.replace(",", "."))
                if math.isfinite(number) and number > 0:
                    result.append(number)
            except (TypeError, ValueError, OverflowError):
                continue
        return result
    return []


def active_printer_nozzle_diameter(slot):
    """Read the selected channel diameter from Orca's active printer preset only."""
    try:
        bundle = orca.host.preset_bundle()
        current = getattr(bundle, "current_printer_preset", None)
        preset = current() if callable(current) else None
        if preset is None:
            return None
        for obj in (preset, bundle):
            for method_name in ("config_value", "full_config_value"):
                method = getattr(obj, method_name, None)
                if not callable(method):
                    continue
                try:
                    values = _coerce_nozzle_diameters(method("nozzle_diameter"))
                except Exception:
                    continue
                index = int(slot) - 1
                if 0 <= index < len(values):
                    return values[index]
        return None
    except Exception:
        return None


def _registry_nozzle_diameters(registry, current_values):
    """Overlay assigned FFZ nozzle diameters onto Orca's existing channel vector."""
    values = list(_coerce_nozzle_diameters(current_values))
    if len(values) < 4:
        raise RuntimeError(
            f"Orca printer preset exposes {len(values)} nozzle diameters; four physical channels are required"
        )
    nozzles = {str(item.get("id")): item for item in registry.get("nozzles", [])
               if isinstance(item, dict) and item.get("id") is not None}
    assignments = registry.get("assignments", {})
    if not isinstance(assignments, dict):
        raise RuntimeError("FFZ nozzle assignments are invalid")
    for index in range(4):
        nozzle_id = assignments.get(f"S{index + 1}")
        if nozzle_id is None:
            # An empty registry slot has no physical diameter to apply. Preserve
            # Orca's current value rather than inventing a nozzle specification.
            continue
        nozzle = nozzles.get(str(nozzle_id))
        if nozzle is None:
            raise RuntimeError(f"Assigned FFZ nozzle for S{index + 1} is missing")
        diameter = _parse_decimal_input(nozzle.get("diameter"))
        if not 0.1 <= diameter <= 2.0:
            raise RuntimeError(f"Assigned FFZ nozzle for S{index + 1} has an invalid diameter")
        values[index] = diameter
    return values


def sync_orca_nozzle_diameters_from_registry(registry):
    """Apply FFZ's assigned physical nozzle sizes to Orca's active printer preset."""
    bundle = orca.host.preset_bundle()
    current_fn = getattr(bundle, "current_printer_preset", None)
    current_preset = current_fn() if callable(current_fn) else None
    if current_preset is None:
        raise RuntimeError("Orca has no active printer preset")
    current_values = _coerce_nozzle_diameters(current_preset.config_value("nozzle_diameter"))
    target_values = _registry_nozzle_diameters(registry, current_values)
    if len(current_values) != len(target_values):
        raise RuntimeError("Orca nozzle vector changed while preparing the update")
    changed = [i for i, (old, new) in enumerate(zip(current_values, target_values))
               if not math.isclose(old, new, rel_tol=0.0, abs_tol=1e-6)]
    if not changed:
        return {"changed": False, "printer_preset": str(current_preset.name),
                "nozzle_diameters": target_values, "changed_slots": []}

    transaction = orca.host.preset.printer.begin_update()
    transaction.set("nozzle_diameter", ",".join(format(value, ".12g") for value in target_values))
    commit = transaction.commit()

    verified_bundle = orca.host.preset_bundle()
    verified_fn = getattr(verified_bundle, "current_printer_preset", None)
    verified_preset = verified_fn() if callable(verified_fn) else None
    if verified_preset is None:
        raise RuntimeError("Orca active printer preset disappeared after nozzle update")
    verified_values = _coerce_nozzle_diameters(verified_preset.config_value("nozzle_diameter"))
    if (len(verified_values) != len(target_values)
            or any(not math.isclose(actual, expected, rel_tol=0.0, abs_tol=1e-6)
                   for actual, expected in zip(verified_values, target_values))):
        raise RuntimeError(
            f"Orca nozzle update verification failed: expected {target_values}, got {verified_values}"
        )
    return {"changed": True, "printer_preset": str(verified_preset.name),
            "previous_printer_preset": str(current_preset.name),
            "nozzle_diameters": verified_values,
            "changed_slots": [f"S{i + 1}" for i in changed],
            "transaction_selection_changed": bool(getattr(commit, "selection_changed", False))}


def resolve_filament_fallback(bundle, vendor, material, nozzle_diameter):
    """Resolve the ordered branded and generic fallback chain to an actual Orca preset."""
    vendor_name = str(vendor or "").strip()
    material_name = str(material or "").strip()
    branded_base = (vendor_name + " " + material_name).strip()
    target = None
    if nozzle_diameter is not None:
        try:
            target = float(str(nozzle_diameter).replace(",", "."))
        except (TypeError, ValueError, OverflowError):
            target = None
        if target is not None and (not math.isfinite(target) or target <= 0):
            target = None

    def normalized(value):
        return re.sub(r"[-\s]+", "", _match_key(value))

    names = list(dict.fromkeys(map(str, bundle.filaments.preset_names())))

    def preset_source(name):
        preset = bundle.filaments.find_preset(name)
        if preset is None:
            return ""
        is_user = getattr(preset, "is_user", None)
        if callable(is_user):
            try:
                if bool(is_user()):
                    return "user"
            except Exception:
                pass
        elif is_user is not None and bool(is_user):
            return "user"
        is_system = getattr(preset, "is_system", None)
        if callable(is_system):
            try:
                is_system = is_system()
            except Exception:
                is_system = None
        if is_system is not None and bool(is_system):
            return "system"
        source_match = re.search(r"\s+@(User|System|Orca)$", name, re.I)
        return source_match.group(1).casefold() if source_match else ""

    # Preserve the established priority: exact User, exact System/Orca,
    # normalized User, normalized System/Orca. Within each tier, a matching
    # nozzle annotation wins over an unannotated preset. Never use a
    # wrong-diameter System preset.
    branded = []
    nearest_user = []
    for name in names:
        base, diameter, _, _ = _preset_name_parts(name)
        source = preset_source(name)
        if source not in ("user", "system", "orca"):
            continue
        if _match_key(base) == _match_key(branded_base):
            spelling_rank = 0
        elif normalized(base) == normalized(branded_base):
            spelling_rank = 1
        else:
            continue
        if diameter is None:
            source_rank = 0 if source == "user" else 1
            branded.append(((spelling_rank, source_rank, 1, 0.0), name,
                            "user_preset_without_nozzle_annotation" if source == "user"
                            else "system_preset_without_nozzle_annotation"))
            continue
        if target is not None and math.isclose(
                diameter, target, rel_tol=0.0, abs_tol=0.0005):
            source_rank = 0 if source == "user" else 1
            branded.append(((spelling_rank, source_rank, 0, 0.0), name,
                            "exact_user_nozzle_match" if source == "user"
                            else "exact_system_nozzle_match"))
        elif source == "user" and target is not None:
            nearest_user.append(((spelling_rank, abs(target - diameter), diameter),
                                 name, "nearest_user_nozzle_diameter"))

    if branded:
        branded.sort(key=lambda item: item[0])
        best = branded[0]
        if len(branded) > 1 and branded[1][0] == best[0]:
            raise RuntimeError("Ambiguous branded filament preset: " + branded_base)
        reason = best[2]
        level = {
            "exact_user_nozzle_match": 1,
            "exact_system_nozzle_match": 2,
            "user_preset_without_nozzle_annotation": 3,
            "system_preset_without_nozzle_annotation": 4,
        }[reason]
        return best[1], level, reason

    # Only after all exact/normalized branded matches have been considered
    # may a differently-sized branded User profile be used.
    if nearest_user:
        nearest_user.sort(key=lambda item: item[0])
        best = nearest_user[0]
        if len(nearest_user) > 1 and nearest_user[1][0] == best[0]:
            raise RuntimeError("Ambiguous nearest User filament preset: " + branded_base)
        return best[1], 5, best[2]

    # Nylon is the primary material identity; PA is its compatibility alias.
    generic_materials = [material_name]
    if _match_key(material_name) == "nylon":
        generic_materials.append("PA")
    generic_bases = ["Generic " + name for name in generic_materials]
    if _match_key(material_name) in ("pla-hs", "plahs"):
        generic_bases.append("Generic PLA")
    for fallback_index, generic_base in enumerate(generic_bases, start=6):
        candidates = []
        for name in names:
            base, diameter, _, _ = _preset_name_parts(name)
            source = preset_source(name)
            if source not in ("system", "orca") or _match_key(base) != _match_key(generic_base):
                continue
            if diameter is not None and (target is None or not math.isclose(
                    diameter, target, rel_tol=0.0, abs_tol=0.0005)):
                continue
            if bundle.filaments.find_preset(name) is not None:
                candidates.append((0 if diameter is not None else 1, name))
        if candidates:
            candidates.sort(key=lambda item: item[0])
            best_rank = candidates[0][0]
            best = [name for rank, name in candidates if rank == best_rank]
            if len(best) != 1:
                raise RuntimeError("Ambiguous System Generic fallback: " + generic_base)
            return best[0], fallback_index, "system_generic_material_fallback"

    raise RuntimeError(
        "No compatible branded User or System Generic preset found for " +
        branded_base + (f" at {target:g} mm" if target is not None else "")
    )

_vendor_preset_log_state = {}


def vendor_material_preset(vendor, material, subtype, mapping, nozzle_diameter=None):
    """Resolve branded User presets and log every non-exact fallback once."""
    if not vendor or _match_key(vendor) in ("generic", "unknown", "none"):
        return None
    desired = str(vendor).strip() + " " + str(material).strip()
    state_key = (active_printer_connection()[0], _match_key(vendor),
                 _match_key(material), nozzle_diameter)
    try:
        selected, level, reason = resolve_filament_fallback(
            orca.host.preset_bundle(), vendor, material, nozzle_diameter
        )
        if level > 1:
            signature = ("fallback", selected, level, reason)
            if _vendor_preset_log_state.get(state_key) != signature:
                debug_event("WARN", "filament_preset_fallback",
                            vendor=str(vendor), material=str(material), requested=desired,
                            nozzle_diameter=nozzle_diameter, selected=selected,
                            fallback_level=level, reason=reason, exact_match=False)
                _vendor_preset_log_state[state_key] = signature
        else:
            _vendor_preset_log_state.pop(state_key, None)
        return selected
    except RuntimeError as exc:
        reason = str(exc)
        signature = ("unavailable", reason)
        if _vendor_preset_log_state.get(state_key) != signature:
            debug_event("WARN", "filament_preset_fallback_unavailable",
                        vendor=str(vendor), material=str(material), requested=desired,
                        nozzle_diameter=nozzle_diameter, reason=reason,
                        action="keep_current_selection")
            _vendor_preset_log_state[state_key] = signature
        return False
    except Exception as exc:
        reason = f"{type(exc).__name__}: {exc}"
        signature = ("error", reason)
        if _vendor_preset_log_state.get(state_key) != signature:
            debug_event("ERROR", "vendor_filament_preset_lookup_failed",
                        vendor=str(vendor), material=str(material), requested=desired,
                        nozzle_diameter=nozzle_diameter, error_type=type(exc).__name__,
                        error=str(exc), action="keep_current_selection")
            _vendor_preset_log_state[state_key] = signature
        return False


def map_material_to_orca_preset(vendor, material, subtype, filament_mapping=None,
                                nozzle_diameter=None):
    mapping = filament_mapping if isinstance(filament_mapping, dict) else DEFAULT_FILAMENT_MAPPING
    mat = str(material or "").strip()
    if _match_key(mat) in ("", "unknown", "empty", "none"):
        return None
    branded = vendor_material_preset(vendor, mat, subtype, mapping, nozzle_diameter)
    if branded is False:
        return None
    if branded:
        return branded
    lookup = {_match_key(k): str(v).strip() for k, v in mapping.items() if v}
    for key in (_match_key(subtype), _match_key(str(vendor) + " " + mat)):
        if key in lookup and key != _match_key(mat):
            return lookup[key]
    return lookup.get(_match_key(mat), "Generic " + mat)

def apply_preset_to_slot(slot_number, target):
    """Select one existing preset; never edit preset parameters."""
    bundle = orca.host.preset_bundle()
    before = [str(x) for x in bundle.current_filament_preset_names()]
    physical = physical_slot_count(bundle, len(before))
    if physical is None or not (1 <= slot_number <= physical):
        raise RuntimeError("Target slot is not available")
    if bundle.filaments.find_preset(target) is None:
        raise RuntimeError("Target preset is not available in Orca: " + target)
    host_transaction_changed = None
    if before[slot_number - 1] != target:
        tx = orca.host.preset.filament.begin_update(slot_number, target)
        # Selection happens in begin_update; no staged edits, no commit.
        host_transaction_changed = bool(tx.selection_changed)
    after = [str(x) for x in orca.host.preset_bundle().current_filament_preset_names()]
    success = (len(before) == len(after) and after[slot_number - 1] == target
               and all(before[i] == after[i] for i in range(len(before)) if i != slot_number - 1))
    # The host transaction flag can be false even when the selected preset changes.
    selection_changed = before[slot_number - 1] != after[slot_number - 1]
    return {"before": before, "after": after, "selection_changed": selection_changed,
            "success": success,
            "host_transaction_changed": host_transaction_changed,
            "selection_observation": ("changed_during_apply" if selection_changed
                                      else "already_selected_at_apply" if before[slot_number - 1] == target
                                      else "no_change_observed")}


def resolve_existing_preset(bundle, desired, nozzle_diameter=None):
    """Resolve an actual Orca preset with nozzle-aware source/material priority.

    Priority: User + matching diameter, User without diameter, System/Orca +
    matching diameter, System/Orca without diameter. Within each tier, exact
    material spelling outranks hyphen/space normalization. Explicitly wrong
    diameters are never selected. Ambiguity fails closed.
    """
    if not desired or not str(desired).strip():
        raise RuntimeError("No preset mapping for this material; selection skipped")

    desired_base, desired_diameter, _, _ = _preset_name_parts(desired)
    target_diameter = nozzle_diameter if nozzle_diameter is not None else desired_diameter
    if target_diameter is not None:
        try:
            target_diameter = float(str(target_diameter).replace(",", "."))
        except (TypeError, ValueError, OverflowError):
            target_diameter = None
        if target_diameter is not None and (not math.isfinite(target_diameter) or target_diameter <= 0):
            target_diameter = None

    def normalized(name):
        return re.sub(r"[-\s]+", "", _match_key(name))

    ranked = {}
    for name in dict.fromkeys(map(str, bundle.filaments.preset_names())):
        candidate_base, candidate_diameter, source_rank, user_suffix_rank = _preset_name_parts(name)
        if _match_key(candidate_base) == _match_key(desired_base):
            spelling_rank = 0
        elif normalized(candidate_base) == normalized(desired_base):
            spelling_rank = 1
        else:
            continue
        if candidate_diameter is not None:
            if target_diameter is None or not math.isclose(
                    candidate_diameter, target_diameter, rel_tol=0.0, abs_tol=0.0005):
                continue
            diameter_rank = 0
        else:
            diameter_rank = 1
        if bundle.filaments.find_preset(name) is None:
            continue
        # Preserve the established resolver hierarchy: exact spelling first,
        # then User before System/Orca, then normalized spelling. Within each
        # source/spelling tier, matching explicit diameter beats no diameter.
        rank = (spelling_rank, source_rank, diameter_rank, user_suffix_rank)
        ranked.setdefault(rank, []).append(name)

    if ranked:
        best_rank = min(ranked)
        matches = ranked[best_rank]
        if len(matches) == 1:
            return matches[0]
        raise RuntimeError("Ambiguous Orca preset: " + str(desired))
    suffix = (f" for {target_diameter:g} mm nozzle" if target_diameter is not None else "")
    raise RuntimeError("No available matching Orca preset" + suffix + "; selection skipped: " + str(desired))


_unavailable_presets = set()
def resolve_channel_preset(bundle, desired, slot):
    # The mapping stage may return an already validated nearest-size fallback.
    if desired and bundle.filaments.find_preset(desired) is not None:
        return desired
    diameter = active_printer_nozzle_diameter(slot)
    key = (active_printer_connection()[0], slot, str(desired), diameter)
    try:
        target = resolve_existing_preset(bundle, desired, diameter)
    except RuntimeError as exc:
        if key not in _unavailable_presets:
            debug_event("WARN", "filament_preset_unavailable", slot="S"+str(slot), desired=desired, reason=str(exc), action="keep_current_selection")
            _unavailable_presets.add(key)
        return None
    _unavailable_presets.discard(key)
    return target


def discover_orca_slots():
    """Read active Orca slots; this is NOT a physical extruder count."""
    try:
        bundle = orca.host.preset_bundle()
        names = list(bundle.current_filament_preset_names())
        return len(names)
    except Exception as exc:
        debug_event("WARN", "orca_slot_discovery_failed", error=str(exc))
        return None


def physical_slot_count(bundle, total):
    if total is None or total < 1:
        return None
    try:
        raw = bundle.full_config_value("filament_is_mixed")
    except Exception:
        return total  # legacy API: original exact-count safety remains
    if raw is None or str(raw).strip() == "":
        return total
    flags = [v.strip() for v in str(raw).split(",")]
    if len(flags) != total or any(v not in ("0", "1") for v in flags):
        return None
    physical = flags.count("0")
    return physical if physical and flags == ["0"] * physical + ["1"] * (total - physical) else None


def discover_real_lanes(lane_data):
    """Discover numbered AFC lanes; do not invent missing lanes."""
    if not isinstance(lane_data, dict):
        return []
    indices = []
    for key in lane_data:
        match = re.fullmatch(r"lane([1-9][0-9]*)", str(key))
        if match and isinstance(lane_data[key], dict):
            indices.append(int(match.group(1)) - 1)
    return sorted(set(indices))


def matched_channel_indices(mapped_slots, orca_count):
    """Conservative positional matching: only contiguous lanes E0.. and Orca slots."""
    if orca_count is None or orca_count < 1:
        return []
    indices = sorted(int(key[1:]) for key in mapped_slots
                     if re.fullmatch(r"E[0-9]+", key))
    if indices != list(range(len(indices))):
        return []
    # Partial matches are unsafe: Sync Now and startup sync must never
    # silently update only the first N channels of a different printer.
    if len(indices) != orca_count:
        return []
    return indices


def sync_all_real_lanes(capability, request_id, mapped_slots):
    """One-shot reconciliation; never uses simulated E3 data."""
    result = {"request_id": request_id, "mode": "sync_now",
              "time": time.strftime("%Y-%m-%d %H:%M:%S"),
              "success": False, "channels": []}
    try:
        cfg = read_capability_config(capability)
        if cfg["dummy_e3_enabled"]:
            raise RuntimeError("Disable dummy E3 before Sync Now")
        if not mapped_slots:
            raise RuntimeError("No real Moonraker lanes found")
        bundle = orca.host.preset_bundle()
        initial = [str(x) for x in bundle.current_filament_preset_names()]
        indices = matched_channel_indices(mapped_slots, physical_slot_count(bundle, len(initial)))
        if not indices:
            raise RuntimeError("No safely matched contiguous Orca/AFC channels")
        for i in indices:
            lane = mapped_slots[f"E{i}"]
            if lane.get("dummy") or str(lane.get("klipper_material", "")).strip().casefold() in ("", "unknown", "empty"):
                raise RuntimeError(f"E{i} has no valid real filament data")
        for i in indices:
            desired = mapped_slots[f"E{i}"]["orca_preset_name"]
            item = {"channel": i + 1, "mapped_preset": desired}
            try:
                target = resolve_channel_preset(orca.host.preset_bundle(), desired, i+1)
                if target is None:
                    item.update(success=False, skipped=True, reason="preset_unavailable", error="No matching preset; existing selection kept")
                    result["channels"].append(item)
                    continue
                item["target_preset"] = target
                applied = apply_preset_to_slot(i + 1, target)
                item["success"] = applied["success"]
                item["changed"] = applied["before"][i] != applied["after"][i]
                if not item["success"]:
                    item["error"] = "Verification failed"
            except Exception as exc:
                item["success"] = False
                item["error"] = f"{type(exc).__name__}: {exc}"
            result["channels"].append(item)
        result["before"] = initial
        result["after"] = [str(x) for x in orca.host.preset_bundle().current_filament_preset_names()]
        result["success"] = all(x["success"] for x in result["channels"])
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    publish_apply_result(capability, result)


def publish_apply_result(capability, result):
    # Keep the API payload 1-based for Orca/UI, but use E0..E3 in debug logs.
    logged = dict(result)
    if isinstance(logged.get("target_slot"), int):
        logged["lane"] = f'E{logged.pop("target_slot") - 1}'
    if isinstance(logged.get("channels"), list):
        logged["channels"] = [
            {**{k: v for k, v in item.items() if k != "channel"},
             "lane": f'E{item["channel"] - 1}'} if isinstance(item, dict) and isinstance(item.get("channel"), int) else item
            for item in logged["channels"]
        ]
    debug_event("INFO" if result.get("success") else "WARN" if result.get("skipped") else "WARN" if result.get("channels") and all(x.get("success") or x.get("skipped") for x in result["channels"]) else "ERROR", "apply_result",
                mode=result.get("mode", "manual"), result=logged)
    """Publish to both persistent status and Orca config for live JS polling."""
    try:
        with open(apply_result_path, "w", encoding="utf-8") as fh:
            json.dump(result, fh, indent=2)
    except OSError:
        pass


def apply_e3_test(capability, request_id):
    result = {"request_id": request_id, "time": time.strftime("%Y-%m-%d %H:%M:%S"),
              "target_slot": 4, "target_preset": "Generic PLA-Wood", "success": False,
              "mode": "manual"}
    try:
        cfg = read_capability_config(capability)
        if not cfg["dummy_e3_enabled"]:
            raise RuntimeError("Enable dummy E3 before applying")
        target = map_material_to_orca_preset("Generic", "PLA", "PLA-Wood", cfg["filament_mapping"])
        result["target_preset"] = target
        if target != "Generic PLA-Wood":
            raise RuntimeError("E3 mapping no longer points to Generic PLA-Wood")
        result.update(apply_preset_to_slot(4, target))
        if not result["success"]:
            result["error"] = "Verification failed; no automatic retry"
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    publish_apply_result(capability, result)


def run_background_bridge(capability):
    """Background worker. Reads persistent settings and local sync requests."""
    last_apply_request = None
    # A request already present at worker startup is historical, not a new click.
    # Persist its ID separately so restarting the worker cannot replay it.
    last_sync_request = None
    previous_lane_signatures = {}
    previous_auto_enabled = False
    auto_state_initialized = False
    last_saved_settings = None
    last_valid_lane_details = {}
    last_spoolman_problem = None
    missing_spoolman_url_reported = False
    pending_spoolman_host_reported = None
    live_display = {}
    live_display_host = None
    live_display_uuid = None
    startup_sync_pending = bool(read_persistent_config().get("auto_apply_enabled", False))
    startup_sync_started = time.monotonic()
    initial_printer_grace_seconds = 30
    startup_sync_deadline_seconds = 120
    startup_sync_ready_polls = 0
    startup_sync_last_wait_reason = None
    last_printer_connection = None
    last_nozzle_history_check = 0.0
    last_progress_checkpoint = 0.0
    last_mapping_warning = None
    last_mixed_probe = None
    last_layout = None
    last_cleanup = -1e9
    profile_sync_connection = None
    profile_sync_started = 0.0
    profile_sync_ready_polls = 0
    profile_sync_last_reason = None
    while not capability.stop_event.is_set():
        if time.monotonic() - last_cleanup >= 3600:
            last_cleanup = time.monotonic()
            try:
                removed = cleanup_checkpoints()
                if removed > 0:
                    debug_event("INFO", "checkpoint_cleanup_completed", source="automatic", removed=removed)
            except (OSError, ValueError) as exc:
                debug_event("WARN", "checkpoint_cleanup_failed", source="automatic", reason=str(exc))
        config = read_capability_config(capability)
        # For ordinary worker polls, the persisted values are authoritative.
        stable = read_persistent_config()
        for key in ("interval", "auto_apply_enabled", "spoolman_url", "dummy_e3_enabled", "low_stock_percent"):
            if key in stable:
                config[key] = normalize_config(stable)[key]
        if not config.get("spoolman_url"):
            if not missing_spoolman_url_reported:
                debug_event("INFO", "spoolman_not_configured", setup_required=False,
                            reason="spoolman_url_missing")
                missing_spoolman_url_reported = True
        else:
            missing_spoolman_url_reported = False
        # A newly saved host has not been granted permission in this activation.
        # Keep printer/AFC polling active, but never send Spoolman requests until
        # the user reactivates the plugin and approves the host permission.
        pending_spoolman_host = (config["spoolman_url"] if config.get("spoolman_url")
                                and not spoolman_host_declared(config["spoolman_url"]) else None)
        if pending_spoolman_host != pending_spoolman_host_reported:
            if pending_spoolman_host:
                debug_event("INFO", "spoolman_reactivation_required",
                            reason="host_permission_not_declared", action="reactivate_plugin")
            pending_spoolman_host_reported = pending_spoolman_host
        request = config.get("apply_e3_request")
        if request and request != last_apply_request:
            last_apply_request = request
            apply_e3_test(capability, request)
        # Surface active-vs-persistent mismatches instead of silently hiding them.
        saved_config = read_persistent_config()
        mismatch = {key: {"active": config.get(key), "persistent": saved_config.get(key)}
                    for key in ("interval", "auto_apply_enabled", "spoolman_url")
                    if key in saved_config and config.get(key) != saved_config.get(key)}
        if mismatch != getattr(run_background_bridge, "_last_mismatch", None):
            if mismatch:
                debug_event("WARN", "settings_state_mismatch", differences=mismatch)
            run_background_bridge._last_mismatch = mismatch
        current_interval = config["interval"]
        filament_mapping = config["filament_mapping"]

        # Arming auto-apply must establish a fresh baseline, not replay changes
        # that happened while automatic selection was disabled.
        auto_enabled = config["auto_apply_enabled"] and bool(config.get("spoolman_url"))
        if not auto_state_initialized or auto_enabled != previous_auto_enabled:
            with capability._migration_lock:
                if getattr(capability, "_last_reported_auto_enabled", None) != auto_enabled:
                    capability._last_reported_auto_enabled = auto_enabled
                    debug_event("INFO", "auto_apply_initialized" if not auto_state_initialized else "auto_apply_toggled", enabled=auto_enabled)
        # Keep the last real lane identities even while disabled, so arming
        # does not discard observations or silently miss the next change.
        # Arming itself must not trigger a change.
        just_enabled = auto_enabled and not previous_auto_enabled
        if just_enabled:
            debug_event("INFO", "auto_apply_baseline_initialized", mode="observe_only", auto_apply_skipped=True)
        previous_auto_enabled = auto_enabled
        auto_state_initialized = True
        profile_sync_enabled = config.get("sync_on_printer_profile_change", True) is True
        if not auto_enabled or not profile_sync_enabled:
            profile_sync_connection = None
            profile_sync_ready_polls = 0
        auto_candidates = []
        status_update = {
            "status": "Initializing",
            "orca_slot_count": discover_orca_slots(),
            "afc_lane_count": 0,
            "channel_mapping_status": "Not yet discovered",
            "last_update": time.strftime("%H:%M:%S"),
            "last_update_epoch": time.time(),
            "interval": current_interval,
            "error": "None",
            "mapped_slots": {},
            "spoolman_connection": "Unknown"
        }

        printer_name, printer_ip = active_printer_connection()
        printer_connection = (printer_name, printer_ip)
        if getattr(capability, "nozzle_sync_pending", False):
            capability.nozzle_sync_pending = False
            if auto_enabled and profile_sync_enabled:
                profile_sync_connection = printer_connection
                profile_sync_started = time.monotonic()
                profile_sync_ready_polls = 0
                profile_sync_last_reason = None
                debug_event("INFO", "nozzle_change_profile_sync_queued",
                            printer=printer_name, reason="ffz_nozzle_registry_changed")
            else:
                debug_event("INFO", "nozzle_change_profile_sync_skipped",
                            reason="auto_apply_or_spoolman_not_enabled")
        status_update["printer_name"] = printer_name or ""
        status_update["printer_ip"] = printer_ip or ""
        if last_printer_connection is not None and printer_connection != last_printer_connection:
            previous_lane_signatures.clear()
            last_valid_lane_details.clear()
            startup_sync_pending = False
            startup_sync_ready_polls = 0
            profile_sync_connection = (printer_connection if auto_enabled and profile_sync_enabled else None)
            profile_sync_started = time.monotonic()
            profile_sync_ready_polls = 0
            profile_sync_last_reason = None
            debug_event("INFO", "active_printer_changed", previous=last_printer_connection,
                        current=printer_connection, auto_apply_suspended=True)
        printer_just_changed = (last_printer_connection is not None and
                                printer_connection != last_printer_connection)
        last_printer_connection = printer_connection

        # Publish a transitional state before blocking network I/O. The
        # frontend must not keep showing the previous printer's result while
        # this printer is being checked.
        if printer_just_changed and printer_ip and printer_host_declared(printer_ip):
            transitional = dict(status_update)
            transitional["status"] = "Connecting"
            transitional["error"] = "Checking connection to the selected printer."
            transitional["mapped_slots"] = {}
            try:
                publish_lane_status(transitional)
            except OSError:
                pass

        if printer_ip and printer_host_declared(printer_ip):
            try:
                api_url = f"http://{printer_ip}:7125/server/database/item?namespace=lane_data"
                req = urllib.request.Request(api_url, headers={"User-Agent": "FFZ Sync_Service"})

                with urllib.request.urlopen(req, timeout=3) as response:
                    if response.status == 200:
                        raw_data = response.read().decode("utf-8")
                        parsed_json = json.loads(raw_data)
                        val = parsed_json.get("result", {}).get("value", {})
                        status_update["status"] = "Connected"
                        _transport_result("moonraker", True, host=printer_ip + ":7125")
                        # Cache only after a successful Moonraker response.
                        # Never store a printer merely because Orca lists it.
                        if isinstance(val, dict):
                            remember_connected_printer_host(printer_ip)

                        lane_indices = discover_real_lanes(val)
                        status_update["spoolman_connection"] = (
                            "Not configured" if not config.get("spoolman_url") else
                            "Disconnected" if _spoolman_transport_is_down() else "Connected")
                        status_update["afc_lane_count"] = len(lane_indices)
                        total_count = status_update["orca_slot_count"]
                        orca_count = physical_slot_count(orca.host.preset_bundle(), total_count)
                        status_update["physical_slot_count"] = orca_count
                        status_update["mixed_slot_count"] = total_count - orca_count if orca_count is not None else None
                        if orca_count is not None:
                            layout = (printer_connection, total_count, orca_count, len(lane_indices))
                            if last_layout and last_layout[0] == printer_connection and layout != last_layout:
                                debug_event("INFO", "filament_channel_layout_changed", orca_slots_before=last_layout[1], orca_slots_after=total_count, physical_slots=orca_count, mixed_slots_before=last_layout[1]-last_layout[2], mixed_slots_after=total_count-orca_count, afc_lanes=len(lane_indices))
                            last_layout = layout
                        contiguous = lane_indices == list(range(len(lane_indices)))
                        compatible = (contiguous and orca_count is not None
                                      and len(lane_indices) == orca_count)
                        status_update["channel_mapping_status"] = (
                            "Matched by index" if compatible else
                            "Mismatch or unverified lane-to-slot mapping; automatic selection disabled")
                        warning_key = (printer_connection, total_count, orca_count, tuple(lane_indices))
                        if compatible and last_mapping_warning is not None:
                            debug_event("INFO", "channel_mapping_restored", orca_slots=orca_count, afc_lanes=lane_indices)
                            last_mapping_warning = None
                        if not compatible and not startup_sync_pending and warning_key != last_mapping_warning:
                            last_mapping_warning = warning_key
                            # During startup, startup_sync_waiting reports the transient
                            # mismatch at INFO level. Preserve WARN during normal use.
                            debug_event("WARN", "channel_count_mismatch",
                                        orca_slots=orca_count, afc_lanes=lane_indices,
                                        auto_apply_skipped=True)
                        if not compatible and warning_key != last_mixed_probe:
                            last_mixed_probe = warning_key
                            try:
                                bundle = orca.host.preset_bundle()
                                probe = {}
                                for key in ("filament_is_mixed", "filament_mixed_components", "filament_mixed_sublayer_ratios"):
                                    try:
                                        value = bundle.full_config_value(key)
                                        probe[key] = {"type": type(value).__name__, "value": str(value)[:1000]}
                                    except Exception as exc:
                                        probe[key] = {"error": str(exc)[:200]}
                                debug_event("INFO", "mixed_filament_api_probe", orca_slots=orca_count, fields=probe)
                            except Exception as exc:
                                debug_event("INFO", "mixed_filament_api_probe_unavailable", error=str(exc)[:200])
                        if compatible:
                            last_mixed_probe = None
                        for i in lane_indices:
                            lane_key = f"lane{i+1}"
                            mat = "Unknown"
                            lane_spool_id = None
                            col = "#FFFFFF"
                            vendor = ""
                            subtype = ""
                            details = None

                            if lane_key in val:
                                lane_info = val[lane_key]
                                if isinstance(lane_info, dict):
                                    spool_id = lane_info.get("spool_id")
                                    details = (spoolman_lane_data(config["spoolman_url"], spool_id)
                                               if config["spoolman_url"] and spool_id else None)
                                    if details and details.get("material"):
                                        last_valid_lane_details[i] = details
                                        mat = details["material"]
                                        col = details["color"]
                                        vendor = details["vendor"]
                                        subtype = details["subtype"]
                                    else:
                                        reason = ("spoolman_url_missing" if not config["spoolman_url"]
                                                  else "spoolman_reactivation_required" if pending_spoolman_host
                                                  else "spool_id_missing" if not spool_id
                                                  else "spoolman_lookup_failed_or_incomplete")
                                        problem = (reason, str(spool_id), i)
                                        if (reason not in ("spoolman_url_missing", "spoolman_reactivation_required")
                                                and not _spoolman_transport_is_down()
                                                and problem != last_spoolman_problem):
                                            debug_event("WARN", "lane_spoolman_data_unavailable",
                                                        lane=f"E{i}", spool_id=spool_id, reason=reason,
                                                        auto_apply_skipped=True)
                                            last_spoolman_problem = problem
                                        cached = last_valid_lane_details.get(i)
                                        if cached and cached.get("spool_id") == spool_id:
                                            mat, col = cached["material"], cached["color"]
                                            vendor, subtype = cached["vendor"], cached["subtype"]
                                        else:
                                            mat, col, vendor, subtype = "Unknown", "#777777", "", ""
                                    lane_spool_id = spool_id

                            if mat == "Unknown" and lane_spool_id:
                                # Never learn an unavailable identity as a genuine spool change.
                                status_update["mapped_slots"][f"E{i}"] = {
                                    "remaining_weight": None, "initial_weight": None, "remaining_percent": None, "low_stock": False,
                                    "spool_id": lane_spool_id, "data_source": "Unavailable",
                                    "klipper_material": mat, "klipper_vendor": vendor,
                                    "klipper_subtype": subtype, "orca_preset_name": None,
                                    "color": col, "dummy": False}
                                continue

                            if i == 3 and config["dummy_e3_enabled"]:
                                mat, col, vendor, subtype = "PLA", "#B68A58", "Generic", "PLA-Wood"

                            mapped_preset = map_material_to_orca_preset(
                                vendor, mat, subtype, filament_mapping,
                                active_printer_nozzle_diameter(i + 1)
                            )

                            try:
                                resolved_display = resolve_channel_preset(orca.host.preset_bundle(), mapped_preset, i+1) if mapped_preset else None
                            except Exception:
                                resolved_display = None
                            # Profile identity deliberately excludes color. A color-only
                            # change refreshes the UI but never selects a new preset.
                            # Normalize whitespace/case to avoid spurious selections.
                            signature = tuple(str(x or "").strip().casefold()
                                              for x in (mat, vendor, subtype))
                            old_signature = previous_lane_signatures.get(i)
                            if i == 3 and config["dummy_e3_enabled"]:
                                # Do not learn the simulated lane as a real baseline.
                                previous_lane_signatures.pop(i, None)
                            else:
                                if old_signature is not None and signature != old_signature and not just_enabled:
                                    debug_event("INFO", "lane_identity_changed", lane=f"E{i}",
                                                before=list(old_signature), after=list(signature),
                                                mapped_preset=mapped_preset, auto_enabled=auto_enabled,
                                                just_enabled=just_enabled)
                                    if (auto_enabled and compatible and not just_enabled and
                                            str(mat).strip().casefold() not in ("unknown", "empty", "")):
                                        if mapped_preset:
                                            auto_candidates.append((i + 1, mapped_preset))
                                            debug_event("INFO", "auto_candidate_queued", lane=f"E{i}",
                                                        target=mapped_preset)
                                        else:
                                            debug_event("WARN", "auto_apply_skipped_no_mapping", lane=f"E{i}", material=mat)
                                previous_lane_signatures[i] = signature
                            remaining = details.get("remaining_weight") if details else None
                            initial = details.get("initial_weight") if details else None
                            percentage = (round(100 * remaining / initial, 1)
                                          if remaining is not None and initial is not None and initial > 0 else None)
                            low_stock = (percentage is not None and percentage <= config["low_stock_percent"])
                            status_update["mapped_slots"][f"E{i}"] = {
                                "remaining_weight": remaining,
                                "initial_weight": initial,
                                "remaining_percent": percentage,
                                "low_stock": low_stock,
                                "spool_id": lane_spool_id,
                                "data_source": "Spoolman" if mat != "Unknown" else "Unavailable",
                                "klipper_material": mat,
                                "klipper_vendor": vendor,
                                "klipper_subtype": subtype,
                                "orca_preset_name": mapped_preset,
                                "resolved_preset_name": resolved_display,
                                "color": col,
                                "dummy": i == 3 and config["dummy_e3_enabled"],
                            }
                        status_update["spoolman_connection"] = (
                            "Not configured" if not config.get("spoolman_url") else
                            "Disconnected" if _spoolman_transport_is_down() else "Connected")
                    else:
                        status_update["status"] = "API Error"
                        status_update["error"] = f"HTTP Status {response.status}"
                        _transport_result("moonraker", False, RuntimeError(status_update["error"]), printer_ip + ":7125")
            except Exception as e:
                status_update["status"] = "Connection Failed"
                status_update["error"] = str(e)
                _transport_result("moonraker", False, e, printer_ip + ":7125")
        else:
            # Orca 2.5 Stable may expose its default one-slot profile before
            # restoring the selected printer. This is not yet a permission error.
            # The grace period affects display only; no network access or
            # synchronization is attempted without a declared printer host.
            in_startup_grace = (time.monotonic() - startup_sync_started < initial_printer_grace_seconds)
            if in_startup_grace and not printer_ip:
                status_update["status"] = "Initializing"
                status_update["error"] = "Waiting for Orca to load the active printer profile."
            elif in_startup_grace and printer_ip:
                status_update["status"] = "Connecting"
                status_update["error"] = "Waiting for printer permissions to finish initializing."
            else:
                status_update["status"] = "Printer Permission Required" if printer_ip else "No Active Printer"
                status_update["error"] = (
                    "Printer host is not declared for this activation; reactivate FFZ Sync to request access."
                    if printer_ip else "Active Orca printer or its print_host could not be identified safely.")

        if capability.stop_event.is_set():
            break
        if active_printer_connection() != printer_connection:
            status_update["status"] = "Printer Changed"
            status_update["error"] = "Active printer changed during polling; sync skipped."
            status_update["mapped_slots"] = {}
            auto_candidates = []
            startup_sync_pending = False
            profile_sync_connection = None
        # Diagnostic progress snapshots: no nozzle hours are modified.
        if (status_update.get("status") == "Connected" and printer_ip and
                time.monotonic() - last_progress_checkpoint >= 15):
            last_progress_checkpoint = time.monotonic()
            try:
                decision = maintenance_identity(_printer_registry, printer_ip,
                    _maintenance_moonraker_request, _component_registry,
                    MigrationJournal(USER_CONFIG_DIR))
                if decision["status"] != "ready":
                    raise ValueError("Maintenance identity: " + decision["status"])
                pid = decision["printer_id"]
                def verify_progress_identity():
                    current = maintenance_identity(_printer_registry, printer_ip,
                        _maintenance_moonraker_request, _component_registry,
                        MigrationJournal(USER_CONFIG_DIR))
                    return current.get("status") == "ready" and current.get("printer_id") == pid
                active = capture_print_progress_checkpoint(printer_ip, printer_id=pid,
                    verify_identity=verify_progress_identity)
                cached = _live_estimate_cache.get(pid, {})
                live_display = cached.get("tools", {}) if active and cached.get("valid") and cached.get("session") == _checkpoint_sessions.get(pid, {}).get("session") else {}
                live_display_host = printer_ip
                live_display_uuid = pid
            except (OSError, ValueError, TimeoutError, urllib.error.URLError) as exc:
                live_display = {}
                live_display_uuid = None
                # Noncritical: keep filament sync and completed-job tracking running.
                error = str(exc)[:140]
                if getattr(run_background_bridge, "_last_progress_error", None) != error:
                    debug_event("INFO", "print_progress_checkpoint_unavailable", reason=error)
                run_background_bridge._last_progress_error = error
            else:
                if getattr(run_background_bridge, "_last_progress_error", None) is not None:
                    debug_event("INFO", "print_progress_checkpoint_restored")
                run_background_bridge._last_progress_error = None
        if (status_update.get("status") == "Connected" and printer_ip and
                time.monotonic() - last_nozzle_history_check >= 30):
            last_nozzle_history_check = time.monotonic()
            try:
                _scan_migrated_component_history(printer_ip)
            except (OSError, ValueError, KeyError, TypeError, TimeoutError, urllib.error.URLError) as exc:
                # Never fall back to IP-based accounting after global import.
                error = str(exc)[:180]
                if getattr(run_background_bridge, "_last_nozzle_error", None) != error:
                    debug_event("INFO", "component_history_unavailable", reason=error)
                run_background_bridge._last_nozzle_error = error
            else:
                run_background_bridge._last_nozzle_error = None
                if live_display_uuid:
                    try:
                        _update_global_extruders(printer_ip, live_display_uuid, {"action": "activity"})
                    except (OSError, ValueError, KeyError) as exc:
                        debug_event("WARN", "maintenance_activity_unavailable", reason=str(exc))
        live_key = live_display_uuid
        status_update["maintenance_printer_id"] = live_key
        status_update["live_nozzle_tools"] = (
            live_display if status_update.get("status") == "Connected" and
            live_display_host == printer_ip and live_key in _live_estimate_cache else {})
        if status_update["live_nozzle_tools"]:
            try:
                current = maintenance_identity(_printer_registry, printer_ip,
                    _maintenance_moonraker_request, _component_registry, MigrationJournal(USER_CONFIG_DIR))
                if current.get("status") != "ready" or current.get("printer_id") != live_key:
                    status_update["live_nozzle_tools"] = {}
            except (OSError, ValueError, KeyError, TypeError):
                status_update["live_nozzle_tools"] = {}
        try:
            status_update["live_extruder_tools"] = _global_live_extruder_tools(
                live_key, status_update["live_nozzle_tools"])
        except (OSError, ValueError):
            status_update["live_extruder_tools"] = {}
        try:
            publish_lane_status(status_update)
        except Exception:
            pass
        if capability.stop_event.is_set():
            break
        # Requests are commands, not durable settings. Ignore a request inherited
        # at startup and only execute a *new* request ID once per worker lifetime.
        server = capability.apply_status_server
        if server:
            with server.sync_lock:
                sync_request = server.sync_request
        else:
            sync_request = None
        sync_is_new = False
        if active_printer_connection() != printer_connection:
            sync_request = None
            auto_candidates = []
            startup_sync_pending = False
            profile_sync_connection = None
        if sync_request and sync_request != last_sync_request:
            last_sync_request = sync_request
            sync_is_new = True
            if status_update["status"] == "Connected":
                if status_update["channel_mapping_status"] != "Matched by index":
                    publish_apply_result(capability, {"request_id": sync_request,
                        "mode": "sync_now", "success": False,
                        "error": "Orca/AFC channel counts or mapping do not match"})
                else:
                    sync_all_real_lanes(capability, sync_request, status_update["mapped_slots"])
            else:
                publish_apply_result(capability, {"request_id": sync_request,
                    "mode": "sync_now", "success": False,
                    "error": "Moonraker data unavailable; synchronization cancelled"})

        # A manual Sync Now takes precedence over pending startup reconciliation.
        if sync_is_new and startup_sync_pending:
            startup_sync_pending = False
            debug_event("INFO", "startup_sync_skipped", reason="superseded_by_sync_now")

        # Profile-change reconciliation is separate from startup sync and normal
        # filament-identity Auto Apply. It is a one-shot, never periodic enforcement.
        # A manual sync supersedes this request even when the manual attempt fails.
        if sync_is_new:
            profile_sync_connection = None
        if profile_sync_connection is not None:
            if (not auto_enabled or not profile_sync_enabled
                    or active_printer_connection() != profile_sync_connection):
                profile_sync_connection = None
                profile_sync_ready_polls = 0
            elif time.monotonic() - profile_sync_started >= 120:
                debug_event("WARN", "profile_change_sync_skipped", reason="readiness_timeout")
                profile_sync_connection = None
            else:
                slots = status_update["mapped_slots"]
                indices = matched_channel_indices(slots, status_update.get("physical_slot_count"))
                ready = (status_update["status"] == "Connected"
                         and status_update["channel_mapping_status"] == "Matched by index"
                         and bool(indices) and all(
                             isinstance(slots.get(f"E{i}"), dict)
                             and slots[f"E{i}"].get("data_source") == "Spoolman"
                             and slots[f"E{i}"].get("orca_preset_name") for i in indices))
                reason = ("printer_not_connected" if status_update["status"] != "Connected"
                          else "channel_count_mismatch" if status_update["channel_mapping_status"] != "Matched by index"
                          else "incomplete_spoolman_data" if not ready else None)
                bundle = None
                current = None
                if ready:
                    try:
                        bundle = orca.host.preset_bundle()
                        current = [str(x) for x in bundle.current_filament_preset_names()]
                        if physical_slot_count(bundle, len(current)) != len(indices):
                            ready = False
                            reason = "orca_preset_channels_not_ready"
                    except Exception:
                        ready = False
                        reason = "orca_preset_bundle_not_ready"
                if not ready:
                    profile_sync_ready_polls = 0
                    if reason != profile_sync_last_reason:
                        debug_event("INFO", "profile_change_sync_waiting", reason=reason)
                        profile_sync_last_reason = reason
                else:
                    profile_sync_ready_polls += 1
                    if profile_sync_ready_polls >= 2:
                        # Consume BEFORE any mutation, including failed applications.
                        profile_sync_connection = None
                        try:
                            targets = [resolve_channel_preset(bundle, slots[f"E{i}"]["orca_preset_name"], i+1)
                                       for i in indices]
                            changed = []
                            for i, target in zip(indices, targets):
                                if active_printer_connection() != printer_connection:
                                    raise RuntimeError("Printer changed during profile reconciliation")
                                if target is None or current[i] == target:
                                    continue
                                result = apply_preset_to_slot(i + 1, target)
                                debug_event("INFO" if result["success"] else "ERROR",
                                            "profile_change_sync_apply_result", lane=f"E{i}", target=target, **result)
                                if not result["success"]:
                                    raise RuntimeError(f"Profile sync verification failed for channel {i + 1}")
                                changed.append(f"E{i}")
                            debug_event("INFO", "profile_change_sync_completed", changed_lanes=changed)
                        except Exception as exc:
                            debug_event("ERROR", "profile_change_sync_failed",
                                        error=f"{type(exc).__name__}: {exc}")

        # Startup reconciliation retries only while the host is initializing.
        # Require two consecutive complete snapshots, then apply at most once.
        # Never retry a partial/failed application or enforce profiles periodically.
        if startup_sync_pending and active_printer_connection() == printer_connection:
            if not auto_enabled:
                startup_sync_pending = False
            elif time.monotonic() - startup_sync_started >= startup_sync_deadline_seconds:
                startup_sync_pending = False
                debug_event("WARN", "startup_sync_skipped", reason="startup_readiness_timeout",
                            timeout_seconds=startup_sync_deadline_seconds)
            else:
                slots = status_update["mapped_slots"]
                indices = matched_channel_indices(slots, status_update.get("physical_slot_count"))
                ready = (status_update["status"] == "Connected"
                         and status_update["channel_mapping_status"] == "Matched by index"
                         and bool(indices) and all(
                    isinstance(slots.get(f"E{i}"), dict)
                    and slots[f"E{i}"].get("data_source") == "Spoolman"
                    and slots[f"E{i}"].get("orca_preset_name")
                    for i in indices))
                reason = ("printer_not_connected" if status_update["status"] != "Connected"
                          else "channel_count_mismatch" if status_update["channel_mapping_status"] != "Matched by index"
                          else "incomplete_spoolman_data" if not ready else None)
                bundle = None
                current = None
                if ready:
                    try:
                        bundle = orca.host.preset_bundle()
                        current = [str(x) for x in bundle.current_filament_preset_names()]
                        if physical_slot_count(bundle, len(current)) != len(indices):
                            ready = False
                            reason = "orca_preset_channels_not_ready"
                    except Exception as exc:
                        ready = False
                        reason = "orca_preset_bundle_not_ready"
                if not ready:
                    startup_sync_ready_polls = 0
                    if reason != startup_sync_last_wait_reason:
                        debug_event("INFO", "startup_sync_waiting", reason=reason,
                                    orca_slots=status_update["orca_slot_count"],
                                    afc_lanes=status_update["afc_lane_count"])
                        startup_sync_last_wait_reason = reason
                else:
                    startup_sync_ready_polls += 1
                    if startup_sync_ready_polls >= 2:
                        # One-shot is consumed BEFORE any mutating call.
                        startup_sync_pending = False
                        try:
                            targets = [resolve_channel_preset(bundle, slots[f"E{i}"]["orca_preset_name"], i+1)
                                       for i in indices]
                            changed = []
                            for i, target in zip(indices, targets):
                                if target is None or current[i] == target:
                                    continue
                                debug_event("INFO", "startup_sync_apply_started", lane=f"E{i}", target=target)
                                result = apply_preset_to_slot(i+1, target)
                                debug_event("INFO" if result["success"] else "ERROR", "startup_sync_apply_result",
                                            lane=f"E{i}", target=target, **result)
                                if not result["success"]:
                                    raise RuntimeError(f"Startup sync verification failed for channel {i+1}")
                                changed.append(f"E{i}")
                            debug_event("INFO", "startup_sync_completed", changed_lanes=changed)
                        except Exception as exc:
                            debug_event("ERROR", "startup_sync_failed", error=f"{type(exc).__name__}: {exc}")

        # Process every valid changed lane; a stale Sync Now request must never
        # block automatic selection. A *new* manual sync supersedes this cycle.
        if (auto_candidates and not sync_is_new and status_update["status"] == "Connected"
                and active_printer_connection() == printer_connection):
            for slot_number, target in auto_candidates:
                if active_printer_connection() != printer_connection:
                    break
                debug_event("INFO", "auto_apply_started", lane=f"E{slot_number - 1}", target=target)
                result = {"mode": "automatic", "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                          "target_slot": slot_number, "target_preset": target, "success": False}
                try:
                    resolved_target = resolve_channel_preset(orca.host.preset_bundle(), target, slot_number)
                    if resolved_target is None:
                        result["skipped"] = True
                        raise RuntimeError("No matching preset; existing selection kept")
                    result["resolved_preset"] = resolved_target
                    debug_event("INFO", "auto_preset_resolved", lane=f"E{slot_number - 1}",
                                mapped=target, resolved=resolved_target)
                    result.update(apply_preset_to_slot(slot_number, resolved_target))
                    # The 'before' snapshot is taken immediately before begin_update,
                    # not when the lane identity was detected. Another host action
                    # may already have changed the selected preset in between.
                    if result.get("selection_observation") == "already_selected_at_apply":
                        debug_event("INFO", "auto_apply_already_selected_at_call",
                                    lane=f"E{slot_number - 1}", target=resolved_target,
                                    note="No change observed within apply_preset_to_slot; earlier host changes cannot be inferred")
                    if not result["success"]:
                        result["error"] = "Verification failed; no automatic retry"
                except Exception as exc:
                    result["error"] = f"{type(exc).__name__}: {exc}"
                publish_apply_result(capability, result)

        # Check only the active printer identity at one-second intervals.
        # A printer switch or a successful manual permission probe wakes the
        # worker immediately, without increasing Moonraker/Spoolman polling.
        # Clear the event BEFORE waiting so a wake during a poll is retained.
        deadline = time.monotonic() + current_interval
        while not capability.stop_event.is_set():
            if capability.settings_changed_event.is_set():
                capability.settings_changed_event.clear()
                break
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            if capability.settings_changed_event.wait(min(1.0, remaining)):
                capability.settings_changed_event.clear()
                break
            if active_printer_connection() != last_printer_connection:
                break


# One backend for both the main tab and the legacy Config view.
_active_core_service = None

class FFZSyncCapability(orca.script.ScriptPluginCapabilityBase):
    def __init__(self):
        super().__init__()
        self._migration_complete = False
        self._migration_lock = threading.RLock()
        self.stop_event = threading.Event()
        self.settings_changed_event = threading.Event()
        self.nozzle_sync_pending = False
        self.bg_thread = None
        self.apply_status_server = None
        self._stopping = False

    def on_load(self):
        """Start workers only after Orca has loaded the capability."""
        global _active_core_service
        self._stopping = False
        self.stop_event.clear()
        self.settings_changed_event.clear()
        with _denied_spoolman_lock:
            _denied_spoolman_urls.clear()
        _active_core_service = self
        _nozzle_history_diagnostic._successful = set()
        _nozzle_history_diagnostic._last = None
        os.makedirs(USER_CONFIG_DIR, exist_ok=True)
        # Each session starts with a fresh debug log, outside the install folder.
        with _debug_lock:
            with open(debug_log_path, "w", encoding="utf-8") as fh:
                json.dump([], fh)
        # Recover before exposing any maintenance writers. A conflict must
        # never allow legacy workers to overwrite a partially migrated snapshot.
        try:
            recovery = _maintenance_migration_coordinator().recover()
            if recovery not in ("completed", "no_pending_migration"):
                raise ValueError("Maintenance migration recovery: " + recovery)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            debug_event("ERROR", "maintenance_migration_recovery_blocked", error=str(exc))
            return
        self.apply_status_server = start_apply_status_server()
        self.bg_thread = threading.Thread(
            target=run_background_bridge, args=(self,), daemon=True,
            name="FFZ Sync-BackgroundBridge"
        )
        self.bg_thread.start()

    def on_unload(self):
        """Stop polling and the loopback server before Orca removes the plugin."""
        global _active_core_service
        self._stopping = True
        self.stop_event.set()
        self.settings_changed_event.set()
        server = self.apply_status_server
        if server is not None:
            server.shutdown()
            server.server_close()
            server.worker_thread.join(timeout=3)
            self.apply_status_server = None
        if self.bg_thread is not None:
            self.bg_thread.join(timeout=30)
            self.bg_thread = None
        if _active_core_service is self:
            _active_core_service = None

    def _collect_preset_diagnostic(self):
        """Read-only inspection when the Config UI is opened; no Run action required."""
        def describe_filament_collection(collection):
            if collection is None:
                return {"available": False}
            import inspect
            methods = {}
            for name in dir(collection):
                if name.startswith("_"):
                    continue
                try:
                    value = getattr(collection, name)
                    if callable(value):
                        try:
                            signature = str(inspect.signature(value))
                        except (TypeError, ValueError):
                            signature = "unavailable"
                        methods[name] = signature
                except Exception:
                    continue
            return {"available": True, "type": type(collection).__name__, "methods": methods}
        result = {"time": time.strftime("%Y-%m-%d %H:%M:%S"),
                  "target_slot": 3, "target_preset": "Generic PLA-Wood"}
        try:
            host = getattr(orca, "host", None)
            result["host_available"] = host is not None
            preset_api = getattr(host, "preset", None) if host is not None else None
            result["host_preset_attributes"] = [
                name for name in dir(preset_api) if not name.startswith("_")
            ] if preset_api is not None else []
            bundle_fn = getattr(host, "preset_bundle", None) if host is not None else None
            result["preset_bundle_callable"] = callable(bundle_fn)
            bundle = bundle_fn() if callable(bundle_fn) else None
            if bundle is not None:
                result["bundle_preset_attributes"] = [
                    name for name in dir(bundle)
                    if "filament" in name.lower() or "preset" in name.lower()
                ]
                current_fn = getattr(bundle, "current_filament_preset_names", None)
                if callable(current_fn):
                    names = list(current_fn())
                    result["current_filament_presets"] = [str(n) for n in names]
                    result["slot_4_current"] = str(names[3]) if len(names) > 3 else None
                filaments = getattr(bundle, "filaments", None)
                find_fn = getattr(filaments, "find_preset", None)
                if callable(find_fn):
                    result["target_exists"] = find_fn("Generic PLA-Wood") is not None
                    # Non-mutating checks to establish actual source suffix behavior.
                    result["source_preference_probe"] = {
                        candidate: find_fn(candidate) is not None
                        for candidate in ("Generic ASA @User", "Generic ASA @System",
                                          "Generic ASA", "Generic TPU @User", "Generic TPU @System")
                    }
                result["filament_collection_api"] = describe_filament_collection(filaments)
            # Inspect method signatures and documentation without invoking any writer.
            import inspect
            def describe_api(obj, limit=70):
                if obj is None:
                    return {"available": False}
                out = {"available": True, "type": type(obj).__name__, "members": {}}
                names = [n for n in dir(obj) if not n.startswith("_")]
                for name in names[:limit]:
                    try:
                        member = getattr(obj, name)
                        if callable(member):
                            entry = {}
                            try:
                                entry["signature"] = str(inspect.signature(member))
                            except (TypeError, ValueError):
                                pass
                            doc = getattr(member, "__doc__", None)
                            if doc:
                                entry["doc"] = str(doc)[:900]
                            out["members"][name] = entry
                        else:
                            out["members"][name] = {"kind": type(member).__name__}
                    except Exception as exc:
                        out["members"][name] = {"inspect_error": str(exc)[:150]}
                return out
            result["write_api_inspection"] = {
                "preset": describe_api(preset_api),
                "filament": describe_api(getattr(preset_api, "filament", None)),
                "PresetEditor": describe_api(getattr(preset_api, "PresetEditor", None)),
                "PresetTransaction": describe_api(getattr(preset_api, "PresetTransaction", None)),
            }
            # Channel-colour capability probe: strictly read-only. Never call
            # begin_update, commit, setters, or any project/preset mutator here.
            colour_probe = {"target_key": "filament_colour", "writes_performed": False}
            if bundle is not None:
                for key in ("filament_colour", "filament_color"):
                    try:
                        value = bundle.full_config_value(key)
                        colour_probe[key] = {"available": value is not None,
                                             "value": str(value)[:500] if value is not None else None}
                    except Exception as exc:
                        colour_probe[key] = {"read_error": f"{type(exc).__name__}: {exc}"[:180]}
            for label, obj in (("host", host),
                               ("plater", None),
                               ("preset", preset_api),
                               ("filament_api", getattr(preset_api, "filament", None))):
                if label == "plater" and host is not None:
                    try:
                        plater_fn = getattr(host, "plater", None)
                        obj = plater_fn() if callable(plater_fn) else None
                    except Exception as exc:
                        colour_probe["plater_read_error"] = f"{type(exc).__name__}: {exc}"[:180]
                if obj is None:
                    continue
                colour_probe[label + "_relevant_members"] = [
                    name for name in dir(obj) if not name.startswith("_")
                    and any(term in name.lower() for term in
                            ("colour", "color", "project", "config", "filament", "preset"))
                ][:80]
            # Extended read-only inspection of project/plater API surfaces.
            # Inspect attributes and docstrings only; never invoke discovered methods.
            def inspect_surface(obj):
                if obj is None:
                    return {"available": False}
                info = {"available": True, "type": type(obj).__name__, "members": {}}
                terms = ("colour", "color", "project", "config", "filament",
                         "extruder", "slot", "setting", "preset", "plate")
                for name in dir(obj):
                    if name.startswith("_") or not any(t in name.lower() for t in terms):
                        continue
                    try:
                        # getattr_static avoids executing property getters during inspection.
                        raw = inspect.getattr_static(obj, name)
                        entry = {"kind": type(raw).__name__}
                        doc = getattr(raw, "__doc__", None)
                        if doc:
                            entry["doc"] = str(doc)[:1400]
                        try:
                            entry["signature"] = str(inspect.signature(raw))[:350]
                        except (TypeError, ValueError):
                            pass
                        info["members"][name] = entry
                    except Exception as exc:
                        info["members"][name] = {"inspect_error":
                            f"{type(exc).__name__}: {exc}"[:160]}
                return info
            plater = None
            if host is not None:
                try:
                    plater_getter = getattr(host, "plater", None)
                    plater = plater_getter() if callable(plater_getter) else None
                except Exception as exc:
                    colour_probe["plater_access_error"] = f"{type(exc).__name__}: {exc}"[:180]
            colour_probe["extended_read_only_api"] = {
                "host": inspect_surface(host),
                "plater": inspect_surface(plater),
                "preset_bundle": inspect_surface(bundle),
                "preset_module": inspect_surface(preset_api),
            }
            colour_probe["extended_read_only_api"]["writes_performed"] = False
            colour_probe["conclusion"] = (
                "Read-only discovery only; presence of a member does not prove safe write access"
            )
            result["channel_colour_api_diagnostic"] = colour_probe
            result["note"] = "Read-only method inspection; no presets changed"
        except Exception as exc:
            result["error"] = f"{type(exc).__name__}: {exc}"
        return result

    def get_name(self):
        return "FFZ Sync_Core_Service"

    def get_default_config(self):
        # Experimental minimal host registration; user settings live in settings.json.
        # Test whether Orca omits versioned config.json entries at shutdown.
        return {}

    def _ensure_settings_migrated(self):
        if self._migration_complete:
            return
        with self._migration_lock:
            if self._migration_complete:
                return
            self._migrate_legacy_config()

    def _migrate_legacy_config(self):
        """Import legacy settings once; do not write them back to Orca config."""
        try:
            if os.path.isfile(PERSISTENT_CONFIG_PATH):
                self._migration_complete = True
                return
            raw = self.get_config()
            current = json.loads(raw or "{}") if isinstance(raw, str) else (raw or {})
            if not isinstance(current, dict):
                current = {}
            legacy = {}
            if os.path.isfile(LEGACY_CONFIG_PATH):
                try:
                    with open(LEGACY_CONFIG_PATH, "r", encoding="utf-8") as fh:
                        legacy = json.load(fh)
                except (OSError, ValueError):
                    pass
            # Legacy migration must not depend on host registration defaults.
            defaults = {
                "interval": DEFAULT_INTERVAL,
                "dummy_e3_enabled": False,
                "auto_apply_enabled": False,
                "sync_on_printer_profile_change": True,
                "filament_mapping": dict(DEFAULT_FILAMENT_MAPPING),
                "spoolman_url": "",
                "low_stock_percent": 20,
                "color_indicator_size": 32,
                "stretch_channels": False,
                "show_api_diagnostic": False,
                "diagnostics_start_collapsed": False,
                "settings_schema_version": SETTINGS_SCHEMA_VERSION,
            }
            overrides = {k: v for k, v in current.items()
                         if k in defaults and v != defaults[k]}
            merged = {**(legacy if isinstance(legacy, dict) else {}), **overrides}
            allowed = set(defaults)
            normalized = normalize_config({k: v for k, v in merged.items() if k in allowed})
            write_persistent_config(normalized)
            self._migration_complete = True
        except Exception as exc:
            if "only available on a capability loaded" not in str(exc):
                debug_event("WARN", "settings_migration_failed", error=str(exc))

    def has_config_ui(self) -> bool:
        return True

    def get_config_ui(self) -> str:
        current_config = read_capability_config(self)
        current_status = "Loading..."
        error_msg = ""
        slots_html = ""
        last_update = time.strftime("%H:%M:%S")

        try:
            if os.path.exists(status_path):
                with open(status_path, "r", encoding="utf-8") as f:
                    status = json.load(f)
                current_status = status.get("status", "Unknown")
                last_update = status.get("last_update", last_update)
                e_msg = status.get("error", "None")
                if e_msg != "None":
                    error_msg = ('<div style="color:#ff6b00; background:#3d1a1a; padding:6px; '
                                 'border-radius:3px; font-size:11px; margin-bottom:10px;"><b>Notice:</b> '
                                 + str(e_msg) + '</div>')

                slots = status.get("mapped_slots", {})
                for slot_id in sorted(slots, key=lambda k: int(k[1:]) if re.fullmatch(r"E[0-9]+", k) else 999999):
                    slot = slots.get(slot_id, {
                        "klipper_material": "Empty", "klipper_subtype": "-",
                        "orca_preset_name": "-", "color": "#333333"
                    })
                    color = slot.get("color", "#333333")
                    slots_html += (
                        f'<div style="background:#2a2a2a; margin:8px 0; padding:10px; '
                        f'border-radius:4px; display:flex; align-items:center; justify-content:space-between; '
                        f'border-left:5px solid {color};"><div><span style="color:#fff; font-size:12px;">'
                        f'<b style="color:#ff6b00; font-size:14px; margin-right:8px;">{slot_id}:</b> '
                        f'Base material: <b style="color:#fff;">{slot.get("klipper_material", "Unknown")}</b> '
                        f'&nbsp;|&nbsp; Sub-type: <b style="color:#fff;">{slot.get("klipper_subtype", "-")}</b>'
                        f'</span><div style="color:#aaa; font-size:11px; margin-top:3px;">Paired to: '
                        f'<span style="color:#81c784;">{slot.get("orca_preset_name", "-")}</span></div></div>'
                        f'<div style="width:16px; height:15px; background:{color}; border-radius:50%; '
                        f'border:1px solid #fff;"></div></div>'
                    )
        except Exception:
            pass

        if not os.path.exists(ui_template_path):
            return "Fejl: ui.html mangler i plugin-mappen."

        with open(ui_template_path, "r", encoding="utf-8") as f:
            html = f.read()

        printer_ip = get_orca_printer_ip_from_system()
        import html as html_escape
        diagnostic = self._collect_preset_diagnostic()
        diagnostic_html = html_escape.escape(json.dumps(diagnostic, ensure_ascii=False, indent=2))
        try:
            with open(apply_result_path, "r", encoding="utf-8") as fh:
                apply_result = json.load(fh)
        except (OSError, ValueError):
            apply_result = {"status": "No apply request processed yet"}
        # The result file is authoritative; cached plugin config can be stale.
        if apply_result.get("status") == "No apply request processed yet":
            apply_result = current_config.get("last_apply_result") or apply_result
        apply_result_html = html_escape.escape(json.dumps(apply_result, ensure_ascii=False, indent=2))
        status_port = (self.apply_status_server.server_address[1]
                       if self.apply_status_server else 0)
        html = html.replace("__PLUGIN_VERSION__", PLUGIN_VERSION)
        html = html.replace("__BOOTSTRAP_CONFIG__", json.dumps(current_config, ensure_ascii=False).replace("</", "<\\/"))
        html = html.replace("__APPLY_STATUS_PORT__", str(status_port))
        html = html.replace("__SETTINGS_TOKEN__", self.apply_status_server.settings_token if self.apply_status_server else "")
        html = html.replace("__SPOOLMAN_URL__", html_escape.escape(current_config.get("spoolman_url", ""), quote=True))
        html = html.replace("__DECLARED_HTTP_HOSTS__", json.dumps(sorted(_declared_http_hosts)))
        html = html.replace("__APPLY_RESULT__", apply_result_html)
        html = html.replace("__PRESET_DIAGNOSTIC__", diagnostic_html)
        html = html.replace("__PRINTER_IP__", str(printer_ip or ""))
        html = html.replace("__STATUS_CLASS__", current_status)
        html = html.replace("__STATUS_TEXT__", current_status)
        html = html.replace("__LAST_UPDATE__", last_update)
        html = html.replace("__ERROR_BOX__", error_msg)
        html = html.replace("__SLOTS_HTML__", slots_html if slots_html else "Henter data...")
        html = html.replace("__INTERVAL_VAL__", str(current_config["interval"]))
        html = html.replace("__DUMMY_E3_CHECKED__", "checked" if current_config["dummy_e3_enabled"] else "")
        html = html.replace("__AUTO_APPLY_CHECKED__", "checked" if current_config["auto_apply_enabled"] else "")
        html = html.replace(
            "__FILAMENT_MAPPING__",
            json.dumps(current_config["filament_mapping"]).replace("</", "<\\/")
        )
        return html


class FFZSyncPage(orca.pages.PagesPluginCapabilityBase):
    """Main-window view only. Never starts a second background worker."""

    def get_name(self):
        return "FFZ Sync"

    def get_ui(self):
        service = _active_core_service
        if service is None:
            return ("<!doctype html><html><body style='font:14px sans-serif;padding:24px'>"
                    "<h2>FFZ Sync</h2><p>Core service is not ready. "
                    "Check the plugin diagnostics and restart OrcaSlicer.</p>"
                    "</body></html>")
        # Reuse the exact same UI renderer, settings and loopback bridge.
        return service.get_config_ui().replace(
            "</style>",
            """/* Full-width main tab: responsive channel cards. */
            body { padding: 22px clamp(14px, 3vw, 42px); }
            #slots-container {
                display: grid;
                grid-template-columns: repeat(auto-fill, minmax(min(100%, 340px), 1fr));
                gap: 12px;
                align-items: stretch;
                justify-content: start;
            }
            #slots-container .slot-card { margin: 0; min-height: 110px; }
            /* One or two channels must not become ultra-wide cards. */
            #slots-container:not(.stretch-channels) { grid-template-columns: repeat(auto-fill, minmax(min(100%, 340px), 440px)); }
            #slots-container.stretch-channels { grid-template-columns: repeat(auto-fit, minmax(min(100%, 340px), 1fr)); }
            #slots-container .slots-empty { grid-column: 1 / -1; }
            .meta-box { gap: 14px; flex-wrap: wrap; }
            @media (max-width: 650px) {
                body { padding: 12px; }
                #slots-container:not(.stretch-channels), #slots-container.stretch-channels { grid-template-columns: 1fr; }
            }
            </style>""", 1)


@orca.plugin
class FFZSyncPlugin(orca.base):
    def __init__(self):
        super().__init__()

    def register_capabilities(self):
        http_targets, socket_targets = declared_network_permissions()
        global _declared_http_hosts
        _declared_http_hosts = set(http_targets)
        orca.request_permissions(
            # Restrict file access to FFZ Sync's own directory, including future
            # rotated logs and settings files; do not request Full access.
            fs_readwrite=[os.path.join(USER_CONFIG_DIR, "*")],
            network_http=http_targets, network_socket=socket_targets, threading=True)
        orca.register_capability(FFZSyncCapability)
        orca.register_capability(FFZSyncPage)
