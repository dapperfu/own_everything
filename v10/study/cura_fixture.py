#!/usr/bin/env python3
"""cura_fixture.py — a small Cura project (.3mf) shaped like the ones Cura writes, for the checks: a flattened printer definition whose
properties are all text (formulas as '=...', options as Uranium's 'OrderedDict([...])' text), an extruder definition, the global and
extruder stacks in Cura's slot order, user and custom-profile containers, a nozzle variant, machine settings, and a generic PLA at 200/60 °C.
Its settings carry what the fold must get right: children in Cura's settings tree, resolve formulas, a formula that names a later setting,
the bounds of the speeds (from the axes' max feedrates), the slicer's forced settings, and a START_PRINT macro with two temperatures.

Variants (any of them, comma separated), each a case a real project brings:
  global-in-extruder   a per-material quality in the extruder's stack sets the global layer height, bed adhesion and supports
  material-adhesion    the material file sets the bed adhesion (a <cura:setting>, as Cura's generic PP does)
  first-layer          the custom profile sets the first layer's nozzle temperature itself
  gcode                a start G-code with Cura's own tokens, formulas, an {if} block and a token Cura fills when it slices
  reprap               a RepRapFirmware printer whose start G-code has the firmware's own {expressions}
  two-extruders        a second extruder with its own definition and containers
  no-materials         a printer that takes no material (Cura's has_materials false)
  derived-id           the extruder names its material by the id Cura derives for this printer
  python3 v10/study/cura_fixture.py out.3mf [--variant gcode,first-layer]"""
import argparse
import io
import json
import sys
import zipfile

MACHINE = "oe_fixture"
EXTRUDER = "oe_fixture_extruder_0"
START = ("; heats in START_PRINT: {material_print_temperature} in this comment is not a placeholder\n"
         "M140 S0\n"
         "START_PRINT EXTRUDER_TEMP={material_print_temperature_layer_0} BED_TEMP={material_bed_temperature_layer_0}\n")
GCODE_START = ("M140 S{print_bed_temperature}\n"
               "M104 S{print_temperature}\n"
               "G1 F{travel_speed}\n"
               "T{initial_extruder_nr}\n"
               "G1 Y{machine_depth - 5} F{speed_travel*60}\n"
               "G1 E-1 F{retraction_retract_speed*60}\n"
               "{if material_bed_temperature_layer_0 > 50}\n"
               "M190 S{material_bed_temperature_layer_0}\n"
               "{else}\n"
               "M140 S{material_bed_temperature_layer_0}\n"
               "{endif}\n"
               "START_PRINT EXTRUDER_TEMP={material_print_temperature_layer_0, 0} BED_TEMP={material_bed_temperature_layer_0}\n"
               "; printed on {date}\n")
REPRAP_START = "G1 X{move.axes[0].min+2} F6000\nM104 S{material_print_temperature_layer_0}\nM190 S{material_bed_temperature_layer_0}\n"
END = "M104 S0\nM140 S0\nEND_PRINT\n"
VARIANTS = ("global-in-extruder", "material-adhesion", "first-layer", "gcode", "reprap", "two-extruders", "no-materials", "derived-id")


def s(kind, default, value=None, children=None, **props):
    """one setting as a flattened definition writes it: every property as text"""
    out = {"label": props.pop("label", None), "type": kind, "default_value": str(default), "description": "fixture"}
    if value is not None:
        out["value"] = "=" + value
    for k, v in props.items():
        out[k.replace("spe", "settable_per_extruder") if k == "spe" else k] = (v if isinstance(v, str) else str(v))
    if children:
        out["children"] = children
    return out


def options(pairs):
    return "OrderedDict([%s])" % ", ".join("('%s', '%s')" % p for p in pairs)


