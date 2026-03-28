from . import aave, dydx, gains_network, gmx, morpho
from .registry import registry

_LOADED = False


def load_plugins():
    global _LOADED
    if _LOADED:
        return
    for module in (gmx, gains_network, dydx, aave, morpho):
        module.register(registry)
    _LOADED = True
