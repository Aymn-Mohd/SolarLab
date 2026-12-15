"""SolarLab v0.8-dev CPU farm generator and tile cache (Opus boundary: v8/farm/).

    from v8.farm import Farm, TileCache
    farm = Farm(dict(seed=100, rows=5, columns=12, pitch=6.0, terrain='flat'))
    cache = TileCache(farm, tile_m=8., radius_m=10.)
    newly_loaded = cache.update(x, y, vx, vy)
"""
from .layout import Farm, FarmError, VERSION, footprint, obb_overlap
from .ledger import SiteLedger
from .terrain import Terrain
from .tiles import TileCache

__all__ = ['Farm', 'FarmError', 'TileCache', 'Terrain', 'SiteLedger', 'VERSION', 'footprint', 'obb_overlap']
