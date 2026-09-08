"""
Consola del Asistente — EJERCICIO 6.

Arranca así:

    python app.py            # http://localhost:8000

El servidor y el esqueleto de la página ya funcionan: si lo corres ahora mismo
verás la página, escribirás una pregunta y te devolverá un error porque
`consultar()` todavía no está implementada. Eso es lo que tú construyes.

NO agregues dependencias. Todo esto sale de la librería estándar a propósito:
nada de Flask, FastAPI, React ni CSS externo. Feo pero claro está bien —
no evaluamos diseño gráfico, evaluamos que se entienda lo que pasó.
"""

from __future__ import annotations

import asyncio
import json
import logging
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from config.intents import classify_intent, specialist_for
from shared.retriever import search

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger("consola")

PUERTO = 8000

# Umbrales de decisión. Son un punto de partida, no una verdad revelada:
# si los cambias, di por qué en NOTAS.md.
UMBRAL_MINIMO = 0.55   # por debajo de esto no hay evidencia suficiente
UMBRAL_ALTO = 0.75     # por debajo de esto la respuesta va marcada como dudosa

# Los tres veredictos como constantes: los comparten el backend, los tests y la
# página, y un typo dentro de un literal suelto no lo caza nadie.
APROBADO = "APROBADO"
DUDOSO = "DUDOSO"
SIN_EVIDENCIA = "SIN_EVIDENCIA"


# ---------------------------------------------------------------------------
# LO QUE TIENES QUE IMPLEMENTAR
# ---------------------------------------------------------------------------

def decidir(fragmentos: list[dict]) -> tuple[str, str, str | None]:
    """Decide el veredicto a partir de los fragmentos recuperados.

    Va aparte de `consultar` a propósito: es la regla de negocio del ejercicio
    y es pura (sin red, sin await, sin estado), así que se puede probar en los
    bordes exactos de los umbrales sin montar el pipeline entero.

    Returns:
        `(veredicto, motivo, respuesta)`. `respuesta` es `None` cuando el
        asistente se abstiene.
    """
    # Sin fragmentos no hay nada que citar. No es un caso raro: el recuperador
    # devuelve lista vacía cuando la pregunta no comparte ni una palabra con el
    # corpus, y también cuando la pregunta viene vacía.
    if not fragmentos:
        return (
            SIN_EVIDENCIA,
            f"El recuperador no devolvió ningún fragmento: no hay nada que citar "
            f"(se necesita al menos {UMBRAL_MINIMO} de similitud para responder).",
            None,
        )

    # `search` ya ordena de mayor a menor similitud: el mejor es el primero.
    mejor = fragmentos[0]
    similitud = mejor["similitud"]

    if similitud < UMBRAL_MINIMO:
        # El camino que más importa. Recuperar algo no es haber encontrado la
        # respuesta: hay fragmentos parecidos, pero ninguno la sustenta, así que
        # no se responde. Devolver igual el mejor fragmento aquí sería justo la
        # respuesta segura y falsa que este ejercicio busca evitar.
        return (
            SIN_EVIDENCIA,
            f"Similitud {similitud:.2f}, por debajo del mínimo de {UMBRAL_MINIMO}: "
            f"el asistente se abstiene.",
            None,
        )

    if similitud < UMBRAL_ALTO:
        return (
            DUDOSO,
            f"Similitud {similitud:.2f}, entre el mínimo de {UMBRAL_MINIMO} y el "
            f"alto de {UMBRAL_ALTO}: se responde, pero marcado para revisión.",
            mejor["texto"],
        )

    return (
        APROBADO,
        f"Similitud {similitud:.2f}, alcanza el umbral alto de {UMBRAL_ALTO}.",
        mejor["texto"],
    )


