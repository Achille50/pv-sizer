import math

from engine.errors import UserError

MAX_LOSS = 0.5                  # one line above 50 % is almost certainly a typing mistake
MIN_PERFORMANCE_RATIO = 0.3     # below this the budget is outside any realistic design

# Planning assumptions (editable): the fraction of energy lost at each stage.
OFFGRID_LOSSES = {
    "temperature": 0.08,
    "soiling": 0.03,
    "mismatch": 0.02,
    "dc_wiring": 0.02,
    "charge_controller": 0.03,
    "battery": 0.10,    # assumes all the energy passes through the battery (conservative)
    "inverter": 0.05,
    "other": 0.03,      # availability, ageing, shading
}
GRID_LOSSES = {
    "temperature": 0.08,
    "soiling": 0.03,
    "mismatch": 0.02,
    "dc_wiring": 0.02,
    "inverter": 0.03,
    "other": 0.03,
}
LOSS_NAMES = {"offgrid": tuple(OFFGRID_LOSSES), "grid": tuple(GRID_LOSSES)}


def default_losses(kind):
    """A copy of the default loss budget for "offgrid" or "grid"."""
    return dict({"offgrid": OFFGRID_LOSSES, "grid": GRID_LOSSES}[kind])


def validate_losses(losses):
    if not isinstance(losses, dict) or not losses:
        raise ValueError("losses must be a non-empty dict of name -> fraction")
    for name, value in losses.items():
        if (isinstance(value, bool) or not isinstance(value, (int, float))
                or not 0 <= value <= MAX_LOSS):
            raise UserError("err.loss_range", loss=name, max=int(MAX_LOSS * 100))


def performance_ratio_from_losses(losses):
    """PR = product of (1 - loss) over every line of the budget."""
    validate_losses(losses)
    ratio = math.prod(1 - value for value in losses.values())
    if ratio < MIN_PERFORMANCE_RATIO:
        raise UserError("err.loss_total", ratio=round(ratio, 3))
    return round(ratio, 6)