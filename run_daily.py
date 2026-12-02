"""Pipeline diario: precios + noticias y análisis con IA + página para el móvil + aviso Telegram.
Proveedor de IA: LLM=gemini (gratis, por defecto) o LLM=claude (de pago)."""
import json, os, re, time, html, datetime, pathlib
import requests

LLM = os.environ.get("LLM", "gemini")
MODELOS = [m for m in [os.environ.get("GEMINI_MODEL"), "gemini-3.6-flash", "gemini-3.5-flash", "gemini-2.5-flash"] if m]
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-sonnet-5-5")
hoy = datetime.date.today()
d = json.load(open("data.json", encoding="utf-8"))

PROMPT = """Hoy es {hoy}. Eres analista de renta variable. Usa la búsqueda web.
Sectores y empresas:
{bloques}
Eventos ya conocidos: {eventos}

Para cada empresa busca noticias de los últimos 7 días (resultados, FDA/regulación, contratos, opiniones de analistas, declaraciones de la dirección).
Por cada noticia relevante explica: qué ha pasado, por qué importa y QUÉ ESPERAR (escenario probable, riesgos y qué dicen analistas o directivos).
Máximo 2 noticias por empresa y textos breves (máximo 2 frases por campo).
Reglas: no inventes datos ni cifras; si no encuentras opinión de analistas, di "sin opinión localizada". Cada noticia lleva su fuente (URL).
Responde SOLO con JSON válido, sin texto fuera, con esta forma (un elemento por sector, usando su id):
{{"sectores":[{{"id":"ID","resumen":"2 frases sobre el sector",
 "empresas":[{{"t":"TICKER","estado":"calma|atento|relevante","noticias":[{{"titular":"","fecha":"","importa":"","esperar":"","fuente":"https://..."}}]}}]}}]}}"""

class ErrorIA(Exception):
    pass

def gemini(prompt):
    ultimo = "sin respuesta"
    for modelo in dict.fromkeys(MODELOS):          # si un modelo falla por 404 o 429, prueba el siguiente
        for intento in range(2):
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent",
                headers={"x-goog-api-key": os.environ["GEMINI_API_KEY"].strip()}, timeout=180,
                json={"contents": [{"parts": [{"text": prompt}]}], "tools": [{"google_search": {}}]})
            if r.status_code == 429 and intento == 0:
                time.sleep(30); continue
            break
        if r.status_code in (404, 429):
            print(f"Modelo {modelo}: HTTP {r.status_code}: {r.text[:300]}")
            ultimo = f"HTTP {r.status_code} ({modelo})"
            continue
        if not r.ok:
            raise ErrorIA(f"HTTP {r.status_code} con {modelo}: {r.text[:300]}")
        try:
            partes = r.json()["candidates"][0]["content"]["parts"]
        except (KeyError, IndexError):
            raise ErrorIA(f"respuesta vacia con {modelo}: {r.text[:300]}")
        print("Modelo usado:", modelo)
        return "".join(p.get("text", "") for p in partes)
    raise ErrorIA(ultimo)

def llamar(prompt):
    if os.environ.get("MOCK"):
        return json.dumps({"sectores": [{"id": "neuro", "resumen": "Prueba.", "empresas": [{"t": "NPCE", "estado": "atento", "noticias": [
            {"titular": "Titular de prueba", "fecha": "hoy", "importa": "Porque si.", "esperar": "Escenario de prueba.", "fuente": "https://example.com"}]}]}]})
    if LLM == "claude":
        for intento in range(2):
            r = requests.post("https://api.anthropic.com/v1/messages", timeout=180,
                headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"},
                json={"model": CLAUDE_MODEL, "max_tokens": 4000, "messages": [{"role": "user", "content": prompt}],
                      "tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": 6}]})
            if r.status_code == 429 and intento == 0: time.sleep(40); continue
            if not r.ok: raise ErrorIA(f"HTTP {r.status_code}: {r.text[:300]}")
            return "".join(b.get("text", "") for b in r.json()["content"] if b["type"] == "text")
    return gemini(prompt)

def extraer_json(t):
    return json.loads(t[t.index("{"): t.rindex("}") + 1])

def precio(c):
    try:
        import yfinance as yf
        h = yf.Ticker(c.get("y", c["t"])).history(period="10d")["Close"].dropna()
        return h.iloc[-1], (h.iloc[-1] / h.iloc[-2] - 1) * 100
    except Exception:
        return None, None

# 1) Análisis: UNA sola consulta para todos los sectores (ahorra cuota)
res, precios, errores = {}, {}, []
for sec in d["sectors"]:
    for c in sec["cos"]: precios[c["t"]] = precio(c)
activos = [x for x in d["sectors"] if x["cos"]]
bloques = "\n".join(f"- id={x['id']} | {x['name']}: " + ", ".join(f"{c['n']} ({c['t']})" for c in x["cos"]) for x in activos)
ev = "; ".join(f"{e['d']}: {e['t']}" for e in d["events"][:10])
try:
    datos = extraer_json(llamar(PROMPT.format(hoy=hoy, bloques=bloques, eventos=ev)))
    for x in datos.get("sectores", []):
        res[x.get("id")] = x
    for x in activos:
        if x["id"] not in res:
            errores.append(f"{x['name']}: sin datos")
            res[x["id"]] = {"resumen": "No se obtuvo análisis hoy.", "empresas": []}
