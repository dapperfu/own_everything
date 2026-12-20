"""cura_settings.py — every Cura setting of a printer, read from its own Cura project (.3mf): what it is, how Cura works out its value, where
the builder lets a person change it, and whether a value is allowed. Nothing in it is written by hand per printer: the project's flattened
definitions carry each setting's label, type, options, bounds, formulas and place in Cura's settings tree.

  Schema.from_zip(z) / schema(path)  the settings of a project (its machine and first extruder definitions; a path is read once per version)
  evaluate(expr, lookup, helpers)    one of Cura's formulas, by a small evaluator: a .3mf is untrusted input, so only Cura's own constructs
                                     run (no attribute but math.* and a few string methods, no name starting with '_', bounded powers, shifts
                                     and repetitions, a step budget); an unknown name or function raises Unresolvable
  Resolver / resolve(schema, containers, spec)  a value as Cura resolves it (below), with the builder's levels on top
  harvest(schema, containers)        the values of a project's own material as the project set them
  level_of(schema, key)              where a setting is changed: job, material, machine, forced, locked, hidden or printer, and why
  validate(level, key, value, r, limits)  a change checked as Cura checks it, plus the printer's heater limits
  search(level, words, r, material)  Find a setting: Cura's labels, keys and categories
  speed_caps(r, max_flow) / peak_flow(r)  the speeds a material's max volumetric flow allows, and the profile's own highest flow
  api_unsafe(schema)                 the settings the pinned slicer API would work out differently from Cura (written as values by the fold)

How Cura resolves a value (cura/Settings: ExtruderStack, GlobalStack, CuraContainerStack; Uranium SettingFunction), for one extruder:
  - a setting that is not settable per extruder comes from the printer's (global) stack only: its user and custom-profile containers, else
    its 'resolve' formula over the extruder's value, else the rest of the global stack, then the definition;
  - any other setting comes from the extruder's stack (user, custom profile, intent, quality, material, nozzle variant, machine settings,
    its definition), then the global stack;
  - a formula reads other settings the same way; extruderValue(s) read the extruder's own containers first; an error inside a formula gives
    0, as in Cura.
The builder's own levels sit above the project's containers (job, then printer, then material changes); a setting changed at one of them
makes its descendants in Cura's settings tree, and the settings a main field drives, take their formulas again unless they were changed at
that level or above."""

import ast
import json
import math
import operator
import re
import threading
from pathlib import Path

MANUFACTURING = Path(__file__).resolve().parents[1] / "manufacturing"
WRITABLE = ("float", "int", "bool", "enum", "extruder", "optional_extruder")
HIDDEN_TYPES = ("str", "polygon", "polygons", "[int]", "vec3", "extruder", "optional_extruder")
FUNCTION_PROPS = ("value", "enabled", "minimum_value", "maximum_value", "minimum_value_warning", "maximum_value_warning", "resolve",
                  "limit_to_extruder")
RANKS = {"job": 3, "printer": 2, "material": 1}
STEPS = 20000          # nodes one formula may evaluate (Cura's own are under 200)
TOTAL = 3000000        # nodes one resolver may evaluate in all
MAX_LEN = 10000        # the longest list or text a formula may build


class Unresolvable(Exception):
    """a value Cura's formula language cannot give here: an unknown setting or function, a construct outside Cura's own, a cycle, a budget"""


_DATA = {}
_LOCK = threading.Lock()


def data():
    """slicer_settings.json, read once per version of the file"""
    path = MANUFACTURING / "slicer_settings.json"
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        return {}
    if _DATA.get("settings", (None,))[0] != stamp:
        _DATA["settings"] = (stamp, json.loads(path.read_text(encoding="utf-8")))
    return _DATA["settings"][1]


def _engine():
    """the slicer's registry entry settings (slicers.py): the engine's key file and the values its image forces on every slice"""
    try:
        import slicers
        return slicers.get("cura").get("settings") or {}
    except (ImportError, LookupError):
        return {}


def engine_keys():
    """the names of every setting the pinned engine's definitions have (cura_engine_keys.json); empty when the file is missing"""
    name = _engine().get("engineKeys") or "cura_engine_keys.json"
    path = MANUFACTURING / name
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        return frozenset()
    if _DATA.get("keys", (None,))[0] != stamp:
        _DATA["keys"] = (stamp, frozenset(json.loads(path.read_text(encoding="utf-8")).get("keys") or ()))
    return _DATA["keys"][1]


def forced():
    return dict(_engine().get("forced") or {})


# ---- the evaluator

_MATH = {n: getattr(math, n) for n in ("ceil", "floor", "sqrt", "log", "log10", "log2", "exp", "tan", "cos", "sin", "atan", "atan2", "acos", "asin",
                                       "radians", "degrees", "fabs", "hypot", "trunc", "isfinite", "isnan", "copysign")}
_MATH_CONST = {"pi": math.pi, "e": math.e, "inf": math.inf, "tau": math.tau}
_METHODS = ("index", "count", "lower", "upper", "strip", "startswith", "endswith")
_KEYWORDS = ("key", "reverse", "default")
_BIN = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod, ast.Pow: operator.pow, ast.LShift: operator.lshift, ast.RShift: operator.rshift, ast.BitOr: operator.or_,
        ast.BitXor: operator.xor, ast.BitAnd: operator.and_}
_CMP = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
        ast.Is: operator.is_, ast.IsNot: operator.is_not, ast.In: lambda a, b: a in b, ast.NotIn: lambda a, b: a not in b}
_UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg, ast.Not: operator.not_, ast.Invert: operator.invert}
_NODES = (ast.Expression, ast.BoolOp, ast.BinOp, ast.UnaryOp, ast.Compare, ast.IfExp, ast.Call, ast.Name, ast.Constant, ast.List, ast.Tuple,
          ast.Dict, ast.Set, ast.Subscript, ast.Slice, ast.ListComp, ast.GeneratorExp, ast.comprehension, ast.keyword, ast.Attribute, ast.Load,
          ast.Store, ast.And, ast.Or) + tuple(_BIN) + tuple(_CMP) + tuple(_UNARY) + ((ast.Index,) if hasattr(ast, "Index") else ())


def _bounded_len(v):
    if isinstance(v, (str, list, tuple, dict, set)) and len(v) > MAX_LEN:
        raise Unresolvable("a formula builds too long a value")
    return v


def _map(f, *its):
    return _bounded_len(list(map(f, *[list(_bounded_len(list(i))) for i in its])))


def _sorted(it, key=None, reverse=False):
    return sorted(_bounded_len(list(it)), key=key, reverse=reverse)


def _list(it=()):
    return _bounded_len(list(it))


def _power(a, b):
    if isinstance(b, (int, float)) and not isinstance(b, bool) and abs(b) > 64:
        raise Unresolvable("a power too large")
    if isinstance(a, int) and isinstance(b, int) and b > 0 and abs(a).bit_length() * b > 4096:
        raise Unresolvable("a power too large")
    return operator.pow(a, b)


def _round(x, n=None):
    if n is not None and isinstance(n, int) and abs(n) > 64:          # (round(1, -10**9) would build a number of a billion digits)
        raise Unresolvable("a rounding too large")
    return round(x) if n is None else round(x, n)


_FUNCS = {"min": min, "max": max, "round": _round, "int": int, "float": float, "str": str, "bool": bool, "abs": abs, "len": len, "sum": sum,
          "any": any, "all": all, "sorted": _sorted, "list": _list, "map": _map, "pow": _power, "divmod": divmod, "tuple": lambda it=(): tuple(_list(it))}
