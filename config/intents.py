"""
Catálogo de intenciones y clasificación de mensajes.

Es el primer paso del pipeline del asistente: decide de qué trata la pregunta
del usuario para elegir qué especialista la atiende y qué contenido buscar.
Es la pieza más pequeña del sistema y la que más daño hace cuando se equivoca:
una pregunta de facturación ruteada a soporte técnico busca en el corpus
equivocado y produce una respuesta segura y falsa.

EJERCICIO 1: implementa `classify_intent`. No modifiques `INTENTS`.
"""

from __future__ import annotations

import unicodedata

# ---------------------------------------------------------------------------
# Catálogo. NO MODIFICAR.
# Los patrones ya están normalizados: minúsculas, sin acentos, palabras
# separadas por un solo espacio.
# ---------------------------------------------------------------------------
INTENTS: dict[str, dict] = {
    "facturacion": {
        "specialist": "billing_agent",
        "patterns": [
            "factura",
            "cobro",
            "pago",
            "tarjeta",
            "reembolso",
            "garantia",
            "devolucion",
            "cargo duplicado",
        ],
    },
    "soporte_tecnico": {
        "specialist": "support_agent",
        "patterns": [
            "error",
            "no funciona",
            "falla",
            "lento",
            "no carga",
            "se cierra",
        ],
    },
    "cuenta": {
        "specialist": "account_agent",
        "patterns": [
            "contrasena",
            "iniciar sesion",
            "cerrar mi cuenta",
            "cambiar correo",
            "permisos",
            "usuario nuevo",
        ],
    },
}

# Longitud mínima del mensaje (ya normalizado) para intentar clasificarlo.
MIN_LENGTH = 3

# Intención de los mensajes que no matchean nada.
# Los mensajes sin clasificar NO se descartan: alimentan el reporte de
# cobertura del asistente. Ese número es el que le importa a producto.
UNKNOWN = "desconocido"


# ---------------------------------------------------------------------------
# Helpers de texto. La normalizacion vive AQUI y en ningun otro lado.
# ---------------------------------------------------------------------------
def _strip_quoted_lines(text: str) -> str:
    """Elimina las lineas citadas (las que empiezan con ">").

    Opera sobre el texto CRUDO a proposito: necesita los saltos de linea y el
    caracter ">" intactos, y ambos desaparecen al normalizar.
    """
    return "\n".join(
        line for line in text.splitlines() if not line.lstrip().startswith(">")
    )


def _normalize(text: str) -> str:
    """Deja el texto en la misma forma que los patrones de INTENTS.

    Minusculas, sin acentos ni enie, sin signos y con los espacios multiples
    colapsados a uno solo. NFKD descompone "a" + tilde y "n" + virgulilla en
    caracteres base mas marcas combinantes, que se descartan; asi se resuelven
    acentos y "n" con la libreria estandar.
    """
    decomposed = unicodedata.normalize("NFKD", text)
    unaccented = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    # Todo lo que no sea alfanumerico (signos, guiones, saltos de linea) pasa a
    # ser separador; despues split()/join colapsa los espacios repetidos.
    stripped = "".join(ch if ch.isalnum() else " " for ch in unaccented.lower())
    return " ".join(stripped.split())


def classify_intent(message: str) -> str:
    """Devuelve la intención de un mensaje del usuario.

    Reglas que debe cumplir tu implementación:

    1. La comparación es **insensible a mayúsculas, acentos y signos**.
       `¿OLVIDÉ MI CONTRASEÑA?`, `olvide-mi-contrasena` y
       `Olvidé mi contraseña...` son todos "cuenta".
    2. Si el mensaje matchea patrones de más de una intención, gana el patrón
       **más largo** (el más específico). Ejemplo:
       `no puedo iniciar sesion, me da error` es "cuenta", no
       "soporte_tecnico", porque `iniciar sesion` es más largo que `error`.
    3. Los mensajes llegan a veces con la conversación previa citada: las
       líneas que empiezan con `>` son texto citado y **se ignoran por
       completo** para clasificar.
    4. Si el mensaje normalizado tiene menos de `MIN_LENGTH` caracteres,
       devuelve `UNKNOWN` sin intentar clasificar.
    5. Si no matchea ningún patrón, devuelve `UNKNOWN`.
    6. Un mensaje vacío, en blanco o `None` devuelve `UNKNOWN` (no revienta).

    Args:
        message: el texto del usuario, tal como llega del chat.

    Returns:
        Una de las claves de `INTENTS`, o `UNKNOWN`.
    """
    # None (o cualquier cosa que no sea texto) no revienta: es UNKNOWN.
    if not isinstance(message, str):
        return UNKNOWN

    # El orden importa: primero se quitan las citas sobre el texto crudo,
    # porque _normalize borra los saltos de linea y el ">"; recien despues se
    # normaliza lo que quedo. Al reves, "> no funciona" se convertiria en
    # "no funciona" y clasificaria como soporte_tecnico.
    normalized = _normalize(_strip_quoted_lines(message))

    # MIN_LENGTH se mide sobre el mensaje YA normalizado. Esto tambien cubre
    # el mensaje vacio y el que era solo espacios o solo texto citado.
    if len(normalized) < MIN_LENGTH:
        return UNKNOWN

    # Los patrones de INTENTS ya vienen normalizados, asi que basta comparar
    # contra el mensaje normalizado rodeado de espacios: eso equivale a un
    # match por PALABRA COMPLETA (evita que "violento" dispare "lento") y
    # sirve igual para patrones de varias palabras como "iniciar sesion".
    haystack = f" {normalized} "

    best_intent = UNKNOWN
    best_length = 0
    # Gana el patron mas largo (el mas especifico). El desempate es
    # determinista: al exigir ">" estricto, ante dos patrones de la misma
    # longitud se queda el PRIMERO en orden de recorrido, es decir el orden de
    # declaracion de INTENTS y, dentro de cada intencion, el orden de su lista
    # de patrones. Con el catalogo actual, "cobro" (facturacion) le gana a
    # "error" (soporte_tecnico) y a "lento", porque facturacion se declara
    # antes. Nada esta cableado: agregar patrones a INTENTS no toca este bucle.
    for intent, entry in INTENTS.items():
        for pattern in entry["patterns"]:
            if len(pattern) > best_length and f" {pattern} " in haystack:
                best_intent = intent
                best_length = len(pattern)

    # Sin match, UNKNOWN: esos mensajes alimentan el reporte de cobertura.
    return best_intent


def specialist_for(intent: str) -> str | None:
    """Devuelve el agente especialista responsable de una intención."""
    entry = INTENTS.get(intent)
    return entry["specialist"] if entry else None
