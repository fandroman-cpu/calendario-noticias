# Calendario de noticias

Robot que guarda el calendario económico (ForexFactory, feed público de la semana) **cada hora**, con GitHub
Actions, sin necesidad de tener ningún ordenador encendido.

- `semana_actual.json`: el calendario de la semana tal cual (hora, moneda, impacto, previsión, anterior).
- `noticias.csv`: todas las noticias acumuladas desde que funciona el robot. La columna `real` se rellena con el
  "anterior" de la siguiente publicación de la misma noticia (puede venir revisado; ver `real_fuente`).
- `actualizar.py`: el robot (solo biblioteca estándar de Python). `.github/workflows/actualizar.yml`: cuándo se ejecuta.

Las horas de `noticias.csv` están en UTC. Datos públicos del calendario económico; nada personal ni de cuentas.
