"""Hardware evidence for physical printer identity; never use IP as identity."""
import re
import json
import os
import threading
import uuid


def hardware_evidence(system_info):
    evidence = set()
    for name, interface in system_info.get("network", {}).items():
        if not name.startswith(("eth", "en", "wlan", "wl")):
            continue
        mac = str(interface.get("mac_address", "")).lower().replace("-", ":")
        if re.fullmatch(r"[0-9a-f]{2}(:[0-9a-f]{2}){5}", mac):
            first = int(mac[:2], 16)
            if not first & 3 and mac != "00:00:00:00:00:00":
                evidence.add("mac:" + mac)
    for section, prefix in (("sd_info", "storage"), ("cpu_info", "cpu")):
        serial = str(system_info.get(section, {}).get("serial_number") or "").strip().lower()
        if serial and serial not in ("unknown", "none", "n/a") and set(serial) != {"0"}:
            evidence.add(prefix + ":" + serial)
    return sorted(evidence)


def match_printer(registry, evidence):
    """Return a decision without mutating persistent data."""
    evidence = set(evidence)
    if not evidence:
        return {"status": "manual_required"}
    matches = {key for key, record in registry.items()
               if evidence.intersection(record.get("hardware_evidence", []))}
    if len(matches) > 1:
        return {"status": "conflict", "candidates": sorted(matches)}
    if matches:
        key = next(iter(matches))
        known = set(registry[key].get("hardware_evidence", []))
        # A changed primary MAC with only secondary evidence requires confirmation.
        macs = {value for value in evidence if value.startswith("mac:")}
        old_macs = {value for value in known if value.startswith("mac:")}
        if macs and old_macs and not macs.intersection(old_macs):
            return {"status": "confirmation_required", "printer_id": key}
        return {"status": "matched", "printer_id": key}
    return {"status": "unregistered"}


def new_printer_record(evidence):
    if not evidence:
        raise ValueError("Hardware evidence required for automatic registration")
    return {"id": str(uuid.uuid4()), "hardware_evidence": sorted(set(evidence))}


def read_hardware_identity(printer, moonraker_request):
    """Read hardware evidence using the caller's existing Moonraker transport.

    Transport failures propagate; an unavailable printer is not a new printer.
    """
    response = moonraker_request(printer, "/machine/system_info")
    if not isinstance(response, dict):
        raise ValueError("Invalid Moonraker system information")
    result = response.get("result", response)
    info = result.get("system_info")
    if not isinstance(info, dict):
        raise ValueError("Missing Moonraker system information")
    return hardware_evidence(info)


class PrinterRegistry:
    """Persist UUIDs independently of network addresses and Orca profiles."""
    def __init__(self, directory):
        self.path = os.path.join(directory, "printer_registry.json")
        self.lock = threading.RLock()

    def read(self):
        try:
            with open(self.path, encoding="utf-8") as file:
                data = json.load(file)
        except FileNotFoundError:
            return {}
        if data.get("schema_version") != 1 or not isinstance(data.get("printers"), dict):
            raise ValueError("Invalid printer registry")
        return data["printers"]

    def _write(self, records):
        directory = os.path.dirname(self.path)
        os.makedirs(directory, exist_ok=True)
        temporary = self.path + ".tmp"
        try:
            with open(temporary, "w", encoding="utf-8") as file:
                json.dump({"schema_version": 1, "printers": records}, file, indent=2)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, self.path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def resolve(self, evidence, register=False):
        with self.lock:
            records = self.read()
            decision = match_printer(records, evidence)
            if register and decision["status"] == "unregistered":
                record = new_printer_record(evidence)
                records[record["id"]] = record
                self._write(records)
                return {"status": "registered", "printer_id": record["id"]}
            return decision


    def confirm_identity(self, printer_id, evidence):
        """Explicitly associate new hardware evidence with an existing UUID.

        The caller must obtain user approval before invoking this operation.
        Never transfer evidence already owned by another registered printer.
        """
        evidence = set(evidence)
        if not evidence:
            raise ValueError("Hardware evidence required")
        with self.lock:
            records = self.read()
            if printer_id not in records:
                raise ValueError("Unknown printer UUID")
            for key, record in records.items():
                if key != printer_id and evidence.intersection(record.get("hardware_evidence", [])):
                    raise ValueError("Hardware identity conflict")
            record = records[printer_id]
            record["hardware_evidence"] = sorted(evidence.union(record.get("hardware_evidence", [])))
            self._write(records)
            return {"status": "matched", "printer_id": printer_id}


