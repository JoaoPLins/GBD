# nations.py

Nations, loaded from `QgizFiles/nations.json`. A nation is anything with a tag that can own land or act: countries (Brazil, Argentina, Uruguay), states and provinces inside them (Rio Grande do Sul, Corrientes, Entre Ríos), rebel nations made during play (a rising, a coup), and foreign powers off the map (Britain, France...). A state's or province's country is its root (`parent`); `Simulation._get_root_nation_tag` finds it. Both classes are `Saveable`.

## `nations.json`

A list under `nations`. Each entry:

| Field | Meaning |
| --- | --- |
| `tag` | Short code (BRA, ARG, URU, COR, ETR, RGS, GBR, FRA, GER, BEL, ITA, USA, CHL, PAR). |
| `class` | `major` (Argentina, Brazil), `minor` (Uruguay, states, provinces) or `foreign` (powers off the map). Used by diplomacy: majors back factions in small nations. |
| `language` | `es`, `pt`, `en`, `fr`, `de`, `it`: for names (`names.csv`). |
| `name` | Full name. |
| `type` | `nation`, `state`, `province`, `offmap` (no land; ships reach it by leaving the map) or, made in play, `rebel`. |
| `color` | Map colour, an RGB tuple written as a string. |
| `government` | Description of the government (text only). |
| `parties` | Old party placeholders; the real parties are in `politics.json`. |
| `substates` | Tags of the states and provinces under it. |
| `parent` | The country of a state or province. |
| `capital`, `capital_id` | The capital's name and province id (a string; empty when off the map, as Rio de Janeiro is). |
| `flag` | Path of the flag image. |
| `_note` | A comment. |

Fields not listed in the class go into `Nation.extra` (`class`, `language`, `color`, and others added in play such as `rebel_of`).

## `Nation`

| Attribute | Meaning |
| --- | --- |
| `tag`, `name`, `type`, `capital`, `capital_id`, `government`, `parties`, `substates`, `parent`, `flag` | As in the JSON. |
| `extra` | Every other field of the JSON entry (or keyword passed). |
| `offmap` (property) | True for a foreign power with no land on the map. |

- **`save_key()`**: the tag.
- **`__repr__()`**, **`__str__()`**: "Nation(tag=..., ...)" and "Name (TAG)".
- **`to_dict()`**: the nation back as a dict like the JSON (empty fields left out, `extra` merged in).
- **`return_capital_id_int()`**: the capital's province id as an int, or None if empty or not a number (with a warning).

## `NationManager`

| Attribute | Meaning |
| --- | --- |
| `nations` | `{tag: Nation}`. |

- **`save_key()`**: "nations".
- **`load_from_json(filepath)`**: reads the file and adds every nation (FileNotFoundError if missing).
- **`_create_nation_from_dict(data)`** (static): a `Nation` from one JSON entry, unknown fields into `extra`.
- **`get_nation(tag)`**: the nation, or None.
- **`get_all_nations()`**: every nation, off-map ones included.
- **`get_map_nations()`**: the nations with a place on the map (not `offmap`).
- **`get_by_type(nation_type)`**: the nations of one type.
- **`get_substates(nation_tag)`**: the nation's states and provinces as `Nation` objects.

Run as a script, it loads the file and prints the nations and Brazil's substates.
