#!/usr/bin/env python3
"""check_cura_settings.py — the slicer settings engine, offline: a Cura project's settings schema read from its own definitions, values
resolved the way Cura resolves them (the extruder's stack, then the printer's; a setting that is not per extruder from the printer's stack
or its resolve), the safe formula evaluator, where each setting is changed, validation, Find a setting, the speed caps of a max flow, the
fold of one job's profile (cura_profile.fold_job) with its start G-code expanded, and Cura's generic materials as the builder offers them.
Uses the small project cura_fixture.py writes; nothing leaves this process.
  python3 v10/study/check_cura_settings.py      unittest output, exit 0 when all pass"""
import configparser
import io
import sys
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cura_fixture as F  # noqa: E402
import cura_materials as M  # noqa: E402
import cura_profile as C  # noqa: E402
import cura_settings as S  # noqa: E402

FORCED = dict(roofing_layer_count=0, roofing_monotonic=False, center_object=True, machine_extruder_count=1, brim_outside_only=True,
              machine_heated_bed=True, support_interface_skip_height=0, support_interface_enable=False)
JOB = dict(layer_height=0.2, line_width=0.42, wall_line_count=3, top_layers=4, bottom_layers=4, infill_sparse_density=20, infill_pattern="gyroid")


def project(*variants):
    data = F.project(variants)
    z = zipfile.ZipFile(io.BytesIO(data))
    schema = S.Schema.from_zip(z)
    cont = C.containers(z)
    return data, z, schema, cont


def facts(cont):
    return dict(definition=cont["machine"], variant=cont["variant"], diameter=cont["diameter"], exclude=cont["exclude"], extruders=cont["extruders"])


def own_spec(z, schema, cont, **over):
    own = M.project(z, facts(cont), schema)
    spec = dict(material=dict(type="PLA", values=own["values"], changes={}), printer={}, job={}, diameter=cont["diameter"])
    spec.update(over)
    return spec


def folded(blob):
    """the folded archive and the values of its two quality_changes files (which must be the same: the slicer API reads one namespace)"""
    fz = zipfile.ZipFile(io.BytesIO(blob))
    out = []
    for name in C.FOLDED[:2]:
        c = configparser.RawConfigParser(strict=False)
        c.optionxform = str
        c.read_string(fz.read(name).decode())
        out.append(dict(c.items("values")))
    return fz, out[0], out[1]


def mini_schema(settings, extruder=None):
    return S.Schema.from_defs({"metadata": {"type": "machine"}, "settings": {"c": {"type": "category", "label": "C", "children": settings}}},
                              extruder and {"metadata": {"type": "extruder", "position": "0"}, "settings": {"c": {"type": "category", "children": extruder}}})


class Schema(unittest.TestCase):
    def test_text_properties_are_typed(self):
        """a flattened definition writes every property as text: defaults, booleans, options and formulas are read back typed"""
        _, _, schema, _ = project()
        self.assertEqual(schema.get("layer_height")["default"], 0.1)
        self.assertIs(schema.get("material_print_temp_prepend")["default"], True)
        self.assertEqual(schema.get("wall_line_count")["default"], 2)
        self.assertEqual(schema.get("adhesion_type")["options"], [("skirt", "Skirt"), ("brim", "Brim"), ("raft", "Raft"), ("none", "None")])
        self.assertIsInstance(schema.get("line_width")["value"], S.Formula)
        self.assertEqual(schema.get("material_bed_temperature")["resolve"], "max(extruderValues('material_bed_temperature'))")
        self.assertFalse(schema.per_extruder("layer_height"))
        self.assertTrue(schema.per_extruder("line_width"))

    def test_categories_tree_and_order(self):
        """Cura's tree (parents and children) and the order the slicer API resolves in: the printer's, then the extruder's own settings"""
        _, _, schema, _ = project()
        self.assertEqual(schema.category("layer_height"), "resolution")
        self.assertEqual(schema.category_labels["resolution"], "Quality")
        self.assertEqual(schema.get("wall_line_width_0")["parent"], "wall_line_width")
        self.assertEqual(schema.ancestors("top_layers"), ["top_thickness", "top_bottom_thickness"])
        self.assertIn("wall_line_width_0", schema.descendants("line_width"))
        self.assertLess(schema.index["machine_width"], schema.index["layer_height"])
        self.assertGreater(schema.index["extruder_nr"], schema.index["machine_head_with_fans_polygon"])
        self.assertEqual(schema.ext["material_diameter"]["default"], 1.75)          # (the extruder's definition: 1.75, the printer's 2.85)

    def test_plain_definitions_read_too(self):
        """Cura's own definition files write formulas without '=' and options as objects"""
        s = mini_schema({"a": {"type": "float", "default_value": 2, "value": "b * 2"}, "b": {"type": "float", "default_value": 3},
                         "e": {"type": "enum", "default_value": "x", "options": {"x": "X", "y": "Y"}}})
        r = S.Resolver(s)
        self.assertEqual(r.value("a"), 6)
        self.assertEqual(s.get("e")["options"], [("x", "X"), ("y", "Y")])


