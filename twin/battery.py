"""Resolve the configured energy capacity for new and historical recordings."""
import math
from pathlib import Path

def capacity_wh(config):
    rover = config.get('rover', {})
    value = rover.get('battery_wh', config.get('battery_wh', config.get('battery')))
    if value is None:
        import yaml
        path = Path(__file__).resolve().parents[1] / 'configs/farm.yaml'
        value = yaml.safe_load(path.read_text())['rover']['battery_wh']
    capacity = float(value)
    if not math.isfinite(capacity) or capacity <= 0:
        raise ValueError('battery_wh must be finite and positive')
    return capacity
