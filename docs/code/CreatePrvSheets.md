# QgizFiles/CreatePrvSheets.py

A map-data tool, run by hand, not by the game. From `provinces.geojson` (exported from the QGIS project) it works out which provinces border each other and writes `nearby_provinces.csv`, the adjacency the game moves on. It can also write `province_centers.csv`.

Run: `python CreatePrvSheets.py` from `QgizFiles/`. The main block only runs `find_nearby_provinces` (threshold 5); `create_province_centers_csv` has to be called by hand.

## Output files

- `nearby_provinces.csv`: `province_id`, `province_name`, `nearby_provinces` (the neighbours' ids, separated by commas).
- `province_centers.csv`: `province_id`, `center_x`, `center_y` (map coordinates, 6 decimals).

## Functions

- **`calculate_polygon_centroid(polygon)`**: the average of a ring's vertices (not a true area centroid); `(0, 0)` for an empty one.
- **`calculate_province_center(geometry)`**: a Polygon's or MultiPolygon's centre: the average of its parts' outer-ring centroids.
- **`point_to_line_distance(point, line_start, line_end)`**: distance from a point to a segment. Not used by the rest of the script.
- **`edges_share_segment(edge1, edge2, threshold)`**: True if two edges lie on the same line (cross products under 1e-6) and overlap for more than a point. Inner helpers: `cross_product(o, a, b)` and `are_collinear(p1, p2, p3, p4)`.
- **`polygons_touching(poly1_coords, poly2_coords, threshold)`**: True if two MultiPolygons share at least one edge segment, so meeting at a corner doesn't count. `threshold` isn't used: provinces must share edges exactly, as the QGIS snapping makes them. Inner helper `get_all_edges(coords)` lists every ring's segments.
- **`find_nearby_provinces(geojson_file, output_csv, border_threshold=10)`**: reads each feature's `id`, `p_name` and geometry, compares every pair (slow: every edge against every edge) and writes `nearby_provinces.csv` sorted by id.
- **`create_province_centers_csv(geojson_file, output_csv)`**: writes `province_centers.csv`.
- **`create_prv_sheets(json_file, output_file)`**: an empty placeholder.
