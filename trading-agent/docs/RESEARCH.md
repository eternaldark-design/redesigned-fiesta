# Investigación de mercado: régimen y finalistas

**Fecha de corte:** 2026-11-28 (UTC). **Etiquetas:** `[DATO]` = viene de una fuente citada · `[ESTIMACIÓN]` = cálculo mío a partir de datos · `[ESPECULACIÓN]` = hipótesis sin evidencia directa · `[SIN VERIFICAR]` = las fuentes se contradicen o son secundarias.

> **Limitación de esta entrega.** Desde el entorno de build no se pudo acceder directamente a CoinGecko, DefiLlama, CoinGlass, Tokenomist ni a console.typesafe.ai (el proxy de red lo bloquea). Todas las cifras salen de resultados de búsqueda web: medios y agregadores, casi todos **secundarios**. No pude obtener TVL, usuarios activos ni concentración de holders de ningún token. Esos campos están marcados `PENDIENTE` y son un requisito de la Fase 1 (ver `AGENKIT_PLAN.md`). **No se inventó ninguna métrica.**

## 1. Régimen actual: `high_vol`, con riesgo de pasar a `crisis`

| Factor | Lectura | Fuente |
|---|---|---|
| Precio BTC | ~$59.8k el 28-nov, 06:43 UTC; mínimo de ~$55,106 el 21-nov; −56% desde el ATH de $126,080 (6-oct-2025) `[DATO]` | [cryptoticker.io](https://cryptoticker.io/en/crypto-news-ether-4-percent-fear-greed-10/), [originalpricing.com](https://originalpricing.com/bitcoin-price-november-2026/) |
| Precio ETH | ~$1,659 (−4.2% en 24h); −66.5% desde su ATH `[DATO]` | [cryptoticker.io](https://cryptoticker.io/en/crypto-news-ether-4-percent-fear-greed-10/), [cryptobriefing](https://cryptobriefing.com/bitcoin-falls-23-november-2026-bear-market/) |
| Variación mensual de BTC | entre −16% y −26% según el punto de partida `[DATO]` | [crypto.news](https://crypto.news/bitcoin-monthly-price-etf-outflows-november-2026/) |
| ETFs spot de BTC (EE. UU.) | ~−$5.78B en el mes; −$1.82B en 3 días (25-nov) `[DATO]` | [crypto.news](https://crypto.news/bitcoin-monthly-price-etf-outflows-november-2026/), [goodman-macro](https://www.goodman-macro.com/en/articles/20261125-crypto-flows/) |
| Dominancia | BTC ~57.3–57.9%, ETH ~9.77% `[DATO, varía según la fuente]` | [búsqueda, varias fuentes](https://www.fxstreet.com/cryptocurrencies/news/fed-rate-decision-this-week-as-bitcoin-traders-focus-on-december-hike-risk-202610260637) |
| Stablecoins | ~$279.8B el 27-nov (−0.53% en 7d), frente a un pico de ~$300.4B en octubre; −$14.2B en los 30d al 10-nov (Glassnode/The Block) `[DATO, secundario]` | [Au79 27-nov](https://martyau79.substack.com/p/27nov2026-crypto-and-macro-liquidity), [GitHub deep-dive](https://github.com/Ricosworks1/blockchain-payment-flow-analysis/releases/tag/deep-dive-stablecoin-supply-contraction-14b-liquidity-drain-nov-2026) |
| Funding de perps BTC | ~+0.0013% a +0.0048% (comprimido); brevemente negativo el ~13-nov `[DATO, secundario]` | [Au79](https://martyau79.substack.com/p/25nov2026-crypto-and-macro-liquidity) |
| Open interest | OI total de futuros ~$102B; OI de BTC −23% en 30d `[DATO, secundario, inconsistente entre fechas]` | [Au79](https://martyau79.substack.com/p/27nov2026-crypto-and-macro-liquidity) |
| Sentimiento | Fear & Greed en 10–11 (miedo extremo) `[DATO]` | [cryptoticker.io](https://cryptoticker.io/en/crypto-news-ether-4-percent-fear-greed-10/) |
| Macro | FOMC del 8 al 9 de dic: el mercado descuenta una **subida** de 25 pb con 91–99.8% de probabilidad (CME FedWatch / Polymarket) `[DATO]` | [bitrue](https://www.bitrue.com/blog/fed-rate-hike-december-2026), [coingabbar](https://www.coingabbar.com/en/fed-rate-hike-odds-december-2026-crypto-impact), [tokenist](https://tokenist.com/fed-rate-decision-december-hike-pce/) |
| Narrativa | "Buybacks frente a unlocks": ~$8.7B de unlocks en Q4 contra ~$1.57B de buybacks `[SIN VERIFICAR, repositorio de GitHub con informes]` | [Ricosworks1](https://github.com/Ricosworks1/governance-research-reports/releases/tag/governance-q4-unlock-dilution-buyback-gap-20261126) |

**Lectura.** La liquidez se contrae (stablecoins y ETFs), la Fed está subiendo tipos y el apalancamiento ya se desinfló (funding casi nulo, OI cayendo). Es un régimen de **alta volatilidad bajista**. El posicionamiento limpio crea una cola alcista posible (rebote por capitulación), pero no hay catalizador macro a favor antes del 9-dic. **Postura por defecto del sistema: `neutral`, tamaño mínimo, prioridad a sobrevivir.**

## 2. Finalistas

Para cada finalista: tesis, catalizadores (confirmado o especulativo), caso bajista e invalidación. El esquema Jev correspondiente está en `config/schemas/<nombre>.json`.

### F1. BTC: asimetría por capitulación → `btc_trend.json`
- **Tesis `[ESPECULACIÓN]`:** con el funding casi en cero, el OI de BTC −23% en 30d y el F&G en 10, el apalancamiento largo ya se purgó. Históricamente, esas lecturas preceden rebotes violentos de corto plazo.
- **Catalizadores:** confirmado: FOMC del 8 al 9 de dic (la subida ya está descontada en un ~99%, así que una sorpresa *dovish* es la cola asimétrica). Especulativo: que los flujos de ETF se den la vuelta.
- **Valor:** BTC no tiene flujo de caja. La tesis es de flujos y posicionamiento, no de fundamentales.
- **Caso bajista:** se repite el patrón de 2022. La Fed sube y lo señala para 2027 (las fuentes discrepan entre enero y marzo). Las salidas de ETF continúan. Las stablecoins siguen contrayéndose. Según una fuente, BTC cayó después de 4 de las subidas recientes.
- **Invalidación:** cierre diario por debajo de $55,106 (mínimo del 21-nov) con OI subiendo y funding negativo. Eso indicaría nuevos cortos con convicción, no capitulación. También invalida que las stablecoins caigan más de 1% en 7d otra vez.

### F2. HYPE (Hyperliquid): buybacks reales frente a unlocks → `hype_buyback.json`
- **Datos:** $77.9M devueltos a holders vía buyback y quema en los 30d al 24-nov ([Castle Labs](https://castlelabs.io/research/crypto-revenue-rankings)) `[DATO]`. Precio ~$61–66, −32% desde el ATH de $97.96 en septiembre ([CoinCentral](https://coincentral.com/hyperliquid-hype-price-is-it-worth-buying-at-83-what-the-data-shows), [cryptoticker](https://cryptoticker.io/en/hyperliquid-team-unlock-180000-hype/)) `[DATO]`.
- **Valor:** **sí** llega al token (las comisiones financian buybacks). Anualizando, ~$935M/año `[ESTIMACIÓN: $77.9M×12, frágil porque los ingresos dependen del volumen]`.
- **Catalizadores:** unlock el 29-nov de 14.18M HYPE, 1.4% del supply total ([tokenomics.com](https://app.tokenomics.com/tokenomics/hyperliquid/unlocks)) `[DATO, destinatarios sin verificar]`; se menciona otro el 6-dic `[SIN VERIFICAR]`. En noviembre el equipo solo liberó 180k de los 9.92M programados ([cryptoticker](https://cryptoticker.io/en/hyperliquid-team-unlock-180000-hype/)), un precedente favorable. Especulativo: demanda de ETF (Franklin Templeton, [CoinCentral](https://coincentral.com/hyperliquid-hype-price-climbs-above-60-as-franklin-templeton-plans-etf-addition)).
- **Caso bajista:** en un mercado bajista cae el volumen de perps, luego caen las comisiones y luego los buybacks; el soporte es procíclico. A eso se suman la presión de los unlocks, la competencia entre perp-DEX y el riesgo regulatorio. Probablemente la narrativa de ETF ya está descontada.
- **Invalidación:** volumen de 7d en Hyperliquid −30% o peor con buyback mensual < $40M, o un unlock completo vendido (flujo a exchanges).
- **PENDIENTE:** concentración de holders, usuarios activos y TVL de HLP (DefiLlama).

### F3. ENA (Ethena): opción sobre el fee switch → `ena_feeswitch.json`
- **Datos:** fee switch aprobado el 2-sep-2026. Se activa cuando la media móvil de 14d del supply de USDe supera $7.5B, y entonces el 95% de esos ingresos va a recomprar ENA ([CryptoBriefing](https://cryptobriefing.com/ethena-ena-buyback-usde-supply-growth/), [The Block](https://www.theblock.co/news/ecosystems/2026-08-27-ethena-foundation-proposes-fee-switch-ena-token-buybacks-other-updates-412951)). El supply era de ~$4.98B a principios de octubre `[DATO; no hay dato de noviembre]`.
- **Valor:** hoy **no** llega al token: el umbral está lejos.
- **Asimetría:** de momento es **bajista o neutral**. Con el funding comprimido, el rendimiento de USDe cae y su supply probablemente se contrae `[ESPECULACIÓN]`, alejando el gatillo. Solo hay largo si la serie de supply se acerca a $7.5B.
- **Conflicto `[SIN VERIFICAR]`:** Datawallet lista un unlock de ENA el 1-dic (~$27.9M, 2.02% del market cap) ([datawallet](https://www.datawallet.com/token-unlock-calendar)), mientras que el paquete de septiembre decía que se acababan los unlocks de inversores. Hay que verificarlo on-chain antes de operar.
- **Invalidación (de la tesis bajista):** media de 14d del supply de USDe subiendo 3 semanas seguidas, con funding medio > 0.01%/8h.

### F4. ETH/BTC: reversión relativa → `eth_relative.json`
- **Tesis `[ESPECULACIÓN]`:** ETH cae −66.5% desde su ATH contra −56% de BTC, y su dominancia está en ~9.8%. La debilidad relativa es extrema.
- **Catalizador:** **ninguno confirmado**. Es la tesis más débil de la lista.
- **Caso bajista:** la debilidad relativa de ETH es estructural (el valor migra a L2 y a otras L1) y en riesgo-off las rotaciones favorecen a BTC.
- **Invalidación:** nuevo mínimo de ETH/BTC tras el FOMC.
- Solo se opera en modo `mean_reverting` con `setup_quality` 3.

### F5. Cesta corta por unlocks → `unlock_short.json`
- **Calendario `[DATO, agregadores]`:** MemeCore (M) ~$42.2M el 2-dic; VANA 17% el 16-dic; IR 24.05% el 17-dic; LISTA 4.78% el 20-dic; IRYS ~120.5M tokens al mes desde el 25-dic ([DefiLlama](https://defillama.com/unlocks), [calendario](https://defillama.com/calendar), [Tokenomist](https://tokenomist.ai/)).
- **Edge `[ESPECULACIÓN]`:** presión vendedora previa al unlock en tokens con float bajo.
- **Caso bajista:** está muy documentado, así que **probablemente ya está descontado**. El borrow es caro o inexistente, el funding se vuelve negativo (short crowded) y un short squeeze es letal en tokens poco líquidos.
- **Invalidación:** funding < −0.05%/8h, o profundidad al ±2% < $250k (en el esquema activa `toxic_flow=true`).

### F6. PENDLE: solo en lista de vigilancia
- Tiene buybacks de hasta el 80% de los ingresos vía sPENDLE, pero los ingresos anualizados se contradicen ($13M frente a $3.8M) `[SIN VERIFICAR]` ([Ricosworks1](https://github.com/Ricosworks1/governance-research-reports/releases/tag/governance-buyback-emissions-gap-20261025)). **No se opera** hasta tener una fuente primaria (dashboard del protocolo o DefiLlama). Es el ejemplo de por qué la regla "no inventar métricas" bloquea trades.

Hay un esquema adicional, `sol_beta.json`, para SOL como beta alta. No tiene tesis fundamental: solo filtra el régimen.

## 3. Tabla de datos pendientes (Fase 1)

| Métrica | Fuente primaria a usar |
|---|---|
| TVL, comisiones e ingresos por protocolo | DefiLlama API `api.llama.fi` (`/protocol`, `/summary/fees`) |
| Unlocks exactos y destinatarios | Tokenomist; confirmación on-chain del contrato de vesting |
| Funding y OI por exchange | CoinGlass y las APIs de cada exchange |
| Concentración de holders | Explorador de la cadena (top 100, excluyendo contratos) |
| Supply de USDe (diario) | Dashboard de Ethena y contrato de USDe en Ethereum |
| Flujos de ETF | Datos del emisor (Farside u hojas de los emisores) |
