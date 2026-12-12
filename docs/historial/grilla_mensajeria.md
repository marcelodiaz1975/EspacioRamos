# Historial archivado — Grilla y mensajería: Grilla semanal, Centro de mensajería, Mensajes predefinidos

Rondas de trabajo ya cerradas, movidas aquí desde CLAUDE.md para aligerar lo que se carga en cada sesión nueva (ver CLAUDE.md, sección "Historial archivado"). Contenido tal cual se escribió en su momento — el texto no se reescribió, solo se reubicó.

## Mensajes predefinidos (ya en formato estándar, con dos paneles propios)

Pasó de `compacto=True` (filtro de categoría en una fila propia arriba
de la tabla) al formato solapa estándar al revisar esta pantalla, con
todo lo propio agrupado en un solo `panel_extra_superior_izquierda`
(arriba de Nuevo/Editar/Eliminar, sin línea divisoria entre secciones —
se probó una entre Categoría y Dirigido a y la clienta la sacó), de
arriba abajo: "Categoría" (combo, filtro que solo afecta la
visualización, oculta filas igual que antes), "Dirigido a" + los cuatro
selectores de contexto Localidad/Edificio/Unidad/Consultorio (ver abajo)
y el botón "Copiar mensaje" — pedido explícito de la clienta sobre el
orden ("Copiar mensaje" arriba de "Nuevo", "Dirigido a" arriba de
"Copiar mensaje", y los cuatro selectores de contexto después de
"Dirigido a"). "Copiar mensaje" es `botonPrimario` acá (es la acción más
importante de esta pantalla), así que "Nuevo" pasa a `botonSecundario`
vía el parámetro nuevo `nuevo_secundario=True` de `PantallaCRUD` (pinta
"Nuevo" en secundario en vez de primario, para cuando otra acción del
panel es más importante que dar de alta un registro).

Categoría es un catálogo abierto (mismo criterio que Responsable.Rol):
sugiere los valores de Listas editables (`TipoLista="CategoriaMensaje"`)
pero admite tipear uno nuevo ahí mismo, sin tener que darlo de alta
primero en ese catálogo.

Localidad/Edificio/Unidad/Consultorio DEL MENSAJE (en el cuadro de
diálogo Nuevo/Editar; Localidad es campo nuevo, pedido de la clienta, va
antes que Edificio): cuatro campos independientes, sin cascada entre
ellos. Si los cuatro quedan sin seleccionar, el mensaje se entiende
general (pedido de la clienta) — "En general" es la etiqueta de ese
valor en blanco (antes "Sin edificio"/"Sin localidad"/etc., unificado a
pedido de la clienta para que coincida con la de los selectores de
contexto de abajo). Por eso Edificio/Unidad/Consultorio en esta pantalla
usan su propia versión de las opciones con ese valor en blanco al
principio (`_opciones_edificio_o_general` y análogas en
`mensajes_predefinidos.py`, no las de `catalogos.py`, que ahí son
`requerido=True` y no tienen ni necesitan esa opción).

Selectores de CONTEXTO (Dirigido a + Localidad/Edificio/Unidad/
Consultorio, debajo de "Categoría"): ninguno es parte del registro
guardado — son solo contexto para la Vista previa del mensaje
seleccionado en la tabla, todos arrancan en su valor "general" ("Nadie
en particular" / "En general") y cambiarlos nunca filtra la lista, solo
recalcula la vista previa.
- "Dirigido a": selector de profesional buscable (mismo criterio de
  siempre, `habilitar_busqueda_profesional`). Si el mensaje usa
  `{apodo}` (ej. "Hola {apodo}, mañana no hay agua"), sustituye por el
  Apodo del profesional elegido.
- Localidad/Edificio/Unidad/Consultorio de contexto: cuando alguno
  queda en "En general", la vista previa usa el valor de ESE campo tal
  cual está guardado en el mensaje; elegir algo puntual lo pisa campo
  por campo (`_actualizar_vista_previa` arma un id efectivo por campo:
  el de contexto si no es None, si no el del mensaje) antes de resolver
  `{edificio}`/`{unidad}`/`{consultorio}` con el mismo criterio de
  "el más específico gana" (`_variables_ubicacion`). Sirve para
  previsualizar, por ejemplo, un mensaje general como si fuera para un
  edificio puntual, sin tener que editar el mensaje. El de Localidad no
  tiene ninguna variable propia todavía (no existe `{localidad}`) — está
  ahí por paridad con el cuadro de diálogo.

`crud_generico.PantallaCRUD` tenía una línea tenue justo debajo de la
solapa "Listado" en TODOS los catálogos (detectado al revisar esta
pantalla, no es puntual de acá): el borde nativo del `QTabBar` más el
marco propio del `QScrollArea` de la solapa, ninguno de los dos
controlable solo con QSS. Se corrigió ahí (afecta a todos los
catálogos): `solapas.tabBar().setDrawBase(False)` +
`scroll.setFrameShape(QFrame.Shape.NoFrame)`. Las pantallas con su
propio `QTabWidget` armado a mano (Placas, Aumentos y descuentos,
Grilla operativa, Novedades, Reservas, Pagos, Gestor de archivos, Lista
de espera) no se tocaron todavía — si al revisarlas se ve el mismo
defecto, aplicarles el mismo combo ahí. Liquidación mensual ya lo tiene
(ver su sección más abajo).

Pedido explícito de la clienta (al revisar Consultorios): a partir de
ahora, TODO catálogo que se revise de acá en adelante suma tres campos
libres (`CampoLibre1/2/3`, texto opcional, sin validación) al final de
su lista de `Campo` — no solo cuando lo pide puntualmente. Ya aplicado a
Localidades, Edificios, Unidades, Consultorios, Responsables, Tipos de
licencia, Condiciones y normas, Detalles complementarios (Propuesta),
Profesiones, Gastos operativos y Fechas especiales; falta sumarlo al
resto a medida que se van revisando. Cada uno
necesita el campo en `schema.sql`, la entrada correspondiente en
`_COLUMNAS_NUEVAS` de `migraciones.py` (para las bases ya creadas) y, si
el catálogo tiene plantilla de importación Excel, las tres columnas al
final de su entrada en `COLUMNAS_PLANTILLA` (la plantilla siempre las
incluye, sin importar el parámetro de abajo — es para migrar datos, no
para uso día a día).

Cada catálogo arma esos tres campos con `app.gui.crud_generico.
campos_libres(conn)` en vez de escribir las tres líneas de `Campo(...)` a
mano — un solo lugar sirve para todos. Pedido de la clienta: agregó un
parámetro en Configuración general, "Visualizar campos libres"
(`Configuracion.VisualizarCamposLibres`, Sí por defecto), que apaga los
tres campos en TODOS los catálogos a la vez con un solo click —
`campos_libres` devuelve la lista vacía si está en "No". Como tabla y
diálogo Nuevo/Editar arman sus columnas/campos a partir de la misma
lista de `Campo` (`app/gui/crud_generico.py`), sacarlos de esa lista
alcanza para que desaparezcan de los dos lugares a la vez. Los valores
ya cargados no se borran: la columna sigue en la base, el parámetro solo
controla si se muestran y se piden. Como el alto del cuadro de diálogo
se calcula en función de `len(campos)` (`_DialogoRegistro.__init__`,
`60 + 40px por campo`), el diálogo también se achica o se agranda solo,
sin ningún ajuste extra. Se agregó también a `_campos_profesional`
(Profesionales) con el mismo mecanismo, aunque esa pantalla no forma
parte de la revisión "uno por uno" de catálogos.

## Centro de mensajería (formato solapa, filtros a la izquierda)

Pasó del layout viejo (fila de filtros arriba + `QSplitter` tabla/panel de
texto) al formato solapa estándar (`panelSolapa` dentro de un
`QTabWidget` de una sola pestaña, "Listado", envuelto en `QScrollArea`
con `setDrawBase(False)`/`NoFrame` como el resto). Todo lo que antes
estaba repartido entre la fila de arriba y el panel derecho del splitter
pasó a una sola columna izquierda de ancho fijo (280px, campos y
botones — subido de 220 a pedido de la clienta, quedaba justo), con la
tabla ocupando el resto del ancho a la derecha — mismo criterio de
columna izquierda que Gastos operativos/catálogos genéricos.

Orden final de la columna izquierda (de arriba abajo, pedido explícito
de la clienta sobre dos rondas de ajuste): Filtro, Período, los dos
checks "Combinar" (debajo de Período, no de los botones), "Copiar
mensaje" (`botonPrimario` — es la acción más importante de esta
pantalla, arriba de "Actualizar"), "Actualizar", "Mensaje grupal" y
"Deshacer última acción" (los tres `botonSecundario` — "Mensaje grupal"
pasó de primario a secundario al dejar de ser la acción principal),
línea divisoria, "Vista previa" y su texto. "Copiar mensaje" quedó
lejos del texto que copia (armado antes que la Vista previa en la
columna) pero sigue operando sobre `self.texto_mensaje` igual que
siempre, así que el corrimiento es puramente visual. No se armó una
cadena de foco Enter/Tab propia (no la tenía y sigue sin tenerla), pero
sí se agregó `showEvent` con `self.combo_filtro.setFocus()` (mismo
motivo que Reservas/Liquidación: al construir el `QTabWidget` el foco
queda en la tab bar hasta que la solapa se muestra de verdad) para que
al entrar a la pantalla el foco arranque en Filtro y el Tab nativo baje
desde ahí en el orden en que están los widgets en la columna.

El check "Enviada" de la tabla (`_item_enviada`) ahora centra su
`QTableWidgetItem` con `setTextAlignment(Qt.AlignmentFlag.AlignCenter)`
— `liquidacion.py` ya tenía un comentario diciendo "mismo criterio que
el check Enviada de Centro de mensajería" para su propio check, pero
acá nunca se le había puesto ese alineado: quedó corregido para que la
frase sea cierta.

## Centro de mensajería: Vista previa estirada hasta el borde de la tabla

Pedido puntual de la clienta al revisar la pantalla "Grilla y
mensajería": el cuadro de Vista previa (`self.texto_mensaje`) tenía un
alto fijo (220px) seguido de un `columna.addStretch()` que dejaba un
espacio en blanco sin usar entre el final del cuadro y el borde inferior
del panel izquierdo. Se saca el alto fijo y el `addStretch()` final, y
`self.texto_mensaje` se agrega con `stretch=1` — así ocupa todo el alto
que le sobra a la columna, quedando su borde inferior a la misma altura
que el de la tabla de la derecha (ambas dentro del mismo `QHBoxLayout`
de la solapa, que ya reparte el mismo alto a los dos).

## Centro de mensajería: color Bordó (recordatorio de fin de mes), se descarta la reactivación a rojo

Pedido de la clienta, ya con el sistema completamente reordenado: "quiero
agregar una instancia más al centro de mensajería... al final de mes
tendría a todos los profesionales en gris, salvo alguno con plan de pago
impago" — repaso que destapó la vieja reactivación gris->rojo (DC-02
§2.5: a X días de fin de mes, un gris con plan activo y saldo del mes en
curso fuera de tolerancia volvía a subir a rojo). Sobre esa descripción,
la clienta decidió: "El rojo lo dejamos para el punto 1 nada más, el
punto 2 lo desestimamos" — rojo queda SOLO para el camino de siempre
(deuda fuera de tolerancia + plan activo, liquidación todavía NO
enviada); la reactivación se borra por completo (`_debe_reactivar_rojo`/
`_dias_reactivacion_rojo` en `app.negocio.mensajeria`, y `mensaje_
situacion_4` en `app.negocio.mensajes`) y se reemplaza por un color
nuevo, bordó, con un alcance deliberadamente MÁS AMPLIO que el que tenía
la reactivación: "aplica a TODOS los profesionales con reserva regular
cuando se llega a esa instancia de mes" — sin mirar deuda ni plan de
pago, a diferencia de lo que reemplaza.

