# Historial archivado — Profesionales

Rondas de trabajo ya cerradas, movidas aquí desde CLAUDE.md para aligerar lo que se carga en cada sesión nueva (ver CLAUDE.md, sección "Historial archivado"). Contenido tal cual se escribió en su momento — el texto no se reescribió, solo se reubicó.

## Profesionales: sin cambios de código (batch #15.x del documento)

Decimoquinta tanda de `v0.11.2026.10`: "Listado de profesionales"
(`_PanelProfesionales`) ya cumple 1.4 de rebote — no tiene `showEvent`
propio, pero `self.crud_profesionales` (la `PantallaCRUD` anidada que
arma el catálogo) ya recibe su propio evento de visibilidad al mostrarse
y ya tiene `reiniciar()` desde el fix central de `crud_generico.py` —
confirmado leyendo el código, nada que agregar. "Profesiones y
tratamientos" (el otro tab de este formulario, también un catálogo
anidado) igual, cerrado desde las tandas #83/#84.

**"Listado: botones mitad alto, etiquetas, cuadro documentación 5
items, Vista previa"**: no implementado — ninguno de estos cuatro
puntos tiene ningún rastro en CLAUDE.md de tandas anteriores ni
ninguna base concreta en el código actual (botones "Agregar archivo"/
"Eliminar archivo" al alto default, sin ningún pedido de "mitad alto"
documentado; `lista_documentos` sin ningún criterio de "N items
visibles"; ninguna vista previa de documentos en esta pantalla, a
diferencia de Gestor de archivos). Sin el texto original del punto a
la vista, y sin saber qué formato de archivo debería previsualizar una
"Vista previa" acá, no hay una base segura para inventar el detalle —
mismo criterio que "autocierre de tanda" (Pagos) y "reducir
proporcional" (Oferta). Queda pendiente de una aclaración puntual.

## Profesionales: validaciones de categoría (R/E/A/B/X/C)

