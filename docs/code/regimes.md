# regimes.py

Regime change: a war to put a faction in power in another country, and the garrison that keeps it there. `RegimeMixin` is mixed into `diplomacy.DiplomacyManager`, so `self` is the diplomacy manager (`self.sim` the simulation). It is shown in the Diplomacy window's Relations panel.

- **Declaring it** (the player while holding diplomacy, for 1 AP and 75 IP): at peace with a country that has politics and isn't an ally, for a faction of one of its parties that doesn't hold the presidency now and has a living leader. It is a war of kind `"regime"`, fought as any war; the defender's allies are called in.
- **Won** (the defender surrenders): the faction's party governs and its leader is president, its people take the ministries they can fill, the bar goes to rule by decree (-50) and tension to 40. The new government regards the installer well; the deposed president doesn't forget. The installer gets military access and basing rights (kept while the regime lasts) and backs the faction with an influence entry, so it may intervene for it in a rising. No land changes hands.
- **The garrison**: the regime needs the installer's men on the country's land, a third of the country's own army when it was installed (at least 500). Each month with enough men stability rises 10 and tension falls 3; short of men stability falls up to 20 and tension rises up to 8, by the shortfall. At 0 the regime falls: the deposed party rises against it (or simply takes the government back if it has no rising), and the country turns on the installer. After 24 months at 75 stability or more the regime stands on its own and the troops may go home.
- A regime also ends when someone else takes the government (a rising, a presidential election, a pact) or the installer goes to war with it.

## Values

| Name | Meaning |
| --- | --- |
| `REGIME_AP`, `REGIME_IP` | 1 AP and 75 IP to declare. |
| `GARRISON_SHARE` | 0.33: the garrison needed, as a share of the country's own men when installed... |
| `GARRISON_MIN` | ...and at least 500 men. |
| `STABILITY_START` | 50: stability of a new regime. |
| `STABILITY_UP` | +10 a month with the garrison in place. |
| `STABILITY_DOWN` | -20 a month with no garrison at all, scaled by the share missing. |
| `TENSION_DOWN`, `TENSION_UP` | -3 a month with the garrison; up to +8 without, scaled the same way. |
| `SETTLE_STABILITY`, `SETTLE_MONTHS` | 24 months in a row at 75 or more and the regime stands on its own. |
| `INSTALLED_TENSION`, `INSTALLED_BALANCE` | Tension 40 and the bar at -50 when installed. |
| `GRATITUDE` | (30, 120): the new government's regard for the installer, for 120 months. |
| `DEPOSED_GRUDGE` | (-40, 60): the deposed president's opinion of the new one. |
| `FALLEN_GRUDGE` | (-40, 60): the country's regard for the installer once the regime falls. |
| `BACKED_INFLUENCE` | 50: the installer's influence entry for the faction (base 25, intervention threshold 75). |

Saved state on the diplomacy manager:
- `regimes`: list of dicts, one per regime: `by` (installer), `nation`, `party`, `faction`, `deposed` (the party it replaced), `since` (date), `needed` (garrison men), `stability`, `months`, `settled_months` (months in a row at 75+), `settled` (True once it stands alone).
- `regime_aims`: `{war id: {by, nation, faction}}`, the aim of each regime-change war.
- Pacts of access and basing made by a regime carry `"regime": True`, so they aren't withdrawn while it lasts.

## `RegimeMixin` methods

- **`_regime_state()`**: makes `regimes` and `regime_aims` if missing; returns self.
- **`regime_factions(by, nation)`**: the factions that could be put in power: those of the country's parties with a living leader, not the president's faction and not a navy faction.
- **`regime_of(nation)`**: the regime standing in the country, or None.
- **`can_regime_change(by, nation, faction_id, by_player=True)`**: `(ok, reason)`. It needs: the country has politics; both are governments that can deal; they aren't at war already or allied; no regime of ours there already; a valid faction. For the player it also needs control of diplomacy and 1 AP and 75 IP.
- **`declare_regime_change(by, nation, faction_id, by_player=True)`**: pays, creates the `War` (kind `regime`), records its aim, announces it (popup, `sim.announce_war`), ends access and basing between them, calls in allies (`check_calls`). Returns `(ok, text)`.
- **`regime_peace(war, winners)`**: called by `make_peace`. If the war was a regime change the installer won, installs the faction and returns the text; otherwise None.
- **`install_regime(by, nation, faction_id)`**: puts the faction's party in government and its leader as head of state, sets the bar and tension, forms a new cabinet with the faction's best people (`politics.new_government`, `best_minister`, `appoint_minister`), and costs the old president 30 influence. Then it records the regime with its garrison, adds the regard, the access and basing pacts (basing only if the country has ports) and the influence entry. Returns the text.
- **`garrison(regime)`**: the installer's men standing on the country's land.
- **`regime_text(regime)`**: one line for the window: the faction, stability and garrison against need, or "stand on their own".
- **`regimes_month()`**: monthly. Ends a regime whose party no longer governs or that is at war with its installer. Otherwise moves stability and tension by the garrison's share, counts the settled months, makes the regime fall at 0, or settles it after 24 months at 75+ (its pacts become ordinary).
- **`_end_regime(regime, how)`**: removes the regime, makes its pacts ordinary and logs it ("is gone", "falls").
- **`_fall(regime, state)`**: the regime falls. The country holds it against the installer. The deposed party rises if it has a rising (`rebel_tag`) and no civil war is on; otherwise it takes the government back (its leader president, a new cabinet) and the access and basing pacts are ended by the country.