_SAFE_CALLABLES = set(_FUNCS.values()) | set(_MATH.values())


class _Math:
    """the math module as formulas see it: its safe functions and constants only"""


_PARSED = {}


def _parse(expr):
    """the formula's syntax tree, checked once: only Cura's own constructs, no name, attribute or keyword starting with '_'"""
    got = _PARSED.get(expr)
    if got is not None:
        return got
    if not isinstance(expr, str) or len(expr) > 4000:
        raise Unresolvable("a formula too long to be Cura's")
    try:
        tree = ast.parse(expr.strip(), mode="eval")
    except (SyntaxError, ValueError) as exc:
        raise Unresolvable("not a formula: " + str(exc)[:80]) from exc
    for node in ast.walk(tree):
        if not isinstance(node, _NODES):
            raise Unresolvable("%s is not allowed in a formula" % type(node).__name__)
        if isinstance(node, ast.Name) and node.id.startswith("_"):
            raise Unresolvable("names starting with _ are not allowed")
        if isinstance(node, ast.Attribute):
            if node.attr.startswith("_") or not ((isinstance(node.value, ast.Name) and node.value.id == "math" and
                                                  (node.attr in _MATH or node.attr in _MATH_CONST)) or node.attr in _METHODS):
                raise Unresolvable("the attribute %s is not allowed" % node.attr)
        if isinstance(node, ast.keyword) and (node.arg is None or node.arg not in _KEYWORDS):
            raise Unresolvable("the keyword %s is not allowed" % node.arg)
        if isinstance(node, ast.Constant) and isinstance(node.value, (bytes, complex)) or isinstance(node, ast.Constant) and node.value is Ellipsis:
            raise Unresolvable("this constant is not allowed")
        if isinstance(node, ast.comprehension):
            targets = node.target.elts if isinstance(node.target, ast.Tuple) else [node.target]
            if getattr(node, "is_async", 0) or not all(isinstance(t, ast.Name) for t in targets):
                raise Unresolvable("only simple loop names are allowed")
    if len(_PARSED) > 20000:
        _PARSED.clear()
    _PARSED[expr] = tree
    return tree


def names_in(expr):
    """the settings a formula reads: its free names, and the keys named as text to extruderValue(s), resolveOrValue and the like (Uranium
    treats a quoted name as a setting key too)"""
    try:
        tree = _parse(expr)
    except Unresolvable:
        return set()
    bound = {n.id for c in ast.walk(tree) if isinstance(c, ast.comprehension) for n in ast.walk(c.target) if isinstance(n, ast.Name)}
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id not in bound and node.id not in _FUNCS and node.id not in HELPERS \
                and node.id not in ("math", "True", "False", "None"):
            out.add(node.id)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in HELPERS:
            for a in node.args:
                if isinstance(a, ast.Constant) and isinstance(a.value, str):
                    out.add(a.value)
    return out


HELPERS = ("extruderValue", "extruderValues", "resolveOrValue", "defaultExtruderPosition", "anyExtruderWithMaterial", "anyExtruderNrWithOrDefault",
           "valueFromContainer", "extruderValueFromContainer")


class _Budget:
    def __init__(self, steps, shared=None):
        self.steps, self.shared = steps, shared

    def take(self):
        self.steps -= 1
        if self.steps < 0:
            raise Unresolvable("a formula that takes too long")
        if self.shared is not None:
            self.shared[0] -= 1
            if self.shared[0] < 0:
                raise Unresolvable("the project's formulas take too long")


def evaluate(expr, lookup, helpers=None, zero_on_error=False, budget=None):
    """one of Cura's formulas (the text after '='). lookup(name) gives a setting's value (raising Unresolvable or KeyError for one it does
    not know); helpers are Cura's own functions (extruderValue...). With zero_on_error a runtime error gives 0, as Cura's SettingFunction
    does; without, it raises Unresolvable."""
    tree = _parse(expr)
    funcs = dict(_FUNCS, **(helpers or {}))
    b = budget or _Budget(STEPS)

    def name(n, scope):
        if n in scope:
            return scope[n]
        if n in funcs:
            return funcs[n]
        if n == "math":
            return _Math
        try:
            return lookup(n)
        except KeyError as exc:
            raise Unresolvable("unknown name " + n) from exc

    def ev(node, scope):
        b.take()
        t = type(node)
        if t is ast.Expression:
            return ev(node.body, scope)
        if t is ast.Constant:
            return node.value
        if t is ast.Name:
            return name(node.id, scope)
        if t is ast.BoolOp:
            last = None
            for v in node.values:
                last = ev(v, scope)
                if (t is ast.BoolOp and isinstance(node.op, ast.And) and not last) or (isinstance(node.op, ast.Or) and last):
                    return last
            return last
        if t is ast.BinOp:
            a, c = ev(node.left, scope), ev(node.right, scope)
            op = type(node.op)
            if op is ast.Pow:
                return _power(a, c)
            if op is ast.LShift and isinstance(c, int) and (c > 64 or (isinstance(a, int) and abs(a).bit_length() + c > 4096)):
                raise Unresolvable("a shift too large")
            if op is ast.Mult:
                for s, n in ((a, c), (c, a)):
                    if isinstance(s, (str, list, tuple)) and isinstance(n, int) and len(s) * max(n, 0) > MAX_LEN:
                        raise Unresolvable("a formula builds too long a value")
            return _bounded_len(_BIN[op](a, c))
        if t is ast.UnaryOp:
            return _UNARY[type(node.op)](ev(node.operand, scope))
        if t is ast.Compare:
            left = ev(node.left, scope)
            for op, right_node in zip(node.ops, node.comparators):
                right = ev(right_node, scope)
                if not _CMP[type(op)](left, right):
                    return False
                left = right
            return True
        if t is ast.IfExp:
            return ev(node.body, scope) if ev(node.test, scope) else ev(node.orelse, scope)
        if t is ast.Call:
            f = ev(node.func, scope)
            if not callable(f) or not (f in _SAFE_CALLABLES or any(f is h for h in funcs.values()) or
                                       getattr(f, "__name__", "") in _METHODS and _bound_ok(f)):
                raise Unresolvable("this function is not allowed")
            args = [ev(a, scope) for a in node.args]
            kw = {k.arg: ev(k.value, scope) for k in node.keywords}
            return _bounded_len(f(*args, **kw))
        if t is ast.Attribute:
            if isinstance(node.value, ast.Name) and node.value.id == "math" and "math" not in scope:
                return _MATH.get(node.attr, _MATH_CONST.get(node.attr))
            obj = ev(node.value, scope)
            if not isinstance(obj, (str, list, tuple)):
                raise Unresolvable("a method of this value is not allowed")
            return getattr(obj, node.attr)
        if t is ast.List:
            return _bounded_len([ev(e, scope) for e in node.elts])
        if t is ast.Tuple:
            return tuple(ev(e, scope) for e in node.elts)
        if t is ast.Set:
            return {ev(e, scope) for e in node.elts}
        if t is ast.Dict:
            return {ev(k, scope): ev(v, scope) for k, v in zip(node.keys, node.values)}
        if t is ast.Subscript:
            target = ev(node.value, scope)
            index = node.slice.value if hasattr(ast, "Index") and isinstance(node.slice, ast.Index) else node.slice
            return target[ev(index, scope)]
        if t is ast.Slice:
            return slice(*(ev(x, scope) if x is not None else None for x in (node.lower, node.upper, node.step)))
        if t in (ast.ListComp, ast.GeneratorExp):
            out = []

            def walk(i, sc):
                if i == len(node.generators):
                    out.append(ev(node.elt, sc))
                    _bounded_len(out)
                    return
                g = node.generators[i]
                for item in list(ev(g.iter, sc)):
                    b.take()
                    inner = dict(sc)
                    _bind(g.target, item, inner)
                    if all(ev(c, inner) for c in g.ifs):
                        walk(i + 1, inner)
            walk(0, scope)
            return out
        raise Unresolvable("%s is not allowed in a formula" % t.__name__)

    try:
        return ev(tree, {})
    except Unresolvable:
        raise
    except RecursionError as exc:
        raise Unresolvable("a formula nested too deep") from exc
    except (TypeError, ValueError, ZeroDivisionError, IndexError, KeyError, OverflowError, AttributeError) as exc:
        if zero_on_error:
            return 0
        raise Unresolvable("the formula fails: " + str(exc)[:80]) from exc