class Resolver(unittest.TestCase):
    def test_cura_order(self):
        """user, custom profile, intent, quality, material, nozzle variant, machine settings, definition: the highest that sets it wins"""
        _, _, schema, cont = project()
        r = S.resolve(schema, cont)
        self.assertEqual((r.value("speed_travel"), r.source("speed_travel")), (180, ("extruder", "user")))
        self.assertEqual((r.value("retraction_amount"), r.source("retraction_amount")), (1.2, ("extruder", "quality")))
        self.assertEqual((r.value("default_material_print_temperature"), r.source("default_material_print_temperature")), (200, ("extruder", "material")))
        self.assertEqual((r.value("retraction_prime_speed"), r.source("retraction_prime_speed")), (35, ("extruder", "variant")))
        self.assertEqual(r.value("material_diameter"), 1.75)
        self.assertEqual(r.value("top_bottom_thickness"), 0.8)          # (a formula in a container: '=layer_height * 4')

    def test_extruder_before_global_and_global_only_from_the_printer(self):
        """a setting per extruder: the extruder's containers before the printer's; a global one: the printer's stack only, its resolve reading
        the extruder when the printer's user and custom-profile containers do not set it"""
        _, _, schema, _ = project()
        ext = [("quality_changes", {"speed_print": "90"}), ("quality", {"layer_height": "0.06", "adhesion_type": "brim"})]
        glob = [("quality_changes", {"speed_print": "70"}), ("quality", {"layer_height": "0.3"})]
        r = S.Resolver(schema, ext, glob)
        self.assertEqual(r.value("speed_print"), 90)
        self.assertEqual(r.value("layer_height"), 0.3)
        self.assertEqual(r.value("adhesion_type"), "brim")
        r = S.Resolver(schema, ext, [("quality_changes", {"adhesion_type": "skirt"})] + glob)
        self.assertEqual(r.value("adhesion_type"), "skirt")

    def test_formulas_resolve_and_helpers(self):
        """Cura's '=...' formulas with its helpers: resolveOrValue reads the printer's stack, extruderValues the extruder's, min with a key"""
        _, _, schema, cont = project()
        r = S.resolve(schema, cont)
        self.assertEqual(r.value("infill_sparse_thickness"), 0.2)
        self.assertEqual(r.value("material_bed_temperature_layer_0"), 60)
        self.assertAlmostEqual(r.prop("layer_height", "maximum_value_warning"), 0.32)
        self.assertEqual(r.value("adhesion_type"), "skirt")
        self.assertEqual(S.evaluate("max(map(abs, [-3, 2]))", lambda n: 0), 3)
        self.assertIs(S.evaluate("all(p != 'surface' for p in values)", lambda n: ["normal"]), True)
        self.assertEqual(S.evaluate("min(['skirt', 'raft'], key=('raft', 'brim', 'skirt', 'none').index)", lambda n: 0), "raft")
        self.assertEqual(S.evaluate("math.ceil(x / 3)", lambda n: 7.0), 3)
        self.assertEqual(S.evaluate("1 / 0", lambda n: 0, zero_on_error=True), 0)          # (Cura's SettingFunction gives 0 on an error)

    def test_cycle_refused(self):
        s = mini_schema({"a": {"type": "float", "default_value": "1", "value": "=b + 1"}, "b": {"type": "float", "default_value": "1", "value": "=a + 1"}})
        with self.assertRaises(S.Unresolvable):
            S.Resolver(s).value("a")

    def test_hostile_formulas_refused_fast(self):
        """a .3mf is untrusted: no attribute but math's and a few string methods, no '_' names, bounded powers, shifts and repetitions, and
        a step budget, so nothing reaches Python's internals or hangs the server"""
        t = time.time()
        for expr in ("().__class__", "__import__('os')", "[].__class__.__base__", "(1).real", "open('x')", "lambda: 1", "9**9**9",
                     "'a' * 10**9", "1 << 10**6", "sum(1 for x in [1]*9999 for y in [1]*9999)", "math.factorial(10**6)", "f'{1}'",
                     "getattr(1, 'real')", "x.y", "().__class__.__mro__[1].__subclasses__()"):
            with self.subTest(expr=expr):
                with self.assertRaises(S.Unresolvable):
                    S.evaluate(expr, lambda n: 1)
        self.assertLess(time.time() - t, 5)

    def test_unknown_names_are_left_to_the_slicer(self):
        with self.assertRaises(S.Unresolvable):
            S.evaluate("no_such_setting + 1", lambda n: (_ for _ in ()).throw(KeyError(n)))


