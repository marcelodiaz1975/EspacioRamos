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
- F12: Panel de control (Seccion "Panel de control" — sin solapa puntual,
  "Panel de control" no es el texto de ninguna de sus dos solapas reales
  ("Avance de período..."/"Importación datos desde Excel"), así que
  `ir_a_solapa` no encuentra coincidencia y se queda solo con el salto a
  la Seccion, que es lo que pidió la clienta)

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

Un pedido nuevo sobre una pantalla sigue documentándose en CLAUDE.md como
hasta ahora (sección propia con la ronda de trabajo); si esa sección queda
"cerrada" y deja de aportar algo que otra pantalla necesite tener siempre
a la vista, se puede migrar después al archivo que corresponda — no hace
falta hacerlo en el momento.

## Panel de control: edad entre paréntesis en la línea de cumpleaños

Pedido explícito de la clienta: "Que me aparezca entre paréntesis la
edad que cumple el profesional al final de la linea" (solapa "Avance
de período, backup, y vista rápida", cuadrito de cumpleaños/días de
profesión).

`EventoProximo` (`app/negocio/panel_control.py`) suma el campo `edad:
int | None = None` — solo se completa para un cumpleaños (`proxima.
year - nacimiento.year`, la edad que cumple ESE día), nunca para un
día de profesión (no tiene edad, queda en `None`). `actualizar()`
(`app/gui/pantallas/panel_control.py`) agrega `" ({edad})"` al final
de la línea cuando `e.edad is not None`, después del `escape(e.
descripcion)` y antes de cerrar el posible `<span>` de resaltado de
"hoy" — el formato de la línea en sí (día de semana abreviado, fecha,
descripción) no cambió.

Tests: `tests/test_panel_control.py` (+2: `test_cumpleanos_proximo_
muestra_la_edad_que_cumple`, `test_dia_de_profesion_no_tiene_edad`).
`tests/test_gui_panel_control.py`: los dos tests existentes que
comparan el texto exacto de la línea (`test_tarjeta_cumpleanos_
resalta_el_que_cae_hoy`, `test_tarjeta_cumpleanos_lista_profesionales_
y_dias_de_profesion`) actualizados con "(36)" al final de la línea de
Virginia Lo Veci. pyflakes limpio en `app/negocio/panel_control.py`,
`app/gui/pantallas/panel_control.py` y los dos archivos de test
tocados. Suite conjunta de `test_panel_control.py`/`test_gui_panel_
control.py`: 107 passed (el único fallo visto en una corrida suelta,
`test_actualizar_reloj_no_dispara_actualizar_completo_en_el_mismo_
dia`, no reprodujo en corridas posteriores — depende del reloj real
del sandbox contra un `QTimer` de 1 segundo corriendo en vivo, mismo
tipo de fragilidad ya documentada para otros archivos, ajena a esta
ronda).

## Oferta de consultorios: bug real — un consultorio con dos ventanas libres separadas por un tramo ocupado solo ofrecía la primera

Bug real reportado por la clienta, con su base real adjunta para
investigar:

> "Tengo una oferta de consultorios para hacer, por un pedido de una
> hora regular para los jueves o los viernes entre 15 y 18hs. Cuando
> la marco, no me ofrece una hora de los viernes de 17 a 18hs que se
> libera en diciembre sobre el consultorio 3 del 15 'H'."

Investigado contra una copia de la base real: el consultorio 3 de "15
'H'" (`IdConsultorio=18`) tenía, los viernes, una reserva de 16 a 17hs
de otro profesional (sin fecha de fin) y una de 17 a 18hs que terminaba
el 30-11 (`VigenciaFin='2026-11-30'`) — esa última se libera justo al
entrar diciembre, el mes que busca por defecto una Oferta Regular
(`fecha_inicio_default`: 1er día del mes siguiente al período en
curso). Confirmado que `_reserva_relevante`/`_termina_pronto`
(`app/negocio/grilla.py`, de una ronda anterior) ya excluían bien esa
reserva de diciembre — el 17-18 SÍ calculaba como libre.

**Causa raíz real:** con "Cantidad de horas dentro del rango" tildada
(pedido de "una hora", no el bloque de 15 a 18hs entero),
`_mejor_bloque_individual` (`app/negocio/oferta_busqueda.py`)
encontraba, para el consultorio 18 un viernes de diciembre, DOS
ventanas libres separadas por la reserva de 16-17 (15-16 libre, 16-17
ocupado, 17-18 libre) — pero la función devolvía un solo bloque por
consultorio (el primero que alcanzaba el mínimo probando de más largo
a más corto), así que siempre ganaba 15-16 y el 17-18 (el que se
acababa de liberar, el que de verdad le importaba ofrecer) nunca se
mostraba. El mecanismo de "cada consultorio ofrece su propio bloque"
(de una ronda anterior) ya resolvía el caso de consultorios DISTINTOS
tapándose entre sí, pero no contemplaba que un mismo consultorio
pudiera tener más de una ventana libre separada por un hueco ocupado
en el medio.

**Fix:** `_mejor_bloque_individual` se reemplaza por `_bloques_libres_
individual`, que devuelve TODOS los sub-rangos maximales libres de
ese consultorio dentro de lo pedido (no solo el primero) — cada uno,
si alcanza el mínimo, se ofrece como una alternativa "verde" propia.
`_opciones_individuales_por_consultorio` itera ahora sobre la lista
completa en vez de un único bloque. Confirmado contra la base real:
el consultorio 18 ahora aparece dos veces en la búsqueda (15-16 y
17-18), y buscando "Jueves o Viernes" juntos con el mínimo de 1 hora
ambos días pasan a tener alternativas (antes la combinación entera
quedaba sin ninguna, al no encontrar el 17-18 que hacía falta para que
Viernes calificara con la cobertura mínima que correspondía — ver
`resolver_busqueda`: "Regular: todos los días pedidos tienen que
coincidir").

Test nuevo en `tests/test_oferta_busqueda.py`:
`test_cantidad_horas_minimas_ofrece_los_dos_bloques_de_un_mismo_
consultorio` (mismo escenario exacto: un consultorio con 16-17
ocupado dentro de una búsqueda de 15 a 18hs con 1 hora mínima,
confirma que se ofrecen 15-16 Y 17-18 del mismo consultorio). Los
tests preexistentes de "cantidad de horas mínimas" (un solo bloque por
consultorio, el más largo posible, nunca fuera del rango pedido)
siguen pasando sin tocarlos — ninguno tenía un consultorio con dos
ventanas libres separadas, así que el caso nuevo no les pisa nada.
pyflakes limpio en `app/negocio/oferta_busqueda.py` y el archivo de
test. Suite conjunta de `test_oferta_busqueda.py`/`test_oferta_
busqueda_whatsapp.py`/`test_pdf_oferta_busqueda.py`/`test_gui_oferta.
py`/`test_grilla.py`/`test_grilla_pdf.py`/`test_lista_espera.py`/
`test_pdf_propuesta.py`/`test_pdf_disponibilidad.py`: 336 passed, 1
failed — el fallo es el ya documentado de calibración de fuentes del
sandbox (`test_grilla_reserva_alto_para_que_el_scroll_horizontal_no_
tape_la_ultima_fila`, ver "Fallos conocidos del sandbox/contenedor"
más arriba), ajeno a esta ronda.

## Llaves (Movimientos y tenencias): default de depósito ya resuelto + bug real en "Devolución" con la tabla filtrada

Tres pedidos de la clienta sobre `_DialogoAsignar`/`_PanelLlaves`
(`app/gui/pantallas/llaves.py`):

> "Que al asignar una llave el valor dentro del cuadro de diálogo por
> defecto en el campo 'Depósito' sea 'Depósito abonado (se cobra el
> monto)' para todos los profesionales, salvo para los de categoría B,
> así que por defecto sea 'Depósito bonificado (no se cobra nada)'.
> Igualmente que se pueda setear como depósito bonificado al resto de
> las categorías de profesionales. Cuando filtro en la tabla de abajo
> por profesional, selecciono la llave por la cual quiero hacer una
> devolución, pero al pinchar en el botón 'Devolución copia del
> profesional' me ofrece devolver otra llave, la que tenía marcada con
> la tabla sin filtrar."

### Los dos primeros puntos: ya estaban resueltos

Investigado antes de tocar nada: `combo_deposito` ya arranca en
"Abonado" (índice 0) para cualquier profesional, y `_al_cambiar_
profesional` solo fuerza "Bonificado" y DESHABILITA el combo cuando la
categoría elegida es B (de una ronda anterior, "un profesional B nunca
paga depósito") — para cualquier otra categoría el combo queda
habilitado, así que ya se puede elegir "Bonificado" a mano, y `valores()`
ya respetaba esa elección (`cobrar_deposito = combo_deposito.
currentData() == "abonado"`, sin ningún caso especial por categoría). No
hacía falta ningún cambio de código — se cierra solo con la
verificación: test nuevo parametrizado en `tests/test_gui_llaves.py`,
`test_dialogo_asignar_permite_bonificado_para_cualquier_categoria_no_
b` (R/A/E/X, confirma default "Abonado" + combo habilitado + se puede
pasar a "Bonificado" y queda en `valores()`).

### El tercer punto: bug real — "Devolución" ofrecía la llave de otra fila cuando la tabla estaba filtrada

Investigado en `_actualizar_movimientos`: la lista completa
(`self._movimientos_actuales`, ordenada) se queda SIN filtrar a
propósito porque `_actualizar_stock` la necesita completa — lo que
`combo_filtro_movimientos` filtra es solo una lista aparte
(`filas_movimientos`) con la que se llena `tabla_movimientos`. Pero
`_movimiento_seleccionado()` (el helper que usan TODOS los botones de
esta sección — Devolución, Pérdida, el campo Observación) indexaba
`filas[0].row()` (la posición de la fila seleccionada EN LA TABLA, que
refleja lo filtrado) contra `self._movimientos_actuales` (la lista SIN
filtrar) — con un filtro activo que ocultaba alguna fila anterior, la
posición ya no coincidía entre las dos listas y devolvía el movimiento
de otra fila.

Fix: `self._movimientos_mostrados` (nueva), guarda exactamente la
lista `filas_movimientos` con la que se armó la tabla en el último
refresco — `_movimiento_seleccionado()` indexa contra ESA lista en vez
de `self._movimientos_actuales`. `self._movimientos_actuales` sigue
sin tocarse (`_actualizar_stock` sigue leyendo la lista completa, sin
filtrar).

Test nuevo en `tests/test_gui_llaves.py`:
`test_movimiento_seleccionado_respeta_el_filtro_de_profesional` — dos
profesionales con una asignación cada uno, filtra por el que NO queda
primero en la lista sin filtrar (el orden por defecto agrupa
"Asignación" por apellido, así que hay que elegir el apellido que
ordena después para que la fila 0 filtrada y la fila 0 sin filtrar
sean movimientos distintos) y confirma que `_movimiento_seleccionado()`
devuelve el de la fila realmente marcada. Confirmado que el test
reproduce el bug exacto revirtiendo el fix a mano (falla, trae el
movimiento del otro profesional) y pasa con el fix aplicado.

pyflakes limpio en `app/gui/pantallas/llaves.py` y el archivo de test.
Suite conjunta de `test_llaves.py`/`test_gui_llaves.py`: 129 passed.

## Llaves (Movimientos y tenencias): defaults de Devolución + columna "Período imputado" + rediseño de la solapa

Seis pedidos de la clienta sobre la solapa "Movimientos y tenencias de
llaves" (`app/gui/pantallas/llaves.py`), todos juntos:

> "Quiero que cuando se cargue una devolución, se ofrezca por defecto
> como monto a reintegrar el importe del depósito actual de la llave en
> cuestión. Cuando se cargue la devolución, también que aparezca por
> defecto que el período a imputar es el siguiente, no el actual. La
> única excepción, que marque por defecto período actual si es comienzo
> de mes y la liquidación aún no se emitió. Achicame las columnas de la
> tabla "Movimientos de llaves" para dar lugar a una nueva columna.
> "Período imputado", con formato "yyyy-mm", una palabra arriba de la
> otra [...]. La vamos a ubicar luego de "Dep. reintegrado". Para darle
> lugar a esa columna, sacale un poco de ancho a "Dep. cobrado" y "Dep.
> cobrado". Que esas columnas se pasen a llamar "Depósito cobrado", y
> "Depósito reintegrado", duplicá el alto de la celda de título y poné
> en esas columnas una palabra arriba de la otra en la etiqueta del
> título, luego reducí al mínimo el ancho de esas dos columnas sin
> apelmazar el título. Que depósito cobrado tenga el ancho de depósito
> reintegrado que es mas alta. Abajo de la tabla "Accesos habilitados
> con la llave" hay un cuadro que no tiene sentido alguno, eliminalo.
> Subí la tabla "Movimientos de llaves" abajo de las tablas de arriba
> por ese espacio que se ganó al eliminar ese cuadro obsoleto. El
> filtro de profesionales que está arriba del botón "Ingresar copia al
> stock" movelo al costado de la etiqueta "Movimientos de llaves"
> arriba de la tabla de abajo, para que quede parecido al formato de
> "Stock de llaves por profesional"."

### 1-2. Defaults de `_DialogoDevolucion`: monto = depósito actual, período = siguiente salvo excepción

`spin_monto` arrancaba en `movimiento["MontoCobrado"] or 0` (lo que se
había cobrado en su momento) — ahora arranca en `Llave.
ValorDepositoActual` de la llave de ese movimiento (el depósito vigente
HOY, que puede haber cambiado desde que se asignó). `combo_periodo`
arrancaba siempre en "Período actual" — ahora arranca en "Período
siguiente", salvo la excepción pedida: "Período actual" si HOY
(`fecha_actual(conn)`, no la fecha real del sistema — mismo criterio de
"hoy operativo" que el resto de la app) es día 1 del mes Y todavía no
existe una `LiquidacionEmitida` para ese profesional en el período
actual (`emitida/no emitida`, sin importar `EstadoEnvio` — cualquier
fila ya alcanza para considerarla "emitida").

### 3-4. Columna nueva "Período imputado" + encabezado de dos líneas en Depósito cobrado/reintegrado

`LlaveMovimiento` no tenía ninguna columna que ligara un movimiento con
el `CargoEspecial` que pudo haber generado (solo `CargoEspecial.
IdLlave` liga al tipo de llave, no al movimiento puntual) — para poder
mostrar el período en la tabla hizo falta guardarlo directo en el
movimiento. Columna nueva `LlaveMovimiento.PeriodoImputado` (`TEXT`,
`app/db/schema.sql` + `_COLUMNAS_NUEVAS` en `app/db/migraciones.py`):
`asignar_llave`/`devolver_llave` (`app/negocio/llaves.py`) calculan el
período resuelto (el que ya se le pasaba a `crear_cargo_especial`) UNA
vez y lo guardan tanto en el `LlaveMovimiento.crear(...)` como en el
`crear_cargo_especial(...)` — queda en `None` cuando no hubo depósito
cobrado/reintegrado (Pérdida, o Asignación/Devolución sin depósito).

En la tabla: columna nueva en el índice 7 (antes de "Observación", que
pasa de 7 a 8 — `setColumnCount(8)`→`9`), encabezado "Período\nimputado"
(con salto de línea literal, mismo mecanismo ya usado en Registrar
pagos: Qt duplica el alto de TODA la fila de encabezados y angosta la
columna al ancho de la palabra más larga, sin código manual extra),
celda centrada con `item_centrado` (ni texto libre ni importe, mismo
criterio que la columna homónima de Registrar pagos). Los encabezados
de las columnas 5/6 pasan de "Dep. cobrado"/"Dep. reintegrado" (una
sola línea) a "Depósito\ncobrado"/"Depósito\nreintegrado" (dos líneas) —
mismo mecanismo de salto de línea, que de paso angosta cada columna al
ancho de su palabra más larga en vez de necesitar que quepa el título
entero en una sola línea. El `ancho_deposito = max(columnWidth(5),
columnWidth(6))` que ya igualaba las dos columnas (de una ronda
anterior, cuando el contenido numérico podía ser más ancho que el
título) se deja sin tocar — con el título en dos líneas ahora es ese
`max(...)` el que efectivamente decide el ancho final de ambas
columnas, y sigue siendo "la que sea más ancha" sin importar si ese
ancho lo impone el título o el contenido.

### 5. Cuadro sin sentido debajo de "Accesos habilitados con la llave"

Era `campo_observacion_acceso`, un `QLineEdit` editable que mostraba y
guardaba la Observación del acceso seleccionado en `tabla_accesos` —
remanente de una ronda anterior, sin ninguna etiqueta ni indicación de
qué era, que ya no tenía ningún uso real reportado por la clienta.
Eliminado por completo: el campo, su conexión a `editingFinished`, la
conexión de `tabla_accesos.itemSelectionChanged` que lo actualizaba, y
los métodos `_actualizar_observacion_acceso`/`_guardar_observacion_
acceso`.

### 6. Tabla "Movimientos de llaves" sube + filtro de profesional al costado del título

Al sacar el cuadro del punto 5, la fila de la grilla donde vive
"Movimientos de llaves" queda más corta y sube automáticamente (mismo
`QGridLayout` de siempre, sin ningún código adicional para este punto
puntual). `combo_filtro_movimientos` (antes una fila propia arriba del
botón "Ingresar copia al stock", en la columna de botones) se mueve a
una fila título+combo al lado de la etiqueta "Movimientos de llaves"
(`fila_titulo_movimientos`, mismo patrón ya usado para "Stock de llaves
por profesional"/`fila_titulo_stock`).

**Bug de alineación encontrado al mover el combo:** la fila
título+combo queda más alta (23px, la altura del combo) que la
etiqueta sola (15px) que antes usaba `_alto_hasta_primera_fila` para
calcular cuánto espaciador ponerle arriba al primer botón del grupo
("Ingresar copia al stock") — con el espaciador calculado contra la
altura vieja, el botón quedaba 7px más arriba que la primera fila de
datos de la tabla. Fix: `_alto_hasta_primera_fila` pasa a recibir un
`int` (la altura ya resuelta) en vez de un `QLabel` — en el call site de
Movimientos se le pasa `max(titulo_movimientos.sizeHint().height(),
combo_filtro_movimientos.sizeHint().height())`. Confirmado con un
script offscreen (`.mapToGlobal(.rect().topLeft()).y()` sobre el botón
y sobre la tabla): antes del fix, botón en y=455 vs. primera fila de la
tabla en y≈462 (7px de diferencia); después, y=463 vs. y≈462 (1px, la
misma tolerancia que ya tenía esta pantalla en otras filas antes de
esta ronda).

Cadena de foco (`instalar_enter_avanza_foco`) actualizada para reflejar
los dos cambios de layout (orden visual real, de arriba hacia abajo):
sin `campo_observacion_acceso` (eliminado), y con
`combo_filtro_movimientos` corrido a su nueva posición (antes de
`campo_observacion_movimiento`, después de `combo_filtro_stock`).

### Tests y verificación

`tests/test_llaves.py` (negocio): `test_asignar_llave_sin_deposito`
ampliado (`PeriodoImputado is None`); dos tests nuevos,
`test_asignar_llave_con_deposito_guarda_periodo_imputado_en_el_
movimiento`/`test_devolver_llave_con_reintegro_guarda_periodo_
imputado_en_el_movimiento` (período dinámico vía `sumar_meses(periodo_
actual(conn), 1)`, no un literal — `crear_cargo_especial` solo acepta
el período actual o el siguiente, un literal fijo rompe según en qué
período esté corriendo la suite); `test_devolver_llave_sin_reintegro_
no_genera_cargo` ampliado (`PeriodoImputado is None`).

`tests/test_gui_llaves.py`: `test_orden_de_foco_sigue_el_orden_visual_
de_los_botones` actualizado a la cadena nueva; `test_columnas_de_
deposito_cobrado_y_reintegrado_tienen_el_mismo_ancho` reescrito para el
título en dos líneas (ya no exige que el ancho alcance para el título
entero en una sola línea, sino para la palabra más larga de las tres:
"Depósito"/"cobrado"/"reintegrado"); test nuevo `test_encabezado_de_
deposito_cobrado_y_reintegrado_duplica_el_alto` (mismo criterio que el
test análogo de Registrar pagos: `header.height() > fontMetrics().
height()`); `test_tabla_movimientos_suma_columna_observacion` corregido
al índice nuevo (7→8); test nuevo `test_tabla_movimientos_suma_columna_
periodo_imputado` (asigna con depósito vía `_DialogoAsignar` monkeypar-
cheado, confirma encabezado "Período\nimputado" en el índice 7 y el
valor guardado en la celda).

pyflakes limpio en `app/gui/pantallas/llaves.py`, `app/negocio/llaves.
py` y los dos archivos de test. Suite conjunta de `test_llaves.py`/
`test_gui_llaves.py`/`test_migraciones.py`: 181 passed. Captura de
pantalla offscreen (con `hoja_estilos()` aplicada) confirmó visualmente
los 6 puntos: ancho igual en Depósito cobrado/reintegrado (73px cada
una en la corrida sin estilos, 81px con estilos — el mismo valor en
ambas columnas en los dos casos), encabezado de esas columnas y de
Período imputado partido en dos líneas con el alto de la fila de
encabezados duplicado, columna Período imputado ubicada entre Depósito
reintegrado y Observación, cuadro de Observación de acceso ya no
aparece debajo de "Accesos habilitados con la llave", tabla de
Movimientos subida a continuación directa de la fila de arriba, y el
filtro de profesional al costado de la etiqueta "Movimientos de
llaves" con el mismo formato que "Stock de llaves por profesional".

## Avance de mes: sacar pregunta de aumento + Procesando + bug del badge de período

Siete pedidos de la clienta sobre "Avanzar de mes" (Panel de control) y
la solapa Aumentos:

> "La pregunta para evaluar un aumento al querer avanzar de mes sacala.
> Estoy en noviembre, quiero pasar a diciembre, me ofrecer un aumento
> para noviembre, no me sirve el recordatorio, ya pasé todo el mes y
> sería una locura impementar un aumento cuando precisamente lo que
> quiero es pasar a una nueva etapa. La pregunta de confirmar el avance
> transpasando todos los saldos y todo eso si dejala. Agregame el
> relojito de arena y la leyenda de procesando mientras hace todo lo que
> tiene que hacer. No me actualizó abajo en el borde inferior derecho el
> período al terminar el proceso. Quise aplicar aumentos apenas avancé
> de mes, el período que me ofrecía era el anterior, el 2026-11, tiene
> que pasar al 2026-12, que es adonde ahora estoy parado. Cerré el
> sistema y me pasó a ese mes, pero para evitar errores y confusiones
> que me lo cambie de entrada. No se pueden modificar valores del
> períodos anteriores o posteriores, solo del mes en el cual estoy
> parado. Revisando bien, me aplicó los aumentos sin el cartel de alerta
> de proceso completado. Que aparezca el cartel."

### 1-2. Sacar la pregunta de "¿evaluar un aumento?", dejar la confirmación del avance

`_avanzar_mes` (`app/gui/pantallas/panel_control.py`) tenía, antes de la
confirmación de avance, una pregunta "¿Querés evaluar un aumento...?"
que cancelaba el avance si se respondía que sí — eliminada entera (no
tiene sentido ofrecer un aumento para el período que se está cerrando).
La confirmación del avance en sí (traspaso de saldos, cuotas, snapshot)
sigue sin cambios. `porcentaje_aumento_del_periodo` queda sin usar en
este archivo (se saca del import) — `avanzar_mes` (negocio) lo sigue
consultando solo por su cuenta para el snapshot, sin que la GUI tenga
que pasárselo.

### 3. Indicador "Procesando..." durante el avance

`avanzar_mes(...)` se envuelve en `with Procesando(self, "Avanzando de
mes..."):` (mismo widget compartido que ya usa Configuración general
para "Regenerando liquidaciones...") — es un único paso, no un loop, así
que no hay `tick()` por vuelta: el cartel se muestra al entrar (ya fuerza
un `processEvents()`) y se cierra solo al salir del `with`, cubriendo
toda la duración del proceso.

### 4. Bug real: el badge de período no se actualizaba sin cambiar de Sección

`VentanaPrincipal._actualizar_badge_periodo` (barra de estado) solo se
llama desde `_cambiar_seccion` — avanzar de mes sin salir de Panel de
control nunca disparaba ese refresco, así que el badge quedaba con el
período viejo hasta reiniciar la app o cambiar de Sección. Fix: al final
de `_avanzar_mes`, `getattr(self.window(), "_actualizar_badge_periodo",
None)` (y lo mismo para `_actualizar_barra_fecha_ficticia`, por las
dudas de que el avance haya destrabado el aviso de "avance adelantado")
— `getattr` con default porque esta pantalla también se instancia sola
en los tests, sin ventana principal real detrás (mismo criterio que
`lista_espera.py`/`self.window()`).

### 5-6-7. Aumentos: período fijo no editable + bug real de alerta faltante

`_PanelAumentos.campo_periodo` (solapa Aumentos) era texto libre: se
podía tipear cualquier período, sin relación con el vigente. Esto
explicaba los tres puntos juntos: el campo no se refrescaba solo al
volver a entrar a la solapa (`showEvent` nunca llamaba `actualizar()`,
solo `reiniciar()`/F5 lo hacía) — avanzar de mes en otra pantalla y
volver a Aumentos seguía mostrando el período viejo; y, al confirmar un
aumento para ese período ya cerrado/posterior, `confirmar_aumento` podía
llegar a `emitir_liquidacion`, que rechaza (`ValueError`) reemitir un
período que ya no es el actual/siguiente (DC-08 §6.2) — la excepción
cortaba `_confirmar` ANTES de la `QMessageBox.information` final, dejando
la sensación de "se aplicó sin ningún cartel" (los valores de consultorio
y el `AumentoAplicado` sí habían quedado escritos, por delante de ese
punto del método).

Fix de raíz, pedido explícito de la clienta ("no se pueden modificar
valores de períodos anteriores o posteriores, solo del mes en el cual
estoy parado"): `campo_periodo` pasa a `setReadOnly(True)` — ya no se
puede tipear otro período, solo se MUESTRA el vigente. Se saca del
`_foco` chain (no tiene sentido tabular a un campo sin nada para
escribir — mismo criterio que `campo_saldo_anterior`/`campo_saldo_actual`
de Liquidación, también readonly y también afuera de su cadena).
`showEvent` ahora llama a `_actualizar_periodo()` (refactor de la línea
que ya tenía `actualizar()`) antes de poner el foco en `combo_localidad`
(el primero de la cadena real) — a diferencia de un filtro elegido a
mano, mostrar el período vigente actualizado en cada entrada a la solapa
no le pisa ninguna decisión al operador (ya no hay nada que decidir ahí).
`_simular`/`_confirmar` dejan de leer `campo_periodo.text()` y usan
`periodo_actual(conn)` directo — con el campo fijo, son lo mismo, pero
así la lógica ya no depende de que el campo visual esté sincronizado.

Como red de protección adicional (el escenario de arriba debería quedar
descartado de por sí con el campo fijo, pero por si el período operativo
avanza mientras la solapa sigue abierta sin volver a mostrarse):
`_confirmar` envuelve el `confirmar_aumento(...)` en `try/except
ValueError`, mostrando `QMessageBox.warning` con el mensaje de la
excepción en vez de dejarla propagarse sin ningún aviso.

Tests nuevos/actualizados: `tests/test_gui_panel_control.py`
(`test_avanzar_mes_avanza_sin_preguntar_por_aumentos` reemplaza los tres
tests viejos de la pregunta de aumentos; `test_avanzar_mes_refresca_el_
badge_de_periodo_sin_cambiar_de_seccion`, con `date.today()` fijado a
mano, mismo criterio que el test de bloqueo de avance adelantado —
`ModoFechaFicticia` no sirve acá porque `periodo_actual` ignora
`PeriodoOperativoActual` mientras esa fecha ficticia está activa; los dos
tests de "vencidos" actualizados a 2 respuestas en vez de 3).
`tests/test_gui_aumentos.py`: `test_campo_periodo_no_es_editable`,
`test_mostrar_de_nuevo_la_solapa_refresca_el_periodo_sin_perder_lo_demas`,
`test_confirmar_aumento_muestra_alerta_si_confirmar_aumento_falla`
(`confirmar_aumento` mockeado para lanzar `ValueError`, confirma el
`QMessageBox.warning`); `test_foco_se_mantiene_igual_tras_volver_a_una_
columna` actualizado (sin `campo_periodo` en la cadena). pyflakes limpio.
Suite conjunta de `test_gui_panel_control.py`/`test_gui_aumentos.py`/
`test_aumentos.py`/`test_avance_mes.py`: 184 passed, 3 failed — los 3
son los ya documentados de `test_avance_mes.py` por el reloj real del
sandbox (ver "Fallos conocidos del sandbox/contenedor" más arriba).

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

## General: grilla ve el mes anterior si la fecha real no lo alcanzó + explicación de sincronización + 4 opciones ante base desactualizada + barra roja a la altura del título

Varios pedidos "General" juntos:

> "Quiero que en las visualizaciones de las grillas, si estoy parado en
> diciembre por ejemplo pero estoy en fecha real de noviembre, que me
> permita ver las grillas de ese mes, el anterior. Siempre con el mes
> donde estoy parado por defecto. Cuando la fecha real pase a diciembre
> ahi ya no, que se muestre como opción de diciembre para adelante.
>
> Quiero que me expliques el tema del archivo de la BD y la
> sincronización. Ponele que yo tengo un archivo de BD anterior a la
> última que se sincronizó, quiero levantar ese copia si o si, por
> cualquier cosa, porque no puedo acceder a la cuenta de drive por un
> hackeo o lo que fuere, hoy por hoy tengo totalmente bloqueada esa
> posibilidad..?
>
> Mas allá de tu respuesta, me gustaría que si manualmente pongo en la
> carpeta donde levanta el programa una BD anterior a la sincronizada,
> que me de cuatro opciones: 1) acceder al sistema con esa BD solo
> lectura como para que no pise la sincronizada (no hace falta
> contraseña maestra, lo que se trabaja queda ahi, se cierra, y al
> volver a abrir el sistema me haría la misma pregunta); 2) que el
> sistema me obligue a seleccionar el backup sincronizado ya sea
> localmente o en la carpeta de drive para que de ahi en mas siga con
> el manejo habitual; 3) Salir, abortar el ingreso al sistema; 4)
> Opción de pisar el sincronizado con una copia anterior, con dos
> pantallas de alerta previos recordando lo peligroso de la acción, con
> contraseña maestra obligatoria en este caso.
>
> Una consulta por algo que no probé hasta ahora, estoy usando el
> sistema en una notebook con una resolución de 1920x1080, ponele que
> instalo el programa en una computadora en la cual estoy usando una
> resolución menor o mayor, va a afectar la distribución de los
> elementos en pantalla que trabajamos..?
>
> Quiero que la barra roja de avance mes adelantado esté a la altura
> del nombre de cada formulario, no en la linea superior, desde la
> mitad hasta la punta derecha, asi queda a la par de la etiqueta y no
> baja el contenido de la solapa en la visualizción por esa linea
> extra"