**Parámetro**: "Cantidad de días antes de fin de mes para activar
recordatorios en mensajería" (ej. "si el mes tiene 31 días, el día 26
por defecto 5 me va a cambiar el color de los profesionales grises").
Investigado antes de sumar una columna nueva: `Configuracion.
DiasAntesFinMesRecordatorioGeneral` ya existía en el schema (sembrada
con default 3) desde antes de este pedido, sin ningún lector en todo el
código — quedó así reusada para esto (default subido a 5) en vez de
crear una columna nueva, y sumada por primera vez a la GUI (`app.gui.
pantallas.configuracion`, solapa "Valores y liquidación", junto a "Días
de margen para envío de liquidaciones"). `DiasAntesFinMesRecordatorioPlan`
(el parámetro que leía la reactivación descartada) se dejó tal cual en
el schema en su momento — sin ningún lector nuevo ni viejo, sin armar
una migración para sacarlo.

**Repaso posterior, pedido explícito de la clienta** ("no cumple
función alguna ahora, quitalo"): se sacó de punta a punta —
`schema.sql` (ya no se crea en una base nueva), `seed.py` (fuera del
`INSERT` de valores por defecto) y `_COLUMNAS_ELIMINADAS` en
`migraciones.py` (`ALTER TABLE ... DROP COLUMN` para una base ya
creada que todavía la tenga) — mismo mecanismo ya usado para
`Consultorio.PanelVidrioLuzNatural`/`Edificio.DomicilioLocalidad`/
`Imagen.Localidad`. `DiasAntesFinMesRecordatorioGeneral` (la que sí
lee el recordatorio Bordó) no se tocó.

**Disparador** (`app.negocio.mensajeria._debe_recordar_fin_de_mes`): un
profesional categoría R que ya está en gris (liquidación del período
enviada) + tiene una `ReservaRegular` vigente hoy (`_reserva_regular_
activa`, duplicado del homónimo privado de `app.negocio.panel_control`
— mismo criterio de "no importar símbolos privados entre módulos sin
relación real entre sí", aunque los dos sean de negocio) + faltan ≤ N
días para fin de mes (el parámetro de arriba) + todavía no generó su
recordatorio este período → bordó. Sin reserva regular activa, o ya
generado el recordatorio este período, se queda en gris.

**Transición bordó -> gris**: mismo mecanismo que marrón->amarillo/
celeste->azul (`EstadoMensajeriaPeriodo`, columna nueva
`RecordatorioMensajeriaGenerado`), pero a la inversa — de urgente a
calmo en vez de al revés. Al generar el texto del recordatorio (botón
"Generar texto", igual que cualquier otro color) se llama `marcar_
recordatorio_mensajeria_generado`, y el profesional vuelve a gris por el
resto del período aunque sigan dándose las mismas condiciones (sigue
dentro de la ventana de días, sigue reservando regular) — "una vez que
lo copio... me lo pasa a gris de nuevo y me lo baja", confirmado por la
clienta.

**Mensaje** (`app.negocio.mensajes.mensaje_recordatorio_fin_de_mes`):
modelo final acordado con la clienta en dos vueltas (un primer borrador
propio, que la clienta reescribió con la redacción exacta que quería).
Empieza igual que el resto de los mensajes automáticos ("MENSAJE
AUTOMATICO", el mismo preámbulo literal de `mensaje_situacion_1`/
`mensaje_envio_liquidacion`) más una aclaración de que es informativo y
no hace falta responder. Después, "ESTADO DE CUENTA ACTUAL" con el
`SaldoCuentaActual` del profesional (no el anterior — es un recordatorio
sobre el mes que se está cerrando): en cero ("Saldo en cero, sin
deuda"), a favor del profesional (saldo negativo) o pendiente de
cancelación (saldo positivo) — nunca ambigüo sobre a favor de quién
queda la diferencia. Si queda deudor, suma una línea con la fecha de la
última recogida de sobres (`Configuracion.FechaHoraRecogidaSobres`, el
mismo valor que ya precarga el campo de Pagos al registrar un pago por
sobre — no una fecha nueva, reusada tal cual) como corte de lo ya
contemplado en ese saldo; si nunca se registró un pago por sobre, se
omite la línea entera. Las tres secciones de abajo repiten, casi
textual, las de "Mensaje grupal" (`mensaje_grupal`): "CIERRE DE
RESERVAS" (último día del período, mismo cálculo que ya usa esa
función), "ENVIO DE LIQUIDACIONES" (primer día del mes siguiente) y
"PROXIMOS FERIADOS" (uno por uno, no agrupados en una sola línea como en
"Mensaje grupal" — pedido explícito: "hacer esto con cada feriado o
fecha especial que haya cargada" — se omite la sección entera si no hay
ninguno).

**GUI** (`app/gui/pantallas/mensajeria.py`): bordó se suma a `_ORDEN_
COLOR` (justo antes de gris, mismo criterio de "urgencia decreciente"
que el resto del orden), `_ESTADO_TEXTO`, `_COLOR_FONDO` (`#6D1B2A`,
bordó real) y `_COLORES_CON_CHECK` (mismo criterio que gris: el check
"Enviada" sigue disponible para desmarcarla a mano si hiciera falta
corregir algo) y `COLORES_ENVIADOS` (el filtro "Enviados" también lo
muestra — ya tiene la liquidación enviada, igual que gris/azul). El
botón "Generar texto" de un bordó llama a `mensaje_recordatorio_fin_de_
mes` y dispara la transición a gris en el mismo golpe de clic, mismo
patrón que marrón/celeste.

## Grilla y mensajería: se sacan los atajos rápidos desde celdas libres de la grilla semanal (auditoría #21, decisión consciente)

Hallazgo de la auditoría (#21): la "Grilla semanal" (solapa de "Grilla y
mensajería") no ofrece ningún atajo para cargar una vacación/licencia/
aislada/reserva regular haciendo click directo sobre una celda libre —
hay que ir a la pantalla correspondiente y elegir profesional/fecha/
consultorio a mano. Consultada la clienta sobre si esto era lo que
señalaba el hallazgo: confirmó que sí, y decidió explícitamente dejarlo
como está — "dejalo así". Hallazgo cerrado sin cambio de código, mismo
criterio que otras decisiones ya documentadas en este archivo.

## Mensajes predefinidos: variables disponibles en el campo Mensaje (auditoría #24)

Hallazgo de la auditoría (#24): el campo "Mensaje" del diálogo Nuevo/
Editar no muestra en ningún lado qué variables se pueden usar — la
única pista estaba en la leyenda de "Vista previa", DEBAJO de todo el
`PantallaCRUD`, lejos de donde se escribe el mensaje. Consultada la
clienta ("Mostrame o contame mejor esto, sería para hacer algo similar
a la solapa de Textos del sistema..?"): confirmó que sí, y pidió además
poder INSERTAR las variables con un clic ("como selecciono variables")
y, de paso, sumar variables nuevas a futuro aunque hoy no se usen
("por el día de mañana las necesito no está de más tampoco").

### Mecanismo genérico en `crud_generico.py`

`Campo` suma un parámetro nuevo, `variables: dict[str, str] | None =
None` (nombre de variable sin llaves → descripción), solo con efecto en
`tipo="texto_largo"`. Cuando está presente, `_DialogoRegistro` agrega
una fila debajo del campo con una grilla de 4 columnas de botones
(`_armar_fila_variables`, `_COLUMNAS_BOTONES_VARIABLES = 4` — mismo
criterio de grilla fija que la de días de Llaves/Oferta de
consultorios, para que una lista larga de variables no quede recortada
contra el borde del diálogo), uno por variable: clickearlo inserta
`{nombre}` en el cursor del `QPlainTextEdit` sin pisar lo ya tipeado
(`QPlainTextEdit.insertPlainText`), con la descripción como tooltip del
botón (sin alargar la fila con texto largo). El `QPlainTextEdit` real
sigue siendo lo único que guarda `_DialogoRegistro._entradas[campo.
nombre]` (no un widget contenedor) — así la cadena de foco Enter/Tab, la
validación de campo obligatorio y `valores()` no necesitaron ningún
cambio, siguen operando sobre el mismo widget de siempre.

Queda disponible para cualquier catálogo con un campo `texto_largo`, no
solo para Mensajes predefinidos — hoy es el único que lo usa.

### Variables de Mensajes predefinidos: de 4 a 8

`_VARIABLES_MENSAJE` (`app/gui/pantallas/mensajes_predefinidos.py`) es
el diccionario único que alimenta tanto la fila de botones del campo
Mensaje como la leyenda de "Vista previa" (una sola fuente, no dos
listas a mantener). Además de las 4 que ya existían
(`{apodo}`/`{edificio}`/`{unidad}`/`{consultorio}`), se suman cuatro
más, elegidas por ser datos que esta pantalla ya tiene resueltos en su
propio contexto (sin inventar ninguna fuente nueva):

- `{localidad}`: cierra un hueco ya documentado en este archivo ("Localidad
  no tiene ninguna variable propia todavía... queda ahí por paridad con
  el cuadro de diálogo, listo para el día que haga falta un
  {localidad}") — `_variables_ubicacion` suma un cuarto parámetro
  `id_localidad` (independiente de edificio/unidad/consultorio, mismo
  criterio de "sin cascada" que el resto de los campos de ubicación de
  esta pantalla) y resuelve el nombre de la `Localidad` vinculada al
  mensaje, en blanco si no hay ninguna — mismo criterio de "en blanco si
  no hay nada elegido" que edificio/unidad/consultorio. El selector de
  contexto Localidad (ya existía, sin usarlo para ninguna variable) pasa
  a poder pisar también esta.
- `{nombre}`/`{apellido}`/`{tratamiento}`: del profesional elegido en
  "Dirigido a", mismo origen que `{apodo}` — `_apodo_dirigido_a` se
  reemplaza por `_variables_profesional_dirigido_a` (devuelve las
  cuatro juntas, en blanco las cuatro sin ningún profesional elegido),
  para no repetir la misma consulta a `Profesional` cuatro veces.

Tests nuevos en `tests/test_mensajes_predefinidos.py`:
`test_campo_mensaje_suma_variables_al_diccionario_de_campo` (las 8
quedan en `Campo.variables`), `test_dialogo_suma_un_boton_por_variable_
que_inserta_en_el_cursor` (clic inserta en el cursor sin pisar lo
tipeado, tooltip con la descripción), `test_campos_sin_variables_no_
suman_ningun_boton_extra` (un campo `texto_largo` común, de cualquier
otro catálogo, no se ve afectado), `test_localidad_del_mensaje_
sustituye_en_la_vista_previa`, `test_contexto_localidad_pisa_al_
vinculo_del_mensaje_general`, `test_dirigido_a_sustituye_nombre_
apellido_y_tratamiento`.

## Tercera tanda de correcciones post-v1: Grilla y mensajería

Lista de pedidos puntuales sobre las tres solapas de "Grilla y
mensajería", ya con la clienta usando el sistema instalado — mismo
criterio de la tanda anterior ("no largues la nueva versión hasta que
yo te diga").

### Grilla semanal

- **Scroll horizontal + "Detalle" tapado por la grilla**: investigado a
  fondo (medido con scripts de geometría, el mismo criterio de todo este
  documento) — el mecanismo de scroll horizontal de `self.tabla`
  (`ScrollBarAsNeeded`, correctamente dimensionado, sin que las tablas
  fijas de `activar_filas_y_columnas_fijas()` lo tapen) y la posición de
  "Detalle" respecto de la grilla (sin superposición, en ningún tamaño
  de ventana probado) resultaron correctos en todos los escenarios
  reproducidos. Lo que sí se confirmó, replicando `hoja_estilos()` sin
  ninguna regla propia de `QScrollBar`, es que el scrollbar quedaba a
  merced del estilo nativo de cada instalación — en la plataforma de
  desarrollo (Linux/offscreen) el thumb se pinta en un degradé gris muy
  pálido, casi indistinguible del fondo blanco, aunque funcionalmente
  esté ahí (`isVisible()`, `maximum()` correctos). Se suma una regla de
  `QScrollBar` propia a `estilos.py` (horizontal y vertical, parejo en
  toda la app) con un thumb gris más oscuro y borde negro fino —mismo
  criterio "borde negro fino" que el resto de los controles de esta
  app— para que el scroll se note a simple vista sin depender de qué
  tan buen contraste traiga el tema nativo de turno. De paso,
  `_PanelGrillaSemanal` suma `reservar_alto_scroll_horizontal()` (mismo
  mecanismo ya usado por Oferta de consultorios, la otra pantalla que
  necesita scroll horizontal de forma habitual) como refuerzo — reserva
  de más el alto que ocupa la barra, para que nunca tape la línea
  inferior de la última hora si en algún momento aparece.
- **Líneas de separación de unidad y de la fila "Día de la semana", en
  un color intermedio nuevo**: hasta ahora la grilla solo distinguía dos
  niveles de línea — la fina gris (`#999999`, 1px, la cuadrícula de
  siempre) y la gruesa negra (`#000000`, 3px, exclusiva de los límites
  de DÍA y del marco del bloque de encabezado). Se suma un tercer nivel,
  `_COLOR_LINEA_UNIDAD = "#666666"` a `_GROSOR_MEDIO = 2`px, en el punto
  intermedio pedido por la clienta: las separaciones de UNIDAD (ej. el
  consultorio 7 de un piso contra el consultorio 1 de otro, dentro del
  mismo día) y la línea horizontal que separa la fila "Día de la
  semana" del resto de las filas de encabezado. `_dibujar_bordes_
  gruesos` pasa a reconocer dos sufijos nuevos en el frozenset de
  bordes, `"right_medio"`/`"bottom_medio"` (al lado de los cuatro de
  siempre, sin sufijo = la línea gruesa negra), y `_limites_unidad`
  (nueva, mismo criterio que `_limites_dia` pero comparando `id_unidad`)
  se suma a `_agregar_encabezado_agrupado` (Localidad/Edificio/Unidad —
  cualquier transición de grupo en esas filas que NO sea un límite de
  día cae, por jerarquía, en un límite de unidad), `_agregar_
  encabezado_consultorio` y el loop de datos por hora: en los tres,
  `right_medio` se usa como alternativa a `right` (nunca los dos
  juntos). La fila "Día de la semana" suma `bottom_medio` en todas sus
  celdas (la etiqueta de la izquierda y cada grupo de día) al construir
  esa fila en particular (`fila == primera_fila`).
- **Filtros colapsables (Localidad/Edificio/Unidad), colapso automático
  al elegir un único valor**: pedido explícito, extendido a "todos los
  cuadros similares del sistema" — `_FiltroColapsable` (el widget
  compartido detrás de estos tres filtros en CUALQUIER pantalla que
  embeba `GrillaOperativaWidget`: Reservas, Oferta, Novedades, Grilla
  semanal) suma `_colapsar_si_una_sola_seleccion`, conectada a la misma
  señal `itemSelectionChanged` que ya actualiza el botón-resumen: si
  queda exactamente UN valor tildado (el caso común, un clic simple sin
  Ctrl), colapsa el menú solo. Si queda más de uno (selección múltiple
  con Ctrl+clic en curso), se deja desplegado — colapsarlo en cada clic
  hubiera roto la selección múltiple. Una sola corrección en el widget
  compartido cubre las cuatro pantallas de una.

### Centro de mensajería

- **Orden de código, antes al revés**: `actualizar()` ordenaba, dentro
  de cada color, por código DESCENDENTE (`reverse=True`, con un
  comentario que decía "confirmado por el usuario" de una ronda
  anterior) — la clienta pidió el criterio contrario ("los códigos
  numéricos tienen que estar ordenados en orden ascendente... los
  números están al revés nomás"). Se saca el `reverse=True`: ahora
  ordena ascendente, dentro de cada color.
- **Foco: Tab después de "Mensaje grupal" caía en "Vista previa"**: esta
  solapa nunca había tenido una cadena de foco Enter/Tab propia ("no la
  tenía y sigue sin tenerla", documentado desde que se armó) — Tab
  dependía del orden nativo de Qt, que terminaba cayendo en
  `self.texto_mensaje` (puramente visual, nunca se carga a mano) y,
  sosteniendo Tab ahí, insertaba tabulaciones dentro del mensaje en vez
  de seguir la cadena. Se suma una cadena explícita
  (`instalar_enter_avanza_foco`) con los siete controles reales de la
  columna izquierda (Filtro, Período, los dos checks "Combinar...",
  Copiar mensaje, Actualizar, Mensaje grupal) — a propósito SIN incluir
  `texto_mensaje`: al no tener el filtro instalado, Tab desde "Mensaje
  grupal" (el último de la cadena) se salta ese cuadro por completo y
  vuelve directo a "Filtro".

### Mensajes predefinidos

Investigados a fondo los dos puntos reportados (Tab no avanza desde
"Buscar", y tampoco de "Nuevo" a "Editar"/"Eliminar") con el mismo
criterio de "simular la tecla real, no solo revisar el código" de todo
este documento: reproducido con `QTest.keyClick` tanto contra el panel
aislado como contra el formulario compuesto completo
(`PantallaGrillaYMensajeria`, cambiando de solapa primero, tal como lo
haría la clienta), con y sin texto tipeado en Buscar — en los cuatro
escenarios, la cadena ya instalada por `PantallaCRUD` en modo
`anidado=True` (`[campo_buscar, boton_nuevo, boton_editar, boton_
eliminar]`, con wrap-around de "Eliminar" de vuelta a "Buscar") avanzó
correctamente en los cuatro pasos. No se encontró ningún defecto
reproducible en el código actual — queda documentado por si vuelve a
aparecer en la instalación real, con más detalle de cuándo pasa (recién
abierto el formulario vs. después de cambiar de solapa, por ejemplo)
para poder reproducirlo con precisión.

## Centro de mensajería — batch de pedidos (primera tanda)

Siete pedidos de la clienta sobre esta solapa (`app/gui/pantallas/
mensajeria.py`, negocio en `app/negocio/mensajeria.py`/`mensajes.py`).

### Filtro de visualización arranca en "Todos"

`_FILTRO_DEFAULT` pasa de `"pendientes"` a `"todos"` — reemplaza al
default anterior, mismo criterio simple que otros cambios de default.

### Selector de profesional (filtro visual, antes de Período)

Combo nuevo entre "Filtro de visualización" y "Período": "Todos los
profesionales" por defecto, buscable por código o nombre
(`habilitar_busqueda_profesional`, mismo mecanismo que el resto del
sistema), poblado con `_opciones_profesional(conn, ("R", "A", "X"))`
(reusa el helper de `reservas.py`, cross-import ya establecido —
`placas.py` hace lo mismo). Mismo criterio que "Filtros que solo afectan
la visualización": acota `self._profesionales` en `_listar_filtrados`,
nunca cambia lo que hace un botón. Sumado a la cadena de foco Enter/Tab
justo después del filtro de visualización, y al reset de `reiniciar()`.

### Marrón de R (deuda dentro de tolerancia) se unifica con amarillo

Pedido original: ese marrón pase a verde, "mismo mensaje, todo igual".
Al revisar el impacto (dejaba sin uso el color amarillo, el flag
`MensajePrevioGenerado` y las plantillas de Situación 2/3), la clienta
ajustó la decisión: **amarillo se mantiene como color propio** (pura
diferenciación visual, sin cambiar el tratamiento) en vez de fundirse
también en verde — "en la práctica, al menos por ahora, va a ser lo
mismo que el verde" (mismo mensaje a generar: `mensaje_envio_liquidacion`, ya sea por
botón o por check "Enviada"). `color_profesional` ya no consulta
`MensajePrevioGenerado` para decidir marrón/amarillo — cualquier
`SaldoCuentaAnterior` dentro de la tolerancia es amarillo directo, sin
sub-estado.

El flag `MensajePrevioGenerado` (schema), la función `marcar_mensaje_
previo_generado`, y los mensajes `mensaje_situacion_2`/`mensaje_
situacion_3` (negocio) se dejaron DEFINIDOS pero sin ningún llamador
desde la pantalla — la clienta avisó que "luego seguramente tocamos los
mensajes predefinidos" sobre este punto, así que no se borra nada
todavía (decisión explícita, no descuido: evita tener que re-crear estas
piezas si la retoma pronto).

### Marrón pasa a categoría X con deuda (nuevo, reemplaza el uso anterior)

Marrón, liberado por el punto anterior, se reutiliza para profesionales
categoría X (dejaron el espacio) con `SaldoCuentaAnterior > 0` — **sin
aplicar la tolerancia** (confirmado explícitamente: cualquier deuda
cuenta, por chica que sea, ya que no van a volver a reservar). Un X sin
deuda sigue sin participar del Centro de mensajería (`color_profesional`
devuelve `None`).

Posición en la grilla (`_ORDEN_COLOR`): marrón pasa de ser el PRIMER
color a ser el ÚLTIMO antes de gris — pedido explícito ("que sea el
último color antes de los grises"). Dentro del grupo gris en particular,
los grises de categoría X quedan DESPUÉS de los grises de siempre (R/A):
un tercer `.sort()` (además de código y color, mismo truco de sorts
estables encadenados) con la clave "es gris de categoría X" empuja esas
filas al final de la tabla entera — como gris ya es el último color, eso
coincide exactamente con "al final de ESE grupo" sin tocar el resto del
orden.

Mensaje nuevo (texto exacto pedido por la clienta, variables `{saldo}`/
`{nombre_espacio}`): `mensaje_recordatorio_deuda_profesional_x`
(`app/negocio/mensajes.py`, plantilla editable en "Textos del sistema",
clave `mensaje_recordatorio_deuda_profesional_x`). Usa `_moneda` del
mismo módulo (formato DC-03: "$1.234", sin espacio ni decimales) — SIN
agregar un "$" literal en la plantilla antes de `{saldo}`, mismo
criterio que todos los demás mensajes de este módulo (la plantilla que
pasó la clienta tenía "$ {saldo}" a mano, pero duplicaría el signo).

Botón "Generar texto" sobre un X (marrón o gris): copia el mensaje al
portapapeles y llama a `marcar_recordatorio_deuda_x_generado` (guarda
`Profesional.FechaUltimoRecordatorioDeudaX`, directo en `Profesional` y
no en `EstadoMensajeriaPeriodo` — un X ya no tiene período operativo
propio). Pasados `DiasRecordatorioProfesionalXDejoEspacio` días desde
esa fecha (parámetro nuevo en Configuración general / Valores y
liquidación, por defecto 30), `color_profesional` vuelve a marrón solo —
sin ningún refresco manual de por medio, se recalcula en cada
`actualizar()`. El check "Enviada" (columna propia) queda deshabilitado
para categoría X sin importar el color (marrón o gris): no hay
liquidación que marcar, a diferencia de R/A.

Tests nuevos: `tests/test_mensajeria_negocio.py` (color por deuda,
transición marrón->gris->marrón con `_fijar_fecha`), `tests/test_
mensajes.py` (mensaje nuevo, rechaza categoría distinta de X), `tests/
test_gui_mensajeria.py` (aparece/no aparece según deuda, botón, check
deshabilitado, orden dentro de gris, selector de profesional), `tests/
test_plantillas_texto.py` (conteo de claves +1).

## Mensajes de situaciones de profesionales (DC-03, Reservas aisladas)

Pedido de la clienta, tres partes sobre el mensaje "DETALLE RESERVA
{MES}" (DC-03, `app.negocio.mensajes.mensaje_detalle_reserva_aislada`)
y la solapa "Reservas aisladas":

1. **Bug real reportado**: parada en el período actual, con una hora
   aislada ya confirmada ese mes, agendarle otra al mismo profesional
   para el mes siguiente copiaba al portapapeles un mensaje que mostraba
   SOLO la reserva nueva — el detalle del mes en curso desaparecía por
   completo. A diferencia de generar el mismo mensaje a mano desde el
   Centro de mensajería (que sí mostraba las dos: la del mes en curso
   arriba, la del mes siguiente bajo "RESERVAS POSTERIORES"), porque
   `_PanelReservasAisladas._copiar_mensaje_detalle`/`_PanelReserva
   Extraordinaria._copiar_mensaje_detalle` (`app/gui/pantallas/
   reservas.py`) llamaban a `mensaje_detalle_reserva_aislada` con
   `periodo=fecha[:7]` (el mes DE LA RESERVA recién cargada) en vez de
   `periodo_actual(self.conn)` (el mes de HOY, mismo criterio que ya
   usaba el Centro de mensajería) — esa función solo arma "del mes" (el
   período consultado) y "posteriores" (estrictamente posterior), así
   que la reserva del mes en curso no encajaba en ninguna de las dos
   listas al consultar con el período de la reserva nueva, más adelante
   en el tiempo. Corregido en ambos métodos (ya no reciben el parámetro
   `fecha`, innecesario). Test de regresión: `tests/test_gui_reservas.py
   ::test_crear_reserva_aislada_de_un_mes_posterior_no_pierde_el_detalle_
   del_mes_en_curso`.

2. **Alerta de éxito**: al confirmar una reserva desde "Reservas
   aisladas" sin advertencias, ahora muestra "Reserva asignada con
   éxito." (antes no mostraba nada en ese caso) — mismo criterio "EN
   GENERAL" que el resto del sistema (alerta de éxito aunque no haya
   nada puntual que avisar). Puntual de esta solapa (la clienta la
   llama "proceso de asignación de horas aisladas"); "Reserva
   extraordinaria" no se tocó.

3. **Dirección del edificio arriba del mensaje**: pedido "que tengan
   siempre la dirección a mano" — se agrega, debajo del nombre del
   profesional, una línea "Edificio {nombre}: {Domicilio}, {Localidad}"
   por cada edificio distinto que aparezca en el mensaje (reservas del
   mes + posteriores). Regla propia de ESTE mensaje únicamente (acotada
   a pedido explícito de la clienta — "por ahora solo trabajamos textos
   para pegar al WhatsApp Web por detalle de horas aisladas", no es la
   "regla del edificio" general del resto del sistema, que sigue
   existiendo en `_incluir_edificio_efectivo` para los demás mensajes
   que puedan necesitarla más adelante):
   - La decisión mira solo cuántos edificios DISTINTOS aparecen EN ESTE
     MENSAJE (`edificios_mencionados`), no cuántos haya en todo el
     sistema ni las llaves del profesional.
   - Con más de un edificio en el mensaje: la línea de arriba aparece
     una vez por edificio Y además se sigue aclarando "- Edificio
     {nombre}" en la línea de cada reserva (para que el profesional no
     confunda a qué edificio corresponde cada unidad).
   - Con un solo edificio en el mensaje: la línea de arriba aparece una
     vez, pero se OMITE la aclaración en la línea de cada reserva — ya
     quedó dicho sin ambigüedad posible, repetirlo sería redundante.
   - El parámetro `incluir_edificio` (default `True`) sigue funcionando
     como apagado total si se pasa en `False` explícitamente (ningún
     llamador real lo hace hoy).
   - La línea de depósito/reintegro de llave NO sigue esta regla nueva
     — sigue con la "regla del edificio" general de siempre
     (`_incluir_edificio_efectivo`), porque el pedido de la clienta fue
     puntual sobre "el texto de la reserva" y esa línea puede aparecer
     sin ninguna reserva en el mensaje.

   Tests en `tests/test_mensajes.py` (reemplazan a los que probaban la
   vieja regla general para este mensaje puntual):
   `test_detalle_aislada_un_solo_edificio_en_el_mensaje_no_repite_la_
   mencion`, `test_detalle_aislada_un_edificio_en_el_mensaje_aunque_el_
   sistema_tenga_mas`, `test_detalle_aislada_sin_llaves_con_un_edificio_
   en_el_mensaje_lo_menciona`, `test_detalle_aislada_con_mas_de_un_
   edificio_en_el_mensaje_los_menciona_arriba_y_en_cada_linea`,
   `test_detalle_aislada_incluir_edificio_false_suprime_todo`,
   `test_detalle_aislada_un_edificio_en_dos_meses_distintos_no_repite_
   la_mencion` (este último reproduce el ejemplo exacto que dio la
   clienta: una reserva de noviembre y otra de diciembre, mismo único
   edificio, sin repetir la mención).

La clienta abrió el hilo mencionando también "archivos PDF varios, como
liquidaciones, disponibilidad y oferta" — no llegó a pedir nada concreto
sobre eso en este hilo.

## Grilla semanal: leyenda al panel de Filtros, sin necesidad de escrolear (hilo nuevo, nov-2026)

Pedido explícito de la clienta: "vamos a buscar que no sea falta
escrolear. Las referencias ponelas de a una por fila abajo de los
filtros, con el mismo título... tendrían que entrar bien las 8
referencias de regulares y las 6 de aisladas... el cuadro de detalle de
al lado estiralo para abajo y que termine abajo de todo donde termina la
parte visible de la solapa".

`_PanelGrillaSemanal` (`app/gui/pantallas/grilla_operativa.py`) tenía
"Referencias de colores" como un `LeyendaColores()` SUELTO, a 2 columnas,
debajo de la grilla completa (mismo criterio que "Vista rápida" en su
momento) — eso le sumaba un bloque entero de alto extra al final del
contenido, siendo la causa de que, con la cantidad de horarios configurada
hoy (8 a 22hs, 30min), el contenido ya no entrara sin escrolear.

Se reemplaza por `GrillaOperativaWidget.mostrar_leyenda_colores()` — el
mismo mecanismo que ya usan Reservas/Oferta de consultorios para mostrar
la leyenda DENTRO del panel de Filtros, debajo de "Profesional" (ya a una
sola columna, "una por fila", por default). Se ensancha el panel de
Filtros (`GrillaOperativaWidget.fijar_ancho_panel_filtros`, nuevo —
`setFixedWidth` en vez del `setMaximumWidth` de `agrandar_panel_filtros`:
acá interesa el ancho REAL, no solo un tope, para que el cálculo de
`fijar_ancho_etiqueta_leyenda` no quede corto y recorte texto) en vez de
achicar mucho la letra como en Reservas (panel angosto ahí) — con 320px
de ancho y la letra apenas reducida (11px), las 8 referencias de
Regulares y las 6 de Aisladas entran sin apelmazarse, confirmado
calculando el alto real necesario de cada etiqueta wrapeada
(`QFontMetrics.boundingRect`) contra el ancho real renderizado y
verificando que siempre quede por debajo del alto reservado.

Para que ni el panel de Filtros (con la leyenda ya adentro) ni la columna
de la grilla necesiten escrolear: `_PanelGrillaSemanal._ajustar_alto`
(llamado desde `showEvent`, con el mismo patrón `QTimer.singleShot(0,
...)` ya usado en Reservas regulares para esperar a que Qt termine de
resolver el layout real) mide el alto visible de `self._scroll.viewport()`
(la parte de la solapa que realmente se ve) y se lo fija, con
`GrillaOperativaWidget.limitar_alto_grilla` + `setFixedHeight`, al
widget de la grilla completo (filtros + grid, un único `QHBoxLayout`) —
las dos columnas reciben ese mismo alto del layout y lo reparten solas
con su `addStretch()`/`dar_stretch_a_detalle()` ya puesto, sin que este
método tenga que repartir nada a mano. `GrillaOperativaWidget.dar_
stretch_a_detalle()` (ya existía, pensado para Reservas regulares) hace
que el cuadro "Detalle" (no la grilla) absorba el alto de sobra de su
columna, así que termina justo donde termina la parte visible de la
solapa — igual que el panel de Filtros, que llega ahí solo con su
`addStretch()` nativo. El `QScrollArea` que envuelve toda la solapa
(agregado en una ronda anterior, punto 86, para el caso de que algún día
se configuren más horarios de los que entran) se mantiene para ese caso
límite — con la configuración de hoy, simplemente no llega a necesitarse
en la práctica.

Confirmado con un script de geometría (offscreen, con datos reales de
catálogo — Localidad/Edificio/Unidad/2 Consultorios): la grilla completa
termina exactamente del mismo alto que el viewport visible
(`scrollbar().maximum() == 0`) tanto en modo Regular como Aislada, y
vuelve a necesitar scroll correctamente si la ventana se achica (caso
límite, sigue andando).

Test actualizado: `test_cambiar_modo_de_visualizacion_oculta_la_leyenda_
anterior` (`tests/test_gui_pantalla_grilla_operativa.py`) ahora lee la
leyenda desde `panel.grilla._leyenda_colores` (donde vive ahora) en vez
de `panel._leyenda` (atributo que dejó de existir). Nuevo método en
`app/gui/widgets/grilla_operativa.py`: `GrillaOperativaWidget.
fijar_ancho_panel_filtros` (opt-in, el resto de los usos de esta grilla
compartida siguen con `agrandar_panel_filtros`, sin cambios).

## Centro de mensajería: "Saldo anterior"/"Saldo actual" +1/3, el resto para "Profesional" (nov-2026)

Pedido explícito de la clienta: "Dale un tercio mas de ancho a las
columnas 'Saldo anterior' y 'Saldo actual'. Luego el ancho que falte
para cubrir la pantalla dáselo a la columna 'Profesional'" — a
diferencia del reparto "mitad a una, mitad al resto" de otras pantallas
(Gestor de archivos, Listas editables), acá son DOS columnas con un
incremento FIJO (natural + 1/3) y una TERCERA que se lleva el sobrante
que sobre después de eso — no participan del reparto ni "Código" ni
"Estado" ni "Enviada" ni la columna del botón.

`_PanelCentroMensajeria._ajustar_columnas` (`app/gui/pantallas/
mensajeria.py`), llamada desde `actualizar()` en vez del `resizeColumnsToContents()`
suelto que tenía antes: `resizeColumnsToContents()` + `ancho + ancho //
3` en `_COLUMNA_SALDO_ANTERIOR`/`_COLUMNA_SALDO_ACTUAL`, después el
sobrante completo (`viewport().width()` menos la suma de todas las
columnas ya ajustadas) para `_COLUMNA_PROFESIONAL`. Mismo patrón de
`_TablaConAnchoDinamico` (duplicado en este módulo, no importado de
`imagenes.py`/`crud_generico.py` — mismo criterio de "no centralizar
entre módulos" del resto del sistema) para recalcular en cada resize,
no solo al refrescar los datos.

Test nuevo: `tests/test_gui_mensajeria.py::
test_saldo_anterior_y_actual_crecen_un_tercio_y_profesional_se_lleva_
el_resto` (confirma la fórmula exacta contra el ancho natural puro, y
que la suma de columnas no deja sobrante sin usar).

## Mensajes predefinidos: diálogo Nuevo al doble, novena variable, ajustes de tabla (nov-2026)

Pedido explícito de la clienta, tres partes:

1. **Diálogo "Nuevo"/"Editar" al doble de ancho y de alto**, arrancando
   más arriba en pantalla y centrado horizontalmente, "para que se vea
   completo al abrir". `PantallaCRUD` suma `multiplicador_tamano_
   dialogo: float = 1.0` (constructor) → `_DialogoRegistro(...,
   multiplicador_tamano=...)`: el tamaño ya calculado por la fórmula de
   siempre (`max(480, min(sizeHint+32, 900))` x `min(60+40*campos,
   640)`) se multiplica por este factor, así que un formulario con más
   campos sigue creciendo según su contenido, solo que ahora al doble —
   no un tamaño fijo propio. Con `multiplicador_tamano != 1.0` además
   se reposiciona a mano (`move`, no el `exec()` default de Qt): `_
   DialogoRegistro` no recibe `parent` en ningún llamador de este
   sistema, así que Qt no lo centra solo — se calcula contra
   `QGuiApplication.primaryScreen().availableGeometry()`, centrado en X,
   cerca del techo en Y (un décimo del alto disponible, no la mitad —
   si no, quedaría más abajo de lo pedido). `1.0` (default) no cambia
   nada en el resto de los ~14 catálogos genéricos.

2. **Novena variable `{nombre_espacio}`** (`Configuracion.NombreEspacio`,
   mismo criterio que `app.negocio.mensajes`/`plantillas_texto`,
   duplicado acá sin relación de dependencia) sumada a `_VARIABLES_
   MENSAJE` y resuelta en `_actualizar_vista_previa`. Con 9 variables,
   la grilla de botones del diálogo pasa de 4 a 3 columnas
   (`_DialogoRegistro._COLUMNAS_BOTONES_VARIABLES`, constante
   compartida de `crud_generico.py`) — "ahora que son 9 variables
   ponelas en tres filas de tres botones": da exactamente 3x3. Como
   solo Mensajes predefinidos usa `Campo.variables` hoy, este cambio no
   afecta a ningún otro catálogo todavía.

3. **Ajustes de la tabla**: "Categoría"/"Descripción" al ancho natural
   más un tercio (`Campo.tercio_extra`, nuevo en `crud_generico.py` —
   mismo criterio que ya usa `mensajeria._PanelCentroMensajeria.
   _ajustar_columnas` para "Saldo anterior"/"Saldo actual", generalizado
   acá al `Campo` genérico); "Consultorio" pasa a titularse "Consul" y,
   junto con "Activo", al ancho mínimo que necesita su propio título de
   encabezado (`Campo.ancho_minimo_etiqueta`, nuevo — equivalente al
   `columnas_minimas` de `imagenes._ajustar_columnas`, pero como
   override DURO al ancho del título en vez de `max(natural, título)`:
   acá el contenido real de "Consul" suele ser más largo que su propio
   título, así que un `max` no lo habría achicado), ambas además
   centradas (`Campo.centrado`, ya existía). "Mensaje" pasa a titularse
   "Texto" y a `columna_flexible` (ya existía, ronda de Condiciones y
   normas): se achica a lo que sobre para que la tabla entera entre en
   el ancho de pantalla, con "Activo" como última columna visible.
   `ancho_minimo_etiqueta`/`tercio_extra` quedan excluidas del reparto
   de `columna_prioritaria` (mismo criterio que `ancho_fijo`) — ya
   tienen su propio ancho fijado por otro camino.

   Se evaluó forzar `ScrollBarAlwaysOff` en la tabla de `PantallaCRUD`
   cuando usa `columna_prioritaria`/`columna_flexible` (mismo criterio
   que imagenes.py/mensajeria.py) pero se descartó: `columna_flexible`
   tiene un piso (`_ANCHO_MINIMO_COLUMNA_FLEXIBLE`) para no degenerar a
   0 en una ventana angosta o con muchas columnas fijas (ej. Campos
   libres activados) — si ese piso llega a dejar la tabla más ancha que
   la pantalla, mejor que la barra aparezca sola (como siempre) a que
   esas columnas queden inaccesibles sin aviso. Confirmado con un
   catálogo de prueba de 11 columnas en una ventana angosta: sin la
   barra, "Campo libre 3" quedaba recortado contra el borde sin forma
   de llegar a verlo.

Tests nuevos en `tests/test_mensajes_predefinidos.py`:
`test_dialogo_nuevo_tiene_9_variables_en_grilla_de_3x3`,
`test_vista_previa_sustituye_nombre_espacio`,
`test_dialogo_nuevo_queda_al_doble_de_tamano_y_centrado_arriba`,
`test_tabla_categoria_y_descripcion_crecen_consul_y_activo_al_minimo`.

## Mensajes predefinidos: alto del diálogo -30%, multiplicador independiente del ancho (nov-2026)

Pedido explícito de la clienta, sobre el mismo diálogo que ya había
pedido al doble (arriba): "reducí el alto del cuadro de diálogo que se
abre cuando pongo 'Nuevo' o 'Editar' un 30% y mantenelo centrado en
pantalla al abrir" — SIN tocar el ancho (sigue al doble, ya aprobado).
`PantallaCRUD`/`_DialogoRegistro` (`crud_generico.py`) tenían un solo
`multiplicador_tamano` aplicado por igual a ancho y alto — no alcanzaba
para escalarlos distinto. Se separa en dos parámetros independientes:
`multiplicador_tamano_dialogo` (ancho, nombre sin cambios) y
`multiplicador_alto_dialogo` (nuevo, `None` por default — reusa el de
ancho si no se pasa, así que cualquier catálogo que solo use el
primero sigue exactamente igual). `_DialogoRegistro.__init__` pasa de
un solo `multiplicador_tamano: float` a `multiplicador_ancho`/
`multiplicador_alto`, cada uno aplicado por separado en el `resize()`.

Mensajes predefinidos pasa a `multiplicador_tamano_dialogo=2.0,
multiplicador_alto_dialogo=1.4` (2.0 * (1 - 0.30) = 1.4) — el ancho
queda igual que antes, el alto un 30% más chico que el doble que tenía.
El centrado (`move()`, misma lógica de siempre) sigue disparándose si
CUALQUIERA de los dos multiplicadores es distinto de 1.0.

`test_dialogo_nuevo_queda_al_doble_de_tamano_y_centrado_arriba` pasa a
`test_dialogo_nuevo_queda_al_doble_de_ancho_y_un_40_porciento_mas_alto_
centrado_arriba` (ancho x2, alto x1.4, en vez de los dos x2) — nuevo
test `test_pantalla_mensajes_predefinidos_usa_el_mismo_ancho_y_el_
alto_reducido` confirma que `_PanelMensajesPredefinidos` arma su
`PantallaCRUD` con esos dos valores reales, no solo que `_DialogoRegistro`
soporta multiplicadores independientes. Suite de `test_mensajes_
predefinidos.py`: 31 passed. Confirmado además sin regresiones en
`test_catalogos.py`/`test_crud_basico.py`/`test_crud_generico.py` (113
passed) — ningún otro catálogo pasa `multiplicador_alto_dialogo`, así
que todos siguen con el comportamiento de siempre (ancho = alto).

## Mensajes predefinidos: variable nueva, combo Categoría, rename en cascada, filtros y tabla (nov-2026)

Pedido explícito de la clienta, varios puntos sobre esta misma pantalla
en la misma ronda:

**Variable {nombre_administrador_principal} (grilla 2x5).** Pedido:
"Agregame {Nombre administrador principal} como variable, pone 2 filas
de 5 botones". De dónde sale el valor — aclarado por la clienta tras
preguntarle, porque no hay ningún campo así hoy (`Usuario` solo tiene
un nombre de LOGIN, no el nombre real de una persona, y puede haber
varios usuarios Administrador): "Base de datos/Responsables, de esa
solapa el Nombre del responsable que está agendado como 'Administrador
principal' con campo 'Contacto principal' seteado en 'Sí'". Nueva
`_nombre_administrador_principal(conn)`: `SELECT Nombre FROM
Responsable WHERE Rol = 'Administrador principal' AND
EsContactoPrincipal = 1 AND Activo = 1 LIMIT 1` — en blanco si no hay
ninguno así. Distinto del "{contacto}" que ya arma el PDF de Valores
vigentes (`app.pdf.valores_pdf._sustituciones_detalles_
complementarios`): ese filtra solo por `EsContactoPrincipal`/`AptoPDF`
(sin mirar `Rol`) y arma "Nombre - Celular - Email"; acá es solo el
nombre, filtrado además por `Rol`. `_DialogoRegistro._COLUMNAS_
BOTONES_VARIABLES` pasa de 3 a 5 (10 variables ahora, 2x5 en vez de
3x3).

**Bug real: combo "Categoría" no ofrecía una categoría ya en uso.**
"Ya habiendo una cargada si despliego la cascada me tendría que
ofrecer como opción esa categoría, tengo una pero pincho ahí y no
aparece nada." Categoría es un catálogo ABIERTO (la clienta puede
tipear una categoría nueva directo en un mensaje, sin pasar por "Listas
editables") — pero el combo del diálogo usaba directo
`opciones_lista("CategoriaMensaje")`, que solo trae lo cargado en ESE
catálogo, nunca lo que esté en uso de verdad en algún `MensajePredefinido`.
Nueva `_opciones_categoria_mensaje(conn)`: une lo de Listas editables
con las categorías realmente en uso (`DISTINCT Categoria` de
`MensajePredefinido`, mismo criterio que ya usa `_refrescar_categorias`
para el filtro de arriba) — reemplaza el `opciones=` del campo
"Categoria".

**Renombrar una categoría afecta a todos los mensajes que la
compartían.** "En el hipotético caso de que quiero editar una categoría
cargada dentro de un registro, por ejemplo algo que tenía como 'Saludo'
ponerlo como 'Saludo inicial', a todos los items que tienen la
categoría 'Saludo' afecta el mismo cambio." Nuevo `_cascada_renombrar_
categoria(registro, valores)`, conectado como `al_actualizar` de
`self.crud` (hook ya existente en `PantallaCRUD`, corre DESPUÉS de que
`_editar` ya guardó el registro editado): si `Categoria` cambió (y la
anterior no estaba vacía, y la nueva tampoco), actualiza TODOS los
demás `MensajePredefinido` que todavía tenían la categoría vieja a la
nueva — sin tocar el propio registro ya editado ni "vaciar" otros si la
categoría nueva queda en blanco.

**Columna de filtros al mínimo, sin cortar "Dirigido a".** "Reducí al
mínimo la columna de los filtros para que no quede ninguna etiqueta o
elemnto cortado." Investigado: `panel_extra_superior_izquierda`
(`panel_superior`) no tenía ancho fijo propio — quedaba librado al
`sizeHint()` natural de Qt de cada combo, que para los NO editables
(Localidad/Edificio/Unidad/Consultorio de contexto, filtro Categoría)
sí refleja el ítem más largo cargado, pero NO para "Dirigido a"
(`habilitar_busqueda_profesional` lo vuelve editable — el `sizeHint()`
de un combo editable sale del `QLineEdit` interno, un valor genérico
que no crece con el nombre de profesional más largo cargado). Si
"Dirigido a" terminaba siendo el más ancho de los seis combos (posible
con nombres/tratamientos largos y edificios/unidades cortos), el resto
no lo salvaba y el nombre elegido quedaba cortado dentro del combo
cerrado. Nueva `_ancho_necesario_combo(combo)`: mide con `QFontMetrics`
el texto real de CADA ítem cargado (`itemText(i)`, no `sizeHint()`) —
funciona igual para un combo editable o uno normal, porque lee el
modelo directo. El máximo de los seis combos + el botón "Copiar
mensaje" fija `panel_superior.setFixedWidth(...)` — ancho real mínimo,
sin cortar nada, sin sobrar tampoco.

**Anchos de tabla, segunda ronda (desestima la primera).** Con datos
reales cargados, "Categoría"/"Descripción" (+1/3 de ancho, primera
ronda) quedaban demasiado anchas, y "Consul" (antes al mínimo de su
etiqueta) resultó ser una de las columnas CON MÁS contenido real —
`_opciones_consultorio_o_general` arma la etiqueta completa
"Edificio — Unidad — Consultorio N", no solo el número. Pedido: "Dale
'Consul' el mismo ancho que localidad, edificio y unidad [en vez de al
mínimo de su etiqueta]; reducí 'Categoría'/'Descripción', que
'Descripción' quede un poco más ancha." Se saca `tercio_extra=True` de
Categoria/Descripcion y `ancho_minimo_etiqueta=True` de IdConsultorio
— las tres vuelven al mismo mecanismo natural (contenido + padding) que
ya usan Localidad/Edificio/Unidad, sin ningún caso especial. "Descripción"
queda más ancha que "Categoría" sola, por contenido real (una frase
vs. una palabra), sin necesitar ningún multiplicador extra. "Activo"
sigue al mínimo de su etiqueta (no fue parte de este pedido).
`columna_flexible="Mensaje"` sigue absorbiendo el resto para que la
tabla entera entre en pantalla sin scroll horizontal — con las dos
columnas más angostas ahora, sobra más margen que antes, nunca menos.

Tests nuevos/actualizados en `tests/test_mensajes_predefinidos.py`:
`test_vista_previa_sustituye_nombre_administrador_principal`,
`test_vista_previa_sin_administrador_principal_configurado_queda_en_
blanco`, `test_dialogo_nuevo_tiene_10_variables_en_grilla_de_2x5`
(reemplaza la de 9/3x3), `test_opciones_categoria_incluye_categorias_
en_uso_no_registradas_en_listas_editables`, `test_dialogo_nuevo_ofrece_
en_la_cascada_una_categoria_ya_en_uso`, `test_editar_categoria_de_un_
mensaje_renombra_todos_los_que_la_compartian`, `test_editar_categoria_
sin_cambiarla_no_toca_a_nadie_mas`, `test_columna_de_filtros_queda_
fija_al_minimo_sin_cortar_dirigido_a`, `test_tabla_categoria_y_
descripcion_al_ancho_natural_consul_como_localidad` (reemplaza la del
+1/3). Suite completa: 38 passed.

## Mensajes predefinidos: variables de depósito/promedio de llaves + orden por Categoría/Descripción + F5 reinicia los 5 selectores de contexto

Tres pedidos puntuales de la clienta:

- Tres variables nuevas, con el mismo criterio de redondeo:
  `{promedio_valor_llave_edificio}`/`{promedio_valor_llave_unidad}`
  (promedio del `ValorDepositoActual` de las llaves ACTIVAS de ese
  Tipo, "redondeando para arriba en múltiplos de 100 sin centavos") y
  `{deposito_juego_llaves}` (suma de los dos anteriores — "es el valor
  de la única del edificio mas el promedio del valor de las llaves de
  las unidades"). `promedio_valor_llave`/`_promedio_redondeado_arriba`/
  `deposito_juego_llaves` nuevas en `app/negocio/llaves.py`; alcance
  GLOBAL de todo el espacio, sin distinguir localidad/edificio puntual
  (mismo criterio que `nombre_espacio`/`nombre_administrador_
  principal`, las otras variables fijas de esta pantalla). Formato de
  texto (`$14.000`, sin espacio ni decimales) vía `_moneda_mensaje`
  nueva en `app/gui/pantallas/mensajes_predefinidos.py` — duplica a
  propósito `app.negocio.mensajes._moneda` (privada, sin relación de
  dependencia entre los dos módulos, mismo criterio que `_nombre_
  espacio`/`_nombre_administrador_principal` ya duplicadas ahí), NO
  `app.negocio.formato.formatear_moneda` (que usa "$ " con espacio y
  decimales, formato de tabla/PDF, no de mensaje de texto). La grilla
  de botones de variables (`_armar_fila_variables`, `crud_generico.py`)
  ya era genérica en 5 columnas fijas — con las 13 variables totales
  pasa sola a 3 filas (2 de 5 + una de 3), sin tocar ese mecanismo.
- "Los mensajes predefinidos que estén ordenados por categoría primero,
  y luego por descripción": el orden de FILAS por defecto (sin ningún
  click en un encabezado) dejaba de ser el de inserción/rowid de
  `self.repositorio.listar()`. Se envuelve esa instancia en
  `_armar_ui` (mismo criterio ya usado ahí para envolver `self.crud.
  actualizar`): `self.crud.repositorio.listar` pasa a ordenar siempre
  por `(Categoria, Descripcion)` antes de que `PantallaCRUD.actualizar`
  haga lo suyo — `sorted` es estable, así que un click en otra columna
  (`OrdenTabla`) sigue funcionando normal, este orden de base solo
  cambia el desempate entre filas iguales en esa columna.
- "F5 refresca a valores iniciales": `reiniciar()` solo tocaba el
  filtro de Categoría y la tabla — ahora también resetea los cinco
  selectores de contexto (Dirigido a, Localidad/Edificio/Unidad/
  Consultorio) a su valor "En general"/"Nadie en particular" (índice 0).
  Alertas de éxito ("toda la solapa"): confirmado que Nuevo/Editar/
  Eliminar YA las mostraban (mecanismo genérico de `PantallaCRUD`, sin
  ninguna supresión en esta pantalla) — "Copiar mensaje" se deja sin
  alerta, mismo criterio que TODO el resto del sistema para una copia
  al portapapeles (Centro de mensajería, Reservas: ningún botón
  "Copiar"/"Generar texto" muestra cartel).

Tests: `tests/test_llaves.py` (+5: promedio de una sola llave, redondeo
con valores distintos, sin ninguna llave, ignora inactivas, suma de
los dos promedios). `tests/test_mensajes_predefinidos.py` (+7: las tres
variables nuevas sustituidas en la vista previa incluido el redondeo y
el filtro de inactivas, orden por defecto Categoría+Descripción, F5
resetea los cinco selectores; 2 tests preexistentes actualizados de
10 a 13 variables totales, y la grilla de 2x5 a 3 filas de 5 columnas).
Suite conjunta de `test_llaves.py`/`test_mensajes_predefinidos.py`/
`test_gui_control_pagos.py`/`test_gui_panel_control.py`/`test_panel_
control.py`/`test_profesionales.py`/`test_mensajes.py`/`test_
balance.py`: 399 passed, 1 failed — el fallo es el ya documentado de
calibración de fuentes del sandbox en Profesionales (ver CLAUDE.md,
"Fallos conocidos del sandbox/contenedor"), ajeno a esta ronda.
pyflakes limpio en los seis archivos de app/ tocados (`app/gui/
pantallas/control_pagos.py`, `app/gui/pantallas/panel_control.py`,
`app/gui/crud_generico.py`, `app/gui/pantallas/profesionales.py`,
`app/negocio/llaves.py`, `app/gui/pantallas/mensajes_predefinidos.py`)
y los cuatro de test.

## Centro de mensajería: bordó primero en el orden, sin condición de reserva regular activa, y reenvío manual sin perder el tipo de mensaje

Tres pedidos de la clienta sobre el mismo color, entregados en tres
mensajes consecutivos que hay que leer en conjunto (los últimos
corrigen/afinan a los primeros):

> 1. "Solapa 'Centro de mensajería' * Los profesionales que se ponen en
>    bordó, el recordatorio cercano a fin de mes, que se pongan arriba
>    de todo, luego al cliquear el check que se bajen a gris"
> 2. "Perdón, no al tocar el check, sino al generar el mensaje que se
>    bajen a gris, no a verde" (corrección al punto 1: el disparador no
>    es el check de "Enviada", es el botón "Generar texto")
> 3. "Y también veo profesionales categoría R que estaban en gris y no
>    en bordó, la idea es que se active el recordatorio en bordó para
>    todos los profesionales de esa categoría."
> 4. (misma ronda) "Y una vez que se genera el texto, cuando pasa de
>    bordó a gris, que sea el mensaje en bordó (actualizado con los
>    nuevos saldos si hace falta) que se vuelva a generar, no el
>    mensaje de gris. Si esto genera algún conflicto, el tipo de mensaje
>    digo, que siga en bordó, pero que el profesional que se pincha en
>    generar mensaje que baje en la tabla y quede luego de los azules
>    de las horas aisladas." (la clienta ofrece una alternativa de
>    respaldo — reordenar en vez de cambiar el mensaje — solo por si la
>    primera generaba algún problema; no hizo falta, ver abajo)

### Orden: bordó primero de todos (punto 1)

`_ORDEN_COLOR` (`app/gui/pantallas/mensajeria.py`) pasa "bordo" al
primer lugar de la tupla (antes estaba sobre el final, cerca de
marrón/gris) — el recordatorio de fin de mes es urgente y tiene que
verse antes que cualquier otro color.

### Investigado antes de tocar nada: el botón "Generar texto" ya bajaba a gris correctamente (punto 2)

El punto 2 corrige una primera implementación de este mismo pedido:
arranqué asumiendo que el disparador era el check "Enviada" (como
decía el mensaje original) y armé un caso especial ahí — la clienta
interrumpió para aclarar que el disparador real es el botón "Generar
texto", no el check. Se revirtió ese caso especial antes de que
llegara a tocar ningún test ni a comitearse.

Investigado con un script offscreen que clickea el botón real
"Generar texto" de un profesional bordó: ya bajaba a gris
correctamente, sin ningún cambio de código (`_texto_para_boton`, rama
`bordo`, ya llamaba a `marcar_recordatorio_mensajeria_generado` tras
armar el mensaje). Confirmado además por prueba estructural: en
`color_profesional`, una vez que `EstadoEnvio == "Enviada"` para R, la
función devuelve bordó o gris DENTRO de ese mismo bloque — nunca puede
caer al chequeo de "verde" más abajo, así que un salto a verde desde
bordó (lo que la clienta decía NO querer) era estructuralmente
imposible con este código. No hacía falta tocar nada acá — el bug real
que la clienta estaba viendo era el del punto 3.

### Bordó para CUALQUIER profesional R, sin mirar reserva regular (punto 3, el fix real)

`_debe_recordar_fin_de_mes` (`app/negocio/mensajeria.py`) tenía, desde
la ronda en que se armó por primera vez, una condición extra adentro:
solo pasaba a bordó un profesional con una `ReservaRegular` vigente a
la fecha de hoy (`_reserva_regular_activa`, duplicado del helper
mismo-nombre de `panel_control.py`, sin relación entre los dos
módulos). Esa condición nunca fue pedida para el caso general — era un
criterio razonable de la primera vuelta de este pedido, que la clienta
ahora pide sacar explícitamente: "la idea es que se active el
recordatorio en bordó para todos los profesionales de esa categoría".
Se elimina la condición y, de paso, la función `_reserva_regular_
activa` completa de este módulo (sin otro uso). El resto de las
condiciones de bordó no cambia: liquidación ya Enviada, dentro de
`DiasAntesFinMesRecordatorioGeneral` días de fin de mes, recordatorio
no generado todavía este período.

### Reenvío manual desde un gris que ya fue bordó: mismo mensaje, saldos vigentes (punto 4)

Al generar el texto de un bordó, el profesional pasa a gris para el
resto del período (mecanismo sin cambios, ver arriba) — pero un gris
que YA pasó por bordó sigue siendo distinto de un gris que nunca pasó
por bordó: antes de este pedido, un segundo click en "Generar texto"
sobre ESE MISMO profesional (ya en gris) generaba el mensaje de envío
de liquidación (el que usa el resto de los grises/verdes/amarillos/
violetas), perdiendo el mensaje de recordatorio. La clienta pidió que
un reenvío manual siga generando el mensaje de recordatorio de fin de
mes, actualizado con los saldos que tenga el profesional en ese
momento (no el que tenía la primera vez).

`recordatorio_mensajeria_ya_generado(conn, id_profesional, periodo)`,
nueva en `app/negocio/mensajeria.py`: lee `EstadoMensajeriaPeriodo.
RecordatorioMensajeriaGenerado` para ese profesional/período — `True`
si y solo si ya pasó por bordó alguna vez en este período (el caso
que importa acá, el que sigue en gris por eso). `_texto_para_boton`
(`app/gui/pantallas/mensajeria.py`) suma, antes de la rama genérica de
grises, un caso para `color == "gris" and recordatorio_mensajeria_ya_
generado(...)`: en ese caso devuelve `mensaje_recordatorio_fin_de_mes`
de nuevo (la misma función que usa bordó — ya lee los saldos en vivo,
no hace falta nada especial para que refleje el saldo vigente al
momento del reenvío) en vez de `mensaje_envio_liquidacion`. Un gris
que NUNCA pasó por bordó (lejos de fin de mes, o directamente nunca
tuvo el flag) sigue yendo por la rama de siempre, sin cambios.

No hizo falta la alternativa de respaldo que ofreció la clienta
(mantener el color en bordó y solo reordenar en la tabla) — distinguir
el tipo de mensaje por el flag ya existente
(`RecordatorioMensajeriaGenerado`) resuelve el pedido sin ningún
conflicto ni tener que tocar `color_profesional`/`_ORDEN_COLOR` de
nuevo.

Tests nuevos en `tests/test_mensajeria_negocio.py`
(`test_recordatorio_mensajeria_ya_generado_distingue_gris_que_fue_
bordo`, `test_recordatorio_mensajeria_ya_generado_falso_para_un_gris_
que_nunca_fue_bordo`, `test_recordatorio_mensajeria_ya_generado_falso_
sin_ningun_estado_del_periodo`) y renombrado/invertido
`test_gris_no_pasa_a_bordo_sin_reserva_regular_activa` ->
`test_gris_pasa_a_bordo_sin_reserva_regular_activa`. En
`tests/test_gui_mensajeria.py`:
`test_generar_texto_reenvio_desde_gris_que_fue_bordo_repite_el_
mensaje_de_recordatorio` (dos clicks reales en "Generar texto" sobre
el mismo profesional, cambiando el saldo entre uno y otro, confirma
que el segundo mensaje sigue siendo el de recordatorio y refleja el
saldo nuevo).

Suite completa tras esta ronda: pyflakes limpio en todo `app/`/`tests/`.
`tests/test_mensajeria_negocio.py`/`tests/test_gui_mensajeria.py`: solo
los 3 fallos ya documentados del reloj real del sandbox cerca de fin de
mes (ver CLAUDE.md, "Fallos conocidos del sandbox/contenedor") —
confirmado con `git stash` que reproducen igual sin los cambios de esta
ronda.

## Mensajes predefinidos: diálogo Nuevo/Editar reducido a 3 columnas de variables

Pedido explícito de la clienta, en un mensaje junto con otros dos
pedidos sobre Registrar pagos y una planilla flotante nueva (ver
`docs/historial/pagos.md` y `docs/historial/sistema.md`): "El cuadro de
diálogo reducilo a lo ancho, que los botones sean en filas de tres para
que no exceda el ancho de la pantalla, hoy por hoy se sobresale y tengo
que correr la ventana para poder apretar el botón 'Ok'."

Investigado antes de tocar nada (el pedido original decía "Registrar
pagos", pero ningún diálogo de esa pantalla tiene más de dos botones —
aclarado por la clienta tras una pregunta: "me confundí al
escribirte"): el diálogo que se sale de la pantalla es el de
Nuevo/Editar de Mensajes predefinidos — `multiplicador_tamano_
dialogo=2.0` sobre un ancho que ya depende de `_armar_fila_variables`
(`crud_generico.py`), cuya grilla de botones de variables estaba en 5
columnas desde una ronda anterior. Con las 13 variables actuales
(nombres largos, ej. "{promedio_valor_llave_edificio}") esa grilla
terminaba midiendo lo suficiente para que el diálogo completo saliera
a ~1800px de ancho — confirmado armando el diálogo real offscreen y
midiendo `sizeHint().width()` antes/después. `_COLUMNAS_BOTONES_
VARIABLES` vuelve a 3 (medido offscreen: 1462px, entra en pantalla) —
ningún otro catálogo usa `variables=` todavía, así que el cambio no
afecta a nada más. Test renombrado en `test_mensajes_predefinidos.py`
(`..._grilla_de_3_columnas`, antes "...de_5...").


## Centro de mensajería: mensaje compartido (verde/amarillo/marrón/naranja/rojo/gris) suma tratamiento + nombre completo

Pedido explícito de la clienta, con el formato exacto pedido:

> "Quiero que le agregues el tratamiento y nombre completo del
> profesional [al mensaje que acompaña la liquidación], quedaría con
> este formato: *MENSAJE AUTOMATICO* _(no es necesario responder)_
> *_{tratamiento nombre apellido}_* * Se adjunta liquidación..."

`mensaje_envio_liquidacion` (`app/negocio/mensajes.py`) — el mensaje
compartido por verde/amarillo/marrón/naranja/rojo/gris (`_texto_para_
boton`, ver rondas anteriores "Centro de mensajería: unificar texto
rojo/naranja..."/"...nuevo marrón para R") — suma la variable nueva
`{nombre_completo}` ("Tratamiento NombrePila Apellido", mismo armado
`[p for p in (...) if p]` ya usado sin extraer a un helper compartido
en Placas/`panel_control.py`/`reservas.py`/etc.) a `DEFAULT_ENVIO_
LIQUIDACION` (`app/negocio/plantillas_texto.py`), en negrita+itálica
("*_..._*", formato WhatsApp), entre el encabezado y el cuerpo. Editable
desde Textos del sistema como cualquier otra plantilla — `MENSAJES_
EDITABLES` suma `"nombre_completo"` a sus variables declaradas.

Test nuevo en `tests/test_mensajes.py`: `test_mensaje_envio_
liquidacion_incluye_tratamiento_y_nombre_completo`. Los tests
existentes de `test_gui_mensajeria.py` que solo verifican `"Se adjunta
liquidación" in texto` (naranja/rojo/amarillo/marrón, ver rondas
anteriores) siguen pasando sin tocarlos — la línea nueva no les afecta
esa aserción. pyflakes limpio en `app/negocio/mensajes.py`/
`plantillas_texto.py` y el archivo de test. Suite conjunta de `test_
mensajes.py`/`test_plantillas_texto.py`/`test_gui_mensajeria.py`: 167
passed.


## Centro de mensajería: dos bugs reales (violeta con plazo automático, R sin reservas vigentes) + default de profesional filtrado en Llaves

Tres pedidos de la clienta en un mismo mensaje, con una base real adjunta
para investigar los dos primeros:

> "Veo a R110 Palumbo en grilla de mensajería con importe en cero, la
> nueva profesional toma horarios a partir de febrero, los cambios los
> impacté en diciembre, no tendría que aparecer en la grilla hasta ese
> entonces. Verificar comportamiento.
>
> Si en el cuadro de la tabla de abajo filtro un profesional, quiero que
> al abrir el cuadro de diálogo por algún movimiento ponga por defecto a
> ese profesional filtrado.
>
> [sobre "violeta — plazo de pago extendido vigente Y saldo anterior >
> tolerancia"] Caso testigo, R26 Amato, plazo extendido por 7 días, pero
> sigue en color naranja."

Y, en el mismo hilo, un mensaje posterior:

> "Aparte de R26 Amato analizá los casos de R38 y R54, que tienen plazos
> extendidos por defecto y tampoco toman el color que tienen que tomar
> en el centro de mensajería."

### 1. Violeta: bug real — el plazo extendido automático (`DiaPlazoExtendidoAutomatico`) no se tenía en cuenta

Investigado contra la base real: R38/R54 (`DiaPlazoExtendidoAutomatico
= 15`, `PlazoPagoExtendido = NULL`) son exactamente el mismo caso ya
resuelto para el CÁLCULO de la liquidación en la ronda "Liquidaciones:
bug real — el plazo de pago extendido no frenaba el recargo..." —
`calcular_liquidacion` ya contempla las dos fuentes posibles (el campo
materializado O el día automático resuelto contra el período), pero
ese doble chequeo vivía SOLO inline dentro de `calcular_liquidacion`
— `color_profesional` (`app/negocio/mensajeria.py`, el que decide
violeta en Centro de mensajería) seguía usando su propio `_plazo_
vigente`, que solo mira `PlazoPagoExtendido` materializado. Mismo
patrón de bug que ya se vio antes en este sistema (una corrección que
no se propaga a un segundo lugar que comparte el mismo concepto) —
acá el segundo lugar es la coloración de mensajería, no otro cálculo de
negocio.

**R26 Amato, caso aparte:** en la base real adjunta, `PlazoPagoExtendido`
Y `DiaPlazoExtendidoAutomatico` están los dos en `NULL` — sin ninguna de
las dos fuentes cargada, el naranja que ve la clienta es el color
correcto para esos datos tal cual están en la copia que mandó (puede ser
que la carga en la ficha se haya hecho después de generar esa copia, o
que no haya llegado a guardarse — no hay forma de confirmar cuál de las
dos sin una copia más nueva). Si vuelve a pasar con una base actualizada,
conviene revisarlo de nuevo.

**Fix:** `plazo_extendido_vigente(conn, profesional, periodo)` nueva en
`app/negocio/liquidaciones.py` — extrae el bloque que antes vivía
inline en `calcular_liquidacion` (sin cambiarle la lógica, mismo
criterio exacto) para que `mensajeria.color_profesional` pueda
compartirlo. `color_profesional` pasa a llamarla para la condición de
violeta, en vez de su propio `_plazo_vigente` (que se deja intacto y
sigue usándose solo en `limpiar_plazos_vencidos_o_regularizados`, que
correctamente solo le interesa el campo MATERIALIZADO — es el que hay
que borrar cuando vence, no tiene sentido "borrar" un día automático
que vive en la ficha permanentemente).

Tests nuevos en `tests/test_mensajeria_negocio.py`:
`test_dia_plazo_extendido_automatico_con_deuda_es_violeta` (el caso
real de R38/R54: solo `DiaPlazoExtendidoAutomatico` configurado, hoy
operativo dentro del plazo, confirma violeta), `test_dia_plazo_
extendido_automatico_vencido_no_es_violeta` (mismo profesional, hoy ya
pasado el día configurado, vuelve a naranja).

### 2. Centro de mensajería: bug real — un R con reserva regular que todavía no arrancó igual aparecía en la lista

Investigado contra la base real: R110 Palumbo (`ReservaRegular.
VigenciaInicio = '2027-02-01'`, cargada en diciembre de 2026 para
arrancar en febrero) tenía además una `LiquidacionEmitida` del período
2026-12 con `MontoGenerado = 0.0`, `EstadoEnvio = 'No enviada'` — por
eso aparecía en verde con $0. La causa real está en `_tiene_regulares_
vigentes` (`app/gui/pantallas/mensajeria.py`, decide si un R se
"depura" de la lista por no tener nada agendado): el chequeo `Vigencia
Fin IS NULL OR VigenciaFin >= primer_dia_mes_real` nunca miraba
`VigenciaInicio` — el comentario de esa misma función hasta esta ronda
daba por sentado que esto estaba bien ("ya cubre... una que todavía no
empezó"), pero la clienta confirmó que es justo al revés: una
profesional que recién arranca en un mes futuro no tiene que figurar
todavía.

**Fix:** se suma `AND VigenciaInicio <= ultimo_dia_mes_real` a la
consulta — la reserva tiene que haber arrancado dentro del mes real en
curso o antes para contar como "vigente"; una que arranca en cualquier
mes posterior (el mes que viene incluido) no hace vigente al
profesional todavía, sin importar que no tenga fecha de fin. Import
nuevo de `ultimo_dia_mes` (`app.negocio.dias`, ya usado en otro lado de
este mismo archivo para el recordatorio bordó).

Tests nuevos en `tests/test_gui_mensajeria.py`:
`test_centro_mensajeria_regular_con_vigencia_inicio_futura_no_se_
muestra` (el caso real exacto de R110: `VigenciaInicio` dos meses
adelante, confirma que no aparece), `test_centro_mensajeria_regular_
con_vigencia_inicio_dentro_del_mes_real_se_muestra` (caso borde
opuesto: arranca dentro del mes real en curso, sigue apareciendo —
confirma que el fix no le pisa nada al caso normal).


## Centro de mensajería: mensaje de violeta + naranja/rojo unificados con verde/amarillo + nuevo marrón para R

Resto de los cuatro pedidos de la clienta del mismo mensaje del caso
testigo R26 Amato (ver `docs/historial/profesionales.md`, punto 1, para
el bug real de "Plazo de pago extendido" en texto libre que abre ese
mismo mensaje). El mensaje final de violeta pedido, y la respuesta a
cuándo pasa a marrón:

> "Este es el mensaje para los violetas: *MENSAJE AUTOMATICO*
> _(no es necesario responder)_ * Se retiene el envío de la liquidación
> correspondiente al mes de *DICIEMBRE 2026* por plazo extendido
> acordado hasta el día {dddd dd/mm}. * La misma se emitirá incluyendo
> los pagos realizados desde ahora y hasta ese momento. * El saldo
> pendiente a regularizar por el mes de {mes anterior} es de $ {saldo
> anterior}. * Por cualquier duda comunicarse con el administrador."
>
> "Cuando el plazo vence o cuando la situación se regulariza, es decir
> el saldo anterior se encuentre dentro de los rango de tolerancia
> setados. Solo para los profesionales que estaban en violeta, es
> decir con algún plazo extendido acordado, ya sea permanente o
> excepcional. De paso recuerdo que el plazo extendido en forma
> excepcional debe borrarse cuando la categoría pasa de violeta a
> marrón. En cambio el estado de extensión de plazo permanente no se
> borra nunca, salvo que lo haga yo fehacientemente. [...] no es solo
> plazo extendido vencido sin regularizar, es cuando ya tengo la
> liquidación lista para enviar, a algunos porque ya pagaron y
> regularizaron, y a otros porque se les venció el plazo, es decir no
> necesariamente a todos al mismo momento se les va a cambiar el
> color"

### 2. Mensaje final de violeta (reemplaza el borrador anterior)

El borrador de la ronda anterior ("cantidad de días de extensión") se
descarta — el texto final no necesita esa variable, usa la fecha
límite real en su lugar. `DEFAULT_PLAZO_EXTENDIDO` nuevo en
`app/negocio/plantillas_texto.py` (sumado a `MENSAJES_EDITABLES`,
clave `mensaje_plazo_extendido`, editable desde Textos del sistema
como cualquier otro). `mensaje_plazo_extendido(conn, id_profesional,
periodo)` nueva en `app/negocio/mensajes.py`: `{mes}` igual que
`mensaje_envio_liquidacion` ("DICIEMBRE 2026"); `{fecha_limite}` = día
de semana en minúscula + `dd/mm` de la fecha límite EFECTIVA, resuelta
con `fecha_limite_plazo_extendido` (nueva en `app/negocio/
liquidaciones.py`, extraída de `plazo_extendido_vigente` — mismas dos
fuentes, materializada o automática, cualquiera que esté vigente);
`{mes_anterior}`/`{saldo_anterior}` con el mismo criterio que
`mensaje_situacion_5`. `_texto_para_boton` (`app/gui/pantallas/
mensajeria.py`) saca violeta del bucket compartido con verde/amarillo/
gris (no tenía sentido ese mensaje para alguien cuya liquidación se
está RETENIENDO, no enviando) y lo manda a esta función nueva.

Tests: `tests/test_mensajes.py` (`test_mensaje_plazo_extendido_usa_la_
fecha_materializada` — caso real R26 Amato con saldo $44.122;
`test_mensaje_plazo_extendido_usa_el_dia_automatico_si_no_hay_
materializado`; `test_mensaje_plazo_extendido_rechaza_categoria_no_r`);
`tests/test_gui_mensajeria.py`
(`test_generar_texto_violeta_usa_el_mensaje_de_plazo_extendido`).

### 3. Naranja y rojo pasan a compartir el texto de verde/amarillo

Pedido explícito, sin relación con el orden (ya resuelto en la ronda
anterior, `_ORDEN_COLOR` ya tenía naranja antes de rojo y violeta
entre rojo y celeste/azul). `_texto_para_boton` dejaba naranja en
`mensaje_situacion_1` y rojo en `mensaje_situacion_5` (DC-02 §5, textos
largos explicando la retención del saldo) — pasan al mismo bucket que
verde/amarillo/gris (`mensaje_envio_liquidacion`). Las dos funciones
viejas (`mensaje_situacion_1`/`mensaje_situacion_5`) se quedan en
`mensajes.py` sin ningún llamador desde este archivo — sus tests
unitarios en `tests/test_mensajes.py` siguen pasando igual, ejercitan
la función directo, no a través de la pantalla.

Tests: `tests/test_gui_mensajeria.py`
(`test_generar_texto_naranja_usa_el_mismo_mensaje_que_verde`, `test_
generar_texto_rojo_usa_el_mismo_mensaje_que_verde`).

### 4. Nuevo marrón para R: plazo resuelto (vencido o regularizado), liquidación sin enviar

El pedido más grande de los cuatro — un estado nuevo, sin precedente
para categoría R (marrón hasta ahora era exclusivo de X, con otro
significado y otro orden). Confirmado con la respuesta de la clienta:
dispara para cualquier R que haya estado en violeta este período
(plazo acordado + deuda fuera de tolerancia) en el momento en que SU
situación se resuelve — por vencimiento del plazo O por regularización
del saldo, lo que ocurra primero, profesional por profesional (no un
corte único para todos). Se ubica arriba de todo en la lista, incluso
antes que bordó. El excepcional (`PlazoPagoExtendido`) se borra justo
en esa transición (ya lo hacía `limpiar_plazos_vencidos_o_
regularizados` de rondas anteriores); el permanente
(`DiaPlazoExtendidoAutomatico`) nunca se borra solo.

**Por qué hace falta una columna nueva** (la clienta pidió repensarlo
en vez de volver a preguntar): la condición "estaba en violeta" tiene
que sobrevivir aunque, en el momento de evaluar el color, ESA condición
ya no se cumpla más (el plazo venció, o el saldo ya se regularizó) —
sin memoria de que alguna vez fue violeta, `color_profesional` no tiene
forma de distinguir "nunca tuvo ningún plazo acordado" (sigue
naranja/rojo normal) de "tuvo un plazo acordado y se le resolvió"
(tiene que pasar a marrón). El caso más claro: si el saldo se
regulariza MIENTRAS el plazo todavía sigue vigente (antes de que
venza), la condición de violeta (`vigente AND deuda > tolerancia`)
deja de cumplirse por el lado del saldo — sin memoria, caería
derecho a amarillo/verde, pero la clienta pidió explícitamente que
también en ese caso pase por marrón ("ya pagaron y regularizaron" es
uno de los dos caminos que mencionó, no una excepción).

**Columna nueva:** `EstadoMensajeriaPeriodo.FueVioletaEstePeriodo`
(`INTEGER NOT NULL DEFAULT 0`, `schema.sql` + `_COLUMNAS_NUEVAS` en
`migraciones.py`) — por profesional y período, igual criterio que
`RecordatorioMensajeriaGenerado`/`MensajeAisladaGenerado` ya existentes
en esta misma tabla. `marcar_fue_violeta_este_periodo`/`fue_violeta_
este_periodo` nuevas en `app/negocio/mensajeria.py`.

**Dónde se marca:** `limpiar_plazos_vencidos_o_regularizados` (ya
corre en cada refresco de Centro de mensajería, ya es la función de
escritura que acompaña a `color_profesional`) pasa a iterar TODO R con
`PlazoPagoExtendido` O `DiaPlazoExtendidoAutomatico` configurado (antes
solo el primero, porque solo le interesaba borrarlo); por cada uno,
calcula si está violeta AHORA (`plazo_extendido_vigente` + deuda fuera
de tolerancia) y, si lo está, marca el flag (idempotente, nunca se
desmarca solo dentro del mismo período). El borrado del excepcional
sigue siendo el de siempre, mirando solo su propia vigencia individual
(`_plazo_vigente`, sin mezclar con el automático) — no se tocó esa
parte.

**Dónde se lee:** `color_profesional` (`app/negocio/mensajeria.py`), un
chequeo nuevo entre el de violeta y el de gris/bordó (si la liquidación
YA está Enviada, siempre gana ese branch, marrón no aplica más) y antes
de verde/amarillo/naranja/rojo: si `fue_violeta_este_periodo` y no está
Enviada, es marrón.

**Orden/visual:** `_orden_color(categoria, color)` nueva en `app/gui/
pantallas/mensajeria.py` — mismo `_ORDEN_COLOR` de siempre, salvo el
marrón de R, que devuelve `-1` (por encima de bordó, índice 0); el
marrón de X (otro significado, "dejó el espacio con deuda pendiente")
sigue en su lugar de siempre, justo antes de los grises, sin ningún
cambio — la distinción es por categoría, no por el nombre del color
(los dos comparten literal "marron", con otro orden y otro texto cada
uno). `_ESTADO_TEXTO["marron"]` nuevo ("Plazo extendido resuelto,
pendiente de envío" — `_texto_estado` ya resolvía por categoría,
mirando `_ESTADO_TEXTO_X` primero para X). `_COLORES_CON_CHECK` suma
"marron" (el chequeo de categoría=="X" en `_al_agregar_check_envio`
sigue excluyendo a X igual que antes, así que agregarlo al set solo
habilita el check para R). `_texto_para_boton` suma "marron" al mismo
bucket de verde/amarillo/naranja/rojo/gris (mismo mensaje,
`mensaje_envio_liquidacion`) — generar el texto no dispara ninguna
transición propia (a diferencia de celeste/bordó/marrón de X): sigue
marrón hasta que se tilde "Enviada" como cualquier otro color pendiente
de envío, mismo mecanismo ya existente para todos los demás.

Tests nuevos en `tests/test_mensajeria_negocio.py`
(`test_marcar_fue_violeta_este_periodo_y_consultarlo`, `test_marron_r_
cuando_el_plazo_vence_sin_regularizar` — caso real R26 Amato, `test_
marron_r_cuando_el_saldo_se_regulariza_antes_de_vencer_el_plazo`, `test_
dia_automatico_vencido_pasa_a_marron_sin_borrar_el_permanente`, `test_
naranja_sin_haber_estado_nunca_en_violeta_no_pasa_a_marron`, `test_
marron_r_vuelve_a_gris_al_marcar_enviada`); `tests/test_gui_
mensajeria.py` (`test_check_enviada_habilitado_para_marron_r`, `test_
orden_marron_r_queda_arriba_de_bordo`, `test_generar_texto_marron_r_
usa_el_mismo_mensaje_que_verde` — docstring de `test_check_enviada_
deshabilitado_para_marron_categoria_x` actualizado para aclarar la
distinción por categoría); `tests/test_migraciones.py` (`test_aplicar_
migraciones_agrega_fue_violeta_este_periodo_a_base_vieja`).

pyflakes limpio en `app/gui/pantallas/profesionales.py`, `app/negocio/
liquidaciones.py`, `app/negocio/mensajeria.py`, `app/negocio/
mensajes.py`, `app/negocio/plantillas_texto.py`, `app/db/schema.sql`,
`app/db/migraciones.py`, `app/gui/pantallas/mensajeria.py` y los seis
archivos de test tocados. Suite conjunta de `test_migraciones.py`/
`test_mensajeria_negocio.py`/`test_gui_mensajeria.py`/`test_mensajes.
py`/`test_plantillas_texto.py`/`test_liquidaciones.py`/`test_
profesionales.py`/`test_avance_mes.py`/`test_liquidacion_simulada.py`:
436 passed, 4 failed — los 4 son los ya documentados del sandbox
(calibración de fuentes en `test_profesionales.py` y reloj real en 3
de `test_avance_mes.py`, ver "Fallos conocidos del sandbox/contenedor"
más arriba), confirmados reproduciéndolos igual con `git stash`,
ajenos a esta ronda.


## Centro de mensajería: violeta ya no puede marcarse Enviada

Uno de cinco pedidos sueltos de la clienta en un mismo mensaje (ver
`docs/historial/liquidaciones.md` para los otros cuatro de ese mismo
mensaje).


`_COLORES_CON_CHECK` (`app/gui/pantallas/mensajeria.py`) incluía
"violeta" — un profesional con plazo extendido vigente y deuda fuera de
tolerancia podía tildarse Enviada igual que cualquier otro color,
saltándose por completo la retención que el plazo extendido existe para
dar. Se saca "violeta" del set (el check queda deshabilitado en la
vista, con el mismo tooltip genérico de "no disponible para este
color"), y además `_marcar_como_enviada` ahora rechaza explícitamente
(`ValueError`, mostrado con `QMessageBox.warning`) marcar Enviada
mientras el color sea violeta — hace falta esta segunda barrera porque
`setCheckState` en el modelo de la tabla dispara `itemChanged` sin
importar los flags del ítem, así que sacarlo de la vista sola no
alcanza. El bloque que borraba `PlazoPagoExtendido`/`MotivoPlazoExtra`
al marcar Enviada en violeta se elimina (ronda anterior, DC-02 §2.4)
— ya no hace falta, esa transición nunca va a volver a dispararse desde
violeta: el plazo excepcional se sigue borrando solo, pero en la
transición violeta→marrón (`limpiar_plazos_vencidos_o_regularizados`,
ya existente de la ronda de "nuevo estado marrón para R").

Test viejo `test_marcar_enviada_violeta_borra_plazo_extendido`
reemplazado por `test_check_enviada_deshabilitado_para_violeta` (el
check no tiene el flag `ItemIsUserCheckable`) y `test_marcar_enviada_
violeta_queda_bloqueado_aunque_se_fuerce_el_check` (red de protección:
fuerza `setCheckState` igual, confirma que se avisa el bloqueo y que ni
el plazo ni el estado de envío se tocan). pyflakes limpio. Suite de
`test_gui_mensajeria.py`: 68 passed. Suite conjunta más amplia (`test_
mensajeria_negocio.py`/`test_liquidaciones.py`/`test_mensajes.py`):
281 passed, 3 failed — los 3 son los ya documentados de
`test_avance_mes.py` por el reloj real del sandbox, confirmado
reproduciéndolos igual con `git stash`, ajenos a esta ronda.


## Mensajes predefinidos: botones de variable "Mes actual"/"Mes próximo"

Pedido explícito de la clienta:

> "Agregame dos botones mas al cuadro de diálogo para usar como
> variables, 'Mes actual', 'Mes próximo'."

`_VARIABLES_MENSAJE` (`app/gui/pantallas/mensajes_predefinidos.py`) suma
`mes_actual`/`mes_proximo` — mismo formato "MES AÑO" en mayúscula ya
usado para `{mes}` en `mensaje_envio_liquidacion`/`mensaje_plazo_
extendido` (`app.negocio.mensajes`), reproducido acá con un helper propio
(`_texto_mes_periodo`) sin importar esas funciones (son de otro dominio).
`_actualizar_vista_previa` resuelve los dos contra `periodo_actual(conn)`/
`sumar_meses(periodo, 1)` — igual que el resto de las variables de este
formulario, se recalculan en vivo, no se congelan al guardar el mensaje.

Tests: `tests/test_mensajes_predefinidos.py` —
`test_campo_mensaje_suma_variables_al_diccionario_de_campo`/`test_
dialogo_nuevo_tiene_15_variables_en_grilla_de_3_columnas` actualizados
(13→15 variables, sigue siendo 5 filas de 3 columnas, ahora completas);
test nuevo `test_vista_previa_sustituye_mes_actual_y_proximo`. pyflakes
limpio. Suite de `test_mensajes_predefinidos.py`: 46 passed.

