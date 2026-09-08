"""
Herramienta del paso Clasificador: reporte de cobertura por intención.

EJERCICIO 2.

Contexto de producto: antes de activar el asistente en un workspace, el equipo
quiere ver "de tus 200 preguntas, 80 son de facturación, 40 de soporte y 60 no
supe de qué son". Ese último número es el que decide si el asistente está listo
o si al cliente le falta subir contenido.
"""

from __future__ import annotations

import asyncio
import logging

from config.intents import UNKNOWN, classify_intent
from shared.clients import get_db_client, get_storage_client

logger = logging.getLogger(__name__)


async def count_messages_by_intent(workspace_id: str) -> dict[str, int]:
    """Cuenta los mensajes de un workspace agrupados por intención.

    Comportamiento esperado:

    1. Lee las intenciones válidas de la tabla `intents` de la base de datos.
       Solo cuentan las que tienen `active: true`.
    2. Lista los mensajes del workspace con el cliente de almacenamiento.
    3. Clasifica cada mensaje con `config.intents.classify_intent`.
    4. Devuelve `{intencion: conteo}` incluyendo:
       - todas las intenciones activas, **aunque su conteo sea 0**;
       - la intención `desconocido`, siempre presente.
       Las intenciones inactivas no aparecen en el resultado.

    Restricciones (se evalúan):
    - Reutiliza los singletons de `shared.clients`. No construyas clientes
      nuevos dentro de esta función.
    - Es `async`: usa `await` sobre las llamadas de los clientes.
    - Si el workspace no existe, el cliente levanta `KeyError`. Decide qué hace
      la herramienta en ese caso y **documenta tu decisión en un comentario**:
      propagar, devolver dict vacío o devolver ceros no son equivalentes para
      el agente que la llama.
    - Deja al menos un log útil, siguiendo el patrón del módulo.

    Args:
        workspace_id: por ejemplo `acme`.

    Returns:
        Diccionario `{intencion: conteo}`.

    Raises:
        KeyError: si el workspace no existe (ver la nota de diseño abajo).
    """
    # Singletons: se piden, no se construyen. Instanciar un cliente por llamada
    # abriría una conexión por invocación de la herramienta.
    db = get_db_client()
    storage = get_storage_client()

    # DECISIÓN — workspace inexistente: se PROPAGA el KeyError.
    #
    # Las tres opciones no son equivalentes para el agente que llama:
    #   - "ceros" es la peor: un workspace que no existe se vería idéntico a uno
    #     real sin mensajes (initech). El agente reportaría "0 de 0 clasificadas"
    #     como si fuera un dato del cliente, y producto tomaría una decisión de
    #     activación sobre un número inventado.
    #   - "dict vacío" es ambiguo por el mismo motivo, y además rompe el contrato
    #     de esta función (siempre devuelve las activas + `desconocido`).
    #   - propagar es lo correcto: un workspace inexistente no es un estado de
    #     los datos, es un error de programación o de configuración (un id mal
    #     escrito). Falla fuerte, temprano y con el id en el mensaje; quien
    #     llama decide si lo captura. Un reporte de cobertura sólo debe devolver
    #     números en los que se pueda confiar.
    #
    # Las dos lecturas son independientes, así que van en paralelo. Si
    # `list_messages` levanta KeyError, `gather` lo propaga tal cual.
    intent_rows, mensajes = await asyncio.gather(
        db.table("intents").where("active", True).get(),
        storage.list_messages(workspace_id),
    )

    # El catálogo manda: el reporte se arma desde la base de datos, no desde
    # INTENTS. Activar o desactivar una intención es una decisión de producto y
    # no debería requerir tocar código.
    conteo: dict[str, int] = {row.id: 0 for row in intent_rows}
    # `desconocido` siempre presente: es la métrica que mira producto, y si el
    # workspace no tiene ninguno debe verse el 0 explícito, no la ausencia.
    conteo[UNKNOWN] = 0

    inactivos = 0
    for mensaje in mensajes:
        intencion = classify_intent(mensaje)
        if intencion in conteo:
            conteo[intencion] += 1
        else:
            # La intención existe en el catálogo pero está desactivada (o ya no
            # está). No se reporta bajo su propia clave —el contrato dice que
            # las inactivas no aparecen— y tampoco se suma a `desconocido`:
            # `desconocido` significa "el clasificador no supo", no "el producto
            # decidió no atender esto". Mezclarlas ensuciaría justo el número
            # que decide si el asistente está listo. Queda en el log.
            inactivos += 1

    total = len(mensajes)
    logger.info(
        "cobertura %s: %d mensajes, %d sin clasificar (%.0f%%), %d de intención inactiva",
        workspace_id, total, conteo[UNKNOWN],
        (conteo[UNKNOWN] / total * 100) if total else 0.0,
        inactivos,
    )
    return conteo
