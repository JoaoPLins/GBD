# gameMap.py

The map. It holds two views of every province:

- **The map data**: a dict per province read from `provinces.geojson`, with its polygons, neighbours and centre. The drawing code reads these.
- **The game object**: a `provinces.Province` per province, with its population, buildings, supply and units. The simulation reads these.

The file also holds the rail network (`Rails`).

## `Map(Saveable)`

It is saved as `"map"`. The static data (`provinces`, the indexes) is not saved: a load keeps the running game's copy. The province dicts' changing keys, everything but `STATIC_PROVINCE_KEYS`, are saved apart in `$extra.province_data`.

| Value | Meaning |
| --- | --- |
| `STATIC_PROVINCE_KEYS` | `("polygons", "nearby_provinces", "center")`: keys of a province dict that come from the map files and never change. |

| Attribute | Meaning |
| --- | --- |
| `center_x`, `center_y` | The map's centre, given by the game when the map is made. |
| `provinces` | The province dicts, in file order. See below. |
| `provinceObjects` | The `Province` objects, in the same order. |
| `_province_index` | `{id: province dict}`. |
| `_province_objects_index` | `{id: Province}`. |
| `rails` | The `Rails` network. |
| `control_version` | Goes up by one each time a province changes controller. The drawing code uses it to know when to redraw the political map. |

**A province dict** has these keys:

| Key | Meaning |
| --- | --- |
| `id` | Province id. |
| `name` | From `p_name`, else `name`, else "Province N". |
| `polygons` | A list of outer rings of `[x, y]` points. A MultiPolygon gives several. |
| `terrain` | Terrain code. |
| `is_water` | True for sea, river or lagoon. |
| `is_coastal` | Read from the geojson field `is_costal` (sic). |
| `owner` | Nation tag. |
| `controler` | Controlling nation tag (sic). |
| `nearby_provinces` | Ids of the neighbouring provinces, land and water. |
| `center` | `(x, y)` from the centres CSV. |

**Saving and loading**

- **`save_key()`**: `"map"`.
- **`save_extra()`**: `{"province_data": {id: the dict minus the static keys}}`.
- **`load_extra(extra, ctx)`**: writes those values back into the running game's dicts.
- **`after_load(ctx)`**: rebuilds `_province_objects_index`.

**Loading the map**

- **`load_provinces(geojson_file, nearby_csv_file, centers_csv_file)`**: reads every feature into a dict and a `Province` (with owner, controller, water, coast and terrain). Then it loads the neighbours and centres from the two CSVs.
- **`_load_nearby_from_csv(csv_file)`**: reads the columns `province_id` and `nearby_provinces` (a comma-separated list of ids).
- **`_load_centers_from_csv(csv_file)`**: reads the columns `province_id`, `center_x` and `center_y`.
- **`load_population(csv_file)`**: reads the columns `id` and `population` into each `Province` (`define_population`).
- **`set_capitals_from_nations(nation_manager)`**: marks each nation's `capital_id` province as a capital.
- **`load_rails(csv_file)`**: loads the `Rails` network. Then it sets `hasRailroad` and `railid` (the rail ids) on every province the network passes through.

**Finding provinces**

- **`_calculate_centroid(polygon)`**: the average of a polygon's points.
- **`_calculate_province_center(province)`**: the fallback when a province has no centre in the CSV: the average of its polygons' centroids. It prints a warning.
- **`get_province_center(province_or_id)`**: the province's centre, from the CSV or the fallback, which is then cached. Returns (0, 0) if there is no such province.
- **`get_all_provinces()`**: a copy of the dict list.
- **`get_province_by_id(id)`**: the dict for that id.
- **`get_province_object_by_id(id)`**: the `Province` for that id.
- **`get_bbox(province)`**: `(min_x, min_y, max_x, max_y)` of one province, or of the whole map. Used for zooming.
- **`get_province_at_point(x, y)`**: the province whose polygon contains the point (shapely), or None.
- **`get_nearby_provinces(id)`**: the neighbours' dicts.

**Control**

- **`set_province_controller(province_id, nation_tag)`**: changes who controls a province. It updates both the `Province` and the dict, and raises `control_version`.

**Startup and the daily step**

- **`initialize_startup_provinces()`**: `load_extra_data()` on every province. This must run before the units are loaded.
- **`run_daily_province_simulation(equipment_types)`**: `sim_update` on every province, once a day.
- **`initialize_startup_unit_province_data(armies)`**: run once while loading.
  - It rebuilds every province's `units_in_here` (the units standing there) and `units_from_here` (the units whose home it is).
  - It adds each unit's soldiers to its home's soldier count.
  - It gives every province that is a unit's location or home an army base (building type 5) if it has none, and recalculates its maximum supply.
  - It returns the number of bases added.
- **`ensure_armybases_for_units(armies)`**: an old name for the same function.

**Rails**

- **`get_all_rails()`**, **`get_rail_by_id(id)`**, **`get_rails_in_province(id)`**, **`get_rail_point_health(id)`**: these pass through to `Rails`.
- **`get_rail_neighbors(province_id)`**: the provinces next to this one along any line through it.
- **`find_rail_path(start, destination, blocked)`**: the shortest path by rail alone (BFS), as a list of province ids from start to destination, or `[]` if there is none. Provinces in `blocked` (for supply, the enemy-held ones) are never entered.

## `Rails(Saveable)`

It is saved as `"rails"`. The indexes are rebuilt after a load.

| Attribute | Meaning |
| --- | --- |
| `rails` | The lines. See below. |
| `_rail_index` | `{rail id: line}`. |
| `_province_rail_index` | `{province id: [rail ids]}`. |

**A line** is a dict with these keys:

| Key | Meaning |
| --- | --- |
| `id` | Rail id. |
| `junctions` | Ids of the provinces where it meets other lines. |
| `points` | The provinces it passes through, in order. |
| `point_health` | The health of each point (100 when undamaged), at the same index as `points`. |

- **`save_key()`**: `"rails"`.
- **`after_load(ctx)`**: rebuilds both indexes.
- **`_to_int(value)`**: converts a value to an int, or returns None.
- **`_parse_csv_int_list(value)`**: `"1, 2,3"` becomes `[1, 2, 3]`. Bad items are skipped.
- **`load_rails(csv_file)`**: reads `starting_rails.csv`. Its columns are:

  | Column | Meaning | Also accepted |
  | --- | --- | --- |
  | `Rail_ID` | The line's id. | `rail_id`, `id` |
  | `Rail Junctions` | A comma-separated list of junction province ids. | `rail_junctions`, `junctions` |
  | `P1` ... `Pn` | The provinces along the line, in order. | A single `province_id` per row (the old format). |

  Rows without an id or without any points are skipped.
- **`get_all_rails()`**: a copy of the list of lines.
- **`get_rail_by_id(id)`**: the line with that id.
- **`get_rails_in_province(id)`**: the lines through that province.
- **`get_rail_point_health(id)`**: the line's `point_health`.