Pedido de la clienta, antes de implementar nada: un repaso explícito de
la lógica de las seis categorías de `Profesional` ("vamos a repasar la
lógica de las categorías... así controlamos que estamos en sintonía"),
con una descripción puntual de cada una y de qué validaciones debería
haber. Se investigó primero contra el código real (no contra memoria ni
contra lo documentado en otras rondas) qué de eso ya estaba cubierto y
qué no, y se le devolvió un repaso punto por punto antes de tocar nada
— varios huecos reales, no solo percepciones:

- **R**: el combo de "Reservas regulares" ya excluía A/X/C (solo R/B/E),
  pero de forma silenciosa — sin ningún alerta ni sugerencia de código,
  y SIN ninguna validación a nivel de negocio (`crear_reserva_regular`
  no chequeaba la categoría en absoluto).
- **E**: la consolidación económica en el cabeza de equipo (`id_
  profesional_liquidable`) ya funcionaba bien, pero nada impedía
  reservarle horas a un E sin `ProfesionalCabezaEquipo` cargado, o con
  un cabeza que no fuera categoría R — quedaba "huérfano" (nunca se
  liquida) sin que nadie se entere. Tampoco había ningún bloqueo al
  cambiar la categoría del R cabeza de equipo mientras todavía tuviera
  E vinculados.
- **A/X/C**: mismo patrón que R — exclusión silenciosa de los combos
  de Reservas, sin alerta ni sugerencia de código.
- **C**: hueco real — "no se puede hacer ningún otro movimiento con
  ellos" no se cumplía: el combo de profesional de Llaves (asignar),
  Cargos especiales (crear) y Pagos (Registrar pagos) incluía C sin
  ningún descarte.
- **Cambios de categoría**: el renombre de carpeta ya existía
  (`aplicar_cambio_codigo`), pero solo se disparaba si el CÓDIGO
  cambiaba — y el código nunca cambiaba solo por cambiar la categoría,
  el operador tenía que tipearlo a mano.

Sobre esos huecos, la clienta confirmó tres decisiones puntuales antes
de implementar:

- **E, "liberar sus horarios" es consecuencia de pasarlos a X**: el
  guardarraíl que bloquea cambiarle la categoría a un R con equipo solo
  chequea si tiene E vinculados (`ProfesionalCabezaEquipo` apuntando a
  él) — no hace falta ADEMÁS verificar que esos E no tengan reservas
  activas como condición aparte.
- **X, la sugerencia de código depende del tipo de horario intentado**:
  regular sugiere R, aislado sugiere A (no siempre R).
- **Código automático y de solo lectura**: cualquier cambio de
  categoría pasa a asignar, solo, el código más bajo disponible de la
  categoría nueva — el campo deja de ser editable a mano.
- **Alertas vs. validación silenciosa**: "en parte tenés razón, se
  cumple el objetivo con la validación silenciosa (no ofrecer la
  categoría donde no corresponde) — donde eso alcance, suprimí el
  alerta; donde consideres que suma, implementala." Esto definió qué
  de la lista se resolvió con un alerta activa (los dos guardarraíles
  de Profesionales, que SÍ necesitan un bloqueo real porque no hay
  ningún combo que los prevenga solos) y qué quedó cubierto de sobra
  con la exclusión silenciosa ya existente (A/X/C fuera de los combos
  de Reservas, sin sumar ningún cartel nuevo ahí).

### Código automático, de solo lectura, siempre el más bajo disponible

`sugerir_codigo` (`app.negocio.profesionales`) pasa de "sugerencia
editable antes de confirmar" a ser lo que determina el código real —
se extrae el cálculo a `_numeros_usados` y se suma
`sugerir_codigos_multiples(conn, categoria, cantidad)`: varios códigos
de la misma categoría EN UNA SOLA PASADA, simulando que cada uno ya se
ocupó antes de buscar el siguiente — necesario para el alerta de abajo
(un `sugerir_codigo` llamado una vez por cada profesional a
reclasificar devolvería el MISMO número a todos, porque ninguno está
guardado todavía).

`app.gui.pantallas.profesionales._al_abrir_dialogo`: `campo_codigo.
setReadOnly(True)` siempre. `categoria_original`/`codigo_original` (el
valor con el que se abrió el diálogo — vacío para un alta nueva, el
código real para una edición) son el ancla de `_actualizar_codigo`:
mientras la Categoría se quede en la que ya tenía, conserva el código
real tal cual estaba; en cuanto cambia a cualquier otra, sugiere el más
bajo libre de esa categoría nueva; si se vuelve a la categoría
original, restaura el código real de antes (no se pierde por haber
tanteado otra categoría en el camino). Esto simplificó de punta a punta
el seguimiento de "último sugerido" que tenía la versión anterior (ya
no hace falta: nadie puede tipear encima).

Como el código ahora SIEMPRE sigue a la categoría, `aplicar_cambio_
codigo` (ya existente, dispara el renombre de carpeta + registra
`HistorialCodigo`) pasa a disparar también de rebote en cualquier
cambio de categoría real, sin que el operador tenga que tocar el
código a mano — no hizo falta ningún cambio en esa función, el gatillo
(`IdCodigo` distinto en `valores_nuevos`) ya lo cubre solo.

### Dos guardarraíles nuevos en Profesionales (`al_guardar`, antes de guardar)

`PantallaCRUD` ya tenía un hook `al_guardar(valores, registro_o_None)`
(usado hasta ahora solo por Fechas especiales, para el aviso de
regeneración de liquidaciones) — corre ANTES de `repositorio.crear`/
`actualizar`, y devolver `None` cancela el guardado sin tocar la base.
`_al_guardar_profesional` (nuevo, `app.gui.pantallas.profesionales`)
suma los dos guardarraíles de esta ronda, los dos con un `QMessageBox.
warning` explicando por qué y devolviendo `None`:

- **E sin Cabeza de equipo válido**: si `CategoriaProfesional == "E"`,
  exige `ProfesionalCabezaEquipo` cargado Y que ese cabeza sea
  categoría R — sin esto, nunca se guarda un E "huérfano".
- **R con equipo E vinculado, cambio de categoría bloqueado**: si el
  `registro` que se está editando YA era categoría R y la categoría
  nueva es otra, busca profesionales con `ProfesionalCabezaEquipo`
  apuntando a él Y categoría E — si hay alguno, bloquea con un alerta
  que lista cada uno con el código X que le tocaría
  (`sugerir_codigos_multiples`, nunca el mismo número repetido). El
  mensaje dirige a desvincularlos (pasarlos a X, o asignarles otro
  cabeza) antes de poder cambiar este profesional.

Conectado vía `al_guardar=lambda valores, registro: _al_guardar_
profesional(valores, registro, conn)` en el `PantallaCRUD` de
`_PanelProfesionales` — cerrado sobre `conn` (variable local de
`_armar_ui`), NO sobre `self`, mismo criterio que otros cierres de este
proyecto para no armar un ciclo entre el panel y su propio `PantallaCRUD`
(a diferencia de `al_actualizar`/`al_crear`, que sí se envuelven en
referencia débil por este mismo motivo, `al_guardar` no lo hace — se
evita el ciclo desde el lado del cierre en vez de tocar el mecanismo
compartido).

### Guardarraíl de categoría en `crear_reserva_regular`/`crear_reserva_aislada` (defensa en profundidad)

Los combos de Reservas ya excluían las categorías que no corresponden,
pero eso es pura UI — nada a nivel de negocio impedía que otro camino
(una importación, un uso directo de la función, un bug de combo)
reservara horas a cualquier categoría. `_validar_categoria_reserva`
(nueva, `app.negocio.reservas`), compartida por las dos funciones:

- Si la categoría es E, exige Cabeza de equipo cargado y categoría R
  (mismo criterio exacto que `_al_guardar_profesional`) — nunca se
  acepta un E huérfano, ni siquiera por esta vía.
- Si no, exige que la categoría esté en `categorias_permitidas` (`("R",
  "B")` para regulares, `("A", "B", "R")` para la aislada COMÚN — la
  extraordinaria sigue con su propia validación de siempre, A/B/R/E,
  sin pasar por acá) — si no, levanta `ValueError` con el código
  sugerido de la categoría que correspondería (`sugerir_codigo`).

`crear_reserva_regular` la llama primero que nada (antes de la
validación de período cerrado); `crear_reserva_aislada` la llama solo
en la rama `else` de `es_extraordinaria` (la extraordinaria nunca pasa
por acá, tiene su propia lista cerrada A/B/R/E).

### Categoría C excluida de los combos de acción (Llaves, Cargos especiales, Pagos)

"No se puede hacer ningún otro movimiento con ellos" — se agrega una
constante nueva por pantalla (duplicada, mismo criterio que el resto
del proyecto: pantallas sin relación entre sí) que excluye C de
`_CATEGORIAS_TODAS`, usada SOLO en los combos que CREAN un movimiento
nuevo, no en los que solo filtran/visualizan uno ya existente:

- `pagos.py`: `_CATEGORIAS_CON_PAGOS` en "Registrar pagos" (`_CATEGORIAS_
  TODAS` queda sin otro uso en este archivo, se borra). "Estado de
  cuenta" sigue sin filtrar — mismo criterio ya documentado ahí, una
  vista, no una acción.
- `novedades.py`: `_CATEGORIAS_CON_CARGOS` en el combo de "Registro de
  cargos especiales" (crear uno nuevo) — Licencias/Ausencias, que
  comparten `_CATEGORIAS_TODAS` en este mismo archivo, no fueron parte
  de este pedido y se quedan igual.
- `llaves.py`: `_CATEGORIAS_CON_LLAVES` en `_DialogoAsignar` (asignar
  una llave nueva) — `combo_filtro_stock` ("Stock de llaves por
  profesional", puramente de visualización sobre tenencias YA
  existentes) se queda con `_CATEGORIAS_TODAS`, sin este descarte.

Tests nuevos: `tests/test_profesionales_negocio.py` (`sugerir_codigos_
multiples` — sin nadie cargado, no repite números, respeta huecos ya
usados, cantidad 0). `tests/test_profesionales.py` (código de solo
lectura; editar sin cambiar categoría conserva el código real; cambiar
categoría reasigna y volver a la original restaura; el viejo test de
"no pisa una edición manual" se reemplaza, ya no aplica; el de renombre
de carpeta se actualiza al código auto-asignado en vez del tipeado a
mano; los seis de `_al_guardar_profesional` — E sin cabeza, E con
cabeza que no es R, E válido, sin bloqueo fuera de estos dos casos,
bloqueo real con equipo vinculado, permite guardar el mismo R sin
cambiar categoría, sugiere códigos X distintos para cada E del
equipo). `tests/test_reservas.py` (seis en regulares — rechaza A/X/C
con código sugerido, rechaza E sin cabeza o con cabeza inválida, acepta
E válido — y cinco en aisladas — rechaza X/C, rechaza E sin cabeza,
acepta E válido, confirma que la extraordinaria no pasa por esta
validación). Suite completa corrida en 9 lotes en paralelo después de
este cambio (2576 tests, incluyendo cada pantalla que toca un combo de
profesional de cualquier categoría): sin ninguna falla.

## Ingreso de profesionales: categoría "C" sin Apellido obligatorio, Fecha de contacto, asteriscos, Cabeza de equipo

Pedido explícito de la clienta al intentar ingresar un profesional
categoría "C - Contacto / prospecto" para una consulta: el formulario le
exigía Apellido, pero en esa categoría "alcanza con el nombre, la
profesión, y la fecha de contacto". Cuatro pedidos sobre el mismo
formulario (diálogo Nuevo/Editar de Profesionales):

1. **Apellido deja de ser obligatorio para la categoría "C"** — a cambio,
   para esa categoría pasan a ser obligatorios Nombre (`NombrePila`),
   Profesión (`IdProfesion`) y Fecha de contacto (`FechaContacto`). Para
   cualquier otra categoría, Apellido sigue siendo obligatorio como
   siempre.
2. **Fecha de contacto en formato "dd-mm-aaaa"** — pasó de texto libre
   validado contra AAAA-MM-DD a `tipo="fecha"` (mismo `QDateEdit` que
   Fecha de nacimiento, sin día de semana). Transparente para la base: el
   AAAA-MM-DD sigue siendo lo que se guarda.
3. **Asterisco en las etiquetas de los campos obligatorios** — pedido
   general ("en todo el sistema" por extensión del criterio de alcance
   general de CLAUDE.md), implementado en el mecanismo COMPARTIDO
   (`crud_generico.py`), no en Profesionales puntualmente: cualquier
   catálogo con un `Campo(requerido=True)` ya muestra el asterisco sin
   tocar nada más.
4. **"Cabeza de equipo" deshabilitado salvo categoría "E"** — antes
   quedaba siempre con algún profesional real preseleccionado (sin
   opción en blanco en su combo), dando la impresión de "venir puesto
   por defecto" al dar de alta cualquier categoría, inclusive C. Ahora:
   deshabilitado para toda categoría que no sea "E", habilitado (y
   editable) solo para "E", y se resetea a "(Sin cabeza de equipo)" al
   salir de "E" (sin pisar el valor real al simplemente abrir el diálogo
   de edición de un E ya existente).

### Mecanismo nuevo en `crud_generico.py` (alcance general, no puntual de Profesionales)

`Campo.requerido_si` (opcional, pisa a `requerido` cuando está presente):
una función que recibe `obtener_valor(nombre_campo)` — el valor ACTUAL de
cualquier otro campo del mismo diálogo, mismo criterio de extracción que
`valores()` — y devuelve si este campo es obligatorio AHORA. Se evalúa
tanto en la validación (`_validar_y_aceptar`) como en el asterisco de la
etiqueta (`_DialogoRegistro.actualizar_etiquetas_requeridas()`, método
público a conectar a mano contra lo que dispare el cambio — en
Profesionales, el combo de Categoría). Necesario porque antes no existía
ninguna forma declarativa de que la obligatoriedad de un campo dependiera
de otro sin hackear la validación pantalla por pantalla.

Al sumar esto se encontró y corrigió un gap latente en
`_validar_y_aceptar`: el chequeo de "vacío" solo cubría
`tipo in ("texto", "numero", "texto_largo")`, nunca `"combo"` ni
`"fecha"` — invisible hasta ahora porque ningún combo obligatorio tenía
opción en blanco y los campos fecha obligatorios siempre arrancaban en
la fecha de hoy. Se extendió a los cuatro tipos (`"fecha"` contra el
sentinel `_FECHA_SIN_DATO`, `"combo"` no editable contra
`currentData() is None`).

### Efecto colateral necesario: combos de Profesionales sin opción en blanco

Para que "Profesión obligatoria para C" y "Cabeza de equipo obligatorio
para E" tengan algún efecto real, sus combos (`_opciones_profesion`,
`_opciones_cabeza_equipo`) pasaron a tener una opción "(Sin profesión)"/
"(Sin cabeza de equipo)" al principio — antes, sin ninguna opción en
blanco, el combo SIEMPRE quedaba con algún valor real preseleccionado
(el primero en orden alfabético/jerárquico), así que "obligatorio" nunca
podría haber bloqueado nada. Esto además corrigió, de rebote, un bug
latente análogo al de Cabeza de equipo pero en Profesión: un profesional
sin Profesión cargada (`IdProfesion IS NULL`) abría el diálogo de
edición con alguna profesión real preseleccionada sin reflejar el dato
real — y de ahí podía colar un Tratamiento sugerido fantasma (ej.
"Coach", sugerido por la profesión "Coaching" al ser la primera en
orden alfabético) que el profesional nunca eligió. Se corrigió el test
`test_cambiar_codigo_registra_historial_y_renombra_carpeta` que
encodeaba ese comportamiento viejo como esperado.