def _bound_ok(f):
    return isinstance(getattr(f, "__self__", None), (str, list, tuple))


def _bind(target, item, scope):
    if isinstance(target, ast.Name):
        scope[target.id] = item
    else:
        items = list(item)
        if len(items) != len(target.elts):
            raise ValueError("cannot unpack")
        for t, v in zip(target.elts, items):
            _bind(t, v, scope)


# ---- the schema


def _literal(text):
    try:
        return True, ast.literal_eval(text.strip())
    except (ValueError, SyntaxError, TypeError, MemoryError, RecursionError):
        return False, None


def _options(raw):
    """a setting's options as [(key, label)]: a dict in a definition, or Uranium's 'OrderedDict([...])' text in a flattened project"""
    if isinstance(raw, dict):
        return [(str(k), str(v)) for k, v in raw.items()]
    if isinstance(raw, str) and raw.strip():
        try:
            tree = ast.parse(raw.strip(), mode="eval").body
        except SyntaxError:
            return []
        if isinstance(tree, ast.Call) and tree.args:
            tree = tree.args[0]
        if isinstance(tree, (ast.List, ast.Tuple)):
            out = []
            for el in tree.elts:
                if isinstance(el, ast.Tuple) and len(el.elts) == 2 and all(isinstance(x, ast.Constant) for x in el.elts):
                    out.append((str(el.elts[0].value), str(el.elts[1].value)))
            return out
        if isinstance(tree, ast.Dict):
            return [(str(k.value), str(v.value)) for k, v in zip(tree.keys, tree.values)
                    if isinstance(k, ast.Constant) and isinstance(v, ast.Constant)]
    return []


def _truthy(v, default=True):
    if v is None:
        return default
    if isinstance(v, bool):
        return v
    return str(v).strip().lower() not in ("false", "0", "no", "")


def convert(kind, raw):
    """a setting's text as Cura's types read it (Uranium's toFloatConversion and toIntConversion: a value that does not read is 0; '200'
    stays a whole number, as in Cura); a value that is already typed is kept"""
    if not isinstance(raw, str):
        if kind == "bool" and not isinstance(raw, bool) and isinstance(raw, (int, float)):
            return bool(raw)
        return raw
    text = raw.strip()
    if kind in ("float", "int", "extruder", "optional_extruder"):
        text = re.sub(r"(?<![.\w\d])0+(\d+)", r"\1", text.replace(",", ".")) if kind == "float" else text
        ok, v = _literal(text)
        return v if ok and isinstance(v, (int, float)) and not isinstance(v, bool) else 0
    if kind == "bool":
        return text.lower() in ("true", "yes", "1", "on")
    if kind in ("polygon", "polygons", "[int]"):
        if len(text) > MAX_LEN:
            return text
        ok, v = _literal(text)
        return v if ok else text
    return raw


class Formula(str):
    """a formula's text (after '=') where a value could stand"""


def raw_of(kind, raw):
    """a container's or level's raw value: a Formula for '=...' text, else the typed value"""
    if isinstance(raw, str) and raw.strip().startswith("="):
        return Formula(raw.strip()[1:])
    return convert(kind, raw)