def resolve_connected_printer(registry, address, moonraker_request, register=False):
    """Resolve fresh hardware evidence, never a cached address association.

    Only a successful hardware match or explicit registration yields a UUID.
    Callers must suspend maintenance writes for all other decisions.
    """
    evidence = read_hardware_identity(address, moonraker_request)
    decision = registry.resolve(evidence, register=register)
    return decision


def plan_legacy_migration(records, printer_id, legacy_key, confirmed=False):
    """Validate a proposed legacy migration without changing either registry.

    legacy_key is an opaque historical data key, never hardware evidence.
    A caller must explicitly confirm ownership before copying any data.
    """
    if printer_id not in records:
        raise ValueError("Unknown printer UUID")
    if not isinstance(legacy_key, str) or not legacy_key.strip():
        raise ValueError("Missing legacy data key")
    for key, record in records.items():
        if legacy_key in record.get("migrated_legacy_keys", []):
            return {"status": "already_migrated" if key == printer_id else "conflict"}
    if not confirmed:
        return {"status": "confirmation_required"}
    return {"status": "ready", "printer_id": printer_id, "legacy_key": legacy_key}


def migrate_keyed_records(data, legacy_key, printer_id, sections):
    """Prepare a copy of keyed legacy records; never overwrite UUID data.

    This pure transformation is deliberately separate from approval and disk
    writes. The caller must validate ownership and commit all affected data
    together before recording migration completion.
    """
    import copy
    if legacy_key == printer_id:
        raise ValueError("Legacy and destination keys must differ")
    result = copy.deepcopy(data)
    for section in sections:
        records = result.get(section, {})
        if not isinstance(records, dict):
            raise ValueError("Invalid migration section: " + section)
        if legacy_key in records and printer_id in records:
            raise ValueError("Destination already contains data: " + section)
        if legacy_key in records:
            records[printer_id] = records.pop(legacy_key)
    return result


def prepare_migration_journal(records, printer_id, legacy_key, changes, confirmed=False):
    """Build a recoverable transaction description before any file is changed.

    Each change contains a logical registry name and its complete before/after
    snapshots. The executor must persist the journal before applying changes.
    """
    import copy
    decision = plan_legacy_migration(records, printer_id, legacy_key, confirmed)
    if decision["status"] != "ready":
        return decision
    if not changes or any(not isinstance(change, dict) or
                          set(change) != {"before", "after"} for change in changes.values()):
        raise ValueError("Invalid migration snapshots")
    updated = copy.deepcopy(records)
    updated[printer_id].setdefault("migrated_legacy_keys", []).append(legacy_key)
    if "printer_registry" in changes:
        raise ValueError("Printer registry completion is managed separately")
    return {"status": "prepared", "printer_id": printer_id, "legacy_key": legacy_key,
            "changes": copy.deepcopy(changes),
            "printer_registry": {"before": copy.deepcopy(records), "after": updated}}


def migration_recovery_action(current, snapshots):
    """Classify a registry after interruption without overwriting newer data."""
    if current == snapshots["after"]:
        return "already_applied"
    if current == snapshots["before"]:
        return "apply"
    return "conflict"


