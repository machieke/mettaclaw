from . import aave, aster, dydx, gains_network, gmx, hyperliquid, lighter, morpho
from .registry import registry

_LOADED = False


def load_plugins():
    global _LOADED
    if _LOADED:
        return
    for module in (gmx, gains_network, dydx, hyperliquid, aster, lighter, aave, morpho):
        module.register(registry)
    _LOADED = True
