"""Interfaz común de estrategias.

Contrato:

* Entrada: ``prices``, un panel de cierres (fechas x activos).
* Salida: DataFrame con la misma forma y valores en [-1, 1] (señal o peso
  deseado). La fila t solo puede depender de ``prices.loc[:t]``. Esto lo
  verifican las pruebas de causalidad en ``tests/test_strategies.py``.
* El tamaño final de la posición (volatilidad objetivo, topes) y la ejecución
  con retraso son responsabilidad del motor, no de la estrategia.
"""

from __future__ import annotations

import dataclasses
from abc import ABC, abstractmethod
from typing import ClassVar

import pandas as pd


class Strategy(ABC):
    """Clase base. Las subclases concretas son dataclasses cuyos campos son los parámetros."""

    name: ClassVar[str] = "base"

    @abstractmethod
    def generate_signals(self, prices: pd.DataFrame) -> pd.DataFrame:
        """Devuelve señales/pesos causales con la misma forma que ``prices``."""

    def get_params(self) -> dict:
        return {f.name: getattr(self, f.name) for f in dataclasses.fields(self) if f.init}

    def with_params(self, **params) -> "Strategy":
        return dataclasses.replace(self, **params)

    def label(self) -> str:
        params = ", ".join(f"{k}={v}" for k, v in self.get_params().items())
        return f"{self.name}({params})"
