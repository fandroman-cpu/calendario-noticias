"""Robot del DATO REAL (lo ejecuta GitHub cada 15 minutos).

Lee la vista web pública del canal de Telegram de FXStreet Español (https://t.me/s/fxstreetforexspanish), se queda
con los titulares que dan el dato real y el esperado ("... en el 4% frente al 4.25% esperado", "... en línea con lo
esperado", "4.7%: ... sube inesperadamente") y los empareja con la noticia del calendario (noticias.csv) por hora,
país y tema; si el calendario tiene previsión, tiene que coincidir con la "esperada" del titular.

Escribe reales.csv: UNA fila por noticia del calendario con el dato real, el esperado según FXStreet y el enlace al
mensaje. Por derechos de autor NO se guarda el texto de los mensajes, solo los números y el enlace.
fxstreet_estado.json guarda el último mensaje leído. Los titulares que no se pueden emparejar se ignoran.
Solo usa la biblioteca estándar de Python.
"""
import csv, html, json, os, re, sys, time, urllib.request
from datetime import datetime, timedelta, timezone

CANAL = "fxstreetforexspanish"
URL = "https://t.me/s/" + CANAL
HERE = os.path.dirname(os.path.abspath(__file__))
CAL = os.path.join(HERE, "noticias.csv")
OUT = os.path.join(HERE, "reales.csv")
ESTADO = os.path.join(HERE, "fxstreet_estado.json")
COLS = ["fecha_utc", "moneda", "noticia", "real", "esperado", "mensaje", "visto_utc"]
MAX_PAGINAS = 12          # 20 mensajes por página
VENTANA_MIN = 45          # el titular sale hasta 45 min después del dato

PAIS = {
    "GBP": r"reino unido|británic|britanic|banco de inglaterra|\bboe\b|libra esterlina",
    "CHF": r"suiza|suizo|suiza|\bsnb\b|\bbns\b|banco nacional suizo|\bkof\b",
    "EUR": r"eurozona|zona del euro|zona euro|\bbce\b|alemania|alemán|aleman|francia|francés|frances|italia|\bifo\b|\bzew\b",
    "USD": r"ee\.?\s?uu|estados unidos|estadounidense|\bfed\b|\bfomc\b|nóminas|nominas|empleo no agrícola",
}
# tema en el titular (español) -> trozo del título del calendario (inglés)
TEMA = [
    (r"tipos? de interés|tipos? de interes|tasas? de interés|tasa oficial|tipo oficial|sube las tasas|sube los tipos|mantiene (los |el )?(tipos?|tasas?)",
     r"(?<!Unemployment )Rate\b(?! Votes)|Funds Rate|Refinancing"),
    (r"subyacente", r"Core"),
    (r"\bipc\b|inflación|inflacion", r"CPI|Inflation"),
    (r"\bipp\b|precios de producción|precios de produccion", r"PPI"),
    (r"pmi manufacturero|pmi de manufacturas|pmi industrial", r"Manufacturing PMI"),
    (r"pmi de servicios|pmi servicios", r"Services PMI"),
    (r"pmi compuesto", r"Composite PMI"),
    (r"\bpmi\b", r"PMI"),
    (r"\bpib\b", r"GDP"),
    (r"tasa de desempleo|tasa de paro", r"Unemployment Rate"),
    (r"solicitudes de (subsidio|desempleo)|peticiones de subsidio", r"Claimant|Jobless"),
    (r"desempleo|paro\b", r"Unemployment|Claimant|Jobless"),
    (r"ventas minoristas", r"Retail Sales"),
    (r"nóminas|nominas|empleo no agrícola|empleo no agricola", r"Non-Farm"),
    (r"\bifo\b", r"Ifo"),
    (r"\bzew\b", r"ZEW"),
    (r"\bkof\b", r"KOF"),
    (r"confianza|sentimiento", r"Confidence|Sentiment"),
    (r"salari|ingresos medios", r"Earnings|Wage"),
]
NUM = r"(-?\d+(?:\.\d+)?)\s*%?"


def num(x):
    m = re.search(r"-?\d+(?:[.,]\d+)?", (x or "").replace(",", "."))
    return float(m.group(0)) if m else None


