"""Save and load a running game.

How it works
------------
Every simulation class inherits `Saveable`. Its `to_save()` returns plain data (dicts, lists,
numbers, strings) for every attribute in `vars(obj)` except the ones listed in the class's
`NOT_SAVED = {"field": "reason"}`. Nothing is picked by hand, so a new attribute is saved
automatically; one that can't be saved (a lock, a callback, a pygame surface) fails the save
loudly until it is either made saveable or listed in NOT_SAVED with a reason.

Objects that are shared (a unit sits in its army and is named by battles; a war sits in
`sim.wars` and in a nation's politics) are *entities*: their class sets `SAVE_KIND` and they are
written once, under `entities[kind][key]`, and everywhere else as `{"$ref": [kind, key]}`.
Other objects are written in place (`{"$obj": "module.Class", "f": {...}}`). If one of those
turns out to be shared, or a mutable list/dict/set is reachable from two places, the save
refuses with the path to both places: after loading they would be two copies, and the game
would quietly go wrong.

On disk a save is a .gbs file in Documents/Gunboat Diplomacy/Saves (autosaves in its AutoSave
folder): a short header with the date and nation, then the save as gzipped JSON.

Loading runs in passes:
1. find or create every entity: one that already exists in the running game with the same kind,
   key and class is reused (so static data the save leaves out, such as a province's place on
   the map, stays as the new game built it); the rest are created empty;
2. decode every field, turning `$ref`s back into those objects;
3. only then, once nothing can fail any more, swap the fields in and call each object's
   `after_load()` to rebuild what NOT_SAVED left out.
If anything goes wrong before pass 3 the running game is untouched.

Static data (map polygons, shapely geometry, CSV and JSON catalogs) is not saved: a load needs
a game built the normal way, and keeps that game's static data.
"""

import gzip
import importlib
import json
import os
import sys
import random
import time
from collections import defaultdict, deque
from pathlib import Path

SAVE_VERSION = 1
GAME_FOLDER_NAME = "Gunboat Diplomacy"
QUICKSAVE_NAME = "quicksave"
AUTOSAVE_PREFIX = "autosave"
AUTOSAVES_KEPT = 3
# A .gbs file ("Gunboat Save"): these magic bytes, a 4-byte big-endian length, that many bytes of
# JSON with the save's "meta" (so the Load list can show it without reading the rest), then the
# whole save as gzipped JSON.
SAVE_SUFFIX = ".gbs"
SAVE_MAGIC = b"GBS\x00"
NAME_MAX = 60


class SaveError(Exception):
    """A game could not be saved or loaded. The message is meant for the player."""


# --- defaultdict factories ----------------------------------------------------------------
# A defaultdict is saved with the name of its factory; only these can be named.

FACTORIES = {"int": int, "float": float, "list": list, "dict": dict, "set": set, "str": str}


def save_factory(function):
    """Decorator: allow `function` as the default_factory of a saved defaultdict."""
    FACTORIES[f"{function.__module__}.{function.__qualname__}"] = function
    return function


def _factory_name(factory):
    for name, function in FACTORIES.items():
        if function is factory:
            return name
    return None


# --- Saveable ------------------------------------------------------------------------------

_CLASSES = {}