except Exception as e:
    motivo = str(e).split(":")[0][:60] if isinstance(e, ErrorIA) else type(e).__name__
    print("ERROR IA:", e)
    errores.append(motivo)
    for x in activos:
        res[x["id"]] = {"resumen": f"No se pudo actualizar hoy ({motivo}).", "empresas": []}

# 2) Página para el móvil (sin importes ni qué valores posees)
E = html.escape
def seguro(u): return u if str(u).startswith("https://") else "#"
cards = []
for sec in d["sectors"]:
    r = res.get(sec["id"], {"resumen": "", "empresas": []})
    cs = [f"<h2>{E(sec['name'])}</h2><p class='res'>{E(r.get('resumen',''))}</p>"]
    por = {e.get("t"): e for e in r.get("empresas", [])}
    for c in sec["cos"]:
        pr, v = precios.get(c["t"], (None, None))
        cab = f"{pr:.2f} ({v:+.1f}%)" if pr else "sin precio"
        e = por.get(c["t"], {})
        ns = "".join(f"<li><b>{E(n.get('titular',''))}</b> <small>{E(n.get('fecha',''))}</small><br>{E(n.get('importa',''))}<br><i>Qué esperar:</i> {E(n.get('esperar',''))}<br><a href='{E(seguro(n.get('fuente','')))}' rel='noopener'>Fuente</a></li>" for n in e.get("noticias", []))
        cs.append(f"<div class='c {E(e.get('estado','calma'))}'><div class='r'><b>{E(c['t'])}</b> {E(c['n'])}<span>{cab}</span></div><p>{E(c['w'])}</p><ul>{ns or '<li>Sin novedades relevantes.</li>'}</ul></div>")
    cards.append("".join(cs))
ev = "".join(f"<li><b>{E(e['d'])}</b> {E(e['t'])}</li>" for e in d["events"] if e["d"] >= str(hoy))
pagina = f"""<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Panel diario</title><style>
:root{{--bg:#eaf0f2;--sf:#fff;--ink:#14232b;--mut:#5b6e77;--ac:#0f6e6e}}
@media(prefers-color-scheme:dark){{:root{{--bg:#0e171b;--sf:#16242a;--ink:#e6eff2;--mut:#93a9b2;--ac:#4fc3c3}}}}
body{{margin:0;font:16px/1.5 system-ui,sans-serif;background:var(--bg);color:var(--ink);padding:16px;max-width:760px;margin:auto}}
h1,h2{{margin:.6em 0 .3em}}.c{{background:var(--sf);border-radius:10px;padding:12px;margin:10px 0;border-left:5px solid var(--ac)}}
.c.atento{{border-color:#d4a017}}.c.relevante{{border-color:#c0392b}}.r{{display:flex;justify-content:space-between;gap:8px}}
.res,small,.pie{{color:var(--mut)}}ul{{padding-left:18px}}li{{margin:8px 0}}a{{color:var(--ac)}}</style>
<h1>Panel diario</h1><p class="pie">Actualizado {hoy:%d/%m/%Y}. Análisis generado por IA a partir de fuentes públicas: verifica cada enlace. No es asesoramiento financiero.</p>
{''.join(cards)}<h2>Calendario</h2><ul>{ev}</ul></html>"""
pathlib.Path("site").mkdir(exist_ok=True)
pathlib.Path("site/index.html").write_text(pagina, encoding="utf-8")
json.dump(res, open("site/analisis.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# 3) Aviso Telegram (incluye tus valores marcados; la página pública no)
mis = set(os.environ.get("MIS_VALORES", "").replace(" ", "").split(","))
msg = [f"📊 {hoy:%d/%m/%Y}"]
if errores: msg.append("⚠️ Fallos: " + "; ".join(errores))
for sec in d["sectors"]:
    for e in res.get(sec["id"], {}).get("empresas", []):
        if e.get("t") in mis and e.get("noticias"):
            n = e["noticias"][0]
            msg.append(f"\n⭐ {e['t']} [{e.get('estado','')}]: {n.get('titular','')}\n→ {n.get('esperar','')}\n{n.get('fuente','')}")
prox = [x for x in d["events"] if 0 <= (datetime.date.fromisoformat(x["d"]) - hoy).days <= 7]
if prox: msg.append("\n📅 Esta semana:\n" + "\n".join(f"• {x['d']}: {x['t']}" for x in prox))
if os.environ.get("PAGE_URL"): msg.append("\n" + os.environ["PAGE_URL"])
texto = "\n".join(msg)[:4000]; print(texto)
tk, ch = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
if tk and ch:
    try:
        requests.post(f"https://api.telegram.org/bot{tk}/sendMessage", data={"chat_id": ch, "text": texto, "disable_web_page_preview": True}, timeout=30).raise_for_status()
    except Exception as e:
        print("Telegram fallo:", type(e).__name__)   # no bloquea la publicacion de la pagina
