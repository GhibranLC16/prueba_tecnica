"""
Tests del EJERCICIO 6.

Te damos DOS: el camino feliz y el camino de abstención, que es el que de
verdad importa. Agrega al menos DOS más — el caso `DUDOSO` y algún borde
(pregunta vacía, workspace inexistente, pregunta sin ninguna palabra en común
con el corpus).

Fíjate que estos tests no levantan el servidor: llaman a `consultar()`
directamente. Si tu lógica quedó atrapada dentro del handler HTTP, no vas a
poder escribirlos, y eso ya es una señal sobre el diseño.
"""

import pytest

from app import UMBRAL_ALTO, UMBRAL_MINIMO, consultar, decidir


@pytest.mark.asyncio
async def test_pregunta_sustentada_devuelve_respuesta_con_fuente():
    r = await consultar("¿Cuántos días de garantía tiene el plan Pro?", "acme")

    assert r["veredicto"] == "APROBADO"
    assert r["respuesta"] is not None
    assert "15 días" in r["respuesta"]
    assert r["fragmentos"][0]["source_id"] == "src-1"
    assert r["fragmentos"][0]["similitud"] >= UMBRAL_MINIMO


@pytest.mark.asyncio
async def test_pregunta_sin_evidencia_no_inventa_respuesta():
    # El corpus no dice nada del plan Enterprise. El recuperador igual devuelve
    # fragmentos parecidos —habla de planes y de garantías— pero ninguno responde.
    r = await consultar("¿cuánto dura la garantía del plan Enterprise?", "acme")

    assert r["veredicto"] == "SIN_EVIDENCIA"
    assert r["respuesta"] is None
    assert r["fragmentos"], "el recuperador sí devolvió fragmentos"
    assert r["fragmentos"][0]["similitud"] < UMBRAL_MINIMO
    assert "0.55" in r["motivo"] or "55" in r["motivo"], "el motivo debe citar el umbral"


# --- TUS TESTS AQUÍ ---

def _fragmento(similitud: float) -> dict:
    """Fragmento de mentira, para probar la decisión sin pasar por el corpus."""
    return {
        "source_id": "src-x",
        "titulo": "Documento de prueba",
        "chunk": 0,
        "texto": "texto del fragmento",
        "similitud": similitud,
    }


@pytest.mark.asyncio
async def test_evidencia_intermedia_responde_pero_marcada_como_dudosa():
    """El caso DUDOSO: hay sustento parcial, se responde y se manda a revisar.

    El corpus habla de cambios de plan, pero no responde exactamente lo que se
    pregunta. Es justo la pregunta que en fixtures/db.json (answers/a-2) el
    sistema viejo respondió con un "según la documentación, sí se puede" y una
    similitud de 0.34: aquí no se aprueba sola, va marcada.
    """
    r = await consultar("¿Puedo cambiar de plan a mitad de mes?", "acme")

    assert r["veredicto"] == "DUDOSO"
    assert r["respuesta"] is not None
    # Se responde con el texto literal del mejor fragmento, no con texto nuevo.
    assert r["respuesta"] == r["fragmentos"][0]["texto"]
    assert UMBRAL_MINIMO <= r["fragmentos"][0]["similitud"] < UMBRAL_ALTO
    # El motivo tiene que traer los números que justifican la decisión.
    assert "0.55" in r["motivo"] and "0.75" in r["motivo"]


@pytest.mark.asyncio
async def test_pregunta_vacia_no_revienta_y_se_abstiene():
    """Borde: la caja de texto enviada vacía llega igual al pipeline."""
    r = await consultar("", "acme")

    assert r["veredicto"] == "SIN_EVIDENCIA"
    assert r["respuesta"] is None
    assert r["fragmentos"] == []
    assert r["intencion"] == "desconocido"
    assert r["especialista"] is None


@pytest.mark.asyncio
async def test_pregunta_sin_ninguna_palabra_del_corpus_no_recupera_nada():
    """Borde distinto al anterior: hay pregunta, pero el corpus no la roza.

    Aquí el recuperador devuelve lista vacía, no fragmentos malos. Son dos
    caminos diferentes hacia SIN_EVIDENCIA y los dos tienen que terminar en
    respuesta None.
    """
    r = await consultar("xyzzy plugh quux", "acme")

    assert r["fragmentos"] == []
    assert r["veredicto"] == "SIN_EVIDENCIA"
    assert r["respuesta"] is None
    assert "0.55" in r["motivo"], "el motivo debe decir cuánto hacía falta"


@pytest.mark.asyncio
async def test_workspace_inexistente_no_rompe_la_consulta():
    """Decisión consciente, distinta a la del reporte de cobertura.

    El corpus de esta prueba es global (search no recibe workspace_id), así que
    consultar no toca el almacenamiento del workspace y no puede fallar por un
    id inexistente: lo devuelve tal cual para trazabilidad. El reporte de
    cobertura sí lee ese almacenamiento y por eso allí el KeyError se propaga.
    """
    r = await consultar("¿Cuántos días de garantía tiene el plan Pro?", "no-existe")

    assert r["workspace"] == "no-existe"
    assert r["veredicto"] == "APROBADO"
    assert set(r) == {
        "pregunta", "workspace", "intencion", "especialista",
        "fragmentos", "veredicto", "motivo", "respuesta",
    }


def test_los_bordes_exactos_de_los_umbrales():
    """Los umbrales son inclusivos hacia arriba; se prueba sin tocar el corpus.

    Justo en el umbral se responde (dudoso), justo por debajo no se responde.
    Es la línea que decide si el asistente inventa o se calla.
    """
    assert decidir([])[0] == "SIN_EVIDENCIA"
    assert decidir([_fragmento(0.54)])[0] == "SIN_EVIDENCIA"
    assert decidir([_fragmento(UMBRAL_MINIMO)])[0] == "DUDOSO"
    assert decidir([_fragmento(0.74)])[0] == "DUDOSO"
    assert decidir([_fragmento(UMBRAL_ALTO)])[0] == "APROBADO"
    assert decidir([_fragmento(1.0)])[0] == "APROBADO"

    # Abstenerse significa devolver None, no devolver el fragmento igual.
    assert decidir([_fragmento(0.54)])[2] is None
    assert decidir([_fragmento(UMBRAL_MINIMO)])[2] == "texto del fragmento"