def definitions(flavor="RepRap (Marlin/Sprinter)", has_materials=True):
    """the printer's flattened definition and its first extruder's"""
    G = dict(spe="False")
    settings = {
        "machine_settings": {"type": "category", "label": "Machine", "children": {
            "machine_start_gcode": s("str", START, label="Start G-code", **G),
            "machine_end_gcode": s("str", END, label="End G-code", **G),
            "machine_width": s("float", 220, label="Machine Width", **G),
            "machine_depth": s("float", 220, label="Machine Depth", **G),
            "machine_height": s("float", 250, label="Machine Height", **G),
            "machine_heated_bed": s("bool", True, label="Has Heated Build Plate", **G),
            "machine_nozzle_temp_enabled": s("bool", True, label="Enable Nozzle Temperature Control"),
            "machine_extruder_count": s("int", 1, label="Number of Extruders", **G),
            "extruders_enabled_count": s("int", 1, "machine_extruder_count", label="Number of Extruders That Are Enabled", **G),
            "machine_nozzle_size": s("float", 0.4, label="Nozzle Diameter", minimum_value="=0.001"),
            "material_diameter": s("float", 2.85, label="Diameter", minimum_value="=0.0001"),
            "machine_gcode_flavor": s("enum", flavor, label="G-code Flavor", options=options([("RepRap (Marlin/Sprinter)", "Marlin"),
                                                                                             ("RepRap (RepRap)", "RepRap"), ("UltiGCode", "Ultimaker 2")]), **G),
            "machine_max_feedrate_x": s("float", 500, label="Maximum Speed X", **G),
            "machine_max_feedrate_y": s("float", 500, label="Maximum Speed Y", **G),
            "material_print_temp_prepend": s("bool", True, label="Include Material Temperatures", **G),
            "material_bed_temp_prepend": s("bool", True, label="Include Build Plate Temperature", **G),
            "machine_head_with_fans_polygon": s("polygon", "[[-20, 10], [10, 10], [10, -10], [-20, -10]]", label="Machine Head & Fan Polygon", **G),
        }},
        "resolution": {"type": "category", "label": "Quality", "children": {
            "layer_height": s("float", 0.1, label="Layer Height", unit="mm", minimum_value="=0.001", maximum_value_warning="=0.8 * min(extruderValues('machine_nozzle_size'))", **G),
            "layer_height_0": s("float", 0.3, label="Initial Layer Height", resolve="=min(extruderValues('layer_height_0'))", minimum_value="=0.001", **G),
            "line_width": s("float", 0.4, "machine_nozzle_size", label="Line Width", unit="mm", minimum_value="=0.001",
                            minimum_value_warning="=0.1 + 0.4 * machine_nozzle_size", maximum_value_warning="=2 * machine_nozzle_size", children={
                "wall_line_width": s("float", 0.4, "line_width", label="Wall Line Width", children={
                    "wall_line_width_0": s("float", 0.4, "wall_line_width", label="Outer Wall Line Width"),
                    "wall_line_width_x": s("float", 0.4, "wall_line_width", label="Inner Wall(s) Line Width")}),
                "skin_line_width": s("float", 0.4, "line_width", label="Top/Bottom Line Width"),
                "infill_line_width": s("float", 0.4, "line_width", label="Infill Line Width"),
                "skirt_brim_line_width": s("float", 0.4, "line_width", label="Skirt/Brim Line Width"),
                "support_line_width": s("float", 0.4, "line_width", label="Support Line Width")}),
            "initial_layer_line_width_factor": s("float", 100.0, label="Initial Layer Line Width", minimum_value="=0.001", maximum_value_warning="=150"),
        }},
        "shell": {"type": "category", "label": "Walls", "children": {
            "wall_thickness": s("float", 0.8, "wall_line_width_0", label="Wall Thickness", children={
                "wall_line_count": s("int", 2, "max(1, round((wall_thickness - wall_line_width_0) / wall_line_width_x) + 1) if wall_thickness != 0 else 0",
                                     label="Wall Line Count", minimum_value="=0")}),
        }},
        "top_bottom": {"type": "category", "label": "Top/Bottom", "children": {
            "top_bottom_thickness": s("float", 0.8, label="Top/Bottom Thickness", children={
                "top_thickness": s("float", 0.8, "top_bottom_thickness", label="Top Thickness", children={
                    "top_layers": s("int", 8, "0 if infill_sparse_density == 100 else math.ceil(round(top_thickness / resolveOrValue('layer_height'), 4))",
                                    label="Top Layers", minimum_value="=0")}),
                "bottom_thickness": s("float", 0.6, "top_bottom_thickness", label="Bottom Thickness", children={
                    "bottom_layers": s("int", 6, "999999 if infill_sparse_density == 100 else math.ceil(round(bottom_thickness / resolveOrValue('layer_height'), 4))",
                                       label="Bottom Layers", minimum_value="=0"),
                    "initial_bottom_layers": s("int", 6, "bottom_layers", label="Initial Bottom Layers", minimum_value="=0")})}),
            "roofing_layer_count": s("int", 0, label="Top Surface Skin Layers"),
            "roofing_monotonic": s("bool", True, label="Monotonic Top Surface Order"),
        }},
        "infill": {"type": "category", "label": "Infill", "children": {
            "infill_sparse_density": s("float", 20, label="Infill Density", minimum_value="=0", maximum_value_warning="=100", children={
                "infill_line_distance": s("float", 2, "0 if infill_sparse_density == 0 else (infill_line_width * 100) / infill_sparse_density * "
                                          "(2 if infill_pattern == 'grid' else (3 if infill_pattern in ['triangles', 'cubic'] else 1))", label="Infill Line Distance",
                                          minimum_value="=0")}),
            "infill_pattern": s("enum", "grid", "'lines' if infill_sparse_density > 25 else 'grid'", label="Infill Pattern",
                                options=options([("grid", "Grid"), ("lines", "Lines"), ("triangles", "Triangles"), ("cubic", "Cubic"), ("gyroid", "Gyroid"),
                                                 ("zigzag", "Zig Zag"), ("concentric", "Concentric")])),
            "infill_sparse_thickness": s("float", 0.1, "resolveOrValue('layer_height')", label="Infill Layer Thickness", unit="mm",
                                         minimum_value="=resolveOrValue('layer_height') / 2 if infill_line_distance > 0 else -999999",
                                         maximum_value="=resolveOrValue('layer_height') * 8 if infill_line_distance > 0 else 999999"),
        }},
        "material": {"type": "category", "label": "Material", "children": {
            "default_material_print_temperature": s("float", 210, label="Default Printing Temperature", unit="°C", minimum_value="=-273.15", maximum_value_warning="=285"),
            "build_volume_temperature": s("float", 35, label="Build Volume Temperature", resolve="=min(extruderValues('build_volume_temperature'))", **G),
            "material_print_temperature": s("float", 210, "default_material_print_temperature", label="Printing Temperature", unit="°C", minimum_value="=-273.15",
                                            maximum_value="=365", minimum_value_warning="=0", maximum_value_warning="=285", enabled="=machine_nozzle_temp_enabled"),
            "material_print_temperature_layer_0": s("float", 215, "material_print_temperature", label="Printing Temperature Initial Layer",
                                                    minimum_value="=-273.15", maximum_value="=365", maximum_value_warning="=285"),
            "material_initial_print_temperature": s("float", 200, "max(-273.15, material_print_temperature - 10)", label="Initial Printing Temperature",
                                                    minimum_value="=-273.15", maximum_value="=365"),
            "material_final_print_temperature": s("float", 195, "max(-273.15, material_print_temperature - 15)", label="Final Printing Temperature",
                                                  minimum_value="=-273.15", maximum_value="=365"),
            "material_standby_temperature": s("float", 150, label="Standby Temperature", minimum_value="=-273.15", maximum_value="=365"),
            "default_material_bed_temperature": s("float", 60, label="Default Build Plate Temperature", unit="°C",
                                                  resolve="=max(extruderValues('default_material_bed_temperature'))", minimum_value="=-273.15", **G),
            "material_bed_temperature": s("float", 60, "default_material_bed_temperature", label="Build Plate Temperature", unit="°C",
                                          resolve="=max(extruderValues('material_bed_temperature'))", minimum_value="=-273.15", maximum_value="=200",
                                          maximum_value_warning="=130", enabled="=machine_heated_bed", **G),
            "material_bed_temperature_layer_0": s("float", 60, "resolveOrValue('material_bed_temperature')", label="Build Plate Temperature Initial Layer",
                                                  resolve="=max(extruderValues('material_bed_temperature_layer_0'))", minimum_value="=-273.15", maximum_value="=200", **G),
            "material_adhesion_tendency": s("int", 10, label="Adhesion Tendency", minimum_value="=0"),
            "material_is_support_material": s("bool", False, label="Support Material"),
            "material_guid": s("str", "", label="Material GUID"),
            "material_flow": s("float", 100, label="Flow", minimum_value="=0.0001", minimum_value_warning="=50", maximum_value_warning="=150", children={
                "wall_material_flow": s("float", 100, "material_flow", label="Wall Flow", children={
                    "wall_0_material_flow": s("float", 100, "wall_material_flow", label="Outer Wall Flow"),
                    "wall_x_material_flow": s("float", 100, "wall_material_flow", label="Inner Wall(s) Flow")}),
                "skin_material_flow": s("float", 100, "material_flow", label="Top/Bottom Flow"),
                "infill_material_flow": s("float", 100, "material_flow", label="Infill Flow"),
                "skirt_brim_material_flow": s("float", 100, "material_flow", label="Skirt/Brim Flow"),
                "support_material_flow": s("float", 100, "material_flow", label="Support Flow")}),
            "material_flow_layer_0": s("float", 100, label="Initial Layer Flow", minimum_value="=0.0001", children={
                "wall_0_material_flow_layer_0": s("float", 100, "material_flow_layer_0", label="Initial Layer Outer Wall Flow"),
                "wall_x_material_flow_layer_0": s("float", 100, "material_flow_layer_0", label="Initial Layer Inner Wall Flow"),
                "skin_material_flow_layer_0": s("float", 100, "material_flow_layer_0", label="Initial Layer Bottom Flow")}),
        }},
        "speed": {"type": "category", "label": "Speed", "children": {
            "speed_print": s("float", 60, label="Print Speed", unit="mm/s", minimum_value="=0.1", maximum_value="=math.sqrt(machine_max_feedrate_x ** 2 + machine_max_feedrate_y ** 2)",
                             maximum_value_warning="=150", children={
                "speed_infill": s("float", 60, "speed_print", label="Infill Speed", minimum_value="=0.1"),
                "speed_wall": s("float", 30, "speed_print / 2", label="Wall Speed", children={
                    "speed_wall_0": s("float", 30, "speed_wall", label="Outer Wall Speed", minimum_value="=0.1"),
                    "speed_wall_x": s("float", 60, "speed_wall * 2", label="Inner Wall Speed", minimum_value="=0.1")}),
                "speed_topbottom": s("float", 30, "speed_print / 2", label="Top/Bottom Speed", minimum_value="=0.1"),
                "speed_support": s("float", 60, "speed_print", label="Support Speed", children={
                    "speed_support_infill": s("float", 60, "speed_support", label="Support Infill Speed", minimum_value="=0.1")})}),
            "speed_travel": s("float", 150, label="Travel Speed", minimum_value="=0.1"),
            "speed_layer_0": s("float", 30, label="Initial Layer Speed", children={
                "speed_print_layer_0": s("float", 30, "speed_layer_0", label="Initial Layer Print Speed", minimum_value="=0.1"),
                "speed_travel_layer_0": s("float", 60, "speed_layer_0 * speed_travel / speed_print", label="Initial Layer Travel Speed")}),
            "skirt_brim_speed": s("float", 30, "speed_layer_0", label="Skirt/Brim Speed", minimum_value="=0.1"),
            "speed_slowdown_layers": s("int", 2, label="Number of Slower Layers", minimum_value="=0"),
            "speed_equalize_flow_width_factor": s("float", 100.0, label="Flow Equalization Ratio", minimum_value="=0"),
        }},
        "travel": {"type": "category", "label": "Travel", "children": {
            "retraction_enable": s("bool", True, label="Enable Retraction"),
            "retraction_amount": s("float", 6.5, label="Retraction Distance", minimum_value_warning="=-0.0001", maximum_value_warning="=10.0"),
            "retraction_speed": s("float", 25, label="Retraction Speed", minimum_value="=0.0001", children={
                "retraction_retract_speed": s("float", 25, "retraction_speed", label="Retraction Retract Speed"),
                "retraction_prime_speed": s("float", 25, "retraction_speed", label="Retraction Prime Speed")}),
        }},
        "cooling": {"type": "category", "label": "Cooling", "children": {
            "cool_fan_enabled": s("bool", True, label="Enable Print Cooling"),
            "cool_fan_speed": s("float", 100, label="Fan Speed", minimum_value="=0", maximum_value="=100", children={
                "cool_fan_speed_min": s("float", 100, "cool_fan_speed", label="Regular Fan Speed"),
                "cool_fan_speed_max": s("float", 100, "cool_fan_speed", label="Maximum Fan Speed")}),
            "cool_min_temperature": s("float", 200, "material_print_temperature", label="Small Layer Printing Temperature"),
        }},
        "support": {"type": "category", "label": "Support", "children": {
            "support_enable": s("bool", False, label="Generate Support", resolve="=any(extruderValues('support_enable'))", **G),
            "support_type": s("enum", "everywhere", label="Support Placement", options=options([("buildplate", "Touching Buildplate"), ("everywhere", "Everywhere")]),
                              resolve="='everywhere' if 'everywhere' in extruderValues('support_type') else 'buildplate'", enabled="=support_enable", **G),
            "support_infill_sparse_thickness": s("float", 0.1, "resolveOrValue('layer_height')", label="Support Infill Layer Thickness"),
            "support_interface_enable": s("bool", False, label="Enable Support Interface"),
        }},
        "platform_adhesion": {"type": "category", "label": "Build Plate Adhesion", "children": {
            "adhesion_type": s("enum", "brim", "'skirt'", label="Build Plate Adhesion Type", resolve="=min(extruderValues('adhesion_type'), key=('raft', 'brim', 'skirt', 'none').index)",
                               options=options([("skirt", "Skirt"), ("brim", "Brim"), ("raft", "Raft"), ("none", "None")]), **G),
            "raft_speed": s("float", 15, "speed_print / 4", label="Raft Print Speed", children={
                "raft_base_speed": s("float", 15, "0.75 * raft_speed", label="Raft Base Print Speed"),
                "raft_interface_speed": s("float", 15, "raft_speed", label="Raft Middle Print Speed"),
                "raft_surface_speed": s("float", 15, "raft_speed", label="Raft Top Print Speed")}),
            "raft_base_thickness": s("float", 0.36, "resolveOrValue('layer_height_0') * 1.2", label="Raft Base Thickness"),
            "raft_base_line_width": s("float", 0.8, "machine_nozzle_size * 2", label="Raft Base Line Width"),
            "raft_interface_thickness": s("float", 0.3, "resolveOrValue('layer_height') * 1.5", label="Raft Middle Thickness"),
            "raft_interface_line_width": s("float", 0.8, "line_width * 2", label="Raft Middle Line Width"),
            "raft_surface_thickness": s("float", 0.2, "resolveOrValue('layer_height')", label="Raft Top Layer Thickness"),
            "raft_surface_line_width": s("float", 0.4, "line_width", label="Raft Top Line Width"),
        }},
        "dual": {"type": "category", "label": "Dual Extrusion", "children": {
            "prime_tower_enable": s("bool", False, label="Enable Prime Tower", resolve="=(extruders_enabled_count > 1) and any(extruderValues('prime_tower_enable'))", **G),
        }},
        "command_line_settings": {"type": "category", "label": "Command Line Settings", "children": {
            "center_object": s("bool", False, label="Center Object", **G),
        }},
    }
    for cat in settings.values():          # (Cura's own labels, so a search finds what a person reads)
        for k, v in list(cat["children"].items()):
            v["label"] = v["label"] or k
    machine = {"version": 2, "name": "Fixture Printer", "metadata": {
        "type": "machine", "author": "fixture", "manufacturer": "fixture", "setting_version": "22", "has_materials": str(has_materials),
        "has_variants": "True", "preferred_material": "generic_pla", "preferred_variant_name": "0.4mm Nozzle",
        "exclude_materials": ["generic_hips_175"], "machine_extruder_trains": {"0": EXTRUDER}}, "settings": settings}
    extruder = {"version": 2, "name": "Extruder 1", "metadata": {"type": "extruder", "machine": MACHINE, "position": "0", "setting_version": "22"},
                "settings": {"machine_settings": {"type": "category", "label": "Machine", "children": {
                    "extruder_nr": s("extruder", 0, label="Extruder"),
                    "machine_nozzle_size": s("float", 0.4, label="Nozzle Diameter", minimum_value="=0.001"),
                    "material_diameter": s("float", 1.75, label="Diameter", minimum_value="=0.0001"),
                    "machine_extruder_start_code": s("str", "", label="Extruder Start G-Code"),
                    "machine_extruder_end_code": s("str", "", label="Extruder End G-Code")}}}}
    return machine, extruder