### 1. Grilla operativa: opción de ver el mes anterior si la fecha real todavía no lo alcanzó

`GrillaOperativaWidget.combo_periodo` (`app/gui/widgets/grilla_operativa.py`,
compartido por Reservas regulares/aisladas, Oferta, Novedades×3 y la
pantalla "Grilla operativa") solo ofrecía desde `periodo_actual(conn)`
hacia adelante (13 meses). Si "Avanzar de mes" ya dejó al sistema
parado en un período que la fecha real todavía no alcanzó
(`not puede_avanzarse_mes(conn)`, mismo chequeo que usa Avance de mes
para saber si está "adelantado"), ahora se antepone una opción extra
con el período anterior — el default sigue siendo siempre el período
donde está parado, nunca el anterior. Apenas la fecha real alcanza el
período operativo, la opción deja de ofrecerse sola (se decide una
sola vez, al construir el widget — mismo criterio ya existente de este
combo, que tampoco se reconstruye a mitad de sesión por otros motivos).

Tests nuevos en `tests/test_gui_grilla_operativa.py`:
`test_combo_periodo_ofrece_el_mes_anterior_si_la_fecha_real_no_lo_alcanzo`/
`test_combo_periodo_no_ofrece_el_mes_anterior_una_vez_que_la_fecha_real_lo_alcanza`
(mismo patrón `_congelar_hoy_real` de `test_avance_mes.py`, pisando
`date.today()` en `dias`/`avance_mes`).

### 2. Explicación de sincronización (sin cambio de código)

Respondido en el chat: el sistema no tiene integración con la API de
Drive — `Configuracion.CarpetaBackup` es una carpeta local que el
cliente de escritorio de Google Drive sincroniza por su cuenta,
`app/negocio/backup.py` solo copia archivos ahí adentro.
`Configuracion.UltimoBackupPropio` (dentro de la base, no la fecha de
archivo) guarda qué backup "dice ser" esta base; al arrancar se
compara contra el backup más nuevo que haya en la carpeta sincronizada
(`hay_backup_mas_reciente_sin_sincronizar`). El escenario de la
clienta (reemplazar a mano el archivo de base por uno viejo, sin poder
acceder a la cuenta de Drive) ya disparaba este mismo chequeo —
confirmado y resuelto con las 4 opciones del punto siguiente.

### 3. Diálogo de base desactualizada: de 3 a 4 opciones

`DialogoBaseDesactualizada` (`app/gui/dialogos_seguridad.py`) tenía
"Restaurar y continuar" / "Continuar sin sincronizar" (con contraseña
maestra, persistente vía archivo marcador) / "Salir". La única vía de
escape (B) mezclaba dos intenciones distintas que la clienta pidió
separar:

- **Restaurar y continuar** (sin cambios): el camino recomendado.
- **Ver solo lectura (copia temporal)** (nuevo): sin contraseña — no
  hace falta, no puede dañar nada. `gui_main._abrir_en_solo_lectura`
  copia el archivo viejo a una carpeta temporal descartable y arranca
  sobre ESA copia, nunca sobre el archivo real ni nada sincronizado.
  No es un archivo SQLite realmente abierto en modo de solo lectura
  (`file:...?mode=ro`): `init_database`/`sembrar_valores_por_defecto`
  corren migraciones y siembra en cada arranque, que necesitan poder
  escribir — una base vieja puede estar atrasada varias migraciones, y
  abrirla de verdad en solo lectura rompería el arranque mismo.
  Trabajar sobre una copia descartable da la misma garantía que
  importa sin ese problema. `activar_modo_sin_sincronizar` se aplica
  sobre la COPIA (nunca sobre el archivo real), así que si de todas
  formas se tocara algún botón de backup en esa sesión, `generar_
  backup` se niega. Al cerrar, la copia se pierde — el archivo viejo
  real queda sin tocar, así que el próximo arranque repite el mismo
  cartel, tal como pidió la clienta.
- **Pisar lo sincronizado con esta copia** (nuevo, el más peligroso):
  hace que esta copia vieja pase a ser la versión "oficial" que ven
  todas las instalaciones de ahí en más — llama a `generar_backup(conn)`
  directo, que sube un backup nuevo (más reciente que cualquier otro
  ya sincronizado) con los datos de esta copia. Dos pantallas de
  alerta previas (`QMessageBox.warning`, Sí/No con default en No) más
  contraseña maestra obligatoria — el único de los cuatro caminos con
  doble confirmación, por ser el único que puede hacer perder datos de
  otras instalaciones.
- **Salir del programa** (sin cambios).

Tests actualizados/nuevos en `tests/test_gui_dialogos_seguridad.py`
(renombrados de `_elegir_sin_sincronizar` a `_elegir_solo_lectura`/
`_elegir_pisar_sincronizado`, uno nuevo por cada combinación de las
dos alertas + contraseña) y `tests/test_gui_main.py`
(`test_abrir_en_solo_lectura_copia_el_archivo_y_no_toca_el_original`,
confirma que el archivo original queda intacto después de escribir en
la copia).

### 4. Resolución de pantalla (sin cambio de código)

Respondido en el chat: la ventana arranca siempre maximizada, así que
no depende de 1920x1080; los anchos/altos calibrados pixel a pixel son
para el contenido, no para llenar la pantalla — en una resolución
mayor sobra espacio (stretches), en una menor la mayoría de los
paneles están dentro de un `QScrollArea`. No se esperan elementos
cortados o inaccesibles en otra resolución.

### 5. Barra roja de avance adelantado/fecha ficticia: de fila propia arriba de todo a overlay a la altura del título

`VentanaPrincipal._barra_fecha_ficticia` (`app/gui/main_window.py`) era
una fila propia (`QLabel` de ancho completo) arriba de navegación +
contenido, agregando una línea que empujaba todo el resto hacia abajo
cuando estaba visible (modo fecha ficticia o avance adelantado). Pedido
explícito de la clienta: que quede "a la par" del título Nivel 1
(`tituloPantalla`) de la pantalla mostrada, "desde la mitad hasta la
punta derecha", sin agregar ninguna fila.

Pasa a ser un widget flotante (`QLabel(self)`, sin padre en ningún
layout — geometría puesta a mano con `setGeometry`/`raise_()`, nunca
`addWidget`). `_reposicionar_barra_fecha_ficticia` (nuevo) ubica la
barra en cada cambio de sección/texto (`_actualizar_barra_fecha_
ficticia`) y en `resizeEvent` (nuevo, override de `VentanaPrincipal`):
busca el `tituloPantalla` de `self._pila.currentWidget()`
(`findChild`, cualquier pantalla real del sistema tiene exactamente
uno, por convención), calcula la mitad del ancho de esa pantalla y
pone la barra desde ahí hasta el borde derecho, a la altura Y y con el
alto del título. Sin ningún `tituloPantalla` a la vista (la pantalla
de ícono inicial, antes de elegir cualquier sección) el aviso no deja
de mostrarse — es independiente de qué sección esté elegida — solo
usa el borde superior del área de contenido como referencia en ese
caso puntual.

