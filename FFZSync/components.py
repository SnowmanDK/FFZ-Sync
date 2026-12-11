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
