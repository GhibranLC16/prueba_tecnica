# NOTAS — Prueba Técnica IA (Parte 2)

**Ghibran López Calva**

## Resumen

Completé los Ejercicios 1, 2 y 6 (pipeline y UI funcional). Por gestión de tiempo
(~2 horas), dejé pendientes el 3, 4 y 5, priorizando entregar código ejecutable.

Estado verificable con `pytest`: **32 tests pasando**, ninguno fallando.

| Ej. | Archivo | Estado | Tests |
|---|---|---|---|
| 1 | `config/intents.py` | Completo | 18 casos (los dados, sin modificar) |
| 2 | `tools/intent_report_tool.py` | Completo | 7 (1 dado + 6 míos) |
| 3 | `tools/legacy_answers_tool.py` | No implementado | — |
| 4 | `prompts/verificador_v1.md` | No implementado | — |
| 5 | `tools/loop_guard.py` | No implementado | — |
| 6 | `app.py` | Completo | 7 (2 dados + 5 míos) |

`python app.py` levanta la consola en http://localhost:8000 y responde. No agregué
dependencias: `requirements.txt` no creció.

## Tiempo

Inicio 23:30 (miércoles), Fin 01:30 (jueves), 2 horas reales.

## Decisiones

**Tres en las que estoy seguro:**

1. **Propagar el `KeyError` cuando el workspace no existe** (Ej. 2). Devolver ceros
   es la peor opción: un id mal escrito se vería idéntico a `initech`, un workspace
   real y vacío, y producto decidiría la activación sobre un número inventado.
   Devolver dict vacío es ambiguo por lo mismo y rompe el contrato de la función.
   Un workspace inexistente no es un estado de los datos, es un error de
   configuración: falla fuerte, temprano y con el id en el mensaje. Un reporte de
   cobertura solo debe devolver números en los que se pueda confiar.
2. **Aislar `decidir()` de la red** (Ej. 6). La regla de negocio —qué similitud
   basta para responder— es una función pura, sin `await` ni estado. Eso permite
   probar los bordes exactos de los umbrales sin montar el pipeline, y deja
   `consultar()` como composición legible: clasificar → recuperar → decidir.
3. **Matching por palabra completa, no por subcadena** (Ej. 1). Comparo el patrón
   rodeado de espacios contra el mensaje normalizado rodeado de espacios. Con
   subcadena, "El video se ve violento" dispararía el patrón `lento` y rutearía a
   soporte técnico. El costo es el mismo y el falso positivo léxico desaparece.

**Dos en las que estoy menos seguro:**

1. **Umbrales fijos (0.55 / 0.75) en vez de dinámicos.** Los mantuve tras mirar la
   distribución real del recuperador sobre `fixtures/`: lo que el corpus sustenta
   puntúa ≥0.71 y lo que solo se le parece ≤0.54. `0.55` cae en ese hueco y es lo
   que deja fuera la pregunta por el plan Enterprise —el caso peligroso, donde el
   recuperador devuelve cuatro fragmentos bien formados sobre planes y garantías y
   ninguno responde—. La banda de abstención (0–0.55) es más ancha que la de duda
   (0.55–0.75) a propósito: abstenerse de más cuesta una pregunta sin responder;
   responder de más cuesta una respuesta falsa con cita, que es lo que rompe la
   confianza. Lo menos seguro es el número en sí: está calibrado contra seis
   documentos. Con un corpus real habría que fijarlo midiendo la distribución sobre
   un set de preguntas etiquetadas, no a ojo, y probablemente por workspace.
2. **Dejar el pipeline sin guardia anti-loop.** El Ej. 5 quedó sin implementar, así
   que hoy nada impide que un agente llame a la misma herramienta indefinidamente.
   Es una deuda consciente, no un olvido: prioricé que el camino de abstención
   funcionara y estuviera probado. En un sistema con agentes autónomos reales esto
   sería bloqueante para producción.

## Ejercicio 1

