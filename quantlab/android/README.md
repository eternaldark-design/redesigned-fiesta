# quantlab para Android (APK)

App Android que muestra, con ejemplos interactivos, lo investigado en las fases 1 y 2.
**Todo corre en el teléfono y sin conexión:** la app no tiene permiso de Internet, no
conecta con ningún exchange y no puede enviar órdenes.

> ⚠️ Los resultados y las operaciones que muestra son **ilustrativos e hipotéticos**
> (backtests con datos históricos). No son asesoría financiera. Las decisiones de
> inversión son tuyas; con montos importantes consulta a un profesional regulado.

## Pantallas (v0.5.0, con el aspecto de una plataforma de gráficos financieros)

| Pestaña | Qué hace |
|---|---|
| **Lista** | Lista de seguimiento con 8 criptos: último precio, variación diaria y minigráfico de 60 días. Toca una para abrir su gráfico. |
| **Gráfico** | Pantalla completa con símbolo y cotización arriba; temporalidades 1D, 1S y 1M; tipos de gráfico (velas, velas huecas, barras, línea, área, Heikin Ashi); **ƒx Indicadores** (SMA 20/50, EMA 20, Bandas de Bollinger, volumen, RSI y MACD en sus propios paneles, más las señales de las estrategias de quantlab); líneas horizontales dibujables; rangos 1M a Todo; marca de agua del símbolo. Al tocar una vela, la app la explica en una hoja inferior. |
| **Aprender** | 9 clases para principiantes con ejemplos sobre velas reales y prácticas generadas con las mismas velas (el futuro se revela al responder). Guarda tu progreso. |
| **Práctica** | "Replay": fecha al azar del pasado, **futuro oculto**; compras, vendes o esperas vela a vela con costos y stop opcional, y al final te comparas con comprar y mantener. |
| **Más** | Probar estrategias (backtest), resultados de la investigación, laboratorio QAOA, qué es cuántico de verdad, tema claro u oscuro y aviso de riesgo. |

El botón Atrás de Android cierra la hoja abierta o vuelve a la pantalla anterior.

Los gráficos de velas usan **TradingView Lightweight Charts™ v5.2.1** (Apache 2.0, © TradingView, Inc.,
https://www.tradingview.com/), empaquetada sin modificar en `assets/www/vendor/` con su licencia y nota de
atribución. El logotipo de atribución del gráfico y la pantalla "Acerca de" cumplen el requisito de la licencia.
quantlab es un proyecto independiente y no está afiliado a TradingView; solo usa su librería de código abierto y un estilo visual parecido, sin su nombre ni sus marcas (salvo la atribución que exige la licencia).

## Instalar el APK

1. Copia `dist/quantlab-0.5.0.apk` al teléfono (Android 7.0 o superior).
2. Ábrelo y permite "instalar apps de origen desconocido" para el gestor de archivos o el navegador.
3. Verificación opcional: `sha256sum quantlab-0.5.0.apk` debe coincidir con `dist/quantlab-0.5.0.apk.sha256`.

El APK está firmado con una **clave de depuración**. Sirve para instalarlo a mano, pero
no para publicarlo en Google Play. Una versión futura firmada con otra clave puede pedir
que desinstales la anterior.

## Cómo está hecho

* `app/src/main/java/.../MainActivity.java`: contenedor nativo mínimo (un WebView).
  Solo deja navegar por los archivos empaquetados.
* `app/src/main/assets/www/js/core.js`: **port a JavaScript del motor de Python** (backtest,
  costos, estrategias, métricas y simulador QAOA de vector de estado).
* `js/market.js` (velas diarias, semanales y mensuales, indicadores, explicador de velas, cotizaciones), `js/lessons.js` (clases y generadores de práctica),
  `js/tv.js` (gráfico con tipos, paneles e indicadores) y `js/ui-*.js` (pantallas: lista, gráfico, aprender, práctica, más, estrategias, investigación).
* `tests/lessons.test.js`: genera las prácticas de las 9 clases con 60 semillas y verifica que no haya opciones
  repetidas, valores inválidos ni fechas fuera de los datos, y que las respuestas calculables sean correctas.
* `tests/core.test.js`: también compara SMA, EMA, RSI, Bandas de Bollinger y MACD con pandas, y valida las velas semanales, mensuales y Heikin Ashi. Además comprueba que el motor JS reproduce **exactamente** al de Python
  (error relativo < 1e-8; en la práctica ~1e-14) en 14 casos de BTC y ETH.
* `app/src/main/assets/www/data/*.js`: precios y resultados, generados por `scripts/export_app_data.py`.

## Compilar

```bash
cd quantlab
python scripts/export_app_data.py          # regenera datos y casos golden (usa la caché; --refresh para actualizar)
node android/tests/core.test.js            # motor JS == motor Python
node android/tests/lessons.test.js         # clases y prácticas válidas
cd android
echo "sdk.dir=/ruta/a/android-sdk" > local.properties   # o variable ANDROID_HOME
./gradlew assembleDebug                    # -> app/build/outputs/apk/debug/app-debug.apk
```

Requiere JDK 17+ y el Android SDK (plataforma 35, build-tools 35).

## Limitaciones

* Los datos están **congelados** en la fecha de exportación (último dato: 2026-12-02); la app no los actualiza.
* Los patrones de velas y los indicadores se explican como descripción, no como predicción.
* El simulador opera un solo activo. Las carteras (fuerza bruta y QAOA) en el universo point-in-time
  se muestran precalculadas en Resultados; el laboratorio QAOA usa 8 monedas que aún cotizan (sesgo de supervivencia).
* QAOA en la app usa 1 capa y búsqueda en grilla de (γ, β). En Python se usan 2 capas y COBYLA.
* Los presets de costos son supuestos ilustrativos.
