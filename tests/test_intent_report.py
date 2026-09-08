"""
Tests del EJERCICIO 2.

Te damos UN test de ejemplo para que veas el estilo. Debes agregar al menos
CUATRO más, cubriendo:

  - un workspace con mensajes variados (verifica los conteos exactos)
  - un workspace vacío
  - la intención inactiva de la base de datos (`ventas`) — no debe aparecer
  - un workspace inexistente — el comportamiento que tú decidiste y documentaste
  - que NO se instancian clientes nuevos (usa `clients._INSTANTIATIONS`)

Nombra cada test de forma que al leer el nombre se entienda qué protege.
"""

import pytest

from shared import clients
from tools.intent_report_tool import count_messages_by_intent


@pytest.mark.asyncio
async def test_globex_solo_tiene_mensajes_de_soporte():
    result = await count_messages_by_intent("globex")

    assert result["soporte_tecnico"] == 4
    assert result["facturacion"] == 0
    assert result["cuenta"] == 0
    assert result["desconocido"] == 0


# --- TUS TESTS AQUÍ ---

@pytest.mark.asyncio
async def test_acme_reparte_los_mensajes_entre_las_tres_intenciones_y_los_desconocidos():
    """Conteos exactos sobre un workspace con mensajes variados.

    acme tiene 10 mensajes: 3 de facturación, 1 de soporte, 3 de cuenta y 3 que
    nadie sabe qué son ('> no funciona' es sólo texto citado, 'Hola' y 'ok').
    """
    result = await count_messages_by_intent("acme")

    assert result == {
        "facturacion": 3,
        "soporte_tecnico": 1,
        "cuenta": 3,
        "desconocido": 3,
    }
    # Ningún mensaje se pierde por el camino.
    assert sum(result.values()) == 10


@pytest.mark.asyncio
async def test_workspace_sin_mensajes_devuelve_todas_las_intenciones_en_cero():
    """initech existe pero está vacío: el reporte son ceros, no un dict vacío.

    Producto necesita ver la fila con 0 para saber que la intención se está
    midiendo; si la clave desaparece, el tablero no distingue "cero" de "no
    medido".
    """
    result = await count_messages_by_intent("initech")

    assert result == {
        "facturacion": 0,
        "soporte_tecnico": 0,
        "cuenta": 0,
        "desconocido": 0,
    }


@pytest.mark.asyncio
async def test_intencion_inactiva_de_la_base_no_aparece_en_el_reporte():
    """'ventas' está en la tabla `intents` con active=false: no se reporta."""
    db = clients.get_db_client()
    filas = {row.id: row.to_dict() for row in await db.table("intents").get()}
    assert filas["ventas"]["active"] is False, "la fixture ya no describe el caso"

    result = await count_messages_by_intent("acme")

    assert "ventas" not in result
    # Y las activas sí están todas, incluso la que no sumó nada en globex.
    assert set(result) == {"facturacion", "soporte_tecnico", "cuenta", "desconocido"}


@pytest.mark.asyncio
async def test_workspace_inexistente_propaga_keyerror_en_vez_de_inventar_ceros():
    """Decisión documentada en la herramienta: propagar.

    Devolver ceros haría que un id mal escrito se viera exactamente igual que
    initech (un workspace real y vacío), y producto decidiría sobre un número
    que no existe.
    """
    with pytest.raises(KeyError) as exc:
        await count_messages_by_intent("no-existe")

    assert "no-existe" in str(exc.value)


@pytest.mark.asyncio
async def test_no_instancia_clientes_nuevos_aunque_se_llame_varias_veces():
    """Protege la regla de oro de shared/clients.py: un cliente por proceso."""
    await count_messages_by_intent("acme")
    await count_messages_by_intent("globex")
    await count_messages_by_intent("initech")

    assert clients._INSTANTIATIONS == {"db": 1, "storage": 1}


@pytest.mark.asyncio
async def test_mensajes_de_intencion_inactiva_no_contaminan_el_conteo_de_desconocidos(
    monkeypatch,
):
    """Un mensaje entendido pero de intención desactivada no es 'desconocido'.

    `desconocido` significa "el clasificador no supo" y es la métrica que decide
    si el asistente está listo. Si los mensajes de una intención apagada se
    sumaran ahí, el número diría que falta contenido cuando lo que pasó es que
    producto desactivó esa intención a propósito.
    """
    monkeypatch.setattr(
        "tools.intent_report_tool.classify_intent", lambda mensaje: "ventas"
    )

    result = await count_messages_by_intent("globex")  # 4 mensajes, todos 'ventas'

    assert "ventas" not in result
    assert result["desconocido"] == 0
    assert sum(result.values()) == 0
