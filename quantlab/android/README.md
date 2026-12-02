# quantlab para Android (APK)

App Android que muestra, con ejemplos interactivos, lo investigado en las fases 1 y 2.
**Todo corre en el teléfono y sin conexión:** la app no tiene permiso de Internet, no
conecta con ningún exchange y no puede enviar órdenes.

> ⚠️ Los resultados y las operaciones que muestra son **ilustrativos e hipotéticos**
> (backtests con datos históricos). No son asesoría financiera. Las decisiones de
> inversión son tuyas; con montos importantes consulta a un profesional regulado.

## Pantallas

| Pantalla | Qué hace |
|---|---|
| **Inicio** | Aviso de riesgo, qué parte es cuántica de verdad y los hallazgos principales. |
| **Simulador** | Backtest en el teléfono de cruce de medias, interferencia espectral o "siempre largo" sobre BTC o ETH, con 3 modelos de costos, capital y período elegibles. Muestra la curva de capital frente a comprar y mantener, el drawdown, las métricas, las operaciones de ejemplo (etiquetadas como hipotéticas) y, para la estrategia espectral, la superposición ψ y la visibilidad V. |
| **QAOA** | Simula un circuito QAOA de 8 qubits que elige 3 de 8 criptos en la fecha que elijas y lo compara con la fuerza bruta exacta y con lo que pasó en los 30 días siguientes. |
| **Resultados** | Walk-forward con bootstrap, PBO, sesgo de supervivencia, costos y resultados en soles. |

## Instalar el APK

1. Copia `dist/quantlab-0.3.0.apk` al teléfono (Android 7.0 o superior).
2. Ábrelo y permite "instalar apps de origen desconocido" para el gestor de archivos o el navegador.
3. Verificación opcional: `sha256sum quantlab-0.3.0.apk` debe coincidir con `dist/quantlab-0.3.0.apk.sha256`.

El APK está firmado con una **clave de depuración**. Sirve para instalarlo a mano, pero
no para publicarlo en Google Play. Una versión futura firmada con otra clave puede pedir
que desinstales la anterior.

## Cómo está hecho

* `app/src/main/java/.../MainActivity.java`: contenedor nativo mínimo (un WebView).
  Solo deja navegar por los archivos empaquetados.
* `app/src/main/assets/www/js/core.js`: **port a JavaScript del motor de Python** (backtest,
  costos, estrategias, métricas y simulador QAOA de vector de estado).
* `tests/core.test.js`: comprueba que el motor JS reproduce **exactamente** al de Python
  (error relativo < 1e-8; en la práctica ~1e-14) en 14 casos de BTC y ETH.
* `app/src/main/assets/www/data/*.js`: precios y resultados, generados por `scripts/export_app_data.py`.

## Compilar

```bash
cd quantlab
python scripts/export_app_data.py          # regenera datos y casos golden (usa la caché; --refresh para actualizar)
node android/tests/core.test.js            # motor JS == motor Python
cd android
echo "sdk.dir=/ruta/a/android-sdk" > local.properties   # o variable ANDROID_HOME
./gradlew assembleDebug                    # -> app/build/outputs/apk/debug/app-debug.apk
```

Requiere JDK 17+ y el Android SDK (plataforma 35, build-tools 35).

## Limitaciones

* Los datos están **congelados** en la fecha de exportación (último dato: 2026-12-02); la app no los actualiza.
* El simulador opera un solo activo. Las carteras (fuerza bruta y QAOA) en el universo point-in-time
  se muestran precalculadas en Resultados; el laboratorio QAOA usa 8 monedas que aún cotizan (sesgo de supervivencia).
* QAOA en la app usa 1 capa y búsqueda en grilla de (γ, β). En Python se usan 2 capas y COBYLA.
* Los presets de costos son supuestos ilustrativos.
