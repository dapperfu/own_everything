#!/usr/bin/env python3
"""check_gcode_ready.py (12 Dec) — print-ready G-code, offline: what validate_gcode refuses (each with its plain reason), what finish_gcode fixes
(the placeholder header, the heat-and-wait block before a start macro that takes the temperatures), Cura's stack read in order
(cura_profile.py), the recipe's layer height from the printer's profile, and that the workshop never sends a file that fails.
  python3 v10/study/check_gcode_ready.py      unittest output, exit 0 when all pass"""
import io
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "work"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import print_devices as D  # noqa: E402
import cura_profile  # noqa: E402
import fdm_recipe  # noqa: E402

MACHINE = {"volume": [220, 215, 245], "origin": "corner"}
EXPECT = {"layer": 0.2, "startMacro": "START_PRINT", "startTemps": True}


def gcode(layer=0.2, heat=True, header=None, macro=True, x_far=None, layers=4):
    """a small CuraEngine-like file: its header, the prepend block, the start code, a square per layer"""
    h = header or [";FLAVOR:Marlin", ";TIME:6666", ";Filament used: 0m", ";Layer height: 0.1", ";MINX:2.14748e+06", ";MINY:2.14748e+06",
                   ";MINZ:2.14748e+06", ";MAXX:-2.14748e+06", ";MAXY:-2.14748e+06", ";MAXZ:-2.14748e+06"]
    out = h + ["", ";Generated with Cura_SteamEngine 5.6.0"]
    if heat:
        out += ["M140 S60", "M105", "M190 S60", "M104 S210", "M105", "M109 S210"]
    out += ["M82 ;absolute extrusion mode", "M140 S0", "M104 S0"]
    if macro:
        out += ["START_PRINT EXTRUDER_TEMP=210 BED_TEMP=60"]
    out += ["G28", "G90", "M83", "G1 Z0.3 F600", "G1 X5 Y5 F6000", "G1 X100 Y5 E9 F2400", "G92 E0"]
    out += [";LAYER_COUNT:%d" % layers]
    t = 0.0
    for n in range(layers):
        z = 0.2 + n * layer
        out += [";LAYER:%d" % n, "G0 X50 Y50 Z%.3f" % z, "G1 X%s Y50 E1.5" % (x_far if x_far and n == 2 else 80), "G1 X80 Y80 E1.5",
                "G1 X50 Y80 E1.5", "G1 X50 Y50 E1.5", "G1 E-0.5", "G1 E0.5"]
        t += 12.5
        out.append(";TIME_ELAPSED:%.3f" % t)
    out += ["END_PRINT", ";End of Gcode"]
    return ("\n".join(out) + "\n").encode()