class Follow(unittest.TestCase):
    def test_descendants_take_their_formula(self):
        """a printer change makes its descendants in Cura's tree take their formulas again (the custom profile's 150 mm/s inner walls give
        way), unless the descendant is changed at that level too"""
        _, z, schema, cont = project()
        base = S.resolve(schema, cont)
        self.assertEqual(base.value("speed_wall_x"), 150)
        r = S.resolve(schema, cont, own_spec(z, schema, cont, printer={"speed_print": 80}))
        self.assertEqual((r.value("speed_wall"), r.value("speed_wall_x")), (40, 80))
        r = S.resolve(schema, cont, own_spec(z, schema, cont, printer={"speed_print": 80, "speed_wall_x": 55}))
        self.assertEqual(r.value("speed_wall_x"), 55)

    def test_main_fields_drive_the_temperatures_that_print(self):
        """Nozzle edits the default temperature; the printing and first-layer temperatures follow it even when the project set them (the
        custom profile's 215 °C first layer), unless they were changed for the material themselves"""
        _, z, schema, cont = project("first-layer")
        self.assertEqual(S.resolve(schema, cont).value("material_print_temperature_layer_0"), 215)
        spec = own_spec(z, schema, cont)
        spec["material"]["changes"] = {"default_material_print_temperature": 240}
        r = S.resolve(schema, cont, spec)
        self.assertEqual((r.value("material_print_temperature"), r.value("material_print_temperature_layer_0")), (240, 240))
        spec["material"]["changes"]["material_print_temperature_layer_0"] = 230
        self.assertEqual(S.resolve(schema, cont, spec).value("material_print_temperature_layer_0"), 230)

    def test_line_width_free_while_equal(self):
        """a job's line width that equals the project's leaves its tuned per-feature widths alone; a different one makes them follow"""
        _, _, schema, _ = project()
        ext = [("quality_changes", {"line_width": "0.42", "wall_line_width_0": "0.45"})]
        cont = {"extruder": [dict(kind=k, values=v) for k, v in ext], "global": []}
        self.assertEqual(S.resolve(schema, cont, dict(job={"line_width": 0.42})).value("wall_line_width_0"), 0.45)
        self.assertEqual(S.resolve(schema, cont, dict(job={"line_width": 0.5})).value("wall_line_width_0"), 0.5)
        self.assertEqual(S.level_of(schema, "wall_line_width_0")[0], "printer")


class Levels(unittest.TestCase):
    def test_each_setting_has_one_home(self):
        _, _, schema, _ = project()
        with mock.patch.object(S, "forced", lambda: dict(FORCED)):
            want = {"layer_height": "job", "wall_thickness": "job", "infill_line_distance": "job", "support_type": "job", "adhesion_type": "job",
                    "default_material_print_temperature": "material", "cool_fan_speed_max": "material", "retraction_amount": "material",
                    "machine_width": "machine", "material_diameter": "machine", "roofing_layer_count": "forced", "support_interface_enable": "forced",
                    "machine_heated_bed": "forced", "speed_print": "printer", "retraction_enable": "printer", "speed_equalize_flow_width_factor": "locked",
                    "center_object": "hidden", "prime_tower_enable": "hidden", "material_guid": "hidden", "material_is_support_material": "printer"}
            for key, level in want.items():
                with self.subTest(key=key):
                    self.assertEqual(S.level_of(schema, key)[0], level)
            self.assertEqual(S.level_of(schema, "layer_height")[1], "Per project, on the printer's page")
            self.assertEqual(S.level_of(schema, "retraction_amount")[1], "Per material, under Materials")
            self.assertEqual(S.level_of(schema, "machine_width")[1], "From its .3mf")
            self.assertEqual(S.level_of(schema, "roofing_layer_count")[1], "The slicer sets this on every slice")
            self.assertEqual(S.level_of(schema, "material_max_flowrate")[0], "material")          # (the builder's own Max flow)

    def test_settings_the_engine_never_reads_are_hidden(self):
        """the pinned engine's definitions do not have a newer Cura's settings: changing one would never reach a print"""
        s = mini_schema({"scarf_joint_seam_length": {"type": "float", "default_value": "0"}, "speed_print": {"type": "float", "default_value": "60"}})
        self.assertEqual(S.level_of(s, "scarf_joint_seam_length")[0], "hidden")
        self.assertEqual(S.level_of(s, "speed_print")[0], "printer")

    def test_registry_forced_values_are_the_slicers(self):
        """the forced values come from the slicer's registry entry (slicers.py): (19 Dec) with safe_profile=false only the image's structural
        ones (centred, one extruder); every setting a person changes is the profile's own"""
        got = S.forced()
        if got:
            self.assertEqual(got, {"center_object": True, "machine_extruder_count": 1})
            self.assertNotIn("support_interface_enable", got)
            self.assertNotIn("roofing_layer_count", got)


