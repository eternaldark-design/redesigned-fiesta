"""Salvaguarda para la ejecución con dinero real. DESACTIVADA POR DEFECTO.

Este proyecto NO incluye ningún conector a un broker o exchange. Este módulo solo
define la barrera que cualquier conector futuro deberá atravesar:

1. La variable de entorno ``QUANTLAB_ENABLE_LIVE`` debe valer exactamente ``"1"``.
2. El usuario debe escribir a mano la frase de confirmación, que incluye el monto máximo.
3. Aun así, ``submit_live_order`` lanza ``NotImplementedError``: conectar dinero
   real es una decisión deliberada que requiere escribir y revisar ese código.

Antes de operar con dinero real: meses de paper trading, revisión de los
resultados fuera de muestra y, con montos importantes, consulta con un
profesional regulado (en Perú, supervisado por la SMV).
"""

from __future__ import annotations

import os

CONFIRM_TEMPLATE = "ENTIENDO EL RIESGO Y AUTORIZO HASTA {max_usd} USD"


class LiveTradingDisabled(RuntimeError):
    pass


def live_enabled() -> bool:
    return os.environ.get("QUANTLAB_ENABLE_LIVE") == "1"


def require_live_confirmation(max_usd: float, input_fn=input) -> None:
    """Exige la variable de entorno y la confirmación escrita. Lanza si falta cualquiera."""
    if not live_enabled():
        raise LiveTradingDisabled(
            "La ejecución real está desactivada (QUANTLAB_ENABLE_LIVE != '1'). Usa el modo paper."
        )
    phrase = CONFIRM_TEMPLATE.format(max_usd=int(max_usd))
    answer = input_fn(f"Para continuar escribe exactamente:\n  {phrase}\n> ")
    if answer.strip() != phrase:
        raise LiveTradingDisabled("Confirmación incorrecta. No se enviará ninguna orden.")


def submit_live_order(*args, **kwargs):
    require_live_confirmation(kwargs.get("max_usd", 0))
    raise NotImplementedError(
        "No hay conector de broker implementado a propósito. La fase 1 es solo investigación y paper trading."
    )
