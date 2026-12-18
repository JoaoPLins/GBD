# uiTheme.py

The visual theme, in the style of a classic grand-strategy wargame: muted paper-map colours, dark steel panels, and unit counters with NATO-style military symbols. Pure pygame, no images. Every window and the map draw with these colours and helpers.

## Values (palette)

| Name | Meaning |
| --- | --- |
| `Color` | Type alias: an RGB tuple. |
| `PAPER` | The paper tone nation colours are mixed toward on the map. |
| `SEA`, `SEA_BORDER` | Sea provinces in the playable area and their borders. |
| `OUT_OF_PLAY`, `OUT_OF_PLAY_BG` | Tint for the rest of the continent, and the colour behind everything. |
| `NATION_BORDER` | Borders between nations. |
| `SELECT_GOLD` | Selection outline. |
| `PANEL_TOP`, `PANEL_BOTTOM` | The steel gradient of panels, top to bottom. |
| `PANEL_EDGE_LIGHT`, `PANEL_EDGE_DARK` | Bevel edges. |
| `PANEL_TEXT`, `PANEL_TEXT_DIM`, `PANEL_HEADER` | Normal, secondary and gold header text. |
| `PANEL_SECTION` | Background of recessed boxes inside panels. |
| `COUNTER_SYMBOL_BG`, `COUNTER_INK` | The white symbol box on a unit counter and its ink. |
| `TERRAIN_COLORS` | Terrain map mode by terrain code: 0 water, 1 flatlands, 2 hills, 3 mountains. |
| `TERRAIN_NAMES` | Names of terrain codes 1–3. |
| `NO_DATA` | Grey for provinces with no data in a map mode. |

## Functions

- **`mix(a, b, t)`**: colour a blended toward b by t (0–1).
- **`shade(color, factor)`**: colour scaled by factor, clamped to 0–255.
- **`map_land_color(nation_color)`**: a nation's colour as drawn on the map: 38% toward paper, slightly darker.
- **`fogged(color)`**: land outside our sight: greyer and darker, keeping a hint of its colour.
- **`supply_color(stock, capacity)`**: supply map mode: red when empty, amber-to-green as it fills to the storage capacity, orange when over capacity (supply spoiling).
- **`ramp_color(fraction)`**: parchment to deep brown, for amounts such as population.
- **`counter_body_color(nation_color)`**: the body colour of a unit counter.
- **`make_paper_texture(size, seed=1909)`**: a grey grain-and-blotch texture, blitted over the map with `BLEND_MULT` for the paper look. Seeded, so it is the same every run.
- **`make_steel_panel(size)`**: a panel surface: vertical steel gradient, fine brushed lines and a bevel.
- **`draw_bevel(surface, rect, inset=False)`**: light top-left and dark bottom-right edges (reversed when inset).
- **`draw_section(surface, rect)`**: a recessed box inside a panel.
- **`draw_header_bar(surface, rect, text, font)`**: a title strip with gold text.
- **`draw_button(surface, rect, text, font, enabled=True, accent=None)`**: a bevelled gradient button in the accent colour (grey without one, darker and dim text when disabled).
- **`draw_text_with_halo(surface, font, text, center, color, halo)`**: a map label, dark text with a light outline so it reads on any colour. Returns its rect.
- **`draw_unit_symbol(surface, rect, type_key, font)`**: the military symbol for a unit type in a white box: "infantry" a cross, "militia" a cross with M, "mountaineer" a cross with a peak, "cav" a diagonal, "arty" a dot, "hq" the letters HQ, "logi" a bar near the bottom, "engineer" a bridge sign, anything else "?".
- **`strength_color(fraction)`**: green when full, through yellow, to red when empty (strength bars).