class Schema:
    """the settings of one project: its machine definition, with its first extruder's definition over it"""

    def __init__(self, machine, extruder=None):
        self.info, self.order, self.ext, self.category_labels = {}, [], {}, {}
        self.metadata = dict((machine or {}).get("metadata") or {})
        self.name = str((machine or {}).get("name") or "")
        merged = json.loads(json.dumps((machine or {}).get("settings") or {}))
        _merge(merged, json.loads(json.dumps((extruder or {}).get("settings") or {})))
        self._walk(merged, None, None)
        for key, node in _flat((extruder or {}).get("settings") or {}):
            self.ext[key] = self._props(node)
            info = self.info.get(key)
            if info is not None:          # (Cura reads a setting's properties from the extruder's definition first)
                info.update({k: v for k, v in self._props(node).items() if v is not None and k not in ("value", "default")})
                if "settable_per_extruder" in node:
                    info["per_extruder"] = _truthy(node.get("settable_per_extruder"), True)
        self.index = {k: i for i, k in enumerate(self.order)}
        self._cache = {}

    def _props(self, node):
        out = {}
        kind = str(node.get("type") or "")
        for p in FUNCTION_PROPS:
            v = node.get(p)
            if v is None:
                out[p] = None
            elif isinstance(v, str):
                s = v.strip()
                if s.startswith("="):
                    out[p] = Formula(s[1:])
                elif p == "value":
                    out[p] = Formula(s)          # (in a definition file a value is always a formula)
                else:
                    ok, lit = _literal(s)
                    out[p] = lit if ok else Formula(s)
            else:
                out[p] = v
        out["default"] = convert(kind, node.get("default_value")) if "default_value" in node else None
        return out

    def _walk(self, node, parent, category):
        for key, v in node.items():
            if not isinstance(v, dict):
                continue
            if v.get("type") == "category":
                self.category_labels[key] = str(v.get("label") or key)
                self._walk(v.get("children") or {}, None, key)
                continue
            if "type" not in v or key in self.info:
                continue
            info = dict(self._props(v), label=str(v.get("label") or key), unit=str(v.get("unit") or ""), type=str(v.get("type")),
                        options=_options(v.get("options")), category=category, parent=parent, children=[],
                        per_extruder=_truthy(v.get("settable_per_extruder"), True), per_mesh=_truthy(v.get("settable_per_mesh"), True))
            self.info[key] = info
            self.order.append(key)
            if parent:
                self.info[parent]["children"].append(key)
            if isinstance(v.get("children"), dict):
                self._walk(v["children"], key, category)

    @classmethod
    def from_defs(cls, machine, extruder=None):
        return cls(machine, extruder)

    @classmethod
    def from_zip(cls, z, extruder_definition=None):
        """the schema of a Cura project: its machine definition and its first extruder's (the one its first extruder stack names, else the one
        whose metadata says position 0)"""
        machine, extruders = None, []
        for n in sorted(z.namelist()):
            if n.startswith("Cura/") and n.endswith(".def.json"):
                try:
                    d = json.loads(z.read(n))
                except ValueError as exc:
                    raise ValueError("This Cura project's settings could not be read: export it again from Cura as a 3MF project.") from exc
                kind = (d.get("metadata") or {}).get("type")
                if kind == "machine" and machine is None:
                    machine = d
                elif kind == "extruder":
                    extruders.append((n[5:-9], d))
        if machine is None:
            raise ValueError("This Cura project has no printer definition: export it again from Cura as a 3MF project.")
        pick = next((d for i, d in extruders if extruder_definition and i == extruder_definition), None)
        pick = pick or next((d for _, d in extruders if str((d.get("metadata") or {}).get("position")) == "0"), None)
        pick = pick or (extruders[0][1] if extruders else None)
        return cls(machine, pick)

    # a setting's facts
    def has(self, key):
        return key in self.info

    def get(self, key):
        info = self.info.get(key)
        if info is None:
            raise KeyError(key)
        return info

    def label(self, key):
        return self.info[key]["label"] if key in self.info else key

    def kind(self, key):
        return self.info[key]["type"] if key in self.info else ""

    def unit(self, key):
        return self.info[key]["unit"] if key in self.info else ""

    def category(self, key):
        return self.info[key]["category"] if key in self.info else None

    def per_extruder(self, key):
        return self.info[key]["per_extruder"] if key in self.info else True

    def typed(self, key, raw):
        """a value of this setting as Cura's type reads it ('=...' text stays a formula's text)"""
        if isinstance(raw, str) and raw.strip().startswith("="):
            return raw.strip()
        return convert(self.kind(key), raw)

    def ancestors(self, key):
        out, p = [], self.info.get(key, {}).get("parent")
        while p:
            out.append(p)
            p = self.info[p]["parent"]
        return out

    def descendants(self, key):
        out, todo = [], list(self.info.get(key, {}).get("children") or [])
        while todo:
            k = todo.pop(0)
            out.append(k)
            todo.extend(self.info[k]["children"])
        return out

    def formula_names(self, key):
        """the settings the definition's value and resolve formulas of a setting read"""
        c = self._cache.setdefault("names", {})
        if key not in c:
            info = self.info.get(key, {})
            out = set()
            for src in (info, self.ext.get(key) or {}):
                for p in ("value", "resolve"):
                    if isinstance(src.get(p), Formula):
                        out |= names_in(src[p])
            c[key] = out
        return c[key]

    def material_keys(self):
        c = self._cache
        if "material" not in c:
            mk = (data().get("materialKeys") or {})
            cats, keys, nots = set(mk.get("categories") or []), set(mk.get("keys") or []), set(mk.get("not") or [])
            c["material"] = frozenset(k for k in self.order if (self.info[k]["category"] in cats or k in keys) and k not in nots)
        return c["material"]

    def job_keys(self):
        """the settings the printer's page sets per project, with their ancestors and descendants (the descendants of line width stay the
        printer's: its per-feature widths are tuned there)"""
        c = self._cache
        if "job" not in c:
            d = data()
            free = set(d.get("jobFree") or [])
            own = set()
            for f in d.get("job") or []:
                own |= set(f.get("drives") or [f["key"]])
            out = set(k for k in own if k in self.info)
            for k in list(out):
                out |= set(self.ancestors(k))
                if k not in free:
                    out |= set(self.descendants(k))
            c["job"] = frozenset(out)
        return c["job"]

    def level_of(self, key):
        return level_of(self, key)


def _flat(node):
    for k, v in node.items():
        if isinstance(v, dict):
            if v.get("type") and v.get("type") != "category":
                yield k, v
            if isinstance(v.get("children"), dict):
                yield from _flat(v["children"])


def _merge(a, b):
    """the slicer API's own merge of the extruder definition into the machine's (machine values kept, extruder-only settings appended): the
    order it resolves formulas in"""
    for k, v in b.items():
        if k in a:
            if isinstance(a[k], dict) and isinstance(v, dict):
                _merge(a[k], v)
        else:
            a[k] = v
    return a


_SCHEMAS = {}


def schema(source):
    """the schema of a Cura project: a path (read once per version of the file), the archive's bytes, or an open ZipFile"""
    import io
    import zipfile
    if isinstance(source, zipfile.ZipFile):
        return Schema.from_zip(source)
    if isinstance(source, (bytes, bytearray)):
        with zipfile.ZipFile(io.BytesIO(bytes(source))) as z:
            return Schema.from_zip(z)
    path = Path(source)
    st = path.stat()
    key = (str(path), st.st_mtime_ns, st.st_size)
    with _LOCK:
        if key not in _SCHEMAS:
            if len(_SCHEMAS) > 8:
                _SCHEMAS.clear()
            with zipfile.ZipFile(path) as z:
                _SCHEMAS[key] = Schema.from_zip(z)
        return _SCHEMAS[key]


# ---- the resolver

_MISSING = object()