async def consultar(pregunta: str, workspace_id: str = "acme") -> dict:
    """Ejecuta el pipeline completo sobre una pregunta y devuelve qué pasó.

    Esta función es el corazón del ejercicio y debe ser **testeable sin
    levantar el servidor**: recibe texto, devuelve un diccionario.

    Pasos:

    1. **Clasificar** la intención con `config.intents.classify_intent`.
    2. **Recuperar** fragmentos con `shared.retriever.search`.
    3. **Decidir** el veredicto según el mejor puntaje de similitud:
       - `SIN_EVIDENCIA` si no hay fragmentos o el mejor queda por debajo de
         `UMBRAL_MINIMO`. En este caso **no se responde**: `respuesta` es
         `None`. Este camino es el más importante de los tres.
       - `DUDOSO` si el mejor está entre `UMBRAL_MINIMO` y `UMBRAL_ALTO`.
         Se responde, pero marcado para revisión.
       - `APROBADO` si el mejor llega a `UMBRAL_ALTO` o más.
    4. **Redactar**: en esta prueba no hay modelo de lenguaje ni llamadas a
       ninguna API. La "respuesta" es el texto literal del mejor fragmento.
       Así se garantiza que nada de lo que muestra la consola esté inventado.

    Devuelve exactamente esta forma (los tests y la página dependen de ella):

        {
          "pregunta":    "¿Cuántos días de garantía tiene el plan Pro?",
          "workspace":   "acme",
          "intencion":   "facturacion",
          "especialista": "billing_agent",     # o None si la intención es desconocida
          "fragmentos":  [ {source_id, titulo, chunk, texto, similitud}, ... ],
          "veredicto":   "APROBADO" | "DUDOSO" | "SIN_EVIDENCIA",
          "motivo":      "Similitud 0.37, por debajo del mínimo de 0.55",
          "respuesta":   "El plan Pro incluye…"   # None si SIN_EVIDENCIA
        }

    El `motivo` lo lee un humano cuando algo sale raro: que diga números.
    """
    # 1. Clasificar. `classify_intent` ya aguanta None y vacío sin reventar.
    intencion = classify_intent(pregunta)
    especialista = specialist_for(intencion)

    # 2. Recuperar. En esta prueba el corpus (`sources`) es global, no por
    #    workspace: `search` no recibe workspace_id. Por eso una pregunta sobre
    #    un workspace inexistente NO falla aquí —a diferencia del reporte de
    #    cobertura, que sí lee el almacenamiento del workspace—; el id sólo
    #    viaja de vuelta para trazabilidad. Cuando el corpus se separe por
    #    cliente, esta línea es el único punto que hay que tocar.
    fragmentos = await search(pregunta or "")

    # 3 y 4. Decidir y redactar. La respuesta es texto literal del corpus,
    #        nunca texto generado.
    veredicto, motivo, respuesta = decidir(fragmentos)

    logger.info(
        "consulta ws=%s intencion=%s veredicto=%s fragmentos=%d pregunta=%r",
        workspace_id, intencion, veredicto, len(fragmentos), pregunta,
    )

    return {
        "pregunta": pregunta,
        "workspace": workspace_id,
        "intencion": intencion,
        "especialista": especialista,
        "fragmentos": fragmentos,
        "veredicto": veredicto,
        "motivo": motivo,
        "respuesta": respuesta,
    }


# ---------------------------------------------------------------------------
# LA PÁGINA
#
# Objetivo: que un humano entienda de un vistazo qué hizo el asistente y por
# qué. Los tres veredictos no se distinguen sólo por el texto —eso se lee mal y
# se lee tarde— sino por color, borde, icono y sobre todo por la FORMA del
# bloque de respuesta: cuando no hay evidencia no aparece una respuesta con un
# aviso al lado, aparece un bloque de abstención en el lugar donde debería ir
# la respuesta. No se puede confundir con una respuesta sustentada.
#
# Los umbrales NO están escritos a mano en el HTML: se inyectan desde el
# backend en `render_pagina()`, para que la página y la decisión no discrepen.
# Todo el texto se pinta con textContent, nunca con innerHTML: viene del corpus
# y de lo que escribe el usuario.
# ---------------------------------------------------------------------------