class Saveable:
    """Mixin for every simulation class that goes into a save."""

    # {"attribute": "why it isn't saved"}. Merged along the class hierarchy.
    NOT_SAVED = {}
    # Set for shared objects: they are saved once and referenced as {"$ref": [kind, key]}.
    SAVE_KIND = None
    # Immutable value objects (event texts and options) may appear in several places; each
    # place gets its own copy, which is harmless because nothing changes them.
    SAVE_BY_VALUE = False

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        _CLASSES[f"{cls.__module__}.{cls.__qualname__}"] = cls

    @classmethod
    def not_saved(cls):
        merged = {}
        for klass in reversed(cls.__mro__):
            merged.update(klass.__dict__.get("NOT_SAVED", {}))
        return merged

    def save_key(self):
        """The entity's key among those of its kind (for SAVE_KIND classes)."""
        return str(self.id)

    def save_fields(self):
        """The attributes to save, as (name, value). Override save_extra for derived data."""
        skip = self.not_saved()
        return {name: value for name, value in vars(self).items() if name not in skip}

    def save_extra(self):
        """Extra saved data that isn't an attribute (e.g. the dynamic part of a static table)."""
        return {}

    def load_extra(self, extra, ctx):
        """Put back what save_extra wrote. Called after every field is in place."""

    def after_load(self, ctx):
        """Rebuild what NOT_SAVED left out. `ctx.created(self)` is True for a brand-new object."""

    def to_save(self, ctx=None):
        """Plain data for this object's own fields; shared objects inside become {"$ref": ...}."""
        ctx = ctx or SaveContext()
        name = type(self).__name__
        data = {key: ctx.encode(value, f"{name}.{key}") for key, value in self.save_fields().items()}
        extra = self.save_extra()
        if extra:
            data["$extra"] = ctx.encode(extra, f"{name}.$extra")
        return data

    @classmethod
    def from_save(cls, data, ctx=None, target=None):
        """Rebuild an object from to_save() data (into `target` if given). For whole games use
        load_into(); this is for one object whose references are already in ctx."""
        ctx = ctx or LoadContext()
        obj = target if target is not None else cls.__new__(cls)
        fields, extra = ctx.decode_fields(data, cls.__name__)
        ctx.commit(obj, fields, extra, created=target is None)
        ctx.finish()
        return obj


# The game modules that hold saved classes. A save may name a class whose module the running game
# hasn't imported yet (warAI is imported only once a war needs it), so the loader imports it.
GAME_MODULES = ("ai", "combat", "diplomacy", "economy", "events", "gameMap", "incursions", "morale", "nations", "navy", "shipDesign",
                "people", "politics", "prisoners", "provinces", "simulation", "units", "warAI")


def find_class(name):
    """The Saveable class a save names ("module.Class"), or None if the game has no such class."""
    cls = _CLASSES.get(name)
    if cls is None and isinstance(name, str) and "." in name:
        module = name.rsplit(".", 1)[0]
        if module in GAME_MODULES:
            importlib.import_module(module)
            cls = _CLASSES.get(name)
    return cls


def class_name(cls):
    return f"{cls.__module__}.{cls.__qualname__}"


def saveable_classes():
    return dict(_CLASSES)


# --- Saving ---------------------------------------------------------------------------------

_SCALARS = (bool, int, float, str, type(None))


