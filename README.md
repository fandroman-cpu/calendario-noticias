# Calendario de noticias

Robot que guarda el calendario económico (ForexFactory, feed público de la semana) **cada hora** y el **dato real**
(titulares del canal público de Telegram de FXStreet Español) **cada 15 minutos**, con GitHub Actions, sin necesidad
de tener ningún ordenador encendido.

- `semana_actual.json`: el calendario de la semana tal cual (hora, moneda, impacto, previsión, anterior).
- `noticias.csv`: todas las noticias acumuladas desde que funciona el robot. La columna `real` se rellena con el
  "anterior" de la siguiente publicación de la misma noticia (puede venir revisado; ver `real_fuente`).
- `reales.csv`: dato real y esperado según FXStreet de cada noticia del calendario, con el enlace al mensaje. Solo
  números: el texto de los mensajes no se guarda (es de FXStreet).
- `fxstreet.py`: el lector del canal. `fxstreet_estado.json`: último mensaje leído.
- `actualizar.py`: el robot (solo biblioteca estándar de Python). `.github/workflows/actualizar.yml`: cuándo se ejecuta.

Las horas de `noticias.csv` están en UTC. Datos públicos del calendario económico; nada personal ni de cuentas.
