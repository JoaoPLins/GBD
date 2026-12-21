# savegame.py

Saves and loads a running game.

- **`Saveable` mixin.** Every simulation class inherits it. It saves everything in `vars(obj)` except the fields the class lists in `NOT_SAVED`.
- **Shared objects (entities).** These are written once and referenced elsewhere by kind and key.
- **Loader.** It works in three passes, so a failed load leaves the game as it was.
- **Files.** The module also handles the `.gbs` files, the save folders and autosaves.

The save and load menu (`saveMenu.py`) and `game.py` (F5/F9, monthly autosave) call `save_game`, `load_game`, `autosave` and `list_saves`.

## Values

| Name | Value | Meaning |
|---|---|---|
| `SAVE_VERSION` | 1 | Version written into every save. Only saves of the same version load; there is no migration. Bump it when a saved class or attribute is renamed. |
| `GAME_FOLDER_NAME` | "Gunboat Diplomacy" | The folder under Documents. |
| `QUICKSAVE_NAME` | "quicksave" | The file name for F5 and F9. |
| `AUTOSAVE_PREFIX` | "autosave" | The prefix of autosave files: `autosave_YYYY-MM-DD.gbs`. |
| `AUTOSAVES_KEPT` | 3 | How many autosaves are kept. |
| `SAVE_SUFFIX` | ".gbs" | "Gunboat Save". |
| `SAVE_MAGIC` | b"GBS\x00" | The file starts with this. |
| `NAME_MAX` | 60 | The longest save name. |
| `FACTORIES` | {"int", "float", "list", "dict", "set", "str"} plus registered ones | The only `defaultdict` factories that can be saved, by name. |
| `GAME_MODULES` | ("ai", "combat", ..., "warAI") | Modules the loader may import to find a class a save names. |
| `SAVE_DIR` | `default_save_dir()` at import | Where saves go. |

### File layout

A `.gbs` file holds, in order:

1. `SAVE_MAGIC`.
2. The meta's length, 4 bytes big-endian.
3. The meta as JSON: {date [y, m, d, h], player_nation, saved_at}.
4. The whole save as gzipped JSON: {save_version, meta, root, random_state, entities, extra}.

### Encoded forms in the JSON

| Form | Meaning |
|---|---|
| `{"$ref": [kind, key]}` | An entity. |
| `{"$obj": "module.Class", "f": {...}}` | A Saveable written in place. |
| `$t` | A tuple. |
| `$set`, `$fset` | A set or frozenset, sorted by its JSON form so the save is stable. |
| `$deque` | A deque, with `maxlen`. |
| `$dd` | A defaultdict: the factory name plus `$map`. |
| `$map` | A dict with keys that aren't strings, or that start with `$`, as [[key, value]]. |
| `$extra` | What `save_extra` returned. |

## class SaveError(Exception)

A save or load that failed. The message is meant for the player.

## Functions: factories

- **`save_factory(function)`**: a decorator that registers a function as a saveable defaultdict factory, named "module.qualname".
- **`_factory_name(factory)`**: the registered name, or None.

## class Saveable

| Class attribute | Meaning |
|---|---|
| `NOT_SAVED` | {"field": "why"}, merged along the MRO. These fields are skipped, and rebuilt in `after_load`. |
| `SAVE_KIND` | Set on shared classes (for example "province", "unit"), which become entities. |
| `SAVE_BY_VALUE` | True for immutable value objects (event texts and options). They may appear in several places and are copied in each. |

- **`__init_subclass__`**: registers each subclass in `_CLASSES` as "module.Class".
- **`not_saved()`** (classmethod): the merged `NOT_SAVED`.
- **`save_key()`**: an entity's key; `str(self.id)` by default.
- **`save_fields()`**: {name: value} of `vars(self)` minus the not-saved fields.
- **`save_extra()`** / **`load_extra(extra, ctx)`**: extra derived data. One example is the dynamic part of a static table.
- **`after_load(ctx)`**: the hook that rebuilds what wasn't saved. `ctx.created(self)` says whether the load made the object.
- **`to_save(ctx=None)`**: plain data for this object's own fields.
- **`from_save(data, ctx=None, target=None)`** (classmethod): rebuilds a single object. It is used by tests; whole games use `load_into`.

## Functions: classes

- **`find_class(name)`**: the Saveable class for "module.Class". It imports the module if it is in `GAME_MODULES`.
- **`class_name(cls)`**: "module.qualname".
- **`saveable_classes()`**: a copy of the registry.

## class SaveContext

Turns objects into plain data.