class Resolver:
    """values as Cura resolves them for one extruder. ext and glob are the extruder's and the printer's containers, highest first, as
    (kind, {key: raw}) without their definitions (the schema has them); user is the builder's levels, highest first, as (rank, {key: value});
    follow maps a setting to the rank at and above which a user value still counts, below which it, like any container's, gives way to its
    definition's formula."""

    def __init__(self, schema_, ext=(), glob=(), user=(), follow=None, spec=None, base=None):
        self.schema = schema_
        self.ext, self.glob = [(k, dict(v)) for k, v in ext], [(k, dict(v)) for k, v in glob]
        self.user = sorted(((r, dict(v)) for r, v in user if v), key=lambda x: -x[0])
        self.follow = dict(follow or {})
        self.spec, self.base = spec, base
        self._memo, self._active, self._resolving = {}, set(), set()
        self._current = []
        self.reads = {}
        self._total = [TOTAL]
        self._parts = (ext, glob, user, follow)

    # raw lookups: where a value comes from, before any formula is worked out
    def _user(self, key, floor):
        for rank, vals in self.user:
            if rank >= floor and key in vals and vals[key] is not None:
                return raw_of(self.schema.kind(key), vals[key]), ("user", rank)
        return _MISSING, None

    def _definition(self, key, which):
        src = self.schema.ext.get(key) if which == "extruder" else self.schema.info.get(key)
        if src is None:
            return _MISSING, None
        v = src.get("value")
        return (v if v is not None else src.get("default")), ("definition", which)

    def raw_global(self, key):
        """the global stack's own raw value (GlobalStack.getRawProperty): the builder's levels for a setting not settable per extruder, its
        containers, its definition"""
        if not self.schema.has(key):
            raise KeyError(key)
        f = self.follow.get(key)
        if not self.schema.per_extruder(key):
            v, src = self._user(key, f or 0)
            if v is not _MISSING:
                return v, src
        if f is None:
            for kind, vals in self.glob:
                if key in vals:
                    return raw_of(self.schema.kind(key), vals[key]), ("global", kind)
        return self._definition(key, "machine")

    def raw_extruder(self, key):
        """the extruder stack's raw value (ExtruderStack.getRawProperty): the builder's levels for a setting settable per extruder, its
        containers, its definition, then the global stack's"""
        if not self.schema.has(key):
            raise KeyError(key)
        f = self.follow.get(key)
        if self.schema.per_extruder(key):
            v, src = self._user(key, f or 0)
            if v is not _MISSING:
                return v, src
        if f is None:
            for kind, vals in self.ext:
                if key in vals:
                    return raw_of(self.schema.kind(key), vals[key]), ("extruder", kind)
        if key in self.schema.ext:
            return self._definition(key, "extruder")
        return self.raw_global(key)

    def _global_user_value(self, key):
        """CuraContainerStack.hasUserValue for the global stack: its user or custom-profile container (or a builder level) holds the setting"""
        f = self.follow.get(key)
        if not self.schema.per_extruder(key) and self._user(key, f or 0)[0] is not _MISSING:
            return True
        return f is None and any(key in vals for kind, vals in self.glob if kind in ("user", "quality_changes"))

    # values
    def _guard(self, token):
        if token in self._active:
            raise Unresolvable("the settings' formulas go round in a circle at " + token[1])
        self._active.add(token)

    def _memoised(self, token, work):
        if token in self._memo:
            got = self._memo[token]
            if isinstance(got, Unresolvable):
                raise got
            return got
        self._guard(token)
        self._current.append(token[1])
        try:
            got = work()
        except RecursionError as exc:          # (a chain of formulas deeper than Cura's own: the slicer works it out)
            self._memo[token] = Unresolvable("formulas nested too deep at " + token[1])
            raise self._memo[token] from exc
        except Unresolvable as exc:
            self._memo[token] = exc
            raise
        finally:
            self._current.pop()
            self._active.discard(token)
        self._memo[token] = got
        return got

    def _read(self, key):
        if self._current:
            self.reads.setdefault(self._current[-1], set()).add(key)

    def value(self, key):
        """a setting's value as the engine gets it (ExtruderStack.getProperty for the one extruder)"""
        if not self.schema.has(key):
            raise KeyError(key)
        return self._e(key)

    def value_global(self, key):
        """a setting's value in the printer's (global) stack, as resolveOrValue reads it"""
        if not self.schema.has(key):
            raise KeyError(key)
        return self._g(key)

    def _e(self, key):
        if not self.schema.per_extruder(key):
            return self._g(key)
        return self._memoised(("e", key), lambda: self._work(key, self.raw_extruder(key)[0], "e"))

    def _g(self, key):
        guarded = key in self._resolving
        return self._memoised(("g!" if guarded else "g", key), lambda: self._global_work(key, guarded))

    def _global_work(self, key, guarded):
        info = self.schema.get(key)
        res = info.get("resolve")
        if res is not None and not guarded and not self._global_user_value(key):
            self._resolving.add(key)
            try:
                got = self._formula(key, res, "g") if isinstance(res, Formula) else res
            finally:
                self._resolving.discard(key)
            if got is not None:
                return got
        lim = info.get("limit_to_extruder")
        if lim is not None and info["per_extruder"]:          # (GlobalStack: a setting limited to an extruder the printer has is that extruder's)
            n = self._formula(key, lim, "g") if isinstance(lim, Formula) else lim
            if str(n).strip() == "0":
                return self._e(key)
        return self._work(key, self.raw_global(key)[0], "g")

    def _raw_extruder_value(self, key):
        """the extruder's raw value worked out in its own stack (getRawProperty, then the formula with the extruder as context): what
        extruderValue(s) give. For a setting settable per extruder that is its value; for a global one the extruder's own containers come
        first (a per-material quality can set one there, and Cura's resolve reads it)."""
        if not self.schema.has(key):
            raise KeyError(key)
        if self.schema.per_extruder(key):
            return self._e(key)
        return self._memoised(("r", key), lambda: self._work(key, self.raw_extruder(key)[0], "e"))

    def _work(self, key, raw, ctx):
        if raw is _MISSING:
            raise Unresolvable("no value for " + key)
        if isinstance(raw, Formula):
            return self._formula(key, raw, ctx)
        return raw

    def _helpers(self, ctx):
        def known(k):
            if not isinstance(k, str) or not self.schema.has(k):
                raise Unresolvable("unknown setting %s" % str(k)[:60])
            self._read(k)
            return k

        def ext_value(_i, k, *_):
            v = self._raw_extruder_value(known(k))
            return v.lower() if isinstance(v, str) else v

        def ext_values(k, *_):
            return [self._raw_extruder_value(known(k))]

        def resolved(k, *_):
            return self._g(known(k))

        def with_or_default(k, *_):
            return "0" if self._raw_extruder_value(known(k)) else None

        def from_container(k, *_):
            return self._g(known(k))

        def ext_from_container(_i, k, *_):
            return self._e(known(k))

        return dict(extruderValue=ext_value, extruderValues=ext_values, resolveOrValue=resolved, defaultExtruderPosition=lambda: "0",
                    anyExtruderWithMaterial=lambda *_: "0", anyExtruderNrWithOrDefault=with_or_default, valueFromContainer=from_container,
                    extruderValueFromContainer=ext_from_container)

    def _formula(self, key, expr, ctx):
        def lookup(n):
            if not self.schema.has(n):
                raise KeyError(n)
            self._read(n)
            return self._e(n) if ctx == "e" else self._g(n)
        return evaluate(expr, lookup, self._helpers(ctx), zero_on_error=True, budget=_Budget(STEPS, self._total))

    def prop(self, key, name):
        """a property of a setting (minimum_value, maximum_value, their warnings, enabled) worked out in the stack it lives in; None when it
        has none"""
        info = self.schema.get(key)
        v = info.get(name)
        if v is None and key in self.schema.ext:
            v = self.schema.ext[key].get(name)
        if not isinstance(v, Formula):
            return v
        return self._formula(key, v, "e" if info["per_extruder"] else "g")

    def source(self, key):
        """where a setting's value comes from: ('user', rank), (stack, container kind), ('definition', which) or ('resolve', the extruder
        source the resolve read)"""
        if not self.schema.per_extruder(key):
            res = self.schema.get(key).get("resolve")
            if res is not None and not self._global_user_value(key):
                return ("resolve",) + tuple(self.raw_extruder(key)[1] or ())
            return self.raw_global(key)[1]
        return self.raw_extruder(key)[1]

    def changed(self, level, changes):
        """the same resolution with these changes at a builder level ('job', 'printer' or 'material'): None in changes clears a key"""
        rank = RANKS[level]
        user = []
        found = False
        for r, vals in self.user:
            if r == rank:
                vals = dict(vals)
                found = True
                for k, v in changes.items():
                    vals.pop(k, None) if v is None else vals.__setitem__(k, v)
            user.append((r, vals))
        if not found:
            user.append((rank, {k: v for k, v in changes.items() if v is not None}))
        ext, glob, _, _ = self._parts
        base = self.base if self.base is not None else self if not self.user else Resolver(self.schema, ext, glob)
        return Resolver(self.schema, ext, glob, user, _follow(self.schema, base, user), spec=self.spec, base=base)

    def dependents(self, keys):
        """every setting whose value read one of these, directly or through others (worked out on the values already resolved)"""
        back = {}
        for k, rs in self.reads.items():
            for r in rs:
                back.setdefault(r, set()).add(k)
        out, todo = set(), list(keys)
        while todo:
            k = todo.pop()
            for d in back.get(k, ()):
                if d not in out:
                    out.add(d)
                    todo.append(d)
        return out

    def all_values(self):
        """every setting's value ({key: value}, Unresolvable ones left out), which also records what each read"""
        out = {}
        for k in self.schema.order:
            try:
                out[k] = self.value(k)
            except (Unresolvable, KeyError):
                pass
        return out


def _strip(values, keys):
    return {k: v for k, v in values.items() if k not in keys}


def _differs(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return bool(a) != bool(b) if isinstance(a, bool) and isinstance(b, bool) else a != b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) > 1e-9 * max(1.0, abs(a), abs(b))
    return a != b


