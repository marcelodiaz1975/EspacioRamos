# Historial archivado — Liquidaciones

Rondas de trabajo ya cerradas, movidas aquí desde CLAUDE.md para aligerar lo que se carga en cada sesión nueva (ver CLAUDE.md, sección "Historial archivado"). Contenido tal cual se escribió en su momento — el texto no se reescribió, solo se reubicó.

## Liquidación mensual (foco completo, línea de solapa)

Al revisar esta pantalla contra la regla general de foco (ver más
arriba) aparecieron dos huecos:
- "Emisión de archivos": la cadena de `instalar_enter_avanza_foco` se
  armaba con `[Período, Profesional, Estado, Calcular]` nada más —
  faltaban los tres botones "Emitir...", así que un Tab desde
  "Calcular" volvía directo a Período en vez de seguir bajando. Se
  sumaron los tres al final de la lista, en el mismo orden visual
  (Pendientes → Seleccionadas → Todas).
- "Estado de cuenta" no tenía ningún `showEvent`/foco inicial armado.
  Se agregó uno que enfoca "Profesional" al mostrarse la solapa — es el
  único control interactivo de ese panel (el campo de saldo es de solo
  lectura), así que no hace falta una cadena Enter/Tab completa, alcanza
  con el foco inicial.

De paso se sumó `self.pestanas.tabBar().setDrawBase(False)` en
`ProcesoLiquidacion` (la línea tenue debajo de la barra de solapas que
ya se había corregido en los catálogos genéricos — ver más arriba —
pero seguía pendiente acá).

"Calcular" pasa a `botonPrimario` (pedido explícito de la clienta,
distinto del candidato que se había barajado antes —
"Emitir liquidaciones pendientes"—); los tres `Emitir...` se mantienen
en `botonSecundario`. Se sacó también la línea divisoria que separaba
"Calcular" de los tres `Emitir...`: quedan los cuatro botones seguidos,
sin ningún corte visual entre ellos.

El selector de Profesional de las dos solapas ya era buscable por
código o nombre (`habilitar_busqueda_profesional`) antes de esta
revisión — ya estaba cubierto por la regla general de "Selectores y
fecha" más arriba, no hizo falta ningún cambio.

El panel de filtros de "Estado de cuenta" pasó de
`setMaximumWidth(_ANCHO_PANEL_FILTROS_ESTADO_CUENTA)` a
`setFixedWidth(...)`: con solo un máximo, el panel se achicaba al ancho
natural de sus widgets (Profesional + el campo de saldo, ninguno con
ancho propio) y quedaba angosto pese al límite de 340px — con
`setFixedWidth` ahora sí ocupa ese ancho completo.

## Liquidaciones: cuarta solapa "Liquidaciones simuladas"

Pedido de la clienta, ya con las cuatro solapas de "Liquidaciones"
armadas y la revisión "uno por uno" de Reservas cerrada: "quisiera al
margen agregar una cuarta solapa... el sentido es crear un archivo
simulando una liquidación para que un profesional vea cómo se manda el
archivo y cuánto le saldría un período determinado a modo de ejemplo".
El caso de uso es mostrarle a un profesional que todavía NO tiene
ninguna reserva real cargada cuánto le saldría reservar ciertos
bloques, antes de darlos de alta de verdad.

Tres decisiones explícitas de la clienta acotaron el alcance desde el
pedido original, sin necesidad de `AskUserQuestion` (ya venían resueltas
en su mensaje):

- **Ignora la ocupación real por completo**: "el sistema ignora si el
  consultorio está ocupado o reservado por otro profesional, no importa
  eso" — nunca lee `ReservaRegular` ni ninguna tabla de ocupación, es
  simulación pura sobre los bloques que el operador tipea a mano.
- **Sí contempla feriados y fechas especiales**: "si cae algo de eso lo
  descuenta" — mismos porcentajes que la liquidación real
  (`Configuracion.PorcentajeDescuentoFeriado`/`PorcentajeDescuentoNoLaborable`).
- **Nada de conceptos especiales**: "no se cargan conceptos especiales
  como llaves y cosas así, es solo para apreciar cuánto daría una
  reserva" — sin saldo anterior, vacaciones, licencias, ausencias,
  cargos especiales, feriados trabajados ni reubicaciones. Deliberamente
  mucho más simple que `app.negocio.liquidaciones` (907 líneas de
  cascada secuencial) — se armó una lógica nueva e independiente en vez
  de reusar/parametrizar esa, para no acoplar algo tan simple a los
  internos de un cálculo mucho más complejo.

### Cálculo (`app/negocio/liquidacion_simulada.py`)

`BloqueSimulado` (día/horario/consultorio, sin persistir en ninguna
tabla — vive solo en memoria mientras se arma la simulación) +
`calcular_liquidacion_simulada(conn, *, id_profesional, periodo,
bloques)`, que devuelve `LiquidacionSimulada` (bruto, horas semanales,
% de descuento por volumen, lista de `ItemFeriadoSimulado`, con
`neto`/`total_descuento_feriados` como propiedades calculadas). El
bruto se calcula recorriendo el período día por día y sumando, para
cada día, los bloques cuyo `dia_semana` coincide — no hay "vigencia"
que vaya cambiando dentro del período como en una reserva real, los
bloques simulados valen para el período entero. El descuento por
volumen (`obtener_porcentaje_descuento`) se calcula una sola vez sobre
el total de horas semanales de todos los bloques juntos. Los feriados
del período (`feriados_relevantes_periodo`, ya excluye domingos) se
descuentan solo si algún bloque cae ese día de la semana, con los
mismos porcentajes por tipo que la liquidación real — reimplementados
en una función privada propia (`_porcentajes_tipo_fecha`) en vez de
importar la versión privada de `liquidaciones.py`, por el mismo motivo
de desacople de arriba.

### PDF (`app/pdf/liquidacion_simulada_pdf.py`)

Mucho más corto que el PDF de liquidación real: encabezado del espacio,
un párrafo en itálica aclarando "Documento de ejemplo... No representa
una liquidación real ni una reserva confirmada", la tabla "Bloques
simulados" (Día/Horario/Consultorio) y la tabla "Liquidación simulada"
(Bruto, Descuento por volumen, un renglón por cada feriado descontado,
Total simulado en negrita con línea arriba) — mismo estilo visual
(colores, tipografía) que el resto de los PDF del sistema.

Nombre de archivo pedido explícitamente por la clienta: `"{AAAA-MM} -
Liquidación simulada {Tratamiento} {Nombre} {Apellido}.pdf"` (el
"{yyyy-aa}" de su mensaje se interpretó como el mismo formato de
período `AAAA-MM` que usa todo el resto del sistema, confirmado
comparando contra el prefijo que ya arma `liquidacion_pdf.
nombre_archivo_liquidacion` para las liquidaciones reales) — sin el
sufijo de código que sí lleva el nombre de archivo real, no hace falta
desambiguar contra otro archivo del mismo profesional porque viven en
carpetas separadas.

### Carpeta y retención (`app/negocio/archivos_generados.py`)

Pedido explícito: "que se vayan conservando las liquidaciones de los
últimos 3 meses y que luego se vayan eliminando a través de un proceso
con el avance de mes". A diferencia de las liquidaciones reales (una
carpeta `Profesionales/{código}` por profesional, retención de 1 año),
acá es una única carpeta compartida `Liquidaciones simuladas` bajo la
carpeta base (`carpeta_liquidaciones_simuladas`) — son ejemplos
descartables, no hace falta separarlos por profesional ni conservarlos
tanto tiempo. `limpiar_liquidaciones_simuladas_antiguas` compara el
mismo prefijo `AAAA-MM` del nombre de archivo (mismo mecanismo que
`limpiar_liquidaciones_antiguas`, pero con retención en MESES en vez de
años) y se llama desde `avance_mes.avanzar_mes` junto con la limpieza de
liquidaciones reales.

### GUI: cuarta solapa de "Liquidaciones" (`app/gui/pantallas/liquidacion.py`)

`_PanelLiquidacionesSimuladas`, mismo criterio de "controles y botones a
la izquierda" que el resto del sistema (pedido explícito de la clienta
para esta pantalla nueva, "fijate cómo se te ocurre armarlo, siempre con
los controles y los botones a la izquierda con los estilos que venimos
manejando"):

