# Changelog — ChileDeals Radar 🇨🇱📡

Registro histórico completo de todas las mejoras arquitectónicas, reglas de negocio, conectores y optimizaciones aplicadas a **ChileDeals Radar**.

---

## [v2.5.0] — 2026-12-09 · Motor Cazador de Glitches v2 (Menor Precio, Valor Intrínseco, TTL Anti-Zombis y Modo Centinela)
- **Barrido directo por `Menor Precio` (`price ASC`) en tiendas clave (`falabella.py`, `tienda_travel.py`, `blackfriday_stores.py`):**
  - **Falabella 1P:** Incorporado filtro nativo `f.derived.variant.sellerId=FALABELLA` (100% productos vendidos por Falabella, triplicando el rendimiento útil por página) + segunda pasada ordenada por `sortBy=derived.price.search,asc` para capturar errores de precio enterrados fuera de la Página 1 de "Recomendados".
  - **Paris 1P (API JSON Directa):** Conectado el endpoint oficial de búsqueda de Paris (`be-paris-backend-cl-ms-api.ccom.paris.cl/products/`) con filtro `isMarketplace: false` (100% vendido por Paris) y ordenamiento servidor `sortBy: "price asc"` en 10 categorías clave.
  - **Ripley 1P:** Incorporada segunda pasada SSR `orderBy=price_asc` en notebooks, celulares, consolas, Smart TVs y audio.
  - **Tienda Travel:** Incorporado barrido `Ns=sku.activePrice|0` con piso mínimo por categoría (`Nf=sku.activePrice|GT <piso>`) en celulares, TV, audio, consolas, electrodomésticos, perfumes y ropa de hombre.
  - **30+ Tiendas Oficiales 1P (`blackfriday_stores.py`):** Agregado barrido `ordering=normal_price` (Todo Medio de Pago) sobre notebooks, celulares, consolas, Smart TVs, monitores, GPUs, tablets y cafeteras, incluyendo Paris, Ripley y Falabella 1P como respaldo adicional.
- **Detector de Valor Intrínseco por Especificaciones (`estimate_intrinsic_min_value` en `src/detector.py`):**
  - Captura errores humanos clásicos de **"faltó un cero"** incluso cuando la tienda publica `normal_price == current_price` (**`0%` de descuento visible**) y el SKU nunca había sido visto antes (MacBook M2/M3/M4/M5, Notebooks con RTX o Core i5/i7/Ryzen 5/7, iPad Air/Pro y Galaxy Tab S, iPhone 13–17 y Galaxy S24–S26, PS5 / Switch OLED / Switch 2 / Xbox Series X, Smart TVs 55"+ / 65"+ / OLED, Monitores OLED, Cafeteras Superautomáticas y Perfumes de Lujo 100ml+ Dior/Chanel/YSL/Creed/Prada/JPG).
  - Protegido automáticamente por el Escudo de Mercado #1 para evitar falsos positivos si el mercado real confirma un precio bajo.
- **Expiración Automática (TTL) de Ofertas "Zombi" Agotadas (`prune_stale_active_deals` en `src/storage.py` y `src/main.py`):**
  - Las ofertas en `active_deals` que dejan de aparecer en los escaneos (por agotamiento de stock o retiro de página) expiran automáticamente tras `45 minutos` (`active_deal_ttl_minutes: 45`), manteniendo el dashboard web limpio y 100% comprable.
- **Verificación en Vivo de Stock en Ficha para Alertas `GLITCH` (`verify_live_product_in_stock` en `src/scrapers/http_client.py`):**
  - Antes de disparar una alerta `GLITCH`, realiza una verificación rápida (`timeout=5s`, *fail-open* ante WAF) sobre la URL del producto para descartar SKUs fantasma (`HTTP 404/410` o `schema.org/OutOfStock`).
- **Modo Centinela Local de Baja Latencia (`--mode watch` / `--watch --interval 90` en `src/main.py`):**
  - Permite ejecutar el radar en bucle continuo desde IP residencial chilena cada `60–90 segundos` sin depender de la cola ni de las IPs estadounidenses de GitHub Actions.
- **Auto-`VACUUM` Preventivo de SQLite (`auto_compact_if_needed` en `src/storage.py` y `src/main.py`):**
  - Al finalizar cada escaneo, si `data/prices.db` supera los **`70 MB`** (`auto_vacuum_threshold_mb: 70`), purga automáticamente productos no vistos en más de `90 días`, recorta historiales sobrantes y ejecuta `VACUUM` para mantenerse siempre lejos del límite de `100 MB` de GitHub sin intervención manual.

---

## [v2.4.0] — 2026-12-04 · Compactación SQLite, Depuración de Categorías y Foco en Moda/Perfumería Hombre
- **Compactación y límite de crecimiento en SQLite (`src/storage.py`):**
  - Reducción de `data/prices.db` de **`68.16 MB` a `24.15 MB`** (`VACUUM` + limpieza de registros huérfanos + tope permanente de `10` observaciones por SKU en `price_history`) para mantenerse siempre lejos del límite de `100 MB` de GitHub.
  - Ajuste de cron en `.github/workflows/price_radar.yml` a cada `10 minutos` post-Black Friday.