PAGINA = """<!doctype html>
<html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Consola del Asistente</title>
<style>
  :root {
    --ok:#0f7b46;   --ok-bg:#e9f7ef;   --ok-borde:#8fd6b0;
    --duda:#8a5a00; --duda-bg:#fff6e3; --duda-borde:#f0c674;
    --nada:#a41c1c; --nada-bg:#fdecec; --nada-borde:#eda1a1;
    --linea:#dde2e9; --tenue:#5b6675;
  }
  * { box-sizing: border-box; }
  body { font-family: system-ui, sans-serif; max-width: 860px; margin: 40px auto;
         padding: 0 20px; color: #1a2330; background: #fff; }
  h1 { font-size: 22px; margin-bottom: 4px; }
  .sub { color: var(--tenue); font-size: 14px; margin-top: 0; }
  input[type=text] { width: 100%; padding: 10px; font-size: 16px;
                     border: 1px solid var(--linea); border-radius: 6px; }
  button { padding: 10px 18px; font-size: 15px; cursor: pointer; border: 0;
           border-radius: 6px; background: #1a2330; color: #fff; }
  select { padding: 9px; font-size: 15px; border: 1px solid var(--linea);
           border-radius: 6px; }
  .fila { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }

  /* --- veredicto: la pieza que no se puede confundir --- */
  .veredicto { border-left: 8px solid; border-radius: 8px; padding: 14px 18px;
               margin: 26px 0 18px; }
  .veredicto h2 { margin: 0; font-size: 19px; letter-spacing: .04em; }
  .veredicto .motivo { margin: 6px 0 0; font-size: 14px; }
  .v-ok   { border-color: var(--ok);   background: var(--ok-bg);   color: var(--ok); }
  .v-duda { border-color: var(--duda); background: var(--duda-bg); color: var(--duda); }
  .v-nada { border-color: var(--nada); background: var(--nada-bg); color: var(--nada); }

  /* --- qué entendió --- */
  .meta { display: flex; gap: 8px; flex-wrap: wrap; margin-bottom: 18px; }
  .chip { font-size: 13px; border: 1px solid var(--linea); border-radius: 999px;
          padding: 4px 12px; background: #f7f9fb; }
  .chip b { font-weight: 600; }

  /* --- respuesta / abstención --- */
  .respuesta { border: 1px solid var(--linea); border-radius: 8px; padding: 16px 18px; }
  .respuesta.duda { border-color: var(--duda-borde); background: var(--duda-bg); }
  .respuesta .texto { font-size: 16px; line-height: 1.5; margin: 8px 0 0; }
  .abstencion { border: 2px dashed var(--nada-borde); background: var(--nada-bg);
                border-radius: 8px; padding: 18px; text-align: center; }
  .abstencion .grande { font-size: 17px; font-weight: 700; color: var(--nada); }
  .abstencion .chico { font-size: 14px; color: var(--nada); margin-top: 6px; }
  .etiqueta { font-size: 12px; text-transform: uppercase; letter-spacing: .08em;
              color: var(--tenue); margin: 26px 0 8px; }
  .cita { font-size: 13px; color: var(--tenue); margin-top: 10px; }

  /* --- fragmentos --- */
  .frag { border: 1px solid var(--linea); border-left: 4px solid var(--linea);
          border-radius: 6px; padding: 10px 14px; margin-bottom: 10px; }
  .frag.usado { border-left-color: var(--ok); background: #fbfefc; }
  .frag.duda  { border-left-color: var(--duda); }
  .frag.bajo  { opacity: .72; }
  .frag .cab { display: flex; justify-content: space-between; gap: 10px;
               font-size: 13px; color: var(--tenue); }
  .frag .cab .pct { font-variant-numeric: tabular-nums; font-weight: 700;
                    color: #1a2330; }
  .frag .txt { font-size: 14px; line-height: 1.45; margin: 8px 0 0; }
  .barra { height: 6px; background: #eef1f5; border-radius: 3px; margin-top: 8px; }
  .barra span { display: block; height: 100%; border-radius: 3px; background: #b9c2ce; }
  .barra span.alto  { background: var(--ok); }
  .barra span.medio { background: var(--duda); }
  .barra span.bajo  { background: var(--nada); }
  .usado-tag { font-size: 11px; text-transform: uppercase; letter-spacing: .06em;
               color: var(--ok); font-weight: 700; }
  .leyenda { font-size: 12px; color: var(--tenue); margin-top: 14px; }
  .vacio { color: var(--tenue); font-size: 14px; }
</style>
</head><body>
  <h1>Consola del Asistente</h1>
  <p class="sub">Abstenerse cuenta como acierto: si no hay evidencia, no hay respuesta.</p>

  <form id="f">
    <input type="text" id="q" placeholder="Escribe una pregunta…" autofocus>
    <p class="fila">
      <select id="ws">
        <option value="acme">acme</option>
        <option value="globex">globex</option>
        <option value="initech">initech</option>
      </select>
      <button type="submit">Preguntar</button>
    </p>
  </form>

  <div id="out"><p class="vacio">Escribe una pregunta para empezar.</p></div>

<script>
const UMBRAL_MINIMO = __UMBRAL_MINIMO__;
const UMBRAL_ALTO = __UMBRAL_ALTO__;

const VEREDICTOS = {
  APROBADO:      { clase: 'v-ok',   titulo: 'APROBADO',
                   nota: 'La respuesta está sustentada en el corpus.' },
  DUDOSO:        { clase: 'v-duda', titulo: 'DUDOSO',
                   nota: 'Se responde, pero necesita revisión humana.' },
  SIN_EVIDENCIA: { clase: 'v-nada', titulo: 'SIN EVIDENCIA',
                   nota: 'El asistente NO responde.' },
};

// Todo entra por textContent: el texto viene del corpus y del usuario, y no
// queremos inyectar HTML con eso.
function el(tag, clase, texto) {
  const n = document.createElement(tag);
  if (clase) n.className = clase;
  if (texto !== undefined && texto !== null) n.textContent = texto;
  return n;
}

function chip(rotulo, valor) {
  const c = el('span', 'chip');
  c.appendChild(el('b', null, rotulo + ': '));
  c.appendChild(document.createTextNode(valor));
  return c;
}

function pinta(d) {
  const out = document.getElementById('out');
  out.textContent = '';
  const v = VEREDICTOS[d.veredicto] || VEREDICTOS.SIN_EVIDENCIA;

  // 1. Veredicto, arriba del todo y con su propio color.
  const caja = el('div', 'veredicto ' + v.clase);
  caja.appendChild(el('h2', null, v.titulo));
  caja.appendChild(el('p', 'motivo', v.nota + ' ' + d.motivo));
  out.appendChild(caja);

  // 2. Qué entendió el asistente.
  const meta = el('div', 'meta');
  meta.appendChild(chip('Intención', d.intencion));
  meta.appendChild(chip('Especialista', d.especialista || 'ninguno (nadie se hace cargo)'));
  meta.appendChild(chip('Workspace', d.workspace));
  meta.appendChild(chip('Fragmentos', String(d.fragmentos.length)));
  out.appendChild(meta);

  // 3. La respuesta, o el hueco donde debería estar.
  out.appendChild(el('p', 'etiqueta', 'Respuesta'));
  if (d.respuesta === null || d.respuesta === undefined) {
    const a = el('div', 'abstencion');
    a.appendChild(el('div', 'grande', 'No hay respuesta.'));
    a.appendChild(el('div', 'chico',
      'Ningún fragmento del corpus sustenta esta pregunta. ' +
      'Antes que inventar, el asistente se calla.'));
    out.appendChild(a);
  } else {
    const r = el('div', 'respuesta' + (d.veredicto === 'DUDOSO' ? ' duda' : ''));
    if (d.veredicto === 'DUDOSO') {
      r.appendChild(el('div', 'usado-tag', 'Revisar antes de enviar'));
    }
    r.appendChild(el('p', 'texto', d.respuesta));
    const f = d.fragmentos[0];
    r.appendChild(el('p', 'cita',
      'Fuente: ' + f.titulo + ' (' + f.source_id + ', fragmento ' + f.chunk +
      ') — similitud ' + f.similitud.toFixed(2) +
      '. Texto literal del corpus, sin reescribir.'));
    out.appendChild(r);
  }

  // 4. En qué se basó, o qué recuperó y descartó.
  out.appendChild(el('p', 'etiqueta',
    'Fragmentos recuperados (' + d.fragmentos.length + ')'));
  if (!d.fragmentos.length) {
    out.appendChild(el('p', 'vacio',
      'El recuperador no devolvió nada: la pregunta no comparte ninguna palabra con el corpus.'));
  }
  d.fragmentos.forEach(function (f, i) {
    const usado = i === 0 && d.respuesta !== null && d.respuesta !== undefined;
    let clase = 'frag';
    if (usado) clase += (d.veredicto === 'DUDOSO' ? ' duda' : ' usado');
    if (f.similitud < UMBRAL_MINIMO) clase += ' bajo';

    const c = el('div', clase);
    const cab = el('div', 'cab');
    cab.appendChild(el('span', null,
      f.titulo + ' · ' + f.source_id + ' · fragmento ' + f.chunk));
    const der = el('span');
    if (usado) der.appendChild(el('span', 'usado-tag', 'usado '));
    der.appendChild(el('span', 'pct', f.similitud.toFixed(2)));
    cab.appendChild(der);
    c.appendChild(cab);
    c.appendChild(el('p', 'txt', f.texto));

    const barra = el('div', 'barra');
    const nivel = f.similitud >= UMBRAL_ALTO ? 'alto'
                : f.similitud >= UMBRAL_MINIMO ? 'medio' : 'bajo';
    const relleno = el('span', nivel);
    relleno.style.width = Math.round(f.similitud * 100) + '%';
    barra.appendChild(relleno);
    c.appendChild(barra);
    out.appendChild(c);
  });

  out.appendChild(el('p', 'leyenda',
    'Umbrales: por debajo de ' + UMBRAL_MINIMO + ' no se responde; entre ' +
    UMBRAL_MINIMO + ' y ' + UMBRAL_ALTO + ' se responde marcado como dudoso; ' +
    'desde ' + UMBRAL_ALTO + ' se aprueba.'));
}

document.getElementById('f').onsubmit = async (e) => {
  e.preventDefault();
  const q = document.getElementById('q').value;
  const ws = document.getElementById('ws').value;
  const out = document.getElementById('out');
  out.textContent = 'Consultando…';
  try {
    const r = await fetch(`/api/consulta?q=${encodeURIComponent(q)}&ws=${ws}`);
    const data = await r.json();
    if (!r.ok) {
      out.textContent = '';
      const caja = el('div', 'veredicto v-nada');
      caja.appendChild(el('h2', null, 'ERROR ' + r.status));
      caja.appendChild(el('p', 'motivo', data.error || 'sin detalle'));
      out.appendChild(caja);
      return;
    }
    pinta(data);
  } catch (err) {
    out.textContent = 'Error: ' + err;
  }
};
</script>
</body></html>
"""