class SaveContext:
    """Turns objects into plain data, collecting the entities met on the way."""

    def __init__(self, strict=True):
        # strict: a value reachable from two places is an error (tests). Not strict (the game's
        # own saves): it is written as a copy and noted in `warnings`, so a player can always save.
        self.strict = strict
        self.warnings = []
        self.entities = {}          # (kind, key) -> object
        self.entity_data = {}       # kind -> {key: {"cls": ..., "f": ...}}
        self._queue = deque()
        self._seen = {}             # id(mutable thing) -> path where it was first met
        self._keep = []             # keep what _seen names alive so ids aren't reused

    def _met(self, value, path):
        first = self._seen.get(id(value))
        if first is not None:
            if not self.strict:
                self.warnings.append(f"{type(value).__name__} reachable from both {first} and {path}; "
                                     f"saved as two copies")
                return
            raise SaveError(
                f"{type(value).__name__} reachable from both {first} and {path}: after loading "
                f"they would be two separate copies. Make it an entity (SAVE_KIND) or leave one "
                f"place out (NOT_SAVED) and rebuild it in after_load.")
        self._seen[id(value)] = path
        self._keep.append(value)

    def ref(self, obj, path):
        kind = obj.SAVE_KIND
        key = str(obj.save_key())
        known = self.entities.get((kind, key))
        if known is None:
            self.entities[(kind, key)] = obj
            self._queue.append((kind, key, obj, path))
        elif known is not obj:
            raise SaveError(f"two different {kind} objects share the key {key!r} ({path})")
        return {"$ref": [kind, key]}

    def encode(self, value, path="", by_value=False):
        if isinstance(value, _SCALARS):
            return value
        if isinstance(value, Saveable):
            if value.SAVE_KIND is not None:
                return self.ref(value, path)
            inner_by_value = by_value or value.SAVE_BY_VALUE
            if not inner_by_value:
                self._met(value, path)
            fields = value.not_saved()
            data = {key: self.encode(v, f"{path}.{key}", inner_by_value)
                    for key, v in vars(value).items() if key not in fields}
            extra = value.save_extra()
            if extra:
                data["$extra"] = self.encode(extra, f"{path}.$extra", inner_by_value)
            return {"$obj": class_name(type(value)), "f": data}
        if isinstance(value, tuple):
            return {"$t": [self.encode(v, f"{path}[{i}]", by_value) for i, v in enumerate(value)]}
        if isinstance(value, frozenset):
            return {"$fset": self._set_items(value, path, by_value)}
        if not by_value and isinstance(value, (list, dict, set, deque)):
            self._met(value, path)
        if isinstance(value, list):
            return [self.encode(v, f"{path}[{i}]", by_value) for i, v in enumerate(value)]
        if isinstance(value, set):
            return {"$set": self._set_items(value, path, by_value)}
        if isinstance(value, deque):
            return {"$deque": [self.encode(v, f"{path}[]", by_value) for v in value], "maxlen": value.maxlen}
        if isinstance(value, defaultdict):
            name = _factory_name(value.default_factory)
            if name is None:
                raise SaveError(f"{path}: defaultdict factory {value.default_factory!r} is not "
                                f"registered (decorate it with savegame.save_factory)")
            return {"$dd": name, "$map": self._pairs(value, path, by_value)}
        if isinstance(value, dict):
            if all(isinstance(k, str) and not k.startswith("$") for k in value):
                return {k: self.encode(v, f"{path}[{k!r}]", by_value) for k, v in value.items()}
            return {"$map": self._pairs(value, path, by_value)}
        raise SaveError(f"{path}: can't save a {type(value).__module__}.{type(value).__name__}. "
                        f"Make the class Saveable or list the field in NOT_SAVED.")

    def _set_items(self, items, path, by_value):
        # A set's order depends on its history, which a rebuilt set doesn't share: write it
        # sorted so the same set always saves the same way. (The game itself must not depend
        # on a set's order; combat.py iterates its sets sorted.)
        encoded = [self.encode(v, f"{path}{{}}", by_value) for v in items]
        return sorted(encoded, key=lambda v: json.dumps(v, sort_keys=True))

    def _pairs(self, mapping, path, by_value):
        return [[self.encode(k, f"{path}{{key}}", by_value), self.encode(v, f"{path}[{k!r}]", by_value)]
                for k, v in mapping.items()]

    def drain(self):
        """Save every entity met so far (and the ones they meet)."""
        while self._queue:
            kind, key, obj, path = self._queue.popleft()
            self.entity_data.setdefault(kind, {})[key] = {
                "cls": class_name(type(obj)), "f": obj.to_save(self)}


def collect_entities(root):
    """Every entity reachable from root, as {(kind, key): object}. Only gathers: never strict."""
    ctx = SaveContext(strict=False)
    ctx.ref(root, "root")
    ctx.drain()
    return ctx.entities