Tests nuevos en `tests/test_profesionales.py`: los cuatro casos de
obligatoriedad dinámica para C (acepta con los tres campos cargados,
bloquea si falta cualquiera de los tres), que las demás categorías
sigan exigiendo Apellido, que los asteriscos cambien en vivo al cambiar
la Categoría, formato/guardado de Fecha de contacto, y los tres casos de
Cabeza de equipo (deshabilitado por defecto, se habilita solo con E y se
resetea al salir, y que editar un E existente lo abra habilitado con el
valor real sin resetearlo).

### Segunda ronda: bug real al guardar un "C" + Fecha de contacto por defecto

Al usar lo de arriba en la práctica, la clienta reportó un error real:
"Me tira un error que no se puede guardar NULL, sin apellido". Causa:
sacar la validación del lado de la UI (arriba) no alcanzaba — la
columna `Profesional.Apellido` seguía con `NOT NULL` en el esquema de
base de datos (de cuando se creó la tabla, antes de que existiera
ninguna categoría sin apellido), así que SQLite rechazaba el guardado
igual. Arreglado en los dos lados: `schema.sql` (bases nuevas) y
`app.db.migraciones._permitir_profesional_sin_apellido` (bases ya en
uso — recrea la tabla sin el `NOT NULL`, ver el docstring de esa
función para el detalle de por qué hacen falta DOS pragmas de SQLite a
la vez, `legacy_alter_table` Y `foreign_keys`, para que las ~17 FK de
otras tablas que apuntan a `Profesional` no queden rotas).

Pedido aparte, mismo hilo: "En el campo 'Fecha de contacto' de ingreso
de profesionales por defecto la fecha del día" — a diferencia de otros
campos fecha opcionales (ej. Fecha de nacimiento, que arranca en
"(sin fecha)"), este arranca pre-cargado con hoy. Mecanismo nuevo y
general, `Campo.default_hoy` (`crud_generico.py`): sigue siendo
editable/vaciable como cualquier campo opcional, solo cambia el valor
con el que arranca un alta nueva sin tocar el campo.

### Tercera ronda: el fix de Apellido rompía el arranque en la versión empaquetada

