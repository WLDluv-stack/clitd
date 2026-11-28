"""Simulador ASCII de lluvia, nieve, fuego y música en Python puro."""

from .app import main
from .audio import AudioAnalyzer, AudioSnapshot
from .simulations import (
    FireSimulation,
    MusicSimulation,
    RainSimulation,
    SnowSimulation,
    create_simulation,
)
from .styles import STYLES, StyleConfig, get_style

__all__ = [
    "AudioAnalyzer",
    "AudioSnapshot",
    "FireSimulation",
    "MusicSimulation",
    "RainSimulation",
    "SnowSimulation",
    "STYLES",
    "StyleConfig",
    "create_simulation",
    "get_style",
    "main",
]