def _drives():
    out = {}
    for f in data().get("material") or []:
        if f.get("drives"):
            out[f["edit"]] = list(f["drives"])
    for g in (data().get("panel") or {}).get("groups") or []:          # (19 Dec: the printer page's More settings, e.g. its Printing temperature)
        for f in g["rows"]:
            for d in f.get("drives") or []:
                if d not in out.setdefault(f["key"], []):
                    out[f["key"]].append(d)
    return out


def panel_keys():
    """(19 Dec) the settings the printer page's More settings sets per project (slicer_settings.json panel): also those that live at a
    material or at the printer (a project's own value goes over theirs)"""
    return frozenset(f["key"] for g in (data().get("panel") or {}).get("groups") or [] for f in g["rows"])


def _follow(schema_, base, user):
    """the settings that take their definition's formula again: the descendants of a setting changed at a builder level (a job value only
    when it differs from the project's own), and the settings a main field drives, each from the highest level that changed an ancestor;
    a setting changed itself at that level or above keeps its own value"""
    seeds = {}
    for rank, vals in user:
        for k, v in vals.items():
            if v is None or not schema_.has(k):
                continue
            if rank == RANKS["job"]:
                try:
                    if not _differs(v, base.value(k)):
                        continue
                except (Unresolvable, KeyError):
                    pass
            seeds[k] = max(seeds.get(k, 0), rank)
    drives = _drives()
    follow = {}
    for k, rank in seeds.items():
        for d in schema_.descendants(k) + [x for x in drives.get(k, []) if schema_.has(x)]:
            if seeds.get(d, 0) >= rank:
                continue
            follow[d] = max(follow.get(d, 0), rank)
    return follow


def strip_keys(schema_):
    """the material settings the fold takes out of a project's user, custom-profile, intent and quality containers (a material's own sit at
    Cura's material slot): every one settable per extruder, and the global ones that Cura resolves from the extruder (the others would be
    lost there, so they stay)"""
    mk = schema_.material_keys()
    return frozenset(k for k in mk if schema_.per_extruder(k) or schema_.get(k).get("resolve") is not None)


STRIPPED = ("user", "quality_changes", "intent", "quality")


def _layers(cont, which):
    return [(c["kind"], c.get("values") or {}) for c in cont.get(which) or [] if c.get("kind") != "definition"]


def resolve(schema_, cont, spec=None, caps=None):
    """Cura's resolution of a project (cura_profile.containers) with the builder's levels on top (spec as cura_profile.fold_job takes it:
    material {type, values, changes}, printer {key: value}, job {key: value}). With a material, the material settings leave the project's
    user, custom-profile, intent and quality containers and its values sit at Cura's material slot, so another material's tuned values never
    reach a slice. Without a spec: the project as it is."""
    ext, glob = _layers(cont, "extruder"), _layers(cont, "global")
    if spec is None:
        return Resolver(schema_, ext, glob)
    base = Resolver(schema_, ext, glob)
    material = spec.get("material")
    if material is not None:
        gone = strip_keys(schema_)
        values = {k: v for k, v in (material.get("values") or {}).items() if k != "material_diameter"}
        ext = [(k, values) if k == "material" else (k, _strip(v, gone) if k in STRIPPED else v) for k, v in ext]
        if not any(k == "material" for k, _ in ext):
            at = next((i for i, (k, _) in enumerate(ext) if k in ("variant", "definition_changes")), len(ext))
            ext.insert(at, ("material", values))
        glob = [(k, _strip(v, gone) if k in STRIPPED else v) for k, v in glob]
    keep = lambda d: {k: v for k, v in (d or {}).items() if schema_.has(k) and v is not None}
    user = [(4, keep(caps)), (RANKS["job"], keep(spec.get("job"))), (RANKS["printer"], keep(spec.get("printer"))),
            (RANKS["material"], keep((material or {}).get("changes")))]
    user = [(r, v) for r, v in user if v]
    return Resolver(schema_, ext, glob, user, _follow(schema_, base, user), spec=spec, base=base)


def harvest(schema_, cont):
    """a project's own material as the project set it: each material setting that its user, custom-profile, intent or quality containers or
    its material file set (the one Cura uses), and every other value of its material file for this printer; formulas stay formulas"""
    r = Resolver(schema_, _layers(cont, "extruder"), _layers(cont, "global"))
    gone = strip_keys(schema_)
    mat = next((c.get("values") or {} for c in cont.get("extruder") or [] if c.get("kind") == "material"), {})
    out = {k: schema_.typed(k, v) for k, v in mat.items() if schema_.has(k) and k != "material_diameter"}
    stacks = {"extruder": dict(_layers(cont, "extruder")), "global": dict(_layers(cont, "global"))}
    for k in sorted(gone):
        try:
            src = r.source(k) or ()
        except (KeyError, Unresolvable):
            continue
        if src and src[0] == "resolve":
            src = src[1:]
        if len(src) == 2 and src[0] in stacks and src[1] in STRIPPED + ("material",):
            raw = stacks[src[0]].get(src[1], {}).get(k)
            if raw is not None:
                out[k] = schema_.typed(k, raw)
    return out


# ---- where each setting lives


def level_of(schema_, key):
    """where a setting is changed, and why it is not changed elsewhere: ('job', why) set per project on the printer's page, ('material', why)
    per material, ('machine', why) from the .3mf, ('forced', why) set by the slicer on every slice, ('locked', why) held by the builder,
    ('hidden', '') not shown (not one the pinned engine reads, Cura's command-line and dual-extrusion settings, settings of a type a person
    does not edit here), ('printer', '') the printer's own"""
    d = data()
    why = d.get("why") or {}
    if not schema_.has(key):
        builder = {f["edit"] for f in d.get("material") or [] if f.get("builder")}
        return ("material", why.get("material", "")) if key in builder else ("hidden", "")
    cat = schema_.category(key)
    locked = d.get("locked") or {}
    keys = engine_keys()
    if (cat in locked and locked[cat] is None) or schema_.kind(key) in HIDDEN_TYPES or (keys and key not in keys):
        return "hidden", ""
    if key in forced():
        return "forced", why.get("forced", "")
    if cat in locked:
        return "machine", locked[cat]
    if key in (d.get("lockedKeys") or {}):
        return "locked", d["lockedKeys"][key]
    if key in schema_.job_keys():
        return "job", why.get("job", "")
    if key in schema_.material_keys():
        return "material", why.get("material", "")
    return "printer", ""


# ---- validation


def _num(v):
    return "%g" % v if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v)


def heater_of(key):
    """'nozzle' or 'bed' for a temperature setting a heater prints at, else ''"""
    h = data().get("heaters") or {}
    return "nozzle" if key in (h.get("nozzle") or []) else "bed" if key in (h.get("bed") or []) else ""


def _heater_label(heater):
    keys = (data().get("heaters") or {}).get(heater) or []
    return next((f["label"] for f in data().get("material") or [] if f.get("edit") in keys), heater.capitalize())


def _field_label(schema_, key, level):
    """how a change's message names the setting: a material's main field by its own label (the field the person typed in), else Cura's"""
    if level == "material":
        f = next((f for f in data().get("material") or [] if f.get("edit") == key), None)
        if f:
            return f["label"]
    return schema_.label(key)


