# Panel automático de inversión (móvil)

Cada día laborable, GitHub ejecuta `run_daily.py`: busca noticias de tus empresas con una IA,
genera análisis de "qué esperar" con fuentes, actualiza una página para el móvil y te avisa por Telegram.

## Puesta en marcha (una sola vez, ≈20 min)
1. **Clave de IA gratuita:** en aistudio.google.com crea una *API key* de Gemini.
2. **Telegram:** @BotFather → `/newbot` → guarda el token. Escribe algo a tu bot y abre
   `https://api.telegram.org/bot<TOKEN>/getUpdates` para ver tu `chat id`.
3. **GitHub:** crea un repositorio y sube estos archivos. IMPORTANTE: las páginas web gratuitas de GitHub
   exigen repositorio **público**. Por eso `data.json` no debe contener nada personal: la página no muestra
   importes ni qué valores posees (eso solo va a tu Telegram). Ya está limpio: `data.json` no lleva tu cartera. Tus valores se indican en una variable de GitHub (`MIS_VALORES`, ej. `NPCE,LIVN,PRY`).
4. *Settings → Pages → Source: GitHub Actions*.
5. *Settings → Secrets and variables → Actions → New secret*: `GEMINI_API_KEY`, `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`.
6. *Actions → Actualización diaria → Run workflow*. Abre la URL que te devuelve o te llega por Telegram.
   Añádela a la pantalla de inicio del móvil para tenerla como una app.

## Cambiar a Claude más adelante
Crea el secreto `ANTHROPIC_API_KEY` y la variable (*Variables*) `LLM` con valor `claude`. Nada más.

## Ajustes
- Frecuencia: línea `cron` de `.github/workflows/diario.yml` (hora UTC).
- Empresas, sectores y fechas: `data.json`.
- Si Gemini da error de modelo, cambia la variable `GEMINI_MODEL` por el nombre vigente en ai.google.dev.
- Los límites del plan gratuito pueden cambiar: si ves "No se pudo actualizar", mira el log en Actions.

La IA resume fuentes públicas y puede equivocarse: comprueba cada enlace antes de operar. No es asesoramiento financiero.
