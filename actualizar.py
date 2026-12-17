"""Robot del calendario economico (lo ejecuta GitHub cada hora, con el ordenador apagado).

1. Descarga el calendario de la semana de ForexFactory (feed publico nfs.faireconomy.media).
2. Lo deja tal cual en semana_actual.json: lo lee la RupturasV16 de cTrader en lugar de ir a ForexFactory.
3. Lo acumula para siempre en noticias.csv (una fila por noticia: hora UTC, moneda, impacto, previsión, anterior).
4. Rellena el DATO REAL de cada noticia: primero el de FXStreet (reales.csv, lo escribe fxstreet.py minutos despues
   del dato) y, cuando sale la siguiente publicacion de la misma noticia, su "anterior" (puede venir revisado).
   La columna real_fuente dice de donde sale.
Si la descarga falla, no toca nada (la siguiente hora lo vuelve a intentar).
Solo usa la biblioteca estándar de Python.
"""
import csv, json, os, sys, urllib.request
from datetime import datetime, timezone

URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
HERE = os.path.dirname(os.path.abspath(__file__))
JSON_OUT = os.path.join(HERE, "semana_actual.json")
CSV_OUT = os.path.join(HERE, "noticias.csv")
COLS = ["fecha_utc", "moneda", "impacto", "noticia", "prevision", "anterior", "real", "real_fuente", "visto_utc"]


def descargar():
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 (calendario-noticias)"})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read().decode("utf-8")
    data = json.loads(body)
    if not isinstance(data, list) or not data or not all({"title", "country", "date", "impact"} <= set(e) for e in data):
        raise ValueError("formato inesperado")
    return body, data


def main():
    try:
        body, data = descargar()
    except Exception as e:  # 429 (limite), caida, formato raro: no se toca nada
        print(f"No se pudo descargar el calendario: {e}. No se cambia nada.")
        return 0

    ahora = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    with open(JSON_OUT, "w", encoding="utf-8", newline="") as f:
        f.write(body)

    filas = {}
    if os.path.exists(CSV_OUT):
        with open(CSV_OUT, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                filas[(r["fecha_utc"], r["moneda"], r["noticia"])] = r
    nuevas = 0
    for e in data:
        t = datetime.fromisoformat(e["date"]).astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M")
        k = (t, e["country"], e["title"])
        r = filas.get(k)
        if r is None:
            r = {c: "" for c in COLS}
            r.update(fecha_utc=t, moneda=e["country"], noticia=e["title"])
            filas[k] = r
            nuevas += 1
        antes = (r["impacto"], r["prevision"], r["anterior"])
        r["impacto"] = e.get("impact") or r["impacto"]
        # la prevision y el anterior pueden cambiar hasta que sale el dato: se guarda lo ultimo visto
        if e.get("forecast"):
            r["prevision"] = e["forecast"]
        if e.get("previous"):
            r["anterior"] = e["previous"]
        if (r["impacto"], r["prevision"], r["anterior"]) != antes:
            r["visto_utc"] = ahora      # solo cambia si algo ha cambiado (asi no se sube cada hora sin motivo)

    # dato real de FXStreet (reales.csv), si todavia no hay ninguno
    reales_fx = os.path.join(HERE, "reales.csv")
    if os.path.exists(reales_fx):
        with open(reales_fx, encoding="utf-8", newline="") as f:
            for x in csv.DictReader(f):
                r = filas.get((x["fecha_utc"], x["moneda"], x["noticia"]))
                if r is not None and not r["real"]:
                    r["real"] = x["real"]
                    r["real_fuente"] = "FXStreet " + x["mensaje"]

    # dato real = "anterior" de la siguiente publicacion de la misma noticia
    por_noticia = {}
    for r in filas.values():
        por_noticia.setdefault((r["moneda"], r["noticia"]), []).append(r)
    reales = 0
    for lista in por_noticia.values():
        lista.sort(key=lambda r: r["fecha_utc"])
        for a, b in zip(lista, lista[1:]):
            if b["anterior"] and b["fecha_utc"] > a["fecha_utc"] and a["real"] != b["anterior"]:
                a["real"] = b["anterior"]
                a["real_fuente"] = "anterior de la publicacion del " + b["fecha_utc"][:10]
                reales += 1

    with open(CSV_OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, lineterminator="\n")
        w.writeheader()
        for k in sorted(filas):
            w.writerow(filas[k])
    print(f"Calendario al dia: {len(data)} noticias esta semana, {nuevas} nuevas, {reales} datos reales rellenados, {len(filas)} en total.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