def material_xml(adhesion=False, machine_temp=None):
    """a generic PLA (200/60 °C) in Cura's material format; adhesion: it sets the bed adhesion itself; machine_temp: its block for this
    printer sets that print temperature"""
    block = ""
    if machine_temp is not None:
        block = ('<machine><machine_identifier manufacturer="fixture" product="%s" /><setting key="print temperature">%s</setting>'
                 '<hotend id="0.4mm Nozzle"><setting key="retraction amount">0.8</setting></hotend></machine>') % (MACHINE, machine_temp)
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<fdmmaterial xmlns="http://www.ultimaker.com/material" xmlns:cura="http://www.ultimaker.com/cura" version="1.3">'
            '<metadata><name><brand>Generic</brand><material>PLA</material><color>Generic</color></name>'
            '<GUID>0ff92885-617b-4144-a03c-9989872454bc</GUID><version>13</version></metadata>'
            '<properties><density>1.24</density><diameter>1.75</diameter></properties>'
            '<settings><setting key="print temperature">200</setting><setting key="heated bed temperature">60</setting>'
            '<setting key="standby temperature">175</setting><setting key="print cooling">100</setting>'
            '<setting key="shrinkage percentage">0.3</setting>' +
            ('<cura:setting key="adhesion_type">brim</cura:setting>' if adhesion else '') + block +
            '</settings></fdmmaterial>')


