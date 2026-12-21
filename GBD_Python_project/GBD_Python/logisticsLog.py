"""The logistics log: the supply planner's working notes (hubs, stockpiles, trains, columns,
units drawing and loading supply). Printed to the terminal only while the debug console's
LOGI command has turned it on; off by default, and not saved."""

ENABLED = False


def enabled():
	return ENABLED


def set_enabled(on):
	global ENABLED
	ENABLED = bool(on)
	return ENABLED


def log(text):
	if ENABLED:
		print(text)
