from .base import Strategy
from .ma_cross import MovingAverageCross
from .spectral_interference import SpectralInterference
from .variational_portfolio import BruteForceSelector, QAOASelector, VariationalPortfolio


class AlwaysLong(Strategy):
    """Señal constante +1: con el mismo motor da el benchmark 'comprar y mantener con vol-target'.

    Sirve para separar el aporte del timing del aporte del tamaño por volatilidad.
    """

    name = "always_long"

    def generate_signals(self, prices):
        return (prices * 0 + 1.0).fillna(0.0)

    def get_params(self):
        return {}


STRATEGIES = {
    "ma_cross": MovingAverageCross,
    "spectral_interference": SpectralInterference,
    "variational_portfolio": VariationalPortfolio,
    "always_long": AlwaysLong,
}

__all__ = [
    "Strategy",
    "AlwaysLong",
    "MovingAverageCross",
    "SpectralInterference",
    "VariationalPortfolio",
    "QAOASelector",
    "BruteForceSelector",
    "STRATEGIES",
]