def inst(name, kind, definition, values, position=None):
    lines = ["[general]", "version = 4", "name = " + name, "definition = " + definition, "", "[metadata]", "type = " + kind, "setting_version = 22"]
    if position is not None:
        lines.append("position = %d" % position)
    if kind == "quality_changes":
        lines.append("quality_type = normal")
    lines += ["", "[values]"]
    for k, v in values.items():
        lines.append(k + " = " + "\n\t".join(str(v).split("\n")))
    return "\n".join(lines) + "\n"


def stack(name, kind, ids, position=None):
    lines = ["[general]", "version = 4", "name = " + name, "id = " + name, "", "[metadata]", "type = " + kind, "setting_version = 22"]
    if position is not None:
        lines += ["position = %d" % position, "machine = Fixture Printer", "enabled = True"]
    lines += ["", "[containers]"] + ["%d = %s" % (i, c) for i, c in enumerate(ids)]
    return "\n".join(lines) + "\n"


def project(variants=()):
    """the fixture project's bytes, with any of VARIANTS"""
    v = set(variants)
    unknown = v - set(VARIANTS)
    if unknown:
        raise ValueError("unknown fixture variants: " + ", ".join(sorted(unknown)))
    machine, extruder = definitions("RepRap (RepRap)" if "reprap" in v else "RepRap (Marlin/Sprinter)", has_materials="no-materials" not in v)
    start = GCODE_START if "gcode" in v else REPRAP_START if "reprap" in v else START
    files = {}
    files["Cura/%s.def.json" % MACHINE] = json.dumps(machine, indent=1)
    files["Cura/%s.def.json" % EXTRUDER] = json.dumps(extruder, indent=1)
    gqc = {"layer_height_0": "0.2"}
    if "global-in-extruder" not in v:
        gqc.update(adhesion_type="skirt", support_enable="False")
    files["Cura/Fixture Printer.global.cfg"] = stack("Fixture Printer", "machine", [
        "Fixture Printer_user", "fixture_custom", "empty_intent", "fixture_global_standard", "empty_material", "empty_variant", "Fixture Printer_settings", MACHINE])
    files["Cura/Fixture Printer_user.inst.cfg"] = inst("Fixture Printer_user", "user", MACHINE, {})
    files["Cura/fixture_custom.inst.cfg"] = inst("My profile", "quality_changes", MACHINE, gqc)
    files["Cura/fixture_global_standard.inst.cfg"] = inst("Standard", "quality", MACHINE, {"layer_height": "0.2", "top_bottom_thickness": "=layer_height * 4"})
    files["Cura/Fixture Printer_settings.inst.cfg"] = inst("Fixture Printer_settings", "definition_changes", MACHINE, {
        "machine_width": "220", "machine_depth": "215", "machine_height": "245", "machine_start_gcode": start, "machine_end_gcode": END})
    material = "empty_material" if "no-materials" in v else ("generic_pla_175_" + MACHINE if "derived-id" in v else "generic_pla_175")
    files["Cura/Fixture Printer_extruder_0.extruder.cfg"] = stack("Fixture Printer_extruder_0", "extruder_train", [
        "Fixture Printer_extruder_0_user", "fixture_custom_extruder", "empty_intent", "fixture_0.4_PLA_standard", material, "fixture_0.4",
        "Fixture Printer_extruder_0_settings", EXTRUDER], position=0)
    files["Cura/Fixture Printer_extruder_0_user.inst.cfg"] = inst("Fixture Printer_extruder_0_user", "user", MACHINE, {"speed_travel": "180"})
    eqc = {"line_width": "0.42", "speed_print": "120", "speed_wall_x": "150", "infill_sparse_density": "15", "cool_fan_speed_max": "80",
           "cool_min_temperature": "=material_print_temperature - 5"}
    if "first-layer" in v:
        eqc["material_print_temperature_layer_0"] = "215"
    files["Cura/fixture_custom_extruder.inst.cfg"] = inst("My profile", "quality_changes", MACHINE, eqc, position=0)
    quality = {"retraction_amount": "1.2"}
    if "global-in-extruder" in v:
        quality.update(layer_height="0.06", adhesion_type="brim", support_enable="True")
    files["Cura/fixture_0.4_PLA_standard.inst.cfg"] = inst("Standard", "quality", MACHINE, quality)
    files["Cura/fixture_0.4.inst.cfg"] = inst("0.4mm Nozzle", "variant", MACHINE, {"machine_nozzle_size": "0.4", "retraction_prime_speed": "35"})
    files["Cura/Fixture Printer_extruder_0_settings.inst.cfg"] = inst("Fixture Printer_extruder_0_settings", "definition_changes", EXTRUDER,
                                                                      {"material_diameter": "1.75"})
    if "no-materials" not in v:
        files["Cura/generic_pla_175.xml.fdm_material"] = material_xml(adhesion="material-adhesion" in v,
                                                                      machine_temp=205 if "derived-id" in v else None)
    if "two-extruders" in v:
        second = dict(extruder, name="Extruder 2", metadata=dict(extruder["metadata"], position="1"))
        machine["metadata"]["machine_extruder_trains"]["1"] = MACHINE + "_extruder_1"
        files["Cura/%s.def.json" % MACHINE] = json.dumps(machine, indent=1)
        files["Cura/%s_extruder_1.def.json" % MACHINE] = json.dumps(second, indent=1)
        files["Cura/Fixture Printer_extruder_1.extruder.cfg"] = stack("Fixture Printer_extruder_1", "extruder_train", [
            "Fixture Printer_extruder_1_user", "fixture_custom_extruder_1", "empty_intent", "fixture_0.4_PLA_standard", "generic_pla_175", "fixture_0.4",
            "Fixture Printer_extruder_1_settings", MACHINE + "_extruder_1"], position=1)
        files["Cura/Fixture Printer_extruder_1_user.inst.cfg"] = inst("Fixture Printer_extruder_1_user", "user", MACHINE, {})
        files["Cura/fixture_custom_extruder_1.inst.cfg"] = inst("My profile", "quality_changes", MACHINE, {"speed_print": "30"}, position=1)
        files["Cura/Fixture Printer_extruder_1_settings.inst.cfg"] = inst("Fixture Printer_extruder_1_settings", "definition_changes",
                                                                          MACHINE + "_extruder_1", {"material_diameter": "1.75"})
    files["Cura/version.ini"] = "[versions]\ncura_version = 5.9.0\n"
    files["3D/3dmodel.model"] = '<?xml version="1.0" encoding="UTF-8"?><model unit="millimeter" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02"><resources/><build/></model>'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(files):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, 0o600 << 16
            z.writestr(info, files[name])
    return buf.getvalue()


def main(argv=None):
    ap = argparse.ArgumentParser(description="Write a small Cura project for the checks.")
    ap.add_argument("out")
    ap.add_argument("--variant", default="", help="comma separated: " + ", ".join(VARIANTS))
    a = ap.parse_args(argv)
    data = project([x for x in a.variant.split(",") if x])
    with open(a.out, "wb") as f:
        f.write(data)
    print(a.out, len(data), "bytes")


if __name__ == "__main__":
    sys.exit(main())