def build_save(sim, extra=None, strict=True, warnings=None):
    """The whole game as plain data (call while holding sim.state_lock). With strict=False a
    value shared by two places is saved as two copies and described in `warnings` (a list)."""
    ctx = SaveContext(strict=strict)
    root = ctx.ref(sim, "sim")
    ctx.drain()
    version, internal, gauss = random.getstate()
    data = {
        "save_version": SAVE_VERSION,
        "meta": {
            "date": [sim.current_year, sim.current_month, sim.current_day, sim.current_hour],
            "player_nation": sim.player_nation,
            "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        },
        "root": root,
        "random_state": [version, list(internal), gauss],
        "entities": ctx.entity_data,
        "extra": ctx.encode(extra or {}, "extra"),
    }
    if warnings is not None:
        warnings.extend(ctx.warnings)
    return data


# --- Loading --------------------------------------------------------------------------------

class LoadContext:
    def __init__(self, registry=None, sim=None):
        self.registry = registry if registry is not None else {}   # (kind, key) -> object
        self.sim = sim
        self._created = set()
        self._hooks = []        # (object, extra) in the order they were filled

    def created(self, obj):
        """True if obj was made by this load (not an object of the running game reused)."""
        return id(obj) in self._created

    def new(self, cls):
        obj = cls.__new__(cls)
        self._created.add(id(obj))
        return obj

    def decode(self, value, path=""):
        if isinstance(value, _SCALARS):
            return value
        if isinstance(value, list):
            return [self.decode(v, path) for v in value]
        if not isinstance(value, dict):
            raise SaveError(f"{path}: unexpected {type(value).__name__} in the save")
        if "$ref" in value:
            kind, key = value["$ref"]
            obj = self.registry.get((kind, key))
            if obj is None:
                raise SaveError(f"{path}: the save names {kind} {key!r}, which it doesn't contain")
            return obj
        if "$obj" in value:
            cls = find_class(value["$obj"])
            if cls is None:
                raise SaveError(f"{path}: unknown class {value['$obj']} in the save")
            obj = self.new(cls)
            fields, extra = self.decode_fields(value.get("f", {}), path)
            self.commit(obj, fields, extra, created=True)
            return obj
        if "$t" in value:
            return tuple(self.decode(v, path) for v in value["$t"])
        if "$set" in value:
            return set(self.decode(v, path) for v in value["$set"])
        if "$fset" in value:
            return frozenset(self.decode(v, path) for v in value["$fset"])
        if "$deque" in value:
            return deque((self.decode(v, path) for v in value["$deque"]), value.get("maxlen"))
        if "$dd" in value:
            factory = FACTORIES.get(value["$dd"])
            if factory is None:
                raise SaveError(f"{path}: unknown defaultdict factory {value['$dd']}")
            result = defaultdict(factory)
            for k, v in value["$map"]:
                result[self.decode(k, path)] = self.decode(v, path)
            return result
        if "$map" in value:
            return {self.decode(k, path): self.decode(v, path) for k, v in value["$map"]}
        return {k: self.decode(v, f"{path}.{k}") for k, v in value.items()}

    def decode_fields(self, data, path):
        fields = {k: self.decode(v, f"{path}.{k}") for k, v in data.items() if k != "$extra"}
        extra = self.decode(data["$extra"], f"{path}.$extra") if "$extra" in data else None
        return fields, extra

    def commit(self, obj, fields, extra, created):
        """Swap the fields in. Attributes the save doesn't have and NOT_SAVED doesn't keep go."""
        if created:
            self._created.add(id(obj))
        keep = obj.not_saved()
        for name in [n for n in vars(obj) if n not in fields and n not in keep]:
            delattr(obj, name)
        obj.__dict__.update(fields)
        self._hooks.append((obj, extra))

    def finish(self):
        for obj, extra in self._hooks:
            if extra is not None:
                obj.load_extra(extra, self)
        for obj, _ in self._hooks:
            obj.after_load(self)
        self._hooks = []


def check_version(data):
    if not isinstance(data, dict) or "save_version" not in data:
        raise SaveError("This file is not a Gunboat Diplomacy save.")
    version = data["save_version"]
    if version != SAVE_VERSION:
        raise SaveError(f"This save is version {version}; this game reads version {SAVE_VERSION} "
                        f"saves only.")


def load_into(sim, data):
    """Replace sim's state with the save's. Call with the simulation paused and its lock held.
    Raises SaveError and leaves sim untouched if the save can't be used. Returns data["extra"]."""
    check_version(data)
    try:
        entities = data["entities"]
        root_kind, root_key = data["root"]["$ref"]
        state = data["random_state"]
        random_state = (state[0], tuple(state[1]), state[2])
    except (KeyError, TypeError, ValueError, IndexError) as error:
        raise SaveError(f"The save is damaged ({error}).") from error

    try:
        existing = collect_entities(sim)
        ctx = LoadContext(sim=sim)
        # Pass 1: an object for every entity, reusing the running game's where they match.
        plan = []
        for kind, items in entities.items():
            for key, item in items.items():
                cls = find_class(item.get("cls"))
                if cls is None:
                    raise SaveError(f"The save has a {item.get('cls')}, which this game doesn't know.")
                if (kind, key) == (root_kind, root_key):
                    if not isinstance(sim, cls):
                        raise SaveError("The save's simulation doesn't match this game.")
                    target = sim
                else:
                    target = existing.get((kind, key))
                    if type(target) is not cls:
                        target = None
                created = target is None
                if created:
                    target = cls.__new__(cls)
                ctx.registry[(kind, key)] = target
                plan.append((kind, key, target, item, created))
        if (root_kind, root_key) not in ctx.registry:
            raise SaveError("The save has no simulation in it.")
        # Pass 2: decode everything; nothing in the running game changes yet.
        staged = []
        for kind, key, target, item, created in plan:
            fields, extra = ctx.decode_fields(item.get("f", {}), f"{kind}[{key}]")
            staged.append((target, fields, extra, created))
        extra_data = ctx.decode(data.get("extra", {}), "extra")
        random.Random().setstate(random_state)     # validate before touching the real one
    except SaveError:
        raise
    except Exception as error:   # a damaged or foreign file: report it, keep the game
        raise SaveError(f"The save could not be read ({type(error).__name__}: {error}).") from error

    # Pass 3: swap in. From here on nothing is expected to fail.
    for target, fields, extra, created in staged:
        ctx.commit(target, fields, extra, created)
    random.setstate(random_state)
    ctx.finish()
    return extra_data


# --- Files ----------------------------------------------------------------------------------

def documents_folder():
    """The player's Documents folder (where Windows has really put it, OneDrive included)."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                            ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]
            # FOLDERID_Documents {FDD39AD0-238F-46AF-ADB4-6C85480369C7}
            folder_id = GUID(0xFDD39AD0, 0x238F, 0x46AF,
                             (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))
            path_pointer = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(folder_id), 0, None,
                                                         ctypes.byref(path_pointer)) == 0:
                path = path_pointer.value
                ctypes.windll.ole32.CoTaskMemFree(path_pointer)
                if path:
                    return Path(path)
        except (OSError, AttributeError, ValueError):
            pass
    else:
        # Linux: the XDG documents folder if one is set up.
        config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "user-dirs.dirs"
        try:
            for line in config.read_text(encoding="utf-8").splitlines():
                if line.startswith("XDG_DOCUMENTS_DIR="):
                    value = line.split("=", 1)[1].strip().strip('"').replace("$HOME", str(Path.home()))
                    if value:
                        return Path(value)
        except OSError:
            pass
    return Path.home() / "Documents"


def default_save_dir():
    """Documents/Gunboat Diplomacy/Saves, or GBD_SAVE_DIR if that is set."""
    override = os.environ.get("GBD_SAVE_DIR")
    if override:
        return Path(override)
    return documents_folder() / GAME_FOLDER_NAME / "Saves"


SAVE_DIR = default_save_dir()


def autosave_dir(folder=None):
    """Autosaves have a folder of their own inside the saves folder."""
    return (Path(folder) if folder is not None else SAVE_DIR) / "AutoSave"


_BAD_NAME_CHARS = '<>:"/\\|?*'
_RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)),
                   *(f"LPT{i}" for i in range(1, 10))}


def clean_save_name(name):
    """A save name the player typed, made safe as a file name on every system.
    Returns "" if nothing usable is left."""
    name = str(name)
    if name.lower().endswith(SAVE_SUFFIX):
        name = name[:-len(SAVE_SUFFIX)]
    name = "".join("_" if (c in _BAD_NAME_CHARS or ord(c) < 32) else c for c in name)
    name = name.strip().strip(".").strip()[:NAME_MAX].strip()
    if name.upper().split(".")[0] in _RESERVED_NAMES:
        name = "_" + name
    return name


def save_name(path):
    """The name the player sees: the file name without .gbs."""
    name = Path(path).name
    return name[:-len(SAVE_SUFFIX)] if name.lower().endswith(SAVE_SUFFIX) else name


def save_path(name, folder=None):
    folder = Path(folder) if folder is not None else SAVE_DIR
    cleaned = clean_save_name(name)
    if not cleaned:
        raise SaveError("Give the save a name.")
    return folder / (cleaned + SAVE_SUFFIX)


def write_save(data, path):
    path = Path(path)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(data, separators=(",", ":"))
        temporary = path.with_name(path.name + ".tmp")
        meta = json.dumps(data.get("meta", {})).encode("utf-8")
        with open(temporary, "wb") as raw:
            raw.write(SAVE_MAGIC)
            raw.write(len(meta).to_bytes(4, "big"))
            raw.write(meta)
            with gzip.GzipFile(fileobj=raw, mode="wb", filename="") as handle:
                handle.write(text.encode("utf-8"))
        temporary.replace(path)       # a crash mid-write never leaves half a save behind
    except OSError as error:
        raise SaveError(f"Could not write {path.name} ({error.strerror or error}).") from error
    return path


def _read_header(raw, path):
    if raw.read(len(SAVE_MAGIC)) != SAVE_MAGIC:
        raise SaveError(f"{path.name} is not a Gunboat Diplomacy save.")
    size = int.from_bytes(raw.read(4), "big")
    if size > 1 << 20:
        raise SaveError(f"{path.name} is damaged.")
    return json.loads(raw.read(size).decode("utf-8"))


def read_save_info(path):
    """The save's meta (date, player nation, when it was saved) without reading the game.
    Returns None for a file that isn't a readable save."""
    path = Path(path)
    try:
        with open(path, "rb") as raw:
            info = _read_header(raw, path)
    except (SaveError, OSError, ValueError, UnicodeDecodeError):
        return None
    return info if isinstance(info, dict) else None


def read_save(path):
    path = Path(path)
    if not path.exists():
        raise SaveError(f"No save at {path.name}.")
    try:
        with open(path, "rb") as raw:
            _read_header(raw, path)
            with gzip.GzipFile(fileobj=raw, mode="rb") as handle:
                return json.loads(handle.read().decode("utf-8"))
    except SaveError:
        raise
    except (OSError, ValueError, EOFError, UnicodeDecodeError) as error:
        raise SaveError(f"{path.name} could not be read ({error}).") from error


def save_game(sim, path, extra=None, strict=False):
    """Write the game to path. Holds the simulation lock while it takes the snapshot.
    Not strict by default: a player's save never fails over a shared list (see build_save);
    each one is printed as a warning so it can be fixed in the code."""
    warnings = []
    with sim.state_lock:
        data = build_save(sim, extra, strict=strict, warnings=warnings)
    for warning in warnings:
        print(f"[save] warning: {warning}")
    return write_save(data, path)


def load_game(sim, path):
    """Load path into the running sim: pause it, swap the state under its lock, then resume
    with the saved pause state. On failure the game is untouched and SaveError is raised.
    Returns the save's extra data."""
    data = read_save(path)
    check_version(data)
    was_paused = sim.is_paused()
    sim.pause()
    try:
        with sim.state_lock:
            extra = load_into(sim, data)
    except BaseException:
        if not was_paused:
            sim.resume()
        raise
    return extra


def autosave(sim, extra=None, folder=None, keep=AUTOSAVES_KEPT):
    """Write a dated autosave into the autosave folder and delete all but the newest `keep`.
    folder: the autosave folder itself (default: AutoSave inside the saves folder)."""
    folder = Path(folder) if folder is not None else autosave_dir()
    stamp = f"{sim.current_year:04d}-{sim.current_month:02d}-{sim.current_day:02d}"
    path = save_game(sim, save_path(f"{AUTOSAVE_PREFIX}_{stamp}", folder), extra)
    autosaves = sorted(folder.glob(f"{AUTOSAVE_PREFIX}_*{SAVE_SUFFIX}"),
                       key=lambda p: (p.stat().st_mtime, p.name))
    for old in autosaves[:-keep] if keep > 0 else autosaves:
        try:
            old.unlink()
        except OSError:
            pass
    return path


def list_saves(folder=None, autosaves=True):
    """Saves in the folder (and its AutoSave folder), newest first."""
    folder = Path(folder) if folder is not None else SAVE_DIR
    found = list(folder.glob(f"*{SAVE_SUFFIX}")) if folder.exists() else []
    if autosaves:
        auto = autosave_dir(folder)
        if auto.exists():
            found += auto.glob(f"*{SAVE_SUFFIX}")
    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)


def is_autosave(path):
    return Path(path).parent.name == "AutoSave"