- **Depuración estricta del catálogo global (`src/filters.py`, `src/scrapers/blackfriday_stores.py`):**
  - Excluidos todos los **videojuegos** y **accesorios de consolas** (controles DualSense/Joy-Con, volantes, bases de carga, PS Portal), **accesorios menores de PC** (hubs, bases enfriadoras, cables, adaptadores, fundas), **artículos de mujer**, **ropa/artículos de niño, niña y bebé**, y **línea blanca pesada** (lavadoras, secadoras, refrigeradores, freezers, frigobares y hieleras).
- **Expansión de Ropa Hombre y Perfumes Hombre en todas las tiendas (`falabella.py`, `paris.py`, `ripley.py`, `tienda_travel.py`, `knasta.py`):**
  - Secciones directas 1P de moda masculina y perfumería hombre en Falabella, Paris, Ripley, Tienda Travel y Knasta.
- **Evaluación técnica de Amazon con envío a Chile:**
  - Documentada la inviabilidad a costo `$0` desde GitHub Actions (bloqueo `Akamai bm-verify` en búsquedas y geolocalización US sin datos SSR de despacho/impuestos a Chile).

---

## [v2.3.0] — 2026-11-26 · Velocidad 3.5× en Scrapers, Transacción SQLite en Lote, Filtro % DP y Café de Especialidad
- **Aceleración 3.5× del motor de scrapeo (`http_client.py`, `ripley.py`, `paris.py`, `falabella.py`, `solotodo_client.py`, `knasta.py`):**
  - Pool compartido de sesiones `requests.Session` con `keep-alive` TLS (`pool_maxsize=32`) y paralelismo controlado anti-WAF (`3–4 workers`), bajando el scrapeo total de `~20–24 s` a **`5.87 s`** con `0` bloqueos.
- **Escritura SQLite atómica en lote (`batch_transaction` en `src/storage.py` y `src/main.py`):**
  - Agrupación de los ~3.300 `upsert_product` / `active_deals` en `1` solo `COMMIT` por corrida y despacho de Telegram post-`COMMIT`, reduciendo el procesamiento local + DB de `20.19 s` a **`8.25 s`**.
- **Filtro por % de Canje Dólares Premio y Categorías de Telegram (`docs/index.html`, `docs/app.js`, `config/settings.json`):**
  - Nuevo filtro web por tramo de canje (`100% Dólares Premio`, `80%+`, `70%+`, `50%+`, `>0%`) y doble etiqueta simultánea (`FLASH/GLITCH` + `✈️ +XX% DP`).
  - Notificaciones de Telegram acotadas estrictamente a las categorías de interés (`cafe`, `electronicos`, `electrodomesticos`, `audio`, `perfumes_hombre`, `ropa_hombre`, `relojes_hombre`, `hogar`).
- **Tramo para artículos económicos (`<= $35.000`), bandera `⚠️ Sin cotejo externo` y Café en Grano/Molido/Especialidad:**
  - Umbral proporcional de ahorro para productos económicos, advertencia explícita en Telegram y web cuando un SKU nuevo no tiene referencia en otra tienda, desambiguación de muebles color `"Café"` hacia `hogar`, y protección por gramaje (`250g` vs `1kg`).

---

## [v2.2.0] — 2026-11-26 · Taxonomía Funcional Anti-Cruces Falsos
- **Taxonomía estricta de 30+ subtipos funcionales (`detect_product_subtype` en `src/price_reference.py`):**
  - Eliminación total de falsos cotejos entre tipos distintos (ej. batería de repuesto vs pantalla táctil vs notebook, audífonos vs soundbar, horno individual vs kit horno + encimera, tablet vs laptop).
- **Rechazo inmediato de códigos de modelo en conflicto** (`13-ab001la` vs `14-dy0009la`, `255F` vs `272F`) y exclusión de tokens genéricos (`x360`, `m2`, `x24`) como identificadores únicos.

---

## [v2.0.0 – v2.1.0] — 2026-11-25 · Edición Black Friday Chile (25+ Tiendas Oficiales, Margen Real y Escudo Anti-Inflación)
- **Redefinición de `GLITCH` por margen de ganancia real:** Caída real `>= 55%` + margen mínimo **`>= $45.000 CLP`** + marca líquida (o margen `>= $80.000`). Smart TVs restringidas exclusivamente a `GLITCH`.
- **Escudo Anti-Inflación Pre-Black Friday (`src/detector.py`, `src/price_reference.py`, `src/storage.py`):**
  - Mediana histórica en `price_history` inmune a subidas artificiales (`$100k -> $700k -> $100k`) + validación cruzada contra `habitual_price` de 90 días en Knasta y SoloTodo.
- **Expansión a 25+ tiendas oficiales 1P de Black Friday Chile (`blackfriday_stores.py`, `knasta.py`, `tienda_travel.py`)** y apartado interactivo **Radar Especial Black Friday** + filtro de rangos de precio en la web.

---

## [v1.0.0 – v1.5.0] — 2026-11-16 a 2026-11-24 · Lanzamiento Inicial, Conectores Directos SSR, UI Linear Dark y Anti-Spam
- Conectores directos SSR 1P (`Todo Medio de Pago`, excluyendo precios exclusivos con tarjeta CMR / Cencosud / Ripley) para **Tienda Travel, Falabella, Paris, Ripley y MercadoLibre Oficial**.
- Alertas de Telegram con fotografía (`sendPhoto` + fallback `sendMessage`), diseño de alto impacto para `GLITCH` y deduplicación por firma normalizada (`notified_signatures`) sin duplicados por variante de color.
- Rediseño completo del dashboard en GitHub Pages (`docs/`) con estética minimalista técnica estilo Linear (dark/light mode).