def render_pagina() -> str:
    """Inyecta los umbrales del backend en la página.

    Los umbrales viven en un único sitio (arriba de este módulo). Si mañana
    `UMBRAL_MINIMO` sube a 0.60, la leyenda y los colores de las barras se
    mueven solos; escribirlos a mano en el HTML es como terminan mintiendo.
    """
    return (
        PAGINA
        .replace("__UMBRAL_MINIMO__", str(UMBRAL_MINIMO))
        .replace("__UMBRAL_ALTO__", str(UMBRAL_ALTO))
    )


# ---------------------------------------------------------------------------
# SERVIDOR — ya funciona. Puedes tocarlo si lo necesitas, pero no hace falta.
# ---------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):

    def _send(self, code, body, content_type):
        payload = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        url = urlparse(self.path)

        if url.path in ("/", "/index.html"):
            return self._send(200, render_pagina(), "text/html")

        if url.path == "/api/consulta":
            params = parse_qs(url.query)
            pregunta = (params.get("q") or [""])[0]
            workspace = (params.get("ws") or ["acme"])[0]
            try:
                data = asyncio.run(consultar(pregunta, workspace))
                return self._send(200, json.dumps(data, ensure_ascii=False), "application/json")
            except NotImplementedError as exc:
                return self._send(
                    501, json.dumps({"error": str(exc)}, ensure_ascii=False),
                    "application/json")
            except Exception:
                logger.exception("fallo al consultar %r", pregunta)
                return self._send(
                    500, json.dumps({"error": "error interno, revisa la consola"},
                                    ensure_ascii=False), "application/json")

        self._send(404, json.dumps({"error": "no encontrado"}), "application/json")

    def log_message(self, fmt, *args):
        logger.info("%s", fmt % args)


if __name__ == "__main__":
    print(f"\n  Consola del Asistente  →  http://localhost:{PUERTO}\n")
    HTTPServer(("127.0.0.1", PUERTO), Handler).serve_forever()