class Validate(unittest.TestCase):
    def setUp(self):
        _, z, self.schema, cont = project()
        self.r = S.resolve(self.schema, cont, own_spec(z, self.schema, cont))

    def test_types(self):
        for key, value, words in (("wall_line_count", 3.0, "whole number"), ("speed_print", True, "number"), ("adhesion_type", "glue", "choose one of"),
                                  ("retraction_enable", 1, "on or off")):
            with self.subTest(key=key):
                level = S.level_of(self.schema, key)[0]
                with self.assertRaises(ValueError) as e:
                    S.validate(level, key, value, self.r)
                self.assertIn(words, str(e.exception))

    def test_formula_bounds_with_the_change_in_place(self):
        """infill layer thickness may be at most 8 layers (its maximum_value reads the layer height); print speed at most what the axes allow"""
        with self.assertRaises(ValueError) as e:
            S.validate("printer", "infill_sparse_thickness", 2.0, self.r)
        self.assertIn("Infill Layer Thickness: from 0.1 to 1.6 mm", str(e.exception))
        with self.assertRaises(ValueError) as e:
            S.validate("printer", "speed_print", 800, self.r)
        self.assertIn("Print Speed: from 0.1 to 707.107", str(e.exception))
        self.assertEqual(S.validate("printer", "speed_print", 90, self.r), (90, ""))

    def test_settings_that_follow_stay_in_their_bounds(self):
        """the default temperature has no hard maximum, but the printing temperature it drives has one (365 °C): Cura would not slice it,
        so with no heater limit known the edit is refused, named by the field the person typed in"""
        with self.assertRaises(ValueError) as e:
            S.validate("material", "default_material_print_temperature", 400, self.r)
        self.assertEqual(str(e.exception), "Nozzle: Printing Temperature would be 400 °C, over Cura's 365 °C for it.")
        with self.assertRaises(ValueError) as e:
            S.validate("material", "default_material_print_temperature", "hot", self.r)
        self.assertEqual(str(e.exception), "Nozzle: give a number.")

    def test_warning_outside_curas_usual_range(self):
        typed, warning = S.validate("printer", "speed_print", 200, self.r)
        self.assertEqual((typed, warning), (200, "Above Cura's usual range for this printer (150)."))

    def test_heater_limits(self):
        """the printer's own heater limit refuses a temperature over it; with Klipper's reported maximum the limit is 10 °C under it (that is
        where Klipper shuts the heater down)"""
        with self.assertRaises(ValueError) as e:
            S.validate("material", "default_material_print_temperature", 310, self.r, {"nozzle": 300, "bed": None})
        self.assertEqual(str(e.exception), "Nozzle: up to 300 °C on this printer.")
        import print_devices
        lim = print_devices.limits({"found": {"maxNozzleC": 310, "maxBedC": 110}})
        self.assertEqual(lim, {"nozzle": 300.0, "bed": 100.0})
        self.assertEqual(S.validate("material", "default_material_print_temperature", 300, self.r, lim)[0], 300)
        with self.assertRaises(ValueError):
            S.validate("material", "default_material_bed_temperature", 105, self.r, lim)

    def test_level_and_job_rules(self):
        with self.assertRaises(ValueError) as e:
            S.validate("printer", "layer_height", 0.2, self.r)
        self.assertIn("Per project, on the printer's page", str(e.exception))
        with self.assertRaises(ValueError):
            S.validate("job", "line_width", 11, self.r)          # (the recipe's own bound)
        self.assertEqual(S.validate("job", "adhesion_type", "raft", self.r), ("raft", ""))
        with self.assertRaises(ValueError):
            S.validate("material", "material_max_flowrate", 0.2, self.r)
        self.assertEqual(S.validate("material", "material_max_flowrate", 3.6, self.r), (3.6, ""))


class Search(unittest.TestCase):
    def test_find_by_label_key_and_category(self):
        _, z, schema, cont = project()
        r = S.resolve(schema, cont, own_spec(z, schema, cont, printer={"speed_print": 90}))
        rows = S.search("printer", "speed", r)
        keys = [x["key"] for x in rows]
        self.assertIn("speed_print", keys)
        sp = next(x for x in rows if x["key"] == "speed_print")
        self.assertEqual((sp["label"], sp["value"], sp["own"], sp["unit"], sp["locked"]), ("Print Speed", 90, True, "mm/s", ""))
        self.assertEqual(sp["also"], ["Inner Wall Speed"])          # (the custom profile's own 150 mm/s would give way)
        lh = S.search("printer", "layer height", r)[0]
        self.assertEqual((lh["key"], lh["locked"]), ("layer_height", "Per project, on the printer's page"))
        self.assertTrue(all(S.level_of(schema, x["key"])[0] == "material" for x in S.search("material", "temperature", r)))
        self.assertIn("material_print_temperature", [x["key"] for x in S.search("material", "Printing Temperature", r)])

    def test_what_find_leaves_out_and_its_order(self):
        """the settings a person changes here come before those its .3mf fixes; a setting Cura's own definition always hides is not found;
        at a material's level the settings its main fields change are not listed again (those fields show them)"""
        _, z, schema, cont = project()
        r = S.resolve(schema, cont, own_spec(z, schema, cont))
        keys = [x["key"] for x in S.search("printer", "speed", r)]
        self.assertLess(keys.index("speed_print"), keys.index("machine_max_feedrate_x"))
        # (as Cura's definitions hide a value the printer or a material sets: 'enabled': false, which a flattened project writes '=False')
        schema.info["machine_max_feedrate_y"]["enabled"] = S.Formula("False")
        keys = [x["key"] for x in S.search("printer", "maximum speed", r)]
        self.assertIn("machine_max_feedrate_x", keys)
        self.assertNotIn("machine_max_feedrate_y", keys)
        schema.info["machine_max_feedrate_x"]["enabled"] = False
        self.assertNotIn("machine_max_feedrate_x", [x["key"] for x in S.search("printer", "maximum speed", r)])
        schema.info["machine_max_feedrate_x"]["enabled"] = S.Formula("machine_nozzle_temp_enabled")          # (a formula: shown, used now or not)
        self.assertIn("machine_max_feedrate_x", [x["key"] for x in S.search("printer", "maximum speed", r)])
        mine = [x["key"] for x in S.search("material", "temperature", r)]
        self.assertIn("material_print_temperature", mine)
        self.assertNotIn("default_material_print_temperature", mine)

    def test_unused_settings_come_last(self):
        _, z, schema, cont = project()
        r = S.resolve(schema, cont, own_spec(z, schema, cont))
        rows = S.search("printer", "support", r)
        flags = [x["enabled"] for x in rows]
        self.assertEqual(flags, sorted(flags, reverse=True))
        st = next(x for x in rows if x["key"] == "support_type")
        self.assertEqual((st["enabled"], st.get("note")), (False, "not used now"))


