# Modelos "inspirados en cuántica": qué es física, qué es analogía y qué es marketing

Este documento acompaña al código de `src/quantlab/strategies/`. Las ecuaciones
completas están también en los docstrings de cada módulo.

## Resumen honesto

| Componente | Física cuántica real | Analogía matemática | Marketing si se vende como... |
|---|---|---|---|
| Superposición de amplitudes complejas ψ = Σ a_k | No: es análisis de Fourier, el mismo de la óptica clásica y el procesamiento de señales | Sí: notación de función de onda | "El precio es una onda cuántica" |
| Intensidad \|ψ\|² con términos de interferencia | No | Sí: idéntica a la interferencia de ondas clásicas | "Interferencia cuántica predice giros" |
| Visibilidad / coherencia V | No | Sí: medida de alineación de fases entre filtros | "Coherencia cuántica del mercado" |
| QAOA (circuito, compuertas, vector de estado) | **Sí**, es un algoritmo cuántico real | - | - |
| Ejecutar QAOA en un simulador clásico | El algoritmo es real; **la ventaja cuántica es nula** | - | "Optimización cuántica de cartera" |
| Formular la cartera como QUBO | No: es optimización combinatoria clásica | - | - |

Ningún componente usa ħ, la regla de Born como probabilidad física de un
sistema real, observables que no conmutan ni entrelazamiento físico. El mercado
no es un sistema cuántico. Las herramientas matemáticas compartidas (espacios de
Hilbert, operadores, amplitudes complejas) son **álgebra lineal**, y su utilidad
en finanzas se juzga igual que la de cualquier otro modelo: por su desempeño
fuera de muestra y con costos.

## 1. Oscilador con interferencia multi-frecuencia (`SpectralInterference`)

1. Desviación de tendencia causal: `x(t) = ln P(t) − EMA_L[ln P](t)`.
2. Para cada periodo `T_k` (ω_k = 2π/T_k, λ_k = exp(−1/(m·T_k))):
   `c_k(t) = λ_k c_k(t−1) + (1−λ_k) x(t) e^{−iω_k t}` (DFT deslizante con
   ventana exponencial: solo usa el pasado).
3. Amplitud analítica del modo: `a_k(t) = 2 c_k(t) e^{iω_k t}`.
4. Superposición: `ψ(t) = Σ_k a_k(t)`. Intensidad:
   `|ψ|² = Σ|a_k|² + Σ_{j≠k} a_j a_k*` (términos cruzados = interferencia).
5. Visibilidad: `V(t) = |Σ a_k|² / (K Σ|a_k|²) ∈ [0, 1]`.
6. Predicción a un paso: `Δx̂(t) = Re Σ_k a_k(t)(e^{iω_k} − 1)`.
7. Señal: largo si `Δx̂/σ_Δ > θ` y `V ≥ V_min` (opcionalmente, solo si `x > 0`).

**Hipótesis:** existen ciclos de periodo y fase estables. **Riesgo:** el espectro
de los retornos de activos líquidos es casi plano (ruido), y los ciclos que
aparecen en una ventana suelen desaparecer en la siguiente. Al quitar la
tendencia, la estrategia apuesta sobre todo a la reversión de ciclos.

## 2. Selección de cartera con QAOA simulado (`VariationalPortfolio`)

QUBO con pesos iguales `w = z/K`:

`C(z) = q · zᵀΣz/K² − μᵀz/K + P·(Σz_i − K)²`

Circuito de profundidad p: `|ψ(γ,β)⟩ = Π_l e^{−iβ_l Σ X_i} e^{−iγ_l H_C} |+⟩^{⊗N}`.
Los parámetros se optimizan con COBYLA para minimizar `⟨H_C⟩`; luego se
muestrean 256 "disparos" y se elige la mejor cartera muestreada.

**Por qué no hay ventaja:** simular N qubits cuesta O(2^N), lo mismo que
enumerar todas las carteras. Con N = 8 la fuerza bruta evalúa 256 carteras al
instante y da el óptimo exacto. En hardware cuántico real tampoco existe hoy
ventaja demostrada para QUBO de este tamaño. **El problema de fondo no es la
optimización sino la estimación de μ**: con 90 días de datos, el error en μ
domina cualquier diferencia entre optimizadores.

## 3. Ideas que NO se implementaron por falta de base

* "Ecuación de Schrödinger del precio" con potencial ajustado a los datos: tiene
  tantos grados de libertad que sobreajusta cualquier serie y no da una
  predicción falsable.
* "Entrelazamiento entre activos": la correlación clásica ya lo describe
  completamente; renombrarla no aporta información.
* Uso de hardware cuántico en la nube: costo alto, ruido de hardware y ninguna
  ventaja para problemas de este tamaño.