| Attribute | Meaning |
|---|---|
| `strict` | True (the tests): a mutable value reachable from two places raises an error. False (the player's saves): it is written as two copies and noted in `warnings`. |
| `warnings` | Messages about values saved twice. |
| `entities` | {(kind, key): object} met so far. |
| `entity_data` | {kind: {key: {"cls", "f"}}}: the written entities. |
| `_queue` | Entities still to write. |
| `_seen` | {id(value): path where it was first met}. |
| `_keep` | Keeps those values alive, so ids aren't reused. |

- **`_met(value, path)`**: detects a value reachable from two places. Raises, or warns when not strict.
- **`ref(obj, path)`**: registers an entity and queues it. Returns `$ref`. Two different objects with the same kind and key raise an error.
- **`encode(value, path, by_value=False)`**: the recursive encoder. It handles scalars, Saveables, tuples, frozensets, lists, sets, deques, defaultdicts and dicts. Anything else raises a SaveError naming the path.
- **`_set_items(items, path, by_value)`**: encodes a set's items, sorted.
- **`_pairs(mapping, path, by_value)`**: encodes a dict as [[key, value]].
- **`drain()`**: writes every queued entity, which can queue more.

## Functions: saving

- **`collect_entities(root)`**: every entity reachable from `root`, never strict.
- **`build_save(sim, extra=None, strict=True, warnings=None)`**: the whole game as a dict. It includes the `random` module's state, so a loaded game plays on identically. Call it while holding `sim.state_lock`.

## class LoadContext

| Attribute | Meaning |
|---|---|
| `registry` | {(kind, key): object}. |
| `sim` | The simulation being loaded into. |
| `_created` | ids of objects made by this load. |
| `_hooks` | (object, extra) pairs, in fill order, for `load_extra` and `after_load`. |

- **`created(obj)`**: whether this load made the object.
- **`new(cls)`**: `cls.__new__` without `__init__`, marked as created.
- **`decode(value, path)`**: the inverse of `encode`. Unknown refs or classes raise a SaveError.
- **`decode_fields(data, path)`**: returns `(fields, extra)`.
- **`commit(obj, fields, extra, created)`**: deletes the attributes that are neither in the save nor in `NOT_SAVED`, updates `__dict__`, and queues the hooks.
- **`finish()`**: calls `load_extra` on every object, then `after_load` on every object.

## Functions: loading

- **`check_version(data)`**: raises SaveError if the data is not a save, or is another version.
- **`load_into(sim, data)`**: loads a save into the running game in three passes.
  - **Pass 1**: an object for each entity. It reuses the running game's entity with the same kind, key and class, so static data stays; otherwise it creates an empty one. The root must be `sim` itself.
  - **Pass 2**: decodes every field. It also validates the random state on a throwaway `Random`.
  - **Pass 3**: commits, sets `random`'s state, and runs `finish()`.

  Any error before pass 3 raises a SaveError and leaves the game unchanged. Returns `data["extra"]`.

## Functions: files

- **`documents_folder()`**: the real Documents folder.
  - On Windows it asks `SHGetKnownFolderPath(FOLDERID_Documents)`, so OneDrive redirection is honoured.
  - On Linux it reads `XDG_DOCUMENTS_DIR`.
  - Otherwise it uses `~/Documents`.
- **`default_save_dir()`**: `GBD_SAVE_DIR` if set (the tests set it), else `Documents/Gunboat Diplomacy/Saves`.
- **`autosave_dir(folder=None)`**: `<saves>/AutoSave`.
- **`clean_save_name(name)`**: makes a name safe as a file name.
  - Drops `.gbs`.
  - Replaces `<>:"/\|?*` and control characters with `_`.
  - Trims dots and spaces, and cuts to 60 characters.
  - Prefixes Windows reserved names (CON, COM1...) with `_`.
  - Returns "" if nothing usable is left.
- **`save_name(path)`**: the file name without `.gbs`.
- **`save_path(name, folder=None)`**: the full path. Raises "Give the save a name." on an empty name.
- **`write_save(data, path)`**: writes magic, length, meta and gzip to a `.tmp` file, then renames it into place, so a crash never leaves half a save.
- **`_read_header(raw, path)`**: checks the magic and reads the meta. A meta over 1 MiB counts as damaged.
- **`read_save_info(path)`**: the meta only, for the Load list. None if the file is unreadable.
- **`read_save(path)`**: the whole save dict.
- **`save_game(sim, path, extra=None, strict=False)`**: builds the save under the lock, prints each `[save] warning:`, and writes it.
- **`load_game(sim, path)`**: reads, checks the version, pauses, and runs `load_into` under the lock. It resumes on failure if the game was running before. On success the saved pause state applies.
- **`autosave(sim, extra=None, folder=None, keep=3)`**: writes `autosave_<date>.gbs` and deletes all but the newest `keep`, by modification time.
- **`list_saves(folder=None, autosaves=True)`**: the `.gbs` files in the folder and its AutoSave folder, newest first.
- **`is_autosave(path)`**: whether the file is in an "AutoSave" folder.