- **Columna izquierda** (ancho máximo `_ANCHO_PANEL_FILTROS`, mismo
  valor que "Emisión de archivos"): Profesional (combo buscable, solo
  categoría R, mismo criterio que las otras tres solapas), Período a
  simular (`QLineEdit` con el mismo formato libre `AAAA-MM` que "Emisión
  de archivos" — por defecto `sumar_meses(periodo_actual(conn), 1)`, "el
  mes siguiente al actual", pedido explícito de la clienta), línea
  divisoria, la cascada Localidad→Edificio→Unidad→Consultorio (importada
  cruzada de `reservas.py` — `_opciones_localidad`/`_opciones_edificio`/
  `_recargar_unidades`/`_recargar_consultorios`, mismo criterio de
  import cruzado de símbolos privados que ya usa esta pantalla para
  `_opciones_profesional`/`_texto_profesional`/`_numero_codigo`), Día
  (combo con `_DIAS_RESERVA`, Lunes a Sábado) y horario Desde/Hasta
  (`_SpinHorario`, también importado cruzado), "Agregar bloque"/"Quitar
  bloque" (`botonSecundario`, deshabilitado sin selección en la tabla de
  bloques), línea divisoria, "Generar liquidación simulada"
  (`botonPrimario` — la única acción que efectivamente escribe algo, un
  PDF). Los tres botones comparten un mismo ancho fijo
  (`_ANCHO_BOTON_SIMULADA`).
- **Columna derecha**: "Bloques cargados" (tabla Día/Horario/Consultorio,
  se arma en memoria con una lista de `BloqueSimulado`, sin persistir
  nada — "Consultorio" reusa `_lugar_bloque`, importado cruzado del
  propio módulo del PDF, para no duplicar esa consulta) y, debajo,
  "Resultado de la última simulación generada" (tabla Concepto/Monto,
  mismas filas que arma el PDF — Bruto, Descuento por volumen, un
  renglón por feriado descontado, Total simulado — con `item_monto`, el
  mismo helper compartido de "Estado de cuenta" que colorea en rojo los
  montos negativos).

"Agregar bloque" valida que haya un consultorio elegido y que el
horario "hasta" sea posterior al "desde" antes de sumar el bloque (con
un `QMessageBox.warning` si no); "Generar" valida profesional, período y
que haya al menos un bloque cargado, y atrapa el `ValueError` de
`calcular_liquidacion_simulada`/`generar_pdf_liquidacion_simulada`
mostrándolo en un cartel en vez de romper. No hay ningún guardado en la
base — cerrar y volver a entrar a la solapa pierde los bloques cargados,
comportamiento aceptado porque es una herramienta de "armar y generar en
el momento", no un registro que haya que conservar entre sesiones.

### Segunda vuelta: desglose por bloque y "Total general"

Pedido de la clienta al ver la primera captura de esta solapa nueva,
con tres cambios sobre las dos tablas de la derecha:

- **"Bloques cargados" con más columnas**: pasa de 3 columnas (Día/
  Horario/Consultorio, este último un texto armado con
  `_lugar_bloque` del módulo del PDF) a 8: N° Bloque, Día, Horario
  desde, Horario hasta (separado en dos columnas, cada una con
  `_fmt_hora` de `reservas.py`, mismo formato "9:00" que ya usan los
  `_SpinHorario` de esta misma pantalla) y Localidad/Edificio/Unidad/
  Consultorio por separado — `_ubicacion_bloque` (nueva, en
  `liquidacion.py`) hace el mismo JOIN Consultorio→Unidad→Edificio→
  Localidad que ya usa `_opciones_localidad` de `reservas.py`, con el
  mismo "(Sin localidad)" cuando el edificio no tiene una cargada. Deja
  de importarse `_lugar_bloque` acá (queda como uso interno del PDF
  nomás, no se borra de ese módulo).
- **La tabla de resultado se renombra "Subtotal por bloque"**: en vez de
  una fila por concepto (Bruto/Descuento por volumen/cada feriado/
  Total), ahora es una fila POR BLOQUE cargado — columnas N° Bloque,
  Cantidad horas semanales, Cantidad horas mensuales, Importe Bruto, %
  Descuento, Descuento, Importe Neto — más una fila de Total al final,
  resaltada con el mismo naranja suave que ya usa toda la aplicación
  para la fila seleccionada de cualquier tabla (`resalte_seleccion` de
  `paleta()` en `estilos.py`, `"#F2C4A0"` — reusado tal cual, no un
  naranja nuevo, como `_COLOR_FILA_TOTAL` en `liquidacion.py`).
- **Tabla nueva "Total general"**: debajo de "Subtotal por bloque", una
  tabla con las mismas 7 columnas y una única fila ("Total general" en
  vez de un número de bloque) — mismos valores que la fila de Total ya
  resaltada arriba, pedida como tabla aparte en vez de (o además de)
  esa fila. `QTableWidgetItem.clone()` duplica cada celda de la fila de
  total ya armada (un `QTableWidgetItem` no puede pertenecer a dos
  tablas a la vez) antes de renombrar la primera celda.

Esto obligó a que `app.negocio.liquidacion_simulada.
calcular_liquidacion_simulada` calculara el desglose por bloque, no
solo el agregado: `SubtotalBloque` (una instancia por bloque, en el
mismo orden y numerados 1-based) con horas semanales/mensuales, bruto,
% de descuento (el mismo para todos los bloques — se calcula una sola
vez sobre el total de horas de TODOS los bloques juntos, como ya hacía
`descuento_horas_pct`) y `descuento`/`neto` YA propios de ese bloque.
Punto importante, no pedido explícitamente pero necesario para que los
números cierren: `descuento` de un bloque no es solo su parte del
descuento por volumen — también incluye cualquier feriado que caiga en
el día de la semana de ESE bloque en particular (a diferencia de
`descuentos_feriados`, la lista existente pensada para el PDF, que
agrupa por fecha sin importar a qué bloque corresponde). Sin este
reparto, sumar el `neto` de todos los `SubtotalBloque` no hubiera dado
exactamente el `neto` total de la liquidación cuando hay un feriado de
por medio.

El cálculo del bruto total se aprovechó para simplificarse de paso: en
vez de recorrer el período día por día sumando lo que le toca a cada
bloque ese día (el `while` original), ahora se calcula directamente
bloque por bloque — cuántas veces cae su día de la semana en el período
(`_cantidad_dias_semana_en_periodo`, nueva, mismo criterio que el
helper de test que ya existía en `test_liquidacion_simulada.py` con
otro nombre) × sus horas × el valor hora de su consultorio — y se suma.
Los dos caminos dan matemáticamente el mismo total (cada día solo le
suma a los bloques cuyo día de semana coincide, sin importar el orden
de la suma), confirmado porque los 9 tests que ya existían para
`calcular_liquidacion_simulada` siguieron pasando sin tocarlos.

### Tercera vuelta: se saca "Total general", más alto y ancho en las tablas

Pedido de la clienta sobre la captura de la segunda vuelta:

- **Se saca la tabla "Total general"**: "me había arrepentido" de
  pedirla — la fila de Total ya resaltada en naranja al final de
  "Subtotal por bloque" alcanza. Se borra `self.tabla_total_general`
  entera (widget, `QLabel` "Total general:" y el bloque que la llenaba
  clonando la fila de Total en `_mostrar_resultado`).
- **"Subtotal por bloque" pasa a llamarse "Totales por bloques y
  general"**: mismo widget (`self.tabla_subtotales`), solo cambia el
  texto del `QLabel` de arriba — sigue teniendo una fila por bloque más
  la fila de Total al final, eso no cambió.