class Written(unittest.TestCase):
    def test_seeds_dependents_and_stale_order(self):
        """the fold writes every material setting, every change and job setting, whatever reads them, and the settings the slicer API would
        work out differently (infill line distance reads the infill pattern, which comes later in its order); never a machine setting, text,
        or a value the slicer forces on every slice"""
        data, z, schema, cont = project()
        with mock.patch.object(S, "forced", lambda: dict(FORCED)):
            _, written = C.fold_job(data, own_spec(z, schema, cont, printer={"speed_print": 90}, job=JOB), schema)
        self.assertIn("infill_line_distance", S.api_unsafe(schema))
        for key in ("speed_print", "speed_wall_x", "speed_infill", "default_material_print_temperature", "cool_fan_speed_max", "layer_height",
                    "infill_line_distance", "infill_pattern", "material_diameter", "adhesion_type", "material_bed_temperature"):
            self.assertIn(key, written)
        self.assertEqual(written["infill_line_distance"], 0.42 * 100 / 20)          # (gyroid: no grid factor of 2)
        for key in ("machine_width", "machine_start_gcode", "material_guid", "roofing_layer_count", "support_interface_enable"):
            self.assertNotIn(key, written)


class Caps(unittest.TestCase):
    def spec(self, z, schema, cont, **job):
        tpu = M.for_printer(M.entry("generic_tpu_175"), facts(cont), schema)
        return dict(material=dict(type="TPU", values=tpu, changes={}), printer={}, job=dict(JOB, **job), maxFlow=3.6, diameter=1.75)

    def test_tpu_caps(self):
        """TPU at 3.6 mm³/s on 0.2 mm layers and 0.42 mm lines: 3.6 / (0.2 x 0.42) = 42.86, floored to 42.8 mm/s; thicker layers lower; infill
        by its own (combined) layer thickness; the raft and the first layer by theirs; flow equalizing held at 100 % so the caps hold"""
        data, z, schema, cont = project()
        _, w = C.fold_job(data, self.spec(z, schema, cont), schema)
        self.assertEqual((w["speed_wall_x"], w["speed_wall_0"], w["speed_infill"]), (42.8, 42.8, 42.8))
        self.assertEqual(w["speed_equalize_flow_width_factor"], 100)
        _, thick = C.fold_job(data, self.spec(z, schema, cont, layer_height=0.28), schema)
        self.assertEqual(thick["speed_wall_x"], 30.6)
        spec = self.spec(z, schema, cont)
        spec["printer"] = {"infill_sparse_thickness": 0.4}
        _, comb = C.fold_job(data, spec, schema)
        self.assertEqual((comb["speed_infill"], comb["speed_wall_x"]), (21.4, 42.8))
        self.assertLess(w["raft_base_speed"], 42.8)
        r = S.resolve(schema, cont, self.spec(z, schema, cont), caps={k: w[k] for k in w if k.startswith(("speed_", "raft_", "skirt_", "bridge_"))})
        self.assertLessEqual(S.peak_flow(r), 3.6)
        self.assertGreater(S.peak_flow(S.resolve(schema, cont, dict(self.spec(z, schema, cont), maxFlow=None))), 3.6)

    def test_no_max_flow_no_caps(self):
        """with no max flow the custom profile's own speeds stay (150 mm/s inner walls, as its container sets them)"""
        data, z, schema, cont = project()
        blob, w = C.fold_job(data, dict(self.spec(z, schema, cont), maxFlow=None), schema)
        self.assertNotIn("speed_wall_x", w)
        self.assertEqual(folded(blob)[1]["speed_wall_x"], "150")