La clienta reportó, al querer arrancar la última versión, un
`sqlite3.IntegrityError: FOREIGN KEY constraint failed` en
`_permitir_profesional_sin_apellido` — la migración de la segunda ronda
(arriba) fallaba en su base REAL, aunque los tests de la primera pasada
la habían dado por buena.

Causa encontrada al reproducir con datos reales (no una base vacía de
test): `PRAGMA foreign_keys` es un no-op si se cambia en medio de una
transacción — y a la altura de `aplicar_migraciones` en la que corre
esta función, casi siempre HAY una transacción implícita abierta por
algún `UPDATE`/`INSERT` de una función anterior sin su propio
`commit()` (ej. `_clasificar_subtipo_deposito_llave`). El `foreign_keys
= OFF` quedaba entonces ignorado en silencio, la reescritura de FK de
las ~17 tablas que apuntan a `Profesional` pasaba igual durante el
`RENAME`, y el `DROP TABLE Profesional_viejo` final fallaba de verdad
en cuanto había algún dato real que violara esa referencia rota — en
una base de prueba vacía (sin filas, sin violación posible) nunca se
notaba. Arreglado con un `conn.commit()` explícito al principio de la
función, antes de tocar los pragmas, para garantizar que no hay ninguna
transacción pendiente de por medio.

Test de regresión nuevo en `tests/test_migraciones.py`
(`test_aplicar_migraciones_no_rompe_con_datos_reales_y_transaccion_
abierta`) que reproduce el escenario real (base sembrada +
Profesionales entrelazados con HistorialCodigo/CargoEspecial/
autorreferenciado) — confirmado a mano que ESTE test sí fallaba sin el
`commit()` (y los tests viejos de la segunda ronda, con esquemas
mínimos sin datos reales, no lo habían detectado).


## Documentación del profesional: nombrado de archivos y orden de columnas

