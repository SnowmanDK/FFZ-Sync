"""Regression tests for diag.19 nozzle-aware filament preset resolution."""
import ast
import math
import re
import unittest
from pathlib import Path
from types import SimpleNamespace

SOURCE = Path(__file__).resolve().parents[1] / "FFZSync" / "__init__.py"
NAMES = {
    "_match_key", "_preset_name_parts", "_coerce_nozzle_diameters",
    "_parse_decimal_input", "_registry_nozzle_diameters", "resolve_existing_preset",
    "vendor_material_preset", "map_material_to_orca_preset", "resolve_filament_fallback",
}
TREE = ast.parse(SOURCE.read_text(encoding="utf-8"))
FUNCTIONS = [node for node in TREE.body
             if isinstance(node, ast.FunctionDef) and node.name in NAMES]
EVENTS = []
BUNDLE = None
NS = {
    "math": math, "re": re, "DEFAULT_FILAMENT_MAPPING": {},
    "debug_event": lambda *args, **kwargs: EVENTS.append((args, kwargs)),
    "active_printer_connection": lambda: ("test-printer", "host"),
    "_vendor_preset_log_state": {},
    "orca": SimpleNamespace(host=SimpleNamespace(preset_bundle=lambda: BUNDLE)),
}
exec(compile(ast.Module(body=FUNCTIONS, type_ignores=[]), str(SOURCE), "exec"), NS)


def bundle(names, sources=None):
    sources = sources or {}
    def find_preset(name):
        if name not in names:
            return None
        source = sources.get(name)
        if source == "user":
            return SimpleNamespace(is_user=lambda: True, is_system=False)
        if source in ("system", "orca"):
            return SimpleNamespace(is_user=lambda: False, is_system=True)
        match = re.search(r"\s+@(User|System|Orca)$", name, re.I)
        suffix = match.group(1).casefold() if match else ""
        return SimpleNamespace(
            is_user=lambda: suffix == "user",
            is_system=suffix in ("system", "orca"),
        )
    return SimpleNamespace(filaments=SimpleNamespace(
        preset_names=lambda: list(names),
        find_preset=find_preset,
    ))