class Fold(unittest.TestCase):
    def test_material_swap_leaves_nothing_of_the_projects_material(self):
        """another material's values sit at Cura's material slot and the project's material settings leave its custom profile and quality:
        PETG gets its own temperatures, and neither the PLA-tuned fan (80 %) nor the PLA quality's 1.2 mm retraction"""
        data, z, schema, cont = project()
        petg = M.for_printer(M.entry("generic_petg_175"), facts(cont), schema)
        blob, w = C.fold_job(data, dict(material=dict(type="PETG", values=petg, changes={}), printer={}, job=JOB, diameter=1.75), schema)
        self.assertEqual((w["default_material_print_temperature"], w["material_print_temperature"], w["material_bed_temperature"]), (215, 215, 70))
        self.assertEqual((w["cool_fan_speed_max"], w["retraction_amount"], w["retraction_prime_speed"]), (100, 6.5, 35))          # (the nozzle's own stays)
        fz, g, e = folded(blob)
        self.assertEqual(g, e)
        self.assertEqual(g["material_print_temperature"], "215")
        self.assertNotIn("Cura/fixture_custom_extruder.inst.cfg", fz.namelist())

    def test_changes_on_top(self):
        data, z, schema, cont = project()
        spec = own_spec(z, schema, cont, printer={"speed_print": 90}, job=JOB)
        spec["material"]["changes"] = {"default_material_print_temperature": 240, "cool_fan_speed": 50}
        _, w = C.fold_job(data, spec, schema)
        self.assertEqual((w["material_print_temperature_layer_0"], w["cool_fan_speed_max"], w["speed_print"], w["wall_line_count"]), (240, 50, 90, 3))

    def test_own_material_equals_curas_resolution(self):
        """the project's own material with no change gives Cura's own resolution of the project for every value written (the prepend switches
        apart: the start G-code takes the temperatures)"""
        data, z, schema, cont = project()
        base = S.resolve(schema, cont)
        _, w = C.fold_job(data, own_spec(z, schema, cont), schema)
        diff = {k: (base.value(k), v) for k, v in w.items() if S._differs(base.value(k), v)}
        self.assertEqual(set(diff), {"material_print_temp_prepend", "material_bed_temp_prepend"})

    def test_same_inputs_same_bytes(self):
        data, z, schema, cont = project()
        spec = own_spec(z, schema, cont, job=JOB)
        self.assertEqual(C.fold_job(data, spec, schema)[0], C.fold_job(data, spec, schema)[0])
        infos = zipfile.ZipFile(io.BytesIO(C.fold_job(data, spec, schema)[0])).infolist()
        self.assertTrue(all(i.date_time == (1980, 1, 1, 0, 0, 0) for i in infos))

    def test_a_definition_changes_value_the_fold_changes_gives_way(self):
        """the slicer API ranks definition_changes above quality_changes (Cura the other way round): a value there that the fold writes
        otherwise is taken out; the printer's own machine settings and the filament diameter stay"""
        data = F.project(())
        src = zipfile.ZipFile(io.BytesIO(data))
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as out:
            for n in src.namelist():
                body = src.read(n)
                if n == "Cura/Fixture Printer_settings.inst.cfg":
                    body += b"adhesion_type = brim\n"
                out.writestr(n, body)
        data = buf.getvalue()
        z = zipfile.ZipFile(io.BytesIO(data))
        schema, cont = S.Schema.from_zip(z), C.containers(z)
        blob, w = C.fold_job(data, own_spec(z, schema, cont, job=dict(JOB, adhesion_type="skirt")), schema)
        settings = zipfile.ZipFile(io.BytesIO(blob)).read("Cura/Fixture Printer_settings.inst.cfg").decode()
        self.assertNotIn("adhesion_type", settings)
        self.assertIn("machine_width = 220", settings)
        self.assertEqual(w["adhesion_type"], "skirt")
        blob, _ = C.fold_job(data, own_spec(z, schema, cont, job=dict(JOB, adhesion_type="brim")), schema)
        self.assertIn("adhesion_type = brim", zipfile.ZipFile(io.BytesIO(blob)).read("Cura/Fixture Printer_settings.inst.cfg").decode())
        ext = zipfile.ZipFile(io.BytesIO(blob)).read("Cura/Fixture Printer_extruder_0_settings.inst.cfg").decode()
        self.assertIn("material_diameter = 1.75", ext)

    def test_global_settings_in_an_extruder_quality(self):
        """a per-material quality in the extruder's stack that sets the layer height, bed adhesion and supports: the layer height stays the
        printer's (Cura reads a global setting from the printer's stack), adhesion and supports come through their resolve; the job's own
        values win, and both folded files carry them"""
        data, z, schema, cont = project("global-in-extruder")
        r = S.resolve(schema, cont)
        self.assertEqual((r.value("layer_height"), r.value("adhesion_type"), r.value("support_enable")), (0.2, "brim", True))
        blob, w = C.fold_job(data, own_spec(z, schema, cont, job=dict(JOB, layer_height=0.16, adhesion_type="skirt", support_enable=False)), schema)
        _, g, e = folded(blob)
        self.assertEqual((w["layer_height"], w["adhesion_type"], w["support_enable"]), (0.16, "skirt", False))
        self.assertEqual((g["layer_height"], g["adhesion_type"], g["support_enable"]), ("0.16", "skirt", "False"))
        self.assertEqual(g, e)

    def test_material_that_sets_bed_adhesion(self):
        """a material file's own <cura:setting> bed adhesion reaches the slice through Cura's resolve, unless the project or the job set it"""
        data, z, schema, cont = project("material-adhesion", "global-in-extruder")
        spec = own_spec(z, schema, cont)
        self.assertEqual(spec["material"]["values"].get("adhesion_type"), "brim")
        quality_free = [dict(c, values={k: v for k, v in c["values"].items() if k != "adhesion_type"}) for c in cont["extruder"]]
        r = S.resolve(schema, dict(cont, extruder=quality_free), spec)
        self.assertEqual(r.value("adhesion_type"), "brim")
        self.assertEqual(S.resolve(schema, dict(cont, extruder=quality_free), dict(spec, job={"adhesion_type": "none"})).value("adhesion_type"), "none")

    def test_filament_diameter_is_the_printers(self):
        """a material made for 2.85 mm filament never sets the diameter: the printer's 1.75 mm is written, and read back"""
        data, z, schema, cont = project()
        pp = M.for_type("PP", facts(cont), schema)
        self.assertNotIn("material_diameter", pp["values"])
        blob, w = C.fold_job(data, dict(material=dict(type="PP", values=pp["values"], changes={}), printer={}, job=JOB, diameter=1.75), schema)
        _, g, _ = folded(blob)
        self.assertEqual((w["material_diameter"], g["material_diameter"]), (1.75, "1.75"))

    def test_other_extruders_left_out(self):
        """the slicer API keeps the last extruder definition and machine settings it finds: only the first extruder's stay in the profile"""
        data, z, schema, cont = project("two-extruders")
        blob, _ = C.fold_job(data, own_spec(z, schema, cont), schema)
        names = zipfile.ZipFile(io.BytesIO(blob)).namelist()
        self.assertFalse([n for n in names if "extruder_1" in n])
        self.assertIn("Cura/oe_fixture_extruder_0.def.json", names)

    def test_no_material_printer(self):
        data, z, schema, cont = project("no-materials")
        self.assertIsNone(cont["material"])
        self.assertIsNone(M.project(z, facts(cont), schema))
        bare = dict(material=dict(type="PLA", values={}, changes={}), printer={}, job=JOB, diameter=1.75)
        _, w = C.fold_job(data, bare, schema)
        self.assertEqual(w["material_print_temperature"], 210)          # (the definition's, until the owner sets them)

    def test_forced_values_never_written(self):
        data, z, schema, cont = project()
        with mock.patch.object(S, "forced", lambda: dict(FORCED)):
            _, w = C.fold_job(data, own_spec(z, schema, cont, printer={"speed_print": 90}), schema)
        self.assertFalse(set(FORCED) & set(w))