def leer_pagina(before=None):
    req = urllib.request.Request(URL + (f"?before={before}" if before else ""), headers={"User-Agent": "Mozilla/5.0 (calendario-noticias)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        s = r.read().decode("utf-8")
    out = []
    for m in re.finditer(r'data-post="%s/(\d+)"(.*?)(?=data-post="%s/|\Z)' % (CANAL, CANAL), s, re.S):
        mid, body = int(m.group(1)), m.group(2)
        t = re.search(r'<time datetime="([^"]+)"', body)
        tx = re.search(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', body, re.S)
        if not t or not tx:
            continue
        texto = re.sub(r"<br\s*/?>", "\n", tx.group(1))
        titulo = html.unescape(re.sub(r"<[^>]+>", "", texto)).split("\n")[0].strip()
        out.append((mid, datetime.fromisoformat(t.group(1)).astimezone(timezone.utc), titulo))
    return out


def extraer(titulo):
    """(real, esperado) del titular, o None. esperado puede ser None ('inesperadamente')."""
    t = titulo.replace(" ", " ")
    m = re.search(NUM + r"[^0-9]{0,60}?(?:frente a(?:l| los| las| la| un| una)?|por (?:debajo|encima) del?(?: los| las)?)\s+" + NUM
                  + r"\s*(?:\w+\s+){0,2}?(esperad|previst|estimad|pronosticad|del consenso|de consenso)", t, re.I)
    if m:
        return float(m.group(1)), float(m.group(2))
    m = re.search(NUM + r"[^0-9]{0,80}?(en línea con lo esperado|en linea con lo esperado|tal como se esperaba|como se esperaba|según lo esperado|segun lo esperado)", t, re.I)
    if m:
        v = float(m.group(1))
        return v, v
    m = re.search(r"^" + NUM + r":.*inesperada", t, re.I) or re.search(NUM + r"[^0-9]{0,40}inesperada", t, re.I)
    if m:
        return float(m.group(1)), None
    return None


def emparejar(mt, titulo, real, esp, cal):
    bajo = titulo.lower()
    monedas = [c for c, p in PAIS.items() if re.search(p, bajo)]
    if len(monedas) != 1:
        return None
    cands = [r for r in cal if r["moneda"] == monedas[0]
             and r["_t"] <= mt + timedelta(minutes=1) and mt - r["_t"] <= timedelta(minutes=VENTANA_MIN)]
    if not cands:
        return None
    # 1) previsión del calendario = esperado del titular
    if esp is not None:
        por_prev = [r for r in cands if num(r["prevision"]) is not None and abs(num(r["prevision"]) - esp) < 1e-9]
        if len(por_prev) == 1:
            return por_prev[0]
        if len(por_prev) > 1:
            cands = por_prev
    # 2) tema
    for pes, pen in TEMA:
        if re.search(pes, bajo):
            temas = [r for r in cands if re.search(pen, r["noticia"])]
            if "subyacente" not in bajo:
                temas = [r for r in temas if "Core" not in r["noticia"]] or temas
            if len(temas) > 1:
                pref = "y/y" if re.search(r"interanual|anual", bajo) else "m/m" if re.search(r"intermensual|mensual", bajo) else "q/q" if "trimestral" in bajo else None
                if pref:
                    temas = [r for r in temas if pref in r["noticia"]] or temas
            if len(temas) == 1:
                r = temas[0]
                p = num(r["prevision"])
                # si el calendario tiene previsión y no coincide con la esperada del titular, no es esta noticia
                if esp is not None and p is not None and abs(p - esp) > 1e-9:
                    return None
                return r
            return None
    return None


def main():
    cal = []
    if os.path.exists(CAL):
        with open(CAL, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                r["_t"] = datetime.strptime(r["fecha_utc"], "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
                cal.append(r)
    estado = {"ultimo_id": 0}
    if os.path.exists(ESTADO):
        with open(ESTADO, encoding="utf-8") as f:
            estado = json.load(f)
    filas = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                filas[(r["fecha_utc"], r["moneda"], r["noticia"])] = r

    mensajes, before = {}, None
    try:
        for _ in range(MAX_PAGINAS if estado["ultimo_id"] else 40):   # la primera vez, ~1 semana hacia atras
            pag = leer_pagina(before)
            if not pag:
                break
            for mid, t, titulo in pag:
                mensajes[mid] = (t, titulo)
            before = min(m for m, _, _ in pag)
            if before <= estado["ultimo_id"]:
                break
            time.sleep(1)
    except Exception as e:
        print(f"No se pudo leer el canal: {e}. No se cambia nada.")
        return 0
    if not mensajes:
        print("Canal sin mensajes legibles. No se cambia nada.")
        return 0

    ahora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    nuevos = sin_pareja = 0
    for mid in sorted(mensajes):
        if mid <= estado["ultimo_id"]:
            continue
        t, titulo = mensajes[mid]
        x = extraer(titulo)
        if not x:
            continue
        real, esp = x
        r = emparejar(t, titulo, real, esp, cal)
        if r is None:
            sin_pareja += 1
            continue
        k = (r["fecha_utc"], r["moneda"], r["noticia"])
        if k in filas:
            continue                      # la primera publicación manda (repite titulares)
        filas[k] = {"fecha_utc": k[0], "moneda": k[1], "noticia": k[2], "real": f"{real:g}",
                    "esperado": "" if esp is None else f"{esp:g}", "mensaje": f"https://t.me/{CANAL}/{mid}", "visto_utc": ahora}
        nuevos += 1
        print(f"  {k[0]} {k[1]} {k[2]}: real {real:g}, esperado {esp}")
    estado["ultimo_id"] = max(estado["ultimo_id"], max(mensajes))

    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, lineterminator="\n")
        w.writeheader()
        for k in sorted(filas):
            w.writerow(filas[k])
    with open(ESTADO, "w", encoding="utf-8") as f:
        json.dump(estado, f)
    print(f"FXStreet: {len(mensajes)} mensajes leídos, {nuevos} datos reales nuevos, {sin_pareja} titulares con dato sin pareja en el calendario, {len(filas)} en total.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