class NozzleAwareResolverTests(unittest.TestCase):
    def setUp(self):
        EVENTS.clear()
        NS["_vendor_preset_log_state"].clear()

    def resolve(self, names, desired="Generic PLA", diameter=0.4):
        return NS["resolve_existing_preset"](bundle(names), desired, diameter)

    def test_user_diameter_tiers_precede_system_tiers_for_exact_names(self):
        names = [
            "Generic PLA (0.4) @System",
            "Generic PLA @System",
            "Generic PLA @User",
            "Generic PLA (0.4) @User",
        ]
        self.assertEqual(self.resolve(names), "Generic PLA (0.4) @User")
        names.remove("Generic PLA (0.4) @User")
        self.assertEqual(self.resolve(names), "Generic PLA @User")
        names.remove("Generic PLA @User")
        self.assertEqual(self.resolve(names), "Generic PLA (0.4) @System")
        names.remove("Generic PLA (0.4) @System")
        self.assertEqual(self.resolve(names), "Generic PLA @System")

    def test_exact_precedes_normalized_within_priority_tier(self):
        names = ["Generic PLA Silk (0.4) @User", "Generic PLA-Silk (0.4) @User"]
        self.assertEqual(self.resolve(names, "Generic PLA-Silk"),
                         "Generic PLA-Silk (0.4) @User")

    def test_exact_system_outranks_normalized_user(self):
        names = ["Generic PLA Silk @User", "Generic PLA-Silk @System"]
        self.assertEqual(self.resolve(names, "Generic PLA-Silk"),
                         "Generic PLA-Silk @System")

    def test_wrong_explicit_diameter_is_never_selected(self):
        names = ["Generic PLA (0.25) @User", "Generic PLA (0.6) @System"]
        with self.assertRaises(RuntimeError):
            self.resolve(names, diameter=0.4)

    def test_nozzle_annotation_formats(self):
        names = [
            "Generic PLA (0.40 mm) @System",
            "Generic PLA (0.4) @User",
        ]
        self.assertEqual(self.resolve(names), "Generic PLA (0.4) @User")

    def test_exact_spelling_precedes_normalized_within_priority_tier(self):
        names = [
            "Generic PLA-Silk (0.4) @User",
            "Generic PLA Silk (0.4) @User",
        ]
        self.assertEqual(self.resolve(names, "Generic PLA-Silk"), "Generic PLA-Silk (0.4) @User")

    def test_user_without_diameter_outranks_system_matching_diameter(self):
        names = ["Generic PLA (0.4) @System", "Generic PLA @User"]
        self.assertEqual(self.resolve(names), "Generic PLA @User")

    def test_system_matching_diameter_outranks_system_without_diameter(self):
        names = ["Generic PLA @System", "Generic PLA (0.4) @Orca"]
        self.assertEqual(self.resolve(names), "Generic PLA (0.4) @Orca")

    def test_wrong_materials_do_not_cross_match(self):
        for material in ("PLA+", "PLA-HS", "PLA-Lite", "Asbestos"):
            with self.subTest(material=material):
                with self.assertRaises(RuntimeError):
                    self.resolve(["Generic PLA @System"], "Generic " + material)

    def test_ambiguity_fails_closed(self):
        names = ["Generic PLA (0.4) @User", "Generic PLA (0.40 mm) @User"]
        with self.assertRaises(RuntimeError):
            self.resolve(names)

    def test_decimal_comma_and_period_in_diameter(self):
        parts = NS["_preset_name_parts"]
        self.assertEqual(parts("Generic PLA (0,4 mm) @User")[1], 0.4)
        self.assertEqual(parts("Generic PLA (0.40) @User")[1], 0.4)

    def test_orca_diameter_values(self):
        coerce = NS["_coerce_nozzle_diameters"]
        self.assertEqual(coerce([0.4, "0,25", 0.6]), [0.4, 0.25, 0.6])
        self.assertEqual(coerce("0.4; 0.25; 0.6"), [0.4, 0.25, 0.6])

    def test_registry_diameters_overlay_the_matching_orca_channels(self):
        registry = {
            "nozzles": [
                {"id": "a", "diameter": 0.4},
                {"id": "b", "diameter": "0,6"},
                {"id": "c", "diameter": 0.25},
            ],
            "assignments": {"S1": "a", "S2": "b", "S3": "c"},
        }
        result = NS["_registry_nozzle_diameters"](registry, [0.4, 0.25, 0.4, 0.8])
        self.assertEqual(result, [0.4, 0.6, 0.25, 0.8])

    def test_registry_does_not_invent_a_diameter_for_an_unassigned_slot(self):
        registry = {"nozzles": [], "assignments": {}}
        self.assertEqual(
            NS["_registry_nozzle_diameters"](registry, [0.4, 0.25, 0.6, 0.8]),
            [0.4, 0.25, 0.6, 0.8],
        )

    def test_registry_rejects_missing_assigned_nozzle(self):
        registry = {"nozzles": [], "assignments": {"S2": "missing"}}
        with self.assertRaisesRegex(RuntimeError, "S2"):
            NS["_registry_nozzle_diameters"](registry, [0.4, 0.25, 0.6, 0.8])

    def test_registry_requires_four_physical_channels(self):
        with self.assertRaisesRegex(RuntimeError, "four physical channels"):
            NS["_registry_nozzle_diameters"](
                {"nozzles": [], "assignments": {}}, [0.4, 0.25, 0.6]
            )

    def test_branded_profile_precedes_generic_and_custom_alias(self):
        global BUNDLE
        names = [
            "Flashforge PLA-HS (0.6) @User",
            "Generic PLA-HS (0.6) @System",
        ]
        BUNDLE = bundle(names)
        EVENTS.clear()
        result = NS["map_material_to_orca_preset"](
            "Flashforge", "PLA-HS", "PLA-HS",
            {"PLA-HS": "Generic PLA-HS (0.6) @System"}, 0.6
        )
        self.assertEqual(result, "Flashforge PLA-HS (0.6) @User")
        self.assertEqual(EVENTS, [])

    def test_generic_fallback_is_logged_when_branded_nozzle_match_is_absent(self):
        global BUNDLE
        names = [
            "Flashforge PLA-HS (0.25) @System",
            "Generic PLA-HS (0.6) @System",
        ]
        BUNDLE = bundle(names)
        EVENTS.clear()
        result = NS["map_material_to_orca_preset"](
            "Flashforge", "PLA-HS", "PLA-HS", {}, 0.6
        )
        self.assertEqual(result, "Generic PLA-HS (0.6) @System")
        self.assertEqual(EVENTS[0][0][1], "filament_preset_fallback")
        self.assertEqual(EVENTS[0][1]["fallback_level"], 6)
        self.assertFalse(EVENTS[0][1]["exact_match"])

    def test_ambiguous_branded_match_blocks_generic_fallback(self):
        global BUNDLE
        names = [
            "Flashforge PLA-HS (0.6) @User",
            "Flashforge PLA-HS (0.60 mm) @User",
            "Generic PLA-HS (0.6) @System",
        ]
        BUNDLE = bundle(names)
        EVENTS.clear()
        result = NS["map_material_to_orca_preset"](
            "Flashforge", "PLA-HS", "PLA-HS", {}, 0.6
        )
        self.assertIsNone(result)
        self.assertEqual(EVENTS[0][0][1], "filament_preset_fallback_unavailable")
        self.assertEqual(EVENTS[0][1]["action"], "keep_current_selection")

    def test_repeated_vendor_unavailable_warning_is_logged_once(self):
        global BUNDLE
        BUNDLE = bundle(["Flashforge PLA-HS (0.25) @System"])
        for _ in range(6):
            result = NS["map_material_to_orca_preset"](
                "Flashforge", "PLA-HS", "PLA-HS", {}, 0.6
            )
            self.assertIsNone(result)
        vendor_warnings = [
            event for event in EVENTS
            if event[0][1] == "filament_preset_fallback_unavailable"
        ]
        self.assertEqual(len(vendor_warnings), 1)

    def test_vendor_warning_state_clears_after_successful_resolution(self):
        global BUNDLE
        BUNDLE = bundle(["Flashforge PLA-HS (0.25) @System"])
        NS["map_material_to_orca_preset"]("Flashforge", "PLA-HS", "PLA-HS", {}, 0.6)
        self.assertEqual(len(EVENTS), 1)
        BUNDLE = bundle(["Flashforge PLA-HS (0.6) @User"])
        result = NS["map_material_to_orca_preset"](
            "Flashforge", "PLA-HS", "PLA-HS", {}, 0.6
        )
        self.assertEqual(result, "Flashforge PLA-HS (0.6) @User")
        self.assertEqual(len(EVENTS), 1)
        self.assertEqual(NS["_vendor_preset_log_state"], {})

    def test_diag20_recognizes_user_presets_without_source_suffix(self):
        names = [
            "Flashforge PLA-HS (0.40)",
            "Flashforge PLA-HS (0.25)",
            "Generic PLA @System",
        ]
        b = bundle(names, {
            "Flashforge PLA-HS (0.40)": "user",
            "Flashforge PLA-HS (0.25)": "user",
        })
        self.assertEqual(
            NS["resolve_filament_fallback"](b, "Flashforge", "PLA-HS", 0.4),
            ("Flashforge PLA-HS (0.40)", 1, "exact_user_nozzle_match"),
        )
        self.assertEqual(
            NS["resolve_filament_fallback"](b, "Flashforge", "PLA-HS", 0.25),
            ("Flashforge PLA-HS (0.25)", 1, "exact_user_nozzle_match"),
        )

    def test_diag20_suffixless_generic_system_uses_preset_metadata(self):
        names = ["Generic PLA-HS"]
        b = bundle(names, {"Generic PLA-HS": "system"})
        self.assertEqual(
            NS["resolve_filament_fallback"](b, "Flashforge", "PLA-HS", 0.6),
            ("Generic PLA-HS", 6, "system_generic_material_fallback"),
        )

    def test_diag20_preserves_exact_system_before_normalized_user(self):
        names = [
            "Flashforge PLA Silk @User",
            "Flashforge PLA-Silk @System",
            "Generic PLA-Silk @System",
        ]
        b = bundle(names)
        self.assertEqual(
            NS["resolve_filament_fallback"](b, "Flashforge", "PLA-Silk", 0.4),
            ("Flashforge PLA-Silk @System", 4, "system_preset_without_nozzle_annotation")
        )

    def test_diag20_exact_user_then_exact_system_then_normalized_user(self):
        names = [
            "Flashforge PLA-Silk (0.4) @System",
            "Flashforge PLA Silk (0.4) @User",
            "Flashforge PLA-Silk (0.4) @User",
        ]
        b = bundle(names)
        self.assertEqual(
            NS["resolve_filament_fallback"](b, "Flashforge", "PLA-Silk", 0.4),
            ("Flashforge PLA-Silk (0.4) @User", 1, "exact_user_nozzle_match")
        )
        names.remove("Flashforge PLA-Silk (0.4) @User")
        b = bundle(names)
        self.assertEqual(
            NS["resolve_filament_fallback"](b, "Flashforge", "PLA-Silk", 0.4),
            ("Flashforge PLA-Silk (0.4) @System", 2, "exact_system_nozzle_match")
        )

    def test_diag20_exact_user_then_unannotated_then_nearest_user(self):
        global BUNDLE
        names = [
            "Flashforge PLA-HS (0.25) @User",
            "Flashforge PLA-HS (0.40) @User",
            "Flashforge PLA-HS @User",
            "Flashforge PLA-HS (0.60) @User",
            "Generic PLA-HS @System",
        ]
        BUNDLE = bundle(names)
        resolve = NS["resolve_filament_fallback"]
        self.assertEqual(resolve(BUNDLE, "Flashforge", "PLA-HS", 0.6),
                         ("Flashforge PLA-HS (0.60) @User", 1, "exact_user_nozzle_match"))
        names.remove("Flashforge PLA-HS (0.60) @User")
        BUNDLE = bundle(names)
        self.assertEqual(resolve(BUNDLE, "Flashforge", "PLA-HS", 0.6),
                         ("Flashforge PLA-HS @User", 3, "user_preset_without_nozzle_annotation"))
        names.remove("Flashforge PLA-HS @User")
        BUNDLE = bundle(names)
        self.assertEqual(resolve(BUNDLE, "Flashforge", "PLA-HS", 0.6),
                         ("Flashforge PLA-HS (0.40) @User", 5, "nearest_user_nozzle_diameter"))

    def test_diag20_nylon_prefers_generic_nylon_then_pa(self):
        global BUNDLE
        resolve = NS["resolve_filament_fallback"]

        # A Nylon system preset must win over the PA alias.
        BUNDLE = bundle(
            ["Generic PA @System", "Generic Nylon @System"],
            {"Generic PA @System": "system", "Generic Nylon @System": "system"},
        )
        self.assertEqual(
            resolve(BUNDLE, "CCTREE", "Nylon", 0.25),
            ("Generic Nylon @System", 6, "system_generic_material_fallback"),
        )

        # If Generic Nylon is absent, PA is the compatibility fallback.
        BUNDLE = bundle(
            ["Generic PA @System"],
            {"Generic PA @System": "system"},
        )
        self.assertEqual(
            resolve(BUNDLE, "CCTREE", "Nylon", 0.25),
            ("Generic PA @System", 7, "system_generic_material_fallback"),
        )

        # PA input does not reverse the requested Nylon-first lookup.
        BUNDLE = bundle(
            ["Generic PA @System"],
            {"Generic PA @System": "system"},
        )
        self.assertEqual(
            resolve(BUNDLE, "CCTREE", "PA", 0.25),
            ("Generic PA @System", 6, "system_generic_material_fallback"),
        )

    def test_diag20_generic_system_hs_precedes_system_pla(self):
        global BUNDLE
        BUNDLE = bundle(["Generic PLA @System", "Generic PLA-HS @System"])
        self.assertEqual(
            NS["resolve_filament_fallback"](BUNDLE, "Flashforge", "PLA-HS", 0.6),
            ("Generic PLA-HS @System", 6, "system_generic_material_fallback")
        )
        BUNDLE = bundle(["Generic PLA @System"])
        self.assertEqual(
            NS["resolve_filament_fallback"](BUNDLE, "Flashforge", "PLA-HS", 0.6),
            ("Generic PLA @System", 7, "system_generic_material_fallback")
        )

    def test_diag20_fallback_warning_is_deduplicated(self):
        global BUNDLE
        BUNDLE = bundle(["Flashforge PLA-HS (0.40) @User"])
        for _ in range(5):
            self.assertEqual(
                NS["map_material_to_orca_preset"]("Flashforge", "PLA-HS", "PLA-HS", {}, 0.6),
                "Flashforge PLA-HS (0.40) @User"
            )
        warnings = [event for event in EVENTS if event[0][1] == "filament_preset_fallback"]
        self.assertEqual(len(warnings), 1)
        self.assertEqual(warnings[0][1]["fallback_level"], 5)
        self.assertFalse(warnings[0][1]["exact_match"])

    def test_diag20_no_candidate_keeps_current_selection(self):
        global BUNDLE
        BUNDLE = bundle(["Flashforge PLA-HS (0.25) @System", "Generic PLA-HS (0.25) @System"])
        self.assertIsNone(
            NS["map_material_to_orca_preset"]("Flashforge", "PLA-HS", "PLA-HS", {}, 0.6)
        )
        self.assertEqual(EVENTS[-1][0][1], "filament_preset_fallback_unavailable")


if __name__ == "__main__":
    unittest.main()
