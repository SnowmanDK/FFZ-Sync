"""Pure legacy component import. Ownership must be explicitly confirmed."""
import copy
import math
import uuid


def import_legacy_components(registry, printer_id, nozzles, extruders, *, confirmed=False):
    """Import a confirmed printer snapshot without mutating either source.

    Legacy accounting metadata remains in the source registries until the
    journaled runtime cutover. No network address is used as identity.
    """
    if not confirmed:
        raise ValueError("Legacy ownership confirmation required")
    if str(uuid.UUID(printer_id)) != printer_id:
        raise ValueError("Canonical printer UUID required")
    result = copy.deepcopy(registry)
    if printer_id in result.get("legacy_imports", {}):
        raise ValueError("Legacy components already imported")
    positions = result["assignments"].setdefault(printer_id, {})
    events = []
    for kind, source, collection, id_field in (
            ("nozzle", nozzles, "nozzles", "nozzle_id"),
            ("extruder", extruders, "extruders", "id")):
        ids = set()
        for original in source.get(collection, []):
            cid = original["id"]
            hours = original["hours"]
            if not isinstance(cid, str) or not cid or cid in result["components"]:
                raise ValueError("Duplicate or invalid component ID")
            if type(hours) not in (int, float) or not math.isfinite(hours) or hours < 0:
                raise ValueError("Invalid component lifetime")
            item = copy.deepcopy(original)
            item.update(kind=kind, status="retired" if item.get("archived") else "in_stock")
            item.setdefault("tasks", {})
            result["components"][cid] = item
            ids.add(cid)
        mounted = set()
        for slot, cid in source.get("assignments", {}).items():
            if cid is None:
                continue
            position = kind + ":" + slot
            if (slot not in ("S1", "S2", "S3", "S4") or cid not in ids
                    or cid in mounted or position in positions
                    or result["components"][cid]["status"] != "in_stock"):
                raise ValueError("Invalid legacy mounting")
            positions[position] = cid
            mounted.add(cid)
            result["components"][cid]["status"] = "mounted"
        latest = {}
        for event in source.get("assignment_history", []):
            slot, cid, stamp = event["slot"], event[id_field], event["time"]
            if (slot not in ("S1", "S2", "S3", "S4")
                    or (cid is not None and cid not in ids)
                    or type(stamp) not in (int, float) or not math.isfinite(stamp)):
                raise ValueError("Invalid legacy mounting history")
            if slot in latest and stamp < latest[slot][0]:
                raise ValueError("Unordered legacy mounting history")
            latest[slot] = (stamp, cid)
            events.append(dict(printer_id=printer_id, position=kind + ":" + slot,
                               component_id=cid, time=stamp))
        for slot in set(latest) | set(source.get("assignments", {})):
            if latest.get(slot, (None, None))[1] != source.get("assignments", {}).get(slot):
                raise ValueError("Legacy mounting history does not match current assignment")
    result["assignment_history"].extend(events)
    result["assignment_history"].sort(key=lambda event: event["time"])
    # Preserve accounting state without interpreting legacy network keys.
    result.setdefault("legacy_accounting", {})[printer_id] = {
        "nozzles": {key: copy.deepcopy(value) for key, value in nozzles.items()
                    if key not in ("nozzles", "assignments", "assignment_history")},
        "extruders": {key: copy.deepcopy(value) for key, value in extruders.items()
                      if key not in ("extruders", "assignments", "assignment_history")}}
    result.setdefault("legacy_imports", {})[printer_id] = True
    return result


def prepare_component_import(coordinator, printer_id, legacy_key, nozzles, extruders,
                             *, confirmed=False):
    """Journal the global import and ownership marker as one transaction.

    Source snapshots are supplied by the caller under the coordinator locks.
    Legacy files remain intact until the runtime cutover is implemented.
    """
    normalized = normalize_nozzle_accounting(nozzles, legacy_key, printer_id)
    return coordinator.migrate(
        printer_id, legacy_key,
        {"components": lambda registry: import_legacy_components(
            registry, printer_id, normalized, extruders, confirmed=confirmed)},
        confirmed=confirmed)