Se evaluó centralizar la documentación de Profesionales en el Gestor de
archivos (agregando una segunda solapa "Archivos de los profesionales")
pero la clienta pidió dejarla como estaba, solo mejorando el nombrado:
"Agregar archivo" ahora abre `_DialogoCategoriaDocumento` (lista cerrada
`app.negocio.documentacion_profesional.
CATEGORIAS_DOCUMENTACION_PROFESIONAL` — DNI completo/frente/dorso,
Título, Curso, Capacitación, Seguro mala praxis, Matrícula nacional/
provincial, más las dos categorías libres "Otras imágenes"/"Otros
documentos", compartidas por nombre con las de Gestor de archivos) y el
archivo se guarda con el nombre de esa categoría (o "{categoría} -
{detalle}" para las dos libres) en vez del nombre original — sigue
siendo pura gestión de archivos en carpeta, sin fila propia en la base,
sin concepto de "principal" ni de orden: es deliberadamente más simple
que Gestor de archivos.

En Profesionales el orden de columnas arranca con Código/Tratamiento/
Nombre/Apellido (el mismo orden que el formato canónico "{código} -
{tratamiento} {nombre} {apellido}" de los selectores de profesional del
resto del sistema) — pedido puntual de esa pantalla; la etiqueta del
campo Buscar es "Buscar profesional" (`etiqueta_buscar`, ver CLAUDE.md
"Catálogos (PantallaCRUD genérica)" para el mecanismo general).

## Profesionales: fila "Saldo total" combinado en Editar/Nuevo

Mismo criterio ya aplicado en Pagos (ver "Saldo previo"/"Nuevo saldo"
en `docs/historial/pagos.md`): en el diálogo de alta/edición de un
profesional, `SaldoCuentaAnterior` y `SaldoCuentaActual` siguen siendo
dos campos EDITABLES por separado (no se tocó su mecánica: siguen
siendo dos columnas reales de la base, cada una con su propio ciclo de
pago/traspaso de mes — ver `avance_mes._traspasar_saldos`), pero se
les agrega abajo una tercera fila de solo lectura, "Saldo total"
(`_al_abrir_dialogo`, `app/gui/pantallas/profesionales.py`), que
muestra la suma de los dos en vivo (se actualiza con cada
`textChanged`/`valueChanged` de los dos campos editables) — para que
se pueda ver de un vistazo "lo que me debe en total" sin tener que
sumar a mano. Test nuevo en `tests/test_profesionales.py`:
`test_dialogo_muestra_saldo_total_combinado_y_se_actualiza_en_vivo`.

## PDF de liquidación: checkbox "Ocultar hora de liberación" por profesional

Consulta de la clienta: "cómo puedo manejar a un profesional que
quiero que le aparezca en su PDF una información diferenciada..? Solo
a él, no al resto... Necesito que en el cuadro de los bloques
reservados en la columna 'Hora liberación' aparezca '-' en lugar de
'21hs', solo ese cambio." Propuesta aceptada: "De acuerdo con el
enfoque en el check de liberación dentro de la ficha del profesional,
por defecto que se vea la hora real, si pongo el check activo esa
diferencia a aplicar en el PDF."

`Profesional` suma la columna `OcultarHoraLiberacionPdf` (booleana,
default 0 — tanto en `schema.sql` como en `_COLUMNAS_NUEVAS`,
`app/db/migraciones.py`, mismo mecanismo genérico de `ALTER TABLE ...
ADD COLUMN` que cualquier columna nueva simple). `_campos_profesional`
(`app/gui/pantallas/profesionales.py`) suma
`Campo("OcultarHoraLiberacionPdf", "Ocultar hora de liberación en el
PDF", tipo="booleano")` — el checkbox sale gratis del motor genérico de
`PantallaCRUD`/`Campo`, sin tocar `crud_generico.py`.

`_tabla_bloques_horarios` (`app/pdf/liquidacion_pdf.py`, ver `docs/
historial/liquidaciones.md` para la otra mitad de esta misma ronda de
trabajo) suma el parámetro `ocultar_hora_liberacion: bool = False`: el
PDF es siempre de UN solo profesional (el titular de la liquidación),
así que un único flag alcanza para toda la tabla — sin él, cada bloque
muestra "-" en vez de la hora real solo en la columna "Hora
liberación" (el resto de la fila, Hora inicio incluida, no cambia).
`generar_pdf_liquidacion` lo pasa desde
`profesional["OcultarHoraLiberacionPdf"]`, ya resuelto una sola vez al
cargar el profesional.

Tests: `tests/test_profesionales.py` (+3: el checkbox arranca
destildado en un alta nueva, se guarda tildado, precarga tildado al
editar un registro que ya lo tenía); `tests/test_pdf_liquidacion.py`
(+4: `_tabla_bloques_horarios` por defecto/con el flag, integración
end-to-end vía `generar_pdf_liquidacion` con/sin el profesional
tildado). Suite conjunta de `test_pdf_liquidacion.py`/`test_
profesionales.py`/`test_gui_profesionales_formulario.py`/`test_
migraciones.py`/`test_documentacion_profesional.py`: 175 passed, 1
failed — el fallo es el ya documentado de calibración de fuentes del
sandbox en Profesionales (ver CLAUDE.md, "Fallos conocidos del
sandbox/contenedor"), ajeno a esta ronda. pyflakes limpio en `app/pdf/
liquidacion_pdf.py`, `app/db/migraciones.py`, `app/gui/pantallas/
profesionales.py` y los dos archivos de test tocados.

## Profesionales: calendario de Fecha de nacimiento arranca en el año 2000

Pedido explícito de la clienta: "que el año arranque en el 2000 para a
partir de ahí seleccionar la fecha de nacimiento del profesional" — sin
tocar nada más del campo (sigue mostrando "(sin fecha)" hasta elegir un
día, sigue vacío/opcional). `Campo` (`app/gui/crud_generico.py`) suma
`anio_calendario_inicial: int | None`: para un campo `tipo="fecha"` sin
valor cargado (ni `requerido` ni `default_hoy`), `_crear_entrada` llama
`entrada.calendarWidget().setCurrentPage(anio, 1)` justo después de
dejar la fecha en el sentinel "(sin fecha)" — reposiciona la página
visible del popup del calendario SIN tocar el valor real (confirmado
con un script puntual: `date()`/`text()` siguen en "(sin fecha)" después
del `setCurrentPage`). Antes, el popup arrancaba en 1900 (`_FECHA_SIN_
DATO` de `crud_generico.py`), bastante más lejos de una fecha de
nacimiento típica que el 2000 pedido. `_campos_profesional`
(`app/gui/pantallas/profesionales.py`) suma `anio_calendario_
inicial=2000` al `Campo("FechaNacimiento", ...)` ya existente. Tests
nuevos en `tests/test_profesionales.py`: `test_fecha_nacimiento_
calendario_arranca_en_el_anio_2000_en_un_alta_nueva`, `test_fecha_
nacimiento_ya_cargada_no_salta_al_anio_2000`.

## Profesionales/PDF: checkbox "Ocultar condiciones de Vacaciones/Licencias en el PDF"

Pedido explícito de la clienta, mismo patrón que el checkbox "Ocultar
hora de liberación" de una ronda anterior:

> "Quisiera agregar un check mas en editar registro de los
> profesionales, como el que me hiciste antes en ese cuadro que dice
> 'Ocultar hora de liberación en el PDF', por defecto destildado. Esto
> es para que me saque de las condiciones que se imprimen en el PDF de
> las liquidaciones lo que aclara en los puntos referidos a
> 'Vacaciones' (3), Licencia por maternidad (11), Licencia por
> matrimonio (12). El resto igual, renumerado desde 1 en adelante sin
> saltear ningún número, lo único que omite son los puntos que te
> enumeré recién."

`Profesional` suma la columna `OcultarCondicionesVacacionesLicenciasPdf`
(booleana, default 0 — mismo mecanismo de `ALTER TABLE ... ADD COLUMN`
que `OcultarHoraLiberacionPdf`, en `schema.sql` y `_COLUMNAS_NUEVAS`).
`_campos_profesional` (`app/gui/pantallas/profesionales.py`) suma el
`Campo` booleano correspondiente, debajo del de "Hora de liberación".

`condiciones_normas` (`app/pdf/valores_pdf.py`) suma el parámetro
`excluir_vacaciones_licencias: bool = False`: sin marcar, comportamiento
de siempre (cada punto numerado con su `Numero` real de la base, que
puede tener huecos si algún punto está inactivo). Marcado, filtra los
puntos con `Numero` en `{3, 11, 12}` (`_NUMEROS_CONDICIONES_
VACACIONES_LICENCIAS`, los números reales de "Vacaciones"/"Licencia
por maternidad"/"Licencia por matrimonio") y renumera el resto de
manera SECUENCIAL desde 1 — a diferencia del caso sin marcar, que usa
el `Numero` real tal cual, el caso con exclusión nunca puede mostrar un
hueco porque ya no tiene sentido mostrar el `Numero` original (quedó
elegido a propósito para que cierre justo sin un profesional). `generar_
pdf_liquidacion` (`app/pdf/liquidacion_pdf.py`) le pasa el flag ya
resuelto desde `profesional["OcultarCondicionesVacacionesLicenciasPdf"]`.

Tests: `tests/test_valores_pdf.py` (+4: sin excluir sigue usando el
`Numero` real con huecos, excluyendo omite los tres puntos, renumera
1..18 sin saltear con los 21 sembrados por defecto, el texto de los
puntos que quedan no cambia). `tests/test_pdf_liquidacion.py` (+2:
integración end-to-end con/sin el profesional tildado).
`tests/test_profesionales.py` (+3: mismo trío de tests que "Hora de
liberación" — arranca destildado, se guarda tildado, precarga tildado
al editar). Suite conjunta de `test_valores_pdf.py`/`test_pdf_
liquidacion.py`/`test_profesionales.py`/`test_migraciones.py`: 186
passed, 1 failed — el fallo es el ya documentado de calibración de
fuentes del sandbox en Profesionales (ver "Fallos conocidos del
sandbox/contenedor" más arriba), ajeno a esta ronda. pyflakes limpio
en `app/pdf/valores_pdf.py`, `app/pdf/liquidacion_pdf.py`, `app/db/
migraciones.py`, `app/gui/pantallas/profesionales.py` y los tres
archivos de test tocados.

## Documentación de los profesionales: preguntar si borrar el archivo original al subirlo al legajo

Pedido explícito de la clienta:

> "Cuando se sube un archivo de un profesional al legajo a traves del
> sistema, que este pregunte si quiere borrar el archivo desde donde se
> está levantando hacia la nueva ruta, por defecto que esté seteado en
> 'Si'."

Investigado antes de tocar código: `agregar_documento` (`app/negocio/
documentacion_profesional.py`) ya hacía `shutil.copy2(origen, destino)` —
una COPIA, nunca un move — así que el archivo original elegido en el
`QFileDialog` siempre quedaba sin tocar en su carpeta de origen después
de subirlo al legajo (`Profesionales/{código}/Documentación`). No había
ningún mecanismo previo de "preguntar si borrar" en ningún otro flujo de
subida de archivos del sistema (Gestor de archivos/`imagenes.py`
tampoco lo tiene) — es una pieza nueva, acotada a esta pantalla puntual
como pide el encabezado del pedido.

**Negocio:** `agregar_documento` suma el parámetro `borrar_origen: bool
= False` — con `True`, intenta `origen.unlink()` DESPUÉS de que la
copia ya se completó, envuelto en `try/except OSError: pass`. La acción
principal (subir el archivo al legajo) ya es un éxito en ese punto; si
el borrado del original falla (en uso, permisos, lo que sea) no tiene
sentido deshacer la copia ni interrumpir con un error por un paso
secundario de limpieza que es best-effort — queda documentado así en el
docstring de la función.

**GUI** (`app/gui/pantallas/profesionales.py`, `_PanelProfesionales.
_agregar_documento`): después de confirmar el diálogo de Categoría (y
antes de llamar a `agregar_documento`), un `QMessageBox.question` nuevo
pregunta "¿Querés borrar «{nombre del archivo}» de su ubicación de
origen una vez copiado al legajo?" con botones Sí/No y
`defaultButton=QMessageBox.StandardButton.Yes` — pedido explícito del
default en "Sí". La respuesta se pasa directo como `borrar_origen` a
`agregar_documento`; si el usuario elige "No", el archivo original
queda intacto, igual que el comportamiento de siempre antes de esta
ronda.

Tests nuevos: `tests/test_documentacion_profesional.py`
(`test_agregar_documento_con_borrar_origen_elimina_el_archivo_
original`, `test_agregar_documento_sin_borrar_origen_deja_el_archivo_
original`, `test_agregar_documento_con_borrar_origen_no_falla_si_no_se_
puede_borrar` — monkeypatchea `Path.unlink` para forzar un `OSError` y
confirma que ni la copia ni el archivo original quedan afectados por el
fallo); `tests/test_profesionales.py`
(`test_agregar_documento_pregunta_por_defecto_si_borrar_el_original_y_
lo_borra` — captura los argumentos reales de la llamada a
`QMessageBox.question` y confirma que el último es `QMessageBox.
StandardButton.Yes`, el `defaultButton`; `test_agregar_documento_
respondiendo_no_deja_el_archivo_original`). Los tests preexistentes de
`_agregar_documento` (`test_agregar_documento_lo_copia_y_lo_lista` y
los demás, que usan la fixture `_sin_dialogos_modales` ya existente —
responde "Sí" a cualquier `QMessageBox.question`) siguen pasando sin
tocarlos: ninguno verificaba el archivo de origen después de subir, así
que el borrado automático que ahora dispara esa respuesta "Sí" no les
rompe ninguna aserción.

pyflakes limpio en `app/negocio/documentacion_profesional.py`,
`app/gui/pantallas/profesionales.py` y los dos archivos de test
tocados. Suite conjunta de `test_documentacion_profesional.py`/`test_
profesionales.py`/`test_imagenes.py`/`test_archivos_generados.py`: 186
passed, 1 failed — el fallo (`test_pantalla_profesionales_botones_
quedan_a_la_mitad_del_alto_default`) es el ya documentado de
calibración de fuentes del sandbox (ver "Fallos conocidos del sandbox/
contenedor" más arriba), confirmado reproduciendo igual con `git
stash` (sin ningún cambio de esta ronda), ajeno a esta ronda.


## Profesionales: selector de "Plazo de pago extendido" arranca en el día 7 del período operativo

Pedido explícito de la clienta:

> "Que el selector de fecha del plazo extendido arranque a los 7 días
> del mes y año donde estoy parado, es decir, si estoy en diciembre,
> que arranque el 7/12."

Seguimiento directo de la ronda anterior ("Profesionales:
PlazoPagoExtendido pasa a QDateEdit"), que dejó el campo arrancando en
el sentinel "(sin fecha)" (`_FECHA_SIN_DATO`) para cualquier
profesional sin un plazo ya cargado. `_al_abrir_dialogo`
(`app/gui/pantallas/profesionales.py`) suma, al final (después del
bloque de `campo_saldo_actual`): si `dialogo._entradas
["PlazoPagoExtendido"].date() == _FECHA_SIN_DATO` (campo vacío, sea
alta nueva o edición de un profesional que nunca tuvo este plazo
cargado), lo setea a `QDate(año, mes, 7)` con año/mes de `periodo_
actual(conn)` (el período OPERATIVO vigente, no la fecha real del
sistema) — un profesional que YA tiene una fecha real guardada la
conserva tal cual, sin pisarla (el chequeo es sobre el sentinel, no
incondicional).

Test existente `test_plazo_pago_extendido_es_un_selector_de_fecha_sin_
valor_por_defecto` renombrado a `..._es_un_selector_de_fecha` (ya no
aplica el "sin valor por defecto" — el sentinel como tal sigue
existiendo para un profesional editado que de verdad no tiene plazo,
pero `_al_abrir_dialogo` ya no lo deja ahí en el alta). Test nuevo:
`test_plazo_pago_extendido_arranca_en_el_dia_7_del_periodo_operativo`.
pyflakes limpio. Suite de `test_profesionales.py`: 87 passed, 1 failed
— el ya documentado de calibración de fuentes del sandbox, ajeno a
esta ronda.


## Caso Matesanz: bug real — el default del día 7 en "Plazo de pago extendido" se guardaba solo, silenciando recargo y reversión de descuento

Bug real reportado por la clienta:

> "Caso Matesanz
> * Ajusté el saldo anterior al real, por ende le quedó un saldo
>   pendiente mayor al de la tolerancia.
> * Me regenera la liquidación pero sin los ajustes y la reversión de
>   los descuentos"

Investigado sin base real adjunta esta vez (ninguna de las copias ya
usadas en rondas anteriores, en el scratchpad, tenía un registro para
"Matesanz") — se reconstruyó la causa completa a partir del código.
Primero se confirmó que ni el editor de Profesionales (`_al_actualizar_
profesional`) ni "Reinicio de prueba" (`ajustar_saldo_anterior`, el
mecanismo real detrás de "ajustar el saldo anterior al real") disparan
por sí solos ninguna regeneración de liquidación al tocar `SaldoCuenta
Anterior` — así que la regeneración que vio la clienta tuvo que venir
de otro campo que SÍ dispara `regenerar_si_corresponde`: los tres de
`campos_plazo` (`PlazoPagoExtendido`/`MotivoPlazoExtra`/`DiaPlazoExtendido
Automatico`).

**Causa raíz:** el pedido de la ronda anterior (#178, "que el selector
de fecha del plazo extendido arranque a los 7 días del mes y año donde
estoy parado") se había implementado con `entrada_plazo.setDate(QDate
(año, mes, 7))` en `_al_abrir_dialogo` — eso no solo MOSTRABA esa fecha
en el campo, la dejaba como su valor REAL. Abrir la ficha de Matesanz
para corregir el saldo (o cualquier otra cosa, sin tocar "Plazo de
pago extendido" porque no había motivo para mirarlo) y guardar sin
fijarse en ese campo le otorgaba, de rebote, un plazo extendido para
el día 7 del período operativo que nadie pidió — `PlazoPagoExtendido`
pasaba de vacío a esa fecha, lo que disparaba `regenerar_si_corresponde`
("me regenera la liquidación", exactamente lo reportado) con ese plazo
ya vigente. Dentro de esa regeneración, `calcular_liquidacion`/`plazo_
extendido_vigente` ve el plazo vigente (hoy operativo <= el día 7) y
fuerza `saldo_sigue_atrasado = False` sin importar cuánto saldo haya
—suprimiendo en silencio TANTO el recargo (`ajuste_saldo_atrasado`)
COMO la reversión del descuento por horas semanales (`reversion_
descuento`), los dos dependen del mismo flag — exactamente los dos
síntomas reportados juntos.

**Fix:** mismo patrón ya resuelto para este síntoma exacto en Licencias/
Reservas regulares (`_FiltroCalendarioArrancaHoy`, `reservas.py`, "el
selector de fecha hasta... me lleva al año 2000"): re-paginar SOLO el
popup del calendario al mostrarse, sin tocar el valor real del campo
mientras siga en el sentinel `_FECHA_SIN_DATO`. `_FiltroCalendario
PlazoArrancaEnPeriodo` (nueva, `app/gui/pantallas/profesionales.py`) —
mismo mecanismo (`QObject`/`eventFilter` sobre `Show`), parametrizado al
día 7 del período OPERATIVO en vez de "hoy real" (pedido original de
#178, no es lo mismo que la fecha real del sistema si hay un avance de
mes adelantado de por medio). `_al_abrir_dialogo` instala este filtro en
vez de llamar a `.setDate(...)` — el campo se queda en "(sin fecha)"
hasta que el operador elija una fecha a mano (o la tipee), y solo ahí
`dialogo.valores()["PlazoPagoExtendido"]` deja de ser `None`.

Tests en `tests/test_profesionales.py`: `test_plazo_pago_extendido_
arranca_en_el_dia_7_del_periodo_operativo` (de #178) reescrito para
confirmar la página del POPUP (mismo patrón que el test de Licencias en
`test_gui_novedades.py`) en vez de `dialogo.valores()`; test nuevo
`test_plazo_pago_extendido_no_se_guarda_solo_con_el_default_del_dia_7`
(sin tocar el campo, `valores()["PlazoPagoExtendido"]` sigue vacío);
test nuevo de punta a punta `test_editar_profesional_sin_tocar_plazo_
no_suprime_recargo_en_la_liquidacion` (el caso real de Matesanz: R con
`SaldoCuentaAnterior` por encima de la tolerancia, se edita sin tocar el
plazo, confirma que `calcular_liquidacion` sigue con `pierde_descuento_
horas=True` y el recargo calculado — ninguno de los dos se suprime).

pyflakes limpio en `app/gui/pantallas/profesionales.py` (el import de
`QDate` quedó sin uso tras sacar el `.setDate(...)`, se reemplaza por
`QEvent`/`QObject` para el filtro nuevo) y el archivo de test. Suite de
`test_profesionales.py`: 92 passed, 1 failed — el ya documentado de
calibración de fuentes del sandbox (`test_pantalla_profesionales_
botones_quedan_a_la_mitad_del_alto_default`), ajeno a esta ronda. Suite
conjunta de `test_liquidaciones.py`/`test_mensajeria_negocio.py`/`test_
gui_mensajeria.py`/`test_gui_panel_control.py`: 243 passed, sin fallos
nuevos.

**Hallazgo aparte al correr la suite completa tras este fix:** dos
tests de `test_catalogos.py` (`test_crear_fecha_especial_del_mes_en_
curso_avisa_y_regenera`/`test_eliminar_fecha_especial_del_mes_en_curso_
regenera_sin_preguntar_de_nuevo`) fallaban — confirmado con un
worktree en el commit anterior a este fix que YA fallaban ahí
también, así que no tienen relación con el caso Matesanz. Causa:
quedaron sin actualizar en la ronda de "Liquidaciones: no generar/
persistir liquidaciones que dan $0" (`omitir_si_cero`) — el profesional
de prueba (`_crear_profesional_r`) no tiene ninguna reserva ni saldo,
así que el feriado de prueba no le cambia nada económico y la
regeneración resulta un no-op idéntico a la emisión anterior, que el
guardarraíl correctamente no persiste (la garantía real que prueban,
"se regenera sin pedir una segunda confirmación", seguía cumpliéndose
igual — solo la cantidad de emisiones esperada quedó desactualizada).
Mismo ajuste que ya se había aplicado a los otros tres tests
afectados por esa ronda (`test_aumentos.py`/`test_gui_porcentajes_
fecha_especial.py`/`test_gui_pagos.py`, ver esa sección más arriba):
se le da al profesional un `SaldoCuentaAnterior` real (no $0) para que
la liquidación nunca caiga en el guardarraíl. Suite de `test_
catalogos.py`: 60 passed.


## Profesionales: bug real — editar "Saldo cuenta anterior" sin tocar el combinado corrompía el bucket del período en curso

Bug real reportado por la clienta, casos testigo R81 Matesanz y R2
Portillo:

> "Caso Matesanz R81: Ajuste su saldo anterior para generar una nueva
> liquidación, el archivo generado es por un total de $304974
> (correcto), pero en el centro de mensajería y en la cuenta del
> profesional veo que el saldo actual es de $347198.
>
> Caso Portillo R2: Saldo de cuenta actual quedó como -$10953 en el
> centro de mensajería y en la saldo actual del profesional como el
> caso anterior. Liquidación generada por $90846 (correcta)."

Investigado contra la base real adjunta: confirmado en los dos casos
que el PDF/la liquidación están bien (`total = SaldoCuentaAnterior +
MontoGenerado` de la última emisión coincide exacto con lo que dice la
clienta: Matesanz -752+305726=304974, Portillo -2211+93057=90846), pero
el campo crudo `SaldoCuentaActual` de cada uno (347950 y -8742) ya NO
coincide con lo que haría falta para que el combinado mostrado
(`saldo_actual_mostrado`, Centro de mensajería y la ficha) diera ese
mismo total — está inflado/corrido por exactamente la diferencia entre
el `SaldoCuentaAnterior` viejo y el nuevo que la clienta tipeó.

**Causa raíz:** `_al_abrir_dialogo` (`app/gui/pantallas/profesionales.
py`) calcula el texto de "Saldo cuenta actual" (el combinado editable,
de la ronda "campo 'Saldo cuenta actual' edita el combinado") UNA SOLA
VEZ al abrir el diálogo, con `saldo_actual_mostrado(conn, registro)` —
nunca se vuelve a tocar. Si el operador corrige el campo SEPARADO
"Saldo cuenta anterior" (el crudo, "lo que quedó del mes anterior")
pero no toca también "Saldo cuenta actual" (porque no hay ningún
motivo visible para hacerlo — ese campo ya muestra "el número
correcto" a simple vista), `_al_guardar_profesional` resuelve el
bucket crudo nuevo como `combinado_mostrado - nuevo_anterior`. Con el
combinado desactualizado (todavía calculado contra el anterior VIEJO),
esa resta termina sumándole al bucket del período en curso la MISMA
diferencia que se le restó al anterior — el combinado que queda
guardado no cambia un centavo (sigue siendo el viejo), pero el campo
crudo se corrompe en silencio por esa diferencia completa. Caso real
de Matesanz: antes de su corrección, `SaldoCuentaAnterior` tenía un
remanente de $41472 (el arrastre de un overcharge histórico de
$42224 ya documentado en una ronda anterior, "R81 Matesanz: ...
corrección manual pendiente") — al corregirlo a -$752 (la baja de esos
mismos $42224) sin retocar "Saldo cuenta actual", esos $42224 quedaron
sumados de más al bucket del período en curso.

**Fix:** mientras el operador edite "Saldo cuenta anterior" en el
mismo diálogo, "Saldo cuenta actual" (el combinado) lo sigue EN VIVO
por la misma diferencia (`editingFinished`, no cada tecla — para no
interrumpir mientras todavía está escribiendo un número negativo o
incompleto) — así el bucket del período en curso queda preservado
salvo que el operador TAMBIÉN pise el combinado a mano después (ese
valor nuevo gana, igual que siempre, mismo criterio que ya regía para
la alerta de ajuste manual de #127).

Tests nuevos en `tests/test_profesionales.py`: `test_al_editar_saldo_
anterior_el_combinado_lo_sigue_en_vivo` (confirma que el campo
combinado se actualiza solo al perder el foco de "Saldo cuenta
anterior"), `test_editar_saldo_anterior_sin_tocar_el_combinado_
preserva_el_bucket_del_periodo_en_curso` (de punta a punta: edita solo
el anterior, guarda, confirma que el bucket crudo del período en curso
queda exactamente igual que antes — el bug que reproducía esto a mano,
revirtiendo el fix, deja el bucket corrompido). pyflakes limpio en
`app/gui/pantallas/profesionales.py` y el archivo de test. Suite de
`test_profesionales.py`: 94 passed, 1 failed — el ya documentado de
calibración de fuentes del sandbox, ajeno a esta ronda. Suite conjunta
de `test_liquidaciones.py`/`test_pagos.py`/`test_gui_pagos.py`: 338
passed (total de las 4 suites), mismo único fallo pre-existente.

**Corrección de los datos ya corrompidos (no un cambio de código, una
acción puntual para la clienta):** con el fix ya aplicado, para que el
combinado vuelva a coincidir con la última liquidación emitida alcanza
con reabrir la ficha de cada profesional, dejar "Saldo cuenta anterior"
tal cual está (ya es el valor correcto en los dos casos) y escribir en
"Saldo cuenta actual" el total de la liquidación recién emitida en vez
del valor viejo que todavía muestra:
- R81 Matesanz: escribir **$304974** en "Saldo cuenta actual" (hoy
  muestra $347198) y guardar.
- R2 Portillo: escribir **$90846** en "Saldo cuenta actual" (hoy
  muestra -$10953) y guardar.

Con el fix aplicado, guardar así deja el bucket crudo del período en
curso en el valor correcto (305726 y 93057 respectivamente, el mismo
`MontoGenerado` de la última emisión) sin tocar nada más.


## Profesionales: bug real — "Plazo de pago extendido" era texto libre, se guardaba y se autodestruía

Cuatro pedidos de la clienta, todos sobre el seguimiento de la ronda
anterior ("Centro de mensajería: dos bugs reales... + default de
profesional filtrado en Llaves"), caso testigo R26 Amato — ver
`docs/historial/grilla_mensajeria.md` para los otros tres (mensaje de
violeta, naranja/rojo unificados, nuevo marrón para R) de ese mismo
mensaje:

> "Cargo el plazo a R26 Amato, lo seteo en 7, confirma el movimiento,
> vuelvo a ingresar, lo veo en 7, voy al centro de mensajería, no está
> en violeta, vuelvo a ingresar a la ficha del profesional y el 7 no
> está mas en el campo, está en blanco."

### 1. Bug real: "Plazo de pago extendido" era texto libre — tipear "7" se guardaba y se autodestruía

Investigado antes de tocar código: `Campo("PlazoPagoExtendido", ...)`
en `_campos_profesional` (`app/gui/pantallas/profesionales.py`) no
tenía `tipo="fecha"` — a diferencia de todos los demás campos de fecha
del sistema, era un `QLineEdit` plano. El sistema SÍ guarda una fecha
ISO real en este campo cada vez que lo escribe él mismo (Centro de
mensajería, `_aplicar_plazos_extendidos_automaticos` al avanzar de
mes) — pero nada impedía que la clienta tipeara, a mano desde la
ficha, cualquier texto. Confirmado el bug exacto: tipeó "7" (pensando
en "7 días", no una fecha) → `date.fromisoformat("7")` tira
`ValueError` en `_plazo_vigente`/`plazo_extendido_vigente` (atrapado,
tratado como "no vigente" — por eso nunca se vio violeta) → el próximo
refresco de Centro de mensajería corre `limpiar_plazos_vencidos_o_
regularizados`, que trata "no vigente" como "hay que borrar el plazo"
y lo vacía solo — de ahí la sensación de "el campo se borró sin
motivo" al volver a entrar a la ficha.

**Fix:** `Campo("PlazoPagoExtendido", "Plazo de pago extendido (hasta
qué día)", tipo="fecha", formato_fecha="dd-MM-yyyy")` — mismo
`QDateEdit` que "Fecha de contacto", sin `default_hoy` (campo
opcional, arranca en "(sin fecha)" como cualquier fecha no obligatoria
de este sistema). Ya no se puede cargar nada que no sea una fecha
real — el bug queda estructuralmente imposible, no solo parcheado.

Tests: `tests/test_profesionales.py`
(`test_plazo_pago_extendido_es_un_selector_de_fecha_sin_valor_por_
defecto`, `test_plazo_pago_extendido_guarda_la_fecha_elegida`, `test_
editar_profesional_con_plazo_pago_extendido_cargado_lo_muestra`); el
test preexistente `test_editar_plazo_pago_extendido_regenera_
liquidacion_enviada` actualizado (`.setText("2026-12-31")` →
`.setDate(QDate(2026, 12, 31))`, mismo patrón que el resto de los
campos `tipo="fecha"` de este archivo).