def check_type(schema_, key, value):
    """a value checked against its setting's type (whole numbers refuse 3.0, an option of the definition, short one-line text); its typed
    value"""
    kind, label = schema_.kind(key), schema_.label(key)
    if kind in ("float",):
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("%s: give a number." % label)
        return value
    if kind in ("int", "extruder", "optional_extruder"):
        if type(value) is not int:
            raise ValueError("%s: give a whole number." % label)
        return value
    if kind == "bool":
        if type(value) is not bool:
            raise ValueError("%s: give on or off." % label)
        return value
    if kind == "enum":
        opts = [k for k, _ in schema_.get(key)["options"]]
        if not isinstance(value, str) or (opts and value not in opts):
            raise ValueError("%s: choose one of %s." % (label, ", ".join(l for _, l in schema_.get(key)["options"]) or "its options"))
        return value
    if kind == "str":
        if not isinstance(value, str) or len(value) > 200 or "\n" in value or "\r" in value:
            raise ValueError("%s: give a single line of up to 200 characters." % label)
        return value
    raise ValueError("%s is not set here." % label)


def validate(level, key, value, resolver, limits=None):
    """a change at a level checked as Cura checks it: its type, the definition's hard bounds (worked out with the change in place; a bound
    the evaluator cannot work out is skipped, the slicer's read-back and the G-code checks still guard), the printer's heater limits (each
    None when unknown), and for a project's settings the recipe's own bounds and the definition's options. Returns (typed value, a warning
    when it is outside Cura's usual range, else ''); refuses with a plain reason."""
    s = resolver.schema
    where, why = level_of(s, key)
    if where != level and not (level == "job" and where in ("material", "printer") and key in panel_keys()):
        raise ValueError("%s: %s." % (s.label(key), (why or "not set here").rstrip(".")))
    if not s.has(key):
        f = next((f for f in data().get("material") or [] if f.get("edit") == key), {})
        lo, hi = f.get("min"), f.get("max")
        if type(value) not in (int, float) or not math.isfinite(value) or (lo is not None and value < lo) or (hi is not None and value > hi):
            raise ValueError("%s: from %s to %s %s." % (f.get("label", key), _num(lo), _num(hi), f.get("unit", "")))
        return value, ""
    label = _field_label(s, key, level)
    try:
        typed = check_type(s, key, value)
    except ValueError as exc:
        raise ValueError(label + str(exc)[len(s.label(key)):]) from exc
    unit = (" " + s.unit(key)) if s.unit(key) else ""
    heater = heater_of(key)
    top = (limits or {}).get(heater) if heater else None
    if top is not None and typed > top:
        raise ValueError("%s: up to %s °C on this printer." % (_heater_label(heater), _num(top)))
    if level == "job":
        import fdm_recipe
        if key in fdm_recipe.BOUNDS or key == "infill_pattern":
            fdm_recipe.validated({key: typed})
    warning = ""
    if s.kind(key) in ("float", "int"):
        r = resolver.changed(level, {key: typed})

        def bound(k, name):
            try:
                b = r.prop(k, name)
            except (Unresolvable, KeyError):
                return None
            return b if isinstance(b, (int, float)) and not isinstance(b, bool) and math.isfinite(b) else None
        lo, hi = bound(key, "minimum_value"), bound(key, "maximum_value")
        if (lo is not None and typed < lo) or (hi is not None and typed > hi):
            if lo is not None and hi is not None:
                raise ValueError("%s: from %s to %s%s." % (label, _num(lo), _num(hi), unit))
            raise ValueError("%s: %s %s%s." % (label, "at least" if lo is not None else "up to", _num(lo if lo is not None else hi), unit))
        # the settings that follow this change (its descendants, the ones a main field drives) must stay in their own bounds too: Cura
        # refuses to slice with any setting out of them
        for d in s.descendants(key) + [x for x in _drives().get(key, []) if s.has(x)]:
            if d not in r.follow:
                continue
            try:
                v = r.value(d)
            except (Unresolvable, KeyError):
                continue
            if not isinstance(v, (int, float)) or isinstance(v, bool):
                continue
            dlo, dhi = bound(d, "minimum_value"), bound(d, "maximum_value")
            if dhi is not None and v > dhi:
                raise ValueError("%s: %s would be %s%s, over Cura's %s%s for it." % (label, s.label(d), _num(v), unit, _num(dhi), unit))
            if dlo is not None and v < dlo:
                raise ValueError("%s: %s would be %s%s, under Cura's %s%s for it." % (label, s.label(d), _num(v), unit, _num(dlo), unit))
        wlo, whi = bound(key, "minimum_value_warning"), bound(key, "maximum_value_warning")
        if whi is not None and typed > whi:
            warning = "Above Cura's usual range for this printer (%s)." % _num(whi)
        elif wlo is not None and typed < wlo:
            warning = "Below Cura's usual range for this printer (%s)." % _num(wlo)
    return typed, warning


def over_limit(resolver, limits):
    """why a resolution heats over the printer's limits (its first heater value above them), '' when none is"""
    for heater in ("nozzle", "bed"):
        top = (limits or {}).get(heater)
        if top is None:
            continue
        for k in (data().get("heaters") or {}).get(heater) or []:
            try:
                v = resolver.value(k)
            except (Unresolvable, KeyError):
                continue
            if isinstance(v, (int, float)) and not isinstance(v, bool) and v > top + 1e-9:
                return "Its %s temperature (%s °C) is over this printer's %s °C." % (heater, _num(v), _num(top))
    return ""


# ---- Find a setting


def _changes_at(resolver, level):
    spec = resolver.spec or {}
    if level == "material":
        return (spec.get("material") or {}).get("changes") or {}
    return spec.get("printer") or {}


def row(resolver, key, level="printer"):
    """one setting as Find a setting shows it: Cura's label, its type and options, its value, whether this level changed it, its hard bounds,
    whether Cura uses it now, and the reason it is changed elsewhere"""
    s = resolver.schema
    where, why = level_of(s, key)

    def safe(f, *a):
        try:
            v = f(*a)
        except (Unresolvable, KeyError):
            return None
        return v if not isinstance(v, float) or math.isfinite(v) else None
    enabled = safe(resolver.prop, key, "enabled") if s.has(key) else True
    out = dict(key=key, label=s.label(key), unit=s.unit(key), type=s.kind(key), category=s.category_labels.get(s.category(key) or "", ""),
               value=safe(resolver.value, key) if s.has(key) else _changes_at(resolver, level).get(key),
               own=key in _changes_at(resolver, level), options=[list(o) for o in (s.get(key)["options"] if s.has(key) else [])],
               min=safe(resolver.prop, key, "minimum_value") if s.has(key) else None,
               max=safe(resolver.prop, key, "maximum_value") if s.has(key) else None,
               enabled=enabled is None or bool(enabled), locked=why if where != level else "")
    if not out["enabled"]:
        out["note"] = "not used now"
    also = also_changes(resolver, key, level) if s.has(key) and where == level else []
    if also:
        out["also"] = also
    return out


def also_changes(resolver, key, level):
    """the settings a change of this one at this level would set back to their formulas (its descendants in Cura's tree and the settings a
    main field drives) that now hold a value of their own: the project's, or a lower level's. Their labels, so the row can say so."""
    s = resolver.schema
    rank = RANKS.get(level, 0)
    project = resolver.base if resolver.base is not None else resolver
    out = []
    for d in s.descendants(key) + [x for x in _drives().get(key, []) if s.has(x)]:
        try:
            src = project.source(d) or ()
        except (KeyError, Unresolvable):
            continue
        if src and src[0] == "resolve":
            src = src[1:]
        own = src and src[0] in ("extruder", "global") and src[1] not in ("definition", "material")
        lower = any(r < rank and d in vals for r, vals in resolver.user)
        if (own or lower) and not any(r >= rank and d in vals for r, vals in resolver.user):
            out.append(s.label(d))
    return list(dict.fromkeys(out))