- **Las dos tablas que quedan suben de alto**: `setMinimumHeight(
  _alto_para_filas(tabla, _FILAS_VISIBLES_SIMULADAS))` (8 filas,
  constante nueva) en vez de dejarlas al alto mínimo que les daba el
  layout — `_alto_para_filas`, importado cruzado de `llaves.py` (mismo
  criterio de import cruzado de un símbolo privado que ya usa esta
  pantalla para los helpers de `reservas.py`), calcula el alto justo
  para N filas sin scroll; acá se usa como PISO (`setMinimumHeight`, no
  `setFixedHeight`) para que sigan siendo scrolleables si hay más
  bloques de los que entran, pedido explícito de la clienta ("igualmente
  que sean escroleables"). Las dos tablas suman además `stretch=1` en
  `layout_derecha` para repartirse el alto sobrante de la columna
  derecha en partes iguales.
- **"Bloques cargados": más ancho donde hace falta**. Tres ajustes:
  - "Día" suma 30px de padding sobre lo que deja
    `resizeColumnsToContents()` (mismo valor y criterio que
    `_PADDING_COLUMNA` de `novedades.py`/`llaves.py`, aplicado acá a una
    sola columna en vez de a todas).
  - "Horario desde"/"Horario hasta" pasan de texto a la izquierda
    ("9:00") a `item_numero` (alineado a la derecha, mismo helper que
    importes/porcentajes) con sufijo "hs" al final ("9:00hs") — pedido
    explícito de la clienta sobre el formato.
  - Localidad/Edificio/Unidad/Consultorio (las últimas cuatro columnas)
    pasan a `QHeaderView.ResizeMode.Stretch` — "para aprovechar el
    ancho de la pantalla visible" en vez de quedarse angostas al ancho
    justo de su contenido, mismo criterio que ya usan Placas/Importar
    planilla para columnas parejas. `resizeColumnsToContents()` sigue
    llamándose en cada refresco de la tabla para las primeras cuatro
    columnas (N° Bloque/Día/Horario desde/Horario hasta); no afecta a
    las cuatro en modo Stretch.

### Cuarta vuelta: títulos de horas más cortos, importes también en Stretch

Dos ajustes más de la clienta sobre "Totales por bloques y general":

- **Títulos más cortos**: "Cantidad horas semanales"/"Cantidad horas
  mensuales" pasan a "Horas semanales"/"Horas mensuales" — cambio de
  texto nomás, mismo criterio que la vuelta que acortó "Horas aisladas
  mensuales" a "Cant. horas aisladas mensuales" en Reservas (ver esa
  sección más arriba): cuando un título de columna queda largo, se
  acorta sin tocar el dato que muestra.