class MigrationJournal:
    """Persist a single pending transaction using fixed Orca-compatible paths.

    The caller must hold exclusive access to all participating registries
    throughout preparation and recovery, including after a restart.
    """
    def __init__(self, directory):
        self.path = os.path.join(directory, "printer_migration.json")

    def read(self):
        try:
            with open(self.path, encoding="utf-8") as file:
                journal = json.load(file)
        except FileNotFoundError:
            return None
        if not isinstance(journal, dict) or journal.get("status") != "prepared":
            raise ValueError("Invalid migration journal")
        return journal

    def prepare(self, journal):
        if self.read() is not None:
            raise ValueError("Pending migration must be recovered first")
        if journal.get("status") != "prepared":
            raise ValueError("Migration is not prepared")
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        temporary = self.path + ".tmp"
        with open(temporary, "w", encoding="utf-8") as file:
            json.dump(journal, file, indent=2)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, self.path)

    def recover(self, readers, writers):
        """Resume idempotently; refuse conflicts before performing any writes."""
        journal = self.read()
        if journal is None:
            return "no_pending_migration"
        changes = dict(journal["changes"])
        changes["printer_registry"] = journal["printer_registry"]
        actions = {name: migration_recovery_action(readers[name](), snapshots)
                   for name, snapshots in changes.items()}
        if "conflict" in actions.values():
            return "conflict"
        for name, snapshots in changes.items():
            if actions[name] == "apply":
                writers[name](snapshots["after"])
            if readers[name]() != snapshots["after"]:
                raise ValueError("Migration write verification failed: " + name)
        os.unlink(self.path)
        return "completed"


class MigrationCoordinator:
    """Coordinate migration with the existing registry locks.

    All participating maintenance paths must use these same locks. Startup
    must recover a pending journal before enabling maintenance workers.
    """
    def __init__(self, journal, locks, readers, writers):
        self.journal = journal
        self.locks = tuple(locks)
        self.readers = readers
        self.writers = writers

    def _locked(self):
        from contextlib import ExitStack
        stack = ExitStack()
        try:
            for lock in self.locks:
                stack.enter_context(lock)
        except BaseException:
            stack.close()
            raise
        return stack

    def recover(self):
        with self._locked():
            return self.journal.recover(self.readers, self.writers)

    def migrate(self, printer_id, legacy_key, transform, confirmed=False):
        with self._locked():
            if self.journal.read() is not None:
                raise ValueError("Pending migration must be recovered first")
            records = self.readers["printer_registry"]()
            decision = plan_legacy_migration(records, printer_id, legacy_key, confirmed)
            if decision["status"] != "ready":
                return decision["status"]
            import copy
            changes = {}
            for name, convert in transform.items():
                if name == "printer_registry":
                    raise ValueError("Printer registry is managed separately")
                before = copy.deepcopy(self.readers[name]())
                after = convert(copy.deepcopy(before))
                changes[name] = {"before": before, "after": after}
            prepared = prepare_migration_journal(records, printer_id, legacy_key, changes, confirmed)
            self.journal.prepare(prepared)
            return self.journal.recover(self.readers, self.writers)


def migrate_nozzle_history(data, legacy_key, printer_id):
    """Convert explicitly attributed job references without changing component totals.

    Global legacy assignments are deliberately excluded: their ownership
    must be confirmed separately before migration can be activated.
    """
    result = migrate_keyed_records(data, legacy_key, printer_id, ("history_checkpoints",))
    jobs = result.get("usage_jobs", [])
    if not isinstance(jobs, list):
        raise ValueError("Invalid nozzle usage history")
    prefix = legacy_key + ":"
    destination = printer_id + ":"
    existing = {job["job_key"] for job in jobs}
    if len(existing) != len(jobs):
        raise ValueError("Duplicate nozzle job references")
    for job in jobs:
        key = job["job_key"]
        if key.startswith(prefix):
            target = destination + key[len(prefix):]
            if target in existing:
                raise ValueError("Destination nozzle job already exists")
            job["job_key"] = target
            existing.add(target)
    return result


def maintenance_identity(registry, address, moonraker_request, component_registry, journal):
    """Fail closed until hardware identity and global migration are verified.

    Never use a network address or a cached profile as a registry key.
    """
    if journal.read() is not None:
        return {"status": "migration_pending"}
    decision = resolve_connected_printer(registry, address, moonraker_request)
    if decision["status"] != "matched":
        return decision
    pid = decision["printer_id"]
    if str(uuid.UUID(pid)) != pid:
        raise ValueError("Invalid registered printer UUID")
    if not component_registry.read().get("legacy_imports", {}).get(pid):
        return {"status": "migration_required", "printer_id": pid}
    return {"status": "ready", "printer_id": pid}