El clasificador es léxico: normaliza (minúsculas, sin acentos ni ñ, sin signos,
espacios colapsados), descarta las líneas citadas **antes** de normalizar —si
normalizas primero, el `>` desaparece y el texto citado vuelve a clasificar— y gana
el patrón más largo, con desempate determinista por orden de declaración en
`INTENTS`. El match es por palabra completa, no por subcadena: así "violento" no
dispara `lento`. Es determinista, cuesta microsegundos, se explica en una revisión y
se audita con un diff del catálogo. Su límite es semántico: no entiende negación ni
contexto. "No me llegó ninguna factura, solo quería saludar" clasifica como
facturación. Cambiaría a un LLM si las consultas se vuelven conversacionales o
ambiguas, dejando las reglas como capa rápida previa.

## Ejercicio 3

| Defecto | Corrección | Estado |
|---|---|---|
| — | — | No implementado por tiempo |

## Ejercicio 4

El v1 pide tres cosas —que haya cita, que haya identificador de fuente y que la
respuesta no contradiga la cita— y ninguna comprueba lo único que importa: que la
cita exista en el documento. Un modelo puede inventar una cita bien formada, con su
`src-1` al lado, y el verificador la aprueba. Además, validar si una cita literal
existe en el documento debe hacerse con código determinista (`cita in texto_fuente`,
tras normalizar), no con un LLM: es una comparación de strings, tiene respuesta
binaria y un modelo puede equivocarse justo ahí. El LLM solo debe usarse para
evaluar congruencia semántica: si el fragmento, ya verificado como existente,
responde a la pregunta. Sin implementar por tiempo.

## Ejercicio 5

La guardia debe vivir en el orquestador del pipeline, no dentro de cada herramienta.
Razones: (1) centraliza el control —un contador por (sesión, agente) en un solo
sitio, en vez de replicado en cada tool con su propio criterio—; (2) una herramienta
nueva queda protegida el día uno, sin que nadie recuerde añadirle la guardia; (3) un
agente autónomo no puede evadirla eligiendo otra herramienta o rotando entre varias,
porque el límite se aplica en el punto por donde pasan todas las llamadas. Ponerla
en cada herramienta es la versión que parece más segura y es la que se salta sola:
basta con que el agente llame a la que nadie instrumentó. El prompt que hoy pide "no
repitas llamadas" seguiría existiendo, pero como sugerencia; el control es el código.
La excepción son herramientas caras o destructivas, que llevan además su propio
límite local. No implementado por tiempo.

## Ejercicio 6

El pipeline funciona y la consola distingue los tres veredictos, pero el recuperador
es léxico: compara raíces de palabras con ponderación idf. Eso significa que
"restablecer mi clave" no encuentra el documento que habla de "contraseña", y que
"garantía del plan Enterprise" puntúa por compartir "garantía" y "plan" aunque el
corpus no diga nada de Enterprise. Cambiaría la búsqueda léxica por búsqueda
semántica (vector store con embeddings) para que el sistema reconozca sinónimos y
conceptos relacionados, manteniendo un híbrido: léxico para identificadores y
nombres de plan, semántico para lenguaje natural. Los umbrales habría que
recalibrarlos: la escala de la similitud coseno no es la de ahora y 0.55 dejaría de
significar lo mismo.

## Uso de IA

Usé Claude/Gemini para resolver rápidamente la asincronía (`asyncio.gather`) y
maquetar el frontend con JS vanilla bajo presión de tiempo. Reviso y sostengo cada
línea entregada: las decisiones de diseño —propagar el `KeyError`, separar
`decidir()`, el orden quitar-citas → normalizar, el matching por palabra completa y
la calibración de los umbrales contra la distribución real del recuperador— son mías
y puedo defenderlas en la revisión.

## Qué haría con una semana más

Completar los ejercicios faltantes (3, 4 y 5), implementar pgvector para el
recuperador, y refactorizar el frontend a React/Angular. En ese orden: primero cerrar
la guardia anti-loop y el verificador determinista, que son controles de seguridad;
después el recuperador semántico con recalibración de umbrales sobre un set de
preguntas etiquetadas; y al final la UI, que hoy es fea pero cumple lo que tiene que
cumplir —que no se pueda confundir "esto está sustentado" con "esto no lo sé"—.

[PEGAR CAPTURA DE PANTALLA DEL PLAN ENTERPRISE AQUÍ]