El texto real (bastante largo: "⚠ AVANCE DE MES ADELANTADO — Período
operativo: ... (fecha real de hoy: ...) ⚠") puede no entrar en la
mitad derecha disponible, sobre todo con la ventana no maximizada — se
elide con puntos suspensivos (`QFontMetrics.elidedText`, mismo recurso
que ya usa el resto del sistema para columnas angostas) y el texto
completo queda como *tooltip*.

La llamada inicial a `_actualizar_barra_fecha_ficticia()` en
`VentanaPrincipal.__init__` tuvo que moverse a DESPUÉS de
`setCentralWidget(contenedor)` (antes corría antes) — `mapTo` tira un
warning de Qt y devuelve cualquier cosa si `self._pila` todavía no es
descendiente real de `self` en ese momento.

Tests nuevos/actualizados en `tests/test_main_window.py`: `_secciones()`
pasa a construir cada pantalla de prueba con un `tituloPantalla` real
(`_pantalla_con_titulo`, mismo mínimo que cualquier pantalla real —
antes eran `QWidget()` pelados, sin nada a lo que alinearse); los tests
que comparaban `.text()` exacto de la barra pasan a comparar contra
`toolTip() or text()` (`_texto_completo_barra_fecha_ficticia`, el texto
puede venir elidido); test nuevo
`test_barra_fecha_ficticia_queda_a_la_altura_del_titulo_y_ocupa_la_mitad_derecha`
(geometría real: mismo Y y alto que el título, X desde la mitad de la
pantalla hasta el borde derecho, no vive en el layout del central
widget). Captura de pantalla offscreen (modo fecha ficticia, Panel de
control) confirmó visualmente el resultado.

Suite conjunta de `test_gui_grilla_operativa.py`/`test_gui_dialogos_
seguridad.py`/`test_gui_main.py`/`test_main_window.py`/`test_backup.py`:
todos passed, sin fallos nuevos.

## Reservas aisladas: detalle de reservas del mes anterior, sin importe, si todavía no pasaron según la fecha real

> "Quiero que en los mensajes de texto que se generan para
> profesionales de categorías A las reservas del mes anterior al cual
> estoy parado se detallen siempre y cuando sean iguales o posteriores
> a la fecha real del día, pero sin importe, ya que el importe va a
> estar incluído dentro del saldo anterior. Es decir, un ejemplo, si
> estoy parado en diciembre, el profesional tuvo en noviembre una
> reserva del 15/11 y otra en el 29/11, la fecha real es 29/11, y tiene
> una reserva del 4/12, en el detalle tendría que salir la del 29/11
> sin importe para que quede como recordatorio (el saldo va a estar
> incluído en saldo anterior) y la del 4/12"

`mensaje_detalle_reserva_aislada` (`app/negocio/mensajes.py`) solo
mostraba reservas del mes del mensaje (`del_mes`) y posteriores a ese
mes (`posteriores`, ya sin importe) — nunca nada del mes ANTERIOR,
asumiendo que ya quedó resumido en "Saldo pendiente mes anterior".
Pero si el operador está parado adelante de la fecha real (avance de
mes adelantado), puede haber reservas del mes anterior que, en la
realidad del calendario, todavía no pasaron — pedido explícito: que
sigan apareciendo como recordatorio, sin importe (ya está en el saldo
anterior), filtradas por `Fecha >= fecha_real(conn)` (no `fecha_actual`,
que en este escenario queda recortada al período operativo).

`anteriores_recientes` (nuevo): reservas del mes `sumar_meses(periodo, -1)`
con `Fecha >= fecha_real(conn)`. Se muestran en una sección nueva
"_RECORDATORIO MES ANTERIOR_" (mismo formato itálico que "_RESERVAS
POSTERIORES_"), ANTES del detalle del mes en curso (son cronológicamente
anteriores) — sin `monto_fn` para las normales (mismo mecanismo que
"posteriores", que ya omite el importe sin esto) y con el `_lineas_
reservas_extraordinarias` nuevo parámetro `mostrar_monto=False` para
las extraordinarias (antes esa función SIEMPRE mostraba el monto
manual, sin forma de omitirlo — los otros 3 call sites existentes no
pasan este parámetro, quedan con el comportamiento de siempre). También
suman a `edificios_mencionados`/`unidades_mencionadas` (mención de
dirección y placas), mismo criterio que el resto de las reservas
mostradas en el mensaje.

Tests nuevos en `tests/test_mensajes.py`:
`test_detalle_aislada_mes_anterior_posterior_a_fecha_real_se_muestra_sin_importe`
(escenario exacto de la clienta: 15/11 no aparece, 29/11 sin importe,
4/12 con importe, el recordatorio va antes del detalle del mes),
`test_detalle_aislada_mes_anterior_antes_de_fecha_real_no_se_menciona`,
`test_detalle_aislada_mes_anterior_extraordinaria_tambien_sin_importe`.
pyflakes limpio. Suite de `test_mensajes.py`: 76 passed.

## Panel de control: estadísticas en base a montos a generar (no a liquidaciones emitidas) + horas aisladas de categoría A ya confirmadas aunque no se envió el mensaje

> "Al avanzar de mes entiendo que las estadísticas que aparecen en el
> panel de control van en base a las liquidaciones emitidas, quiero
> que lo que aparezca ahi sea en base a los montos a generar, no
> importa si se emitieron o no las liquidaciones. Lo mismo las horas
> aisladas de los profesionales A, por mas que no les haya enviado el
> mensaje, es decir cuando están en celeste en el centro de mensajería,
> aunque esten de azul o celeste ya las contemple de entrada como
> estadística confirmada."

### Liquidaciones (categoría R): bug real confirmado

`_desglose_liquidaciones_periodo` (`app/negocio/panel_control.py`,
alimenta "Total liquidado"/"Balance del negocio"/"Monto a cobrar" del
cuadrito "Estadísticas principales") acotaba el recálculo a los
profesionales con una fila en `LiquidacionEmitida WHERE Periodo =
periodo` — un profesional R con reservas/cargos cargados pero que
TODAVÍA no emitió su liquidación de este período quedaba afuera del
cuadrito entero. Fix: la lista de profesionales a recalcular pasa a
ser TODO profesional de `CATEGORIAS_CON_LIQUIDACION_MENSUAL` ("R"), sin
mirar `LiquidacionEmitida` — `calcular_liquidacion` es un cálculo puro
(no depende de que exista una emisión previa), así que no hace falta
que haya una fila emitida para poder recalcularla.

Test nuevo en `tests/test_panel_control.py`:
`test_desglose_liquidaciones_incluye_profesional_que_todavia_no_emitio_su_liquidacion`
(profesional R con reserva regular cargada, SIN ninguna `Liquidacion
Emitida`, confirma que el cuadrito ya lo contempla).

### Horas aisladas (categoría A): ya estaba resuelto

Investigado antes de tocar nada: `fuera_de_liquidacion_periodo`
(`app/negocio/balance.py`, alimenta "Horas aisladas por fuera de la
liquidación" del Panel de control) y `_horas_aisladas_periodo`
(`app/negocio/panel_control.py`, "Cantidad horas aisladas mensuales")
ya leen directo `ReservaAislada WHERE Estado = 'Confirmada'` por
fecha, sin mirar en ningún momento `EstadoMensajeriaPeriodo.
MensajeAisladaGenerado` (el campo que decide si un profesional A se ve
celeste o azul en el Centro de mensajería) — no hacía falta ningún
cambio de código, la garantía que pidió la clienta ya estaba.

Test nuevo en `tests/test_balance.py` (deja la garantía explícita, no
solo investigada):
`test_fuera_de_liquidacion_periodo_cuenta_aisladas_aunque_no_se_haya_enviado_el_mensaje`
(reserva Confirmada sin ninguna fila en `EstadoMensajeriaPeriodo` para
ese profesional/período — sigue "celeste" — confirma que igual cuenta).

pyflakes limpio en `app/negocio/panel_control.py` y los dos archivos de
test. Suite conjunta de `test_liquidaciones.py`/`test_balance.py`/
`test_panel_control.py`/`test_gui_panel_control.py`: 176 passed.

## Avance de mes: bug real — categoría A terminaba con el saldo invertido (no sumaba el bruto de sus aisladas)

Bug real reportado por la clienta, con base real adjunta para investigar:

> "Hice el avance de mes de noviembre a diciembre, la profesional A3
> Lucia tenía un saldo de noviembre en contra de $44122, al hacer el
> avance de mes arrancó como que el saldo es de $43821 a favor de
> ella."

Investigado contra la base real: `_traspasar_saldos`
(`app/negocio/avance_mes.py`, Paso 2 del avance de mes) hace
`SaldoCuentaAnterior_nuevo = SaldoCuentaAnterior + SaldoCuentaActual`
para TODOS los profesionales por igual — correcto para categoría R
(`SaldoCuentaActual` se acredita con lo generado al emitir su
liquidación, `liquidaciones.emitir_liquidacion`), pero roto para
categoría A: un A nunca tiene liquidación mensual propia
(`CATEGORIAS_CON_LIQUIDACION_MENSUAL = ("R",)`), así que nada acredita
nunca ese campo con el bruto de sus aisladas — el único mecanismo que
lo toca es `pagos.registrar_pago`, que le RESTA el pago. Confirmado
contra la base real de Lucía: noviembre tenía $91.122 de reservas
aisladas y $47.000 de pagos ya registrados (`movimiento_periodo_
aislada` = 91.122 − 47.000 = $44.122, el número exacto que dio la
clienta); pero `SaldoCuentaActual` solo había acumulado los `-47.000`
de los pagos (nunca los +91.122 del bruto), así que el traspaso sumó
ese campo tal cual y dejó a Lucía con -$43.821 (a favor) en vez de con
los +$44.122 que realmente debía.

Esto es el mismo concepto ya resuelto para MOSTRAR el saldo
(`pagos.saldo_actual_mostrado`, que para un A calcula el bucket en vivo
con `mensajes.movimiento_periodo_aislada` en vez de leer `SaldoCuenta
Actual`) pero nunca se aplicó al TRASPASO real de fin de mes — el
traspaso seguía usando el campo crudo para las cuatro categorías por
igual.

**Fix:** `_traspasar_saldos` pasa a recibir `periodo_cerrado` (ya
disponible en `avanzar_mes`, antes no se lo pasaba) y, para cada
profesional, el "bucket" a sumar es: `movimiento_periodo_aislada(conn,
id, periodo_cerrado)` si es categoría A, `SaldoCuentaActual` para el
resto — mismo criterio exacto que `saldo_actual_mostrado`, aplicado
ahora también al traspaso real, no solo a la pantalla.

Test nuevo en `tests/test_avance_mes.py`:
`test_traspaso_de_saldo_categoria_a_usa_el_movimiento_real_del_periodo_no_saldo_cuenta_actual`
(profesional A con `SaldoCuentaActual` seteado a un valor "trampa"
deliberadamente absurdo (-$999.999) para que el test falle fuerte si
el traspaso volviera a mirar ese campo; reserva aislada + un pago
parcial, confirma que `SaldoCuentaAnterior` termina en el `movimiento_
periodo_aislada` real, no en el campo crudo). pyflakes limpio. Suite
conjunta de `test_avance_mes.py`/`test_gui_reservas.py`/`test_mensajes.
py`/`test_pagos.py`/`test_liquidaciones.py`/`test_reservas.py`: sin
fallos nuevos más allá de los ya documentados del sandbox (reloj real
y calibración de fuentes).

## Reservas aisladas: corrección automática de "Período a imputar" para un mes ya cerrado + mensaje con títulos separados

Dos pedidos de la clienta sobre Reservas aisladas/extraordinarias:

> "Si yo estoy cargando una reserva aislada a un profesional R por el
> mes anterior para que se impute y cargue a la liquidación del mes
> actual, ejemplo, estoy parado en diciembre, cargo una reserva del
> 30/11, no importa lo que ponga en período a imputar, quiero que lo
> corrija al poner la fecha de la reserva para que se incluya dentro
> de la liquidadación de diciembre para evitar errores. Creo que
> tendría que setear 'Período siguiente' en ese caso, por mas que yo
> haya puesto la otra opción.
>
> En el mensaje para profesionales de horas aisladas del mes anterior
> por fechas aun vigentes que no tienen que tener el importe ya que el
> saldo está incluído dentro del saldo anterior separame el título con
> el recordatorio del mes anterior para esas reservas que queden y
> otro título con el mismo formato que diga 'Reservas mes de {mes
> actual}' con el detalle. Luego cuando no haya mas reservas del mes
> anterior para recordar que el mensaje vuelva al formato habitual."

### 1. "Período a imputar" se corrige solo para un mes ya cerrado

`_resolver_periodo_imputar`/el `_crear()` de Reservas aisladas y
extraordinarias (`app/gui/pantallas/reservas.py`) resolvían el combo
"Período a imputar" ("actual"/"siguiente") siempre RELATIVO al mes de
la fecha cargada — correcto para el caso normal, pero si esa fecha cae
en un mes que YA CERRÓ (anterior al período operativo, ej. reserva del
30/11 parada en diciembre) y el operador elige "actual" por error (o
sin pensarlo), la reserva queda imputada a noviembre — una liquidación
que ya no se vuelve a calcular nunca, así que esa reserva nunca entra
a ninguna liquidación.

`_periodo_imputado_resuelto` (nueva, compartida por el `periodo_
imputado` que se graba en la `ReservaAislada` y por `_resolver_
periodo_imputar`, que decide qué liquidación regenerar): si el mes de
la reserva es anterior al período operativo vigente (`periodo_
actual(conn)`), fuerza el período operativo actual sin importar qué
haya elegido el operador en el combo — es el único período todavía
abierto al que puede entrar. Para una reserva del mes en curso o
futuro, sigue el comportamiento de siempre (combo "actual"/"siguiente"
relativo al mes de la fecha).

Test nuevo en `tests/test_gui_reservas.py`:
`test_crear_reserva_aislada_de_mes_pasado_fuerza_periodo_siguiente_aunque_se_elija_actual`
(reserva del 14/10 parada en noviembre, combo puesto a mano en
"Período actual" — sin la corrección resolvería a octubre, un mes ya
cerrado; confirma que queda imputada a noviembre igual). Test
preexistente `test_columna_periodo_imputado_en_tabla_de_aisladas`
actualizado (fija `PeriodoOperativoActual` al mismo mes de la fecha de
prueba, para que elegir "actual" a propósito siga resolviendo a ese
mismo mes y no al forzado por esta corrección).

### 2. Mensaje de detalle: título propio para el recordatorio del mes anterior y otro para el detalle del mes en curso

`mensaje_detalle_reserva_aislada` (`app/negocio/mensajes.py`) ya traía
("Reservas aisladas: detalle de reservas del mes anterior", ronda
anterior) una sección "_RECORDATORIO MES ANTERIOR_" sin importe
seguida directo del detalle del mes en curso, sin ningún título que
los separara — quedaba ambiguo cuál línea era cuál. Cuando hay
recordatorio, se agrega ahora un segundo título, mismo formato
itálico, "_RESERVAS MES DE {MES}_" (`mes_texto(mes).upper()`, mismo
criterio que "FERIADOS MES DE ..."), antes del detalle del mes en
curso. Sin ningún recordatorio (el caso de siempre, mes a mes normal),
el mensaje sigue exactamente igual que antes — sin este segundo
título, "el formato habitual".

Tests en `tests/test_mensajes.py`:
`test_detalle_aislada_mes_anterior_posterior_a_fecha_real_se_muestra_sin_importe`
ampliado (confirma el segundo título y el orden: recordatorio → título
nuevo → detalle del mes); test nuevo
`test_detalle_aislada_sin_recordatorio_mes_anterior_no_agrega_titulo_de_reservas_del_mes`
(sin recordatorio, ninguno de los dos títulos nuevos aparece).

pyflakes limpio en `app/gui/pantallas/reservas.py`, `app/negocio/
mensajes.py` y los archivos de test tocados.

## Vacaciones: selector de fecha arranca en 1/1 del año que viene (o hoy) + recalcular si cambia la reserva regular

Tres pedidos de la clienta sobre `_PanelVacaciones` (`app/gui/pantallas/
novedades.py`) y el modelo de negocio de `vacaciones.py`:

> "Si yo estoy parado en diciembre, y tengo que cargar vacaciones para
> 2027, quiero que el selector de fecha arranque seteado en el 1/1/27.
> Si ya llegaramos a estar en el 2027, que ese selector arranque en el
> día de la fecha real. Si yo tengo a un profesional que me confirmó
> vacaciones ahora para enero, las registro, si luego ese profesional
> me modifica la reserva, el sistema debe detectar que hay vacaciones
> agendadas y debe rehacer el cálculo de las mismas en base a la
> reserva vigente al período de vacaciones."

### 1-2. Desde/Hasta arrancan en 1/1 del año elegido si es futuro, en hoy si es el actual

`campo_desde`/`campo_hasta` arrancaban siempre en el día de hoy, sin
importar qué "Año calendario a imputar" (`spin_anio`, admite cualquier
año, "para consultar años anteriores o cargar por adelantado el que
viene") estuviera elegido — cargar vacaciones de 2027 parado en
diciembre de 2026 los dejaba en una fecha de 2026, que ni siquiera
entra en el año que se está imputando.

`_actualizar_fecha_default_por_anio` (nueva): si el año elegido es
POSTERIOR al año de `fecha_actual(conn).year`, el default pasa a ser el
1/1 de ESE año; si es el año en curso (el caso de siempre), sigue
siendo hoy. Se llama desde `reiniciar()` (entrada a la solapa/F5 —
siempre resuelve a "hoy", porque ahí el año recién se acaba de resetear
al actual) y desde `_anio_cambio()` (cuando el operador cambia el año a
mano — el único momento en que puede resolver a un 1/1 futuro).

Tests nuevos en `tests/test_gui_novedades.py`:
`test_fecha_default_vacaciones_arranca_en_hoy_cuando_el_anio_es_el_actual`,
`test_fecha_default_vacaciones_salta_al_1_de_enero_si_se_elige_un_anio_futuro`,
`test_fecha_default_vacaciones_vuelve_a_hoy_si_se_corrige_el_anio_al_actual`.

### 3. Modificar la reserva regular después de agendar una vacación dejaba sus valores congelados y desactualizados

`crear_vacacion` (`app/negocio/vacaciones.py`) congela
`ValorSemanalAlMomentoDelRegistro`/`ValorBonificado`/`FraccionSemana
Consumida`/los dos `Cupo*Porcentaje` en base a la reserva regular
VIGENTE AL MOMENTO DE REGISTRAR la vacación (`fecha_actual(conn)`, "hoy").
Si el profesional modifica después esa reserva (otro horario, otro
día) para un período que incluye o es posterior a una vacación ya
agendada, esos valores quedan leyendo una reserva que ya no corre más
— nada los recalculaba.

`simular_vacacion` suma dos parámetros nuevos, ambos con default que
preserva el comportamiento de siempre (`crear_vacacion` no los pasa):
`fecha_referencia_horas` (qué fecha usar para "reserva vigente" al
calcular horas semanales/valor semanal — default "hoy", pero
`recalcular_vacacion` pasa el FechaDesde de la propia vacación, "la
reserva vigente al período de vacaciones" tal cual lo pidió la
clienta) y `excluir_id_vacacion` (para que el cupo "ya consumido" del
año no cuente la fracción que esta misma vacación ya tenía guardada —
si no, se duplicaría al recalcular). `_semanas_consumidas_en_anio` 
suma el mismo parámetro de exclusión.

`recalcular_vacacion(conn, id_vacacion)` (nueva): repite el cálculo de
`simular_vacacion` para una vacación YA EXISTENTE con esos dos
parámetros, y graba el resultado sobre la misma fila (sin tocar
FechaDesde/FechaHasta). `recalcular_vacaciones_profesional(conn,
id_profesional)` (nueva): recalcula todas las vacaciones "agendadas"
de ese profesional —`FechaHasta >= fecha_actual(conn)`, una vacación ya
terminada no se toca, ya se usó para liquidar un período cerrado— en
orden cronológico (para que el cupo "ya consumido" que ve cada una ya
refleje el recálculo de las anteriores del mismo año).

Se llama desde `_PanelReservasRegulares._modificar_seleccionada`
(`app/gui/pantallas/reservas.py`), justo después de que
`modificar_reserva_regular` se aplica con éxito — "si luego ese
profesional me modifica la reserva" es específicamente el botón
"Modificar reserva" de Reservas regulares, no se tocó el camino de
Crear/Eliminar.

Tests nuevos en `tests/test_vacaciones.py`:
`test_recalcular_vacacion_refleja_la_reserva_modificada_despues_de_registrarla`,
`test_recalcular_vacaciones_profesional_solo_toca_las_que_no_terminaron`,
`test_recalcular_vacacion_no_duplica_su_propia_fraccion_en_el_cupo`. Test
nuevo en `tests/test_gui_reservas.py`:
`test_modificar_reserva_regular_recalcula_las_vacaciones_agendadas_del_profesional`
(crea una reserva Lunes 1hs, agenda una vacación a futuro sobre ese
Lunes, modifica la reserva a 3hs vía "Modificar reserva", confirma que
el `ValorBonificado` de la vacación ya agendada pasa a reflejar las
3hs nuevas).

pyflakes limpio en `app/gui/pantallas/novedades.py`,
`app/gui/pantallas/reservas.py`, `app/negocio/vacaciones.py` y los tres
archivos de test tocados. Suite conjunta de `test_vacaciones.py`/
`test_gui_novedades.py`/`test_gui_reservas.py`/`test_liquidaciones.py`/
`test_reservas.py`: ver corrida final antes de este commit.

## Mensajes de categoría A: bug real — una llave imputada a otro período no aparecía en el detalle de ese período

Bug real reportado por la clienta mientras revisaba el caso A3 Lucía
de la ronda de arriba, con el caso testigo de A30 Morgana en la misma
base real:

> "Tengo llaves que registré en noviembre para imputar en el mes de
> diciembre, como el caso de A30, no me la incluyó en el detalle, me
> lo corroborás por favor..?"

Investigado contra la base real: el depósito de A30 (`LlaveMovimiento.
Fecha='2026-11-29'`) tanto en `movimiento_periodo_aislada` como en el
propio `mensaje_detalle_reserva_aislada` (`app/negocio/mensajes.py`)
filtraba la tabla `LlaveMovimiento` por `Fecha LIKE 'AAAA-MM-%'` (la
fecha REAL en que se cargó el movimiento) — a diferencia de
`CargoEspecial`/`HistorialPagos`, en esas mismas dos funciones, que ya
filtran por `PeriodoImputado` (a qué período se imputa económicamente,
columna que existe justo para este caso: "Llaves: devolución monto/
período default" de una ronda anterior). Una llave cargada a fin de
noviembre con "Período a imputar" en diciembre quedaba buscándose
siempre en el mes de su fecha real (noviembre), nunca en el período al
que en verdad se imputó.

**Fix:** las dos consultas de `LlaveMovimiento` en `mensajes.py` pasan
de `Fecha LIKE ?` a `COALESCE(PeriodoImputado, substr(Fecha, 1, 7)) =
?` — un movimiento con `PeriodoImputado` cargado (cualquiera creado con
el código ya corregido de `asignar_llave`/`devolver_llave`) se cuenta
en el período al que se imputó; uno viejo, de antes de que existiera
esa columna (siempre `NULL`), sigue cayendo en el mes de su `Fecha`
real, mismo comportamiento de siempre — el fallback no les cambia nada.
`app/negocio/balance.py` (`fuera_de_liquidacion_periodo`, Panel de
control) se deja SIN TOCAR a propósito: su propio docstring documenta
que es un reporte deliberadamente "por Fecha real del mes" (qué pasó
de verdad ese mes calendario), un concepto distinto al saldo imputado
de un A — no es el mismo bug.

**Caso A30 puntual (sin fix de código posible):** sus dos movimientos
de llave en la base real tienen `PeriodoImputado = NULL` — quedaron
creados con una versión de la app anterior a que existiera esta
columna, así que no hay ningún período imputado que recuperar para
ellos. El fix de código alcanza para toda llave que se registre de acá
en adelante (una vez que la clienta actualice la app que tiene en uso),
pero esos dos movimientos puntuales necesitan una corrección a mano
si corresponde que entren en diciembre.

Tests nuevos: `tests/test_mensajes.py`
(`test_movimiento_periodo_aislada_llave_usa_periodo_imputado_no_fecha_real`,
`test_movimiento_periodo_aislada_llave_sin_periodo_imputado_usa_la_fecha`,
`test_detalle_aislada_deposito_de_llave_usa_periodo_imputado_no_fecha_real`
— mismo escenario exacto: llave con `Fecha='2026-11-29'`/
`PeriodoImputado='2026-12'`, confirma que no cuenta en noviembre y sí
en diciembre; el segundo test confirma que sin `PeriodoImputado` sigue
cayendo en el mes de la fecha, sin romper los tests preexistentes que
nunca pasaban esta columna). pyflakes limpio en `app/negocio/
mensajes.py` y el archivo de test. Suite conjunta de `test_mensajes.py`/
`test_llaves.py`/`test_pagos.py`/`test_balance.py`/`test_panel_control.
py`/`test_gui_mensajeria.py`/`test_gui_llaves.py`: 394 passed, 3 failed
— los 3 son los ya documentados de `test_gui_mensajeria.py` por el
reloj real del sandbox cerca de fin de mes (ver "Fallos conocidos del
sandbox/contenedor" más arriba), ajenos a esta ronda.

## Cuatro pedidos sueltos: título del mensaje de aisladas, depósito default en Llaves, ítem default en Extraordinarias, bug de Oferta con VigenciaFin dentro del mes buscado

Cuatro pedidos de la clienta, cada uno sobre una pantalla distinta:

> "Reservas aisladas: en el mensaje para reservas aisladas en lugar de
> 'Recordatorio reservas aisladas' poné como título 'RESERVAS MES DE
> {mes anterior}'.
>
> Movimientos y tenencias de llaves: que en el cuadro de diálogo de
> asignar copia al profesional por defecto depósito esté siempre como
> Depósito abonado.
>
> Reservas extraodinarias: que en el cuadro de diálgo 'Item a cargar'
> el valor por defecto precargado sea 'Reserva extraordinaria'.
>
> Oferta de consultorios: estoy generando una oferta por opciones de
> una hora los viernes entre 15 y 18hs. Tengo un consultorio, el 2 del
> 9no 'C' que se libera en enero, la consulta es a partir de
> diciembre, me lo está mostrando como alternativa. No tendría que
> hacerlo, adjunto BD."

### 1. Mensaje de aisladas: segundo título con el nombre del mes anterior

El título "_RECORDATORIO MES ANTERIOR_" (de la ronda anterior,
"Reservas aisladas: corrección automática de 'Período a imputar'...")
pasa a nombrar el mes igual que el título que ya tiene al lado
("_RESERVAS MES DE {MES}_" para el mes en curso): queda
"_RESERVAS MES DE {MES ANTERIOR}_" (`mes_texto` sobre el mes de
`sumar_meses(periodo, -1)`, ya calculado en `prefijo_mes_anterior`).
Mismo criterio exacto que el título del mes en curso, solo que nombra
el mes que corresponde.

Tests actualizados en `tests/test_mensajes.py` (los 6 que comparaban
contra el título viejo, todos con `periodo="2026-12"` → mes anterior
noviembre): reemplazados por `_RESERVAS MES DE NOVIEMBRE_`.

### 2. Llaves: diálogo Asignar — bug real, el depósito no arrancaba siempre en "Abonado"

Investigado: `combo_profesional` en `_DialogoAsignar` usa
`_opciones_profesional` (jerarquía de categoría B/R/A/E/X/C), así que
con algún profesional B en el sistema, el combo arranca
seleccionándolo a ÉL — y `_al_cambiar_profesional()`, llamada al final
de `__init__` para dejar el estado inicial coherente, fuerza
"Bonificado" y deshabilita el combo apenas se abre el diálogo, SIN que
el operador haya tocado nada todavía. El diálogo parecía arrancar en
"Bonificado" en vez de "Abonado" siempre que hubiera algún B, que es
el caso común.

**Fix:** se saca la llamada a `_al_cambiar_profesional()` del final de
`__init__` — el combo "Depósito" se queda en su default hardcodeado
("Abonado", habilitado) hasta que el operador elija un profesional a
propósito (sigue conectada a `combo_profesional.currentIndexChanged`,
así que cualquier cambio real de selección sigue forzando "Bonificado"
para un B, como siempre). Red de protección agregada en `accept()`
(override nuevo): vuelve a evaluar `_al_cambiar_profesional()` justo
antes de cerrar con Aceptado — cubre el caso de que el operador deje
el default (un B) sin tocar el combo y confirme directo, donde Qt
nunca dispara `currentIndexChanged` (el índice nunca cambió).

Tests: `tests/test_gui_llaves.py`:
`test_dialogo_asignar_fuerza_bonificado_para_categoria_b` reescrito
para ejercitar un cambio real de selección (pasa primero por R, ya que
B queda preseleccionado por default); nuevos
`test_dialogo_asignar_arranca_en_abonado_aunque_el_default_profesional_sea_categoria_b`
y
`test_dialogo_asignar_corrige_a_bonificado_al_confirmar_sin_tocar_el_combo`.

### 3. Reservas extraordinarias: "Ítem a cargar" arranca precargado

`_PanelReservaExtraordinaria.campo_item` (`QLineEdit`) se dejaba vacío
en `_resetear_formulario` (solo el placeholder gris "Qué se está
cobrando") — pasa a precargarse con el texto literal "Reserva
extraordinaria", tanto al construir la pantalla como en cada
`reiniciar()`/alta siguiente.

Test nuevo en `tests/test_gui_reservas.py`:
`test_campo_item_arranca_precargado_en_reserva_extraordinaria`. Ajustado
`test_crear_reserva_extraordinaria_sin_item_no_crea_nada` (el default
precargado ya no cuenta como "campo vacío" para esa validación — el
test ahora lo vacía a mano antes de intentar crear sin ítem).

### 4. Oferta de consultorios: bug real — VigenciaFin dentro del mes buscado no garantiza un hueco libre ESE mes para el día de semana pedido

Bug real reportado por la clienta, con su base real adjunta para
investigar: un consultorio con una reserva regular de los viernes
cuya `VigenciaFin` caía el 31/12 (un jueves) se ofrecía como
alternativa "verde" para una búsqueda Regular desde diciembre — pero
el último viernes antes del 31/12 es el 25/12, y el próximo ya es
1/1/27: ningún viernes de diciembre queda realmente libre, el
consultorio recién se libera en enero.

Investigado: `oferta_busqueda._ocupado_regular` reutilizaba
`grilla.calcular_ocupacion_regular`, que trata cualquier `VigenciaFin`
dentro del mes activo (o el siguiente) como "liberado" para TODO ese
mes — aproximación a propósito para la vista humana de Disponibilidad/
Propuesta (`grilla._termina_pronto`, con su propio caso real
documentado: "VigenciaFin en el último día del mes activo"). Para una
búsqueda atada a un día de semana puntual, esa aproximación mensual
puede estar directamente mal si el patrón semanal no alinea con el
límite de mes: el consultorio del caso real nunca tiene ningún viernes
libre en diciembre, pero `calcular_ocupacion_regular` lo daba por
liberado igual.

**Fix:** `_ocupado_regular` deja de reutilizar `calcular_ocupacion_
regular` (que sigue sin tocarse — la usan el PDF de Disponibilidad y
Propuesta con su propio criterio, pensado para revisión humana, caso
distinto) y recorre cada fecha REAL de `dia_semana` dentro de
[`fecha_desde` si cae en el mes buscado, fin de mes] contra
`ReservaRegular.VigenciaInicio`/`VigenciaFin` directo. El slot queda
ocupado para el mes solo si TODAS esas fechas están cubiertas (por una
reserva sola o por más de una combinada sin dejar ningún hueco) — si
queda al menos una ocurrencia libre dentro del mes, alcanza para poder
arrancar el compromiso semanal nuevo desde ahí, así que se sigue
ofreciendo ese mismo mes (mismo criterio que ya tenía aceptado la
clienta para "VigenciaFin cae justo el último día del mes activo": no
exige que esté libre desde el día 1 del mes).

Tests nuevos en `tests/test_oferta_busqueda.py`:
`test_regular_no_ofrece_un_consultorio_si_ninguna_ocurrencia_del_dia_esta_libre_este_mes`
(el caso real exacto: viernes con VigenciaFin 31/12, sin alternativas
en diciembre, sí en enero) y
`test_regular_ofrece_un_consultorio_si_la_ultima_ocurrencia_del_dia_coincide_con_la_liberacion`
(caso borde opuesto: la última ocurrencia del día pedido en el mes ya
cae después de la liberación — sigue ofreciéndose ese mismo mes).
pyflakes limpio en `app/negocio/oferta_busqueda.py` y el archivo de
test. Suite conjunta de `test_oferta_busqueda.py`/`test_oferta_
busqueda_whatsapp.py`/`test_pdf_oferta_busqueda.py`/`test_gui_oferta.
py`/`test_grilla.py`/`test_grilla_pdf.py`/`test_lista_espera.py`/
`test_pdf_propuesta.py`/`test_pdf_disponibilidad.py`: ver corrida final
antes de este commit.

pyflakes limpio en `app/gui/pantallas/llaves.py`, `app/gui/pantallas/
reservas.py`, `app/negocio/mensajes.py`, `app/negocio/oferta_busqueda.
py` y los archivos de test tocados de los cuatro puntos.

## Montos: bug real — tipear el decimal con "." en vez de "," lo multiplicaba por 100

Bug real reportado por la clienta sobre "Monto" de Cargos especiales:

> "Cuando pongo en monto el número con el punto con decimales no me lo
> toma, si con coma, tiene que ser con punto."

Investigado: `spin_monto` (`_PanelCargosEspeciales`, `app/gui/pantallas/
novedades.py`) era un `QDoubleSpinBox` plano, sin ningún parseo propio —
Qt resuelve el separador decimal de lo tipeado según el locale del
sistema operativo donde corre la instalación. Confirmado con un repro
forzando el locale a español/argentino (`QLocale`, decimal en ","): "." se
lee como separador de MILES, no como decimal — tipear "150.50" quedaba
en 15050 (el monto multiplicado por 100), silenciosamente, sin ningún
error. Con el locale "C" del sandbox (decimal en ".") el mismo caso no
reproduce, por eso no se había detectado antes.

**Bug más amplio de lo reportado:** `_SpinMonto`/`_SpinMoneda`
(duplicadas en `reservas.py`/`pagos.py`/`configuracion.py` — el widget
de moneda "$ 1.234,56" que usan Reserva extraordinaria, Registrar pagos,
Llaves y los campos de moneda de Configuración general) tenían la
MISMA falla por otra vía: su propio `valueFromText` hacía `texto.
replace(".", "").replace(",", ".")` sin condición — asumía siempre "."
de miles y "," de decimal, así que un "." tipeado como decimal (ej.
"150.50") se leía igual mal (15050), con o sin el locale del sistema de
por medio. Mismo bug, en más pantallas de las que reportó la clienta.

**Fix, de alcance general** (mismo criterio que toda convención subida
a `estilos.py`: un bug confirmado en una pantalla que se repite en otras
se arregla en el mecanismo compartido, no pantalla por pantalla):
`parsear_moneda(texto)` nueva en `app/negocio/formato.py` (inverso de
`formatear_moneda`) — acepta "," O "." como decimal sin ambigüedad: el
separador decimal es el ÚLTIMO "," o "." tipeado, siempre que tenga 1 o
2 dígitos después (ningún monto real tiene 3 o más decimales); un único
separador seguido de 3 dígitos (ej. "1.234") se interpreta como de
miles, no como decimal. Soporta además "$"/"-$" (lo que ya antepone
`formatear_moneda` al re-editar un valor cargado).

Aplicado a:
- `_SpinMonto`/`_SpinMoneda` (`reservas.py`/`pagos.py`/`configuracion.
  py`): `valueFromText` pasa a delegar en `parsear_moneda` en vez de su
  propio reemplazo de caracteres.
- `_SpinImporteControlPagos` (`control_pagos.py`): tenía su PROPIO
  override puntual para aceptar "." además de "," (pedido explícito de
  la clienta en una ronda anterior, solo para los campos "Importe" de
  Control de pagos) — queda redundante una vez que `_SpinMonto` ya
  acepta los dos en todo el sistema, así que se sacó (la clase se deja,
  vacía, por si hace falta volver a diferenciarla).
- `SpinMontoSimple` (nueva, `app/gui/widgets/spin_monto.py`): mismo
  parseo (`parsear_moneda`), pero sin la presentación completa de moneda
  de `_SpinMonto` (sin "$", sin separador de miles en pantalla) — para
  los campos de monto que ya se mostraban "pelados" con un
  `QDoubleSpinBox` plano antes de esta ronda y la clienta no pidió
  cambiarles el formato visual, solo la aceptación del ".". Reemplaza al
  `QDoubleSpinBox` plano en los 5 campos de monto reales del sistema que
  lo usaban: `spin_monto` de Cargos especiales (el reportado),
  `spin_monto` de `_DialogoRefinanciarPlan` y de `_PanelPlanesPago`
  ("Monto a refinanciar", `pagos.py`), `spin_saldo` de
  `_DialogoAjustarSaldo` (Reinicio de prueba) y `spin_valor_maximo`
  ("Valor máximo por hora regular", Oferta de consultorios). Otros
  `QDoubleSpinBox` planos del sistema (porcentajes, horas, MB) no son
  montos y no comparten este bug — no se tocaron.

Tests nuevos: `tests/test_formato.py` (`test_parsear_moneda_acepta_
punto_como_decimal`, el caso real reportado, más coma, separador de
miles con cada decimal, un solo separador con 3 dígitos → de miles,
negativo con formato moneda completo, vacío); `tests/test_gui_novedades.
py` (`test_spin_monto_de_cargo_especial_acepta_punto_como_decimal`);
`tests/test_gui_pagos.py` (`test_spin_monto_refinanciar_y_planes_pago_
aceptan_punto_como_decimal`); `tests/test_gui_reinicio_prueba.py`
(`test_dialogo_ajustar_saldo_acepta_punto_como_decimal`); `tests/
test_gui_oferta.py` (`test_spin_valor_maximo_acepta_punto_como_
decimal`). Los tests de `_SpinImporteControlPagos` preexistentes
(`tests/test_gui_control_pagos.py`, acepta "1500.50"/"1500,50") siguen
pasando igual, ahora heredados de `_SpinMonto` en vez de su propio
override.

pyflakes limpio en `app/negocio/formato.py`, `app/gui/widgets/spin_
monto.py` (nuevo), `app/gui/pantallas/reservas.py`/`pagos.py`/
`configuracion.py`/`control_pagos.py`/`novedades.py`/`oferta.py`/
`reinicio_prueba.py` y los cinco archivos de test tocados. Suite
conjunta de `test_formato.py`/`test_gui_novedades.py`/`test_gui_pagos.
py`/`test_gui_reinicio_prueba.py`/`test_gui_oferta.py`/`test_gui_
control_pagos.py`/`test_gui_configuracion.py`/`test_gui_llaves.py`/
`test_gui_reservas.py`/`test_control_pagos.py`/`test_reinicio_prueba.
py`/`test_pagos.py`: 855 passed, 3 failed — los 3 son los ya
documentados de calibración de fuentes del sandbox (`test_gui_oferta.
py`/`test_gui_reservas.py`, ver "Fallos conocidos del sandbox/
contenedor" más arriba), ajenos a esta ronda.

## Registro de ausencias/Cargos especiales: cartel al tocar "Modificar" avisando que anuló y precargó el formulario

Pedido de la clienta sobre Cargos especiales:

> "Modificar cargo espacial lo elimina, no abre cuadro de diálogo para
> modificar algún registro."

Y sobre Licencias:

> "El botón modificar reserva elimina la reserva, eso debe pasar en
> todas las solapas del registro de ausencias, corroborar."

Investigado antes de tocar nada: el mecanismo de "Modificar" en las
cuatro solapas (Vacaciones/Licencias/Ausencias/Cargos especiales) es el
MISMO, intencional, desde varias rondas atrás (documentado más arriba
en este mismo archivo y en `docs/historial/novedades.md`) — anula el
registro seleccionado y precarga el formulario de arriba con sus datos
para dar de alta la versión corregida, nunca abrió un cuadro de diálogo
aparte en ninguna de las cuatro. El hueco real: no mostraba NINGÚN
cartel en el momento de tocar "Modificar" (el aviso de éxito real llega
recién al volver a tocar "Crear...", de una ronda anterior que
documentaba explícitamente por qué no se avisaba antes: "avisar ahí
sería prematuro") — sin mirar que el formulario se completó solo, da la
sensación de que el botón "solo borró" el registro.

Confirmado con la clienta (`AskUserQuestion`, antes de tocar código):
de las tres opciones (agregar un cartel al anular, cambiar a un diálogo
modal, dejarlo como está) elige la primera — mantener el mecanismo
actual, sumando el aviso que faltaba.

**Fix:** cada uno de los cuatro `_modificar_seleccionada` (`app/gui/
pantallas/novedades.py`) agrega, después de precargar el formulario, un
`QMessageBox.information` nuevo (mismo título que ya usaba el método,
"Modificar {vacaciones/licencia/ausencia/cargo especial}") con el texto
"{Vacación/Licencia/Ausencia/Cargo especial} anulad{a/o}. Corregí los
datos en el formulario y volvé a tocar '{Crear.../Cargar...}' para
confirmar los cambios." — ningún cambio en la lógica de datos (anular +
precargar sigue igual), solo el cartel nuevo al final de cada método.

Tests nuevos en `tests/test_gui_novedades.py`:
`test_modificar_vacacion_avisa_que_se_anulo_para_corregir_y_reconfirmar`,
`test_modificar_licencia_avisa_que_se_anulo_para_corregir_y_reconfirmar`,
`test_modificar_ausencia_avisa_que_se_anulo_para_corregir_y_reconfirmar`,
`test_modificar_cargo_especial_avisa_que_se_anulo_para_corregir_y_
reconfirmar` (cada uno monkeypatchea `QMessageBox.information` para
capturar el texto, en vez de usar el default no-op de la fixture
`_sin_dialogos_modales`, y confirma que aparece exactamente un cartel
con "anulad{a/o}" en el texto). pyflakes limpio en `app/gui/pantallas/
novedades.py` y el archivo de test. Suite de `test_gui_novedades.py`:
153 passed. Suite conjunta de `test_vacaciones.py`/`test_licencias.py`/
`test_ausencias.py`/`test_pagos.py`/`test_liquidaciones.py`: 176
passed, sin fallos nuevos.

## Reservas regulares: no avisar por una aislada existente en feriado/día no laborable + Licencias ya resuelto

Pedido de la clienta sobre Reservas regulares:

> "Creé una reserva regular para un profesional por los lunes de 9 a
> 12hs para diciembre. Al crearla me tiró el aviso de que hay una
> reserva aislada en ese horario para el lunes 7/12, no hace falta que
> me avise porque ese día es un día especial, un día no laborable, ahi
> los horarios en principio se dan como que los profesionales no los
> trabajan. En el caso de que yo si quisiera aparte de la reserva
> regular asignarle horas aisladas para ese bloque ahi si me tiene que
> tirar el aviso y el bloqueo, pero con las horas regulares no hace
> falta ya que en principio los profesionales no trabajan ese día salvo
> aviso fehaciente por parte del mismo."

Investigado: `verificar_conflicto_aisladas_futuras` (`app/negocio/
reservas.py`, llamada desde `crear_reserva_regular`) avisa (sin
bloquear, DC-08 §3.4) por cualquier aislada YA confirmada que se
superponga con el horario de la regular nueva, dentro de su vigencia —
sin mirar si esa ocurrencia puntual cae en un feriado/día no laborable.
Ya existía el criterio inverso (`verificar_conflictos_aislada`, usada al
crear una aislada NUEVA): ahí, si el día es feriado, una reserva
regular existente se considera "libre" todo el día y ni siquiera avisa
— pero nunca se había aplicado en esta otra dirección.

**Fix:** `verificar_conflicto_aisladas_futuras` descarta (no genera
`Conflicto`) cualquier aislada cuya `Fecha` sea `es_feriado_relevante`
(mismo criterio/import ya usado en `verificar_conflictos_aislada`, sin
duplicar lógica). El segundo pedido de la clienta (crear una aislada
NUEVA para ese mismo bloque sigue avisando/bloqueando igual que
siempre) no necesitó ningún cambio: `verificar_conflictos_aislada`
nunca se tocó, y su chequeo aislada-contra-aislada (distinto del
aislada-contra-regular que sí se descarta en feriado) sigue corriendo
siempre, sin excepción por feriado — eso es justo lo que pidió que
siguiera bloqueando.

Test nuevo en `tests/test_reservas.py`:
`test_reserva_regular_sobre_aislada_en_feriado_no_avisa` (escenario
exacto: aislada confirmada un lunes marcado "Día no laborable", crea la
regular nueva sobre ese mismo horario, confirma `advertencias == []`).
pyflakes limpio en `app/negocio/reservas.py` y el archivo de test.
Suite de `test_reservas.py`: 78 passed. Suite conjunta de `test_gui_
reservas.py`/`test_feriados.py`/`test_lista_espera.py`/`test_oferta_
busqueda.py`: 277 passed, 2 failed — los 2 son los ya documentados de
calibración de fuentes del sandbox (`test_gui_reservas.py`, ver
"Fallos conocidos del sandbox/contenedor" más arriba), ajenos a esta
ronda.

### Licencias: "selector de año en Hasta" — ya estaba resuelto

Pedido de la clienta:

> "El botón modificar reserva elimina la reserva, eso debe pasar en
> todas las solapas del registro de ausencias, corroborar. El selector
> de año en hasta que esté por defecto en el año en curso del mes en
> donde estoy parado virtualmente."

Investigado antes de tocar nada: el campo "Hasta" de Licencias arranca
en el sentinel `_FECHA_SIN_DATO` (`QDate(2000, 1, 1)`, "(sin fecha)") —
el hallazgo real de la clienta que esto describe ("el selector de
fecha hasta... me lleva al año 2000") ya se investigó y arregló en una
ronda anterior: `_instalar_calendario_arranca_hoy`/
`_FiltroCalendarioArrancaHoy` (`app/gui/pantallas/reservas.py`, ya
importado en `novedades.py` para Licencias) re-paginea el popup del
calendario a `fecha_actual(conn).year`/`.month` — "hoy operativo", el
mes del período virtual en donde está parado el operador, no el año
real del sentinel ni siquiera la fecha real del sistema si hay un
avance de mes adelantado de por medio — mientras el campo siga en
"(sin fecha)", sin tocar su valor real. Ya hay un test que confirma
exactamente esta garantía: `test_licencias_hasta_calendario_arranca_
hoy_mientras_este_en_sin_fecha` (`tests/test_gui_novedades.py`). No
hacía falta ningún cambio de código — este pedido coincide exactamente
con ese fix ya cerrado.

## Liquidaciones: bug real — el plazo de pago extendido no frenaba el recargo ni la reversión del descuento

Bug real reportado por la clienta, con base real adjunta para investigar:

> "Tengo a profesionales R38 y R54, los dos tienen plazo extendido
> hasta el día 15 configurado en su ficha, me genera la liquidación con
> recargos y reversión de descuentos, eso recién lo tiene que aplicar
> cuando vence ese plazo extendido."

Investigado contra la base real: R38/R54 tienen `Profesional.
DiaPlazoExtendidoAutomatico = 15` cargado en la ficha (el campo que
`_aplicar_plazos_extendidos_automaticos`, `app/negocio/avance_mes.py`,
usa para materializar `PlazoPagoExtendido` solo al avanzar de mes), pero
`PlazoPagoExtendido` seguía en `NULL` para el período vigente — el
campo nunca llegó a materializarse para este período (configurado
después del último avance, o por cualquier otro motivo no cubierto por
ese mecanismo). `calcular_liquidacion` (`app/negocio/liquidaciones.py`)
nunca miraba NINGUNO de los dos campos: `saldo_sigue_atrasado =
saldo_anterior > tolerancia` decidía solo por el saldo, sin ninguna
excepción por plazo extendido — de ahí salen tanto el recargo
(`ajuste_saldo_atrasado`) como la reversión del descuento por horas
semanales (`reversion_descuento`, vía `pierde_descuento`). `Plazo
PagoExtendido` SÍ se usaba en otro lado (`mensajeria.py`, para la
coloración de Centro de mensajería), pero nunca en el motor de cálculo
de la liquidación en sí.

**Fix:** antes de fijar `pierde_descuento`, se evalúa si hay un plazo
extendido vigente (hoy operativo <= la fecha límite) por CUALQUIERA de
dos vías — alcanza con una:
- `PlazoPagoExtendido` ya materializado, tal cual.
- `DiaPlazoExtendidoAutomatico` de la ficha, resuelto DIRECTO contra el
  día del período que se está liquidando (no el de la última vez que se
  materializó `PlazoPagoExtendido`) — este es el que resuelve el caso
  real de R38/R54, sin depender de que el próximo avance de mes vuelva
  a materializarlo.

Si cualquiera de las dos está vigente, `saldo_sigue_atrasado` se fuerza
a `False` para esta liquidación — ambos efectos (recargo y reversión)
quedan sin aplicar mientras dure la gracia, sin tocar `ajuste_pct`/
`tolerancia` ni ningún otro cálculo. Vencido el plazo (cualquiera de
las dos fuentes, o sin ninguna configurada), vuelve a evaluarse por
tolerancia tal cual, igual que siempre. `limpiar_plazos_vencidos_o_
regularizados` (`mensajeria.py`, coloración de Centro de mensajería) no
se tocó — sigue siendo un mecanismo aparte.

Confirmado contra la base real: antes del fix, R38 daba `pierde_
descuento_horas=True` (reversión $354.813,50, recargo $24.453,81) y R54
`pierde_descuento_horas=True` (reversión $143.965,44, recargo
$15.443,46) para diciembre, con "hoy operativo" en 2026-12-01 (dentro
del plazo hasta el 15); después del fix, los dos dan `pierde_descuento_
horas=False`, reversión y recargo en $0.

Tests nuevos en `tests/test_liquidaciones.py`:
`test_plazo_extendido_vigente_no_pierde_descuento_ni_recarga`/`test_
plazo_extendido_vencido_vuelve_a_perder_descuento_y_recargar`
(`PlazoPagoExtendido` materializado, vigente/vencido),
`test_dia_plazo_extendido_automatico_protege_aunque_no_este_
materializado`/`test_dia_plazo_extendido_automatico_vencido_vuelve_a_
recargar` (el caso real de R38/R54: solo `DiaPlazoExtendidoAutomatico`
configurado, `PlazoPagoExtendido` en `None`). pyflakes limpio en
`app/negocio/liquidaciones.py` y el archivo de test. Suite de `test_
liquidaciones.py`: 60 passed. Suite conjunta de `test_liquidacion_
simulada.py`/`test_mensajeria_negocio.py`/`test_avance_mes.py`/`test_
pdf_liquidacion.py`/`test_gui_panel_control.py`/`test_gui_mensajeria.
py`: 248 passed, 6 failed — los 6 son los ya documentados del reloj
real del sandbox (3 de `test_avance_mes.py`, 3 de `test_gui_
mensajeria.py` cerca de fin de mes, ver "Fallos conocidos del sandbox/
contenedor" más arriba), ajenos a esta ronda.

## Placas: bug real — un profesional podía terminar con dos placas activas en el mismo tablero sin ningún aviso

Bug real reportado por la clienta, con su base real adjunta para investigar:

> "Busco profesional R108, me ofrece para imprimir la que corresponde
> (29 del 15 'H') y aparte una placa personalizada de otro profesional
> (25 del 15 'H')."

Investigado contra la base real: las placas 25 y 29 de esa unidad
("15 'H'", edificio Imperio) tenían las DOS `IdProfesional` = R108
(María Lara Gallelli) — ninguna era de otro profesional; la 25 es
personalizada con su propio nombre ("Lic. M. Lara Gallelli", una
variante abreviada). Confirmado con la clienta (`AskUserQuestion`)
antes de tocar código: lo que hacía falta no era ningún cambio de
datos puntual, sino un guardarraíl — `asignar_placa` nunca liberaba
sola ninguna posición vieja del mismo profesional en la MISMA unidad
al asignarle una nueva, así que podía terminar con dos placas activas
a la vez en el mismo tablero sin ningún aviso. Tener más de una placa
a la vez SÍ es válido (y está documentado así) entre unidades
DISTINTAS (ej. una estándar en una y una personalizada en otra), pero
nunca tuvo sentido dentro de la misma unidad.

**Fix:** `placa_existente_en_unidad(conn, *, id_unidad, id_profesional,
excluir_posicion)` nueva en `app/negocio/placas.py` — ¿el profesional
ya tiene otra placa en esta misma unidad (una posición distinta de la
que se está asignando/reasignando ahora)? `_confirmar_sin_duplicado_en_
unidad` (`app/gui/pantallas/placas.py`), llamada desde `_asignar_nueva`
y `_reasignar` antes de `asignar_placa`: si encuentra una, abre un
`QMessageBox` con dos botones propios — "Liberar la otra posición y
continuar" (llama a `liberar_posicion` sobre la vieja y sigue) o
"Cancelar" (default, no asigna nada) — en vez de dejarlo pasar en
silencio como hasta ahora.

Tests nuevos en `tests/test_placas.py`: `test_placa_existente_en_
unidad_detecta_otra_posicion_del_mismo_profesional`, `test_placa_
existente_en_unidad_excluye_la_propia_posicion` (reasignar la MISMA
posición al mismo profesional no cuenta como duplicado), `test_placa_
existente_en_unidad_no_cuenta_otra_unidad` (el caso válido entre
unidades distintas sigue sin avisar). `tests/test_gui_placas.py`
(reusa el recurso `_simular_click` ya probado en `test_gui_dialogos.
py` para clickear un botón de `QMessageBox` sin abrir el loop modal
real de `exec()`): `test_asignar_nueva_avisa_y_libera_si_el_
profesional_ya_tiene_otra_placa_en_la_unidad` (caso real exacto de
R108: confirma que la vieja se libera sola y la nueva queda asignada),
`test_asignar_nueva_cancela_si_se_elige_cancelar_en_el_aviso_de_
duplicado`, `test_reasignar_avisa_si_el_profesional_ya_tiene_otra_
placa_en_la_unidad`.

pyflakes limpio en `app/negocio/placas.py`, `app/gui/pantallas/placas.
py` y los dos archivos de test. Suite de `test_gui_placas.py`/`test_
placas.py`: 112 passed, 2 failed — los 2 son los ya documentados de
calibración de fuentes del sandbox (ver "Fallos conocidos del sandbox/
contenedor" más arriba), ajenos a esta ronda. Suite conjunta de `test_
gui_placas_para_timbres.py`/`test_pdf_placas.py`: 23 passed.

## Pagos: bug real — el aviso de "Restablecer descuentos" aparecía para cualquier categoría, no solo R

Bug real reportado por la clienta:

> "Estoy cargándole un pago a un profesional categoría A al período
> anterior, me salta el avis de que si quiero reestablecerles los
> descuentos, a los profesionales de esa categoría no se les hacen
> descuentos. El aviso estaría válido para profesionales categoría R
> unicamente, ya que los B no generan importes, a los E se los abona
> los cabeza de equipo, a los X no se les hace mas descuento porque no
> están mas en el espacio y a los C nunca se les generó importe
> alguno."

Investigado: `registrar_pago` (`app/negocio/pagos.py`) calcula
`cruza_tolerancia` (el booleano que decide si la GUI de Registrar pagos
pregunta "¿Restablecer el descuento por horas semanales...?",
`_preguntar_restablecer_descuento`) solo mirando si `SaldoCuentaAnterior`
pasó de estar por encima de `ToleranciaDeudaDescuento` a estar dentro —
sin ningún chequeo de categoría. Ese descuento (DC-06 §5.2,
`DescuentoSuspendidoPeriodo`) es un concepto que solo existe para la
liquidación mensual de un R (`CATEGORIAS_CON_LIQUIDACION_MENSUAL =
("R",)`) — para cualquier otra categoría, la pregunta no tiene nada que
restablecer y no debería aparecer nunca, tal como lo resumió la clienta
categoría por categoría.

`resolver_profesional_para_cargo` (llamada al principio de
`registrar_pago`) ya rechaza con `ValueError` un pago a B o C antes de
llegar siquiera al cálculo de `cruza_tolerancia` — esas dos categorías
nunca podían disparar el aviso por otra vía (defensa ya existente). Pero
A y X sí pueden recibir un pago normalmente, y un E redirige su saldo al
R cabeza de equipo (el `profesional` ya re-obtenido en `registrar_pago`
después de `resolver_profesional_para_cargo` refleja esa redirección) —
para esos tres casos (A, X, y un E que termina resolviendo a un R que
cruza la tolerancia correctamente) no había ningún filtro.

**Fix:** `cruza_tolerancia` solo se evalúa si, además de `es_mes_
anterior`, `profesional["CategoriaProfesional"] == "R"` — un único `and`
agregado al `if` existente, sin tocar el cálculo de cruce en sí. Como
`profesional` ya es el del cabeza de equipo para un E (por la
redirección previa), un E cuyo R cruza la tolerancia sigue preguntando
normalmente — correcto, porque ahí sí hay un descuento real de ese R
para restablecer.

Tests nuevos: `tests/test_pagos.py`
(`test_registrar_pago_no_cruza_tolerancia_para_categorias_que_no_son_r`,
parametrizado A/E/X — B/C ya quedan afuera por el `ValueError` de
`resolver_profesional_para_cargo`, no hace falta cubrirlos de nuevo
acá); `tests/test_gui_pagos.py`
(`test_registrar_pago_que_cruza_tolerancia_no_pregunta_para_categoria_a`,
reproduce el escenario exacto reportado por la clienta a nivel de
pantalla: un A con el mismo cruce de saldo que dispararía el aviso para
un R, confirma que `preguntar_si_no` nunca se llama). pyflakes limpio en
`app/negocio/pagos.py` y los dos archivos de test. Suite conjunta de
`test_pagos.py`/`test_gui_pagos.py`/`test_liquidaciones.py`/`test_
llaves.py`/`test_balance.py`/`test_panel_control.py`/`test_control_
pagos.py`: 359 passed, sin fallos nuevos.

## Archivo de liquidaciones: "Recordatorios varios" — reemplazo de 2 líneas por 3 nuevas

Pedido explícito de la clienta sobre la sección "Recordatorios varios
para el profesional" del PDF de liquidación:

> "En la sección 'Recordatorios varios para el profesional'
> reemplazame las lineas que empiezan con 'Abonar el total...' y 'Los
> saldos pendiente...' por las siguientes tres manteniendo el orden
> que te pongo acá.
>
> * 'El importe máximo de tolerancia que puede quedar pendiente de un
>   mes a otro es de $ {importe tolerancia}.'
> * 'Excediendo ese tope no se aplican los descuentos por cantidad de
>   horas semanales reservadas y los saldos pendientes reciben un
>   ajuste del {porcentaje ajuste}% para mantener los mismos
>   actualizados.'
> * 'Por inconvenientes en completar el pago dentro del mes liquidado
>   comunicarse con el administrador para arreglar un plazo extendido
>   antes del comienzo del nuevo mes.'"

`_recordatorios` (`app/pdf/liquidacion_pdf.py`) armaba esas dos líneas
viejas con un único parámetro (`ajuste_pct`, ya leído de
`Configuracion.PorcentajeAjusteSaldoAtrasado` en el call site). Pasa a
recibir también `tolerancia` (`Configuracion.ToleranciaDeudaDescuento`,
el mismo campo que ya usa `calcular_liquidacion`/`registrar_pago` para
decidir si un saldo "cruza" el umbral) y `decimales` (ya calculado en
el call site, `decimales_configurados(conn)`) para poder formatear el
importe con `formatear_moneda` (mismo helper que el resto del documento,
"$ 1.234,56") en vez de armar el signo "$" a mano. Las tres líneas
nuevas reemplazan a las dos viejas en el orden exacto pedido — ningún
otro cambio en la sección (las líneas de Placas, que van antes, siguen
igual).

Test nuevo en `tests/test_pdf_liquidacion.py`:
`test_recordatorios_varios_reemplaza_las_dos_lineas_viejas_por_las_tres_nuevas`
(confirma que las dos líneas viejas ya no aparecen, que las tres nuevas
aparecen en el orden pedido, y que el importe/porcentaje configurados
se ven reflejados en el texto real del PDF). pyflakes limpio en
`app/pdf/liquidacion_pdf.py` y el archivo de test. Suite conjunta de
`test_pdf_liquidacion.py`/`test_liquidaciones.py`/`test_liquidacion_
simulada.py`/`test_pagos.py`/`test_gui_pagos.py`: 294 passed, sin
fallos nuevos.

## Registrar pagos: "Saldo anterior" resaltado si está pendiente + "Nuevo saldo anterior" en vivo

Pedido explícito de la clienta:

> "Si el profesional elegido para registrar un pago tiene un saldo
> anterior pendiente quiero que la etiqueta 'Saldo anterior:' y el
> importe esté en negrita y fuente roja. Agregame luego de esa una
> linea que diga 'Nuevo saldo anterior:', ahi estaría el nuevo saldo
> en el caso de que el pago se impute al período anterior, lo calcula
> en vivo. Si el pago que empiezo a completar, es decir, cuando cargo
> el importe, cancela ese saldo en su totalidad, que esa etiqueta
> vuelva a ser sin negrita y en fuente negra."

"Pendiente" es el mismo criterio ya usado en todo el sistema: saldo
POSITIVO = el profesional debe (confirmado en `docs/historial/
sistema.md`, "`Monto` CON SIGNO"); negativo = a favor del profesional,
nunca "pendiente".

`_PanelPagos._actualizar_saldos` (`app/gui/pantallas/pagos.py`) suma
`self.etiqueta_nuevo_saldo_anterior` (nueva, justo debajo de `etiqueta_
saldo_anterior`) y recalcula, en cada cambio de profesional/monto/
período imputado: `imputa_a_anterior` (`periodo_imputado < periodo_
actual(conn)`, mismo criterio que `app.negocio.pagos._campo_saldo`, sin
importarlo — es privado) y `nuevo_saldo_anterior` (`saldo_anterior +
monto` SOLO si `imputa_a_anterior`, si no queda igual al saldo anterior
de siempre — un pago imputado al período actual nunca toca
`SaldoCuentaAnterior`, mismo criterio que `_aplicar_pago`). `pendiente`
(si la etiqueta "Saldo anterior" resalta) es `saldo_anterior > 0`, salvo
que ESTE pago, imputado al período anterior, ya la cancele del todo
(`nuevo_saldo_anterior <= 0`) — ahí vuelve al formato normal.

`combo_periodo.currentIndexChanged` se conecta a `_actualizar_saldos`
(antes no disparaba ningún refresco — nada dependía de qué período
estuviera elegido en los saldos mostrados hasta esta ronda, porque
"Saldo actual"/"Nuevo saldo" ya son el combinado y no les importa a qué
campo se imputa el pago). `_fmt_saldo_label` suma el parámetro
`pendiente_resaltado` — envuelve la etiqueta entera (prefijo + importe)
en `<b><span style="color:{COLOR_ROJO};">...</span></b>` en vez del
`<span>` normal solo sobre el importe.

Tests nuevos en `tests/test_gui_pagos.py`:
`test_saldo_anterior_pendiente_se_resalta_en_negrita_y_rojo`,
`test_saldo_anterior_a_favor_no_se_resalta` (negativo, formato normal,
sin cambios respecto a antes de esta ronda),
`test_saldo_anterior_pendiente_vuelve_a_formato_normal_si_el_pago_lo_cancela`
(imputado al período anterior, monto exacto para cancelarlo),
`test_saldo_anterior_pendiente_sigue_resaltado_si_el_pago_no_se_imputa_al_periodo_anterior`
(mismo monto, pero "Período actual": no lo cancela, sigue resaltado),
`test_nuevo_saldo_anterior_se_calcula_en_vivo_si_se_imputa_al_periodo_anterior`,
`test_nuevo_saldo_anterior_no_cambia_si_se_imputa_al_periodo_actual`.
pyflakes limpio en `app/gui/pantallas/pagos.py` y el archivo de test.
Suite conjunta de `test_pagos.py`/`test_gui_pagos.py`: 173 passed, sin
fallos nuevos. Captura de pantalla offscreen (con `hoja_estilos()`
aplicada) confirmó visualmente los dos estados: saldo anterior
pendiente en negrita/rojo con "Nuevo saldo anterior" debajo, y el mismo
profesional después de cancelarlo con un pago imputado al período
anterior, volviendo al formato normal.

## Horas aisladas: bug real — una reserva agendada con anticipación no actualizaba su tarifa congelada al aplicar un aumento

Pedido de la clienta:

> "Cuando pase de un mes a otro, por las reservas que tenía agendadas,
> las aisladas, los mensajes quedaron grabados con el importe del mes
> anterior, en diciembre los cambié, al cambiarme me tendría que haber
> actualizado eso."

Investigado antes de tocar código: `ReservaAislada.ValorHoraAlMomento
DeLaReserva` (`crear_reserva_aislada`, `app/negocio/reservas.py`)
congela la tarifa del consultorio vigente AL MOMENTO DE CREAR la
reserva — pedido explícito de una ronda anterior, para que una aislada
tomada a fin de mes pero liquidada el mes siguiente use la tarifa de
cuando se tomó, no la del mes en que se liquida. Confirmado con la
clienta (`AskUserQuestion`) que el escenario reportado es el inverso de
ese: una aislada agendada CON ANTICIPACIÓN (ej. tomada en noviembre
para una fecha de diciembre) congela la tarifa de noviembre al crearla,
y si diciembre trae un aumento DESPUÉS de tomada pero ANTES de que la
reserva ocurra, esa tarifa queda vieja para siempre — el mensaje (y la
liquidación) de diciembre debería reflejar la tarifa de diciembre,
porque el servicio se presta en diciembre a ese precio.

Las dos reglas no se contradicen: la tarifa que corresponde es siempre
la vigente EN LA FECHA REAL de la reserva, nunca la del momento en que
se la creó ni la del momento en que se la liquida — coincide con la
tarifa de creación en el caso de siempre (se toma y se usa en el mismo
mes, sin aumento de por medio) y con la congelada de la ronda anterior
(aislada de fin de mes, liquidada el siguiente, sin aumento NUEVO
después de tomada) pero no con una agendada con anticipación que sí
sufre un aumento antes de ocurrir.

Confirmado con la clienta (`AskUserQuestion`) el remedio: recalcular
sola al confirmar un aumento (no dejar de congelar al crear la
reserva, que reabriría el bug ya resuelto).

**Fix:** `recalcular_valor_aisladas_agendadas(conn, *, id_consultorio,
periodo, valor_hora_aislada)` nueva en `app/negocio/reservas.py` —
actualiza `ValorHoraAlMomentoDeLaReserva` a la tarifa nueva para toda
reserva CONFIRMADA de ese consultorio con `Fecha` dentro de `periodo` o
en un mes posterior (nunca una de un mes YA CERRADO, anterior a
`periodo` — esa sigue reflejando la tarifa vigente cuando efectivamente
ocurrió). `confirmar_aumento` (`app/negocio/aumentos.py`) la llama por
cada consultorio actualizado, justo después de grabar su `ValorHora
AisladaActual` nuevo, pasándole ese mismo valor y el `periodo` del
aumento.

Tests nuevos: `tests/test_reservas.py`
(`test_recalcular_valor_aisladas_agendadas_actualiza_las_del_periodo_
en_adelante` — una aislada de diciembre se actualiza, una de noviembre
imputada a diciembre no se toca; `test_recalcular_valor_aisladas_
agendadas_no_toca_canceladas_ni_otro_consultorio`); `tests/test_
aumentos.py` (`test_confirmar_aumento_actualiza_la_tarifa_congelada_
de_aisladas_agendadas`, extremo a extremo: confirma el aumento y
verifica la reserva del período afectado actualizada, la del mes
anterior sin tocar). pyflakes limpio en `app/negocio/reservas.py`,
`app/negocio/aumentos.py` y los dos archivos de test. Suite de `test_
aumentos.py`: 32 passed. Suite de `test_reservas.py` (subconjunto
nuevo): 2 passed. Suite conjunta más amplia (`test_aumentos.py`/`test_
reservas.py`/`test_mensajes.py`/`test_liquidaciones.py`/`test_gui_
aumentos.py`/`test_gui_reservas.py`): 507 passed, 2 failed — los 2 son
los ya documentados de calibración de fuentes del sandbox (`test_gui_
reservas.py`, alto de botón 23 vs. 22, ver "Fallos conocidos del
sandbox/contenedor" más arriba), ajenos a esta ronda (confirmado
reproduciéndolos también contra el código ya en el commit, sin ningún
cambio de esta ronda relacionado a botones/estilos).

## Horas aisladas: migración de reparación retroactiva para aumentos ya aplicados antes del fix anterior

Seguimiento inmediato del punto anterior. La clienta adjuntó una BD
real para verificar el fix recién cerrado:

> "Caso testigo puntual, sigo viendo a profesional A14 con la reserva
> de diciembre y el valor de noviembre"

Investigado contra la base real: el fix anterior (`confirmar_aumento`
llama a `recalcular_valor_aisladas_agendadas` en el momento de aplicar
un aumento) protege cualquier aumento que se confirme DE ACÁ EN
ADELANTE, pero no corrige, por sí solo, un aumento que YA se había
confirmado antes de que ese fix existiera — exactamente el caso de A14:
`AumentoAplicado` tenía una corrida para el período 2026-11 (consultorio
2, de $5273 a $5484), y la `ReservaAislada` de A14 del 1/12 seguía con
`ValorHoraAlMomentoDeLaReserva=5273` (la vieja), nunca actualizada
porque esa corrida pasó antes del fix. Un escaneo más amplio de la
misma base mostró 118 reservas de noviembre/diciembre en la misma
situación (sobre 18 consultorios aumentados) — no era solo A14.

**Fix:** `_recalcular_valor_aislada_de_aumentos_ya_aplicados` (nueva en
`app/db/migraciones.py`, mismo patrón que `_inicializar_valor_aislada_
al_momento_de_la_reserva` — corre en cada arranque, sin ninguna
bandera de "ya corrí", desde `aplicar_migraciones`): repite, para cada
`AumentoAplicadoDetalle` histórico (del más viejo al más nuevo — orden
importante, ver abajo), el mismo cálculo que `confirmar_aumento` ya
hace en vivo para un aumento nuevo, llamando a `recalcular_valor_
aisladas_agendadas` (`app.negocio.reservas`, ya existente del fix
anterior).

La tarifa "nueva" que aplicó cada aumento histórico no quedó guardada
directo (`AumentoAplicadoDetalle` solo guarda el valor PREVIO, para
poder deshacer el aumento con `deshacer_ultimo_aumento`) — se
reconstruye como el `ValorAisladaActualPrevio` del PRÓXIMO aumento que
tocó ese mismo consultorio (si hubo uno después: ES, por definición, la
tarifa que dejó el aumento anterior), o si no la `ValorHoraAisladaActual`
vigente HOY del consultorio (este fue el último aumento que lo tocó).
El orden del más viejo al más nuevo importa porque la llamada de un
aumento más viejo (`Fecha >= su propio período`) también alcanza fechas
posteriores al período del aumento siguiente — si se aplicara después,
pisaría con la tarifa vieja un rango que el aumento más nuevo ya había
corregido bien; procesando en orden cronológico, el más nuevo corre
último y su rango (más angosto, Fecha >= su propio período) termina
ganando sin que el más viejo lo vuelva a tocar después.

Idempotente por diseño, no por bandera: una vez que una reserva ya
tiene el valor correcto (por este backfill, o porque `confirmar_
aumento` ya la cubrió en vivo con el fix anterior), repetir el cálculo
da el mismo resultado — confirmado corriendo `aplicar_migraciones` dos
veces seguidas contra la base real sin que cambie nada en la segunda.

Confirmado contra la base real adjunta: antes del fix, 118 reservas de
noviembre/diciembre con la tarifa desactualizada (incluida la de A14,
$5273 en vez de $5484); después, 0 — y las 14 reservas de OCTUBRE
(anteriores al período del aumento, 2026-11) quedaron sin tocar, como
corresponde.

Tests nuevos en `tests/test_migraciones.py`:
`test_aplicar_migraciones_recalcula_valor_aislada_de_un_aumento_ya_
aplicado` (el caso real de A14: una reserva de diciembre se actualiza a
la tarifa nueva, una de octubre —anterior al período del aumento— no se
toca), `test_aplicar_migraciones_con_dos_aumentos_usa_la_tarifa_
intermedia_correcta` (dos aumentos consecutivos sobre el mismo
consultorio, confirma que una reserva fechada ENTRE los dos queda con
la tarifa que dejó el primero, no con la del segundo ni con la actual
de hoy), `test_aplicar_migraciones_recalcula_valor_aislada_es_
idempotente`. pyflakes limpio en `app/db/migraciones.py`,
`app/negocio/reservas.py` (sin cambios de código, solo el import nuevo)
y el archivo de test. Suite de `test_migraciones.py`: 47 passed. Suite
conjunta de `test_migraciones.py`/`test_reservas.py`/`test_aumentos.py`/
`test_mensajes.py`/`test_liquidaciones.py`: 296 passed, sin fallos
nuevos.

**Seguimiento inmediato, mismo hilo:** mientras se cerraba lo de
arriba, la clienta reportó el mismo síntoma por otra vía:

> "Otro bug, para los profesionales R a los cuales les agendé reservas
> aisladas para diciembre, como R2 Portillo, también incluye en el PDF
> de la liquidación la reserva aislada con el valor anterior."

Investigado contra la misma base real: R2 Portillo tenía el mismo
patrón exacto que A14 (tres reservas de noviembre/diciembre con
`ValorHoraAlMomentoDeLaReserva` desactualizado). Es la MISMA causa raíz,
no un bug aparte — `calcular_liquidacion` (`app/negocio/liquidaciones.
py`) lee ese campo con el mismo `COALESCE(ra.ValorHoraAlMomentoDeLa
Reserva, c.ValorHoraAisladaActual)` que ya usa `mensaje_detalle_reserva_
aislada`, así que la migración de arriba (que corrige la columna en la
tabla, sin filtrar por categoría de profesional) ya corrige el PDF de
un R igual que el mensaje de un A — confirmado corriendo la migración
contra una copia fresca de la base real: las 3 reservas de R2 Portillo
pasaron de sus valores viejos (4111/5278/4329) a los nuevos (4276/
5490/4503) sin tocar nada de código aparte.

Test nuevo en `tests/test_migraciones.py`:
`test_aplicar_migraciones_corrige_tambien_el_monto_de_la_liquidacion_
de_un_r` (profesional R con reserva regular + una aislada agendada con
tarifa vieja, confirma que `calcular_liquidacion(...).total_aisladas_
mes_en_curso` refleja la tarifa nueva después de `aplicar_migraciones`,
sin ningún cambio en `liquidaciones.py`). Suite de `test_migraciones.
py`: 48 passed.

## Movimientos y tenencias de llaves: copiar al portapapeles el mensaje de categoría A al cargar una llave o un cargo especial

Pedido explícito de la clienta:

> "Recién cargué a un profesional categoría A una llave para el período
> en curso, cuando completa el proceso me tiene que cargar en el
> portapapeles el mensaje incluyendo esa llave que acabo de cargar,
> mismo comportamiento para cuando quiera cargar un cargo especial."

Patrón ya existente en el sistema, nunca extraído a un helper compartido
(cada pantalla tiene su propia copia): `_actualizar_portapapeles_si_es_
aislada` en Registrar pagos (`app/gui/pantallas/pagos.py`, ronda de
"Horas aisladas: mensajes con importe desactualizado...") y
`_copiar_mensaje_detalle` en Reservas aisladas — las dos regeneran y
copian solas, sin que el operador tenga que volver a Centro de
mensajería, el "DETALLE RESERVA {MES}" (`mensaje_detalle_reserva_
aislada`, `app/negocio/mensajes.py`) de un profesional categoría A
después de cualquier movimiento que lo afecte. Confirmado leyendo esa
función: no tiene ningún chequeo interno de categoría (solo valida que
el profesional exista) — es el llamador el que tiene que decidir
cuándo corresponde copiar, igual que ya hace `pagos.py` con su propio
`if profesional["CategoriaProfesional"] != "A": return`. Confirmado
también que el mensaje SÍ incluye las líneas de depósito/reintegro de
llave ("+ Depósito por llave .../- Reintegro depósito llave ...",
`app/negocio/mensajes.py`, sección 1 del cuerpo del mensaje) — es
exactamente lo que hace falta actualizar.

**Llaves** (`app/gui/pantallas/llaves.py`, `_PanelLlaves`): método nuevo
`_actualizar_portapapeles_si_es_aislada(self, id_profesional)` (mismo
cuerpo que la versión de `pagos.py`: guard de categoría A, `mensaje_
detalle_reserva_aislada(..., periodo=periodo_actual(self.conn))` en
`try/except ValueError`, `QGuiApplication.clipboard().setText(...)`),
llamado tanto desde `_asignar` (el caso pedido explícitamente) como
desde `_registrar_devolucion` — una devolución también cambia la línea
de reintegro del mismo mensaje, así que copiarla de nuevo ahí sigue el
mismo criterio sin que la clienta tenga que pedirlo aparte. No se
sumó a `_registrar_perdida`: la consulta de `mensaje_detalle_reserva_
aislada` solo trae movimientos `Tipo IN ('Asignación', 'Devolución')`,
una Pérdida no aparece nunca en ese mensaje, así que no habría nada que
actualizar.

**Cargos especiales** (`app/gui/pantallas/novedades.py`,
`_PanelCargosEspeciales`): mismo método nuevo, mismo cuerpo, llamado al
final de `_crear` (después de confirmar el alta y de la regeneración de
liquidación si correspondía).

Tests nuevos: `tests/test_gui_llaves.py`
(`test_asignar_llave_a_categoria_a_actualiza_el_portapapeles`, confirma
"DETALLE RESERVA" y "Depósito por llave" en el texto copiado;
`test_asignar_llave_a_categoria_r_no_toca_el_portapapeles`, un R no
dispara ninguna copia; `test_registrar_devolucion_a_categoria_a_
actualiza_el_portapapeles`); `tests/test_gui_novedades.py`
(`test_crear_cargo_especial_a_categoria_a_actualiza_el_portapapeles`,
`test_crear_cargo_especial_a_categoria_r_no_toca_el_portapapeles`) —
mismo mecanismo de monkeypatch de `QGuiApplication.clipboard()` ya usado
en `tests/test_gui_pagos.py`. pyflakes limpio en `app/gui/pantallas/
llaves.py`, `app/gui/pantallas/novedades.py` y los dos archivos de
test. Suite conjunta de `test_gui_llaves.py`/`test_llaves.py`/`test_gui_
novedades.py`/`test_gui_pagos.py`: 394 passed, sin fallos nuevos.

## Llaves: nueva opción de Depósito "Ajuste (no se cobra pero se devuelve)"

Pedido explícito de la clienta:

> "Aparte de 'Déposito abonado' y 'Depósito bonificado' agregame una
> tercer opción, 'Ajuste (no se cobra pero se devuelve)'. El
> comportamiento es un mix entre las otras dos opciones, no se cobra,
> pero recuerda que en el caso de reintegro de llaves hay que devolver
> el depósito. Es para que esto me permita hacer ajustes fáciles por
> llaves que me quedaron mal asignadas desde antes."

Investigado el modelo antes de tocar código (`app/negocio/llaves.py`):
`LlaveMovimiento.DepositoCobrado` servía dos propósitos a la vez — (1)
decidir si `asignar_llave` genera un `CargoEspecial` real y (2)
pre-tildar "Reintegrar depósito" en `_DialogoDevolucion`. El modo nuevo
necesita separarlos: no genera cargo (como Bonificado) pero sí tiene
que recordar que corresponde reintegrar (como Abonado) — no alcanza con
reusar el booleano existente.

**Modelo de datos:** columna nueva `LlaveMovimiento.AjusteSinCobro`
(`INTEGER NOT NULL DEFAULT 0`, `schema.sql` + `_COLUMNAS_NUEVAS` en
`app/db/migraciones.py`), significativa solo en una fila `Tipo=
'Asignación'`. `DepositoCobrado` se queda en 0 para este modo (ningún
cobro real: sigue siendo correcto para todo lo que ya lee ese campo
como "plata efectivamente cobrada" — `balance.py`, `mensajes.py`, la
columna "Dep. cobrado" de la tabla "Movimientos de llaves").

**`asignar_llave`** (`app/negocio/llaves.py`) suma el parámetro
`ajuste_sin_cobro: bool = False`. Con `True`: no llama a `crear_cargo_
especial` (igual que `cobrar_deposito=False`), pero sí resuelve y
guarda `MontoCobrado` (default `Llave.ValorDepositoActual`, igual que
Abonado) y `AjusteSinCobro=1` — `MontoCobrado` ya era, antes de este
cambio, el campo que `devolver_llave` usa como default del monto a
reintegrar (`asignacion["MontoCobrado"] or 0.0`), así que **`devolver_
llave` no necesitó ningún cambio**: una devolución sobre una asignación
de Ajuste ya reintegra el monto guardado sin que el negocio tenga que
saber en qué modo se asignó. `PeriodoImputado` se queda en blanco para
Ajuste, mismo criterio que Bonificado (ninguno de los dos genera cargo
que imputar).

**GUI** (`app/gui/pantallas/llaves.py`):
- `_DialogoAsignar.combo_deposito` suma la tercera opción. `_al_cambiar_
  deposito` habilita `spin_monto` para "abonado" Y "ajuste" (antes solo
  para "abonado") — el operador necesita poder fijar el importe
  referencia para el reintegro futuro. `valores()` devuelve `ajuste_
  sin_cobro` y resuelve `monto_cobrado` para cualquiera de los dos
  modos que lo necesite. La restricción existente de categoría B
  ("nunca paga depósito", fuerza Bonificado y deshabilita el combo
  entero) no se tocó — no tiene sentido ofrecerle un modo de corrección
  a una categoría que nunca cobra ni devuelve nada.
- `_DialogoDevolucion`: el texto informativo "Depósito original: ..."
  suma un tercer caso ("Ajuste (…), no se cobró nada pero corresponde
  reintegrarlo") y `casilla_reintegro` arranca tildada tanto para
  Abonado como para Ajuste (antes solo `DepositoCobrado`).
- `texto_estado_deposito` (`app/negocio/llaves.py`) suma el parámetro
  `ajuste_sin_cobro` y devuelve "Ajuste" — usado en la columna 2 de
  "Stock de llaves por profesional" (antes solo Abonado/Bonificado).

Tests nuevos: `tests/test_llaves.py`
(`test_asignar_llave_con_ajuste_no_genera_cargo_pero_guarda_monto`,
`test_asignar_llave_con_ajuste_y_monto_manual_distinto_al_default`,
`test_devolver_llave_asignada_con_ajuste_reintegra_el_monto_guardado` —
confirma explícitamente que `devolver_llave` no necesitó tocarse);
`tests/test_gui_llaves.py`
(`test_dialogo_asignar_ofrece_ajuste_con_monto_habilitado_y_sin_
cobrar`, `test_asignar_con_ajuste_no_genera_cargo_especial`, `test_
dialogo_devolucion_muestra_ajuste_y_pretilda_reintegro`). pyflakes
limpio en `app/negocio/llaves.py`, `app/gui/pantallas/llaves.py`,
`app/db/migraciones.py` y los dos archivos de test tocados. Suite
conjunta de `test_llaves.py`/`test_gui_llaves.py`/`test_migraciones.
py`: 196 passed. Suite más amplia (`test_balance.py`/`test_mensajes.
py`/`test_gui_pagos.py`/`test_gui_novedades.py`, por los distintos
lugares que leen columnas de `LlaveMovimiento`): 342 passed, sin
fallos nuevos. Captura de pantalla offscreen (con `hoja_estilos()`
aplicada) confirmó visualmente el combo con las tres opciones y "Monto
cobrado" habilitado con Ajuste seleccionado.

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

### 3. Llaves: Asignar precarga el profesional filtrado en "Movimientos de llaves"

`_DialogoAsignar` (`app/gui/pantallas/llaves.py`) suma el parámetro
`id_profesional_default` — si viene con un id, el combo "Profesional"
arranca en ESE profesional (en vez de en el primero de la jerarquía de
categorías de siempre). `_PanelLlaves._asignar` se lo pasa desde
`self.combo_filtro_movimientos.currentData()` — con el filtro en "Todos
los profesionales" (`None`), el diálogo se comporta exactamente igual
que antes.

Tests nuevos en `tests/test_gui_llaves.py`:
`test_asignar_con_filtro_de_movimientos_activo_precarga_ese_
profesional`, `test_asignar_sin_filtro_de_movimientos_no_precarga_
ningun_profesional` (confirma que sin filtro, o pasando `None` a
propósito, el combo queda igual que sin el parámetro nuevo).

pyflakes limpio en `app/negocio/liquidaciones.py`, `app/negocio/
mensajeria.py`, `app/gui/pantallas/mensajeria.py`, `app/gui/pantallas/
llaves.py` y los tres archivos de test tocados. Suite conjunta de
`test_liquidaciones.py`/`test_mensajeria_negocio.py`/`test_gui_
mensajeria.py`/`test_gui_llaves.py`/`test_llaves.py`/`test_liquidacion_
simulada.py`/`test_avance_mes.py`: 342 passed, 3 failed — los 3 son los
ya documentados de `test_avance_mes.py` por el reloj real del sandbox
(ver "Fallos conocidos del sandbox/contenedor" más arriba), confirmado
reproduciéndolos igual con `git stash`, ajenos a esta ronda.

## Centro de mensajería: bug real — plazo de pago extendido en texto libre + mensaje de violeta + naranja/rojo unificados + nuevo marrón para R

Cuatro pedidos de la clienta, todos sobre el seguimiento de la ronda
anterior ("Centro de mensajería: dos bugs reales... + default de
profesional filtrado en Llaves"), caso testigo R26 Amato:

> "Cargo el plazo a R26 Amato, lo seteo en 7, confirma el movimiento,
> vuelvo a ingresar, lo veo en 7, voy al centro de mensajería, no está
> en violeta, vuelvo a ingresar a la ficha del profesional y el 7 no
> está mas en el campo, está en blanco."

Y, en el mismo hilo, el mensaje final de violeta, y la respuesta a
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

## General: versión "SistemaDF v.2026.12" + selectores en cascada que empujan contenido hacia abajo

Pedido explícito de la clienta:

> "Nombre de la nueva versión del programa 'SistemaDF v.2026.12'. Hay
> algunos selectores en cascada que corren los elementos para abajo
> cuando se depliegan, por ejemplo en 'Búsqueda y asignación de placas'
> al tocar los botones de localidades, edificio y unidades. No se si
> hay que hacer un barrido general consumiendo muchos recursos o te los
> voy diciendo a medida que los voy encontrando, avisame que conviene."

`app/version.py`: `VERSION = "v.2026.11"` → `"v.2026.12"` — único lugar
que define `NOMBRE_Y_VERSION` (título de ventana, pantalla de carga).
Ningún test asertaba el literal viejo (`tests/test_gui_pantalla_carga.py`
solo chequea que exista/no esté vacío).

**Filtros en cascada que empujan contenido (Placas, y las otras 3
pantallas que comparten el mismo widget):** investigado antes de
responder. El botón de Localidad/Edificio/Unidad en Placas (y en Grilla
operativa, Lista de espera, Oferta de consultorios) es
`_FiltroColapsable` (`app/gui/widgets/grilla_operativa.py`) — un botón
más una `QListWidget` que se hace visible/oculta DENTRO del mismo
`QVBoxLayout` de la columna de filtros, no un popup flotante — por
diseño, al desplegarse empuja hacia abajo lo que esté debajo suyo en esa
misma columna. Es el mismo mecanismo, confirmado y aprobado por la
clienta en una ronda anterior (no un bug nuevo) — un fix real (que el
desplegable flote por encima en vez de empujar) implicaría volver a
diseñar el widget como un popup/overlay, no un ajuste de layout
puntual.

Respuesta dada en el chat, tal como pidió la clienta ("avisame qué
conviene"): no conviene un barrido general de las 4 pantallas de una
sola vez — mismo criterio que toda la metodología de esta revisión
("uno por uno", sin barridos completos salvo pedido explícito, ver
"Metodología de trabajo" más abajo). Mejor seguir el mismo criterio de
siempre: si en algún caso puntual el empuje molesta de verdad (tapa un
botón, hace perder de vista algo importante), avisar esa pantalla
puntual y se evalúa un rediseño acotado a ese caso — no uno genérico
para las 4 a la vez.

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

## Liquidaciones: tres casos testigo de la clienta — Luisina Romano, R90 Coltro, R81 Matesanz

Tres pedidos de la clienta en un mismo mensaje, cada uno con su propia
base real/PDFs adjuntos para investigar:

> "Caso testigo, a la profesional Luisina Romano, que la tengo como
> categoría R aún a pesar de que no tiene mas horas en el espacio, se
> le estan generando liquidaciones en cero, corregir eso.
>
> Revisame el caso de R90 Coltro, adjunto liquidación, me incluyó horas
> agregadas a la reserva regular en el mes pasado, esas horas creo que
> las había seteado para corregir la liquidación del mes de noviembre,
> creo que con eso estaba, puede que haya algún error humano de mi
> parte, pero verificalo con la BD y el archivo generado en este mes
> por favor.
>
> Revisame el caso R81 Matesanz, yo le cargué unas horas aisladas del
> 11-11 a imputar en el mes de diciembre, y eso me regeneró una
> liquidación. Yo le había mandado una liquidación a la profesional,
> ella abonó por eso, y luego quedo una deuda mayor ya que imputó al
> mismo período esas horas aisladas. Adjunto el archivo que se le envió
> a ella y el que me regeneró el sistema a mi sin darme cuenta."

### Luisina Romano: no es un bug — es una decisión de datos pendiente

Investigado contra la base real: Luisina Romano sigue cargada como
categoría R (`CATEGORIAS_CON_LIQUIDACION_MENSUAL = ("R",)`) sin
`ReservaRegular` activa ni saldo — cualquier liquidación calculada para
ella da $0, correctamente (no hay ningún cálculo erróneo). El problema
real es otro: una vez que existe AL MENOS UNA fila en
`LiquidacionEmitida` para ella en algún período (de cuando sí tenía
horas), cualquier disparador que "regenera todas las liquidaciones ya
emitidas del período" (ej. `_regenerar_liquidaciones_si_corresponde` en
`configuracion.py`, o el de `porcentajes_fecha_especial.py`) la vuelve
a tocar para siempre, generando una fila nueva en $0 cada vez — no hay
forma de que el sistema "deje de generarle liquidaciones" mientras
siga categorizada R, porque esa categorización es justamente la que
dispara el mecanismo.

**No es un cambio de código que corresponda hacer de este lado**: la
corrección real es una decisión sobre SUS datos (recategorizarla a B/X
según corresponda, desde la ficha en Profesionales, una vez
confirmado que no va a volver a tomar horas) — no algo que deba
tocarse por código sin que la clienta decida el nuevo estado real de
la profesional. Comunicado en el chat, sin cambios de código.

### R90 Coltro: bug real confirmado — `VigenciaInicio` no distingue "cuándo se cargó" de "qué fecha dice"

Investigado contra la base real y los dos PDFs adjuntos (liquidación de
noviembre vs. la generada este mes): confirmado que a Coltro se le
incluyeron de más, en la liquidación de diciembre, horas que YA habían
sido cobradas en la de noviembre — una reserva regular nueva, cargada
DESPUÉS de emitir y enviar la liquidación de noviembre pero con
`VigenciaInicio` fechada unos días ANTES de ese envío (la clienta la
había cargado, según su propia sospecha, "para corregir la liquidación
de noviembre" — confirmado: es exactamente lo que pasó).

**Causa raíz:** `_ids_reservas_tardias`/`_calcular_horas_regulares_
agregadas` (`app/negocio/liquidaciones.py`) decidían si una
`ReservaRegular` era "tardía" (cargada después de emitir/enviar la
liquidación del mes, así que sus horas se excluyen del bruto de ESE mes
y se agregan aparte al mes SIGUIENTE) comparando `VigenciaInicio`
(la fecha que el operador tipeó como inicio de vigencia) contra
`fecha_corte` (la `FechaEmision` de la liquidación Enviada) — pero
`VigenciaInicio` es la fecha que la reserva DICE que empieza a regir,
no la fecha en la que efectivamente se cargó en el sistema. Una reserva
cargada el 5 de diciembre con `VigenciaInicio` puesta unos días ANTES
del envío de noviembre (ej. para que "ya estuviera corrigiendo
noviembre") queda, con ese criterio, calificada como "no tardía" para
noviembre (su VigenciaInicio no supera `fecha_corte` de noviembre) —
PERO el mes siguiente (diciembre), al recorrer el rango de fechas con
el mismo criterio, su VigenciaInicio SÍ queda del lado "agregada" (la
comparación original era `VigenciaInicio > fecha_corte_del_mes_
siguiente`, que cae del lado equivocado para una fecha vieja) — el
resultado neto es que esas horas terminan contándose DOS VECES: una
vez (correctamente) en el bruto normal de diciembre por rango de
fechas, y otra vez como "Horas regulares agregadas" del mes anterior
que se suman aparte.

**Fix:** columna nueva `ReservaRegular.FechaCarga` (`TEXT`, nullable —
`schema.sql` + `_COLUMNAS_NUEVAS` en `migraciones.py`), que separa
"cuándo se cargó el registro" de "qué fecha dice que empieza" — mismo
patrón ya probado en este sistema para el mismo tipo exacto de bug
(`FeriadoTrabajado.FechaCarga`, usado para decidir si un feriado trabajado
entra en la liquidación del mes del feriado o se traslada al siguiente,
según cuándo se cargó, no la fecha del feriado en sí). `crear_reserva_
regular` (`app/negocio/reservas.py`) graba `FechaCarga=fecha_actual
(conn).isoformat()` al crear. `_ids_reservas_tardias`/`_calcular_horas_
regulares_agregadas` pasan a filtrar por `FechaCarga IS NOT NULL AND
FechaCarga > fecha_corte` (ya no por `VigenciaInicio`) — una reserva sin
`FechaCarga` (cualquiera de antes de esta ronda, migrada con `NULL`)
nunca se considera tardía, preservando el comportamiento de siempre
para todo lo ya cargado en el sistema.

Tests nuevos en `tests/test_liquidaciones.py` (`_crear_reserva` suma
parámetro `fecha_carga=None`, default `vigencia_inicio` — preserva el
comportamiento de los tests existentes que no les importa esta
distinción): `test_reserva_cargada_con_anticipacion_y_luego_enviada_
no_se_duplica_el_mes_siguiente`, `test_reserva_cargada_antes_de_
enviar_pero_con_vigencia_futura_no_se_duplica` (reproduce el caso exacto
de Coltro: cargada ANTES de enviar la liquidación del mes, pero con
`VigenciaInicio` posterior a esa `FechaEmision` — la combinación que
rompía con el criterio viejo). pyflakes limpio en `app/db/schema.sql`,
`app/db/migraciones.py`, `app/negocio/reservas.py`, `app/negocio/
liquidaciones.py` y el archivo de test. Suite conjunta de `test_
liquidaciones.py`/`test_reservas.py`/`test_migraciones.py`/`test_gui_
reservas.py`: 398 passed, 2 failed — los 2 son los ya documentados de
calibración de fuentes del sandbox (`test_gui_reservas.py`, alto de
botón 23 vs. 22), confirmados ajenos a esta ronda.

### R81 Matesanz: ya estaba resuelto en el código — overcharge histórico en la BD de la clienta, corrección manual pendiente

Investigado contra la base real y los tres PDFs adjuntos (liquidación
de noviembre enviada a la profesional, la que el sistema regeneró sola,
y la de diciembre actual): la `ReservaAislada` en cuestión (Fecha
2026-11-11, 8hs) tiene `PeriodoImputado='2026-12'` correctamente
guardado en la base — tal como la clienta dice haberlo cargado. La
liquidación de noviembre, sin embargo, SÍ quedó regenerada y reenviada
el mismo día (11-11) con un monto $42.224 más alto, exactamente el
valor de esa aislada a la tarifa de noviembre — y la de diciembre
VUELVE a incluirla (correctamente, como "Horas aisladas trabajada en
noviembre", ya a la tarifa actualizada de diciembre, $43.920) — es
decir, en los documentos reales que tiene la clienta, esa reserva
quedó cobrada DOS VECES.

**Confirmado que el código ACTUAL ya lo resuelve bien**, sin necesidad
de ningún cambio: existe ya un fix de una ronda anterior (caso testigo
R51 Laura Garrido, `_aisladas_periodo` en `app/negocio/liquidaciones.py`)
que excluye del cálculo de un período cualquier aislada con
`PeriodoImputado` explícito a OTRO período, aunque esa liquidación se
recalcule después de cargada — ya cubierto por el test existente
`test_aislada_imputada_al_periodo_siguiente_no_se_cuenta_en_el_mes_de_
su_fecha`. Recalculando la liquidación de noviembre de Matesanz con el
código de HOY contra la copia de su base real (`calcular_liquidacion`,
migraciones aplicadas): `aisladas_mes_en_curso` da vacío — la aislada
queda correctamente excluida de noviembre. La duplicación que ve la
clienta en sus PDFs reales tuvo que generarse con una versión del
sistema ANTERIOR a que ese fix (de una ronda previa a esta) llegara a
su instalación — no es algo que el código de hoy vuelva a producir.

**Lo que sí queda pendiente, y no es un cambio de código sino una
corrección puntual de datos**: la liquidación de noviembre YA enviada
y YA cobrada de más quedó con un saldo $42.224 más alto del que
correspondía, y ese excedente se trasladó como deuda al período
siguiente (diciembre) en el traspaso de saldos del avance de mes.
Comunicado en el chat: para corregirlo hace falta un ajuste manual
puntual del saldo de Matesanz por ese mismo importe (mismo mecanismo ya
existente, "Profesionales: campo 'Saldo cuenta actual' edita el
combinado... alerta antes de guardar ajuste manual") — no algo que
pueda resolverse solo actualizando el sistema, porque el dinero de más
ya quedó facturado y cobrado en un documento real que la profesional
pagó.

Ningún test nuevo hizo falta para este caso (el test que ya prueba este
mecanismo, mencionado arriba, ya cubre exactamente este escenario) —
cierra solo con la verificación empírica contra la base real.

## Liquidaciones: que las que dan $0 no se generen (seguimiento directo de Luisina Romano)

Pedido explícito de la clienta, seguimiento directo del caso Luisina
Romano investigado en la ronda anterior:

> "Si podes agregar que las liquidaciones que dan cero no se generen
> genial."

`emitir_liquidacion` (`app/negocio/liquidaciones.py`) suma el parámetro
`omitir_si_cero: bool = False` (default que no cambia nada para ningún
llamador existente que no lo pase explícitamente). Con `True`: si
`liquidacion.total` (el mismo importe de "Liquidación a abonar" del PDF,
ya redondeado) da $0 Y el delta a acreditar contra la emisión anterior
TAMBIÉN es $0 (`monto_generado - monto_generado_anterior == 0`), no se
persiste ninguna fila nueva en `LiquidacionEmitida` ni se toca
`SaldoCuentaActual` — se levanta `LiquidacionCeroError` (subclase de
`ValueError`) en su lugar. Las DOS condiciones son necesarias, no solo
el total: si `monto_generado` cambió de verdad contra la emisión
anterior (ej. de $5000 a $0 porque se dio de baja la reserva), saltear
la emisión dejaría `SaldoCuentaActual` desactualizado para siempre —
el guardarraíl tiene que ser inofensivo (un no-op real), nunca esconder
un cambio real. Tampoco alcanza con que `monto_generado` sea $0 solo:
un profesional sin actividad este mes pero con un saldo anterior
pendiente real sigue emitiéndose siempre (el chequeo es sobre el TOTAL
a abonar, no sobre lo generado en el período, para no ocultar una
deuda arrastrada).

**Acotado a propósito a los disparadores SILENCIOSOS/en lote** —
`regenerar_si_corresponde` (y, por extensión, cualquier pantalla que lo
use para una regeneración en cadena: Configuración general,
Porcentajes de días especiales) y los dos barridos de `confirmar_
aumento`/`deshacer_ultimo_aumento` (`app/negocio/aumentos.py`) son los
únicos que pasan `omitir_si_cero=True` — son justo el mecanismo que
re-tocaba a Luisina Romano (y a cualquier R sin actividad) cada vez que
CUALQUIER cosa ajena a ella cambiaba (un aumento, un cambio de
configuración), generando una fila nueva en $0 sin que nada hubiera
cambiado de verdad para ese profesional en particular.

Una acción EXPLÍCITA del operador sobre un profesional puntual nunca
pasa este parámetro — ni el botón "Emitir liquidaciones" (`app/gui/
pantallas/liquidacion.py`) ni tildar "Enviada" en Centro de mensajería
(`app/gui/pantallas/mensajeria.py`). Confirmado con la suite de tests
existente que esto es necesario, no solo una decisión de alcance:
varios tests (`test_marcar_enviada_emite_liquidacion_genera_pdf_y_
baja_a_gris` y análogos) ejercitan exactamente el caso de un
profesional "verde" (al día, $0 real) que necesita poder marcarse
Enviada para pasar a gris — bloquear esa emisión rompería ese flujo
real y ya probado, que no tiene nada que ver con el desperdicio que
reportó la clienta.

### Ajustes a tests preexistentes por el nuevo guardarraíl

Tres tests que usaban un profesional "de utilería" (sin ninguna
reserva/saldo, puro $0 todo el tiempo) para ejercitar la MECÁNICA de
una regeneración en lote, sin que el cambio bajo prueba tuviera ningún
efecto real sobre ese profesional en particular, necesitaron ajuste —
no porque el fix esté mal, sino porque esos fixtures representaban
justo el caso que ahora se omite a propósito:

- `tests/test_aumentos.py::test_cantidad_liquidaciones_a_regenerar_
  coincide_con_lo_que_confirmar_aumento_regenera`: los dos profesionales
  de utilería pasan a tener una reserva real en el consultorio
  aumentado, para que el aumento tenga un efecto real sobre ellos (antes
  el aumento no les cambiaba nada: $0 antes y después).
- `tests/test_gui_porcentajes_fecha_especial.py::test_guardar_con_
  cambios_regenera_liquidaciones_ya_emitidas`: el profesional pasa a
  tener un saldo anterior real (`SaldoCuentaAnterior=5000`), mismo
  motivo.
- `tests/test_gui_pagos.py::test_eliminar_pago_mes_anterior_regenera_
  liquidacion_del_mes_en_curso`/`test_deshacer_ultimo_mes_anterior_
  regenera_liquidacion_del_mes_en_curso`: revertir el pago de "Período
  anterior" devuelve a este profesional a $0 real (sin ningún otro
  movimiento) — la tercera emisión que estos tests esperaban ya no se
  genera (sería idéntica a la segunda, un no-op real), pero la garantía
  real que prueban (la liquidación del mes en curso queda marcada como
  no enviada) la sigue cumpliendo la segunda emisión, que nunca llegó a
  marcarse Enviada — se ajustó el `assert len(emisiones)` de 3 a 2, sin
  tocar el resto de cada test.

Tests nuevos en `tests/test_liquidaciones.py`: `test_emitir_
liquidacion_con_omitir_si_cero_no_persiste_si_da_cero` (caso testigo
Luisina Romano exacto), `test_emitir_liquidacion_sin_omitir_si_cero_
persiste_igual_si_da_cero` (el default sigue sin tocar nada),
`test_emitir_liquidacion_con_omitir_si_cero_no_omite_si_hay_saldo_
pendiente_real`, `test_emitir_liquidacion_con_omitir_si_cero_no_omite_
si_el_delta_es_real` (confirma que `SaldoCuentaActual` no queda
desactualizado), `test_regenerar_si_corresponde_no_regenera_si_sigue_
dando_cero` (a nivel del disparador silencioso real).

pyflakes limpio en `app/negocio/liquidaciones.py`, `app/negocio/
aumentos.py` y los cuatro archivos de test tocados. Suite conjunta de
`test_liquidaciones.py`/`test_aumentos.py`/`test_gui_liquidacion.py`/
`test_gui_aumentos.py`/`test_mensajeria_negocio.py`/`test_gui_
mensajeria.py`/`test_profesionales.py`/`test_gui_configuracion.py`/
`test_gui_porcentajes_fecha_especial.py`/`test_reservas.py`/`test_
migraciones.py`/`test_gui_reservas.py`/`test_pagos.py`/`test_gui_
pagos.py`/`test_balance.py`/`test_panel_control.py`/`test_gui_panel_
control.py`: 1086 passed, 3 failed — los 3 son los ya documentados de
calibración de fuentes del sandbox, ajenos a esta ronda.

## Cinco pedidos sueltos: X39 Casagrande (no era bug), refinar omitir_si_cero, recordatorio de placas por mes, violeta sin check de envío, PDF sin reservas vencidas

Cinco pedidos de la clienta en un mismo mensaje, con una base real y un
PDF real adjuntos para investigar el primero y el último:

> "Le imputé un pago a una profesional que pasé a X que en diciembre ya
> no va a reservar mas, X39 Casagrande, antes R99, pagó el total
> liquidado de noviembre $42224, y veo que le quedó un saldo de $1267.
> De donde surgió esa diferencia..?
>
> De las liquidaciones que dan cero, no generar/persistir siempre y
> cuando no haya horarios activos ni otros conceptos. Puede ser que una
> liquidación de cero por mera casualidad conciliando todos los items,
> si hay items involucrados ahi si generarla igual.
>
> En las liquidaciones de los profesionales, en el recordatorio donde se
> dice en que posición del tablero están las placas, que solo figuren
> las placas donde tienen horas regulares activas y horas aisladas
> tomadas en el mes en curso, no anteriores, en el mes de la liquidación
> en si. Por ejemplo, liquidación de diciembre, se rinde una hora del
> 11/11 en el 9no C, esa no; se rinde una hora a tomar en el 15 "H" el
> 15/12, esa si, es para que el profesional recuerde donde tiene las
> placas que pudiera necesitar.
>
> A los profesionales en violeta en la grilla de mensajería deshabilitale
> el check de envío, solo se pueden enviar cuando se ponen en marrón, es
> decir cuando pagan o cuando vence el plazo, lo que ocurra antes.
>
> En los archivos de las liquidaciones no quiero que se detallen las
> reservas vencidas. Ejemplo, R17, me muestra las reservas que
> terminaron el 30/11 para cuando la liquidación es del 12/2026. Es mas,
> creo que te había pedido que todas las reservas regulares que
> terminan, al avanzar de mes, las depure, las elimine, tanto de la
> tabla de reservas como de los detalles de los archivos."

### 1. X39 Casagrande (ex R99): no es un bug — el 3% de recargo por atraso se calculó y acreditó antes de que pagara

Investigado contra la base real adjunta: el 3% de recargo
(`ajuste_saldo_atrasado`, `Configuracion.PorcentajeAjusteSaldoAtrasado`,
se aplica cuando `SaldoCuentaAnterior > ToleranciaDeudaDescuento` y no
hay plazo extendido vigente) se calculó y acreditó a `SaldoCuentaActual`
en una regeneración de diciembre — justo cuando se le estaba dando de
baja la `ReservaRegular` al pasarla de R99 a X39, antes de que
registrara su pago. El saldo combinado pasó de $42.224 (el total del PDF
de noviembre que ya tenía en mano) a $43.491 (con el recargo ya
incluido) — pagó el monto viejo del PDF, no el nuevo con recargo, y
quedó $1.267 pendiente (la diferencia exacta entre $43.491 y $42.224).
El sistema calculó correctamente según sus propias reglas de negocio ya
documentadas (plazo extendido/tolerancia/recargo) — no hay ningún
cambio de código que corresponda acá, el pendiente es real y hay que
cobrarlo o ajustarlo a mano si corresponde condonarlo.

### 2. Refinar `omitir_si_cero`: no omitir si el $0 surge de conciliar ítems reales

Seguimiento directo de la ronda anterior ("Liquidaciones: no generar/
persistir liquidaciones que dan $0"): el guardarraíl original omitía
cualquier liquidación en $0, sin distinguir "no hay nada" (caso Luisina
Romano) de "hay ítems reales que casualmente se cancelan entre sí" (ej.
un cargo especial Crédito que cancela justo el bruto del mes) — la
clienta pidió explícitamente que el segundo caso siga
generándose/persistiéndose igual, aunque el total sea $0.

`Liquidacion.sin_actividad` (nueva, `app/negocio/liquidaciones.py`):
`True` solo si NO hay un solo ítem/concepto involucrado este período (ni
horas regulares activas, ni aisladas, ni cargos, ni feriados, ni
vacaciones/licencias, ni recargo por atraso) — distingue "nada que
liquidar de verdad" del caso de conciliación casual. `emitir_
liquidacion`'s chequeo de `omitir_si_cero` suma esta propiedad como
tercera condición obligatoria (además de `total == 0` y `delta == 0` que
ya tenía) — solo omite el caso de verdad vacío.

Test nuevo en `tests/test_liquidaciones.py`: `test_emitir_liquidacion_
con_omitir_si_cero_no_omite_si_da_cero_por_casualidad_con_items` (un
cargo especial Crédito que cancela exactamente el bruto de una reserva
regular, confirma que con `omitir_si_cero=True` NO se omite ni se lanza
`LiquidacionCeroError`). Los cuatro tests preexistentes de `omitir_si_
cero` (con profesionales sin actividad real, como Luisina Romano) siguen
pasando sin tocarlos — `sin_actividad` evalúa `True` para esos casos
igual que antes. pyflakes limpio. Suite conjunta de `test_
liquidaciones.py`/`test_aumentos.py`/`test_gui_liquidacion.py`/`test_
gui_aumentos.py`/`test_gui_porcentajes_fecha_especial.py`/`test_gui_
pagos.py`: 327 passed.

### 3. PDF de liquidación: recordatorio de placas solo con actividad del mes en curso

`_recordatorios` (`app/pdf/liquidacion_pdf.py`) listaba TODAS las placas
activas del profesional (`Placa.Activo = 1`), sin mirar si todavía tenía
algo vigente en esa unidad — un profesional con una placa en una unidad
donde ya no reserva nada (ni horas regulares activas, ni una aislada de
este mes) seguía viendo el recordatorio de esa posición, sin sentido
como "dónde puede necesitar la placa este mes".

Fix: antes de listar cada placa, se calcula el conjunto de `IdUnidad`
con actividad real DENTRO del mes de esta liquidación — unión de (a)
unidades con una `ReservaRegular` vigente (`VigenciaInicio <=
ultimo_dia AND (VigenciaFin IS NULL OR VigenciaFin >= primer_dia)`,
mismo criterio de "vigente este período" ya usado en el resto del
sistema) y (b) unidades con una `ReservaAislada` Confirmada con `Fecha`
dentro de ese mismo mes (no de meses anteriores, aunque esa aislada se
siga detallando en el cuerpo del documento por arrastre de saldo). Solo
las placas de esas unidades se listan en el recordatorio.

Test nuevo en `tests/test_pdf_liquidacion.py`: `test_recordatorio_de_
placas_solo_lista_unidades_con_actividad_del_mes_en_curso` (cuatro
unidades: con hora regular vigente, con una regular ya vencida, con una
aislada del mes ANTERIOR, con una aislada DE ESTE mes — confirma que
solo las dos primeras... la vigente y la del mes en curso, aparecen).
pyflakes limpio. Suite de `test_pdf_liquidacion.py`: 189 passed (junto
con `test_liquidaciones.py`/`test_pdf_placas.py`/`test_placas.py`).

### 4. Centro de mensajería: violeta ya no puede marcarse Enviada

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

### 5. PDF de liquidación: bug real — "Bloques de horarios regulares reservados" mostraba reservas ya vencidas

Bug real reportado por la clienta, con PDF real adjunto para investigar
(caso testigo R17 Méndez): `_bloques_horarios` (`app/pdf/liquidacion_
pdf.py`) traía TODAS las `ReservaRegular` que alguna vez tuvo el
profesional, sin ningún filtro de vigencia — un bloque con
`VigenciaFin='2026-11-30'` seguía apareciendo en la liquidación de
diciembre, que ya no le corresponde (el horario terminó antes de que
empezara ese mes).

Fix: `_bloques_horarios` suma los parámetros `primer_dia`/`ultimo_dia`
(el rango del mes que se está liquidando, ya calculado en `generar_pdf_
liquidacion`) y filtra `VigenciaInicio <= ultimo_dia AND (VigenciaFin IS
NULL OR VigenciaFin >= primer_dia)` — mismo criterio de "vigente este
período" que el resto del sistema. Los dos tests unitarios de `_tabla_
bloques_horarios` que llamaban a `_bloques_horarios` directo (sin una
liquidación real detrás) se actualizaron para pasar el rango del
período de prueba.

Test nuevo en `tests/test_pdf_liquidacion.py`: `test_pdf_liquidacion_
no_detalla_una_reserva_regular_ya_vencida` (una reserva vencida ANTES
del período liquidado no aparece, una vigente durante el período sí).
pyflakes limpio. Suite de `test_pdf_liquidacion.py`: 57 passed.

**Pendiente, sin implementar — necesita confirmación de la clienta**: el
segundo pedido de este punto ("que al avanzar de mes depure/elimine las
reservas regulares que terminan, de la tabla y de los archivos")
describe un mecanismo que, investigado, nunca llegó a implementarse en
ningún lugar del código (ni `avance_mes.py` ni `reinicio_prueba.py`
tocan `ReservaRegular` por vigencia). El síntoma reportado (la reserva
vencida apareciendo en el PDF) ya queda resuelto con el fix de arriba,
sin borrar nada — pero la clienta también pidió explícitamente borrar
las filas de `ReservaRegular` de la base al avanzar de mes, algo
destructivo e irreversible que puede complicar una auditoría o un
recálculo de una liquidación de un período ya cerrado que dependa de
esos registros históricos. Se le preguntó en el chat si de verdad
quiere ese borrado y, si es así, con qué margen de antigüedad — queda
pendiente de su respuesta antes de tocar código para esa parte.

### Seguimiento: "los ajustes por saldos atrasados solo a R, no a X" + volumen de datos acumulados

Dos preguntas de la clienta sobre lo de arriba, en el mismo hilo:

> "Los ajustes por saldos atrasados solo se hacen a profesionales
> categoría R, a los X no. Corregir.
>
> Cuanto puede ocupar y/o alentizar el sistema la acumulación de
> registros de reservas aisladas y regulares por mucho tiempo..?
> Mucho tiempo puede ser años."

**El recargo ya es exclusivo de R — no era un bug, confirmado contra la
base real**: `ajuste_saldo_atrasado` (el 3% recargo) solo se calcula
DENTRO de `calcular_liquidacion` (`app/negocio/liquidaciones.py`) —
confirmado por búsqueda que ningún otro módulo del sistema (`avance_
mes.py`, `pagos.py`, `liquidacion_simulada.py`) lo toca ni lo recalcula
por su cuenta. Esa función rechaza con `ValueError` cualquier categoría
fuera de `CATEGORIAS_CON_LIQUIDACION_MENSUAL = ("R",)` antes de llegar
a calcular nada — estructuralmente IMPOSIBLE que se compute para X (ni
para A/B/E/C). Reconstruyendo la cronología exacta de X39 Casagrande
contra la base real (`LiquidacionEmitida`/`HistorialPagos`, por
timestamp): los dos últimos regenerados de diciembre con el recargo ya
incluido (`MontoGenerado≈1267`) se generaron el 2026-12-01 a las 11:05
y 12:12 — ambos TUVIERON que correr con ella todavía categoría R (si
ya hubiera sido X, `calcular_liquidacion` habría tirado `ValueError` y
no habría ninguna fila nueva). El pago que registra el saldo pendiente
se cargó recién a las 19:22 ese mismo día, y el pase a X39 ocurrió en
algún momento después de eso — nunca antes de que el recargo ya
estuviera acreditado como R. El $1.267 pendiente es dinero real debido
(el recargo ya corrido mientras era R, que su pago del monto viejo del
PDF no llegó a cubrir), no un cargo que el sistema le siga aplicando
ahora que es X.

Test nuevo en `tests/test_liquidaciones.py`:
`test_ajuste_saldo_atrasado_no_puede_calcularse_para_categoria_x` (un
X con `SaldoCuentaAnterior=42224`, el mismo monto real del caso, de
sobra para disparar el recargo si el guardarraíl no existiera, confirma
`ValueError`) — deja la garantía explícita y nombrada para este caso
puntual, más allá del test genérico preexistente (`test_categorias_
sin_liquidacion_propia_lanzan_error`, que ya cubre las 5 categorías sin
liquidación propia). pyflakes limpio. Suite de `test_liquidaciones.py`:
69 passed.

**Volumen de datos acumulados (sin cambio de código, respondido en el
chat):** investigado el tamaño real de una base de producción (~200
profesionales, 209 `ReservaRegular` activas, 151 `ReservaAislada`,
2124 `LiquidacionEmitida` — ~0,6 MB el archivo completo) y confirmado
que NINGUNA de las dos tablas de reservas tiene un índice propio más
allá de la clave primaria (`CREATE INDEX` no aparece ni una vez en
`schema.sql`) — cualquier consulta que filtre por `IdProfesional`/
`Fecha`/`IdConsultorio` hace un escaneo completo de la tabla. Dicho
esto, SQLite escanea una tabla de texto/números simple a una velocidad
muy alta (decenas de miles de filas por milisegundo en hardware
moderno): aun con varios años de `ReservaAislada` acumulada (la que
más crece, una fila por turno puntual — a un ritmo generoso de
decenas por profesional por año, unos pocos miles de filas al año en
total) el archivo seguiría pesando unos pocos MB y cada consulta
puntual tardaría milisegundos, no segundos. `ReservaRegular` crece
mucho más lento (una fila por horario fijo que se da de alta o se
corrige, no por ocurrencia semanal). La tabla que de verdad crece más
rápido en la práctica es `LiquidacionEmitida` (una fila por cada
reemisión/regeneración, no solo una por mes — la base real ya tiene
2124 filas) — por lejos la candidata a pesar más con el tiempo, aunque
tampoco representa un problema real a la escala de MB/filas que
maneja este sistema. Conclusión: ningún volumen de años de uso normal
de este sistema (reservas + liquidaciones) llega a un tamaño o
velocidad de consulta que vaya a notarse — si alguna vez se nota una
pantalla lenta, la solución apropiada sería sumar índices puntuales a
las columnas que se filtran seguido (`IdProfesional`, `Fecha`), no
purgar datos históricos. No hace falta ningún cambio de código ni de
schema para esto hoy.

### Pedido nuevo: revertir el recargo pendiente al pasar un profesional de R a X

Pedido explícito de la clienta, seguimiento directo del caso X39
Casagrande:

> "Se puede hacer que al pasar el profesional de R a X verifique y
> revierta ese ultimo ajuste de saldo si es que se hizo..? En este caso
> de Casagrande, al pasarla a X en diciembre, tendría que chequear si
> lo hizo con un saldo que derivó en un ajuste, si es el caso lo tiene
> que revertir. Se puede..?"

`recargo_pendiente_de_revertir(conn, id_profesional, periodo)` nueva en
`app/negocio/liquidaciones.py`: busca la ÚLTIMA `LiquidacionEmitida` de
ese profesional para el período — si no hay ninguna, devuelve 0.0; si
la última YA se envió (`EstadoEnvio == "Enviada"`), también devuelve
0.0 a propósito (el recargo ya quedó comunicado en un documento real,
revertirlo en silencio sería tan riesgoso como el bug que originó este
pedido — corregirlo ahí queda para un ajuste manual, mismo criterio que
R81 Matesanz más arriba); si no, recalcula `calcular_liquidacion` para
ese período (el profesional TODAVÍA es R en la base en este punto —
tiene que llamarse ANTES de guardar el cambio de categoría) y devuelve
su `ajuste_saldo_atrasado`.

`_al_guardar_profesional` (`app/gui/pantallas/profesionales.py`, el
hook que corre ANTES de persistir cualquier alta/edición de
Profesional) suma, justo antes de `return valores`: si `registro`
existía como categoría R y la categoría nueva es X, llama a esta
función — si devuelve un importe distinto de 0, lo resta de
`valores["SaldoCuentaActual"]` (que en ese punto ya es el bucket real
resuelto por el bloque de arriba, sea el crudo preservado o el ajustado
a mano) y avisa con un `QMessageBox.information` cuánto se revirtió y
por qué. Corre DESPUÉS del bloque de "Saldo cuenta actual"/alerta de
ajuste manual (para que el revert se aplique sobre el valor final que
se va a guardar, sin importar si el operador también tocó el saldo a
mano en la misma edición) y ANTES de guardar (el profesional sigue
siendo R en la base hasta que `valores` se persista, así que `calcular_
liquidacion` adentro de `recargo_pendiente_de_revertir` todavía puede
recalcularlo sin romper).

Tests nuevos en `tests/test_liquidaciones.py`:
`test_recargo_pendiente_de_revertir_devuelve_el_recargo_de_la_ultima_
emision_no_enviada` (caso real de Casagrande: `SaldoCuentaAnterior=
42224`, 3% de recargo, confirma que devuelve el mismo importe que
`calcular_liquidacion`), `test_recargo_pendiente_de_revertir_da_cero_
si_la_ultima_emision_ya_se_envio`, `test_recargo_pendiente_de_revertir_
da_cero_sin_ninguna_emision`. Tests nuevos en `tests/test_
profesionales.py` (mismo patrón ya usado en este archivo para `_al_
guardar_profesional`, llamándola directo sin pasar por los widgets del
diálogo): `test_al_guardar_profesional_de_r_a_x_revierte_el_recargo_
pendiente` (confirma que `SaldoCuentaActual` queda en $0 y que se avisa
con `QMessageBox.information`), `test_al_guardar_profesional_de_r_a_x_
no_toca_nada_si_la_liquidacion_ya_se_envio`.

pyflakes limpio en `app/negocio/liquidaciones.py`, `app/gui/pantallas/
profesionales.py` y los dos archivos de test. Suite de `test_
liquidaciones.py`: 72 passed. Suite de `test_profesionales.py`: 161
passed, 1 failed — el ya documentado de calibración de fuentes del
sandbox (`test_pantalla_profesionales_botones_quedan_a_la_mitad_del_
alto_default`), ajeno a esta ronda. Suite conjunta más amplia (`test_
pagos.py`/`test_gui_pagos.py`/`test_avance_mes.py`/`test_mensajeria_
negocio.py`/`test_gui_mensajeria.py`/`test_aumentos.py`/`test_gui_
liquidacion.py`): 412 passed, 3 failed — los 3 son los ya documentados
de `test_avance_mes.py` por el reloj real del sandbox, ajenos a esta
ronda.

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

## PDF: plural "trabajada" → "trabajadas" en horas aisladas de más de una hora

Pedido explícito de la clienta, con PDF real adjunto para mostrar el
caso:

> "Dice en uno de los archivos 'Horas aisladas trabajada en
> noviembre...', tendría que decir 'Horas aisladas trabajadas en
> noviembre...'. Corregir el plural del trabajada/s."

`_texto_aislada` (`app/pdf/liquidacion_pdf.py`) ya pasaba la PALABRA a
plural ("Horas aisladas") cuando el bloque dura más de una hora, pero
el VERBO ("trabajada") se quedaba fijo en singular — nunca concordaban
entre sí. Fix: si `palabra` es plural y `verbo == "trabajada"`, pasa a
"trabajadas" ("a trabajar", el otro verbo posible, es invariante — no
hace falta tocarlo).

Test nuevo en `tests/test_pdf_liquidacion.py`:
`test_horas_aisladas_plural_del_mes_anterior_usa_el_verbo_en_plural`.
pyflakes limpio. Suite de `test_pdf_liquidacion.py`: 58 passed.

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

## General: Estadísticas/Balance/Panel de control no se refrescaban al volver a entrar, solo con F5 o reiniciando el sistema

Pedido explícito de la clienta:

> "Cada movimiento, ajuste de saldo, cargo especial, vacaciones, etc,
> que se haga sobre el mes en curso debe refrescar la información de
> las estadísticas, balance de negocio y vista previa del panel de
> control. Tengo que salir del sistema y volver a entrar para que lo
> haga."

Investigado: la regla general de este sistema (ver "F5... distinto de
`showEvent`" más arriba) es que volver a entrar a una solapa
(`showEvent`) SÍ tiene que refrescar los datos calculados (solo F5
además resetea los filtros) — confirmado que la mayoría de las
pantallas ya lo hacen así (ej. `_PanelGastos` en `balance.py`, que ya
llamaba a `actualizar()` en su `showEvent`). Pero cinco paneles
quedaron con el `showEvent` incompleto: solo reponían el foco (mismo
comentario copiado de pantalla a pantalla, "el foco pedido durante la
construcción no alcanza a pegar..."), sin la línea de `actualizar()`
que SÍ tienen sus propios `reiniciar()` (F5) — así que solo volvían a
calcularse al F5 o al reconstruirse desde cero (`__init__`, o sea,
cerrar y volver a abrir el sistema):

- `_PanelAvancePeriodo` (Panel de control, `panel_control.py`) — el
  cuadrito "Estadísticas principales mes en curso"/Balance/Control de
  pagos que la clienta llama "vista previa del panel de control".
- `_PanelHistorialGeneral`/`_PanelEstadisticasVarias` (Estadísticas,
  `estadisticas.py`) — las dos ya calculan el mes en curso 100% en
  vivo (ver sus propios docstrings), así que no hacía falta ningún
  cambio de fondo, solo que `showEvent` las llamara.
- `_PanelIngresos`/`_PanelResultado` (Balance del negocio,
  `balance.py`) — mismo problema; `_PanelGastos`, la tercera solapa de
  esta misma pantalla, ya estaba bien.

**Fix:** en los cinco, `showEvent` suma `self.actualizar()` (en el
mismo orden que `_PanelGastos`: actualizar antes de reponer el foco).
`actualizar()` en los cinco lee los filtros/combos ACTUALES antes de
recalcular (confirmado leyendo cada uno) — no resetea nada, así que no
le pisa ninguna elección al operador, mismo criterio que ya regía para
F5 en el resto del sistema.

Tests nuevos: `tests/test_gui_panel_control.py`
(`test_panel_avance_periodo_showevent_refresca_estadisticas` — un R
nuevo con saldo real cargado DESPUÉS de construir la pantalla ya se ve
en "Total liquidado mes en curso" al reenviar el `QShowEvent`, sin
F5); `tests/test_gui_estadisticas.py`
(`test_historial_general_showevent_refresca_el_mes_en_curso`,
`test_estadisticas_varias_showevent_refresca_sin_perder_los_filtros` —
esta última confirma además que el filtro de rango elegido a mano
sigue intacto); `tests/test_gui_balance.py`
(`test_ingresos_showevent_refresca_sin_perder_el_filtro` — una
liquidación emitida DESPUÉS de construir la pantalla,
`test_resultado_showevent_refresca_sin_perder_el_filtro` — un gasto
operativo cargado después, las dos confirman que el alcance de
ubicación/período elegido no se pisa).

pyflakes limpio en `app/gui/pantallas/panel_control.py`/
`estadisticas.py`/`balance.py` y los tres archivos de test. Suite
conjunta de `test_gui_panel_control.py`/`test_gui_estadisticas.py`/
`test_gui_balance.py`/`test_panel_control.py`/`test_estadisticas.py`/
`test_estadisticas_pantalla.py`/`test_balance.py`/`test_main_window.
py`: 291 passed, sin fallos nuevos.

## Conciliación de las estadísticas de la Vista rápida contra la planilla de la clienta

Pedido explícito de la clienta, con una planilla propia (volcando a mano
todos los conceptos de todas las liquidaciones del período) y una base
real adjuntas para corroborar el cuadrito "Estadísticas principales mes
en curso" de Panel de control ítem por ítem:

> "Del primer cuadro, los items [...] me coinciden. En el item
> 'Reservas aisladas' por $357894, si yo sumo las aisladas dentro de
> las liquidaciones tengo $355709.44, es decir $2184.56 de diferencia.
> Este concepto sería en realidad 'Reservas aisladas mes anterior'. En
> el item 'Feriados trabajados' por $16470, si yo sumo lo que tengo da
> $20973, lo que no incluye creo que es lo de R30 Suarez, por $4503.
> Este concepto en realidad serían Reservas aisladas mes en curso. Si
> una reserva aislada cae en un feriado, ya sea en el mes anterior o
> en el mes en curso, estaría bueno hacer el desglose. En el item
> 'Otros ajustes' por $30936.70 yo tengo $0.44 de diferencia [...].
> Dentro de esa cuenta no contempla una reserva extraordinaria que le
> hice al profesional R18 Galán, fijate si se puede incluír el
> concepto. [...] Lo que marcás como 'Horas aisladas por fuera de la
> liquidación' mas 'Otros conceptos por fuera de la liquidación' me
> coincide con la diferencia [...] de los profesional A [...] Lo que
> no entiendo porque o de donde desglosaste esos $20000."

Investigado a fondo contra la base real adjunta, recalculando con el
código actual (`calcular_liquidacion`/`_desglose_liquidaciones_
periodo`/`fuera_de_liquidacion_periodo`) para reproducir cada número
exacto de su planilla. **Conclusión general: no hay ningún bug — las
dos cuentas cierran centavo a centavo contra la base real** (ver
detalle de cada ítem abajo); las diferencias que encontró vienen de su
propia planilla, no del sistema. Se aprovechó el pedido del desglose
por mes de "Feriados trabajados" para implementarlo (único cambio de
código de esta ronda).

### "Reservas aisladas" ($357894) y "Feriados trabajados" ($16470): confirmado que son correctos, no "mes anterior"/"mes en curso"

`aisladas_en_liquidaciones` ("Reservas aisladas") es la suma de TODAS
las aisladas de la liquidación de cada R — mes anterior Y mes en
curso juntos — que no caen en un feriado; las que sí caen en feriado
se suman a `feriados_trabajados` en su lugar (`_desglose_
liquidaciones_periodo`, pedido de una ronda anterior: "cuando un
profesional R trabaja un feriado se termina cargando como una Reserva
Aislada... para que la sumatoria de este cuadrito refleje el concepto
real"). NO es "mes anterior" como supuso la clienta — es la suma de
los dos meses, sea cual sea.

Recalculando contra la base real: aisladas de noviembre (mes anterior)
sin feriado = $314.961; aisladas de diciembre (mes en curso) sin
feriado = $42.933 (R2 Portillo $16.470 + R18 Galán $21.960 + R30
Suárez $4.503); total = **$357.894**, exacto. "Feriados trabajados" =
la única aislada que cae en un feriado real: R81 Matesanz, 2026-12-07
("Puente turístico"), $16.470 — exacto también.

**R30 Suárez, el caso puntual que generaba la duda:** su aislada de
diciembre es del **2026-12-02** — ese día NO es feriado (los feriados
de diciembre en la base son 7, 8, 24, 25 y 31) — así que el sistema la
clasifica correctamente como "Reservas aisladas" común, no como
"Feriados trabajados". La columna "Feriado dic" de su propia planilla
etiquetaba esta fila como si fuera un feriado trabajado sin serlo —
de ahí la diferencia de $4503 que encontró ahí.

**R18 Galán, la reserva extraordinaria que creía faltante:** SÍ está
incluida — `_aisladas_periodo` ya trae las reservas `EsExtraordinaria`
con su `MontoExtraordinario` (confirmado en la base real: $21.960,
2026-12-13, no es feriado) como parte de `aisladas_mes_en_curso`, así
que ya forma parte de los $357.894 de "Reservas aisladas". No hacía
falta ningún cambio de código — ya estaba.

El $2184.56 de diferencia que vio la clienta es, en definitiva, que su
columna "Aisaladas nov" (como el nombre indica, solo noviembre) no
suma las aisladas de DICIEMBRE que no caen en feriado — para conciliar
a mano, hay que sumar también "Aisaladas nov" + "Feriado dic" (la de
Suárez, que es una aislada común, no un feriado) + "Res.extraord" (la
de Galán) + cualquier otra aislada de diciembre sin columna propia (la
de Portillo).

### "Feriados trabajados": desglose por mes implementado (pedido explícito)

Pedido explícito de la clienta ("si una reserva aislada cae en un
feriado... estaría bueno hacer el desglose"): `DesgloseLiquidaciones`
(`app/negocio/panel_control.py`) separa `feriados_trabajados` en dos
campos nuevos, `feriados_trabajados_mes_anterior`/`..._mes_en_curso`
— `feriados_trabajados` pasa a ser una `@property` (suma de los dos),
así que el `.total`/los tests que ya la usaban combinada no se
tocaron. `_desglose_liquidaciones_periodo` separa el loop de aisladas
en dos (uno por `aisladas_mes_anterior`, otro por `aisladas_mes_en_
curso`) para acumular cada uno en su campo correspondiente, sumando
también `liq.total_feriados_trabajados_mes_anterior`/`_mes_en_curso`
(la tabla `FeriadoTrabajado` real, que ningún formulario usa hoy, ver
ronda anterior) a su campo que corresponde. El cuadrito de Panel de
control reemplaza la línea única "Feriados trabajados: ..." por dos:
"Feriados trabajados mes anterior: ..."/"...mes en curso: ...".

Tests nuevos en `tests/test_panel_control.py`: el test existente que
ya cubría una aislada en feriado del mes en curso suma dos asserts
confirmando que cae del lado correcto; `test_desglose_liquidaciones_
separa_feriados_trabajados_por_mes` (nuevo, mismo escenario pero con
el feriado en el mes ANTERIOR, confirma que cae del otro lado).
`tests/test_gui_panel_control.py`: la lista de etiquetas esperadas en
`test_tarjeta_estadisticas_principales_muestra_las_lineas_de_las_tres_
secciones` actualizada a las dos líneas nuevas.

### "Otros ajustes" ($30936.70): el $0.44 de diferencia es "frozen vs. en vivo", ya documentado

Recalculado contra la base real: `reversion_descuento` ($19.165,40) +
`ajuste_saldo_atrasado` ($11.773,98) + `ajuste_redondeo` (**-$2,68**,
no -$3,12 como en su planilla) = $30.936,70 — exacto contra el
cuadrito. La clienta había armado su cuenta manual con el "Redondeo"
que figura en los PDF ya emitidos (-$3,12, un valor FROZEN de cuando
se generó cada archivo), mientras que el cuadrito de Panel de control
recalcula TODO en vivo con los valores de HOY (pedido de una ronda
anterior, "quiero que lo que aparezca ahí sea en base a los montos a
generar, no importa si se emitieron o no las liquidaciones") — ya
documentado que puede no coincidir centavo a centavo con un PDF ya
emitido si algo cambió después de emitirlo (docstring de
`_desglose_liquidaciones_periodo`). Los $0.44 son exactamente esa
pequeña deriva de redondeo entre el PDF viejo y el recálculo de hoy —
no hay ningún concepto faltante ni ningún bug.

### "Horas aisladas por fuera de la liquidación" + "Otros conceptos por fuera de la liquidación" ($305.896): confirmado, con el desglose de los $20.000

`fuera_de_liquidacion_periodo` (`app/negocio/balance.py`), categoría
A: `aisladas_normales` ($285.896) + `otros_conceptos` ($20.000) =
exactamente $305.896 — coincide con el "Total" que la propia planilla
de la clienta ya había calculado (fila 20, columna E) cruzando el
saldo actual menos el saldo anterior de todos los profesionales A, tal
como ella intuyó.

Los $20.000 de "Otros conceptos" (depósitos/reintegros de llaves +
cargos especiales sin llave, `IdLlave IS NULL`, para categoría A) se
desglosan, contra la base real, en dos profesionales:
- **A4 Parodi**: $6.000 — una Asignación de llave con depósito
  cobrado.
- **A30 Morgana**: $14.000 — dos Asignaciones nuevas con depósito
  cobrado ($8.000 + $6.000), más dos Devoluciones de llaves previas
  que NO restan nada porque quedaron marcadas `DepositoReintegrado=0`
  (no correspondía reintegrar esos depósitos puntuales, aunque el
  campo `MontoReintegrado` tenga un valor guardado — el código solo
  resta si el flag de reintegro está prendido).

pyflakes limpio en `app/negocio/panel_control.py`, `app/gui/pantallas/
panel_control.py` y los dos archivos de test. Suite de `test_panel_
control.py`/`test_gui_panel_control.py`: 109 passed. Suite conjunta
más amplia (`test_balance.py`/`test_liquidaciones.py`/`test_reinicio_
prueba.py`): 209 passed, sin fallos nuevos.

## General: sonido propio para TODOS los carteles de éxito/"proceso completado" del sistema

Pedido explícito de la clienta, con un audio propio adjunto:

> "Me podras cambiar el sonido del alerta de proceso completado por el
> de este audio que adjunto..?"

Confirmado con la clienta (`AskUserQuestion`) que el pedido es de
alcance GENERAL — el sonido nuevo tiene que sonar en CUALQUIER cartel
de éxito del sistema (Avance de mes, Aumentos, regenerar liquidaciones,
Registrar pagos, Placas, etc.), no en uno puntual.

`QMessageBox.information(...)` ya es, por convención establecida en
todo el código (121 llamados en 26 pantallas), el único mecanismo que
usa cada formulario para su propio cartel de éxito/"proceso
completado" — nunca hubo un helper compartido al que colgarle un
sonido sin tocar cada uno de esos ~120 call sites uno por uno. En vez
de un barrido pantalla por pantalla, `instalar_sonido_proceso_
completado()` (nueva, `app/gui/widgets/sonidos.py`) parchea el propio
método estático `QMessageBox.information` UNA sola vez al arrancar la
app (`gui_main.main`, mismo punto y mismo criterio que ya usa
`instalar_traduccion_es` para la traducción de los botones) — a partir
de ahí, cualquier llamado a `QMessageBox.information(...)`, desde
cualquier pantalla, reproduce primero el audio (`QSoundEffect`, vía
`PySide6.QtMultimedia`) y recién después muestra el cartel de siempre,
con los mismos argumentos y el mismo valor de retorno. Cualquier
pantalla nueva que use `QMessageBox.information` para su propio cartel
de éxito queda cubierta de entrada, sin tener que acordarse de
instalar nada pantalla por pantalla.

El audio provisto (MP3, ~3 segundos) se convirtió a WAV sin pérdida
(`ffmpeg`, 44.1kHz/16-bit estéreo) y se guardó como
`app/gui/recursos/sonido_proceso_completado.wav` — mismo criterio que
`RUTA_ICONO`/`RUTA_ICONO_ICO` (reemplazar el archivo, mismo nombre,
mismo lugar, alcanza para cambiar el sonido sin tocar código). WAV en
vez de mantener el MP3 original: `QSoundEffect` solo garantiza
reproducir PCM sin comprimir en cualquier plataforma, sin depender de
que esté instalado un decodificador de MP3 en la máquina de la
clienta.

Tests nuevos en `tests/test_gui_widget_sonidos.py`: `test_la_ruta_del_
audio_existe`, `test_instalar_reproduce_el_audio_antes_de_mostrar_el_
cartel` (confirma que `QSoundEffect.play` se llama antes de que se
muestre el cartel), `test_instalar_no_cambia_los_argumentos_ni_el_
resultado_del_cartel_original` (confirma que el parche no altera ni
los argumentos recibidos por el `QMessageBox.information` real ni lo
que devuelve). El fixture global `_sin_dialogos_modales_por_defecto`
(`tests/conftest.py`) sigue funcionando igual para el resto de la
suite — el parche nuevo solo se instala en producción
(`gui_main.main`), nunca en los tests (que nunca llaman a esa función
salvo los tres nuevos de este archivo, que restauran el método real al
terminar vía el propio mecanismo de `monkeypatch`).

pyflakes limpio en `app/gui/widgets/sonidos.py`, `app/gui/recursos/
__init__.py`, `gui_main.py` y el archivo de test. Suite de `tests/
test_gui_widget_sonidos.py`: 3 passed. Suite conjunta de `test_gui_
main.py`/`test_gui_widget_procesando.py`: 15 passed, sin fallos
nuevos.