- **Importe Bruto/Descuento/Importe Neto en Stretch**: mismo mecanismo
  y mismo pedido ("aprovechar el ancho visible de la pantalla") que las
  columnas de ubicación de "Bloques cargados" en la vuelta anterior —
  `header_subtotales.setSectionResizeMode(columna, QHeaderView.
  ResizeMode.Stretch)` en las columnas 3/5/6 (los tres importes; "%
  Descuento", columna 4, se queda en su ancho justo — no es un importe).
  `resizeColumnsToContents()` en `_mostrar_resultado` sigue ajustando
  las columnas 0/1/2 (N° Bloque/Horas semanales/Horas mensuales) sin
  afectar a las tres en Stretch.

## DC-06 §3: alerta de deuda regular anterior, snapshot retroactivo y
## bloqueo de reservas regulares en períodos cerrados

Repaso de un punto de la auditoría DC-01/DC-10 que había quedado
señalado como "sigue sin implementar": el documento original DC-06 §3 no
está en el repositorio, solo un resumen de una línea en el audit ("alerta
permanente, pregunta '¿esta reserva es de mes anterior o nuevo?', ajuste
retroactivo"). Antes de tocar código se le preguntó a la clienta si tenía
el texto original para pasar o prefería que se propusiera un diseño a
partir de ese resumen — eligió lo segundo.

Investigando el código antes de proponer nada salió a la luz que buena
parte de "DC-06 §3" YA estaba implementada, bajo otros nombres, de
rondas anteriores de este mismo documento — la auditoría la había
pasado por alto porque buscó solo dentro de `app/negocio/`:
`app/gui/dialogos.py` (`confirmar_si_fecha_es_mes_anterior`/
`confirmar_si_periodo_imputado_es_anterior`, con "DC-06 §3" ya en su
propio docstring) es exactamente la "pregunta" del resumen — un cartel
Sí/No para atajar errores de tipeo en la fecha, ya conectado en Reservas
aisladas (campo Fecha) y en Pagos (período imputado). El "ajuste
retroactivo" también estaba cubierto en gran parte:
`liquidaciones._calcular_horas_regulares_agregadas`/`_calcular_feriados_
pendientes` ya reclasifican solas, sin preguntar nada, una reserva
regular o un feriado que llega justo después de que su mes ya se había
emitido — las corren al período siguiente con el mismo descuento que les
hubiera correspondido a tiempo.

Con eso ya mapeado, se le propusieron tres piezas puntuales a la clienta
(`AskUserQuestion`) para cubrir lo que realmente faltaba:

- **Alerta permanente de deuda regular anterior**: hoy solo existe para
  aisladas (`_deuda_aisladas`). Aprobado con la recomendación.
- **Snapshot retroactivo**: que un `SnapshotMensual` ya cerrado se
  recalcule solo cuando llega una aislada tardía a ese mes. Aprobado,
  condicionado a que no fuera costoso — el cálculo resultó ser el mismo
  que ya corre una vez por mes en cada avance de mes (unas pocas
  consultas SQL por día del período), así que recalcularlo ante un
  evento raro (una aislada cargada en un período cerrado) no agrega
  ningún costo de otro orden de magnitud.
- **La "pregunta" sobre reservas**: la clienta aclaró el punto más
  importante de esta vuelta, más allá de la pregunta en sí — "si se
  quiere cargar una reserva aislada a un período anterior cerrado...
  modifica el saldo anterior y lo traslada al actual. Si pasa lo mismo
  con una reserva regular, ahí es más complejo, porque aparte de los
  saldos habría que tocar las liquidaciones... en el caso de querer
  modificar reservas regulares en períodos cerrados bloqueaba con un
  alerta, y cualquier ajuste se hacía a través del manejo de cargos
  especiales". Esto fija una asimetría real entre los dos tipos de
  reserva que no estaba cubierta: una aislada en un período cerrado se
  puede cargar sin pedir nada más (ya se resuelve sola, ver abajo); una
  regular en un período cerrado tiene que BLOQUEARSE sin excepción,
  dirigiendo a Cargos especiales para cualquier corrección.

### Alerta "Deuda mes anterior — profesionales regulares"

`app.negocio.panel_control._deuda_regulares` (todos los R con
`SaldoCuentaAnterior` fuera de tolerancia) ya existía, pero solo
alimentaba el cuadrito "Profesionales" — nunca había tenido su propia
tarjeta en "Alertas". Se sumó el campo `Alertas.deuda_regulares_mes_
anterior`, wireado a esa misma función (sin filtro de reserva activa,
mismo criterio que `_deuda_aisladas`, a diferencia de `_deuda_regulares_
alerta` — la alerta de "Deuda mes en curso" ya existente, que sí exige
reserva activa y mira `SaldoCuentaActual` en vez de `SaldoCuentaAnterior`
— dos alertas distintas, sin relación entre sí más que el nombre de
función parecido). `_TITULOS_ALERTA`/`_ETIQUETA_FILA`
(`app/gui/pantallas/panel_control.py`) suman la entrada nueva con el
mismo formato de etiqueta que ya usa "Deuda mes anterior — profesionales
de reserva aislada".

### Snapshot retroactivo ante una aislada tardía

`app.negocio.estadisticas._campos_snapshot(conn, anio, mes)` (nueva)
extrae los campos recalculables de un snapshot (ocupación, valores
vigentes, horas regulares promedio, montos netos regular/aislada) a un
helper compartido — `generar_snapshot` (alta, al avanzar de mes) y
`regenerar_snapshot_si_corresponde(conn, periodo)` (nueva) lo llaman
igual, sin duplicar el cálculo. Esta última busca si YA existe un
`SnapshotMensual` para `periodo` (si no, no hace nada — el mes no cerró,
no hay nada desalineado) y, si existe, lo actualiza IN PLACE con los
valores recalculados — conservando `FechaGeneracion` (sigue siendo
cuándo se cerró el mes, no cuándo se corrigió después) y
`PorcentajeAumentoAplicado` (dato de contexto del cierre original, no
recalculable desde el estado actual).

Se llama desde `app/gui/pantallas/reservas.py`, en los tres puntos donde
una `ReservaAislada` cambia de estado (`_crear`/`_cancelar_registro` de
`_PanelReservasAisladas` — "Modificar reserva" reusa `_cancelar_
registro` + el alta de siempre, así que queda cubierta de rebote), con
el período de la `Fecha` de la reserva (no `periodo_actual`: es el
período al que esa fecha puntual pertenece, sea el actual o uno
cerrado). Una reserva regular NO dispara esto — queda bloqueada antes de
llegar a tocar nada (ver abajo), así que nunca hay un snapshot cerrado
que una regular pueda desalinear.

### Bloqueo de reservas regulares en períodos cerrados

"Período cerrado" se define con el mismo criterio EXACTO que ya usa el
guardarraíl de `liquidaciones.emitir_liquidacion` (DC-08 §6.2: "nunca se
puede generar una liquidación de un mes anterior ya cerrado") — ya
existe una `LiquidacionEmitida` de un período POSTERIOR, para el
profesional LIQUIDABLE (`liquidaciones.id_profesional_liquidable`: el R
mismo, o su cabeza de equipo si es categoría E). Sin eso, el período
sigue "abierto" aunque ya haya pasado en el calendario — no hay ninguna
liquidación posterior que una reclasificación pudiera desalinear, así
que no hace falta bloquear nada.

`app.negocio.reservas._periodo_regular_cerrado`/`_validar_vigencia_no_
cerrada` (nuevas) aplican este chequeo sobre `vigencia_inicio` Y
`vigencia_fin` en `crear_reserva_regular` — a diferencia de los
conflictos de superposición (avisos que `forzar=True` puede confirmar),
este bloqueo NUNCA se puede forzar: no es una advertencia, es un
guardarraíl real, mismo criterio sin excepción que `emitir_liquidacion`.
El mensaje de error dirige explícitamente a usar un Cargo especial para
corregir algo de un período ya cerrado, en vez de tocar la reserva.

Como "Finalizar reserva a fin de mes"/"Modificar reserva" (las dos
solapas de Reservas) ponían `VigenciaFin` escribiendo directo al
repositorio (`ReservaRegular.actualizar`), sin pasar por ninguna función
de negocio, esa vía quedaba sin el chequeo — se sumó `finalizar_reserva_
regular(conn, id_reserva_regular, vigencia_fin)` (nueva, con el mismo
guardarraíl) y `_finalizar_registro` (`app/gui/pantallas/reservas.py`)
pasa a llamarla, devolviendo `False` (con un cartel de aviso en vez de
romper) si el bloqueo se dispara. Bajo el uso normal de esos dos botones
(que siempre finalizan a fin de mes actual o a hoy, nunca a una fecha
pasada) esto nunca debería dispararse — la validación vive en la capa de
negocio para que ningún botón futuro, ni un uso directo de la función
fuera de la GUI, pueda sortearla.

Tests nuevos: `tests/test_panel_control.py` (dos tests de la alerta
nueva, respeta tolerancia y no exige reserva activa). `tests/test_
reservas.py` (ocho tests: bloquea con `vigencia_inicio`/`vigencia_fin`
en un período cerrado, `forzar=True` no lo sortea, el mismo período que
la última liquidación NO bloquea — `Periodo >`, no `>=`—, un E consolida
el chequeo en su R, un B nunca bloquea — no tiene profesional liquidable
—, `finalizar_reserva_regular` bloquea/funciona según corresponda).
`tests/test_estadisticas.py` (cuatro tests de `regenerar_snapshot_si_
corresponde`: sin snapshot previo no hace nada, recalcula montos con una
aislada tardía actualizando la fila existente sin duplicarla, conserva
`FechaGeneracion`/`PorcentajeAumentoAplicado`, no toca el snapshot de
otro período). `tests/test_gui_reservas.py` (dos tests confirmando que
crear y cancelar una aislada disparan la regeneración del snapshot de su
propio período).

## Liquidación: "Saldo de la liquidación anterior" siempre se muestra (hallazgo #33, decisión consciente)

Hallazgo cosmético de la auditoría DC-01/DC-10 (#33, confirmado ❌ SIGUE
en el v2: "'Saldo de la liquidación anterior' se agrega siempre, sin
importar si es $0 — no se omite"). Se implementó la omisión en $0 (ver
`_items_cuenta`, `app/pdf/liquidacion_pdf.py`) y se le mostraron a la
clienta tres PDF de ejemplo (antes/después del caso en $0, más un
tercero con saldo real para confirmar que no cambiaba) — mismo criterio
de "mostrar antes de confirmar" que el resto de esta lista.

**Revertido a pedido explícito de la clienta**: "Sin cambios, que esa
línea se muestre siempre, es decir el saldo de la liquidación anterior,
ya sea a favor del profesional, como pendiente a favor del espacio, o
en cero, que se muestre siempre." El hallazgo de la auditoría queda
cerrado SIN cambio de código — mismo criterio que DC-07 §2.5/§3.3 más
arriba (decisión consciente documentada, no un bug): la línea de saldo
anterior sigue apareciendo siempre en el PDF, en sus tres redacciones de
siempre ("Saldo pendiente..."/"Saldo a favor..."/"Saldo de la
liquidación anterior" a secas para el caso en $0), sin ninguna
condición que la omita.

## Octava tanda de correcciones post-v1: Liquidaciones simuladas abierta a
## todas las categorías

Pedido explícito de la clienta sobre "Liquidaciones simuladas" (cuarta
solapa de "Liquidaciones"): el combo Profesional estaba acotado a
categoría R (`_opciones_profesional(self.conn, ("R",))`), pero el caso
de uso real de esta herramienta ("mostrarle a un profesional cuánto le
saldría reservar ciertos bloques antes de darlos de alta de verdad") no
tiene por qué limitarse a esa categoría — un B, A o E también puede
querer ver el ejemplo antes de confirmar nada. Combo pasa a `_opciones_
profesional(self.conn)` (todas las categorías, mismo criterio B/R/A/E/
X/C que el resto del sistema).

**Anonimización para categoría C** (todavía no activo): mismo criterio
ya usado en `oferta_pdf`/`fotos_pdf`/`oferta_busqueda_pdf` — "Unidad
{IdUnidad}" (el ID crudo, autoincremental) en vez del `Departamento`
real ("7mo L"). `_ubicacion_bloque` (`app/gui/pantallas/liquidacion.py`,
la tabla "Bloques cargados" de la GUI) y `_lugar_bloque`
(`app/pdf/liquidacion_simulada_pdf.py`, el PDF) suman un parámetro
`anonimizar: bool = False`, con el SELECT de las dos extendido para
traer `Unidad.IdUnidad`. `generar_pdf_liquidacion_simulada` calcula
`anonimizar = not categoria_es_activa(profesional)` (`app.negocio.
oferta_busqueda_texto`, el helper ya existente en todo el sistema para
esta misma distinción) una sola vez, justo después de validar que el
profesional existe. En la GUI, `_PanelLiquidacionesSimuladas` suma
`_anonimizar_actual()` (lee la categoría del profesional elegido en el
combo) y lo pasa a `_ubicacion_bloque` desde `_refrescar_tabla_bloques()`.

**Limpiar bloques al cambiar de profesional**: cargar bloques para un
profesional y después cambiar el combo a otro dejaba la lista vieja
colgada, mezclando bloques pensados para un profesional con la
simulación de otro. `combo_profesional.currentIndexChanged` se conecta
a `_al_cambiar_profesional` (nueva) — vacía `self._bloques`, refresca
"Bloques cargados" (ahora vacía) y limpia también "Totales por bloques
y general" (la simulación anterior ya no corresponde a lo que se ve
cargado). La conexión se instala al FINAL de `_armar_ui`, después de
construir `tabla_bloques`/`tabla_subtotales` — conectarla antes
dispara `currentIndexChanged` durante el propio `addItem` de poblado
inicial del combo, con esas tablas todavía sin existir.

Tests nuevos: `tests/test_gui_liquidacion.py`
(`test_liquidaciones_simuladas_lista_todas_las_categorias` — reemplaza
al viejo "solo categoría R";
`test_liquidaciones_simuladas_categoria_r_muestra_unidad_real`;
`test_liquidaciones_simuladas_categoria_c_anonimiza_la_unidad`;
`test_liquidaciones_simuladas_cambiar_profesional_limpia_bloques_y_
resultado`). `tests/test_pdf_liquidacion_simulada.py`
(`test_profesional_categoria_c_anonimiza_la_unidad` — mismo criterio,
contra el PDF generado).

## Liquidaciones (las cuatro solapas): batch completo (#11.x del documento)

Duodécima tanda de `v0.11.2026.10`, cerrando la undécima sección del
documento ("LIQUIDACIONES"). Mismo criterio de investigar primero: tres
de las cuatro solapas ya estaban prácticamente resueltas de tandas
anteriores (Selector de período, "Emitir seleccionadas" deshabilitado,
monto a generar = total, aviso de regeneración de Fechas especiales,
todas confirmadas leyendo el código actual), así que esta tanda se
concentró en los huecos reales que quedaban:

- **Emisión de archivos** (1.2/1.5/1.7/1.11): confirmado todo resuelto
  — combo de profesional con `habilitar_busqueda_profesional`,
  `excluir_tabla_del_tab` en la tabla, y `_emitir` ya pedía confirmación
  y mostraba un cartel de éxito con la cantidad emitida (de la tanda del
  Selector de período). Sin cambios de código.
- **Estado de cuenta**: 1.2/1.7 confirmados (combo con búsqueda,
  `excluir_tabla_del_tab`). 1.4 (reset de filtros al reingresar) NO se
  aplicó a propósito — `actualizar()` ya documenta una decisión
  consciente, anterior a este documento, de CONSERVAR el profesional
  elegido al salir y volver a entrar a esta solapa ("se busca de nuevo
  por su id después de repoblar el combo, en vez de resetear a
  'ninguno'") — aplicar 1.4 acá hubiera revertido esa decisión sin que
  nadie lo pidiera de nuevo.
- **Feriados y fechas especiales**: es el catálogo genérico
  `FechasEspeciales` anidado (`PantallaCRUD`) — 1.4/1.11 ya cubiertos de
  rebote por el cambio central en `crud_generico.py` de una tanda
  anterior, sin necesitar nada puntual acá.
- **Liquidaciones simuladas** — tres huecos reales:
  - **1.4**: esta solapa nunca tuvo `reiniciar()` — `showEvent` solo
    enfocaba Profesional. Se suma `reiniciar()` (Período al mes
    siguiente del actual — el default de siempre —, Localidad a
    "Todas", bloques cargados y resultado de la última simulación
    vaciados, foco en Profesional) y `showEvent` pasa a llamarla. El
    combo Profesional NO tiene una opción en blanco (siempre hace falta
    elegir uno para poder generar, a diferencia del resto de los
    combos de profesional del sistema) — `reiniciar()` no lo toca, se
    queda en el que ya estuviera elegido.
  - **"+ período + selector"**: "Período a simular" pasa de `QLineEdit`
    en texto libre a `SelectorPeriodo` (el widget de año+mes ya sumado
    para "Emisión de archivos" en una tanda anterior, que en su momento
    había quedado deliberadamente afuera de esta solapa) — mismo
    criterio que el resto del sistema, con el mismo default de siempre
    (mes siguiente al actual) fijado vía `set_periodo`. La validación
    de "Falta el período" se saca de `_generar`: `SelectorPeriodo`
    siempre tiene un valor válido, nunca puede quedar vacío.
  - **"PDF rojo" + "texto aclaratorio"**: el párrafo que avisa que es un
    documento de ejemplo (ya en itálica desde que se armó esta
    funcionalidad) pasa además a `COLOR_ROJO` — mismo criterio que
    "importes negativos en rojo" del resto del sistema, para que la
    aclaración de "esto no es una liquidación real" se destaque a
    simple vista.

Tests nuevos: `tests/test_gui_liquidacion.py`
(`test_liquidaciones_simuladas_reiniciar_vuelve_al_estado_inicial`,
ajuste de `test_liquidaciones_simuladas_periodo_por_defecto_es_el_mes_
siguiente_al_actual` al nuevo `.periodo()` en vez de `.text()`).
`tests/test_pdf_liquidacion_simulada.py`
(`test_disclaimer_de_documento_de_ejemplo_se_ve_en_rojo` — extrae los
spans de texto del PDF con PyMuPDF y compara el color del span que
contiene "Documento de ejemplo" contra el entero RGB de `COLOR_ROJO`).
Suite combinada (`test_gui_liquidacion.py` +
`test_pdf_liquidacion_simulada.py` + `test_catalogos.py` +
`test_pdf_liquidacion.py` + `test_gui_main.py`): 165 passed, sin
regresiones.

## Liquidaciones: redondeo del total a un peso entero (parámetro nuevo)

Pedido de la clienta, dado como ejemplo de "cambios de lógica, no de
tablas" al preguntar sobre el proceso de instalar una versión nueva
conservando la base: "agregar un parámetro en configuración para
indicar cómo redondear el importe total de la liquidación para que
luego de hacer toda la cuenta con centavos el último número quede
entero si yo lo llegara a setear así." Antes de implementar se
consultaron tres decisiones (`AskUserQuestion`):

- **Sobre qué monto**: confirmó "el importe en letras" — el `total`
  (saldo anterior + lo generado), no solo lo generado este mes.
- **Criterio**: al más cercano (redondeo estándar).
- **Impacto contable**: "ajuste contable real" — no es solo de
  presentación, tiene que modificar de verdad la cuenta.

Sobre el impacto contable, la clienta agregó una precisión clave que
termina de definir el diseño: "Si el parámetro nuevo está configurado
en 0 decimales, todos los valores de la cuenta deben mostrarse con
centavos y solo el resultado final, el del importe en letras, se debe
redondear. El importe del redondeo de ese valor se debe detallar como
último concepto justo antes del valor en letras, arriba del total
liquidado, con los centavos que hagan falta a favor o en contra para
que la suma luego de exacta. El detalle de decir únicamente
'Redondeo'."

### Parámetro nuevo, distinto del ya existente `CantidadDecimales`

Investigado antes de tocar nada: YA existe `Configuracion.
CantidadDecimales` (`app.negocio.formato.decimales_configurados`), pero
es un parámetro GLOBAL de puro DISPLAY — controla cuántos decimales se
VEN en Valores/Propuesta/Oferta/Disponibilidad/Oferta búsqueda (texto y
PDF), sin ningún efecto sobre ningún número real de la base. Reusarlo
para disparar un ajuste contable real en Liquidaciones hubiera sido un
riesgo real y silencioso: alguien que pusiera `CantidadDecimales=0`
solo para que otro PDF se vea más limpio empezaría, sin saberlo, a
generar ajustes de saldo en Liquidaciones. Se optó por un parámetro
NUEVO y totalmente independiente, `Configuracion.
DecimalesTotalLiquidacion` (INTEGER, default 2 — "sin redondear", mismo
comportamiento de siempre), para que activar uno nunca afecte al otro.

`decimales_total_liquidacion(conn)` (nueva, `app.negocio.formato`, al
lado de `decimales_configurados`): lee ese campo, default 2 si está en
NULL. GUI: mismo patrón que `CantidadDecimales` (`QSpinBox`, rango 0-4)
pero en la solapa "Valores y liquidación" de Configuración general (no
en "General", donde vive `CantidadDecimales`) — es un parámetro de
cálculo de liquidación, no de display general.

### `Liquidacion.ajuste_redondeo` (negocio)

`app.negocio.liquidaciones.Liquidacion` suma un campo nuevo,
`ajuste_redondeo: float = 0.0`, sumado dentro de la propiedad
`monto_generado` (mismo lugar que `ajuste_saldo_atrasado`) — así viaja
solo, sin ningún código nuevo, hasta `LiquidacionEmitida.MontoGenerado`
y el delta que `emitir_liquidacion` acredita a `SaldoCuentaActual`: es
un ítem más de la cuenta real, no un redondeo de pantalla.

`calcular_liquidacion` lo calcula al FINAL, después de armar el resto
de la liquidación (con `ajuste_redondeo` todavía en 0, así que
`liquidacion.total` da el valor exacto, con centavos): si
`decimales_total_liquidacion(conn) == 0`, `ajuste_redondeo = round(
total_exacto) - total_exacto` — los centavos exactos, a favor o en
contra, que hacen falta para que el total termine en un entero. En
cualquier otro valor del parámetro, `ajuste_redondeo` se queda en 0 y
nada cambia respecto de antes de este pedido.

### PDF (`app/pdf/liquidacion_pdf.py`)

`_items_cuenta` suma la línea "Redondeo" (con el valor de `ajuste_
redondeo`, positivo o negativo) justo antes del ítem final "Liquidación
a abonar..." — solo si `ajuste_redondeo` es distinto de 0 (no aparece
si el total ya caía justo en un peso entero, o si el parámetro está
apagado). `en_letras_pesos`/`_entero_y_centavos` ya manejaban bien un
monto exactamente entero (sin "con NN/100" de más) desde antes de este
pedido, así que no hizo falta tocar nada ahí — el PDF ya muestra el
total redondeado en letras, limpio.

`generar_pdf_liquidacion` fuerza `decimales = 2` cuando `decimales_
total_liquidacion(conn) == 0`, SIN importar lo que diga `CantidadDecimales`
— cumple al pie de la letra "todos los valores de la cuenta deben
mostrarse con centavos" cuando el redondeo está activo, sin que el otro
parámetro (pensado para otros documentos) pueda truncar de más los
ítems de esta liquidación puntual.

### Tests

`tests/test_formato.py` (`decimales_total_liquidacion` default 2,
independiente de `CantidadDecimales`). `tests/test_liquidaciones.py`
(sin el parámetro activo el total no se toca aunque el saldo anterior
tenga centavos; con el parámetro en 0 el total queda entero y `ajuste_
redondeo` es el valor exacto esperado; si el total ya caía en un
entero el ajuste da 0, no de más; el ajuste viaja de verdad hasta
`SaldoCuentaActual` vía `emitir_liquidacion`, no es solo de
presentación). `tests/test_pdf_liquidacion.py` (la línea "Redondeo"
aparece justo antes del total y no aparece sin ajuste; el PDF real
muestra la línea con los centavos exactos; los ítems siguen con
centavos aunque `CantidadDecimales` también esté en 0). `tests/
test_migraciones.py` (una base vieja gana la columna con el default 2,
sin afectar liquidaciones ya en uso). `tests/test_gui_configuracion.py`
(el campo es un `QSpinBox` en "Valores y liquidación", no en "General";
guardar lo persiste).

### Instalar una versión nueva conservando la base (pregunta de la clienta)

Sin relación con el cambio de arriba, pero preguntado en el mismo
mensaje: confirmado que copiar `data/espacio_ramos.db` (el único
archivo de la base, al lado del ejecutable — `app.db.connection.
_raiz_proyecto`) a la carpeta de la versión nueva alcanza, sin importar
si esa versión suma columnas/tablas — `init_database` corre `aplicar_
migraciones` en cada arranque, de forma idempotente, así que una base
vieja se pone al día sola la primera vez que la abre la versión nueva.
Las carpetas de archivos/backup (`CarpetaBaseArchivos`/`CarpetaBackup`)
solo hay que copiarlas si están configuradas DENTRO de la carpeta de
instalación vieja — si apuntan a una ruta fija del disco, la versión
nueva las sigue encontrando sola.

## Liquidaciones simuladas: sección "Fotos de los consultorios ofrecidos"

Primera prueba del flujo de trabajo nuevo (sesiones separadas por tema,
ver `CLAUDE.md` — "Historial archivado"): se le pidió a la IA cargar
solo `docs/historial/liquidaciones.md` como contexto antes de tocar
nada, en vez del proyecto entero.

Pedido de la clienta: debajo de la tabla "Liquidación simulada" (en el
PDF de esa cuarta solapa), una sección nueva "Fotos de los consultorios
ofrecidos" con una foto de cada consultorio involucrado en los bloques
cargados, junto a su nombre y su valor.

### Implementación (`app/pdf/liquidacion_simulada_pdf.py`)

Reusa tal cual el helper ya compartido por Propuesta/Disponibilidad
(`app.pdf.fotos_pdf.imagenes_de_consultorios`/`tabla_fotos`, con
`mostrar_valor=True`) en vez de armar un pie de foto propio — el pie
default de ese modo ("Consultorio {N} — Valor hora regular {$}") ya es
exactamente "nombre y valor", sin necesitar `pie_personalizado`.
`mostrar_apto_camilla=False` (como Disponibilidad): acá no es una
oferta real, no aporta nada.

`ids_consultorio = sorted({b.id_consultorio for b in liquidacion.
bloques})` (los consultorios de los bloques simulados, sin duplicar si
dos bloques comparten consultorio) alimenta `imagenes_de_consultorios`;
la estimación de `altura` (para que `construir_sin_saltos` no tenga que
reintentar con una página más alta) suma `(len(imagenes) // 2 + 1) * 7
* cm`, mismo criterio que ya usa `oferta_pdf.py` para su propia sección
de fotos. Sin ninguna `Imagen` cargada para esos consultorios, cae al
mismo aviso "Sin fotos cargadas." que el resto del sistema — no hace
falta ningún caso especial.

### Segunda vuelta: Tratamiento en el título, descuento en rojo

Dos pedidos de la clienta al revisar la primera captura:

- **"Con el nombre del profesional que salga el tratamiento también
  ('{Tratamiento} {Nombre} {Apellido}'), en la liquidación que yo
  simulé no salió el tratamiento de un profesional categoría X por
  ejemplo, pero sí lo vi en la captura que me mandaste."** Investigado
  antes de tocar nada: `_nombre_completo` (el título del PDF y el
  nombre de archivo) ya arma el nombre igual para cualquier categoría
  (`profesional["Tratamiento"] or ""`, sin ninguna rama que lo
  condicione a la categoría ni a `categoria_es_activa`/`anonimizar` —
  confirmado también contra `liquidacion_pdf.py`/`oferta_busqueda_
  texto.py`, que arman el nombre con el mismo criterio exacto en todo
  el sistema) y `Profesional.obtener(...)` hace `SELECT *`, así que el
  campo llega completo sin importar la categoría. Confirmado armando un
  profesional categoría X con `Tratamiento="Fgo."` de prueba: aparece
  correcto en el título y en el nombre de archivo. La conclusión, que
  se le devolvió a la clienta: el código ya es category-agnostic — si
  en su prueba no apareció, el profesional puntual que usó no tiene el
  campo Tratamiento cargado en el catálogo de Profesionales, no es un
  bug de esta pantalla. Se sumó un test de regresión igual, para que
  quede blindado ante un cambio futuro que sí rompiera esto.
- **"El importe que resta, en este caso los descuentos por volumen de
  horas, que se vea en fuente roja como todos los importes negativos
  del sistema."** Hueco real, confirmado contra el código: la tabla
  "Liquidación simulada" nunca había tenido ninguna regla de color por
  signo (a diferencia de `_tabla_plana` en `liquidacion_pdf.py`, que sí
  pinta de `COLOR_ROJO` cualquier importe negativo fila por fila). Se
  corrige con el mismo criterio: `filas_montos` pasa a construirse a
  partir de una lista intermedia `items_montos` (concepto, importe
  numérico sin formatear todavía), y después de armar la tabla se
  recorre esa lista sumando `("TEXTCOLOR", (1, i), (1, i), COLOR_ROJO)`
  por cada fila con importe negativo — cubre tanto el descuento por
  volumen de horas como cualquier descuento por feriado, y el total
  simulado si alguna vez diera negativo (no cambia nada del resto del
  estilo de esa fila, que sigue en negrita).

Tests nuevos en `tests/test_pdf_liquidacion_simulada.py`:
`test_sin_fotos_cargadas_muestra_el_aviso`, `test_con_foto_cargada_
muestra_el_pie_con_nombre_y_valor`, `test_tratamiento_se_muestra_sin_
importar_la_categoria` (categoría X con Tratamiento cargado, confirma
que aparece en el título y en el nombre de archivo), `test_descuento_
por_volumen_de_horas_se_ve_en_rojo` (con un bloque de 6hs semanales —
el esquema de descuentos por defecto da 0% hasta 2hs, hacía falta más
para tener un importe negativo real que pintar).

## Reemitir el período en curso se bloqueaba por una preview futura

Bug real reportado por la clienta: parada en noviembre (período
operativo actual), cargó reservas aisladas a una profesional R con
"Período a imputar" = actual para noviembre, y otras agendadas para
diciembre (mes siguiente, dentro del tope de 1 mes de anticipo). Al
apretar "Emitir todas las liquidaciones" (período noviembre), esa
profesional quedó afuera con el error "no se puede reemitir la
liquidación de un período anterior a la última que se hizo — resolvé
la diferencia con ajustes".

La clienta identificó la causa ella misma: cargar/editar una reserva
aislada de un mes FUTURO con "Período a imputar" = actual dispara
`regenerar_si_corresponde` (`app/negocio/liquidaciones.py`) para ESE mes
futuro (`_resolver_periodo_imputar`, `reservas.py`, con `periodo_reserva
= fecha[:7]` de la reserva) — crea una `LiquidacionEmitida` de diciembre
que es pura previsualización (mantiene el PDF/el estado del Centro de
mensajería al día si llegara a consultarse), sin que ningún avance de
mes la haya "cerrado" todavía. El guard de `emitir_liquidacion` ("no se
puede reemitir un período si ya hay liquidaciones de períodos
posteriores", DC-08 §6.2) comparaba contra CUALQUIER fila con `Periodo
> periodo`, sin distinguir una preview de un período realmente cerrado
— exactamente el caso que la clienta señaló: "sería un problema rehacer
octubre parado en noviembre, pero rehacer noviembre estando parado en
noviembre no tendría que tener ningún problema".

Reproducido con un script antes de tocar nada: se repite el escenario
exacto (operativo en noviembre, liquidación de noviembre emitida,
`regenerar_si_corresponde` para diciembre simulando la reserva aislada
futura, reintento de reemisión de noviembre) y el error aparece tal
cual lo describió la clienta.

Arreglado acotando la consulta del guard a `Periodo <= periodo_
operativo_actual(conn)` (`app/negocio/dias.py`, ya existía, sin usar
en este módulo): un período posterior solo bloquea si el período
operativo YA lo alcanzó — ahí sí pudo haber usado como base de cálculo
el período que se querría reabrir (el riesgo real que describe el
docstring de la función, "feriados/horas pendientes" duplicados). Una
preview de un mes que todavía no llegó no corre ese riesgo. Confirmado
con el mismo script que el caso que SÍ debe seguir bloqueado (un
período posterior realmente alcanzado) sigue bloqueando igual que
antes.

Test nuevo en `tests/test_liquidaciones.py`
(`test_emitir_liquidacion_no_rechaza_reemitir_si_el_periodo_posterior_
es_solo_una_preview_futura`) junto al test ya existente del caso que sí
bloquea (`test_emitir_liquidacion_rechaza_reemitir_periodo_anterior_a_
uno_ya_emitido`, al que se le sumó fijar `PeriodoOperativoActual`
explícitamente — antes dependía sin querer de que la fecha real del
sistema al correr el test ya hubiera pasado el período "posterior" del
escenario, algo que este mismo fix podía romper).

## Feriados y días no laborables en orden cronológico (PDF)

Pedido explícito de la clienta: en el PDF de liquidación mensual, los
descuentos por feriado y por día no laborable aparecían "mezclados" —
ejemplo dado: el feriado del 9 tiene que ir arriba del 23, no al revés.

Causa: `_calcular_descuentos_feriados` (`app/negocio/liquidaciones.py`)
devuelve DOS listas separadas (feriados nacionales / días no
laborables), cada una ordenada por su cuenta — pero antes con
`reverse=True` ("de más próximo a hoy arriba a más alejado abajo",
pedido de una ronda anterior de este mismo archivo, que en la práctica
daba el más RECIENTE primero). El PDF (`liquidacion_pdf.py::_items_
cuenta`) además las imprimía en dos bloques separados, uno por tipo —
así que aunque cada lista estuviera bien ordenada por su cuenta, el
resultado cruzado (feriados nacionales primero, días no laborables
después) no seguía una sola secuencia cronológica.

Arreglado en los dos lados: el criterio de orden pasa a ser ascendente
(el más viejo arriba) en `_calcular_descuentos_feriados` Y en
`_calcular_feriados_pendientes` ("mismo criterio", mismo comentario de
siempre) — pisando el pedido anterior de "más próximo a hoy arriba" a
pedido explícito de esta ronda, con un ejemplo concreto que lo deja sin
ambigüedad. Y en el PDF, las dos listas (feriados + no laborables) se
combinan con `sorted(...)` en un ÚNICO loop en vez de dos loops
separados por tipo, así quedan intercaladas por fecha real sin
importar el tipo de cada una.

De paso, mismo criterio aplicado en `liquidacion_simulada.py`
(`descuentos_feriados`, que no tenía NINGÚN orden — dependía del orden
de carga en la tabla de Fechas especiales) para no dejar la misma clase
de bug sin tocar en "Liquidaciones simuladas", aunque la clienta no la
mencionó puntualmente.

Tests actualizados/nuevos en `tests/test_pdf_liquidacion.py`: el test
viejo de orden (`test_descuentos_feriados_quedan_ordenados_de_mas_
reciente_a_mas_antiguo`) pasa a `..._cronologicamente` con la aserción
invertida, y un test nuevo
(`test_descuentos_feriados_y_no_laborables_se_intercalan_por_fecha`)
cubre el caso real de un feriado nacional y un día no laborable en el
mismo mes saliendo en un solo listado intercalado.

## Liquidaciones: un solo listado cronológico para feriados, feriados trabajados y horas aisladas

Pedido explícito de la clienta: *"las horas aisladas, los feriados y lo
que tenga fecha que esté ordenado de menor a mayor por fecha ... no
importa si es aislada o feriado, todo lo que tenga fecha que se ordene
por fecha en el archivo"*.

Alcance acordado explícitamente con la clienta (sobre tres opciones
presentadas): se fusionan en un ÚNICO listado cronológico ascendente
los descuentos por feriado/día no laborable (actual + pendientes del
mes anterior, que ya estaban fusionados entre sí desde la ronda
anterior — ver "Feriados y días no laborables en orden cronológico
(PDF)" más arriba en este mismo archivo), los feriados trabajados
(actual + mes anterior) y las horas aisladas (actual + mes anterior).
Vacaciones/licencias (un RANGO de fechas, no un día puntual) y horas
regulares agregadas (vigencia desde una fecha) quedan FUERA de este
listado, en sus bloques de siempre — alcance explícitamente acotado,
no "todo lo que tenga alguna fecha en el documento".

`_items_cuenta` (`app/pdf/liquidacion_pdf.py`) arma ahora una lista
intermedia `eventos_con_fecha` (fecha, texto, monto) con los seis
orígenes de arriba y la ordena una sola vez con `sorted(..., key=lambda
e: e[0])` antes de volcarla a `items` — en vez de los bloques separados
de antes (feriados+no laborables ya fusionados por un lado, feriados
trabajados y aisladas cada uno en su propio loop más abajo, después de
vacaciones/licencias/horas agregadas). Como consecuencia, feriados
trabajados y aisladas se mueven MÁS ARRIBA en el documento (antes de
vacaciones/licencias/horas agregadas) — es la posición natural del
único bloque fusionado, no algo pedido aparte. `sorted` es estable, así
que dos eventos de la misma fecha exacta mantienen el orden de carga de
siempre (feriado/no laborable primero, feriado trabajado después,
aislada al final).

Test nuevo: `test_feriados_y_aisladas_se_intercalan_por_fecha_sin_
importar_el_tipo` (`tests/test_pdf_liquidacion.py`) — un feriado
trabajado del 2/8, un descuento por feriado del 17/8 y una aislada del
28/8, cargados fuera de orden y de tipos distintos, confirmando que
salen en ese mismo orden cronológico en `_items_cuenta`. Confirmado por
reversión que el test falla sin el fix (el feriado del 17/8 salía
primero, antes del feriado trabajado del 2/8).

`liquidacion_simulada_pdf.py` no tiene este problema — no separa
feriados trabajados ni aisladas en bloques propios (es más simple, sin
esas dos categorías), así que no hizo falta tocarlo.

Hilo cerrado a pedido de la clienta.

## Liquidaciones: bug real con un profesional que cambia de consultorio/horario a mitad de mes (ya emitida pero no enviada)

Reproducido con un script directo contra `calcular_liquidacion`: si el
mes YA fue emitido una vez (con `fecha_emision` real) y DESPUÉS, ese
mismo mes, se finaliza una reserva regular y se crea una nueva (otro
consultorio/horario, típico de "Modificar" cuando cambia el
consultorio, que esa pantalla no soporta — hay que finalizar + crear de
nuevo), el tramo nuevo quedaba en bruto $0 y descuento $0 — la plata
aparecía recién en la liquidación del MES SIGUIENTE, como "horas
regulares agregadas". Causa: `_ids_reservas_tardias`
(`app/negocio/liquidaciones.py`) trataba cualquier reserva con
`VigenciaInicio` posterior a la última emisión del período como
"tardía" y la excluía del bruto de ese mes sin excepción — diseño
explícito para no reabrir una liquidación YA EMITIDA (ver "Reserva
aislada de un mes pasado..." en `docs/historial/reservas.md`, y "ajuste
retroactivo" más arriba en este mismo archivo). El choque:
`regenerar_si_corresponde` (llamado automáticamente al crear/finalizar
una reserva regular) SÍ está pensado para reflejar el cambio al
instante ese mismo mes — pero la deferral de "tardía" lo pisaba igual,
sin importar que la liquidación de ese mes nunca se hubiera ENVIADO al
profesional. Confirmado por la clienta sobre el caso real: la
liquidación de noviembre estaba emitida pero todavía NO enviada.

Fix: nueva `_fecha_emision_enviada_periodo` (reemplaza a
`_fecha_emision_periodo` como fuente de `fecha_corte` para
`_ids_reservas_tardias`) — solo cuenta como "corte" la fecha de la
ÚLTIMA emisión del período si esa emisión ya quedó
`EstadoEnvio = 'Enviada'`; si sigue "No enviada"/"Regenerada no
enviada", devuelve `None` (equivalente a "el mes no fue emitido
todavía": nada que diferir) y el cambio se refleja completo ese mismo
mes. `_calcular_horas_regulares_agregadas` (la mitad "mes siguiente"
del mismo mecanismo, que decide qué reservas agregadas al mes anterior
cobrar ahora) tenía el mismo problema de fondo y se cambió igual — de
no hacerlo, una reserva que con el fix ya se cobra completa en su
propio mes (porque no estaba enviada) se habría contado DE NUEVO al mes
siguiente como "agregada", duplicando el monto (confirmado por un test
que lo reproducía antes de este segundo cambio). `_calcular_feriados_
pendientes` (mismo patrón, pero para feriados de último momento
agregados a un mes ya cerrado, sin el mismo disparador automático de
`regenerar_si_corresponde`) queda sin tocar — no es el caso reportado.

Tests actualizados/nuevos en `tests/test_liquidaciones.py`:
`test_reserva_agregada_luego_de_emitida_se_traslada_al_mes_siguiente`
pasa a `..._luego_de_emitida_Y_ENVIADA_se_traslada_al_mes_siguiente`
(agrega el `marcar_estado_envio` que le faltaba, sigue probando el
diferimiento cuando SÍ se envió) + nuevo
`test_reserva_agregada_luego_de_emitida_pero_no_enviada_se_cobra_
ese_mismo_mes` (reproduce el caso real de la clienta, confirmado que
sin el fix de `_ids_reservas_tardias` falla).

Hilo cerrado a pedido de la clienta — reportado originalmente como uno
de ocho puntos de un batch que tocaba varias pantallas a la vez (ver
"Batch de 8 pedidos: PDF disponibilidad, mensajería R, Placas, Llaves,
categoría en caliente, fecha de reservas" en `docs/historial/
general.md`), archivado acá por ser el único punto de esa tanda
específico de Liquidaciones.

## Liquidaciones simuladas: Localidad/Edificio no seleccionables con una sola opción

Pedido explícito de la clienta: "que los filtros de Localidad y edificio
no sean seleccionables si hay una sola localidad y/o edificio". Mismo
criterio ya usado en la cascada Localidad/Edificio/Unidad de
`_DialogoPlaca` (`placas.py`, ver "Si un nivel tiene una sola opción, se
preselecciona y se deshabilita" en ese archivo): `_cargar_localidades`/
`_al_cambiar_localidad` de `_PanelLiquidacionesSimuladas`
(`app/gui/pantallas/liquidacion.py`) ahora llaman
`self.combo_localidad.setEnabled(len(opciones) > 1)`/
`self.combo_edificio.setEnabled(len(opciones) > 1)` después de cargar
cada combo — se evalúa por nivel (Edificio se deshabilita si la
localidad ELEGIDA en ese momento tiene un solo edificio, sin importar
cuántas localidades haya en total). Un combo deshabilitado queda afuera
de la cadena de foco de Qt solo, sin tocar
`instalar_enter_avanza_foco`.

Tests nuevos en `tests/test_gui_liquidacion.py`:
`test_liquidaciones_simuladas_una_sola_localidad_deshabilita_el_combo`,
`test_liquidaciones_simuladas_un_solo_edificio_deshabilita_el_combo`,
`test_liquidaciones_simuladas_varias_localidades_habilita_el_combo`,
`test_liquidaciones_simuladas_un_solo_edificio_en_la_localidad_elegida_
deshabilita_edificio` (confirma que se evalúa por localidad, no por el
total del sistema), `test_liquidaciones_simuladas_dos_edificios_en_la_
misma_localidad_habilita_el_combo`. Verificado visualmente con captura
offscreen. Suite completa de `test_gui_liquidacion.py`: 69 passed.

## Estado de cuenta (Liquidaciones): ancho de columnas

Pedido explícito de la clienta: "ajustar el ancho de las columnas para
aprovechar el ancho de pantalla" en `_PanelEstadoCuentaLiquidaciones`.
De las siete columnas (Período/Fecha emisión/Monto generado/Reemisión/
Estado de envío/Archivo/Fecha y hora generación del archivo), "Archivo"
(el nombre del PDF generado) es la única de texto realmente variable —
pasa a `QHeaderView.ResizeMode.Stretch`, mismo criterio ya usado con
"Profesional" en "Emisión de archivos" (misma pantalla, más arriba en
`liquidacion.py`).

Test nuevo en `tests/test_gui_liquidacion.py`:
`test_solapa_estado_cuenta_columna_archivo_se_estira_al_ancho_de_
pantalla`. Verificado visualmente con captura offscreen. Suite completa
de `test_gui_liquidacion.py`: 70 passed.


## PDF de liquidación: aclaración de feriado en el texto de horas aisladas

Consulta de la clienta: "cuando se reservan horas aisladas en días
feriados a profesionales que reservan horarios en esos días quiero que
diga 'Horas aisladas a trabajar en feriado del...' o 'Horas aisladas
trabajadas en feriado del...'... que agregue lo de feriado al texto
preestablecido." (Ver `docs/historial/sistema.md`, ronda "Panel de
control... subtítulos subrayados... bug real — aisladas cargadas en
fecha de feriado" para el contexto completo: la única forma que tiene
hoy el sistema de registrar un feriado trabajado de verdad es cargarlo
como una `ReservaAislada` en esa fecha, por falta de GUI para
`FeriadoTrabajado` — esa ronda anterior acotó el arreglo a la
sumatoria de un cuadrito de Panel de control nomás, sin tocar el PDF;
esta ronda es la que extiende la aclaración al texto real que ve el
profesional. Ver también `docs/historial/profesionales.md` para la
otra mitad de esta misma ronda de trabajo, el checkbox de "Hora
liberación".)

`_texto_aislada` (`app/pdf/liquidacion_pdf.py`) ya tenía la firma
necesaria para esto. Cuando `item.fecha` cae en un feriado relevante
(`es_feriado_relevante`, mismo criterio ya usado en la reclasificación
de Panel de control), el prefijo del ítem pasa de "{concepto} en
{mes}: ..." a "{concepto} en feriado del {DD/MM}: ..." — la fecha
exacta ya aparece más abajo en la misma línea, así que no hace falta
repetir también el nombre del mes. Sin ningún feriado en esa fecha, el
texto sigue exactamente igual que antes.

Tests: `tests/test_pdf_liquidacion.py` (+4 para el feriado en aisladas:
mes actual, mes anterior, caso sin feriado que no cambia, firma de
`_items_cuenta`/`_texto_aislada` actualizada con `conn` en los ~20
tests preexistentes que las llamaban). Suite: 52 passed. pyflakes
limpio en `app/pdf/liquidacion_pdf.py` y `tests/test_pdf_
liquidacion.py`.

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

