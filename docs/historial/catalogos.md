# Historial archivado — Catálogos genéricos (PantallaCRUD): Mensajes predefinidos, Gastos operativos, Fechas especiales, Listas editables, Condiciones y normas, Detalles complementarios, Localidad, Consultorios, Importar planilla, Bloques rígidos

Rondas de trabajo ya cerradas, movidas aquí desde CLAUDE.md para aligerar lo que se carga en cada sesión nueva (ver CLAUDE.md, sección "Historial archivado"). Contenido tal cual se escribió en su momento — el texto no se reescribió, solo se reubicó.

## Gastos operativos (Categoría abierta, Alcance excluyente)

Categoría pasa a combo abierto (mismo criterio que Responsable.Rol y la
Categoría de Mensajes predefinidos): sugiere los valores de Listas
editables (`TipoLista="CategoriaGasto"`) pero admite tipear uno nuevo
ahí mismo.

Alcance (Espacio general/Edificio/Unidad, sección 3.25) es excluyente:
un gasto está asociado a UNO solo de los tres niveles, nunca a más de
uno a la vez. `catalogos._al_abrir_dialogo_gasto` conecta el combo
Alcance para que, al cambiarlo, el campo del nivel que no corresponde
quede deshabilitado y se limpie (Edificio/Unidad usan acá su propia
versión de las opciones con un valor en blanco al principio,
`_opciones_edificio_o_ninguno_gasto`/análoga — las de `catalogos.py` no
la tienen porque en otros catálogos esos campos son obligatorios).
Pedido explícito de la clienta: no hace falta un nivel Localidad ni
Consultorio para gastos (a diferencia de Mensajes predefinidos) — dejó
la puerta abierta a sumarlo en el futuro si hiciera falta, pero no lo
ve necesario, así que no se agregó.

La limpieza de los campos que no corresponden también vive del lado de
los datos, no solo en la reactividad del diálogo:
`app.negocio.gastos_operativos.sanear_alcance(valores)` fuerza a None
IdEdificio/IdUnidad según el Alcance, y se llama desde
`_resolver_conflicto_gasto` antes de guardar. Motivo (pedido de la
clienta): esta tabla se puede cargar tanto a mano como, a futuro,
importada desde un módulo extendido — la limpieza no puede depender
únicamente de que la carga haya pasado por este diálogo en particular.
Por el mismo motivo, un gasto Manual puede pasar a Origen "Importado"
en cualquier momento con solo editarlo — `gasto_en_conflicto` excluye al
propio registro (`id_gasto_actual`), así que cambiarle el origen a uno
mismo nunca dispara el cartel de conflicto contra sí mismo.

Filtro "Período actual" (`panel_extra_superior_izquierda`, arriba de
Nuevo/Editar/Eliminar): arranca en `app.negocio.dias.periodo_actual(conn)`
(el mes en curso, respeta la fecha ficticia de QA) pero se puede
cambiar a mano — oculta filas de otros períodos, mismo criterio que
cualquier "filtro que solo afecta la visualización". Debajo de los
botones (`panel_extra_izquierda`, con su línea divisoria propia arriba,
pedido explícito de la clienta) va el título "Subtotal gastos período
{MM-AAAA}" (`_titulo_subtotal_periodo` — el período se guarda AAAA-MM
pero se muestra invertido acá, pedido de la clienta) seguido de la suma
de Monto de todos los gastos de ese período (no solo los visibles
después de "Buscar", que es un filtro aparte) — título y monto se
recalculan cada vez que cambia el período o se crea/edita/elimina un
gasto.

Edificio/Unidad de este catálogo: la opción en blanco (cuando el
Alcance no es ese nivel) dice "Sin relación a edificio específico"/"Sin
relación a unidad específica" (pedido de la clienta, más explícito que
"Sin edificio"/"Sin unidad").