def import_from_readers(coordinator, printer_id, legacy_key, *, confirmed=False):
    """Read live legacy snapshots under the same locks as journal preparation."""
    with coordinator._locked():
        if coordinator.journal.read() is not None:
            raise ValueError("Pending migration must be recovered first")
        if not confirmed:
            return "confirmation_required"
        registry = coordinator.readers["components"]()
        # The first confirmed import owns the single legacy nozzle inventory.
        nozzles = {} if registry.get("legacy_imports") else coordinator.readers["nozzles"]()
        extruders = coordinator.readers["extruders"]()
        # The nozzle inventory is global in the legacy format. Refuse mixed
        # historical ownership rather than attributing it to the current UUID.
        for event in nozzles.get("assignment_history", []):
            owner = event.get("printer_ip")
            if owner and owner != legacy_key:
                raise ValueError("Mixed legacy nozzle ownership requires review")
        return prepare_component_import(
            coordinator, printer_id, legacy_key, nozzles,
            extruders.get(legacy_key, {}), confirmed=True)


def legacy_extruder_view(registry, printer_id):
    """Project global components into the existing extruder manager schema.

    Return detached data; callers must not persist this as a second inventory.
    """
    accounting = registry.get("legacy_accounting", {}).get(printer_id)
    if accounting is None:
        return None
    data = copy.deepcopy(accounting["extruders"])
    positions = registry["assignments"].get(printer_id, {})
    assignments = {position.split(":", 1)[1]: cid
                   for position, cid in positions.items()
                   if position.startswith("extruder:")}
    history = [{"slot": event["position"].split(":", 1)[1],
                "id": event["component_id"], "time": event["time"]}
               for event in registry["assignment_history"]
               if event["printer_id"] == printer_id
               and event["position"].startswith("extruder:")]
    ids = set(assignments.values()) | {event["id"] for event in history}
    data.update(assignments=assignments, assignment_history=history,
                extruders=[copy.deepcopy(item) for cid, item in registry["components"].items()
                           if cid in ids and item["kind"] == "extruder"])
    return data


def legacy_nozzle_view(registry, printer_id):
    """Detached compatibility view; global inventory remains authoritative."""
    accounting = registry.get("legacy_accounting", {}).get(printer_id)
    if accounting is None:
        return None
    data = copy.deepcopy(accounting["nozzles"])
    positions = registry["assignments"].get(printer_id, {})
    data.update(
        assignments={position.split(":", 1)[1]: cid
                     for position, cid in positions.items()
                     if position.startswith("nozzle:")},
        assignment_history=[{"slot": event["position"].split(":", 1)[1],
                             "nozzle_id": event["component_id"], "time": event["time"],
                             "printer_id": printer_id}
                            for event in registry["assignment_history"]
                            if event["printer_id"] == printer_id
                            and event["position"].startswith("nozzle:")],
        nozzles=[copy.deepcopy(item) for item in registry["components"].values()
                 if item["kind"] == "nozzle"])
    return data


def normalize_nozzle_accounting(source, legacy_key, printer_id):
    """Translate only explicitly confirmed legacy ownership into UUID keys."""
    result = copy.deepcopy(source)
    checkpoints = result.get("history_checkpoints", {})
    if any(key not in (legacy_key, printer_id) for key in checkpoints):
        raise ValueError("Mixed nozzle checkpoint ownership requires review")
    if legacy_key != printer_id and legacy_key in checkpoints:
        if printer_id in checkpoints:
            raise ValueError("Conflicting nozzle checkpoints")
        checkpoints[printer_id] = checkpoints.pop(legacy_key)
    for job in result.get("usage_jobs", []):
        key = job.get("job_key", "")
        if key.startswith(legacy_key + ":"):
            job["job_key"] = printer_id + key[len(legacy_key):]
        elif not key.startswith(printer_id + ":"):
            raise ValueError("Mixed nozzle job ownership requires review")
    return result