class Ready(unittest.TestCase):
    def refused(self, data, *words, expect=EXPECT):
        with self.assertRaises(ValueError) as e:
            D.validate_gcode(data, MACHINE, expect)
        for w in words:
            self.assertIn(w, str(e.exception))
        return str(e.exception)

    def test_coordinators_findings_all_named(self):
        """the 11 Dec 16:55 file: 0.1 mm layers, heat and wait before START_PRINT, CuraEngine's placeholder header: three reasons, one message"""
        msg = self.refused(gcode(layer=0.1), "placeholders", "0.1 mm layers", "0.2 mm", "M190 S60", "M109 S210", "START_PRINT")
        self.assertIn("Import the printer's Cura profile again", msg)

    def test_finished_file_passes(self):
        g = D.finish_gcode(gcode(), EXPECT)
        D.validate_gcode(g, MACHINE, EXPECT)
        text = g.decode()
        self.assertNotIn("M190", text)
        self.assertNotIn("M109", text)
        self.assertIn(";TIME:50\n", text)
        self.assertIn(";Filament used: 0.024m\n", text)          # (4 layers x 4 x 1.5 mm, retract and prime cancel)
        self.assertIn(";Layer height: 0.2\n", text)
        for line in (";MINX:50.000", ";MAXX:80.000", ";MINY:50.000", ";MAXY:80.000", ";MINZ:0.200", ";MAXZ:0.800"):
            self.assertIn(line + "\n", text)
        self.assertLess(text.index("START_PRINT"), text.index(";LAYER:0"))

    def test_heating_kept_when_the_start_code_does_not_take_temperatures(self):
        g = D.finish_gcode(gcode(macro=False), dict(layer=0.2))
        self.assertIn("M190 S60", g.decode())                    # (a plain start code: the slicer must heat first)
        D.validate_gcode(g, MACHINE, dict(layer=0.2))

    def test_own_heating_before_a_macro_without_temperatures(self):          # (12 Dec, the slicer check: a common Klipper start was refused)
        raw = gcode(heat=False).replace(b"START_PRINT EXTRUDER_TEMP=210 BED_TEMP=60", b"M190 S60\nM109 S210\nPRINT_START")
        expect = dict(layer=0.2, startMacro="PRINT_START", startTemps=True)
        g = D.finish_gcode(raw, expect)
        self.assertIn("M109 S210\nPRINT_START", g.decode())                     # (the profile's own heating stays)
        D.validate_gcode(g, MACHINE, expect)

    def test_each_refusal(self):
        good = D.finish_gcode(gcode(), EXPECT)
        self.refused(good, "0.3 mm", expect=dict(EXPECT, layer=0.3))
        self.refused(D.finish_gcode(gcode(macro=False, heat=False), EXPECT), "start macro START_PRINT is not before the first layer")
        self.refused(D.finish_gcode(gcode(x_far=230), EXPECT), "goes to X 230.0 mm", "220 x 215 x 245")
        self.refused(D.finish_gcode(gcode(), {}), "heats and waits", expect=dict(layer=0.2))     # (the macro line itself takes the temperatures)
        bad_header = D.finish_gcode(gcode(), EXPECT).replace(b";MAXZ:0.800", b";MAXZ:-2.14748e+06")
        self.refused(bad_header, "placeholders")
        self.refused(b"G1 X1 E1\n", "no layered G-code")

    def test_old_fixture_still_measured(self):
        header = b"G90\nM82\n;LAYER:0\nG0 X20 Y50 Z0.2\n"
        m = {"volume": [120, 120, 120], "origin": "corner"}
        D.validate_gcode(header + b"G1 X40 E.5\n", m)
        with self.assertRaises(ValueError):
            D.validate_gcode(header + b"G1 X140 E2\n", m)

    def test_cura_stack_order(self):
        """quality_changes beats quality, user beats quality_changes; the material's temperature reaches the extruder; prepend set off"""
        files = {
            "Cura/P.global.cfg": "[general]\nname = Test printer\n[metadata]\nsetting_version = 22\n[containers]\n0 = P_user\n1 = qc\n2 = empty_intent\n"
                                 "3 = q\n4 = empty_material\n5 = empty_variant\n6 = P_settings\n7 = testdef\n",
            "Cura/P_user.inst.cfg": "[general]\nname=P_user\n[metadata]\ntype = user\n[values]\nspeed_print = 90\n",
            "Cura/qc.inst.cfg": "[general]\nname=Mine\n[metadata]\ntype = quality_changes\n[values]\nlayer_height = 0.16\nspeed_print = 60\n",
            "Cura/q.inst.cfg": "[general]\nname=Standard\n[metadata]\ntype = quality\n[values]\nlayer_height = 0.2\ninfill_sparse_density = 20\n",
            "Cura/P_settings.inst.cfg": "[general]\nname=P_settings\n[metadata]\ntype = definition_changes\n[values]\nmachine_width = 200\n"
                                        "machine_depth = 200\nmachine_height = 180\nmachine_start_gcode = PRINT_START HOTEND={material_print_temperature_layer_0}"
                                        " BED={material_bed_temperature_layer_0}\n",
            "Cura/E.extruder.cfg": "[general]\nname=E\n[metadata]\nposition = 0\n[containers]\n0 = E_user\n1 = empty_qc\n2 = empty_intent\n3 = empty_q\n"
                                   "4 = mat\n5 = noz\n6 = E_settings\n7 = testdef_extruder\n",
            "Cura/noz.inst.cfg": "[general]\nname = 0.6mm Nozzle\n[metadata]\ntype = variant\n[values]\nmachine_nozzle_size = 0.6\n",
            "Cura/mat.xml.fdm_material": '<?xml version="1.0"?><fdmmaterial xmlns="http://www.ultimaker.com/material"><metadata><name><material>PETG'
                                         '</material></name></metadata><properties><diameter>1.75</diameter></properties><settings>'
                                         '<setting key="print temperature">235</setting><setting key="heated bed temperature">80</setting>'
                                         '<machine><machine_identifier manufacturer="x" product="testdef"/><setting key="print temperature">240</setting>'
                                         '<hotend id="0.6mm Nozzle"><setting key="retraction amount">0.9</setting></hotend></machine></settings></fdmmaterial>',
        }
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for k, v in files.items():
                z.writestr(k, v)
        data = buf.getvalue()
        s = cura_profile.summary(zipfile.ZipFile(io.BytesIO(data)))
        self.assertEqual((s["layerHeight"], s["nozzle"], s["volume"], s["startMacro"], s["startTemps"], s["startBedTemps"], s["materials"]),
                         (0.16, 0.6, [200.0, 200.0, 180.0], "PRINT_START", True, True, ["PETG"]))
        folded = zipfile.ZipFile(io.BytesIO(cura_profile.fold(data)))
        names = folded.namelist()
        self.assertNotIn("Cura/qc.inst.cfg", names)
        g = folded.read("Cura/workshop_folded_global.inst.cfg").decode()
        e = folded.read("Cura/workshop_folded_extruder.inst.cfg").decode()
        for line in ("layer_height = 0.16", "speed_print = 90", "infill_sparse_density = 20", "material_print_temp_prepend = False",
                     "material_bed_temp_prepend = False", "type = quality_changes"):
            self.assertIn(line, g)
        for line in ("default_material_print_temperature = 240", "default_material_bed_temperature = 80", "retraction_amount = 0.9",
                     "machine_nozzle_size = 0.6", "position = 0"):
            self.assertIn(line, e)

    def test_recipe_from_the_printer_profile(self):
        self.assertEqual(fdm_recipe.fields("Standard", 0.4, None, {"layerHeight": 0.16, "lineWidth": 0.42})["layer_height"], 0.16)
        self.assertEqual(fdm_recipe.fields("Standard", 0.4, None, {"layerHeight": 0.16, "lineWidth": 0.42})["line_width"], 0.42)
        self.assertEqual(fdm_recipe.fields("Fine detail", 0.4, None, {"layerHeight": 0.2})["layer_height"], 0.14)
        self.assertEqual(fdm_recipe.fields("Standard", 0.4)["layer_height"], 0.2)                       # (no profile: the nozzle, as before)
        self.assertEqual(fdm_recipe.fields("Standard", 0.4, {"layer_height": 0.12}, {"layerHeight": 0.2})["layer_height"], 0.12)

    def test_never_sent_while_it_fails(self):
        import projects as P
        import workshop as W
        import mock_moonraker
        with tempfile.TemporaryDirectory() as tmp:
            original = P.ROOT
            self.addCleanup(setattr, P, "ROOT", original)
            P.ROOT = Path(tmp)
            P.initialize()
            server, mock = mock_moonraker.serve(0)
            self.addCleanup(server.shutdown)
            with P.database() as db:
                W.schema(db)
                W.setup(db, "machine", dict(name="Bench", driver="moonraker", url="127.0.0.1:%d" % server.server_address[1], profiles={"PLA": "x"},
                                            volume=[220, 215, 245], origin="corner", nozzle=0.4, clearance=5, version=0))
                m = W.machines(db)[0]
                for jid, data, expect in (("a" * 24, D.finish_gcode(gcode(layer=0.1), EXPECT), EXPECT), ("b" * 24, gcode(), EXPECT)):
                    W.gfile(jid).write_bytes(data)
                    W.keep_expected(jid, expect)
                    db.execute("INSERT INTO workshop_job VALUES(?,?,?,?,?,?,?,?,?,?,?)", (jid, "p", 1, "s", m["id"], 0, "r", "u", "ready", "", 0))
                    db.commit()
                    r = W.jobrow(db, "p", jid)
                    with self.assertRaises(ValueError):
                        W.dispatch_print(db, "p", r, m, "oe-" + jid + ".gcode", "print")
                self.assertEqual(mock["files"], [], "nothing reached the printer")


if __name__ == "__main__":
    unittest.main()