class GCode(unittest.TestCase):
    def start(self, *variants, **spec):
        """the start G-code as the folded machine settings hold it, every line (a line that is a G-code comment included: Cura's own
        reader keeps it, Python's configparser would drop it)"""
        data, z, schema, cont = project(*variants)
        blob, written = C.fold_job(data, own_spec(z, schema, cont, **spec), schema)
        text = zipfile.ZipFile(io.BytesIO(blob)).read("Cura/Fixture Printer_settings.inst.cfg").decode()
        value = text.split("machine_start_gcode = ", 1)[1].split("\nmachine_", 1)[0]
        return value.replace("\n\t", "\n"), written

    def test_start_print_filled_and_prepend_off(self):
        text, w = self.start()
        self.assertIn("START_PRINT EXTRUDER_TEMP=200 BED_TEMP=60", text)
        self.assertEqual((w["material_print_temp_prepend"], w["material_bed_temp_prepend"]), (False, False))

    def test_curas_tokens_formulas_and_if(self):
        """Cura's own tokens (print_bed_temperature, print_temperature, travel_speed, initial_extruder_nr), formulas, an {if} block and
        {name, extruder}; a token Cura fills only when it slices ({date}) stays as written"""
        text, _ = self.start("gcode")
        for line in ("M140 S60", "M104 S200", "G1 F180", "T0", "G1 Y210 F10800", "G1 E-1 F1500", "M190 S60",
                     "START_PRINT EXTRUDER_TEMP=200 BED_TEMP=60", "; printed on {date}"):
            self.assertIn(line, text)
        self.assertNotIn("{if", text)
        self.assertNotIn("M140 S60\nM140", text)
        self.assertEqual(C.unexpanded(text), [])          # (the {date} left is in a comment)

    def test_reprap_firmware_expressions_stay(self):
        text, _ = self.start("reprap")
        self.assertIn("G1 X{move.axes[0].min+2} F6000", text)
        self.assertIn("M104 S200", text)
        self.assertEqual(C.unexpanded(text, "RepRap (RepRap)"), [])
        self.assertEqual(C.unexpanded(text, "RepRap"), [])          # (CuraEngine's ';FLAVOR:' header for the same firmware)
        self.assertEqual(C.unexpanded("M104 S{material_print_temperature}\n", "RepRap (RepRap)"), [(1, "M104 S{material_print_temperature}")])
        self.assertEqual(len(C.unexpanded(text, "RepRap (Marlin/Sprinter)")), 1)

    def test_broken_if_block_left_as_written(self):
        _, z, schema, cont = project()
        r = S.resolve(schema, cont)
        for template in ("{if layer_height > 0.1}\nA\n{if layer_height > 0.2}\nB\n{endif}\n", "{else}\nA\n", "{if no_such_setting}\nA\n{endif}\n"):
            self.assertEqual(C.expand_gcode(template, r), (template, False))
        self.assertEqual(C.expand_gcode("{if layer_height > 0.1}\nA\n{elif layer_height > 0.05}\nB\n{else}\nC\n{endif}\nD", r), ("A\nD", True))
        self.assertEqual(C.expand_gcode("M104 S{material_print_temperature - 50, 0}\nM117 {nope}\n", r), ("M104 S150\nM117 {nope}\n", False))

    def test_first_layer_temperature_reaches_start_print(self):
        text, _ = self.start("first-layer")
        self.assertIn("EXTRUDER_TEMP=215", text)


