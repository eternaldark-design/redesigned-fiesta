"""Rutas y constantes globales del proyecto."""

from __future__ import annotations

import os
from pathlib import Path

# Raíz del proyecto (carpeta quantlab/). Se puede sobrescribir con QUANTLAB_HOME.
PROJECT_ROOT = Path(os.environ.get("QUANTLAB_HOME", Path(__file__).resolve().parents[2]))
DATA_DIR = PROJECT_ROOT / "data"
CACHE_DIR = DATA_DIR / "cache"
REPORTS_DIR = PROJECT_ROOT / "reports"
PAPER_DIR = PROJECT_ROOT / "paper_trading"

# Cripto cotiza 24/7: se anualiza con 365 días (acciones usarían 252).
CRYPTO_PERIODS_PER_YEAR = 365

# Universo cripto por defecto. ADVERTENCIA: sesgo de supervivencia. Son monedas que
# HOY siguen existiendo y tienen datos en Yahoo; monedas que colapsaron (LUNA, FTT, ...)
# no están, lo que infla cualquier resultado histórico sobre este universo.
DEFAULT_CRYPTO_UNIVERSE = [
    "BTC-USD",
    "ETH-USD",
    "XRP-USD",
    "LTC-USD",
    "BCH-USD",
    "ADA-USD",
    "XLM-USD",
    "DOGE-USD",
]