Cadena de foco (Enter/Tab, ver `app.gui.widgets.foco`) propia de esta
pantalla: Buscar → Período actual → Nuevo → Editar → Eliminar → vuelve a
Buscar. Como "Período actual" no es uno de los widgets que
`PantallaCRUD` conoce, esta pantalla se construye con
`instalar_foco=False` (mismo criterio que Llaves: "apagalo cuando una
pantalla arma su propia cadena que combina estos tres botones con los
suyos") y arma la suya propia con `instalar_enter_avanza_foco` pisando
`pantalla._foco`, incluyendo el campo de período en el lugar que le
corresponde.

## Fechas especiales (Fecha con selector de calendario)

Al revisar este catálogo, el campo Fecha pasó de texto libre validado
contra AAAA-MM-DD a un selector de calendario real, con el mismo formato
"día de la semana abreviado" que Registro de ausencias (ej.
"lun 07-09-2026") — pedido de la clienta para que se vea igual en toda
la pantalla, listado incluido. Esto generalizó ese formato desde
`novedades.py` a `crud_generico.py` como `Campo(tipo="fecha")` (ver
"Selectores y fecha" más arriba): cualquier catálogo genérico puede
sumarlo de la misma forma, aunque por ahora solo lo usa esta pantalla —
el resto de los campos de fecha en texto libre de otros catálogos sigue
como estaba hasta que se revisen. La tabla sigue guardando AAAA-MM-DD
en la base (ningún PDF ni cálculo de negocio se tocó); el orden por
click en el encabezado ordena por ese valor real, no por el texto con
el día de la semana (ese orden alfabético no coincide con el
cronológico).

Suma también los tres campos libres, como el resto de los catálogos
revisados desde Consultorios en adelante.

## Listas editables (agregar valores, no tipos)

Pedido de la clienta al revisar este catálogo: "Tipo de lista" pasó de
texto libre a un combo cerrado (`catalogos._opciones_tipo_lista`, sin
`combo_editable`) con los tipos que ya existen en la tabla (`SELECT
DISTINCT TipoLista`) — esta pantalla es para sumar valores a una lista
que algún otro formulario ya lee por `opciones_lista(tipo_lista)`
(CondicionFiscal, MedioPago, CuentaReceptora, TipoFechaEspecial, etc.),
no para inventar un tipo nuevo que ningún combo del sistema vaya a leer.
Si hace falta un tipo realmente nuevo, hoy no hay forma de darlo de alta
desde la GUI (habría que cargar la primera fila por código/migración).

Orden es una posición, no un número suelto (pedido de la clienta:
"arrastrar y soltar", no que convivan huecos o dos filas con el mismo
número). `app.negocio.listas_editables.reordenar_al_guardar`, enganchado
como hook `al_guardar` de `PantallaCRUD`, corre a las demás filas del
mismo TipoLista para dejar libre el Orden elegido (clampeado a un rango
válido) cada vez que se guarda un alta o una edición — nunca hay que
tocarlas a mano. Dejar el campo Orden vacío en un alta manda el ítem al
final de su lista. Si una edición además cambia el TipoLista de una fila
existente, primero cierra el hueco que deja en la lista de la que sale
(`_renumerar`) antes de ubicarla en la nueva.

**Campos libres sumados después, como repaso aparte**: era el único de
los 14 catálogos sobre `PantallaCRUD` que todavía no sumaba los tres
(`*campos_libres(conn)`) — un hueco real, no una exclusión a propósito
(la clienta no le vio sentido práctico al pedirlo, pero prefirió
sumarlo igual para que la regla quede pareja en todos los catálogos).
Mismo mecanismo de siempre: `CampoLibre1/2/3` en `schema.sql` +
`_COLUMNAS_NUEVAS` (`migraciones.py`) para bases ya creadas. No tiene
plantilla de importación Excel (no está en `COLUMNAS_PLANTILLA`), así
que no hizo falta tocar nada de `app.importacion`.

## Condiciones y normas / Detalles complementarios (posición que se reacomoda sola)

Mismo criterio que el Orden de Listas editables (pedido de la clienta al
revisar Condiciones y normas, aplicado después también a Detalles
complementarios): el campo de posición (`CondicionNorma.Numero` — el
orden en que `app.pdf.valores_pdf` los imprime — y
`DetalleComplementarioPropuesta.Orden`, para el PDF de Propuesta) es un
lugar dentro de toda la lista, 1-based, no un número suelto. A
diferencia de Listas editables acá no hay un TipoLista que agrupe — el
reacomodo es sobre toda la tabla — así que ambos catálogos comparten un
mismo helper genérico, `app.negocio.posicion.reordenar_posicion_al_guardar`
(parametrizado por tabla/clave primaria/columna de posición), en vez de
duplicar el algoritmo: `app.negocio.condiciones_normas.reordenar_al_guardar`
y `app.negocio.detalles_complementarios.reordenar_al_guardar` son
wrappers de una línea sobre ese helper, enganchados como hook
`al_guardar` de `PantallaCRUD`. Corre a las demás filas para dejar libre
la posición elegida (clampeada entre 1 y "última posición + 1") cada vez
que se guarda un alta o una edición; dejar el campo vacío en un alta
manda el ítem al final de la lista.

## Localidad (catálogo propio, con ID estable)

Pedido de la clienta al revisar Imágenes: `Edificio.DomicilioLocalidad`
pasó de texto libre a una referencia (`Edificio.IdLocalidad`) a un
catálogo propio `Localidad` (campos Localidad, Partido, Provincia, País
+ los tres campos libres de siempre) — le da a cada localidad un ID
estable, necesario para las rutas de archivos por localidad (ver
Imágenes abajo) y para que un futuro armado de PDF por localidad pueda
buscar, por ejemplo, un logo propio de esa localidad ("LogoPDF_
{IdLocalidad}.jpg"). Partido/Provincia/País son datos de referencia
nomás — hoy el sistema no filtra ni agrupa por ellos, solo por Localidad.

El catálogo se edita desde `pantalla_localidades` (formato estándar,
igual al resto) y el Edificio lo referencia con un combo (`Campo(
"IdLocalidad", "Localidad", tipo="combo", opciones=_opciones_localidad)`)
en vez de un campo de texto — para cargar una localidad nueva hay que
darla de alta primero en su propio catálogo. La migración de bases
viejas (`app.db.migraciones._migrar_localidad_texto_a_tabla`) crea (o
reusa) una fila de Localidad por cada texto distinto que ya estaba
cargado en Edificio.DomicilioLocalidad (e Imagen.Localidad, ver abajo)
antes de sacar esas columnas de texto.

Todas las pantallas/PDFs que antes agrupaban o filtraban por el texto de
Edificio.DomicilioLocalidad (Aumentos, Lista de espera, Oferta de
consultorios, Placas, Reservas, Grilla operativa/Vista rápida, Llaves,
Mensajes, Propuesta/Disponibilidad/Liquidación) ahora lo hacen por
`Edificio.IdLocalidad`, resolviendo el texto a mostrar con un
`LEFT JOIN Localidad` aliased de vuelta a `DomicilioLocalidad` en la
consulta (así el código que ya leía esa clave de la fila no necesitó
tocarse) — solo cambiaron las consultas SQL, no los `dict`/`Row` que
consume cada pantalla.

## Bloques rígidos (formato solapa a mano, no PantallaCRUD)

Pasó del layout plano (título + fila de botones sin estilo arriba de la
tabla) al mismo lenguaje visual que los catálogos genéricos (solapa
única, `panelSolapa`/`QScrollArea` con `setDrawBase(False)`/`NoFrame`,
columna izquierda de ancho fijo con Buscar + Nuevo/Editar/Eliminar,
tabla ordenable a la derecha) — pero SIN construirse sobre
`PantallaCRUD`, a diferencia del resto de los catálogos: el diálogo
Nuevo/Editar necesita dos listas de días con checks (`_ListaDias`, una
para la restricción lógica y otra para la visualización en la grilla),
un tipo de control que `crud_generico.Campo` no contempla
(`tipo="texto"|"texto_largo"|"numero"|"booleano"|"combo"|"fecha"`).
Sumar un tipo nuevo ahí serviría a esta única pantalla, así que se
armó a mano en su lugar — mismo criterio ya documentado para Gestor de
archivos ("sigue el mismo lenguaje visual que los catálogos... pero NO
usa `PantallaCRUD`"). El diálogo en sí no cambió de contenido, solo de
formato de horario (ver abajo); Buscar filtra sin distinguir mayúsculas
ni acentos por cualquier columna visible, mismo criterio que "Filtros
que solo afectan la visualización" (reusa `_normalizar_busqueda` de
`crud_generico`, import cruzado de un símbolo privado — mismo criterio
que otros imports cruzados del sistema).

Editar/Eliminar pasan a `botonSecundario` (antes sin estilo), Nuevo
sigue en `botonPrimario`, los tres al mismo ancho fijo que Buscar. La
columna "Horario" de la tabla y los dos `QDoubleSpinBox` de Hora
inicio/fin del diálogo pasan de un decimal con coma ("18,5") a formato
horario con sufijo ("18:00hs a 21:00hs", `_SpinHora`/`_fmt_hora` —
mismo criterio que Configuración general/Oferta/Reservas/Lista de
espera, duplicado acá porque son pantallas sin relación entre sí). La
tabla también suma orden por click en el encabezado (`OrdenTabla`,
mismo criterio que el resto de las tablas del sistema) y una cadena de
foco Enter/Tab explícita (Buscar → Nuevo → Editar → Eliminar, con
`showEvent` enfocando Buscar al entrar a la pantalla) — ninguna de las
dos cosas existía antes de esta revisión. Se sacó de paso una quinta
columna sin usar en la tabla (`""`, encabezado vacío que `actualizar()`
nunca llenaba — resabio sin efecto visible, no un bug reportado).

Segunda vuelta: las columnas de la tabla suman `_PADDING_COLUMNA` (30px,
mismo criterio y mismo valor que `novedades._ajustar_columnas`) sobre lo
que deja `resizeColumnsToContents()` — quedaban apretadas, sobraba ancho
en el panel.

Tercera vuelta: el título de la solapa pasa de "Listado" (el genérico
que usan los catálogos) a "Bloques rígidos" — mismo criterio que Panel
de control: a futuro esta pantalla va a terminar viviendo dentro de
otro formulario todavía sin definir, así que necesita su propio nombre
en vez del genérico de catálogo. No se tocó nada de la estructura
pensando en eso, es solo un aviso para cuando se defina.

## Importar planilla (botones a la izquierda, planilla modelo descargable)

Mismo pasaje de layout que el resto de las pantallas de esta revisión:
de una fila horizontal de controles arriba de los cuadros de resultado,
a formato solapa (única pestaña "Importación") con una columna
izquierda de ancho fijo (`_ANCHO_BOTON = 260`, calculado para que entre
"Descargar planilla importación" sin cortarse) y los tres cuadros de
resultado (tabla por hoja, errores, informe de integridad) a la
derecha. "Importar" es `botonPrimario` (es la única de las tres
acciones que efectivamente escribe algo en la base); "Elegir archivo"
y "Descargar planilla importación" quedan en `botonSecundario`.

"Descargar planilla importación" es la primera vez que
`app.importacion.plantillas.generar_plantillas` se cuelga de la GUI:
antes solo estaba disponible por línea de comandos (`main.py
generar-plantillas`). Abre un selector nativo "Guardar como"
(`QFileDialog.getSaveFileName`, sugiere
"Plantilla_Importacion_EspacioRamos.xlsx") y genera ahí el mismo libro
Excel con la hoja de instrucciones y una hoja por entidad importable —
mismo criterio de "Descargar" que Gestor de archivos (copia hacia
afuera, no toca nada de lo que ya está cargado en el sistema).

Orden final de la columna izquierda (pedido explícito de la clienta en
una segunda vuelta, invirtiendo el orden de la primera): "Descargar
planilla importación" primero, después "Elegir archivo..." con el
archivo elegido mostrado debajo (`self.campo_ruta`, sigue siendo un
`QLineEdit` de solo lectura — no cambió de tipo, solo de posición, para
no romper los tests que lo cargan directo con `.setText()` salteando
el selector de archivo) y por último "Importar". La cadena de foco
Enter/Tab sigue ese mismo orden (Descargar planilla importación →
Elegir archivo → Importar, con `showEvent` enfocando el primero al
entrar a la pantalla) — la posición en la columna manda sobre cuál es
primario/secundario, son dos decisiones independientes.

Las columnas de "Resultado por hoja" (Hoja/Filas importadas/Errores)
pasaron del padding fijo (30px sobre `resizeColumnsToContents()`, que
en un cuadro angosto de tres columnas cortas dejaba espacio en blanco
sin usar a la derecha) a `QHeaderView.ResizeMode.Stretch` — mismo
criterio que Placas: pocas columnas, todas de importancia pareja, se
reparten todo el ancho disponible del cuadro en vez de ajustarse al
contenido.

## Consultorios: tamaño del escritorio (Largo/Ancho del mueble)

Pedido puntual de la clienta: poder cargar el tamaño del escritorio de
cada consultorio — distinto del `Largo`/`Ancho` que ya tenía el
consultorio, que son del AMBIENTE (la habitación), no del mueble.
Antes de implementar se consultaron dos decisiones (`AskUserQuestion`):

- **Tipo de dato**: medidas en metros (`LargoEscritorio`/
  `AnchoEscritorio`, dos `REAL`), mismo criterio que el `Largo`/`Ancho`
  del ambiente — no una clasificación cerrada tipo Grande/Chico ni texto
  libre.
- **Alcance**: puramente informativo por ahora — se carga y se ve en el
  catálogo de Consultorios (`Campo("LargoEscritorio", "Largo escritorio
  (m)", tipo="numero")`/análogo para Ancho, entre `Ancho` y
  `TamanoClasificacion` en `catalogos.pantalla_consultorios`), sin sumar
  ningún filtro nuevo a Oferta de consultorios (que si sigue filtrando
  solo por `TamanoClasificacion`, el tamaño del AMBIENTE) ni a ninguna
  otra pantalla — no se tocó ningún PDF (Propuesta/Disponibilidad) ni el
  detalle de Oferta. Si más adelante hace falta mostrarlo en algún otro
  lado, es un pedido aparte.

También se sumaron a `app.importacion.definiciones.COLUMNAS_PLANTILLA
["Consultorio"]` (entre `Ancho` y `TamanoClasificacion`, mismo orden que
en el catálogo) — la importación resuelve las columnas por el NOMBRE del
encabezado de la planilla real, no por posición fija, así que insertar
estas dos en el medio de la lista no rompe ninguna planilla ya
descargada antes de este cambio (sigue funcionando por el texto del
encabezado que traiga esa planilla puntual).


## Feriados y fechas especiales: limpieza automática, descripción y orden en el PDF, cartel de regeneración

Hilo nuevo, a partir de probar el arreglo de arriba (Pagos/PDF): la
clienta confirmó que, con ese cambio, eliminar/agregar un feriado del
mes en curso ya regenera de verdad TODAS las liquidaciones ya emitidas
de ese período (antes de ese cambio, `regenerar_si_corresponde` solo
tocaba el estado en la base, nunca el PDF — el mismo bug, visto desde
el lado de Fechas especiales en vez de Pagos). Cuatro pedidos nuevos
sobre esta misma pantalla:

### 1. Avance de mes: limpiar los feriados que ya no tienen efecto

"Cuando hizo el avance de mes de octubre a noviembre, me conservó en
la lista el feriado que tenía del 12-10, eso me lo tendría que haber
limpiado de la tabla ya que no tiene más efecto en las nuevas
liquidaciones." Confirmado por código antes de tocar nada: un feriado
del período que se cierra deja de poder afectar cualquier liquidación
nueva por DOS motivos, no uno — (a) DC-08 §6.2 ya bloquea reemitir un
período una vez que hay liquidaciones de períodos posteriores, así que
su propio cálculo nunca se vuelve a correr; (b) el único lugar donde
seguía pesando como "feriado pendiente" del período siguiente
(`liquidaciones._calcular_feriados_pendientes`) filtra contra la fecha
de emisión YA FIJADA del período que se cierra
(`feriado['Fecha'] <= fecha_emision_ant`, un valor que no cambia más),
así que si el feriado ya existía antes de esa emisión (el caso normal)
ya estaba excluido de "pendientes" para siempre, sin importar cuándo se
borre.

`avance_mes._limpiar_fechas_especiales_antiguas(conn, periodo_cerrado)`
(nueva, mismo patrón que `_limpiar_liquidaciones_antiguas_todos`/
`_limpiar_lista_espera`) borra toda fila de `FechasEspeciales` con
`Fecha` dentro del período que se cierra O anterior (por si quedó
alguna de una ronda vieja sin limpiar) — se llama en `avanzar_mes`
junto al resto de las limpiezas de fin de mes, nuevo campo
`ResumenAvanceMes.fechas_especiales_antiguas_eliminadas` sumado al
cartel final de "Avance de mes completado" (`panel_control.py`), mismo
criterio que los otros contadores de esa pantalla.

### 2. Descripción cargada, agregada al ítem del PDF

"En los items de feriados que aparecen en las liquidaciones agregame
la descripción que tiene cargada... en lugar de 'Descuento por feriado
- lunes 9/11' que diga 'Descuento por feriado - lunes 9/11 - Visita
Papal'." `ItemFeriado` (`app.negocio.liquidaciones`) suma un campo
`descripcion: str | None`, poblado con `feriado["Descripcion"]` en los
tres lugares donde se construye (`_calcular_descuentos_feriados` para
nacionales/no laborables, `_calcular_feriados_pendientes`).
`liquidacion_pdf._sufijo_descripcion` (" - {descripcion}", o "" si no
hay ninguna cargada) se agrega al final de los tres textos que ya
armaba `_items_cuenta` ("Descuento por feriado...", "...día no
laborable...", "...feriado (mes anterior)...") — sin tocar la
redacción existente cuando no hay descripción.

### 3. Orden en el PDF: más próximo arriba, más alejado abajo

"Que aparezcan en el PDF ordenados de más próximo arriba a más
alejados en el tiempo abajo, más allá de la posición en el que fueron
cargados en la tabla." Las tres listas (`descuentos_feriados`,
`descuentos_no_laborables`, `feriados_pendientes`) se ordenan por
`fecha` descendente al armarlas en `liquidaciones.py` (no en el PDF:
es la única parte del sistema que las consume, así que ordenar en el
origen alcanza) — el feriado más reciente del período queda arriba,
el más viejo abajo, sin importar el orden de carga en Fechas
especiales.

### 4. Cartel final de "proceso completado" al regenerar

"Asegurate que siempre salga un alerta que... va a regenerar todos los
archivos y marcarlos como no enviados, siempre con el ok final de
proceso completado cuando termine." Para crear/editar ya existía el
aviso ANTES de guardar (`_al_guardar_fecha_especial`, "Hay N
liquidación(es)... ¿Confirmás?"); lo que faltaba era un cartel
explícito DESPUÉS, sobre todo para Eliminar (no se puede avisar antes
de borrar — el genérico "¿Confirmás eliminar?" de `PantallaCRUD` ya
sirve de confirmación de la acción en sí). `_regenerar_liquidaciones_
del_periodo_actual` (`catalogos.py`) ahora, si de verdad regeneró algo,
muestra `QMessageBox.information` con la cantidad real y el período —
mismo criterio exacto que ya usan Aumentos/Esquema de descuentos para
su "cartel de éxito" (cuenta real, después de regenerar). Queda un
cartel de más en la secuencia (el genérico "Registro eliminado con
éxito" de `PantallaCRUD` sigue saliendo después) — aceptado como costo
menor frente a que SIEMPRE quede explícito que se regeneró algo. Este
patrón de "cartel final explícito cuando se regenera" queda disponible
para sumarse a otras pantallas con el mismo mecanismo (Aumentos y
Esquema de descuentos ya lo tenían de antes) caso por caso, no es un
barrido de una sola vez.

Tests nuevos: `tests/test_avance_mes.py` (limpia el período cerrado y
anteriores, conserva fechas futuras, cuenta 0 sin nada que limpiar),
`tests/test_pdf_liquidacion.py` (la descripción se agrega al ítem, sin
descripción no agrega guion de más, orden descendente por fecha tanto
en `Liquidacion.descuentos_feriados` como en los ítems del PDF —
NOTA: este orden se invirtió a ascendente más adelante, ver
`docs/historial/liquidaciones.md`, "Feriados y días no laborables en
orden cronológico"), `tests/test_catalogos.py` (el cartel de
regeneración aparece con la cantidad y el período correctos al
eliminar, no aparece si no hay nada que regenerar).

## Carpetas de imágenes de Consultorio: nombre descriptivo en vez de solo el ID

Pedido explícito de la clienta: "los nombres de la carpeta de los
consultorios que sean 'Consultorio - {Edificio} - {Unidad} -
{Consultorio}'" en vez del nombre viejo basado solo en el ID interno
("Consultorio_7") — preguntó además si el sistema podía renombrar las
carpetas ya existentes o si lo tenía que hacer a mano.

Implementado en `app/negocio/archivos_generados.py`
(`nombre_carpeta_consultorio`, `carpeta_imagenes`): a diferencia de
Localidad/Edificio/Unidad (que siguen por ID — ver el docstring del
módulo, "no depender de que el operador no le cambie el nombre al
edificio/unidad más adelante", la razón original de usar IDs en primer
lugar), Consultorio es la única excepción, a pedido explícito de la
clienta.

Respuesta a su pregunta: SÍ, el sistema migra solo las carpetas
existentes — `carpeta_imagenes` detecta la carpeta vieja
"Consultorio_{id}" la primera vez que se accede a las imágenes de ese
consultorio (subir una foto nueva, o simplemente abrir el Gestor de
archivos en esa pestaña) y la renombra al nombre descriptivo, SIN
perder los archivos ya cargados — no hizo falta ningún paso manual ni
una migración aparte que corra una sola vez.

Además, cambiar el Número de un consultorio desde su propia pantalla
(`pantalla_consultorios`, `al_actualizar` → `_al_actualizar_
consultorio`/`renombrar_carpeta_imagenes_consultorio`) renombra la
carpeta sola para seguir el nombre actual, mismo criterio que
`aplicar_cambio_codigo` en Profesionales.

**Limitación conocida, no resuelta en esta ronda** (documentada en el
propio código, `renombrar_carpeta_imagenes_consultorio`): renombrar un
Edificio o una Unidad desde SUS PROPIAS pantallas
(`pantalla_edificios`/`pantalla_unidades`) no actualiza en cascada las
carpetas de los consultorios que dependen de ellos — esas pantallas no
saben qué consultorios hay debajo. La carpeta de un consultorio
afectado queda con el nombre viejo hasta que ESE consultorio se vuelva
a guardar (editarlo sin cambiar nada alcanza para que se reconcilie
solo). Si la clienta quiere que el renombre de Edificio/Unidad se
propague solo a los consultorios de abajo, es un pedido aparte para
una próxima ronda.

Tests nuevos en `tests/test_archivos_generados.py` (formato del
nombre, carpeta real usa el nombre descriptivo, migración sola de la
carpeta vieja por ID, consultorio inexistente cae al esquema viejo,
`renombrar_carpeta_imagenes_consultorio` conserva archivos y es
idempotente sin cambios) y `tests/test_catalogos.py` (editar el Número
desde la pantalla renombra la carpeta sin perder archivos).

## Carpetas de imágenes: formato con Localidad, replicado a Localidad/Edificio/Unidad (hilo nuevo, nov-2026)

Pedido explícito de la clienta (hilo nuevo, primer punto de una tanda
de cuatro): el formato de carpeta de Consultorio (ronda anterior,
dash-separado, sin Localidad) pasa a
`"Consultorio_{Localidad}_{Edificio}_{Unidad}_C{Número}"` (ejemplo dado
por la clienta: "Consultorio_Ramos Mejia_Imperio_7mo L_C3") —
underscore-separado, con Localidad sumada al principio. Pedido
explícito de que el MISMO criterio se replique a los otros tres
niveles, que hasta ahora eran puramente numéricos por Id (sin nombre
descriptivo): `Localidad_{Localidad}`, `Edificio_{Localidad}_
{Edificio}`, `Unidad_{Localidad}_{Edificio}_{Unidad}`.

`app/negocio/archivos_generados.py`: `nombre_carpeta_consultorio` pasa
a 4 argumentos (suma Localidad al principio); nuevas
`nombre_carpeta_localidad`/`nombre_carpeta_edificio`/`nombre_carpeta_
unidad`, cada una con el mismo criterio de sanitizado
(`_CARACTERES_INVALIDOS_CARPETA`) y el mismo fallback `or '?'` para un
dato faltante que ya usaba Consultorio (importante: el sanitizador
también convierte el propio `"?"` a `"_"`, así que "sin Localidad" en
Edificio queda literalmente `"Edificio___Imperio"`, tres guiones bajos
— confirmado con un test, no es un bug). `carpeta_imagenes` ahora
despacha los 4 alcances contra sus respectivas tablas (con `LEFT JOIN
Localidad`, porque `Edificio.IdLocalidad` admite nulo) y migra sola, en
cada acceso, desde el formato viejo basado en Id — Consultorio además
encadena una segunda migración desde el formato dash-separado de la
ronda anterior (dos generaciones de formato viejo a resolver, no una).
`renombrar_carpeta_imagenes_localidad`/`..._edificio`/`..._unidad`
(nuevas, mismo patrón que la de Consultorio) renombran la carpeta real
cuando el nombre descriptivo cambia, conservando el contenido.

`app/gui/pantallas/catalogos.py`: `pantalla_localidades`/
`pantalla_edificios`/`pantalla_unidades` ahora pasan su propio
`al_actualizar` (mismo mecanismo `PantallaCRUD.al_actualizar` ya usado
por Consultorio, con el hook pineado como atributo de la pantalla para
que no lo recoja el garbage collector antes de disparar).

**Misma limitación ya documentada para Consultorio, ahora también para
los otros tres niveles**: renombrar una Localidad/Edificio/Unidad desde
su propia pantalla no propaga el cambio hacia ABAJO (ej. renombrar un
Edificio no toca ya mismo las carpetas de sus Unidades/Consultorios) —
cada nivel resuelve solo su propia carpeta; los niveles de abajo se
reconcilian solos la próxima vez que SU PROPIO registro se vuelva a
guardar.

Tests: `tests/test_archivos_generados.py` (formato de los 4 niveles,
`carpeta_imagenes` descriptivo + migración de Id para los 4, migración
en cascada desde el formato dash de Consultorio, `renombrar_carpeta_
imagenes_*` conserva archivos para los 3 niveles nuevos),
`tests/test_catalogos.py` (editar Localidad/Edificio/Unidad desde su
pantalla renombra la carpeta sin perder archivos), `tests/
test_imagenes.py` (un test viejo que todavía esperaba el formato por
Id en Localidad, actualizado al nuevo nombre descriptivo). Suite
completa: mismos ~10 fallos conocidos/ambientales de siempre, sin
regresiones nuevas.

## Listas editables: alineación, ancho de tabla, y renombre de valores (nov-2026)

Pedido explícito de la clienta: "Orden"/"Activo" centrados; la tabla
pasa a usar todo el ancho de la pantalla, con "Valor" llevándose la
mayor parte del sobrante y "Tipo de lista" el resto — "las otras dos
columnas [Orden/Activo] dejalas igual de ancho". De paso, renombra los
valores de "Cuenta receptora" ("CA Banco Macro - Celeste" → "Celeste -
CA Banco Macro", y análogo para Hipotecario/Patagonia-Marcelo) y "Medio
de pago" ("Transferencia a cta Celeste/Marcelo" → "Celeste/Marcelo -
Transferencia a cta propia") para que el nombre de la persona vaya
primero.

Dos cambios genéricos nuevos en `PantallaCRUD`/`Campo`
(`app/gui/crud_generico.py`), pensados para sumarse catálogo por
catálogo (no de una sola vez a los ~14 catálogos genéricos existentes,
mismo criterio que el resto del sistema):

- `Campo.centrado` (bool): la columna se arma con `item_centrado` en
  vez de un `QTableWidgetItem` liso.
- `Campo.ancho_fijo` (bool) + `PantallaCRUD(..., columna_prioritaria=
  "NombreDelCampo")`: igual mecanismo que `app.gui.pantallas.imagenes.
  _repartir_sobrante` (mitad del ancho sobrante de la tabla para la
  columna prioritaria, la otra mitad repartida entre el resto de las
  columnas que no tengan `ancho_fijo=True` — si queda una sola, se la
  lleva entera), pero sin el piso por ancho de etiqueta de encabezado
  que sí necesitaba imagenes.py (ningún catálogo genérico lo precisó
  todavía). `columna_prioritaria=None` (default) deja el comportamiento
  de siempre — columnas al ancho justo de `resizeColumnsToContents()` +
  padding, sin ocupar el resto de la pantalla.
  `_TablaConAnchoDinamico` (duplicada de imagenes.py, mismo criterio de
  "no centralizar entre módulos" que ya seguían `novedades.py`/
  `llaves.py` con su propio `_ajustar_columnas`) recalcula el reparto
  cada vez que la tabla cambia de tamaño, no solo al cargar datos.

`pantalla_listas_editables` usa los dos: `Campo("Orden", ...,
centrado=True, ancho_fijo=True)`, `Campo("Activo", ..., centrado=True,
ancho_fijo=True)`, `columna_prioritaria="Valor"` — y de paso marca los
tres Campo libres (`campos_libres(conn)`) con `ancho_fijo=True`
también: son `Campo` genéricos compartidos por todos los catálogos, no
pensados para este reparto, y sin este ajuste le estarían sacando parte
del sobrante a "Tipo de lista" (que la clienta pidió que se quedara con
TODO el resto, no una parte).

El renombre de valores necesitó además una migración de base de datos
(`_renombrar_medio_pago_y_cuenta_receptora`, `app/db/migraciones.py`):
`HistorialPagos.MedioPago`/`CuentaReceptora` guardan el texto plano
directo de cada pago YA registrado (no una referencia a
`ListasEditables`), así que además de actualizar el catálogo había que
actualizar esas filas ya cargadas — si no, un pago viejo seguiría
mostrando el valor anterior, que ya no existe en el combo. Naturalmente
idempotente (mismo criterio que `_normalizar_tamanos_consultorio`): una
vez renombrado, el valor viejo ya no existe para que el UPDATE lo
vuelva a encontrar. `app/db/seed.py` también actualizado para que una
base nueva nazca directo con los valores nuevos.

Tests nuevos: `tests/test_gui_imagenes.py` no aplica acá — en
`tests/test_catalogos.py`:
`test_listas_editables_orden_y_activo_quedan_centrados`,
`test_listas_editables_valor_y_tipo_lista_ocupan_el_ancho_sobrante`,
`test_otros_catalogos_no_reparten_ancho_sobrante_sin_columna_
prioritaria` (confirma que el resto de los catálogos no cambia). En
`tests/test_migraciones.py`:
`test_aplicar_migraciones_renombra_medio_pago_y_cuenta_receptora_en_
base_vieja`, `test_aplicar_migraciones_es_idempotente_para_medio_pago_
y_cuenta_receptora`. Fixtures viejas de `tests/test_gui_pagos.py`
actualizadas a los valores nuevos.

## Condiciones y normas / Detalles complementarios: columna "Texto" achicada + vista previa (nov-2026)

Pedido explícito de la clienta sobre las dos pantallas (mismo patrón en
ambas, catálogos genéricos de `catalogos.py`): la columna "Texto"
(`tipo="texto_largo"`, el contenido puede ser un párrafo entero) se
achica para que "Activo" entre siempre en pantalla sin escroleo
horizontal — "aunque se vea el contenido en forma parcial" — y un
cuadro de vista previa debajo de los botones (hasta el pie del panel)
muestra el texto COMPLETO del registro que se selecciona en la tabla,
escroleable si no entra.

Para lo primero, `PantallaCRUD`/`Campo` suman `columna_flexible`
(`app/gui/crud_generico.py`): a diferencia de `columna_prioritaria`
(ronda de Listas editables, arriba — SOLO agranda una columna con el
sobrante), `columna_flexible` fuerza el ancho de esa columna a lo que
sobre del ancho disponible una vez que el resto de las columnas ya
tiene el suyo — puede agrandarla o ACHICARLA por debajo de su ancho
natural, según haga falta, con un piso (`_ANCHO_MINIMO_COLUMNA_
FLEXIBLE`, 80px) para que nunca quede en 0 en una ventana muy angosta.
Mismo mecanismo de recálculo en cada resize que `columna_prioritaria`
(`_TablaConAnchoDinamico`, `_reajustar_ancho_tabla`).

Para lo segundo, no hizo falta ningún cambio en `PantallaCRUD`: el
parámetro `panel_extra_izquierda` ya existía (mismo mecanismo que la
documentación de Profesionales — "esa sección va DEBAJO de esos tres
botones... con una línea divisoria propia arriba"). `catalogos.py` suma
dos funciones chicas reusadas por ambas pantallas:
`_armar_vista_previa_texto` (arma el panel con línea divisoria + título
+ un `QTextEdit` de solo lectura, `stretch=1` para que llegue al pie) y
`_conectar_vista_previa_texto` (conecta `tabla_widget.
itemSelectionChanged` — construido recién DESPUÉS de `panel_extra_
izquierda`, mismo patrón de "el binding funciona porque el click llega
mucho después de que todo ya está armado" que Profesionales — a una
función que lee `pantalla.fila_seleccionada_id()` y muestra el campo
pedido, vacío si no hay selección).

Tests nuevos en `tests/test_catalogos.py` (parametrizados sobre las dos
pantallas): `test_texto_se_achica_para_que_activo_entre_sin_escrolear`,
`test_vista_previa_muestra_el_texto_completo_del_registro_
seleccionado`.

## Tipos de licencia: anchos de columna y alineación

Tres pedidos explícitos de la clienta sobre `pantalla_tipos_licencia`
(`app/gui/pantallas/catalogos.py`):

1. **"% Bonificación"/"Duración máxima (días)" alineadas a la
   derecha.** Estos dos campos son `tipo="numero"` SIN `es_monto` (no
   son importes, no llevan formato moneda) — `PantallaCRUD.actualizar`
   solo alineaba a la derecha los campos con `es_monto` (vía
   `item_monto`); un `numero` liso sin `es_monto`/`centrado` caía en
   `QTableWidgetItem` sin alinear (izquierda, por default de Qt). Se
   suma `Campo.alineado_derecha` (nuevo, `app/gui/crud_generico.py`):
   mismo criterio que `Campo.centrado`, pero con `item_numero` (número
   crudo alineado a la derecha, sin formato moneda) — opt-in explícito
   por catálogo, no un default nuevo para TODO campo "numero" del
   sistema (otros catálogos con campos "numero" sin marcar esto, ej.
   Consultorios, siguen sin revisar — mismo criterio "uno por uno" de
   siempre).
2. **"Carga manual"/"Activo" centralizados.** `centrado=True` en los
   dos `Campo` — mecanismo ya existente, sin cambios (mismo que Listas
   editables usa para "Orden"/"Activo").
3. **Anchos de columna, aprovechar el ancho de la pantalla.** `Nombre`
   (el único campo de texto libre del catálogo) pasa a ser
   `columna_prioritaria` — mismo mecanismo que ya usa Listas editables
   (`_repartir_ancho_sobrante`): se lleva la mitad del ancho sobrante,
   la otra mitad se reparte entre el resto de las columnas sin `ancho_
   fijo`.

Tests nuevos en `tests/test_catalogos.py`:
`test_tipos_licencia_bonificacion_y_duracion_alineadas_a_la_derecha`,
`test_tipos_licencia_carga_manual_y_activo_centralizados`,
`test_tipos_licencia_nombre_se_lleva_el_ancho_sobrante`. Verificado
visualmente con captura offscreen. Suite completa de
`test_catalogos.py`: 76 passed.

## Feriados y fechas especiales: centrar Activo, ampliar Descripción/Tipo

Dos pedidos explícitos de la clienta sobre `pantalla_fechas_especiales`
(solapa "Feriados y fechas especiales" de Liquidaciones, catálogo
anidado):

1. **"Activo" centralizado** — `centrado=True`, mecanismo ya existente.
2. **"Descripción" y "Tipo" se llevan el ancho sobrante** — a
   diferencia de Listas editables/Tipos de licencia (una sola columna
   prioritaria), acá son DOS las que tienen que crecer. `columna_
   prioritaria="Descripcion"` se lleva la mitad del sobrante de
   siempre; para que "Tipo" se lleve la OTRA mitad entera (en vez de
   repartirla con "Fecha"/"Activo"/campos libres, que no tienen que
   crecer), esas tres quedan marcadas `ancho_fijo=True` — así "Tipo"
   termina siendo la única columna del reparto de `_repartir_ancho_
   sobrante` y se la lleva completa. Campos libres: como `campos_
   libres(conn)` es compartida por ~14 catálogos, se marca `ancho_fijo`
   sobre la lista YA devuelta (son `Campo` mutables, no un dataclass
   frozen) en vez de tocar esa función compartida.

Tests nuevos en `tests/test_catalogos.py`:
`test_fechas_especiales_activo_queda_centralizado`,
`test_fechas_especiales_descripcion_y_tipo_se_llevan_el_ancho_
sobrante`. Verificado visualmente con captura offscreen. Suite completa
de `test_catalogos.py`: 78 passed.

## Días especiales: % configurable por Tipo + override puntual por fecha (bug real: "Puente turístico" no descontaba)

Bug real reportado por la clienta, con su base real adjunta para
investigar:

> "No me incluyó el descuento por un día especial que tengo seteado
> como 'Puente turístico', para el caso del lunes 7/12. Es porque no
> está configurado como opción en la solapa 'Valores y liquidación'
> como si lo están los feriados y los días no laborable. Agregame un
> campo en configuración para ponerle el porcentaje a cada día especial
> de estos, y agregame un campo extra genérico como para mes a mes tener
> la opción de poner un porcentaje raro a un día raro que quiera
> configurar por si acaso."

Investigado contra la base real adjunta: el 2026-12-07 (lunes) tenía
`Tipo="Puente turístico"` en `FechasEspeciales` — `TIPOS_QUE_DESCUENTAN_100`
(`app/negocio/feriados.py`, antes de esta ronda) era una tupla fija con
solo `"Feriado nacional"`/`"Día no laborable"`, así que cualquier otro
Tipo de la lista editable "TipoFechaEspecial" (abierta — el seed default
ya trae "Paro general"/"Paro de transporte"/"Asueto extraordinario"/
"Puente turístico" además de esos dos) quedaba silenciosamente afuera
del descuento, sin ningún aviso — el propio comentario de
`crud_generico.Campo.combo_editable` ya documentaba el riesgo: "un valor
fuera de catálogo ahí rompe en silencio el descuento del 100%".

Tres pedidos juntos, confirmados con la clienta antes de tocar código
(`AskUserQuestion`): (1) un % dinámico por cada Tipo de la lista
editable, no un par de campos fijos más; (2) un campo % opcional en cada
fila de Fechas especiales, que pisa el % de su Tipo solo para esa fecha;
(3) el alcance de "no se pueden modificar valores de períodos
anteriores/posteriores" (pedido de la ronda de Aumentos de arriba) es
solo sobre `campo_periodo` de Aumentos, no sobre esta pantalla.

### Modelo de datos

Tabla nueva `PorcentajeTipoFechaEspecial(Tipo TEXT PRIMARY KEY,
Porcentaje REAL NOT NULL DEFAULT 0)` — una fila por Tipo configurado,
0% (no descuenta) para cualquiera sin fila (vía el repositorio genérico,
que ya soporta cualquier columna de PK por nombre, no solo `Id*` INTEGER
— `PRAGMA table_info` la detecta sola). Columna nueva `FechasEspeciales.
PorcentajeOverride` (`REAL`, nullable) para el caso puntual ("un
porcentaje raro a un día raro").

`CREATE TABLE IF NOT EXISTS` en `schema.sql` alcanza para la tabla nueva
en una base YA EN USO sin ninguna migración aparte (`init_database`
corre `executescript(schema_sql)` en cada arranque, antes de `aplicar_
migraciones` — a diferencia de un cambio de columnas en una tabla
EXISTENTE, que sí necesita `_COLUMNAS_NUEVAS`/`ALTER TABLE`, una tabla
con nombre nuevo se crea sola la primera vez que corre). La columna
`PorcentajeOverride` sí se suma a `_COLUMNAS_NUEVAS` (`app/db/
migraciones.py`), porque `FechasEspeciales` ya existía antes.

Semilla (`sembrar_porcentajes_tipo_fecha_especial`, `app/db/seed.py`,
sumada a `sembrar_valores_por_defecto` después de `sembrar_listas_
editables`): como `PorcentajeTipoFechaEspecial` nace SIEMPRE vacía (tabla
nueva), el mismo guard `_tabla_vacia` que usan los demás `sembrar_*`
alcanza tanto para una instalación nueva como para una base ya en uso
(no hace falta una migración de datos aparte en `migraciones.py`) —
corre en cada arranque real (`gui_main.py`), una sola vez de verdad.
Migra "Feriado nacional"/"Día no laborable" con el valor que YA tenían
en `Configuracion.PorcentajeDescuentoFeriado`/`PorcentajeDescuentoNoLaborable`
(no se resetea nada cargado); cualquier otro Tipo que ya existiera en la
lista editable arranca en 0 — preserva el comportamiento exacto de antes
de esta ronda (esos tipos no descontaban nada). Las dos columnas viejas
de `Configuracion` se dejan sin tocar en el schema (vestigiales, nadie
las lee/escribe más) — más simple y menos riesgoso que un `DROP COLUMN`
para un beneficio nulo.

### Generalización de `app/negocio/feriados.py`

`TIPOS_QUE_DESCUENTAN_100` se reemplaza por tres funciones nuevas:
`porcentajes_tipo_fecha_especial(conn)` (dict Tipo→%, para TODOS los
Tipo de la lista, incluidos inactivos), `guardar_porcentaje_tipo_fecha_
especial(conn, tipo, porcentaje)` (upsert) y `porcentaje_efectivo_fecha_
especial(conn, fila)` (el override de la fila si está cargado, si no el
% de su Tipo). `es_feriado_relevante`/`feriados_relevantes_periodo`
pasan de comparar `Tipo in TIPOS_QUE_DESCUENTAN_100` a `porcentaje_
efectivo_fecha_especial(...) > 0` — generaliza el concepto de "fecha
relevante" (coherente en los 7 call sites que ya existían: liquidaciones,
panel_control, reservas, liquidacion_simulada, oferta_busqueda, mensajes,
liquidacion_pdf, catalogos — un "Puente turístico" con %>0 ahora también
cuenta para feriado trabajado, exclusión de Oferta, recordatorios de
mensajería y el bloqueo de "anular feriado con aisladas confirmadas", no
solo para el descuento en sí, con el mismo criterio que ya regía para
Feriado nacional/Día no laborable). Los dos buckets de siempre
("Descuento feriados" vs. "Descuento no laborables") no cambian: "Feriado
nacional" va al primero, CUALQUIER otro Tipo (nuevo o viejo) sigue yendo
al segundo — sin inventar un bucket nuevo por Tipo.

`app/negocio/liquidaciones.py`: `_porcentajes_tipo_fecha` (función
privada que leía directo de `Configuracion`) se elimina, reemplazada por
`porcentaje_efectivo_fecha_especial(conn, feriado)` llamada por feriado
(ya no por Tipo nomás, para que el override de la fila pese). `app/
negocio/liquidacion_simulada.py` tenía su PROPIA reimplementación
duplicada de ese mismo cálculo (a propósito, documentado como "para no
acoplar esta simulación a los internos de la liquidación real") — con
`porcentaje_efectivo_fecha_especial` ahora pública en `feriados.py`, se
importa directo en vez de mantener una copia que ya había quedado
desactualizada (ese duplicado es justo el origen del bug: la liquidación
SIMULADA nunca heredó el arreglo). `app/gui/pantallas/catalogos.py`:
`_antes_de_eliminar_fecha_especial` (bloquea anular un feriado con
aisladas confirmadas) pasa de `Tipo not in TIPOS_QUE_DESCUENTAN_100` a
`porcentaje_efectivo_fecha_especial(conn, registro) <= 0`.

### GUI

`Campo("PorcentajeOverride", "% especial (opcional)", tipo="numero",
alineado_derecha=True, ancho_fijo=True)` nuevo en `pantalla_fechas_
especiales` (`catalogos.py`), entre "Tipo" y "Activo" — mismo patrón ya
usado para "% Bonificación" en Tipos de licencia (campo `numero` simple,
sin spinbox, `None` si se deja vacío).

Solapa nueva "Porcentajes de días especiales" en Configuración general
(`app/gui/pantallas/porcentajes_fecha_especial.py::_PanelPorcentajesTipoFechaEspecial`),
intercalada entre "Valores y liquidación" y "Archivos y backup" — mismo
criterio arquitectónico que "Bloques rígidos" (no entra en el formulario
de campos FIJOS de `_PanelCampos`, porque la cantidad de filas acá es
dinámica, una por Tipo vigente de la lista editable; arma su propia
cadena de foco, `self._paneles.append(None)`, sin sumarse al `boton_
guardar` compartido de Configuración general porque escribe en una
tabla aparte). Un `QDoubleSpinBox` (0-100%, 2 decimales) por Tipo
ACTIVO de la lista (`valores_lista`), rearmados en cada `actualizar()`
por si la lista cambió desde la última vez. Botón propio "Guardar
porcentajes" (no "Guardar" a secas — el de Configuración general, fuera
del `QTabWidget`, queda siempre visible debajo de cualquier solapa pero
no guardaría nada de acá; dos botones con el mismo texto apilados uno
arriba del otro hubiera sido confuso, se vio en la captura de pantalla
antes de cerrar la ronda). Mismo criterio de regeneración que
`configuracion._regenerar_liquidaciones_si_corresponde` (los 7 campos de
"Valores y liquidación" que afectan un saldo ya liquidado, ahora 5 — ver
abajo): si algún % cambió, regenera TODAS las liquidaciones ya emitidas
del período actual con `Procesando`, sin acotar a ningún profesional
puntual (el cambio es general).

`_CAMPOS_VALORES_LIQUIDACION_AFECTAN_SALDO`/`_RANGOS_NUMERICOS`/
`_CAMPOS_PORCENTAJE`/`_GRUPOS` en `configuracion.py` pierden
`PorcentajeDescuentoFeriado`/`PorcentajeDescuentoNoLaborable` (mudados a
la solapa nueva, con su propio aviso de regeneración — ya no pasan por
el mecanismo compartido de "Guardar" de Configuración general).

### Tests

`tests/test_feriados.py`: test existente (`test_feriados_relevantes_
excluye_domingos_y_puentes`) confirma que "Puente turístico" SIN %
configurado sigue en 0% (no rompe nada ya probado); nuevos:
`test_feriados_relevantes_incluye_tipo_con_porcentaje_configurado` (el
bug real, con % > 0 configurado SÍ cuenta), `test_porcentaje_override_
pisa_el_porcentaje_del_tipo`, `test_porcentaje_sin_override_usa_el_del_
tipo`, `test_porcentajes_tipo_fecha_especial_incluye_todos_los_tipos_de_
la_lista`. `tests/test_liquidaciones.py`/`tests/test_liquidacion_
simulada.py`: los dos tests que seteaban `Configuracion.
PorcentajeDescuentoFeriado/NoLaborable` directo pasan a `guardar_
porcentaje_tipo_fecha_especial`. `tests/test_catalogos.py`: índices de
columna de Fechas especiales corregidos (Activo pasa de 3 a 4; ancho
fijo de "% especial" verificado aparte del de "Activo"). `tests/
test_gui_configuracion.py`: cuenta de solapas (8, no 7) y de `
panelSolapa` actualizada; el test de "% no admite más de 100" usa
`RecargoPorcentajeAisladas` (el campo que sacamos ya no existe).
`tests/test_gui_porcentajes_fecha_especial.py` (nuevo, 5 tests): un
campo por Tipo con su % guardado, Guardar persiste, un Tipo nuevo en
Listas editables aparece al reiniciar, Guardar sin cambios no regenera
nada, Guardar con cambios regenera las liquidaciones ya emitidas del
período actual.

pyflakes limpio en todos los archivos tocados (`feriados.py`,
`liquidaciones.py`, `liquidacion_simulada.py`, `catalogos.py`,
`configuracion.py`, `porcentajes_fecha_especial.py` nuevo, `seed.py`,
`migraciones.py`, `registro.py`, y los archivos de test). Captura de
pantalla offscreen (con `hoja_estilos()` aplicada) confirmó visualmente
la solapa nueva (un % por Tipo, incluidos los cuatro sin configurar
mostrando 0.00%) y la columna "% especial (opcional)" en Fechas
especiales mostrando el override de 50.0 cargado a mano para el caso
real de la clienta. Suite completa del sistema: 3339 passed (antes de
esta ronda) → ver corrida final conjunta después de este commit para el
número actualizado; sin nuevos fallos más allá de los ya documentados
del sandbox/reloj real.