class Materials(unittest.TestCase):
    F175 = dict(definition="creality_ender3", variant="0.4mm Nozzle", diameter=1.75, exclude=[], extruders=1)

    def test_library_source(self):
        lib = M.library()
        self.assertEqual((lib["source"]["tag"], lib["source"]["licence"], len(lib["materials"])), ("5.14.1", "CC0-1.0", 33))
        self.assertEqual(sum(1 for e in lib["materials"] if e["support"]), 7)

    def test_diameter_offer(self):
        ids = [e["id"] for e in M.offers(self.F175)]
        self.assertIn("generic_pla_175", ids)
        self.assertNotIn("generic_pla", ids)
        self.assertIn("generic_pla", [e["id"] for e in M.offers(dict(self.F175, diameter=2.85))])

    def test_excluded_support_and_incompatible_not_offered(self):
        self.assertNotIn("generic_petg_175", [e["id"] for e in M.offers(dict(self.F175, exclude=["generic_petg"]))])
        self.assertFalse([e for e in M.offers(self.F175) if e["support"]])
        xml = F.material_xml().replace('</settings>', '<machine><machine_identifier manufacturer="x" product="oe_fixture" />'
                                                      '<setting key="hardware compatible">no</setting></machine></settings>').encode()
        e = M.read(xml, "mine.xml.fdm_material")
        here = dict(definition="oe_fixture", variant="0.4mm Nozzle", diameter=1.75, exclude=[], extruders=1)
        self.assertIsNone(M.for_printer(e, here))
        self.assertIn("not for this printer's nozzle", M.usable(e, here))
        self.assertIsNotNone(M.for_printer(e, dict(here, definition="other")))

    def test_machine_block_by_id_and_by_name_and_hotend(self):
        petg = M.entry("generic_petg_175")
        v, ok = M.values(petg, self.F175)
        self.assertEqual((v["default_material_print_temperature"], v["cool_fan_speed"], v["retraction_amount"], v["retraction_speed"], ok),
                         ("240", "50", "5", "45", True))
        pla = M.entry("generic_pla")
        um2 = next(m for m in pla["machines"] if "Ultimaker 2+" in m["products"])
        self.assertIn("ultimaker2_plus", um2["ids"])          # (Cura's product map: its name guesses would miss it)
        self.assertIn("ultimaker_s5", next(m for m in pla["machines"] if "Ultimaker S5" in m["products"])["ids"])
        v, _ = M.values(M.entry("generic_pla_175"), dict(definition="cartesio", variant="0.4mm thermoplastic extruder"))
        self.assertEqual((v["default_material_print_temperature"], v["retraction_amount"]), ("190", "1.0"))

    def test_cura_settings_kept_shrinkage_and_diameter_not_mapped(self):
        self.assertEqual(M.entry("generic_pp")["settings"]["adhesion_type"], "brim")
        e = M.read(F.material_xml().encode(), "x.xml.fdm_material")
        self.assertNotIn("material_shrinkage_percentage", e["settings"])
        self.assertNotIn("material_diameter", M.values(e, {})[0])
        self.assertEqual(e["diameter"], 1.75)

    def test_derived_types(self):
        """a type with no Cura material of its own takes its base type's values (checked); one made only for another filament diameter
        brings only its temperatures, fan and retraction (checked)"""
        cf = M.for_type("PLA-CF", self.F175)
        self.assertEqual((cf["entry"]["id"], cf["check"]), ("generic_pla_175", "Its values come from Generic PLA: check its temperatures."))
        pp = M.for_type("PP", self.F175)
        self.assertEqual((pp["entry"]["id"], pp["check"]), ("generic_pp", "Made for 2.85 mm filament: check its temperatures."))
        self.assertNotIn("adhesion_type", pp["values"])
        self.assertIn("default_material_print_temperature", pp["values"])
        self.assertEqual(M.for_type("PETG", self.F175)["check"], "")
        self.assertEqual(M.for_type("PA12", self.F175)["entry"]["id"], "generic_nylon_175")
        self.assertIsNone(M.for_type("PEKK", self.F175))

    def test_types_in_the_planners_words(self):
        words = ("PLA", "PETG", "ABS", "ASA", "TPU", "PA6", "PA12", "PC", "PCTG", "PP", "PLA-CF", "PETG-CF", "PA6-CF", "PA12-CF")
        for text, want in (("TPU 95A", "TPU"), ("Tough PLA", "PLA"), ("Nylon", "NYLON"), ("CPE", "CPE"), ("PET CF", "PET CF"), ("PET", "PETG"),
                           ("PA", "NYLON"), ("TPE", "TPU"), ("PLA-Wood", "PLA"), ("PLA-CF", "PLA-CF")):
            self.assertEqual(M.normalise(text, words), want)

    def test_a_file_the_owner_brings(self):
        e = M.parse(F.material_xml().encode(), "My PLA.xml.fdm_material")
        self.assertEqual((e["id"], e["type"], e["name"], e["diameter"]), ("My_PLA", "PLA", "Generic PLA", 1.75))
        for bad in (b"<!DOCTYPE x [<!ENTITY a 'b'>]><fdmmaterial/>", b"<notamaterial/>", b"not xml", b""):
            with self.assertRaises(ValueError):
                M.parse(bad, "x.xml.fdm_material")


class Reader(unittest.TestCase):
    def test_derived_material_id_found_by_its_longest_stem(self):
        """a project names its material by the id Cura derives for the printer; the file is the base one, and its block for this printer
        (205 °C) applies"""
        data, z, schema, cont = project("derived-id")
        self.assertEqual(cont["material"]["id"], "generic_pla_175")
        self.assertEqual(S.resolve(schema, cont).value("material_print_temperature"), 205)
        self.assertEqual(C.summary(zipfile.ZipFile(io.BytesIO(data)))["materials"], ["PLA"])

    def test_placeholder_in_a_comment_is_not_one(self):
        self.assertEqual(C.start_facts("; START_PRINT EXTRUDER_TEMP={material_print_temperature}\nM104 S200\n")["startTemps"], False)
        self.assertEqual(C.start_facts("START_PRINT EXTRUDER_TEMP={material_print_temperature_layer_0, 0}\n")["startTemps"], True)

    def test_summary_facts(self):
        data, _, _, _ = project()
        s = C.summary(zipfile.ZipFile(io.BytesIO(data)))
        self.assertEqual((s["definition"], s["variant"], s["diameter"], s["extruders"], s["exclude"]),
                         ("oe_fixture", "0.4mm Nozzle", 1.75, 1, ["generic_hips_175"]))


if __name__ == "__main__":
    unittest.main()