def always_hidden(schema_, key):
    """Cura's own definition hides this setting for good: its 'enabled' is false as a value (a flattened project writes it '=False'), not a
    formula over other settings"""
    en = schema_.get(key).get("enabled")
    if isinstance(en, Formula):
        ok, en = _literal(str(en))
        if not ok:
            return False
    return en is False


def search(level, words, resolver, material=None, limit=40):
    """the settings matching every word (in Cura's label, the key or the category's label) that a person may see at this level: at the
    printer level every shown setting, those living elsewhere locked with where they live; at the material level the material's, but for
    the ones its main fields change (shown above it: one control each). A setting Cura's own definition always hides (enabled false: a
    value a material file or the printer sets, never one of its settings) is left out. The ones a person changes here come first, then the
    ones fixed by the .3mf, then those Cura does not use now."""
    s = resolver.schema
    terms = [w for w in re.split(r"\s+", str(words or "").lower().strip()) if w][:8]
    if not terms:
        return []
    main = {f["edit"] for f in data().get("material") or []} if level == "material" else set()
    found, fixed, later = [], [], []
    for key in s.order:
        where, _ = level_of(s, key)
        if where == "hidden" or (level == "material" and where != "material") or key in main or always_hidden(s, key):
            continue
        text = " ".join((s.label(key), key, s.category_labels.get(s.category(key) or "", ""))).lower()
        if not all(t in text for t in terms):
            continue
        r = row(resolver, key, level)
        (later if not r["enabled"] else fixed if where == "machine" else found).append(r)
        if len(found) >= limit:
            break
    return (found + fixed + later)[:limit]


# ---- flow


def _flow_rows(resolver):
    """each printed feature of the flow table with its numbers: (row, speed, cross-section in mm² at full flow)"""
    s = resolver.schema

    def val(k):
        if not k or not s.has(k):
            return None
        try:
            v = resolver.value(k)
        except Unresolvable:
            return None
        return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None
    for row_ in data().get("flow") or []:
        speed, thick = val(row_["speed"]), val(row_["thickness"])
        widths = [w for w in (val(k) for k in row_.get("width") or []) if w is not None]
        if speed is None or thick is None or not widths:
            continue
        flow = val(row_.get("flow")) if row_.get("flow") else 100.0
        flow = 100.0 if flow is None else flow
        for t in row_.get("times") or []:
            m = val(t)
            flow *= (m if m is not None else 100.0) / 100.0
        factor = val(row_.get("factor")) if row_.get("factor") else 100.0
        factor = 100.0 if factor is None else factor
        yield row_, speed, thick * max(widths) * factor / 100.0 * flow / 100.0


def unused(resolver, key):
    """(20 Dec) Cura does not use this setting for this resolution now: its 'enabled' works out false (a raft's speed without a raft)"""
    try:
        v = resolver.prop(key, "enabled") if resolver.schema.has(key) else None
    except (Unresolvable, KeyError):
        return False
    return v is False or (isinstance(v, str) and v.strip().lower() == "false")


def peak_flow(resolver, used_only=False):
    """the highest volumetric flow (mm³/s) the profile's speeds ask for over the flow table's features, None when none can be worked out;
    (20 Dec, the review) used_only: over the features this resolution prints only (a raft's or a support's speed only with them)"""
    best = None
    for row_, speed, area in _flow_rows(resolver):
        if used_only and unused(resolver, row_["speed"]):
            continue
        best = max(best or 0.0, speed * area)
    return round(best, 1) if best is not None else None


def speed_caps(resolver, max_flow):
    """the speeds to write so no feature extrudes more than max_flow mm³/s, each floored to 0.1 mm/s ({} when none is over): worked out from
    this job's own layer thicknesses, widths and flows, so a thicker layer gets a lower cap"""
    caps = {}
    if not isinstance(max_flow, (int, float)) or isinstance(max_flow, bool) or max_flow <= 0:
        return caps
    for row_, speed, area in _flow_rows(resolver):
        if area <= 0:
            continue
        cap = math.floor(max_flow / area * 10 + 1e-9) / 10.0
        now = caps.get(row_["speed"], speed)
        if now > cap:
            caps[row_["speed"]] = max(cap, 0.1)
    return caps


# ---- what the pinned slicer API would get wrong

_API_FUNCS = ("max", "min", "bool", "int", "float", "any", "all", "round", "ceil", "tan", "radians", "floor", "sum", "map", "len")


def api_unsafe(schema_):
    """the settings whose definition formula the slicer API (curaengine-slicer-api 341951b, services/cura.py) would work out differently from
    Cura: it resolves every formula once in definition order with every other setting at its default (a formula naming a later setting gets
    a stale value), has no resolve, no generator, keyword, method or most of math, reads resolveOrValue and extruderValue(s) from one shared
    namespace (Cura reads them from the printer's or the extruder's stack), and inlines extruderValues' text. The fold writes these as values."""
    c = schema_._cache
    if "unsafe" in c:
        return c["unsafe"]
    out = set()
    idx = schema_.index
    for key in schema_.order:
        info = schema_.info[key]
        if info.get("resolve") is not None:
            out.add(key)
            continue
        expr = info.get("value")
        e = schema_.ext.get(key) or {}
        if e and e.get("value") != expr:
            out.add(key)
            continue
        if not isinstance(expr, Formula):
            continue
        try:
            tree = _parse(expr)
        except Unresolvable:
            out.add(key)
            continue
        bad = False
        for node in ast.walk(tree):
            if isinstance(node, (ast.GeneratorExp, ast.ListComp, ast.comprehension, ast.keyword, ast.Set)):
                bad = True
            elif isinstance(node, ast.Attribute) and not (isinstance(node.value, ast.Name) and node.value.id == "math" and node.attr in _API_FUNCS):
                bad = True
            elif isinstance(node, ast.Call):
                fn = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else ""
                ref = node.args[-1].value if node.args and isinstance(node.args[-1], ast.Constant) and isinstance(node.args[-1].value, str) else None
                if fn in ("resolveOrValue",) and ref and schema_.has(ref) and schema_.per_extruder(ref):
                    bad = True
                elif fn == "extruderValues" and ref and schema_.has(ref) and (schema_.kind(ref) not in ("float", "int", "bool") or not schema_.per_extruder(ref)):
                    bad = True
                elif fn == "extruderValue" and ref and schema_.has(ref) and schema_.kind(ref) == "str":
                    bad = True
                elif fn not in HELPERS and fn not in _API_FUNCS:
                    bad = True
                elif fn in ("anyExtruderWithMaterial", "anyExtruderNrWithOrDefault", "defaultExtruderPosition", "valueFromContainer",
                            "extruderValueFromContainer"):
                    bad = True
            if bad:
                break
        names = names_in(expr)
        if bad or any(n not in idx and not schema_.has(n) for n in names) or any(idx.get(n, -1) > idx[key] for n in names):
            out.add(key)
    c["unsafe"] = frozenset(out)
    return c["unsafe"]
