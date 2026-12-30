# Convenciones de diseño de pantallas (GUI)

Definidas en la revisión "uno por uno" de cada formulario con la clienta.
Viven implementadas en `app/gui/estilos.py` (`hoja_estilos`), que es la
fuente de verdad — acá va un resumen para no tener que releer todo ese
docstring cada vez. Un cambio de estilo probado y aprobado en una pantalla
se lleva siempre a `estilos.py` para que aplique a todas (no se duplica
por pantalla), salvo que se diga explícitamente que es solo para una.

## Jerarquía de títulos

- **Nivel 1** — título de la pantalla entera (objectName `tituloPantalla`):
  18px, negrita, MAYÚSCULA (`.upper()` en el texto, QSS no soporta
  text-transform), itálica, color de texto normal (NO azul — se probó en
  azul primero, la clienta pidió negro).
- **Nivel 2** — nombre de la solapa/sección (una solapa real de
  `QTabWidget`, no una etiqueta simulándola; se muestra la barra de
  solapas aunque haya una sola). Texto 14px, negrita, sin itálica, color
  de texto normal. Apariencia de "ficha de papel":
  - Solapa ACTIVA: fondo en tono CLARO (`t['superficie']`), sin borde
    abajo (se funde con el panel de contenido).
  - Solapa INACTIVA: fondo en tono OSCURO (`t['fondo']`, el mismo fondo
    que el resto de la ventana), con todo el borde, y baja 2px para
    quedar "detrás" de la activa.
  - El panel de contenido (`QTabWidget::pane`) usa el mismo tono claro
    que la solapa activa.
  - Borde (pane y las dos solapas): NEGRO (`#000000`) — se probó en un
    gris oscuro a tono con la solapa inactiva al revisar Registro de
    ausencias, pero la clienta pidió volver al negro para todas las
    pantallas al revisar Vista rápida/Estadísticas ("como está en Lista
    de espera", la referencia visual del estilo).
  - **Importante:** el fondo claro de la solapa activa NO llega solo al
    widget de cada pestaña — hay que darle objectName `"panelSolapa"` al
    widget de más afuera que se pasa a `addTab(...)` (o al widget
    interno de un `QScrollArea` si la pestaña scrollea) para que la
    regla `QWidget#panelSolapa` lo pinte. Ya aplicado a todas las
    pantallas con solapas del sistema (Registro de ausencias, Cargos
    especiales, Pagos, Lista de espera, Liquidación mensual, Reservas,
    Placas, Vista rápida, Aumentos y descuentos, Catálogos) — cualquier
    pantalla nueva con `QTabWidget` tiene que sumarlo también.
  - **Regla general, no solo del widget de más afuera** (subida a
    convención a pedido explícito de la clienta al detectar el caso de
    "Archivos y listas" — ver "Panel izquierdo gris" más abajo para el
    diagnóstico técnico completo): la pestaña ACTIVA entera, y CUALQUIER
    contenedor intermedio dentro de ella (panel izquierdo de
    Buscar/botones, `panel_extra_*`, cualquier `QWidget` genérico sin
    estilo propio que envuelva parte del contenido), tiene que quedar
    del mismo tono claro que el resto del contenido — nunca más oscuro.
    Un `QWidget` sin objectName cae al gris default de Qt aunque esté
    anidado dentro de un widget que sí tiene `panelSolapa`, porque esa
    regla QSS no cascada a los hijos — hay que sumarle el objectName a
    CADA widget intermedio, no solo al de más afuera. Esto se va
    resolviendo pantalla por pantalla a medida que se revisa cada una
    (no un barrido completo de una sola vez, pedido explícito de la
    clienta) — ver la lista de pantallas armadas a mano todavía
    pendientes de este chequeo en "Panel izquierdo gris" más abajo.
  - Como referencia suelta (sin ser una solapa real), objectName
    `subtituloSeccion` da el mismo formato en un QLabel.
- **Nivel 3** — título de un campo/selector puntual (objectName
  `subtituloCampo`, ej. "Profesional" arriba de su combo): mismo peso que
  el texto normal, SIN negrita — se probó en negrita en Registro de
  ausencias y se descartó.

## Botones

- `botonPrimario` — azul fuerte (`COLOR_NIVEL_1`), texto blanco, para la
  acción más importante/definitiva del formulario (ej. "Crear pedido").
  Se probó pasarlo a gris oscuro fijo y se desestimó: queda en azul.
- `botonSecundario` — celeste suave, para el resto de las acciones, no
  tan definitivas (ej. "Modificar", "Anular", "Deshacer último
  movimiento", "Agregar bloque"). Se probó pasarlo al gris de fuera del
  panel y se desestimó: queda en celeste. Mismo padding que
  `botonPrimario` (8px 16px), así que siempre quedan del mismo alto.
- Todos los botones de un mismo formulario van al mismo ancho fijo
  (`setFixedWidth`), calculado para que entre el texto más largo sin
  cortarse — nunca se dejan con el ancho automático de cada uno.
- Borde negro fino (`1px solid #000000`) en ambos.

## Foco (Enter/Tab): orden general

Regla general (no puntual de una pantalla, vale para toda revisión de
acá en adelante — se viene armando pantalla por pantalla, pero la
clienta la subió a regla general al revisar Oferta de consultorios): el
foco arranca en el control que esté más arriba de todo (selector, campo,
lo que sea) y de ahí baja. Cuando en algún punto de la cadena hay varios
controles a la misma altura (una fila con dos o más campos, una grilla
de checks tipo "Días" en Oferta), los recorre de izquierda a derecha
antes de seguir bajando a la fila siguiente. Al llegar al final de la
cadena, vuelve al primero — esto último ya lo da gratis
`instalar_enter_avanza_foco` (`app/gui/widgets/foco.py`), no hace falta
ningún código extra para el "wrap-around".

En la práctica, para que el foco realmente arranque en el primero de la
cadena al entrar a la pantalla (y no en la barra de una solapa, si la
pantalla tiene `QTabWidget`) hace falta un `showEvent` que llame
`.setFocus()` sobre ese primer control — patrón ya usado en Reservas,
Liquidación, Centro de mensajería y Oferta de consultorios (que ya lo
tenía de antes y sigue vigente con la solapa nueva).

- Números de fila (encabezado vertical) centrados globalmente
  (`QHeaderView:vertical { qproperty-defaultAlignment: AlignCenter }`).
- Encabezados de columna: azul más oscuro que `botonPrimario`
  (`COLOR_NIVEL_1_OSCURO`, para no confundirse con un botón), negrita.
- Contenido de celda: texto (nombre, código, fecha, estado) alineado a la
  izquierda; números/importes (`item_numero`) alineados a la derecha.
  Excepciones puntuales a pedido de la clienta (ej. un año suelto como
  "Año calendario", o columnas cortas como Unidad/Posición en Placas)
  van centradas — se define caso por caso, no es la regla general.
  Importes negativos en rojo (`COLOR_ROJO`), positivos en color normal.
- Ancho de columna: `resizeColumnsToContents()` más un padding extra por
  columna (ver `_ajustar_columnas` en `novedades.py`) en vez de dejarlas
  al ancho justo — suele sobrar ancho en el panel. En Placas en cambio
  se igualan todas con `QHeaderView.ResizeMode.Stretch` porque son pocas
  columnas y todas de importancia pareja — el criterio se elige por
  pantalla, no es una regla única.

## Filtros que solo afectan la visualización

Patrón usado en Vista rápida (Estadísticas/Valores) y en Aumentos y
descuentos: un panel de filtros (Localidad/Edificio/Unidad, en cascada)
oculta filas de la tabla (`setRowHidden`) pero nunca cambia el conjunto
de datos sobre el que opera un botón de acción (simular/confirmar) — ese
conjunto es siempre TODO, se esté viendo filtrado o no. Se resuelve
guardando el id real de cada fila (`Qt.ItemDataRole.UserRole` en la
primera celda) y comparando contra lo elegido en los combos, con un
sentinel propio (objeto único) para "Todas/Todos" en vez de `None` —
`None` puede ser un valor real (ej. una Localidad sin cargar) y no debe
confundirse con "sin filtro".

## Columna "un valor u otro, nunca los dos"

Patrón usado en Aumentos (columnas "% general"/"% diferencial"): cuando
dos columnas representan alternativas mutuamente excluyentes para la
misma fila (un % puntual pisa al % general), solo una de las dos muestra
el valor real por fila — la otra siempre muestra una rayita "-" — para
que nunca se pueda leer un valor de más y quede ambiguo cuál rige.

## Catálogos (PantallaCRUD genérica)

Los catálogos simples (Edificios, Unidades, Consultorios, Responsables,
Tipos de licencia, Listas editables, Condiciones y normas, Profesiones,
Gastos operativos, Placas, Fechas especiales, Esquema de descuentos,
Detalles complementarios, etc.) se arman todos con la misma clase
genérica (`app/gui/crud_generico.py::PantallaCRUD`), así que el layout
estándar se define UNA vez ahí y aplica a todos de una. Formato: solapa
única "Listado" (`panelSolapa`, mismo criterio "ficha" que el resto),
panel izquierdo con "Buscar" (filtro de texto libre — solo oculta filas,
mismo criterio que "Filtros que solo afectan la visualización" — sin
distinguir mayúsculas ni acentos) y, si no es de solo lectura, los
botones Nuevo (`botonPrimario`), Editar y Eliminar (`botonSecundario`)
debajo; tabla a la derecha; todo el panel dentro de un `QScrollArea`. La
selección de fila ya se pinta del naranja suave definido en `paleta()`
(es la paleta de selección de toda la aplicación, no algo puntual de acá).

Pedido explícito de la clienta: "todo catálogo que pida desde ahora" pasa
a este formato solapa (el mismo de Edificios), aunque tenga un panel
extra propio (ver Profesionales abajo) — `compacto=True` queda reservado
para las pantallas que todavía no se revisaron una por una, no para
catálogos nuevos.

Cuando un catálogo necesita una sección propia además de Nuevo/Editar/
Eliminar (ej. Profesionales: documentación del profesional seleccionado),
esa sección va DEBAJO de esos tres botones, en el mismo panel izquierdo
— no al costado en un splitter aparte, y con una línea divisoria propia
arriba (separándola de los tres botones del CRUD). Se arma pasándole a
`PantallaCRUD` un widget ya armado (con sus propios botones/conexiones)
por `panel_extra_izquierda`; sus botones (ej. "Agregar archivo"/
"Eliminar archivo" en Profesionales — sin puntos suspensivos, la clienta
los sacó al revisar esta pantalla) usan `botonPrimario`/`botonSecundario`
y el mismo ancho fijo que el resto del panel (`crud_generico._ANCHO_
CAMPO`, 240px), y sus propios métodos atados de la pantalla compuesta
(que a su vez usan `self.crud_profesionales`, construido después — el
binding funciona porque el click llega mucho después de que todo ya
está armado).

Cuando la sección propia tiene que quedar ARRIBA de los botones en vez
de debajo (ej. Mensajes predefinidos: el filtro de Categoría, pedido de
la clienta al revisar esa pantalla), se usa el hermano de ese parámetro,
`panel_extra_superior_izquierda` — va entre Buscar y Nuevo/Editar/
Eliminar. Un catálogo puede usar los dos a la vez (uno arriba, otro
abajo de los botones); ninguno de los dos existe en modo `compacto`.

El título del campo Buscar es "Buscar" por default, pero se puede
personalizar por catálogo con `etiqueta_buscar` (ej. Profesionales:
"Buscar profesional") sin cambiar el criterio de filtrado en sí (sigue
siendo substring por cualquier columna visible, no restringido a
campos puntuales) — cada catálogo define el orden de sus propias
columnas según lo que tenga más sentido mostrar primero, no hay una
regla única (ver `docs/historial/profesionales.md` para el caso de
Profesionales, y la decisión sobre el nombrado de archivos de su
documentación).

## Selectores y fecha

- Selector de profesional: combo buscable por código o nombre
  (`habilitar_busqueda_profesional`), mismo criterio en todo el sistema.
- Fecha: `QDateEdit` con selector de calendario. Formato por defecto
  `dd-mm-aaaa`. Registro de ausencias (Vacaciones/Licencias/Ausencias)
  usa además el día de la semana abreviado (`ddd dd-MM-yyyy` con
  `QLocale(QLocale.Language.Spanish)`, ej. "lun 07-09-2026") en los
  campos Desde/Hasta y en las columnas Desde/Hasta de sus tablas — pedido
  puntual de esa pantalla en su momento, generalizado después (ver abajo).
- `app/gui/crud_generico.py` (`PantallaCRUD`/`Campo`) suma `tipo="fecha"`
  (pedido de la clienta al revisar Fechas especiales): en vez del texto
  libre validado contra AAAA-MM-DD que usaban antes los catálogos
  genéricos, el diálogo Nuevo/Editar arma un `QDateEdit` con el mismo
  `ddd dd-MM-yyyy` + `QLocale` español de Registro de ausencias, y la
  tabla del catálogo muestra ese mismo formato en la celda — coherente
  con el resto del sistema, ya no hace falta un `validador`/
  `formato_esperado` para este tipo de campo (`QDateEdit` no admite un
  valor mal formado). El AAAA-MM-DD sigue siendo lo que se guarda en la
  base (`entrada.date().toString("yyyy-MM-dd")` al guardar) — ningún PDF
  ni cálculo de negocio que ya leía esa columna como texto tuvo que
  tocarse. El orden por click en el encabezado (`OrdenTabla`) ordena por
  ese AAAA-MM-DD real, no por el texto mostrado: alfabéticamente "lun..."
  queda antes que "vie..." aunque la fecha "vie" sea cronológicamente
  anterior, así que había que evitar que la columna se ordenara como
  string. Primer catálogo genérico en usarlo: Fechas especiales
  (`Campo("Fecha", "Fecha", tipo="fecha")`, sin más parámetros) — el
  resto de los catálogos con un campo de fecha en texto libre sigue como
  estaba hasta que se revisen y se les aplique el mismo tipo.

## Foco: Shift+Enter inserta salto de línea en campos de texto largo (todos los formularios)

Pedido de la clienta al revisar el mecanismo de "variables disponibles"
de Mensajes predefinidos (#24): "¿se pueden hacer saltos de línea en
los textos de los mensajes predefinidos? ¿Con shift enter como acá
[en el chat]?" Investigado antes de responder: NO se podía — tanto
Enter solo como Shift+Enter quedaban interceptados por el mecanismo
compartido "Enter avanza foco" (`app/gui/widgets/foco.py`), que no
distinguía Shift ni hacía ninguna excepción para campos multilínea
(`_EnterAvanzaFoco.eventFilter` consumía el evento de Return/Enter
siempre, devolviendo `True` sin importar los modificadores, así que el
`QPlainTextEdit` nunca llegaba a ver la tecla). Confirmado armando un
script que simula las dos teclas contra el diálogo real de Mensajes
predefinidos: ninguna de las dos insertaba el salto.

Pedido explícito de la clienta sobre la respuesta: "con Shift enter en
los campos de texto largo de TODOS los formularios que genere un salto
de línea, incorporalo" — no puntual de una pantalla.

`_EnterAvanzaFoco.eventFilter` (`app/gui/widgets/foco.py`) suma una
excepción: si la tecla es Return/Enter CON Shift Y el widget que la
recibió es `QPlainTextEdit`/`QTextEdit`, devuelve `False` (no consume
el evento) en vez de avanzar el foco — el propio widget procesa la
tecla con su comportamiento nativo e inserta el salto de línea. Sin
Shift, Enter en un campo multilínea se sigue comportando exactamente
igual que en cualquier otro campo de la cadena (avanza al siguiente).

Arreglado en el mecanismo COMPARTIDO (no en `crud_generico.py` ni en
ninguna pantalla puntual): `instalar_enter_avanza_foco` lo usan
decenas de formularios de todo el sistema, así que cualquier campo
multilínea que alguno de ellos sume a su propia cadena queda cubierto
automáticamente, sin tener que tocar cada pantalla una por una ni
acordarse de repetir el arreglo en una pantalla nueva. Investigado cuáles
de los `QPlainTextEdit`/`QTextEdit` del sistema estaban realmente
afectados antes de tocar nada: la mayoría (Vista previa de Centro de
mensajería, Detalle de Lista de espera, el editor de Textos del
sistema, el Detalle de la grilla operativa) nunca pasaron por
`instalar_enter_avanza_foco` — ya aceptaban Enter nativo desde
siempre, sin este bug. Los únicos campos realmente afectados son los de
`tipo="texto_largo"` armados por `crud_generico.Campo` (el campo
"Mensaje" de Mensajes predefinidos y los tres `Campo texto_largo` de
`catalogos.py`), que sí pasan por el diálogo genérico con su cadena de
foco — quedan arreglados de rebote por este cambio central, sin tocar
`crud_generico.py`.

Tests nuevos en `tests/test_gui_widget_foco.py` (al nivel del
mecanismo compartido, mismo criterio que el resto del archivo — la
garantía es la misma en todos los formularios porque es la misma
clase): `test_shift_enter_en_campo_multilinea_inserta_salto_de_linea_
en_vez_de_avanzar` (Shift+Enter inserta el salto y el foco se queda en
el mismo campo) y `test_enter_solo_en_campo_multilinea_sigue_avanzando_
el_foco` (Enter sin Shift sigue avanzando sin agregar ningún salto).

## Foco: seleccionar todo el contenido al enfocar un campo prefijado (disponible para todo el sistema)

Pedido de la clienta al revisar `_DialogoAjustarSaldo` (Reinicio de
prueba): "que el importe esté seleccionado para empezar a escribir
encima y borrarlo a la vez, esto para todos los campos que requieran
texto a introducir por los usuarios... en todo el sistema". La regla de
Tab/Enter de más arriba (`instalar_enter_avanza_foco`) ya selecciona
todo al LLEGAR por Tab/Enter dentro de una cadena armada, pero no cubre
el foco automático que Qt le da al primer control enfocable de un
diálogo recién abierto (no es un evento de tecla, nunca dispara ese
filtro) — el caso real de `_DialogoAjustarSaldo`, que tiene un solo
campo editable.

`instalar_seleccionar_todo_al_enfocar(widget, parent=None)`
(`app/gui/widgets/foco.py`) es el mecanismo general: escucha
`FocusIn` en `widget` (por click, por Tab/Enter, o por `setFocus()`
llamado desde código) y selecciona todo su contenido con
`QTimer.singleShot(0, ...)` (un `selectAll()` inmediato queda pisado
por el reposicionamiento de cursor que hace Qt después de un click).
Sirve para cualquier widget con `.selectAll()` — `QLineEdit`,
`QDoubleSpinBox`/`QSpinBox`, `QDateEdit`, etc. Generalización del
mecanismo puntual que ya tenía `selector_profesional.py`
(`_SeleccionarTodoAlEnfocar`, sigue ahí sin tocar — cubre un caso propio
con dos widgets a escuchar) para que cualquier pantalla nueva lo use sin
duplicar la clase.

Aplicado por ahora solo en `_DialogoAjustarSaldo.spin_saldo` (Reinicio
de prueba) — queda disponible para sumarlo al resto de los formularios
del sistema caso por caso, mismo criterio que el resto de los cambios
de alcance general (no un barrido completo de una sola vez).

## F5 ("Refrescar"): reinicia desde cero, distinto de `showEvent`

Regla general confirmada en una auditoría completa de los ~24 métodos
`reiniciar()` del sistema (detalle pantalla por pantalla en
`docs/historial/general.md`): este atajo y `showEvent` son disparadores
DISTINTOS. Volver a entrar a una solapa (`showEvent`) no tiene por qué
perder un filtro que el operador ya eligió (ej. qué profesional estaba
mirando); el atajo sí es un pedido explícito de "empezar de cero" —
todos los filtros a su valor inicial y el foco al principio de la
cadena. Toda pantalla nueva con estado propio (filtros, selección) tiene
que mantener esta separación al armar su propio `reiniciar()`, no
mezclarlo con `showEvent`.

Pedido de la clienta (hilo "saldo actual"/atajos de teclado): la tecla
se corrió de F3 a F5 — "más asociado al refrescar que usan los
navegadores" — para dejar F3 libre como salto directo a una solapa (ver
abajo). El método (`VentanaPrincipal._reiniciar_solapa_activa`, que a su
vez llama a `reiniciar()` del panel más interno vía `_panel_mas_interno`)
no cambió, solo la tecla del `QShortcut`.

## F1-F12: leyenda completa de atajos, salto directo a una solapa

Pedido explícito de la clienta: además de F1 (Ayuda, `_mostrar_ayuda`),
F2 (Calculadora, `_abrir_calculadora`) y F5 (Refrescar, ver arriba), el
resto de las F quedan como atajo directo a una solapa puntual del
sistema — no la pantalla, la SOLAPA, en pantallas compuestas con varias:

- F3: Regulares (solapa "Reservas regulares" de la Seccion "Reservas")
- F4: Aisladas (solapa "Reservas aisladas" de "Reservas")
- F6: Grilla (solapa "Grilla semanal" de "Grilla y mensajería")
- F7: Mensajería (solapa "Centro de mensajería" de "Grilla y mensajería")
- F8: Predefinidos (solapa "Mensajes predefinidos" de "Grilla y mensajería")
- F9: Oferta (solapa "Oferta de consultorios" de "Disponibilidad")
- F10: Profesionales (solapa "Listado de profesionales" de "Profesionales")
- F11: Pagos (solapa "Registrar pagos" de la Seccion "Pagos")
- F12: Vista rápida (solapa "Vista rápida" del formulario "Vista rápida
  y configuración" de la Seccion "Espacio Ramos Consultorios" —
  actualizado en la reestructuración de formularios que dividió "Panel
  de control"; ver esa ronda más abajo para la cita completa de la
  clienta confirmando a cuál de las dos pantallas "Vista rápida y
  configuración" tenía que apuntar, ya que hay una por categoría)

Implementado con `VentanaPrincipal.ir_a_solapa(nombre_seccion,
texto_solapa)` (`app/gui/main_window.py`), que reusa `ir_a_seccion` (#22,
ya existía para el salto de botón "Confirmar reserva" de Lista de
espera) y después busca con `findChild(QTabWidget)` la solapa de ese
texto dentro de la Seccion — todas las pantallas compuestas de este
sistema arman su `QTabWidget` en el atributo `pestanas`, así que el
método es genérico y no hace falta tocarlo si se agrega una Seccion
nueva con el mismo patrón. `self._etiqueta_funciones` (barra de estado,
costado izquierdo) muestra la leyenda completa de las 12 teclas en el
orden pedido por la clienta.

## Indicador "Procesando..." para operaciones largas

Mecanismo compartido (`Procesando`, `app/gui/widgets/procesando.py` —
origen y caso real en `docs/historial/sistema.md`) para cualquier loop
sincrónico largo (ej. emitir todas las liquidaciones): `with
Procesando(self, "texto..."):` alrededor del loop, llamando a
`procesando.tick()` en cada vuelta — fuerza `QApplication.
processEvents()`, necesario porque Qt es de un solo hilo y si no el
cartel ni el resto de la ventana se repintarían hasta que el loop
termine. Se suma caso por caso a cualquier otro loop largo del sistema
que lo necesite (no es una instalación global).

## Metodología de trabajo

Revisión "uno por uno", pantalla por pantalla, con la clienta. Un cambio
de estilo se prueba primero en la pantalla que se está revisando; si lo
aprueba y es de alcance general, se sube a `estilos.py` para que aplique
a todas las que ya usan ese objectName (no hace falta retocar cada
pantalla). A veces se prueba algo y se desestima (ej. gris en los
botones) — en ese caso se revierte al valor anterior, no queda a mitad
de camino. Después de cada ronda: pyflakes limpio, suite completa sin
regresiones nuevas (ver más abajo los fallos preexistentes conocidos,
del entorno y no de la app), captura de pantalla con Qt offscreen/xvfb
para verificar visualmente antes de dar la pantalla por cerrada.

Las capturas que se le envían a la clienta se nombran
"{Sección} - {Formulario} - {Solapa}.png" (pedido explícito de la
clienta, para no tener que renombrarlas ella a mano) — ej. "Sistema -
Panel de control - Avance de período, backup, y vista rápida.png". Sección es
"Sistema"/"Operativa diaria" (las dos categorías del menú), Formulario
el nombre del `Seccion` del menú, Solapa el texto de la pestaña
mostrada (si la pantalla no tiene solapas, se omite esa tercera parte).

**Fallos conocidos, del sandbox/contenedor y no de la app:** hasta 10
tests pueden aparecer en rojo en este entorno sin ser una regresión
real — 7 por una particularidad de fuentes de este contenedor
(fontconfig/Carlito, calibración pixel a pixel de Reservas/Lista de
espera/Profesionales/Oferta/Placas) y 3 de `test_avance_mes.py` por el
reloj real del sandbox (dependencia de en qué mes real se corre la
suite). Investigación completa, lista exacta de los 10 nombres y por
qué no se tocan en `docs/historial/general.md` ("Fallos del
sandbox/contenedor, ajenos a la app"). Si reaparecen, no bloquean
cerrar una ronda.

Sumado en la ronda de redefinición de saldos: otros 3 tests de
`test_gui_mensajeria.py` (`test_marcar_enviada_emite_liquidacion_
genera_pdf_y_baja_a_gris`, `test_tildar_enviada_despues_de_ordenar_
afecta_al_profesional_correcto`, `test_categoria_x_gris_queda_al_final_
del_grupo_gris`) dependen del mismo reloj real del sandbox, por otra
vía: `_debe_recordar_fin_de_mes` (`app.negocio.mensajeria`) pasa un
profesional de gris a bordó cuando faltan pocos días reales para fin de
mes (`DiasAntesFinMesRecordatorioGeneral`), así que corriendo la suite
cerca de fin de mes estos tests (que asumen "gris") ven "bordo" en su
lugar. Confirmado con `git stash` que reproducen igual sin ningún
cambio de esta ronda — no es una regresión, mismo criterio que los
otros 10 ("si reaparecen, no bloquean cerrar una ronda").

## Ronda 2026-12-16: filtros de historial en Vacaciones/Extraordinarias, bloqueo de ausencias superpuestas, Fecha de nacimiento, alerta de documentación y bug de feriado duplicado en liquidaciones

Pedido de la clienta, en un solo mensaje con dos adjuntos (un PDF de una
liquidación real regenerada y una copia de su base de datos real,
`sistemadf.db`, usada para investigar y verificar el bug con datos
reales en vez de solo fixtures sintéticos):

### Vacaciones: filtro por defecto + check "Ver historial completo"

> "Quiero que solo aparezcan las vacaciones que afecten en forma total o
> parcial al mes en curso o posteriores por defecto, que haya un check
> para ver el historial completo, el check ubicalo a la derecha del
> cuadro de visualización de arriba de la grilla como está en la solapa
> de 'Reservas regulares'"

`_PanelVacaciones` (`app/gui/pantallas/novedades.py`) ya embebe un
`GrillaOperativaWidget` fijado a modo "regular" (`fijar_modo("regular")`)
con su fila de controles "Período:"/"Visualización:" — mismo mecanismo
que ya usa Reservas regulares para su propio check de historial, así que
se reutiliza tal cual `agregar_widget_fila_controles` (ya existía en
`app/gui/widgets/grilla_operativa.py`, sin tocar) para sumar
`self.check_ver_historial` a la derecha de "Visualización". Sin tildar
(default), `actualizar()` oculta las filas cuya `FechaHasta` sea anterior
al primer día del mes en curso; tildado, muestra todo. `reiniciar()`
(F3/F5) destilda el check — mismo criterio de "F5 reinicia, `showEvent`
no" que el resto del sistema.

Rompió 9 tests preexistentes que usaban fechas fijas "2026-09-xx" (el
reloj simulado del sandbox está en diciembre 2026, así que esas fechas
quedaron en el pasado respecto al mes en curso): se corrigieron tildando
`check_ver_historial` antes de verificar la tabla en los que su objetivo
real no era el filtro de fecha
(`test_columna_anio_calendario_de_vacaciones_queda_centrada`,
`test_vacaciones_fechas_desde_hasta_alineadas_a_la_derecha`,
`test_anular_vacacion_muestra_alerta_final_de_exito`,
`test_cancelar_vacacion_seleccionada_elimina`,
`test_tabla_vacaciones_muestra_todos_los_anios_y_filtra_por_profesional`,
`test_tabla_vacaciones_muestra_cupo_utilizado_junto_al_restante`,
`test_modificar_vacacion_seleccionada_anula_y_precarga_formulario`,
`test_modificar_vacacion_avisa_que_se_anulo_para_corregir_y_reconfirmar`,
`test_cancelar_vacacion_bloqueada_por_aislada_muestra_advertencia`).

Tests nuevos en `tests/test_gui_novedades.py`:
`test_check_ver_historial_vacaciones_existe_a_la_derecha_de_visualizacion`,
`test_check_ver_historial_vacaciones_oculta_por_defecto_lo_anterior_al_mes_en_curso`,
`test_f3_en_vacaciones_resetea_el_check_ver_historial`.

### Ausencias: bloquear carga superpuesta entre vacación/licencia/ausencia

> "Para cualquier tipo de ausencia, ya se vacación, licencia o motivo
> personal, si yo le intento cargar por duplicado a un profesional por
> error algo que tenía cargado previamente sin importar el tipo de
> ausencia registrada, sino el período que se carga, quiero que emita
> una validación y que bloquee la carga por superponerse en forma total
> o parcial con lo que estaba cargado de antemano."

Nueva función `verificar_no_superposicion_ausencias(conn, id_profesional,
fecha_desde, fecha_hasta)` en `app/negocio/ausencias.py`: revisa las
tres tablas (`Vacacion`, `Licencia`, `Ausencia`) buscando cualquier
registro del mismo profesional cuyo rango se solape (total o
parcialmente) con el nuevo período, y si encuentra uno levanta
`ValueError` nombrando qué tabla y qué fechas chocan — a diferencia de
la mayoría de las validaciones del sistema (que solo avisan), esta
BLOQUEA, como pidió la clienta explícitamente. Se llama desde
`crear_vacacion` y `crear_licencia` (antes de `simular_*`, y en
`crear_licencia` después de resolver la `fecha_hasta` automática para
los tipos no manuales) y desde el propio `crear_ausencia`.

`crear_ausencia` sumó un parámetro `verificar_superposicion: bool =
True`: el flujo automático de reubicación
(`reservas.py::_registrar_ausencia_por_reubicacion`, disparado cuando una
reserva aislada desplaza un turno regular y el operador marca "Es
reubicación") también llama a `crear_ausencia` y puede generar
legítimamente una ausencia el mismo día en otro consultorio — bloquearla
ahí sería una regresión, así que ese único llamado pasa
`verificar_superposicion=False`; el panel manual de "Ausencias" (y los
nuevos llamados desde Vacaciones/Licencias) usan el default `True`.

Tests nuevos: `tests/test_ausencias.py`
(`test_crear_ausencia_bloquea_si_se_superpone_con_vacacion_ya_cargada`,
`test_crear_ausencia_bloquea_si_se_superpone_con_licencia_ya_cargada`,
`test_crear_ausencia_sin_superposicion_real_no_bloquea`,
`test_crear_ausencia_no_bloquea_por_una_de_otro_profesional`,
`test_crear_ausencia_por_reubicacion_no_bloquea_pese_a_superponerse`),
`tests/test_vacaciones.py`
(`test_crear_vacacion_bloquea_si_se_superpone_con_ausencia_ya_cargada`),
`tests/test_licencias.py`
(`test_crear_licencia_bloquea_si_se_superpone_con_vacacion_ya_cargada`,
`test_crear_licencia_bloquea_si_se_superpone_con_ausencia_ya_cargada`).

### Reservas extraordinarias: check de historial + foco tras cargar

> "Agregame un check de 'Ver el historial completo', por defecto sin
> seleccionar, asi solo muestra lo del mes en curso en adelante, con el
> check se para en el día de hoy, pero pone a disposición las reservas
> anteriores para ser consultadas" / "Que cuando se cargue una reserva
> el foco pase el inicio de la cadena nuevamente"

Mismo patrón que Vacaciones, pero `_PanelReservaExtraordinaria`
(`app/gui/pantallas/reservas.py`) no tiene `GrillaOperativaWidget`, así
que el check se arma con un `QHBoxLayout` propio encima de la tabla
(alineado a la derecha). El foco: `_resetear_formulario()` (ya llamado
al final de `_crear()`) suma `self.combo_profesional.setFocus()` al
final, calcando exactamente lo que ya hace la versión de Reservas
aisladas.

Tests nuevos en `tests/test_gui_reservas.py`:
`test_crear_reserva_extraordinaria_devuelve_el_foco_al_selector_de_profesional`,
`test_check_ver_historial_extraordinaria_oculta_por_defecto_lo_anterior_al_mes_en_curso`,
`test_f3_en_extraordinaria_resetea_el_check_ver_historial`.

### Profesionales: Fecha de nacimiento -30 años por defecto, alerta de documentación

> "Cuando se agregue un registro, o mientras el campo 'Fecha de
> nacimiento' esté vacío, que la fecha seleccionada por defecto sea 30
> años anterior al día en curso" / "Alerta de proceso exitoso al cargar
> un archivo de documentación"

`crud_generico.py::Campo` suma `default_hace_anios: int | None`,
generalización de `default_hoy` (que fija HOY como valor real cuando el
campo está vacío) a "hoy menos N años" — a diferencia de
`anio_calendario_inicial` (que solo reposiciona el año visible del
calendario emergente sin fijar ningún valor). El campo `FechaNacimiento`
de Profesionales pasa de `anio_calendario_inicial=2000` a
`default_hace_anios=30`. `_agregar_documento` suma
`QMessageBox.information(..., "Archivo cargado con éxito.")` al final
del camino exitoso.

Tests: `tests/test_crud_generico.py` sin regresiones (36 passed).
`tests/test_profesionales.py`:
`test_fecha_nacimiento_sin_cargar_arranca_30_anios_atras`,
`test_fecha_nacimiento_se_puede_vaciar_igual`,
`test_fecha_nacimiento_calendario_arranca_30_anios_atras_en_un_alta_nueva`,
`test_fecha_nacimiento_ya_cargada_no_usa_el_default_de_30_anios`,
`test_agregar_documento_muestra_alerta_de_exito`.

### Bug de liquidaciones: feriado descontado dos veces en licencias/vacaciones

> "SI yo cargara una licencia médica, vacación, o ausencia alguna que se
> descuente de la liquidación del profesional, si dentro del período que
> cargo hay feriado registrados que no los vuelva a descontar. Recién le
> cargué una licencia a una profesional, puse desde el 23/12 hasta el
> 31/12, le descontó el feriado (o dia especial) del 31/12 que tengo
> cargado dentro de ese mismo item cuando ya estaba descontado por otro
> lado. Adjunto un PDF de la liquidación regenerada con ese descuento
> para que verifiques"

Investigado contra la base real adjuntada (Profesional #16, Gabriela
Icutza, licencia 23/12–31/12/2026, reserva regular miércoles 9-21hs y
viernes 15-21hs): `valor_regular_por_rango_dias`
(`app/negocio/valores.py`, función compartida por los 4 puntos que
congelan o prorratean `ValorBonificado`: `licencias.py`, `vacaciones.py`
y dos usos dentro de `liquidaciones.py::_prorratear_valor_bonificado`)
contaba TODOS los días del rango que coincidían con un día de reserva
regular, sin excluir los que ya son feriado relevante
(`es_feriado_relevante`, ya usada aparte por
`liquidaciones.py::_calcular_descuentos_feriados` para armar la línea
"Descuento por feriado") — el viernes 25/12 (Navidad) quedaba descontado
DOS veces: una por la línea de feriado, y otra de más dentro del
`ValorBonificado` congelado de la licencia. Con los datos reales:
`ValorBonificado` pasó de $147.775,92 (con el bug) a $121.086,72
(correcto, excluyendo el 25/12), y el total de la liquidación de
$235.008,00 a $261.698,00 — coincide con el cálculo manual.

Arreglado en la raíz: `valor_regular_por_rango_dias` ahora salta
(`continue`) cualquier día que `es_feriado_relevante` marque como
feriado, antes de sumarle su valor — corrige de rebote los 4 puntos que
dependen de la función, sin tocar cada uno por separado.

Nueva migración `_recalcular_vacaciones_y_licencias_con_feriado_duplicado`
(`app/db/migraciones.py`): recorre todos los profesionales con
vacaciones o licencias cargadas y llama a
`recalcular_vacaciones_profesional`/`recalcular_licencias_profesional`
(ya existentes) — ambas se restringen solas a lo "agendado" (no
finalizado), así que el historial ya cerrado queda intacto. Sin
bandera de "ya corrida": recalcular con la fórmula correcta siempre da
el mismo resultado correcto, es naturalmente idempotente. Verificada de
punta a punta contra una copia de la base real: el `ValorBonificado` de
la licencia de Gabriela Icutza pasa de 147775.92 a 121086.72 al correr
`aplicar_migraciones`.

Tests nuevos: `tests/test_vacaciones.py`
(`test_vacacion_no_bonifica_de_mas_un_dia_que_ya_es_feriado`),
`tests/test_licencias.py`
(`test_licencia_no_bonifica_de_mas_un_dia_que_ya_es_feriado`),
`tests/test_migraciones.py`
(`test_aplicar_migraciones_recalcula_licencia_y_vacacion_con_feriado_duplicado`,
`test_aplicar_migraciones_no_toca_licencia_ya_finalizada`,
`test_aplicar_migraciones_recalcula_licencia_es_idempotente`).

### Resultado de la ronda

pyflakes limpio en todos los archivos tocados. Capturas con Qt offscreen
verificadas: check de Vacaciones a la derecha de "Visualización", check
de Reservas extraordinarias arriba de la tabla, y "Fecha de nacimiento"
en el alta de Profesionales mostrando "16-12-1996" (30 años antes del
día simulado, 16-12-2026). Suite dirigida
(`test_ausencias.py`/`test_vacaciones.py`/`test_licencias.py`/
`test_gui_novedades.py`/`test_gui_reservas.py`): 436 passed, 2 failed
(los 2 fallos son el mismo problema preexistente de calibración de
fuentes del sandbox ya documentado arriba, confirmado reproducible sin
ningún cambio de esta ronda).

## Ronda 2026-12-22: orden de Licencias, mensaje de horas aisladas, unificación del check de historial en seis pantallas

### Licencias: orden por fecha próxima + código de profesional (tabla y PDF)

> "Que las licencias se ordenen en la tabla de más próximo arriba a lo
> que viene después luego, de la misma manera se tienen que trasladar
> al PDF de las liquidaciones" / "En caso de igualdad de fechas que sea
> por código de profesional el siguiente criterio."

`_PanelLicencias.actualizar()` (`novedades.py`) pasa de "más nueva
primero" a `FechaDesde` ascendente (empate: código de profesional). El
mismo orden se traslada al PDF: `_calcular_descuento_licencias`
(`liquidaciones.py`) — que alimenta `Liquidacion.descuento_licencias`,
iterado tal cual por `liquidacion_pdf.py` — ahora devuelve la lista ya
ordenada por `(FechaDesde, código)`, duplicando en chico (sin
importarlo) el orden natural de código que ya usa
`app.gui.widgets.orden_tabla.clave_orden_codigo`, para no hacer que
`negocio` dependa de `gui`. Relevante cuando un R consolida las
licencias de sus E (`ids_consolidados` siempre devuelve primero al R,
pero el orden final tiene que ser por fecha, no por ese orden de
consolidación).

Tests: `tests/test_gui_novedades.py`
(`test_tabla_licencias_orden_por_defecto_fecha_mas_proxima_arriba`,
renombrado del anterior "...fecha_mas_nueva_primero"),
`tests/test_liquidaciones.py`
(`test_descuento_licencias_se_ordena_por_fecha_y_luego_codigo_de_profesional`,
con un R y su E para probar el desempate contra el orden de
`ids_consolidados`).

### Mensaje de horas aisladas: "Pagos registrados" al final de la cuenta

> "Quiero que item que dice 'Pagos registrados en el mes en curso' sea
> el último de la cuenta, justo antes de la linea que informa el saldo
> a abonar. Todos los items que conforman la cuenta deben estar antes."

`mensaje_detalle_reserva_aislada` (`mensajes.py`): el bloque de pagos
registrados (antes el paso 4, antes del ítem libre) pasa a ir después
del ítem libre (ahora paso 4, pagos paso 5) — el cálculo de
`SALDO A ABONAR` en sí no cambia (sigue viniendo de
`saldo_actual_aislada`, independiente del orden de las líneas de
texto).

Test nuevo: `tests/test_mensajes.py`
(`test_detalle_aislada_pagos_registrados_queda_ultimo_antes_del_saldo`).

### Check "Ver historial completo": unificación de texto, posición y criterio en las seis pantallas con grilla

> "Usando el criterio que se ve en la solapa 'Reservas regulares'
> quiero replicar y reubicar el check que dice 'Ver historial completo'
> en varias solapas del sistema. Tiene que estar ubicado en la misma
> posición, en la derecha del cuadro de selección de visualización. La
> etiqueta de check debe decir 'Ver reservas anteriores (historial
> completo)'. [...] Esto se debe replicar a las solapas 'Reservas
> aisladas' como reubicación del check, y como creación del check a las
> solapas 'Vacaciones', 'Licencias', 'Ausencias por motivos varios'. En
> la solapa 'Reservas extraordinarias' no hay grilla, igual creame el
> check abajo del botón cancelar reserva con el mismo comportamiento."

Antes de tocar código se le pidió a la clienta precisar el criterio de
corte exacto (Reservas regulares/Vacaciones ocultan por "mes en curso o
posteriores"; Reservas aisladas, en cambio, oculta por "hoy" exacto y
al tildar el check hace scroll a la fila de hoy) — respuesta: "Reservas
regulares y aisladas: sin cambios, sigue como hasta ahora. Vacaciones,
licencias y Ausencias por motivos varios: sin el check seleccionado que
muestre a partir del primer día del mes en curso [...] con el check
seleccionado que se ponga a disposición lo anterior para ser mostrado,
seleccionado el primer registro del mes en curso. [...] Reservas
extraordinarias: que muestre la primer reserva del mes en curso si el
nuevo check está deseleccionado" — y, sobre si el tildado debe hacer
scroll automático a ese primer registro en las pantallas nuevas/
reubicadas: "Sí, agregar ese scroll automático a todas" (menos
Regulares/Aisladas, que no cambian).

Resultado, pantalla por pantalla:

- **Reservas regulares**: sin cambios de criterio ni posición — solo se
  le renombra la etiqueta a "Ver reservas anteriores (historial
  completo)" (antes "Ver historial completo"), referencia que copian
  todas las demás.
- **Reservas aisladas**: el check `check_mostrar_todas` se reubica de
  debajo del filtro de Profesional (con su propia línea divisoria,
  ahora eliminada) a la derecha del combo "Visualización" de la grilla
  (`agregar_widget_fila_controles`, el mismo mecanismo de Regulares) —
  se saca también de la cadena de foco explícita de esa columna
  (`_foco_filtros_grilla`), mismo criterio que el resto de las
  pantallas con esta grilla (el check de historial nunca forma parte de
  una cadena de Tab/Enter). El criterio de filtrado (hoy exacto + scroll
  a hoy al tildar) no se toca. Etiqueta renombrada igual que el resto.
- **Reservas extraordinarias**: etiqueta renombrada; el check se mueve
  de su propia fila arriba de la tabla a debajo del botón "Cancelar
  reserva" (no hay grilla acá). Se suma scroll automático al primer
  registro del mes en curso al tildarlo (antes solo mostraba/ocultaba
  filas, sin mover el scroll) — mismo mecanismo que ya usa Aisladas,
  anclado al mes en curso en vez de a hoy exacto (coincide con el
  criterio de esta pantalla).
- **Vacaciones**: etiqueta renombrada; se suma el mismo scroll
  automático al primer registro del mes en curso al tildar el check (el
  filtro de mes en curso/posteriores ya existía de la ronda anterior).
- **Licencias**: check nuevo (antes no tenía ninguno), mismo mecanismo
  y posición que Vacaciones — oculta por defecto lo anterior al mes en
  curso, tildado muestra todo y hace scroll al primer registro vigente.
- **Ausencias por motivos varios**: check nuevo, mismo mecanismo que
  Vacaciones/Licencias. Pedido adicional de la clienta en la misma
  ronda — "que la tabla de Ausencias por motivos varios se ordene por
  fecha como en reservas aisladas o regulares" — el orden por defecto
  pasa de (código de profesional, luego fecha) a (`FechaDesde`
  ascendente, luego código), igual criterio que el nuevo orden de
  Licencias.

`F3`/`F5` (`reiniciar()`) destildan el check nuevo/reubicado en las
cuatro pantallas que lo tenían o lo suman, mismo criterio que el resto
del sistema.

Rompió varios tests preexistentes de Licencias/Ausencias con fechas
fijas "2026-09-xx" (ahora en el pasado respecto al mes en curso real del
sandbox) al quedar ocultas por el nuevo filtro por defecto — se
corrigieron tildando `check_ver_historial` antes de la aserción
afectada (mismo criterio que la corrección análoga de Vacaciones en la
ronda anterior), incluido un caso donde hace falta volver a tildarlo
después de reentrar a la solapa (`showEvent`/`reiniciar()` también lo
destilda).

Tests nuevos: `tests/test_gui_novedades.py`
(`test_check_ver_historial_licencias_existe_a_la_derecha_de_visualizacion`,
`test_check_ver_historial_licencias_oculta_por_defecto_lo_anterior_al_mes_en_curso`,
`test_f3_en_licencias_resetea_el_check_ver_historial`,
`test_check_ver_historial_ausencias_existe_a_la_derecha_de_visualizacion`,
`test_check_ver_historial_ausencias_oculta_por_defecto_lo_anterior_al_mes_en_curso`,
`test_f3_en_ausencias_resetea_el_check_ver_historial`,
`test_tabla_ausencias_orden_por_defecto_es_por_fecha`),
`tests/test_gui_reservas.py`
(`test_check_mostrar_todas_etiqueta_unificada_y_a_la_derecha_de_visualizacion`,
`test_check_ver_historial_extraordinaria_etiqueta_unificada_y_debajo_de_cancelar`).

### Liquidaciones simuladas: "no generaba para categoría C"

> "No me generó una liquidación de un profesional categoría C, si de
> uno R. Se podría simular liquidación de cualquier categoría de
> profesional."

Investigado a fondo (combo de profesional, cascada de ubicación,
`calcular_liquidacion_simulada`, `generar_pdf_liquidacion_simulada`) sin
lograr reproducir ninguna falla — la solapa ya está abierta a cualquier
categoría desde una ronda de octubre (`ceaa964`, "Liquidaciones
simuladas: abrir a todas las categorías, anonimizar unidad para C"), y
un caso de prueba manual con un profesional C genera el PDF sin
problemas. A pedido explícito de la clienta ("Desestimá el comentario,
cuando vuelva a aparecer te lo recuerdo") queda sin tocar por ahora.

### Resultado de la ronda

pyflakes limpio en todos los archivos tocados. Suite dirigida
(`test_gui_novedades.py`/`test_gui_reservas.py`): 382 passed, 2 failed
(los 2 fallos de calibración de fuentes del sandbox ya documentados
arriba).

## Ronda 2026-12-28: Reservas aisladas, Pagos valor absoluto, mensaje grupal rediseñado, nuevos parámetros de días, cupo anual de vacaciones en el PDF

Pedido de la clienta, en un solo mensaje con varios puntos. Uno quedó
pendiente (ver abajo), el resto se implementó esta ronda.

### Horas aisladas para imputar al siguiente período: investigado, no reproducido (pendiente)

> "Confirmalo, pero creo que me pone como Situación regular en verde en
> el centro de mensajería, no regenera el PDF, pero no tendría que
> salir del gris la situación del profesional si es que ya se envió el
> archivo, ya que el movimiento afecta al período siguiente."

Investigado a fondo: reproducido el escenario exacto (R directo y E
redirigido a su cabeza R, con la liquidación del mes ya "Enviada",
cargando una aislada imputada a "Período siguiente") tanto a nivel de
negocio (`_resolver_periodo_imputar`/`regenerar_si_corresponde`) como con
el flujo completo de la pantalla real (`_PanelReservaAislada._crear()`,
con `qtbot`) — en todos los casos el color se mantuvo en gris y no se
tocó la liquidación del mes en curso, sin lograr reproducir el salto a
verde. El guard de `_resolver_periodo_imputar` (`periodo_real <=
periodo_actual`) ya bloquea por completo cualquier regeneración para un
período genuinamente futuro, consistente con el fix de una ronda
anterior (bug de Laura Garrido R51, `_aisladas_periodo`). A pedido de la
clienta, consultada sobre cómo seguir, queda pendiente por ahora (no se
tocó código) — se retoma si vuelve a reproducirse con más detalle del
caso real.

### Reservas aisladas: el check de historial selecciona la fila, no solo la escrolea

> "Al clicquear en 'Ver reservas anteriores...' en la tabla tiene que
> quedar seleccionada y a la vista la primer reserva del día de la
> fecha si es que la hubiera, o bien la primer reserva posterior si ese
> día no hubiera ninguna"

El mecanismo de scroll ya existente (`indice_hoy`, primer índice con
`Fecha >= hoy`) ya resolvía exactamente ese criterio — solo faltaba
seleccionar la fila, no solo escrolear hasta ella.
`_PanelReservaAislada.actualizar()` (`app/gui/pantallas/reservas.py`)
suma `self.tabla.selectRow(indice_hoy)` junto al `scrollToItem` ya
existente.

Tests nuevos en `tests/test_gui_reservas.py`:
`test_check_mostrar_todas_aisladas_selecciona_la_reserva_de_hoy` (hoy
tiene una reserva de por medio: esa queda seleccionada, ni la anterior
ni una posterior) y
`test_check_mostrar_todas_aisladas_selecciona_la_primera_posterior_si_hoy_no_tiene`
(sin ninguna reserva exactamente hoy: la primera posterior).

### Pagos: el cuadro "Monto" siempre toma valor absoluto

> "Quiero que en el cuadro 'Monto' ya sea si pongo el número en
> negativo o en positivo, en el cuadro quede cargado como positivo
> siempre [...] Resumiendo, no importa como pongo un número, si
> negativo o positivo, cuando esté cargado toma el valor absoluto, eso
> es lo que queda, y luego ese valor lo descuenta de la cuenta del
> profesional. [...] Unico cambio en la solapa, no implica cambio en
> otras solapas."

Acotado a "Registrar pagos" (`_PanelRegistrarPago`), no a "Modificar
pago" ni a otros `_SpinMonto` del sistema (Cargos especiales, etc.).
Nueva subclase `_SpinMontoAbsoluto(_SpinMonto)` (`app/gui/pantallas/
pagos.py`) que sobreescribe `valueFromText` (cubre el camino real,
tipear en el campo) y `setValue` (cubre cualquier `setValue()` directo
desde código — `reiniciar()`, y los tests existentes) para que el valor
que queda cargado en el cuadro sea siempre `abs()`, sin importar el
signo. El rango del spin pasa de `(-100_000_000, 100_000_000)` a `(0,
100_000_000)`. El monto que de verdad se registra y resta de la cuenta
sigue siendo negativo como hasta ahora: `_registrar()` pasa `monto =
-self.spin_monto.value()` a `registrar_pago`, y `_actualizar_saldos()`
resta en vez de sumar — con esto, el comportamiento resultante para
cualquier test que ya cargaba un monto negativo con `setValue(-N)`
(ahora coercionado a `N` en el cuadro, y re-negado al registrar) da
exactamente `-N` como antes, sin romper ningún test existente. El único
test que SÍ contradecía el nuevo pedido explícito
(`test_registrar_pago_positivo_suma_saldo_actual`, que verificaba que un
monto tipeado en positivo SUMABA) se renombró y reescribió
(`test_registrar_pago_con_monto_tipeado_en_positivo_tambien_descuenta_saldo_actual`)
para confirmar que ahora también resta. Test nuevo:
`test_spin_monto_registrar_pagos_siempre_toma_valor_absoluto` (prueba
tanto `valueFromText` como `setValue` directo).

### Mensaje grupal: reformateado con negrita/itálica y nuevo texto, día de envío y día límite configurables

Pedido con un mensaje modelo completo, con instrucción explícita de
"considerar las variables y los formatos de negrita e itálica" del
texto mandado. Nueva estructura en `DEFAULT_GRUPAL`
(`app/negocio/plantillas_texto.py`): título fijo `*_RECORDATORIOS
VARIOS_*` (ya no incluye el mes), secciones en itálica con el mismo
estilo "ficha" de WhatsApp (`_CIERRE DE RESERVAS_ 👇`, `_ENVÍO DE
LIQUIDACIONES_👇`, `_FERIADOS DE {MES}_ 👇` — sin la palabra "MES" que
tenía antes), viñetas con "•" en vez de "*", fechas resaltadas en
negrita (`*{día} {fecha}*`), y una nueva línea sobre la tolerancia de
deuda ("con una deuda máxima de {tolerancia} al momento de la
emisión" — `tolerancia` sale de `Configuracion.ToleranciaDeudaDescuento`
en vivo, no hardcodeado) y otra sobre plazo excepcional para quien tenga
dificultades puntuales. `_texto_feriados_grupal`
(`app/negocio/mensajes.py`) separa la lista de fechas (en negrita) de la
lista de tipos, para que singular/plural ("se descontará"/"se
descontarán") quede bien gramaticalmente sin importar cuántos feriados
haya ese mes. Variables nuevas: `mes_que_cierra` (el mes que se está
cerrando, en minúscula) y `tolerancia`; se sacan `mes_mayus`/`nos_o_me`
(ya no se usan en esta plantilla — siguen existiendo para otras).

**Parámetros nuevos** (pedido en el mismo mensaje, "ya que estamos"):
antes de implementar se investigó si ya existían — no había nada
(`DiasEnvioLiquidacionesRemanentes` es para OTRO mensaje, "Situación 1"
remanente, no para el cierre/envío del mensaje grupal). Dos columnas
nuevas en `Configuracion` (`DiaEnvioLiquidaciones` INTEGER DEFAULT 1,
`DiaLimiteInformarCambios` INTEGER DEFAULT 31 — ambas con migración
`ALTER TABLE` vía `_COLUMNAS_NUEVAS`), expuestas en "Espacio Ramos
Consultorios → Vista rápida y configuración → Valores y liquidación"
("Día del mes siguiente para enviar las liquidaciones" / "Último día
del mes en curso para informar cambios"). El default de cada una
reproduce EXACTO el comportamiento de siempre (día 1 del mes siguiente
/ último día real del mes que cierra, vía `min(dia_configurado,
ultimo_dia_mes(...).day)`, mismo criterio de clamping que
`DiaPlazoExtendidoAutomatico`). Nuevo helper compartido
`_fecha_cierre_y_envio(conn, periodo_liquidacion)`
(`app/negocio/mensajes.py`), usado tanto por `mensaje_grupal` como por
`mensaje_recordatorio_fin_de_mes` (que "repite, casi textual, las
secciones de Mensaje grupal" según su propio docstring) — las dos
mensajes hablan del mismo cierre/envío real, así que no podían quedar
con cálculos independientes.

Tests actualizados en `tests/test_mensajes.py`/`tests/
test_plantillas_texto.py`/`tests/test_gui_mensajeria.py` (texto viejo
reemplazado por el nuevo formato); ninguno de `test_recordatorio_fin_de_
mes_*` necesitó tocarse (los defaults reproducen el comportamiento
exacto de antes).

### PDF de Liquidaciones: nueva sección "Cupo anual por vacaciones"

> "Luego de la sección 'Recordatorios varios para el profesional' poner
> otra sección antes de la grilla que diga 'Cupo anual por
> vacaciones'" — con 4 puntos: cupo reconocido (en letras, "Dos semanas
> por año calendario"), % utilizado y % disponible del período (en
> vivo, por profesional), y una referencia al punto 3 de Condiciones y
> normas. Se oculta con el mismo check "Ocultar condiciones de
> Vacaciones/Licencias en el PDF" que ya oculta el punto 3.

Nueva función `_cupo_vacaciones` (`app/pdf/liquidacion_pdf.py`), armada
entre "Recordatorios varios para el profesional" y la grilla de
disponibilidad. El cupo reconocido sale de
`Configuracion.SemanasVacacionesMaximasPorAnio` convertido a letras
(nuevo `entero_en_letras`, wrapper público de `app.pdf.numeros_en_
letras._entero_en_letras`, ya existía para montos en pesos — "una
semana" singular a mano para el caso 1, ya que "uno" no concuerda en
género con "semana"). Los dos porcentajes salen de
`cupo_restante_actual` (`app.negocio.vacaciones`, el mismo cálculo "en
vivo" que ya usa la pantalla de Vacaciones) — el año de referencia es
el de `fecha_actual(conn)` (el año en el que se GENERA/envía el PDF),
no el del período que cubre la liquidación: para cuando el profesional
recibe el archivo, el cupo que le importa es el del año en curso, no el
del mes ya cerrado que se está liquidando.

También se actualizó el texto del punto 3) VACACIONES de "Condiciones y
normas" (catálogo `CondicionNorma`) a la redacción nueva que dio la
clienta completa, con los nuevos matices (uso continuo o fraccionado,
plazo para informar el período elegido, cálculo del cupo por incidencia
económica, y qué pasa al agotarlo). Actualizado en `CONDICIONES_NORMAS`
(`app/db/seed.py`, para una base nueva) y migración nueva
`_actualizar_texto_condicion_vacaciones` (`app/db/migraciones.py`, para
una base ya sembrada — mismo criterio que `_fijar_concepto_pacientes_de_
celeste`: el `UPDATE` pisa específicamente el texto VIEJO de fábrica,
nunca cualquier valor actual, así que una personalización de la
clienta a mano queda intacta).

Tests nuevos en `tests/test_pdf_liquidacion.py`
(`test_cupo_anual_por_vacaciones_aparece_entre_recordatorios_y_la_grilla`,
`test_cupo_anual_por_vacaciones_refleja_el_consumo_real_del_profesional`,
`test_cupo_anual_por_vacaciones_se_oculta_con_el_check_de_ocultar_condiciones`,
`test_cupo_anual_por_vacaciones_usa_las_semanas_configuradas`) y en
`tests/test_migraciones.py`
(`test_aplicar_migraciones_actualiza_el_texto_viejo_de_vacaciones_en_condiciones_y_normas`,
`test_aplicar_migraciones_no_pisa_una_personalizacion_del_texto_de_vacaciones`,
`test_aplicar_migraciones_sin_tabla_condicion_norma_no_rompe_texto_de_vacaciones`).

### PDF de Liquidaciones/Disponibilidad: nueva línea aclaratoria en la sección de grilla

> "Abajo de la aclaración que comienza con 'Horarios flexibles...' poner
> otra línea más que diga 'Grilla de carácter orientativo: la ocupación
> es dinámica y puede variar constantemente. Por lo tanto, ante
> cualquier duda o interés particular, se recomienda consultar con el
> administrador para obtener información actualizada y una respuesta
> más precisa.'"

Una sola línea nueva en `secciones_disponibilidad`
(`app/pdf/grilla_pdf.py`, función compartida por el PDF de
Disponibilidad standalone y por la sección "Disponibilidad" embebida en
el de Liquidación — confirmado por su propio docstring antes de tocar
nada, así que el cambio aplica a los dos PDF de una sola vez). Test
nuevo en `tests/test_grilla_pdf.py`:
`test_secciones_disponibilidad_incluye_aclaracion_de_caracter_orientativo`.

### Resultado de la ronda

pyflakes limpio en todos los archivos tocados. Verificación visual con
Qt offscreen/xvfb: campo Monto de Pagos mostrando positivo pese a
cargarse en negativo (con el "Nuevo saldo" restando igual que antes),
selección de la fila de hoy en Reservas aisladas al tildar el check,
los dos parámetros nuevos en "Valores y liquidación", y la sección
"Cupo anual por vacaciones" en el PDF de Liquidación entre
"Recordatorios varios" y la grilla. Suite completa: 4085 passed, 13
failed (los 13 fallos son los mismos ya documentados arriba como
preexistentes del sandbox — 7 de calibración de fuentes, 3 de
`test_avance_mes.py`, 3 de `test_gui_mensajeria.py` — confirmados
reproducibles sin ningún cambio de esta ronda).

## Ronda 2026-12-28 (2): Pagos categoría A, vacaciones que cruzan de mes, mensaje grupal y recordatorio de fin de mes

Pedido de la clienta, en un solo mensaje con varios puntos.

### Pagos: clipboard combina Detalle reserva + agradecimiento para categoría A

> "Si el pago es de un profesional categoría A quiero me regenere el
> detalle del mes y me lo carge en el portapapeles con el mensaje de
> agradecimiento al final separado por una linea en blanco, en lugar de
> solo el mensaje de agradecimiento que está cargado actualmente. Esto
> es solo para los profesionales categoría A, el resto sin cambios,
> como hasta ahora."

`_PanelRegistrarPago._actualizar_portapapeles_si_es_aislada`
(`app/gui/pantallas/pagos.py`) ya armaba el "Detalle reserva" del mes en
curso para categoría A y lo copiaba al portapapeles; al procesar un
pago por transferencia, `_registrar()` lo pisaba después con
`mensaje_agradecimiento_transferencia` (sin relación con la categoría).
Se extrajo `_texto_detalle_aislada_o_none(id_profesional)` (devuelve
`None` para cualquier categoría que no sea A, o si
`mensaje_detalle_reserva_aislada` no tiene nada que armar) para poder
reusar ese mismo cálculo en los dos puntos sin duplicarlo: `_registrar()`
ahora arma el agradecimiento y, si hay detalle (categoría A), deja los
dos juntos en el portapapeles (`detalle\n\nagradecimiento`); para el
resto de las categorías sigue copiando solo el agradecimiento, igual
que antes.

Test nuevo en `tests/test_gui_pagos.py`:
`test_registrar_pago_por_transferencia_a_profesional_aislada_combina_detalle_y_agradecimiento`.

### Vacaciones: período que cruza de mes descuenta completo en el primer mes

> "Si yo cargo un período que toma mas de un mes, por ejemplo desde el
> 1/1 hasta el 14/2... por defecto quiero que el descuento se haga
> dentro del primer mes, es decir al principio y no al final. [...] el
> período queda registrado para tener en cuenta la disponibilidad del
> consultorio pero ya sin impacto económico en la reserva [del mes
> siguiente]. Si yo quisiera que el descuento se cargue en febrero,
> tendría que cargar como ausencia el período de enero, y como vacación
> lo de febrero."

Investigado antes de tocar nada: `_calcular_descuento_vacaciones`
(`app/negocio/liquidaciones.py`) prorrateaba el `ValorBonificado` ya
congelado de cada `Vacacion` entre los meses que cruzaba, ponderado por
el bruto de horas reservadas que caía en cada uno (vía
`_prorratear_valor_bonificado`, función compartida con Licencias) — un
período 1/1 al 14/2 terminaba descontando una parte en enero y otra en
febrero, nunca todo de entrada. Cambiado solo en
`_calcular_descuento_vacaciones` (Licencias, pedido no mencionado por
la clienta en esta ronda, sigue prorrateando igual que antes con
`_prorratear_valor_bonificado` sin tocar): en vez de prorratear por
intersección de rango, compara el mes calendario de `FechaDesde` de la
vacación contra el mes que se está liquidando (`primer_dia`, siempre el
primer día de ese mes) — si coinciden, descuenta el `ValorBonificado`
completo; si no, cero. El período (`FechaDesde`/`FechaHasta`) no se
toca, así que `tiene_vacacion` sigue liberando el consultorio en todo
el rango real — sin impacto económico fuera del primer mes es
exactamente el pedido.

Dos tests preexistentes que verificaban el prorrateo viejo entre dos
meses se reescribieron para el nuevo criterio (sin perder la cobertura
de "no se duplica el descuento al cruzar de mes/año", ahora expresada
como "todo en el primer mes, cero en el segundo"):
`test_descuento_vacaciones_al_cruzar_fin_de_mes_se_carga_entero_en_el_primer_mes`
(ex `..._no_se_duplica_al_cruzar_fin_de_mes`) y
`test_descuento_vacaciones_al_cruzar_fin_de_anio_en_registro_viejo_se_carga_en_el_primer_mes`
(ex `..._no_se_duplica_al_cruzar_fin_de_anio_en_registro_viejo`). Test
nuevo calcando el caso de ejemplo exacto de la clienta (1/1 al 14/2):
`test_descuento_vacaciones_periodo_de_mas_de_un_mes_no_tiene_impacto_economico_en_el_segundo_mes`.

### Parámetro "Último día del mes para informar cambios": confirmado el clampeo en meses cortos

> "Si está seteado en 31 pero el mes tiene 30 días, informa 30, ¿verdad?"

Confirmado sin tocar código: `_fecha_cierre_y_envio`
(`app/negocio/mensajes.py`, de la ronda anterior) ya clampea
`DiaLimiteInformarCambios` contra `ultimo_dia_mes(...).day` del mes real
— con el parámetro en 31, en febrero informa el 28 (o 29) y en abril el
30. Test nuevo en `tests/test_mensajes.py`:
`test_fecha_cierre_y_envio_clampea_al_ultimo_dia_real_del_mes`.

### Mensaje grupal: línea en blanco antes de cada título de sección

> "Agregame una linea en blanco luego de 'Recordatorios varios', y antes
> de cada título, es decir 'Cierre de reservas', 'Envio de
> liquidaciones' y 'Feriados de {mes}'."

Una línea en blanco sumada en `DEFAULT_GRUPAL`
(`app/negocio/plantillas_texto.py`) antes de `_CIERRE DE RESERVAS_` y
antes de `_ENVÍO DE LIQUIDACIONES_` (el `bloque_feriados` que arma
`mensajes.py` ya traía la suya propia antes de `_FERIADOS DE..._`, sin
cambios ahí). Verificado sin regresiones contra la suite existente de
`test_mensajes.py`/`test_plantillas_texto.py`/`test_gui_mensajeria.py`.

### Mensaje recordatorio de fin de mes (color Bordó): reformateado + sección VACACIONES condicional

Pedido con un mensaje modelo completo (negrita/itálica en los títulos,
mismo criterio "ficha" de WhatsApp que el resto de los mensajes) y una
sección nueva:

> "Si el profesional aún no informó vacaciones para el nuevo período y
> estamos parados en diciembre y enero, es decir haciendo recordatorios
> para enero y febrero, que son los meses de temporada alta de
> vacaciones, que el mensaje salga así: [...] VACACIONES 👇 * Informar
> período de vacaciones con anticipación. Respetar formatos,
> suprimimos la linea en blanco de abajo de los subtítulos, si el
> profesional ya informó algo de vacaciones para el nuevo período
> desestimar ese último texto. Solo para esos meses de alta demanda,
> para los otros 10 meses no incluír ese título."

`DEFAULT_RECORDATORIO_FIN_DE_MES` (`app/negocio/plantillas_texto.py`)
reformateado con negrita/itálica en los 4 títulos existentes
(`_ESTADO DE CUENTA ACTUAL_`, `_CIERRE DE RESERVAS_`, `_ENVIO DE
LIQUIDACIONES_`, `_PROXIMOS FERIADOS_` — este último ya armado en
`mensajes.py`) y una línea en blanco ANTES de cada título (no debajo,
pedido explícito) para que sea igual de "ficha" que el resto de los
mensajes del sistema.

Nueva función `_corresponde_recordar_vacaciones(conn, id_profesional,
mes, anio_nuevo)` (`app/negocio/mensajes.py`): `True` solo si `mes` (el
que se está cerrando) es 12 o 1 — los dos únicos meses en que el
recordatorio cae en temporada alta (parado en diciembre, para enero;
parado en enero, para febrero) — y si el profesional todavía no tiene
ninguna `Vacacion` con `FechaDesde` en `anio_nuevo` (el año de
`mes_siguiente`, el mismo tanto parado en diciembre como en enero,
porque diciembre→enero cae en el año que sigue y enero→febrero cae en
ese mismo año nuevo). `mensaje_recordatorio_fin_de_mes` arma
`bloque_vacaciones` con ese criterio (mismo patrón que `bloque_feriados`:
cadena vacía si no corresponde) y lo suma a `MENSAJES_EDITABLES` como
nueva variable de la plantilla.

Verificado manualmente contra dos escenarios (diciembre sin vacaciones
informadas: aparece la sección completa; marzo, fuera de temporada: no
aparece) — coincide con el modelo de la clienta. Tests nuevos en
`tests/test_mensajes.py`:
`test_recordatorio_fin_de_mes_en_diciembre_sin_vacaciones_informadas_muestra_vacaciones`,
`test_recordatorio_fin_de_mes_en_enero_sin_vacaciones_informadas_muestra_vacaciones`,
`test_recordatorio_fin_de_mes_fuera_de_temporada_alta_no_muestra_vacaciones`,
`test_recordatorio_fin_de_mes_en_diciembre_con_vacacion_ya_informada_no_muestra_vacaciones`.
Los 8 tests preexistentes de esta función (fechas en agosto, fuera de
temporada alta) no necesitaron tocarse — el `bloque_vacaciones` les da
siempre cadena vacía.

### Resultado de la ronda

pyflakes limpio en todos los archivos tocados. Suite dirigida
(`test_gui_pagos.py`/`test_liquidaciones.py`/`test_vacaciones.py`/
`test_pdf_liquidacion.py`/`test_mensajes.py`/`test_plantillas_texto.py`/
`test_gui_mensajeria.py`): sin regresiones nuevas (los únicos fallos
son los 3 ya documentados de `test_gui_mensajeria.py`, reloj real del
sandbox cerca de fin de mes). Suite completa corriendo al cierre de esta
ronda.

## Ronda 2026-12-28 (3): bloquear cambio de categoría R con plan de pagos activo

Pedido de la clienta a partir de un caso real: una profesional R que
abandona el espacio en enero, con dos cuotas de un plan de pagos
todavía pendientes a partir de ese mes.

> "Lo cancelo a mano con lo que está implementado. Solo agregame un
> alerta recordatorio para que antes de pasar a X que cancele el plan
> asi pasan las cuotas al saldo general, que me bloquee de hecho mejor
> el cambio de categoría con ese aviso. Luego cuando ya no hay plan ahí
> sí que me permita el cambio de categoría."

Investigado antes de responder: la combinación "cambiar a una categoría
sin liquidación mensual + plan de pagos activo" no estaba contemplada
en ningún lado, y además es un riesgo real de pérdida silenciosa de
plata — `liquidaciones.CATEGORIAS_CON_LIQUIDACION_MENSUAL` es solo
`("R",)`, así que ninguna otra categoría vuelve a generar una
liquidación que cobre las `CuotaPlan` pendientes; el avance de mes
(`avance_mes._cerrar_cuotas`) las marca "Cerrada" igual, pagas o no, al
llegar su período imputado — el importe se perdería sin sumarse a
ningún lado. `pagos.cancelar_plan` (ya existente) es el camino correcto
para este caso: vuelca las cuotas pendientes a `SaldoCuentaAnterior`,
el mismo bucket que usan R/A/X como saldo de cuenta propia.

Tercer guardarraíl de categoría en `_al_guardar_profesional`
(`app/gui/pantallas/profesionales.py`, junto a los dos ya existentes de
"E necesita Cabeza de equipo R" y "no se puede sacar a un R con equipo E
vinculado"): si el registro era R y la categoría nueva no es R, y el
profesional tiene un `PlanPago` con `Estado="Activo"`
(`pagos.plan_activo_de`), se bloquea el cambio con un alerta que remite
a "Registrar pagos → Cancelar plan seleccionado" en vez de duplicar esa
lógica acá. Generalizado a CUALQUIER categoría nueva (no solo X): el
mismo riesgo técnico (ninguna liquidación futura que cobre las cuotas)
aplica igual para A/B/C/E, aunque el caso real de la clienta haya sido
R→X. Una vez cancelado el plan, el cambio queda permitido sin más
trámite — no hace falta ningún estado nuevo, alcanza con que
`plan_activo_de` ya no encuentre ningún plan Activo.

Tests nuevos en `tests/test_profesionales.py`:
`test_al_guardar_bloquea_cambiar_categoria_de_r_con_plan_de_pagos_activo`,
`test_al_guardar_permite_cambiar_categoria_de_r_luego_de_cancelar_el_plan_de_pagos`.

### Resultado de la ronda

pyflakes limpio en todo el proyecto. Suite de `test_profesionales.py`:
102 passed, 1 failed (el fallo es el ya documentado de calibración de
fuentes del sandbox, confirmado preexistente y no relacionado).

## Ronda 2026-12-29: Mensaje recordatorio de fin de mes — nombre del profesional + línea de tolerancia

Pedido de la clienta con un mensaje modelo completo (texto actual vs.
texto deseado, lado a lado):

> "Se agrega el tratamiento, nombre y apellido del profesional en
> negrita y si el saldo está dentro del rango de tolerancia se agrega
> esa otra linea nueva"

Dos agregados en `mensaje_recordatorio_fin_de_mes`
(`app/negocio/mensajes.py`):

- `{nombre_profesional}` (nueva variable, sumada a `MENSAJES_EDITABLES`
  en `plantillas_texto.py`): tratamiento + nombre + apellido, mismo
  criterio "Tratamiento NombrePila Apellido" que ya usa
  `mensaje_envio_liquidacion` — en negrita (`*{nombre_profesional}*`),
  sumado en `DEFAULT_RECORDATORIO_FIN_DE_MES` entre el aviso de "no es
  necesario responder" y "_ESTADO DE CUENTA ACTUAL_".
- Línea nueva en `estado_cuenta`, solo cuando el saldo pendiente está
  DENTRO del monto de tolerancia — mismo criterio exacto que ya usa
  `pagos.registrar_pago` para `cruza_tolerancia` (`saldo <=
  ToleranciaDeudaDescuento`), reusado acá en vez de inventar un umbral
  nuevo. Va entre la línea de "Pendiente de cancelación" y la de los
  sobres recogidos (si la hay).

Verificado manualmente contra el mensaje modelo exacto de la clienta
(Lic. Alejandra Coltro, saldo $2.722, tolerancia configurada en
$5.000) — coincide línea por línea.

Tests nuevos en `tests/test_mensajes.py`:
`test_recordatorio_fin_de_mes_incluye_nombre_profesional_en_negrita`,
`test_recordatorio_fin_de_mes_saldo_dentro_de_tolerancia_agrega_linea`,
`test_recordatorio_fin_de_mes_saldo_fuera_de_tolerancia_no_agrega_linea`.

### Resultado de la ronda

pyflakes limpio en todo el proyecto. Suite de `test_mensajes.py`: 90
passed. Suite de `test_plantillas_texto.py`/`test_gui_mensajeria.py`:
sin regresiones nuevas (los 3 fallos son los ya documentados, reloj
real del sandbox cerca de fin de mes).

## Ronda 2026-12-30: avance de mes, versión, y rediseño del volcado de vacaciones al PDF

Pedido de la clienta, parada en enero 2027 (fecha ficticia), en un solo
mensaje con dos PDFs reales y una copia de su base de datos real
(`sistemadf.db`) para verificar los casos testigo con datos reales.

### Avance de mes: leyenda "Procesando avance de mes..."

> "Agrega el reloj de arena y la leyenda 'Procesando avance de mes...'
> mientras realiza el pase de mes."

El mecanismo `Procesando` (reloj de arena + texto) ya estaba instalado
alrededor de `avanzar_mes` en `_PanelBackupYAvanceMes._avanzar_mes`
(`app/gui/pantallas/panel_control.py`) — solo hacía falta el texto
exacto pedido: `"Avanzando de mes..."` → `"Procesando avance de mes..."`.

### Nombre de versión: "SistemaDF v.2027.01"

`app/version.py::VERSION` pasa de `"v.2026.12"` a `"v.2027.01"` —
fuente única ya usada por el título de ventana y los mensajes de
arranque, sin nada más que tocar.

### PDF Liquidaciones: bug en el rango de "Valores de los consultorios"

> "Error en título de sección de liquidaciones, el título valores de
> consultorios para el período 11/2026 al 11/2026 tendría que ser de
> 11/2026 a 01/2027"

Investigado contra la base real: `rango_actualizacion`
(`app/pdf/valores_pdf.py`, compartida por los PDF de Liquidación,
Disponibilidad y Propuesta) calcula `hasta` buscando "el mes
configurado en `MesesPeriodoActualizacion` siguiente al de `desde`" —
un aumento aplicado FUERA de ciclo (de noviembre, con frecuencia
bimestral en meses pares) hace que el "siguiente mes configurado" esté
a un solo mes de distancia (diciembre), devolviendo un rango de ancho
CERO (`hasta == desde`) aunque ese valor siga vigente mucho después, al
no haber un aumento más nuevo que lo reemplace. Arreglado con un piso:
`hasta` nunca puede quedar antes del propio período que se está
armando (`hasta = max(hasta, periodo)`) — si no hubo un aumento más
nuevo entre `desde` y `periodo`, el valor de `desde` sigue vigente
hasta `periodo` inclusive, se haya alineado o no con el ciclo
configurado. Test nuevo en `tests/test_valores_pdf.py`:
`test_rango_actualizacion_aumento_fuera_de_ciclo_no_da_rango_de_ancho_cero`.

### PDF Liquidaciones: dos renombres de texto

> "Donde dice... 'Descuento por vacaciones desde...' que diga en su
> lugar 'Descuento del cupo disponible por vacaciones desde...'" /
> "Donde dice... 'Porcentaje del cupo disponible para el período 2027:
> 0%', que diga en su lugar 'Porcentaje del cupo disponible para el
> resto del período 2027: 0%'"

Dos cambios de texto puntuales en `app/pdf/liquidacion_pdf.py`
(`_tabla_items` y `_cupo_vacaciones`), sin tocar ningún cálculo.

### Vacaciones: rediseño completo del volcado mes a mes al PDF

Pedido con dos casos testigo reales, verificados contra la base real
adjuntada antes de escribir código:

> "Caso testigo, R9 Luz, tenía vacaciones agendadas del 25-01-2027 al
> 07-02-2027. Quiero que en PDF de enero en la linea aparezca
> 'Descuento del cupo disponible por vacaciones desde el lunes 25/1
> hasta el domingo 31/1 inclusive', es decir que figuren solos las
> fechas de enero. El monto a descontar también sería lo
> correspondiente a esos días nada mas. Luego en la liquidación de
> febrero tendría que figurar 'Descuento del cupo disponible por
> vacaciones desde el lunes 1/2 hasta el domingo 7/2 inclusive' con el
> monto que corresponda a esos días. [...] Si tengo un caso de que se
> toman un mes y medio o algo asi que exceda el cupo, por ejemplo, R32
> Andrea Calle, que se toma del miércoles 13/01/2027 al lunes
> 22/02/2027, quiero que detalle al comienzo del período el descuento,
> es decir dentro de enero, ya si para febrero no tiene mas cupo esa
> linea en la liquidación de ese mes de febrero directamente no se la
> pone. En el caso de que para febrero si le quede un porcentaje de
> cupo disponible, aunque sea menor, asi si la linea se detalla con los
> días en el que el profesional va a estar ausente en el mes y el monto
> del cupo a descontar."

Esto reemplaza por completo el criterio de la ronda anterior ("todo el
descuento en el primer mes, nada en los siguientes") — investigado el
ejemplo "1/1 al 14/2" de esa ronda: la clienta se refería a un período
que EXCEDE el cupo (por eso todo caía en el primer mes, por agotarse
ahí), no a la regla general. El criterio correcto, confirmado con los
dos casos reales: el cupo se consume CRONOLÓGICAMENTE desde el primer
día del período (no prorrateado por partes iguales, ni volcado entero
al primer mes) y cada mes de liquidación muestra SOLO sus propios días
(la intersección real con el período de vacaciones), con el monto que
ya "entró" en el cupo hasta ese punto.

Nueva función `_descuento_vacacion_mes` (`app/negocio/liquidaciones.py`,
reemplaza a la lógica embebida en `_calcular_descuento_vacaciones`):
recalcula el % de descuento por volumen EN VIVO a partir de la reserva
regular vigente en la FechaDesde de la vacación (misma referencia que
usa `vacaciones.recalcular_vacacion`) para poder reconstruir, día por
día, el bruto acumulado desde el inicio del período; el monto de cada
mes es `min(ValorBonificado_total, acumulado_hasta_fin_de_mes) -
min(ValorBonificado_total, acumulado_hasta_el_día_anterior_al_mes)` —
la resta telescópica entre meses nunca duplica ni pierde nada (la suma
de todos los meses en que aparece una vacación da siempre exactamente
su `ValorBonificado`), y el `min()` contra el total ya frena en seco
apenas se agota el cupo, sin importar en qué mes caiga ese punto. Un
período que entra entero en el cupo (caso Luz) reparte el monto
proporcional a los días reales de cada mes; uno que lo excede (caso
Andrea) muestra el mes siguiente SOLO si queda cupo residual — con
TODOS los días de ausencia de ese mes (no se recorta la fecha por el
remanente, solo el importe).

Verificado de punta a punta contra la base real adjuntada (generando
los PDF reales de enero Y febrero 2027 para los dos profesionales):
Luz reparte $47.606,40 y $47.606,40 entre enero y febrero (mitad y
mitad, su período entra justo en las 2 semanas de cupo); Andrea Calle
descuenta los $30.733,56 completos en enero (13/1 al 31/1) y febrero
queda sin ninguna línea de vacaciones (el cupo se agotó en enero,
confirmado con el PDF real de febrero sin la línea). Título y textos
de las secciones #180/#181/#182 también verificados en los mismos PDF
reales.

Tests reescritos en `tests/test_liquidaciones.py` (las dos pruebas de
"todo en el primer mes" de la ronda anterior correspondían en realidad
a casos SIN exceso de cupo, así que pasan a verificar el reparto
proporcional real):
`test_descuento_vacaciones_al_cruzar_fin_de_mes_reparte_segun_los_dias_reales_de_cada_mes`
(ex `..._se_carga_entero_en_el_primer_mes`),
`test_descuento_vacaciones_al_cruzar_fin_de_anio_en_registro_viejo_reparte_segun_los_dias`
(ex `..._se_carga_en_el_primer_mes`). El test con el ejemplo "1/1 al
14/2" (`test_descuento_vacaciones_periodo_de_mas_de_un_mes_no_tiene_
impacto_economico_en_el_segundo_mes`) no necesitó cambiar sus
aserciones — ese período sí excede ampliamente el cupo por defecto (2
semanas), así que el cupo se sigue agotando dentro de enero, solo que
ahora por la razón correcta (consumo cronológico) y no por una regla
arbitraria de "primer mes". Tests nuevos, calcando los dos casos
testigo reales con fixtures sintéticos (una sola reserva semanal para
que el reparto sea exacto y fácil de verificar):
`test_descuento_vacaciones_dentro_del_cupo_muestra_fechas_recortadas_por_mes`
(equivalente a Luz) y
`test_descuento_vacaciones_que_excede_el_cupo_deja_remanente_para_el_segundo_mes`
(variante de Andrea con remanente parcial para febrero, en vez de
agotarse del todo en el primer mes — caso no cubierto por los dos PDF
reales pero sí por el pedido explícito de la clienta).

### Resultado de la ronda

pyflakes limpio en todo el proyecto. Suite completa corriendo al cierre
de esta ronda; suites dirigidas ya verificadas sin regresiones
(`test_liquidaciones.py`: 76 passed; `test_vacaciones.py` +
`test_pdf_liquidacion.py` + `test_migraciones.py`: 169 passed;
`test_valores_pdf.py` + `test_pdf_disponibilidad.py` +
`test_pdf_propuesta.py`: 94 passed; `test_gui_panel_control.py` +
`test_panel_control.py`: 67 passed).

## Ronda 2026-12-31: Transferencias recibidas (foco en Fecha) y Facturas para emitir (fuente negra)

Pedido de la clienta, dos ajustes puntuales e independientes sobre
Facturación mensual.

### Transferencias recibidas: Fecha primera en la cadena de foco

> "Quiero que el primer campo, donde inicia el foco, sea la fecha, eso
> lo mandás al principio, luego se respetan el orden de los siguientes
> elementos, todo igual, solo la fecha al inicio, ahí arranca la cadena
> de focos."

`campo_fecha` (un `QDateEdit`, ya se armaba siempre, sin nada
condicional) se saca de su 4ta posición en la lista de
`instalar_enter_avanza_foco` (`_PanelIngresoDatos._armar_ui`,
`app/gui/pantallas/facturacion_mensual.py`) y pasa a ser el primero —
el resto de los elementos conserva exactamente su orden relativo.  Los
tres puntos que devuelven el foco "al inicio de la cadena"
(`showEvent`, `_crear()` tras un alta, `reiniciar()` con F5) pasan de
`self.combo_busqueda.setFocus()` a `self.campo_fecha.setFocus()`, para
seguir siendo consistentes con el nuevo inicio.

Test existente renombrado y actualizado
(`test_crear_devuelve_el_foco_al_campo_fecha`, ex
`..._al_combo_de_busqueda`). Test nuevo:
`test_campo_fecha_es_el_primero_de_la_cadena_de_foco` (confirma
`campo_fecha.hasFocus()` tanto tras `showEvent` como tras `reiniciar()`
F5).

Aclaración de la clienta sobre el mismo pedido, apenas cerrado el punto
anterior: "Ok lo del cambio de foco arrancando por fecha, pero pone
también la fecha arriba de todo, luego lo que está arriba lo bajas un
poco y siguen todos los elementos iguales" — el cambio de arriba solo
había movido el ORDEN DE FOCO (Tab/Enter), sin tocar la posición visual
del campo en el formulario (seguía dibujándose después de "Buscar
profesional..."/"Agregar a la base"/"Editar de la base"). Se reordena
también el layout en `_PanelIngresoDatos._armar_ui`: el bloque
"Fecha" (título + `QDateEdit`) pasa a ser el primer widget agregado al
panel izquierdo, antes de "Buscar profesional...", con su propio
`addSpacing` separándolo del resto — que baja completo (búsqueda y los
dos botones "a la base") sin alterar su orden relativo ni el de nada
más abajo. No hizo falta tocar ningún test (los existentes verifican
estado de foco y datos, no posición en pantalla); confirmado con una
captura offscreen nueva.

### Facturas para emitir: fuente de los registros en negro

> "Que la fuente de los registros de la tabla sea negra, no blanca."

`_PanelListadoPorPeriodo.actualizar()` pintaba el texto de TODAS las
filas en blanco (`COLOR_TEXTO_CLARO`), sin distinción de nivel de
color de fondo (rojo/naranja/amarillo/verde por Condición fiscal, gris
por Facturado/Archivado/Invalido, o violeta para la fila sintética
"Total para CF"). Investigado antes de tocar nada: la única excepción
real es "Total para CF" — no es un registro propio, sino un subtotal
acumulado (bullet #96) — que se queda en blanco por legibilidad sobre
su fondo violeta oscuro; el resto de los niveles (incluidos los grises)
SÍ son registros reales, así que pasan a negro. Nueva constante
`COLOR_TEXTO_OSCURO = "#000000"` en `app/gui/estilos.py` (al lado de
`COLOR_TEXTO_CLARO`, mismo criterio de centralizar colores ahí).

Tests nuevos en `tests/test_gui_facturacion_mensual.py`:
`test_fuente_de_los_registros_es_negra`,
`test_fuente_de_total_para_cf_sigue_siendo_blanca` (confirma que esa
única fila no se tocó).

### Resultado de la ronda

pyflakes limpio en todo el proyecto. Verificación visual con Qt
offscreen: tabla de "Facturas para emitir" con texto negro legible
sobre fondo rojo y verde, foco confirmado en `campo_fecha` tras
`showEvent`. Suite de `test_gui_facturacion_mensual.py`: 111 passed
(incluye los 3 tests nuevos/actualizados de esta ronda).

## Ronda 2026-12-31 (2): Fecha arriba de todo + selección total al enfocar, bug de valor stale en Myrian Castro

### Transferencias recibidas: Fecha también arriba de todo en el layout visual

> "Ok lo del cambio de foco arrancando por fecha, pero pone también la
> fecha arriba de todo, luego lo que está arriba lo bajas un poco y
> siguen todos los elementos iguales."

Aclaración sobre el punto ya cerrado de la ronda anterior (que solo
movió el ORDEN DE FOCO, sin tocar el layout visual). `_PanelIngresoDatos.
_armar_ui` reordena también el panel izquierdo: el bloque "Fecha"
(título + `QDateEdit`) pasa a ser el primer widget agregado, antes de
"Buscar profesional...", con su propio `addSpacing` separándolo — el
resto (búsqueda + los dos botones "a la base") baja completo,
conservando su orden relativo. Sin tests nuevos (los existentes
verifican foco/datos, no posición en pantalla); confirmado con una
captura offscreen.

### Transferencias recibidas: Fecha selecciona todo su contenido al enfocar

> "Que el contenido del campo Fecha esté todo seleccionado cuando se
> ingresa al formulario o cuando se carga un registro y reinicia la
> cadena de focos" / "También cuando se pincha con el mouse en ese
> campo que quede seleccionado con el mismo efecto"

Mismo mecanismo general ya documentado más arriba ("Foco: seleccionar
todo el contenido al enfocar un campo prefijado"), nunca antes aplicado
a un `QDateEdit` real de una pantalla (hasta ahora solo `_DialogoAjustar
Saldo.spin_saldo`, un `QDoubleSpinBox`) — confirmado que sirve igual,
sin tocar `foco.py`. `instalar_seleccionar_todo_al_enfocar(self.
campo_fecha, parent=self)` agregado en `_PanelIngresoDatos._armar_ui`,
justo después de crear `campo_fecha` — cubre los dos casos pedidos de
una sola vez: el `.setFocus()` que ya hacían `showEvent`/`_crear()`/
`reiniciar()`, y el click directo del mouse.

Tests nuevos en `tests/test_gui_facturacion_mensual.py`:
`test_campo_fecha_selecciona_todo_su_contenido_al_enfocar_por_codigo`,
`test_campo_fecha_selecciona_todo_su_contenido_al_hacer_click`.

### Myrian Castro: bug de valor stale en el cuadro informativo cuando no corrió un aumento reciente

> "El cuadro de texto del Dr me sale un importe de $54894. Yo hice la
> cuenta por diciembre, cuatro lunes, cuatro horas, del consul 4 del EP
> 'K' a valores del mes pasado, de $4352 baja a $3568.64, me da la
> cuenta $57.098.24. Chequealo por favor"

Investigado contra la fórmula real (`_datos_consultorio`/`calcular_
datos`, `app/negocio/facturacion_myrian_castro.py`) y contra la copia
más reciente de la base real adjuntada en una ronda anterior (para
entender el estado de `Consultorio`/`AumentoAplicado`, no para
reproducir el número exacto — esa copia ya estaba desactualizada
respecto al `$4352` que menciona la clienta). Reproducido el mecanismo
exacto con un caso sintético: con un `AumentoAplicado` viejo (varios
meses antes del período facturado) y sin ninguno más nuevo, la fórmula
daba el mismo número exacto que reporta la clienta ($54.894, usando el
`Anterior` congelado de ese aumento viejo) en vez de $57.098,24 (usando
el `Actual` vigente, sin cambios desde entonces).

Causa raíz: `Consultorio.ValorHoraRegularAnterior` (leído sin más por
`_datos_consultorio`) NO significa "el valor del mes calendario
anterior" — significa "el valor de antes del ÚLTIMO aumento corrido",
sin relación con ningún mes en particular (`confirmar_aumento`,
`app/negocio/aumentos.py`, lo congela SOLO en la primera corrida de un
aumento; `avanzar_mes` nunca lo toca, confirmado leyendo las dos
funciones — ningún paso del avance de mes pisa `Consultorio.ValorHora*`).
Mientras se siga aplicando un aumento todos los meses, "Anterior"
coincide con "el mes pasado" de pura casualidad; en cuanto pasan dos o
más meses sin un aumento nuevo, "Anterior" queda pegado al aumento
viejo —mientras tanto "Actual" (que sí refleja la tarifa real vigente,
sin cambios desde ese aumento) es lo que de verdad corresponde a
cualquier mes posterior a él, incluido "el mes pasado". Mismo tipo de
problema de fondo que el bug de `rango_actualizacion` corregido en la
ronda del 2026-12-30 (un aumento fuera de ciclo rompe cualquier cálculo
que asuma "un aumento por mes, siempre").

Arreglado con una función nueva, `_valor_regular_vigente_en_periodo`
(`app/negocio/facturacion_myrian_castro.py`): compara el período que se
está facturando contra el último `AumentoAplicado` registrado (mismo
criterio que `rango_actualizacion`, `app/pdf/valores_pdf.py`, para el
mismo tipo de problema) — si no hubo ningún aumento más nuevo que ese
período (o nunca hubo ninguno), el valor vigente es `Actual` (nada
cambió desde entonces); si sí lo hubo, corresponde `Anterior` (el valor
congelado justo antes de ESE aumento — asume que no hubo más de uno
entre el período facturado y hoy, el único "paso atrás" que guarda el
esquema). `_datos_consultorio` suma un parámetro `periodo` para poder
hacer esta comparación.

Un test de `tests/test_gui_myrian_castro.py`
(`test_calcular_completa_los_campos_de_concepto_e_importe`) rompió por
un fixture incompleto, no por el fix en sí: `_armar_consultorio_myrian`
(de ESE archivo) solo seteaba `ValorHoraRegularAnterior`, dejando
`ValorHoraRegularActual` en su default de esquema (0) — un caso que no
existe en la base real (las dos columnas siempre tienen un valor real),
pero que el código viejo nunca necesitaba leer. Corregido seteando
también `ValorHoraRegularActual` al mismo valor, mismo criterio que el
fixture equivalente de `tests/test_facturacion_myrian_castro.py`.

Tests nuevos en `tests/test_facturacion_myrian_castro.py`:
`test_calcular_datos_sin_aumento_mas_nuevo_usa_el_valor_actual_no_el_anterior_congelado`
(calca el bug exacto reportado por la clienta),
`test_calcular_datos_invoca_un_periodo_anterior_al_ultimo_aumento_usa_el_valor_anterior_congelado`
(caso complementario: facturar un período viejo cuando YA corrió un
aumento más nuevo después — ahí sí corresponde `Anterior`).

### Resultado de la ronda

pyflakes limpio en todo el proyecto. Suite dirigida
(`test_facturacion_myrian_castro.py`/`test_gui_myrian_castro.py`/
`test_aumentos.py`/`test_gui_aumentos.py`/`test_facturacion_mensual.py`/
`test_gui_facturacion_mensual.py`): 328 passed. Suite completa corriendo
al cierre de esta ronda.

## Historial archivado

El detalle ronda por ronda de cada pantalla/funcionalidad (pedidos de la
clienta, investigación, decisiones, nombres de tests) se movió a
`docs/historial/*.md` — esto (CLAUDE.md) se quedó solo con las
convenciones/reglas generales que siguen vigentes hoy y que se citan desde
cualquier pantalla. Antes de trabajar sobre un formulario puntual, leer el
archivo correspondiente de la lista — ahí está el contexto real de por qué
algo quedó como quedó:

- `docs/historial/general.md` — reorganizaciones de navegación, auditorías
  y tandas de correcciones que tocan varias pantallas a la vez.
- `docs/historial/sistema.md` — Configuración general, Panel de control,
  Seguridad, Usuarios y permisos, Backup, Reinicio de prueba, Pantalla de
  carga, Planilla flotante (F2), renombre de la base de datos.
- `docs/historial/catalogos.md` — catálogos genéricos (`PantallaCRUD`):
  Mensajes predefinidos, Gastos operativos, Fechas especiales, Listas
  editables, Condiciones y normas, Detalles complementarios, Localidad,
  Consultorios, Importar planilla, Bloques rígidos.
- `docs/historial/archivos.md` — Gestor de archivos, tipo "Enlace", Textos
  del sistema.
- `docs/historial/grilla_mensajeria.md` — Grilla semanal, Centro de
  mensajería, Mensajes predefinidos.
- `docs/historial/reservas.md` — Reservas regulares, aisladas y
  extraordinarias.
- `docs/historial/disponibilidad.md` — Oferta de consultorios, Lista de
  espera, Archivos para enviar.
- `docs/historial/liquidaciones.md` — Liquidaciones (incluye Liquidaciones
  simuladas).
- `docs/historial/valores.md` — Valores vigentes, Aumentos, Esquema de
  descuentos.
- `docs/historial/estadisticas.md` — Estadísticas.
- `docs/historial/balance.md` — Balance del negocio.
- `docs/historial/pagos.md` — Pagos.
- `docs/historial/novedades.md` — Registro de ausencias (Vacaciones/
  Licencias/Ausencias) y Cargos especiales.
- `docs/historial/llaves.md` — Llaves y otros conceptos.
- `docs/historial/placas.md` — Placas para timbres.
- `docs/historial/profesionales.md` — Profesionales.
- `docs/historial/control_pagos.md` — Módulo extendido ME1 "Control de
  pagos".
- `docs/historial/facturacion_mensual.md` — Facturación mensual
  ("Transferencias recibidas"/"Facturas para emitir" y sus tres solapas
  de casos especiales: Myrian Castro, Inquilinos, Rendición IT Expert
  SRL).

Un pedido nuevo sobre una pantalla sigue documentándose en CLAUDE.md como
hasta ahora (sección propia con la ronda de trabajo); si esa sección queda
"cerrada" y deja de aportar algo que otra pantalla necesite tener siempre
a la vista, se puede migrar después al archivo que corresponda — no hace
falta hacerlo en el momento.

Archivado completo (todas las rondas cerradas previas a esta línea) hecho
el 2026-12-03, a pedido explícito de la clienta ("Archivá en los MD
correspondiente, y limpiá el contexto de las tareas cerradas en el
archivo Claude.md") — CLAUDE.md quedó solo con las convenciones vigentes
de arriba; el detalle completo de cada ronda vive en `docs/historial/*.md`
según la tabla de mapeo de esta misma sección.

Segundo archivado completo (todas las rondas cerradas entre el
2026-12-03 y esta línea — la enorme mayoría sobre Facturación mensual y
sus tres solapas de casos especiales, más rondas de Reservas/Vacaciones/
Licencias/Control de pagos/Sistema/Placas/Llaves) hecho el 2026-12-12, a
pedido explícito de la clienta ("Cerrá todas las tareas encargadas,
archivá en los MD correspondientes, limpiá y ordená el contexto de
Claude.md asi luego arrancamos de cero con otra cosa") — se creó
`docs/historial/facturacion_mensual.md` (no existía un archivo para ese
tema, ver la tabla de arriba, ya actualizada) y CLAUDE.md volvió a
quedar solo con las convenciones vigentes de arriba.

