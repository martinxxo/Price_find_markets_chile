# ChileDeals Radar 🇨🇱📡

Plataforma 100% gratuita (costo **$0**) para detectar **errores de precio (glitches con margen real)**, **ofertas flash verificadas contra el mercado**, **canjes Dólares Premio (Tienda Travel)** y **alertas de Lista VIP** en **30+ tiendas oficiales 1P de Chile** (**Tienda Travel, Falabella, Paris, Ripley, MercadoLibre Tiendas Oficiales, PC Factory, Winpy, Lider, Easy, Sodimac, ABC y más**), estrictamente con **Todo Medio de Pago** (excluyendo precios exclusivos con tarjeta de tienda).

Funciona 24/7 en la nube usando **GitHub Actions** (o en **Modo Centinela Local `--watch`** de baja latencia desde IP chilena), envía alertas instantáneas con foto a **Telegram** y publica un **dashboard web en GitHub Pages**.

📄 **Historial completo de versiones y mejoras:** ver [`CHANGELOG.md`](CHANGELOG.md).

---

## Cómo ponerlo en marcha en la nube en 3 pasos (Costo $0)

### Paso 1: Crear tu Bot de Telegram
1. Abre Telegram y busca a **@BotFather**.
2. Envía `/newbot`, elige un nombre y un usuario terminado en `bot` (ej. `ChileDealsRadarBot`).
3. Copia el **Token** que te entrega `@BotFather` (será tu `TELEGRAM_BOT_TOKEN`).
4. Busca tu bot en Telegram, presiona **Iniciar** (`/start`), y luego visita en tu navegador:
   `https://api.telegram.org/bot<TU_TOKEN>/getUpdates`
   para copiar tu número de `"chat":{"id": ...}` (será tu `TELEGRAM_CHAT_ID`).

### Paso 2: Subir a GitHub y configurar los Secrets
1. Crea un repositorio en GitHub (por ejemplo `deals`) y sube este proyecto.
2. En tu repositorio de GitHub, ve a **Settings → Secrets and variables → Actions → New repository secret**.
3. Agrega estos dos Secrets:
   - `TELEGRAM_BOT_TOKEN` → El token de `@BotFather`.
   - `TELEGRAM_CHAT_ID` → Tu ID de chat.
4. *(Opcional)* Si también quieres alertas en Discord, agrega `DISCORD_WEBHOOK_URL`.
5. Actualiza `"public_web_url"` en [`config/settings.json`](config/settings.json) con la URL de tu página (Paso 3).

### Paso 3: Activar tu Página Web Pública Gratis (sin pagar dominio/DNS)
1. En tu repositorio de GitHub, ve a **Settings → Pages**.
2. En **Build and deployment → Source**, elige **Deploy from a branch**.
3. Selecciona la rama **`main`** y la carpeta **`/docs`**, y presiona **Save**.
4. En ~1 minuto GitHub te dará una URL pública y gratuita con HTTPS, por ejemplo:
   `https://<tu-usuario>.github.io/<nombre-repo>/`

Cada vez que **GitHub Actions** ejecute el radar (`.github/workflows/price_radar.yml`), actualizará `data/prices.db` y `docs/data/deals.json`, y tu web pública se actualizará sola para que cualquiera pueda revisar y compartir las ofertas.

---

## Personalización rápida

- **Lista VIP de productos específicos:** Edita [`config/watchlist.json`](config/watchlist.json) para agregar productos y el precio máximo (`max_price_clp`) al que quieres recibir alerta inmediata.
- **Umbrales de descuento y pisos de glitch:** Ajusta [`config/settings.json`](config/settings.json) (`flash_drop_pct`, `glitch_drop_pct`, `category_floor_prices_clp`).

---

## Pruebas locales

```powershell
# Ejecutar suite completa de tests
C:\Users\mamb2\AppData\Local\Programs\Orange\python.exe -m unittest discover -s tests -v

# Ejecutar simulación de 2 pasadas (puebla data/prices.db y docs/data/deals.json)
C:\Users\mamb2\AppData\Local\Programs\Orange\python.exe -m src.main --demo

# Ejecutar un escaneo en vivo único (con barridos Menor Precio + limpieza TTL)
C:\Users\mamb2\AppData\Local\Programs\Orange\python.exe -m src.main --mode scan

# Modo Centinela Local (baja latencia desde IP chilena, ideal para Cyber / Black Friday, cada 90s)
C:\Users\mamb2\AppData\Local\Programs\Orange\python.exe -m src.main --watch --interval 90

# Probar conectividad real con Telegram (requiere variables de entorno definidas)
C:\Users\mamb2\AppData\Local\Programs\Orange\python.exe -m src.main --test-telegram
```
