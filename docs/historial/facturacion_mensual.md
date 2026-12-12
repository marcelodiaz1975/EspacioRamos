# Historial archivado — Facturación mensual (Transferencias recibidas, Facturas para emitir, Myrian Castro, Inquilinos, Rendición IT Expert SRL)

Rondas de trabajo ya cerradas, movidas aquí desde CLAUDE.md para aligerar lo que se carga en cada sesión nueva (ver CLAUDE.md, sección "Historial archivado"). Contenido tal cual se escribió en su momento — el texto no se reescribió, solo se reubicó.

## Facturación mensual (en curso): esquema + ficha de Profesional/Personas

Pedido explícito de la clienta (texto completo, repetido acá porque es
largo y gobierna varias rondas de implementación — ver la cita
original completa en el historial de la conversación, no solo este
resumen):

> "Dentro de la sección 'Módulo personal y familiar' abajo de 'Control
> de pagos' vamos a crear el formulario 'Facturación mensual'... la
> idea es organizar un listado de lo que tengo que facturar a mi nombre
> o de algún integrante de mi familia por la página de ARCA, de acuerdo
> a las transferencias recibidas... [dos solapas:] 'Ingreso de datos'
> (carga manual, buscando por CUIT o nombre contra profesionales del
> espacio u otras personas ya cargadas, con la opción de agregar un
> CUIT nuevo a la base si no está — registro con Fecha, Nombre
> Completo, CUIT, Relación, Titular cuenta receptora, Importe) y
> 'Listado por período' (agrupado por período, con botones Facturado/
> Archivar [dejando alguna constancia de estado]/Deshacer, filtrable
> por período y titular de cuenta receptora)... agregaría un check en
> la ficha de los profesionales que diga 'Incluír dentro del listado de
> facturación', por defecto destildado — tildado habilita 'Período a
> listar' (actual/anterior) y 'Concepto a facturar' (texto con
> variables, ej. '{mm-yyyy}'), más botones para copiar CUIT (sin
> guiones) y Concepto al portapapeles. Lo mismo habría que hacer con
> esa BD paralela que habría que crear con los pacientes de Celeste,
> Obras Sociales, etc."

La importación de extractos bancarios queda en stand by (pedido previo
de la clienta, ver más arriba); un tercer formulario (todavía sin
especificar) cubrirá después "otros registros importados" en "Listado
por período" — ninguno de los dos entra en esta ronda.

**Decisiones de diseño tomadas sin preguntar** (investigando el código
existente antes de escribir nada nuevo, mismo criterio de siempre):

- **"Esa BD paralela"** reusa `PersonaFamilia`, el catálogo YA
  existente (`app.gui.pantallas.catalogos.pantalla_personas_familia`,
  solapa "Personas" de Control de pagos) para "Afectación" — en vez de
  una tabla nueva. Encaja exacto con el pedido ("pacientes de Celeste,
  Obras Sociales, etc": gente/entidades de la familia que NO son del
  espacio) y la clienta ya había habilitado explícitamente el cruce de
  info entre módulos al renombrar "Módulos extendidos" → "Módulo
  personal y familiar" ("puede haber algún cruce de info... sin
  problema alguno"). Suma CUIT/CondicionFiscal (mismo criterio que
  Profesional) + Relación (propia, a diferencia de un Profesional que
  siempre es "Profesional del espacio") + los mismos tres campos de
  "incluir en el listado" que Profesional.
- **"Titular cuenta receptora"** reusa la `ListaEditable` "CuentaReceptora"
  que ya usa Pagos (`app.negocio.pagos`, sección "Registrar pagos") —
  ya identifica la cuenta por persona ("Celeste - CA Banco Macro",
  "Marcelo - CA Banco Hipotecario/Patagonia"), exactamente los valores
  que pidió la clienta ("puedo ser yo Marcelo, Celeste o algún
  integrante de la BD personas" — un integrante nuevo se agrega como
  un valor más de esta misma lista, sin tabla aparte).
- **"Relación"** es una `ListaEditable` nueva, "RelacionFacturacionMensual"
  (seeds: "Profesional del espacio"/"Paciente de mi mujer"), pedido
  explícito ("o algo mas que surja de una lista editable").
- **CUIT "sin guiones"**: `normalizar_cuit` (`app.negocio.profesionales`)
  ya guarda el CUIT SIN guiones en la base desde siempre (sección 3.4)
  — el botón "CUIT" de más adelante copia el valor tal cual está
  guardado, no necesita ninguna transformación nueva.
- **Los tres campos "incluir en el listado"** (`IncluirListadoFacturacion`
  booleano, `PeriodoAListar` combo Actual/Anterior, `ConceptoAFacturar`
  texto con la variable `{mm-yyyy}` vía el mecanismo YA existente
  `Campo.variables`/`_armar_fila_variables` de Mensajes predefinidos)
  se factorizan en un módulo compartido nuevo
  (`app/gui/widgets/campos_facturacion_mensual.py`:
  `campos_incluir_listado_facturacion`/`habilitar_segun_incluir_listado`)
  en vez de duplicarse en `profesionales.py` Y `catalogos.py`, porque
  Profesional y PersonaFamilia alimentan el MISMO motor de generación
  por período (`app.negocio.facturacion_mensual`, todavía sin escribir)
  y tienen que evolucionar juntos. `habilitar_segun_incluir_listado`
  deshabilita "Período a listar"/"Concepto a facturar" mientras el
  check esté destildado — mismo criterio (`setEnabled`, no ocultar) que
  ya usa `_al_abrir_dialogo` de Profesional para "Cabeza de equipo".

Esquema (`app/db/schema.sql`/`migraciones.py`): los tres campos nuevos
en `Profesional` y seis en `PersonaFamilia` (los tres + CUIT/
CondicionFiscal/Relacion); dos tablas nuevas, mismo criterio "a mano"
vs. "automático por período" que ya separa `ConceptoControlPago`/
`InstanciaControlPago` en Control de pagos:

- `RegistroFacturacionMensual`: la carga manual de "Ingreso de datos"
  — Fecha/NombreCompleto/CUIT/Relacion/TitularCuentaReceptora/Importe
  en texto plano (el buscador por CUIT/nombre solo PRECARGA estos
  campos al elegir un Profesional/PersonaFamilia existente; el registro
  queda independiente de ahí en más), Estado (Pendiente/Facturado/
  Archivado) + MotivoArchivado (a diferencia de `InstanciaControlPago`,
  que no tiene motivo — "dejando alguna constancia de estado" sí lo
  pide la clienta para esta pantalla).
- `InstanciaFacturacionMensual`: generada sola por período para cada
  Profesional/PersonaFamilia con el check tildado (`OrigenTipo` +
  `IdOrigen`, sin Fecha/Importe/Titular propios — no es una
  transferencia, es un recordatorio recurrente; Nombre/CUIT/Concepto se
  resuelven siempre en vivo contra el origen, mismo criterio que
  `texto_afectacion` en Control de pagos). `UNIQUE (OrigenTipo,
  IdOrigen, Periodo)` evita duplicar la instancia de un mismo origen
  para el mismo período.

Tests nuevos: `tests/test_migraciones.py`
(`test_aplicar_migraciones_agrega_relacion_facturacion_mensual_a_base_
ya_sembrada`); `tests/test_profesionales.py` (destildado deshabilita
Período/Concepto, tildar habilita, editar un profesional ya tildado
abre habilitado y cargado, botón de variable "{mm-yyyy}", `valores()`
persiste los tres); `tests/test_catalogos.py` (mismos tres casos para
Personas/PersonaFamilia, más que el catálogo tiene los campos CUIT/
CondicionFiscal/Relacion). pyflakes limpio en los seis archivos
tocados + el módulo nuevo. Suite de `test_migraciones.py`/`test_
profesionales.py`/`test_catalogos.py`/`test_gui_control_pagos.py`/
`test_control_pagos.py`: 299 passed, 1 failed — el 1 es el ya
documentado de calibración de fuentes del sandbox (`test_
pantalla_profesionales_botones_quedan_a_la_mitad_del_alto_default`),
ajeno a esta ronda.

El motor de negocio (`app/negocio/facturacion_mensual.py`) y la pantalla
nueva en sí se completaron en la misma ronda — ver la sección siguiente
("Facturación mensual: pantalla nueva") para el cierre completo.


## Facturación mensual: pantalla nueva ("Ingreso de datos"/"Listado por período")

Cierre de la ronda de arriba: `app/negocio/facturacion_mensual.py`
(motor de negocio) y `app/gui/pantallas/facturacion_mensual.py`
(pantalla nueva), Sección "Facturación mensual" debajo de "Control de
pagos" en "Módulo personal y familiar" (`gui_main.construir_secciones`).

**Motor de negocio** (`app/negocio/facturacion_mensual.py`):

- `generar_instancias_facturacion(conn, periodo)`: para cada
  Profesional/PersonaFamilia con `IncluirListadoFacturacion` tildado,
  si su período EFECTIVO (según su propio `PeriodoAListar` — "Actual"
  = `periodo_actual(conn)` de HOY, "Anterior" = el mes anterior a eso,
  nunca relativo al período que esté mirando la pantalla) coincide con
  `periodo`, crea la `InstanciaFacturacionMensual` que falte. Mismo
  criterio "idempotente, se llama las veces que haga falta" que
  `generar_instancias_periodo` de Control de pagos (`UNIQUE
  (OrigenTipo, IdOrigen, Periodo)` lo garantiza).
- `listar_facturacion(conn, periodo, titular_cuenta_receptora=None)`:
  combina la carga manual (`RegistroFacturacionMensual`, filtrada por
  `Fecha` cayendo en ese "yyyy-mm") con las instancias automáticas ya
  generadas, en una sola lista de `FilaFacturacion` — cada fila
  automática resuelve Nombre/CUIT/Relación/Concepto EN VIVO contra su
  Profesional/PersonaFamilia de origen (si el origen ya no existe, esa
  fila se omite en silencio). El filtro de titular solo se aplica a las
  filas manuales (las automáticas no tienen titular propio — no son una
  transferencia real, son un recordatorio recurrente) — con un titular
  puntual elegido, las automáticas quedan afuera; con "Todos" se ven
  las dos.
- `texto_concepto_facturar`/`cuit_sin_guiones`: helpers de texto/
  portapapeles — el CUIT ya se guarda sin guiones desde siempre
  (`normalizar_cuit`, sección 3.4), así que el segundo es solo una
  defensa.
- `facturar`/`archivar`/`deshacer`: despachan por `tipo` ("manual" →
  `RegistroFacturacionMensual`, "auto" → `InstanciaFacturacionMensual`)
  para que la pantalla no tenga que saber de qué tabla viene cada fila.
  `archivar` pide un motivo (`MotivoArchivado`) — a diferencia de
  Control de pagos, donde "Archivado" no tiene ningún motivo asociado,
  acá la clienta lo pidió explícitamente ("dejando alguna constancia de
  estado en que ese registro por algo no se facturó").

**Pantalla** (`app/gui/pantallas/facturacion_mensual.py`):

- "Ingreso de datos" (`_PanelIngresoDatos`): cuadro de búsqueda
  (`habilitar_busqueda_profesional`, reusado tal cual — es genérico, no
  depende de que las opciones sean profesionales) que combina
  Profesional y PersonaFamilia en un solo desplegable; elegir una
  opción solo PRECARGA Nombre/CUIT (+ Relación: "Profesional del
  espacio" fijo para un Profesional, la propia `Relacion` guardada para
  una PersonaFamilia) — el registro que se crea queda en su propia
  tabla, sin ninguna referencia de vuelta al origen. "Agregar nuevo a
  la base" (`_DialogoAgregarPersonaRapido`) da de alta una PersonaFamilia
  rápida (Nombre/CUIT/Condición fiscal) sin salir de la pantalla,
  resuelve el pedido explícito de "si quiero ingresar un CUIT que NO
  está cargado... que me dé la opción de ingresarlo a la base". Debajo,
  el formulario (Fecha/Nombre completo/CUIT/Relación/Titular cuenta
  receptora/Importe) + Crear/Guardar edición/Eliminar sobre una tabla
  con TODOS los registros manuales ya cargados (sin filtrar por
  período — es el log completo de "Ingreso de datos"); seleccionar una
  fila de la tabla precarga el formulario para editarla o borrarla.
- "Listado por período" (`_PanelListadoPorPeriodo`): filtro de Período
  (combo de solo dos opciones, "Período actual (yyyy-mm)"/"Período
  anterior (yyyy-mm)", default actual — mismo criterio simple que pidió
  la clienta, no un selector de año/mes libre) + Titular cuenta
  receptora ("Todos" + la `ListaEditable` "CuentaReceptora"). Llama a
  `generar_instancias_facturacion` antes de listar, cada vez que cambia
  el filtro. Fila verde si "Pendiente", gris si "Facturado"/"Archivado"
  (mismo criterio exacto que Control de pagos agrupa Abonado/Archivado
  en gris). Botones por fila: "Facturado" (pasa a gris directo),
  "Archivar" (pide el motivo con `QInputDialog.getText`, cancelable sin
  cambiar nada), "↩" deshacer (vuelve a Pendiente y borra el motivo),
  "CUIT" (copia sin guiones al portapapeles, siempre habilitado si hay
  CUIT) y "Concepto" (copia el texto ya resuelto con la variable
  sustituida — solo habilitado en una fila automática, que es la única
  con ese campo).
- "Titular cuenta receptora" reusa la `ListaEditable` "CuentaReceptora"
  que ya usa Pagos — ver la ronda anterior para por qué (ya identifica
  la cuenta por persona, "Celeste - CA Banco Macro" etc., exactamente
  lo que pidió la clienta).
- Queda afuera de esta ronda, a propósito (pedido explícito de la
  clienta — "lo de la importación es para algo que te voy a explicar
  después, un tercer formulario"): "Listado por período" NO importa
  nada de "Pagos por transferencias de los profesionales" (esas se
  cargan sin fecha, no se puede identificar el período) ni de ningún
  extracto bancario — eso es un tercer formulario todavía sin
  especificar, dentro de la misma Sección.

Tests nuevos: `tests/test_facturacion_mensual.py` (20, motor de
negocio: sustitución de variable, generación por período efectivo
Actual/Anterior, idempotencia, resolución en vivo desde Profesional y
desde PersonaFamilia, filtro de titular excluye automáticas, omite
instancias con origen borrado, facturar/archivar/deshacer para los dos
tipos); `tests/test_gui_facturacion_mensual.py` (20, la pantalla
completa: precarga desde la búsqueda para los dos orígenes, alta rápida
de PersonaFamilia, CRUD de "Ingreso de datos" con sus validaciones,
filtros de "Listado por período", los cinco botones por fila, F5).
pyflakes limpio en los seis archivos tocados (`app/gui/pantallas/
facturacion_mensual.py`, `app/negocio/facturacion_mensual.py`,
`app/repositorio/registro.py`, `gui_main.py`, los dos archivos de
test). Suite completa (incluyendo todo lo de esta ronda y la anterior):
sin regresiones nuevas más allá de los 10 fallos ya documentados del
sandbox/contenedor.

Con esto queda completo #205 salvo la importación de extractos
bancarios (en stand by, a pedido explícito de la clienta) y el tercer
formulario mencionado arriba, todavía sin especificar.


## Facturación mensual: siete ajustes sobre la pantalla nueva

Pedidos explícitos de la clienta, todos sobre la pantalla cerrada en la
ronda anterior:

1. **Búsqueda muestra el nombre armado, no `NombreCompleto`.** "Para
   buscar de la base que me traiga el tratamiento mas el nombre de pila
   (no completo) mas el apellido, es decir no solamente como caso
   testigo 'Myrian' de R54 sino 'Lic. Myrian Castro'." Bug real: tanto
   la búsqueda de "Ingreso de datos" como una fila automática de
   "Listado por período" mostraban `Profesional.NombreCompleto` tal
   cual — un campo de texto libre que la clienta llena a mano y puede
   quedar incompleto, a diferencia del resto del sistema (selectores de
   profesional, `_texto_profesional` de `reservas.py`), que arma
   siempre "{Tratamiento} {NombrePila} {Apellido}". `nombre_profesional_
   facturacion(fila)` nueva (`app/negocio/facturacion_mensual.py`) aplica
   ese mismo criterio, cayendo a `NombreCompleto` solo si los tres
   campos estructurados están vacíos — usada en `_opciones_busqueda`/
   `_precargar_desde_busqueda` (GUI) y en `_fila_desde_instancia`
   (mismo bug, mismo origen, corregido de rebote para que una fila
   automática de Profesional muestre lo mismo que la búsqueda).
2. **Dónde se guardan los agregados desde "Agregar nuevo a la base".**
   Pregunta de la clienta, respondida sin cambio de código: en
   `PersonaFamilia` — el mismo catálogo "Personas" que ya usa Control de
   pagos (ver "Facturación mensual (en curso)" más arriba, decisión de
   reusar esa tabla como "BD paralela").
3. **Relación "Paciente de mi mujer" → "Paciente de Celeste".** Seed
   (`app/db/seed.py`) actualizado; migración nueva
   `_renombrar_relacion_paciente_de_celeste` (`app/db/migraciones.py`,
   mismo patrón que `_renombrar_medio_pago_y_cuenta_receptora`) renombra
   el valor ya sembrado en `ListasEditables` y el texto plano ya
   guardado en `PersonaFamilia.Relacion`/`RegistroFacturacionMensual.
   Relacion` de registros reales ya cargados (ninguna de las dos es una
   referencia a `ListasEditables`) — sin esto, un registro viejo
   quedaría mostrando el nombre anterior para siempre.
4. **"Agregar nuevo a la base" debajo del campo de búsqueda**, no al
   costado — sigue el resto del formulario (Fecha, Nombre, etc.) debajo
   de los dos.
5. **Foco de arriba hacia abajo**: ya coincidía con el nuevo orden
   visual (combo_busqueda → boton_agregar_a_base → resto del
   formulario), confirmado sin necesidad de reordenar la cadena.
6. **Tabla de "Ingreso de datos" a la derecha de la primera columna.**
   `_PanelIngresoDatos._armar_ui` pasa de una única columna vertical
   (formulario + tabla apilados) a un `QHBoxLayout` con panel izquierdo
   de ancho fijo (`objectName="panelSolapa"`, regla general de
   CLAUDE.md) y la tabla a la derecha con `stretch=1` — columnas "Nombre
   completo"/"Titular cuenta receptora" en `Stretch`, el resto
   `ResizeToContents`, aprovechando el ancho disponible.
7. **"Listado por período": anchos de columna + "Exportar a PDF".**
   Mismo criterio de `Stretch`/`ResizeToContents` que el punto 6 en la
   tabla de 12 columnas (7 de datos + 5 de botones). Los dos filtros
   (`Período`/`Titular cuenta receptora`) pasan a un ancho fijo más
   chico (`_ANCHO_CAMPO_FILTRO`, 180px) para que entre, en la misma
   línea, un tercer elemento: el botón `botonSecundario` "Exportar a
   PDF" — genera `app/pdf/facturacion_mensual_pdf.py` (nuevo, mismo
   patrón de `crear_documento`/`encabezado`/`construir_sin_saltos` que
   el resto de los PDFs del sistema) con `self._filas` tal cual están
   filtradas en ese momento (período + titular), guardado en
   `carpeta_facturacion_mensual(conn)` (nueva, `app/negocio/archivos_
   generados.py` — "Módulo personal y familiar/Facturación mensual",
   carpeta única, mismo criterio que "Factura maestra") con el nombre
   pedido "{yyyy-mm} - Facturación mensual.pdf" — sobrescribe cualquier
   PDF ya generado con ese mismo nombre, mismo criterio que Propuesta/
   Disponibilidad.

Tests nuevos/actualizados: `tests/test_facturacion_mensual.py`
(`nombre_profesional_facturacion`, fila automática con `NombreCompleto`
puesto a un valor DISTINTO del armado para confirmar la prioridad);
`tests/test_gui_facturacion_mensual.py` (búsqueda con el nombre armado,
posición de "Agregar nuevo a la base"/tabla, exportar a PDF con y sin
carpeta base configurada); `tests/test_pdf_facturacion_mensual.py`
(nuevo, 4 tests: nombre de archivo, PDF vacío, datos de una fila,
sobrescritura); `tests/test_migraciones.py` (rename de la Relación,
con su test de idempotencia); `tests/test_catalogos.py` (literal de
test actualizado). pyflakes limpio en los ocho archivos tocados.
Captura de pantalla (Qt offscreen) de las dos solapas confirmada antes
de cerrar la ronda. Suite de `test_gui_facturacion_mensual.py`/`test_
facturacion_mensual.py`/`test_pdf_facturacion_mensual.py`/`test_
catalogos.py`/`test_profesionales.py`/`test_migraciones.py`/`test_
control_pagos.py`/`test_gui_control_pagos.py`: 351 passed, 1 failed —
el 1 es el ya documentado de calibración de fuentes del sandbox, ajeno
a esta ronda.


## Facturación mensual: Condición fiscal, orden de tablas y acumulado por CUIT

Pedidos explícitos de la clienta sobre "Ingreso de datos":

> "Cuando cargo un movimiento con una fecha, quiero que esa fecha quede
> por defecto seleccionada en ese campo para la carga del próximo
> ítem." — investigado: ya era el comportamiento (`_limpiar_formulario`
> nunca tocaba `campo_fecha`, solo se setea una vez al construir el
> panel y al seleccionar una fila existente) — confirmado armando un
> script que crea un registro y confirma que el campo sigue en la fecha
> recién usada. Sin cambios de código en este punto, solo se deja
> documentado el comentario en `_limpiar_formulario` para que quede
> claro que es a propósito.
>
> "Abajo del Cuit agregar un cuadro de 'Condición fiscal' — Si los
> datos están cargados los levanta de lo que se tiene cargado, en el
> caso de que no o que quiera modificar algo ahí, cuando pongo Crear el
> registro que el dato nuevo o el dato modificado ingrese a la base de
> datos correspondiente — En la tabla agregar luego del CUIT la columna
> 'Condición fiscal', lo mismo a la solapa de 'Listado por período' —
> El campo fecha en la tabla de las dos solapas que sea 'dd-mm-yyyy' —
> Las tablas ordenadas por fecha, lo más reciente arriba, y luego por
> Titular de cuenta receptora, y luego por CUIT."

`RegistroFacturacionMensual.CondicionFiscal` (columna nueva) + `Fila
Facturacion.condicion_fiscal` — para una fila manual viene del propio
registro; para una fila automática se resuelve en vivo contra el
Profesional/PersonaFamilia de origen (mismo criterio que CUIT/
Relación). `combo_condicion_fiscal` (`_PanelIngresoDatos`, editable,
`opciones_lista("CondicionFiscal")`) va debajo de CUIT — se precarga
desde la búsqueda y, al "Crear", el valor cargado/modificado se escribe
de vuelta al origen elegido (`_sincronizar_condicion_fiscal_con_
origen`, rastreando `self._origen_precargado` desde `_precargar_desde_
busqueda`; no se borra el dato del origen si el campo queda vacío). La
columna se suma en la tabla de las dos solapas, después de CUIT.
`_fmt_fecha_corta` (nuevo, local a este archivo) muestra "dd-MM-yyyy" en
la celda Fecha de las dos tablas (el valor guardado sigue siendo
"yyyy-MM-dd" — ningún cálculo de negocio lee la celda, solo la columna
real de la base). `clave_orden_facturacion(fecha, titular, cuit)`
(`app/negocio/facturacion_mensual.py`, compartida por las dos tablas)
ordena por Fecha descendente, Titular y CUIT ascendente — una fila sin
Fecha (instancia automática) queda al final, no hay con qué comparar.

Pedidos explícitos sobre "Listado por período":

> "Si un mismo CUIT tiene varios movimientos, siempre y cuando sean
> pacientes de Celeste o profesionales del espacio, en esa solapa tiene
> que mostrar un solo registro con el acumulado en el mes."
>
> "Estaría bueno setear en la BD o en algún lado, por el nombre dado en
> la lista editable, si a ese CUIT hay que mostrarlo acumulado o por
> movimiento en la tabla del listado."
>
> "En general necesito que se acumule, pero tengo un par de
> excepciones a las que prefiero que no, por eso quería ver si se puede
> setear esa diferenciación de alguna manera."

`acumula_relacion_facturacion(conn, relacion)` reusa el "Campo libre 1"
que el catálogo genérico "Listas editables del sistema" ya expone sobre
cada valor de "RelacionFacturacionMensual" — sin agregar ninguna
columna ni pantalla nueva, la clienta puede marcar la excepción puntual
escribiendo el texto "No acumular" ahí (sin importar mayúsculas/
espacios); cualquier otro valor, vacío incluido, acumula (el default
pedido como regla general). `_acumular_manuales` (`app/negocio/
facturacion_mensual.py`) agrupa las filas "manual" por (CUIT, Estado) —
también por Estado, no solo por CUIT, decisión propia no pedida: así
los tres botones de acción de una fila acumulada actúan siempre sobre
movimientos en el mismo estado (si uno ya está Facturado y otro sigue
Pendiente del mismo CUIT, quedan en dos filas separadas, cada una
accionable por su cuenta). La fila acumulada muestra el Importe sumado,
la Fecha/Nombre/Condición fiscal/Relación del movimiento más reciente
del grupo, y el Titular solo si es el mismo en todo el grupo (si no,
"(varios)"). `FilaFacturacion.id` pasa a admitir `int | list[int]` —
`facturar`/`archivar`/`deshacer` iteran sobre la lista cuando corresponde,
para que los tres botones actúen sobre todos los movimientos agrupados a
la vez; no se tocó ninguna fila automática (las instancias no tienen
CUIT duplicado por diseño, un origen genera como máximo una instancia
por período).

`listar_facturacion` queda devolviendo el resultado ya acumulado y ya
ordenado (`clave_orden_facturacion`) — tanto "Ingreso de datos" (que no
pasa por esta función, lista TODOS los registros sin filtrar por
período) como "Listado por período" aplican el mismo orden, pero solo
"Listado por período" acumula (el pedido de "un solo registro con el
acumulado" es específico de esa solapa; "Ingreso de datos" sigue
mostrando cada movimiento cargado por separado, que es justamente de
donde salen los que se acumulan después).

Tests nuevos: `tests/test_facturacion_mensual.py` (15: Condición fiscal
en fila manual/automática, `clave_orden_facturacion` en sus tres casos,
`acumula_relacion_facturacion` en sus tres casos, acumulado agrupa por
CUIT+Relación acumulable, no acumula con "No acumular" seteado, no
acumula estados distintos, `facturar` sobre una fila acumulada marca
todos los movimientos); `tests/test_gui_facturacion_mensual.py` (11:
Fecha se mantiene después de Crear, precarga/escritura de vuelta de
Condición fiscal, columna nueva en las dos tablas, formato dd-mm-yyyy en
las dos tablas, orden de "Ingreso de datos", fila acumulada en "Listado
por período" con Facturado marcando los dos movimientos);
`tests/test_pdf_facturacion_mensual.py` (fixture actualizado con el
campo nuevo, sin cambios de comportamiento — el PDF no se tocó, la
clienta no lo mencionó en este pedido). pyflakes limpio en los seis
archivos tocados (`app/db/schema.sql`, `app/db/migraciones.py`, `app/
negocio/facturacion_mensual.py`, `app/gui/pantallas/facturacion_
mensual.py`, los tres archivos de test). Capturas de pantalla (Qt
offscreen) de las dos solapas confirmadas antes de cerrar la ronda —
sort, columna nueva y acumulado ($ 2.500,00 sumando $ 1.000,00 +
$ 1.500,00 del mismo CUIT) visualmente correctos.


## Facturación mensual: "Ingreso de datos" — nombres de botones y bug de selección de fila

Pedidos/reporte explícitos de la clienta:

> "Agregame dos botones, uno que diga 'Editar registro' y otro
> 'Eliminar registro' para las funciones que [tienen] el mismo nombre
> de las etiquetas."
>
> "El botón actual que dice 'Eliminar' no hace nada, pincho en un
> registro de la tabla y no se activa, ¿cuál sería la función del
> mismo? Pincho en la tabla y selecciona celdas, no la fila entera por
> otro lado."

Los dos botones ya existían ("Guardar edición"/"Eliminar") — el pedido
es renombrarlos para que el texto coincida con lo que hacen:
`boton_guardar_edicion` → "Editar registro", `boton_eliminar` →
"Eliminar registro" (las variables Python se dejan sin tocar, solo el
texto visible).

**Bug real** detrás del segundo reporte: la tabla de "Ingreso de datos"
(`_PanelIngresoDatos.tabla`, `app/gui/pantallas/facturacion_mensual.py`)
nunca configuraba `setSelectionBehavior(SelectRows)` — a diferencia de
TODAS las demás tablas editables del sistema (`crud_generico.py`,
`control_pagos.py`, que sí lo hacen) — así que un click real en una
celda que no fuera la de la columna 0 seleccionaba solo esa celda, no
la fila entera. `_seleccionar_fila` lee `tabla.selectionModel().
selectedRows()`, que con una sola celda seleccionada (no toda la fila)
queda vacío, así que nunca cargaba `self._id_seleccionado` ni
habilitaba "Editar registro"/"Eliminar registro" — exactamente el
síntoma reportado. Fix: `setSelectionBehavior(QTableWidget.
SelectionBehavior.SelectRows)` + `setSelectionMode(QTableWidget.
SelectionMode.SingleSelection)` al armar la tabla, mismo criterio que
el resto del sistema.

Tests nuevos: `tests/test_gui_facturacion_mensual.py`
(`test_botones_editar_y_eliminar_registro_tienen_nombres_acordes_a_su_
funcion`; `test_tabla_selecciona_la_fila_entera_no_solo_la_celda_
tocada` — simula un click real con `QTest.mouseClick` sobre una celda
del medio de la fila, no la columna 0, y confirma que la fila entera
queda seleccionada y los dos botones se habilitan). pyflakes limpio en
los dos archivos tocados. Suite de `test_gui_facturacion_mensual.py`:
36 passed. Captura de pantalla (Qt offscreen, click simulado)
confirmada antes de cerrar.


## Facturación mensual: Ingreso de datos — foco, sincronización de CUIT/Relación, filtros y "Editar de la base"

Pedidos explícitos de la clienta, todos sobre "Ingreso de datos":

> "Cuando creo un registro quiero que luego vuelva el foco al inicio de
> la cadena." — `_crear()` llama `self.combo_busqueda.setFocus()` al
> final, después del cartel de éxito.
>
> "Desde esa solapa a un profesional que no tenía el CUIT cargado ni la
> condición fiscal, creo que me memorizó la condición fiscal pero no el
> CUIT. Cuando pasa eso lo tiene que incorporar a la base de datos." —
> bug real: `_sincronizar_condicion_fiscal_con_origen` (ronda anterior)
> solo escribía de vuelta `CondicionFiscal`. Se generaliza a
> `_sincronizar_datos_con_origen(valores)`, que además escribe CUIT
> (cualquier tipo de origen) y, para una PersonaFamilia, también
> Relación.
>
> "Empecé a cargar un paciente de Celeste, completé que era un paciente
> de Celeste pero no lo memorizó." — mismo bug, confirmado contra la
> base real de la clienta (PersonaFamilia #3 "Noelia Vanesa Bagnato":
> CUIT y Condición fiscal ya cargados por la sincronización de la ronda
> anterior, pero `Relacion` seguía en NULL) — se resuelve con el mismo
> fix de arriba (Relación es un campo propio de `PersonaFamilia`, a
> diferencia de un Profesional, que siempre es "Profesional del
> espacio" — por eso Relación solo se sincroniza para ese tipo).
>
> "Agregame tres filtros abajo de los botones, Nombre, Cuit, Período
> (en formato (yyyy-mm))." — `filtro_nombre`/`filtro_cuit`/`filtro_
> periodo` (debajo de Crear/Editar registro/Eliminar registro),
> `_aplicar_filtros()` oculta filas de la tabla (`setRowHidden`, mismo
> criterio que "Filtros que solo afectan la visualización") sin tocar
> qué registro está seleccionado para editar/eliminar. CUIT compara
> sin guiones de los dos lados (para que no importe cómo se tipeó el
> filtro); Período compara por prefijo contra la Fecha real ("yyyy-mm"
> guardado, no el texto mostrado).
>
> "Al poner F5 devuelve a todos los filtros a su estado natural." —
> `_PanelIngresoDatos` no tenía `reiniciar()` hasta esta ronda (nunca
> hizo falta, sin filtros propios) — se suma, limpia los tres filtros y
> devuelve el foco al principio de la cadena (mismo criterio F5 de
> CLAUDE.md).

> "Una de dos, o se carga la relación con la carga del registro y/o
> también con el botón 'Agregar a la base' se crea uno teniendo en
> cuenta el campo de la relación también." — se hacen las DOS cosas:
> la sincronización de arriba, y además `_DialogoAgregarPersonaRapido`
> (renombrado `_DialogoPersonaRapida`, ver abajo) suma un cuarto campo
> Relación.
>
> "Que el botón renombrado 'Agregar a la base' permanezca desde el
> margen izquierdo hasta la mitad de la columna, a la par de ese botón,
> desde la mitad hasta el margen derecho agregá otro que diga 'Editar
> de la base'. Ese botón edita en una persona existente alguno de esos
> campos y lo memoriza." — `_DialogoAgregarPersonaRapido` se generaliza
> a `_DialogoPersonaRapida(conn, persona=None, parent=None)`: sin
> `persona` crea (modo "Agregar a la base", como antes); con una
> `PersonaFamilia` existente, precarga sus cuatro campos y `guardar()`
> actualiza en vez de crear (modo "Editar de la base"). Los dos botones
> quedan en un `QHBoxLayout` a `_ANCHO_CAMPO // 2` cada uno. "Editar de
> la base" edita la PersonaFamilia actualmente precargada por la
> búsqueda (`self._origen_precargado`) — si no hay ninguna elegida, o
> si lo elegido es un Profesional (se edita desde su propia ficha, no
> desde acá), avisa en vez de actuar.

Bug encontrado y arreglado al escribir el test de "Editar de la base":
`combo_busqueda.findData(("PersonaFamilia", id))` no encontraba nunca
la fila recién editada — `_repoblar_busqueda()` arma tuplas `(tipo, id)`
NUEVAS cada vez (`_opciones_busqueda`), y la comparación de `QVariant`
de PySide6 para un objeto Python genérico (una tupla) es por identidad,
no por igualdad, así que una tupla nueva con el mismo contenido nunca
"encuentra" la vieja. Se reemplaza por una búsqueda manual
(`itemData(i) == dato`, comparación en Python, no en Qt) — confirmado
con un script aislado antes de aplicar el fix.

Pedidos explícitos sobre "Listado por período":

> "Agregame el filtro de CUIT también antes del botón en la solapa del
> listado." — `filtro_cuit` nuevo en la fila de filtros existente
> (Período/Titular/CUIT/Exportar a PDF), mismo criterio visual-only
> (`setRowHidden`) que el resto de los filtros de esta pantalla. F5
> (`reiniciar()`) lo limpia también.

Tests nuevos: `tests/test_gui_facturacion_mensual.py` (14: foco tras
Crear, sincronización de CUIT con un Profesional, sincronización de
Relación con una PersonaFamilia, Profesional no intenta sincronizar
Relación —no tiene esa columna—, los tres filtros de Ingreso de datos
en sus tres casos, F5 los resetea, filtro de CUIT de Listado + F5 lo
resetea, split de botones Agregar/Editar de la base, Agregar a la base
captura Relación, Editar de la base sin persona elegida avisa sin
romper, Editar de la base actualiza y refresca el formulario).
pyflakes limpio. Captura de pantalla (Qt offscreen, creación real de
un registro) confirmando CUIT con guiones, foco de vuelta en el
buscador, y los botones/filtros nuevos.


## Facturación mensual: "Ingreso de datos" — filtro de período con selector, botones sin recortar, búsqueda de CUIT sin guión

Pedido explícito de la clienta, cuatro puntos sobre "Ingreso de datos":

> "Que el filtro por período sea con selector dentro de los periodos
> que ya están cargados en la tabla, simular al selector de
> 'Estadísticas varias' dentro de 'Estadísticas' por ejemplo."
>
> "Achicá un poco la fuente si se puedo, o sacale un poco de margen
> interno a los botones mejor si se puede para mantener el mismo
> tamaño, con el objetivo de que se vean y aparezcan las etiquetas de
> los mismos sin cortar."
>
> "En el cuadro de búsqueda por cuit de las dos solapas que se busque
> sin poner el guion, número de corrido. Hay un efecto visual raro al
> buscar que antes no lo hacía. Solo en la búsqueda que no haya que
> poner el guión, luego cuando se selecciona va con guión."
>
> "Al ingresar el cuit a la BD ahi si tiene que ser con el formato con
> guión."

**Filtro de período con selector:** `filtro_periodo`
(`_PanelIngresoDatos`, `app/gui/pantallas/facturacion_mensual.py`) pasa
de `QLineEdit` a `QComboBox` — a diferencia de `_opciones_periodo`
(`app/gui/pantallas/estadisticas.py`, el selector de "Estadísticas
varias" que la clienta puso de referencia), que arma un RANGO
CONTINUO desde el período más antiguo con datos hasta el actual
(rellenando huecos), acá alcanza con los períodos que de verdad tienen
algún registro cargado (`_repoblar_filtro_periodo`, nuevo — distinct de
`Fecha[:7]` sobre `self._registros`) — se ajusta al pedido literal
("dentro de los periodos que ya están cargados en la tabla"), sin
inventar meses sin ningún movimiento real. Se repuebla en cada
`actualizar()` (un registro nuevo puede sumar un período que todavía no
estaba en la lista) conservando la selección vigente si ese período
sigue estando; si no, cae a "Todos" (`_TODOS_LOS_PERIODOS`, mismo
sentinel que el resto de "Filtros que solo afectan la visualización").
F5 (`reiniciar()`) lo resetea a "Todos" igual que los otros dos
filtros.

**Botones "Agregar a la base"/"Editar de la base" sin recortar:**
confirmado con `QFontMetrics` antes de tocar nada que el padding
horizontal default de `botonSecundario` (16px por lado, `estilos.py`)
no dejaba margen real a la mitad del ancho normal del botón
(`_ANCHO_CAMPO // 2`, 120px) — el texto en negrita de "Editar de la
base" mide ~96px, exactamente el ancho disponible con ese padding,
cero margen. Se agrega `_ESTILO_BOTON_MEDIA_COLUMNA` (constante nueva,
`"QPushButton#botonSecundario { padding: 8px 6px; }"`) aplicado con
`setStyleSheet()` SOLO a esos dos botones puntuales — no a
`estilos.py`: no es un cambio de alcance general, el resto de los
botones del sistema sigue con el padding normal (confirmado: un
`setStyleSheet()` por instancia solo pisa la propiedad que redefine,
el resto de las reglas de `botonSecundario` — color, fondo, borde — se
siguen heredando de la hoja de estilos de la app). Confirmado con
capturas de pantalla (Qt offscreen) antes/después del cambio: las dos
etiquetas entran completas.

**Búsqueda de CUIT sin guión, selección con guión:** bug real
reportado por la clienta — desde que el CUIT se guarda con guiones
("XX-XXXXXXXX-X", ronda anterior), tipear los dígitos de corrido en
`habilitar_busqueda_profesional` (combo buscable compartido de todo el
sistema) dejaba de matchear en cuanto el tipeo cruzaba la posición del
guión real en el texto mostrado — el "efecto visual raro" descripto.
Investigado antes de tocar nada: el mecanismo de matching de ese
widget (`_normalizar()`/`_rango_resaltado()` en
`app/gui/widgets/selector_profesional.py`) depende de que `_normalizar`
preserve la longitud carácter a carácter del texto ORIGINAL (así
resalta en negrita la parte tipeada en el desplegable) — tocar esa
función para sacar los guiones hubiera roto esa correspondencia
posición a posición, en un widget compartido por todo el sistema y ya
muy ajustado. Se descarta tocar `selector_profesional.py` por
invasivo/riesgoso para un mecanismo transversal; el fix va en el
origen del texto, no en el buscador: `_opciones_busqueda`
(`facturacion_mensual.py`) arma la etiqueta de cada opción con el CUIT
SIN guiones (`cuit_sin_guiones`, helper ya existente del botón de
copiar al portapapeles) — "Lic. Ana Gómez - CUIT 27360706910" en vez de
"...27-36070691-0" — así que tipear los dígitos de corrido vuelve a
matchear sin importar dónde caería un guión. La precarga
(`_precargar_desde_busqueda`) sigue leyendo `origen["CUIT"]` directo de
la base, sin pasar por esta etiqueta — resuelve "luego cuando se
selecciona va con guión" sin ningún cambio adicional: el campo CUIT del
formulario sigue mostrando el valor real (con guiones) apenas se elige
una opción del buscador.

**CUIT en la BD con guión:** sin cambios — ya es el comportamiento
desde la ronda de "CUIT: se guarda con guiones" (`normalizar_cuit`
arma siempre "XX-XXXXXXXX-X" al guardar); este punto solo confirma que
la etiqueta de búsqueda sin guiones (arriba) es puramente visual/de
matching, no afecta en nada lo que se guarda ni lo que se sincroniza al
origen (`_sincronizar_datos_con_origen` sigue escribiendo el valor con
guiones tal cual quedó en `campo_cuit` tras `normalizar_cuit`).

Tests nuevos/actualizados: `tests/test_gui_facturacion_mensual.py` —
`test_agregar_a_base_crea_persona_y_la_deja_disponible_en_la_busqueda`
(etiqueta esperada ahora sin guiones),
`test_filtros_de_ingreso_de_datos_ocultan_filas_que_no_coinciden`/
`test_f5_en_ingreso_de_datos_resetea_los_filtros` (adaptados a la API
de `QComboBox` en vez de `QLineEdit`),
`test_filtro_de_periodo_solo_ofrece_los_periodos_ya_cargados` (nuevo,
confirma que solo aparecen los períodos con registros reales, más
recientes primero), `test_filtro_de_periodo_se_actualiza_al_crear_un_
registro_de_un_periodo_nuevo` (nuevo),
`test_buscador_muestra_cuit_sin_guiones_pero_precarga_con_guiones`
(nuevo, el caso central de este punto: busca "27360706910" en el
desplegable y confirma que `campo_cuit` queda en "27-36070691-0" tras
precargar). pyflakes limpio en `app/gui/pantallas/facturacion_
mensual.py` y el archivo de test. Captura de pantalla (Qt offscreen)
de "Ingreso de datos" confirmando el combo de período nuevo y los dos
botones sin recortar antes de cerrar la ronda. Suite de `test_gui_
facturacion_mensual.py`/`test_facturacion_mensual.py`: 85 passed;
`test_catalogos.py`/`test_gui_control_pagos.py`/`test_control_pagos.
py`/`test_profesionales.py`/`test_profesionales_negocio.py`/`test_
migraciones.py`/`test_validaciones.py`: 372 passed, 1 failed — el 1 es
el ya documentado de calibración de fuentes del sandbox
(`test_pantalla_profesionales_botones_quedan_a_la_mitad_del_alto_
default`), ajeno a esta ronda.


## Facturación mensual: "Ingreso de datos" — botones y filtros más compactos

Pedidos explícitos de la clienta sobre "Ingreso de datos":

> "Se siguen viendo apelmazados el contenido de los botones, para
> ganar lugar en la columna y que quede mas legible, los botones de
> 'Editar registro' y 'Eliminar registro' ponémelos a la par ocupando
> la mitad del ancho como los de 'Agregar a la base' y 'Editar de la
> base'."
>
> "Filtrar por CUIT que ocupe media columna también, y en la misma
> linea a la derecha reubicame al lado el filtro de Período."
>
> "Abajo de esos dos agregame un cuarto filtro por Cuenta receptora."
>
> "Con ese cambio rediseña el alto de los botones para que entren a lo
> largo de la columna aprovechando el alto de la pantalla."

`boton_guardar_edicion`("Editar registro")/`boton_eliminar`("Eliminar
registro") pasan a una fila `QHBoxLayout` a `_ANCHO_CAMPO // 2` cada
uno, con el mismo `_ESTILO_BOTON_MEDIA_COLUMNA` ya usado por "Agregar a
la base"/"Editar de la base" (medido con `QFontMetrics`: "Eliminar
registro" en negrita mide ~96px, igual que "Editar de la base" en la
ronda anterior — mismo problema, mismo fix). `filtro_cuit`/
`filtro_periodo` pasan de dos filas propias a una sola fila con dos
mini-columnas (título + campo) de `_ANCHO_CAMPO // 2` cada una; debajo,
`filtro_titular` nuevo (`QComboBox`, "Todos" + la `ListaEditable`
"CuentaReceptora" — mismo sentinel `_TODOS_LOS_TITULARES` que ya usa
el filtro análogo de "Listado por período") se suma a `_aplicar_
filtros`/`reiniciar()` (F5) junto a los otros tres.

`_ALTO_BOTON_INGRESO` (44px, contra 33px default de `botonPrimario`/
`botonSecundario`) se aplica a los cinco botones de acción (Agregar a
la base/Editar de la base/Crear/Editar registro/Eliminar registro) —
mismo criterio que `_ALTO_BOTON_BUSCAR` de Placas: el panel izquierdo
quedó con lugar de sobra al compactar filas, así que los botones suben
de alto para aprovecharlo en vez de dejar un hueco vacío al pie de la
columna.

Tests nuevos: `tests/test_gui_facturacion_mensual.py`
(`test_editar_y_eliminar_registro_quedan_a_la_misma_altura_mitad_y_
mitad`, `test_filtro_cuit_y_periodo_quedan_en_la_misma_fila_mitad_y_
mitad`, `test_filtro_titular_queda_debajo_de_cuit_y_periodo`, `test_
filtro_titular_oculta_filas_que_no_coinciden`). pyflakes limpio.
Captura de pantalla (Qt offscreen) confirmando el layout completo:
fila CUIT/Período, filtro de cuenta receptora debajo, y los dos pares
de botones a media columna sin recortarse. Suite de `test_gui_
facturacion_mensual.py`: 54 passed.


## Facturación mensual: catálogos nuevos "Empresas y comercios"/"Obras sociales y prepagas" y división de "Personas"

Pedidos explícitos de la clienta:

> "Quiero agregar un catálogo llamado 'Empresas y comercios' y otro
> que diga 'Obras sociales y prepagas' con el mismo diseño, campos y
> comportamientos que el de personas también."
>
> "Se agregan cuatro nuevas relaciones, 'Empresa vinculada', 'Comercio
> vinculado', 'Obra social vinculada a Celeste', 'Prepaga vinculada a
> Celeste'."
>
> "Me gustaría dividir el catalogo de personas en dos para que quede
> mas claro y prolijo el tema de la afectación y los listados. A donde
> quedan 'Marcelo' y 'Celeste' vamos a dejarlo como 'Personas de la
> familia', y adonde están los pacientes de Celeste otro catálogo que
> diga 'Pacientes de Celeste'. Si luego agregamos otro tipo de
> personas te lo planteo mas adelante."
>
> "En las solapas del formulario de Facturación, tiene que buscar en
> todas estas base de datos cuando arranco una búsqueda por nombre o
> CUIT."

**Decisión de diseño tomada sin preguntar** (investigando antes de
escribir nada nuevo, mismo criterio de siempre): las cuatro pantallas
("Personas de la familia"/"Pacientes de Celeste"/"Empresas y
comercios"/"Obras sociales y prepagas") comparten la MISMA tabla
`PersonaFamilia` — en vez de cuatro tablas separadas — discriminadas
por una columna nueva, `Categoria`. Encaja con el pedido explícito de
dejar la puerta abierta a "otro tipo de personas" más adelante (un
quinto catálogo sería una quinta `Categoria`, sin tocar esquema) y,
sobre todo, evita duplicar x4 TODA la lógica ya existente de
Facturación mensual/Control de pagos que opera sobre `PersonaFamilia`
(`IncluirListadoFacturacion`/`DisponibleParaAfectacion`/
`_opciones_busqueda`/`_opciones_persona_familia`, etc.) — con esto,
"buscar en todas estas base de datos" (el último pedido) queda resuelto
GRATIS: `_opciones_busqueda` ya listaba toda la tabla `PersonaFamilia`
sin filtrar por categoría, así que ya encontraba las cuatro sin
ningún cambio de código.

**Mecanismo genérico nuevo:** `PantallaCRUD.filtro_fijo` (`app/gui/
crud_generico.py`) — un `dict` opcional de columna→valor fijo que
`actualizar()` pasa a `self.repositorio.listar(**filtro_fijo)` (en vez
de listar TODA la tabla) y que `_nuevo()` fuerza en cada alta (`valores
= {**valores, **self.filtro_fijo}`, DESPUÉS de `al_guardar` pero antes
de `crear()`) — así cada pantalla solo ve/crea lo suyo, sin que la
clienta tenga que elegir la categoría a mano (no es un `Campo` del
formulario). Mecanismo genérico, no puntual de esta ronda: cualquier
catálogo futuro que necesite "varias pantallas, una tabla" puede
reusarlo igual.

`app/gui/pantallas/catalogos.py`: `pantalla_personas_familia` se
reescribe como `_pantalla_persona_familia(conn, *, categoria, titulo,
etiqueta_buscar, anidado=False)` (privada, arma los campos compartidos
+ `filtro_fijo={"Categoria": categoria}`) + cuatro funciones públicas
finitas (`pantalla_personas_de_la_familia`/`pantalla_pacientes_de_
celeste`/`pantalla_empresas_y_comercios`/`pantalla_obras_sociales_y_
prepagas`). `app/gui/pantallas/base_datos_personal.py` pasa de 3 a 6
solapas (se suman las cuatro, reemplazando la única "Personas" de
antes).

**Esquema y migración:** `PersonaFamilia.Categoria` (`TEXT NOT NULL
DEFAULT 'Personas de la familia'`, `_COLUMNAS_NUEVAS`) — toda fila YA
cargada antes de esta columna cae ahí por default. Migración nueva
`_clasificar_categoria_persona_familia` (`app/db/migraciones.py`)
reclasifica a "Pacientes de Celeste" cualquier fila con `Relacion =
'Paciente de Celeste'` (el único criterio real disponible para
distinguir una base YA en uso: "Marcelo"/"Celeste" no tienen ninguna
`Relacion` propia, son la familia en sí — quedan en "Personas de la
familia" por el default). Las cuatro `Relacion` nuevas
("Empresa vinculada"/"Comercio vinculado"/"Obra social vinculada a
Celeste"/"Prepaga vinculada a Celeste", `seed.py`) llegan solas a una
base ya sembrada vía el mecanismo genérico YA existente
(`_precargar_listas_control_pagos`, sin tocarlo) — no hizo falta
ninguna migración nueva para esa parte.

Tests nuevos: `tests/test_migraciones.py` (3: clasificación por
Relación, idempotencia, las cuatro relaciones nuevas en una base ya
sembrada — más el ajuste de dos tests preexistentes que asertaban el
conjunto exacto de valores de "RelacionFacturacionMensual", ahora con
4 más); `tests/test_catalogos.py` (renombrado `pantalla_personas_
familia` → `pantalla_personas_de_la_familia` en los 4 tests
existentes, mismas garantías); `tests/test_gui_base_datos_personal.py`
(6 solapas en vez de 3; cada catálogo solo ve y crea su propia
categoría — alta por las cuatro pantallas, confirma que no se mezclan
entre sí); `tests/test_gui_facturacion_mensual.py` (`test_buscador_
encuentra_personas_de_las_cuatro_categorias_de_persona_familia`, el
caso central del último pedido). pyflakes limpio en los siete archivos
tocados (`app/db/schema.sql`, `app/db/migraciones.py`, `app/db/
seed.py`, `app/gui/crud_generico.py`, `app/gui/pantallas/catalogos.py`,
`app/gui/pantallas/base_datos_personal.py`, `app/gui/widgets/campos_
facturacion_mensual.py` — comentario actualizado) + los cuatro archivos
de test. Captura de pantalla (Qt offscreen) confirmando las 6 solapas y
que "Personas de la familia" solo muestra a Marcelo, no a los otros
tres registros de prueba (Pacientes de Celeste/Empresas y comercios/
Obras sociales y prepagas). Suite completa relacionada: sin
regresiones nuevas más allá de los fallos ya documentados del sandbox/
contenedor.


## Facturación mensual: "Listado por período" — editar CUIT/Condición fiscal desde ahí

Pedido explícito de la clienta:

> "Me gustaría tener la posibilidad desde esa solapa también de editar
> CUIT y Condición Fiscal tanto de profesionales como de otras
> personas, agregame algo para tal fin, puede ser algún botón al lado
> de 'Exportar a PDF' o bien dentro de los mismos registros."

Se eligió "dentro de los mismos registros" (un sexto botón por fila,
"Editar CUIT/C.F.", columna `_COL_EDITAR_ORIGEN`) en vez de un botón
único al lado de "Exportar a PDF": esta tabla no tiene ningún concepto
de "fila seleccionada" (cada uno de los otros cinco botones ya actúa
sobre SU propia fila directamente), así que un botón único hubiera
necesitado inventar ese mecanismo desde cero — el patrón "un botón más
por fila" ya establecido encaja sin necesidad de eso. Siempre
habilitado (tiene sentido cargar un CUIT que todavía no existe, no
solo corregir uno ya cargado).

`editar_cuit_condicion_fiscal(conn, tipo, id_fila, *, cuit,
condicion_fiscal)` nueva (`app/negocio/facturacion_mensual.py`) —
despacha por `tipo` igual que `facturar`/`archivar`/`deshacer`: para
"manual" actualiza el/los `RegistroFacturacionMensual` directamente
(`id_fila` puede ser una lista si la fila está acumulada, `_acumular_
manuales` — se aplica a TODOS los movimientos agrupados); para "auto"
esos dos campos NO viven en `InstanciaFacturacionMensual` (se
resuelven en vivo contra el origen, `_fila_desde_instancia`), así que
resuelve `OrigenTipo`/`IdOrigen` de la instancia y edita ahí
directo (Profesional o PersonaFamilia, nunca es una lista: una
instancia es siempre una fila por sí misma). `_DialogoEditarCuitCondicionFiscal`
nuevo (`app/gui/pantallas/facturacion_mensual.py`, mismo patrón que
`_DialogoPersonaRapida`) precarga CUIT/Condición fiscal de la fila
tocada; `_editar_cuit_condicion_fiscal` en `_PanelListadoPorPeriodo`
abre el diálogo y, si se acepta, llama a la función de negocio y
refresca la tabla.

Tests nuevos: `tests/test_facturacion_mensual.py` (4: registro manual,
registro manual acumulado actualiza todos los ids agrupados, instancia
automática de Profesional edita al Profesional real, instancia
automática de PersonaFamilia edita a la PersonaFamilia real);
`tests/test_gui_facturacion_mensual.py` (2: el botón nuevo actualiza
una fila manual, el botón nuevo sobre una fila automática edita el
Profesional de origen). pyflakes limpio en los tres archivos tocados.
Captura de pantalla (Qt offscreen) confirmando el sexto botón por fila
sin romper el layout de los otros cinco. Suite de `test_facturacion_
mensual.py`/`test_gui_facturacion_mensual.py`: 96 passed.


## Facturación mensual: "Ingreso de datos"/"Listado por período" — ajuste de alto, retención de titular, refresco del buscador

Pedidos explícitos de la clienta, divididos en dos solapas:

> "Solapa 'Ingreso de datos': Reducí un poquito, un 15% o 20%, el alto
> de los 5 botones de la solapa sin cambiar la posición de los mismos
> como para que haya mas separación entre los elementos. Estirá un
> poco hacia la derecha el botón 'Crear' para que termine a la misma
> altura que el botón inferior 'Eliminar registro'. Si ganaste un poco
> de alto con estos cambios, dejá el alto de los filtros 'Filtrar por
> CUIT' y 'Filtrar por período' que los filtros 'Filtrar por nombre' y
> 'Filtrar por cuenta receptora'. Lo que sea que cambies, que el
> formulario no se tenga que escrolear por este cambio. Al igual que
> la fecha, una vez cargado un registro tiene que retener la última
> cuenta receptora para que quede precargada para la próxima carga que
> se haga. Cargué una Obra Social en la BD y recién la pude ver cuando
> sali y volví a entrar al sistema para que puede usar el concepto en
> el ingreso de datos. Lo mismo con una paciente de Celeste. No hace el
> cartel de alerta con el proceso exitoso cuando se carga desde ahi
> algo nuevo a la BD."
>
> "Solapa 'Listado por período': Agregar el filtro por nombre también.
> El orden de los filtros que quede como en la otra solapa, Nombre,
> CUIT, Período, Cuenta receptora y luego el botón de 'Exportar a
> PDF'."

**Alto de botones + alineación de "Crear":** `_ALTO_BOTON_INGRESO`
(`app/gui/pantallas/facturacion_mensual.py`) baja de 44 a 36px (18%,
dentro del rango pedido) para los cinco botones de acción (Agregar a
la base/Editar de la base/Crear/Editar registro/Eliminar registro),
SIN mover su posición — el espacio ganado se reparte como separación
extra (`_ESPACIADO_EXTRA_INGRESO`, 6px) después de cada grupo de
botones, no como un alto mayor de ningún otro control. Medido antes y
después con la geometría real renderizada (no en teoría): el alto
total usado por la columna bajó (no subió), así que no se introduce
ningún riesgo nuevo de scroll — confirma el pedido de "que el
formulario no se tenga que escrolear".

Investigado antes de tocar nada el desalineo de "Crear"/"Eliminar
registro": midiendo la geometría real, una fila `QHBoxLayout` anidada
(como la de "Editar registro"/"Eliminar registro") termina 20px más a
la derecha que un botón de `_ANCHO_CAMPO` agregado directo a la
columna — un test aislado de `QHBoxLayout().contentsMargins()`/
`spacing()` no explica ese corrimiento (da `(0,0,0,0)`/`-1`), así que
en vez de perseguir la causa raíz en el layout se aplicó el fix
literal que pidió la clienta: `boton_crear.setFixedWidth(_ANCHO_CAMPO +
20)`, estirándolo ese mismo desfasaje medido.

Confirmado por medición que los cuatro filtros (CUIT/Período/Nombre/
Cuenta receptora) YA tenían el mismo alto entre sí antes de este
cambio — el pedido se interpreta como una restricción a mantener
("lo que sea que cambies, dejalos iguales"), no como un bug a
corregir, y se confirma que sigue cumpliéndose después de achicar los
botones.

**Retener Titular cuenta receptora:** `_limpiar_formulario` ya no
limpia `combo_titular` después de "Crear" — mismo criterio ya
establecido para Fecha ("Vacaciones/Licencias..." y rondas de
Facturación mensual anteriores: ese campo tampoco se limpia, queda con
el último valor elegido para la carga siguiente).

**Refrescar el buscador sin reiniciar el programa:** bug real
reportado por la clienta — `combo_busqueda` (el desplegable de
"Buscar profesional o persona") se armaba una sola vez en el
constructor de `_PanelIngresoDatos`, así que una `PersonaFamilia`
nueva cargada desde "Base de datos" (otra pantalla) no aparecía ahí
hasta reiniciar TODO el sistema. Mismo bug y mismo fix ya aplicado
para Placas (`_cargar_combo_profesional_filtro`/`_cargar_combo_
profesional_imprimir`, llamadas desde `showEvent`): `_repoblar_
busqueda()` nueva reconstruye las opciones preservando la selección
vigente (comparación manual `itemData(i) == dato_actual`, no
`findData` — `QVariant` compara tuplas Python por identidad, no por
igualdad, mismo gap ya documentado para `_editar_de_base`), llamada
desde `showEvent` (al reingresar a la solapa) además de en el
constructor.

**Cartel de éxito al "Agregar a la base":** `_agregar_a_base()` sumaba
la persona nueva y repoblaba el buscador, pero nunca avisaba —
`QMessageBox.information(...)` agregado al final, mismo texto/
criterio que el resto del sistema.

**"Listado por período": filtro de Nombre + reordenar filtros:**
`filtro_nombre` nuevo (mismo criterio "solo afecta la visualización"
que el resto de los filtros de esta pantalla — `setRowHidden`, sin
distinguir mayúsculas/acentos) se suma a `_aplicar_filtros`/
`reiniciar()` junto a CUIT/Período/Titular. La fila de filtros se
reordena completa a Nombre, CUIT, Período, Titular cuenta receptora,
Exportar a PDF — mismo orden ya usado en "Ingreso de datos".

Tests nuevos: `tests/test_gui_facturacion_mensual.py` (9:
alto de los 5 botones + alineación Crear/Eliminar registro, los 4
filtros mantienen el mismo alto entre sí, Titular se mantiene después
de Crear, `showEvent` refresca el buscador con un registro agregado
desde otra pantalla, `showEvent` preserva la selección vigente,
"Agregar a la base" muestra el cartel de éxito, filtro de Nombre en
"Listado por período" oculta filas que no coinciden, F5 también
resetea ese filtro nuevo, orden de los 5 controles de filtro/exportar
en "Listado por período"). pyflakes limpio en los dos archivos
tocados. Capturas de pantalla (Qt offscreen) de las dos solapas
confirmando botones más bajos con separación visible, "Crear" alineado
con "Eliminar registro", y el orden de filtros nuevo en "Listado por
período". Suite de `test_gui_facturacion_mensual.py`/`test_
facturacion_mensual.py`/`test_pdf_facturacion_mensual.py`: 109 passed.

Pendiente de esta misma ronda, a confirmar con la clienta (ver pedido
sobre "Profesionales"/"Pacientes de Celeste" más abajo de este
mensaje): precargar `IncluirListadoFacturacion`/`PeriodoAListar`/
`ConceptoAFacturar` para todos los profesionales activos y todos los
Pacientes de Celeste ya cargados. La clienta mencionó "Adjunto DB para
hacer las correcciones", pero ningún archivo llegó adjunto a esta
sesión — mismo criterio de siempre (CUIT con guiones, Disponible para
afectación: toda migración de datos de este alcance se prueba contra
la base real de la clienta antes de darla por buena) — se le pide el
archivo antes de escribir esta migración.


## Facturación mensual: renombres, reorganización de solapas, "Facturas para emitir" rediseñada por completo

Respuesta de la clienta sobre el punto pendiente de la ronda anterior:

> "No vamos a poner a todos por defecto, desestimamos esos en principio
> quedan todos sin tildar... Por defecto, arrancamos con todos los
> períodos a facturar seteados en el período anterior, los check de
> todos los profesionales, pacientes, personas, empresas, etc de
> 'Incluir dentro del listado de facturación' deshabilitados, adjunto
> BD para que hagas los cambios."

**Migración** (`app/db/migraciones.py`, probada contra la base real
adjuntada antes de darla por buena): `_fijar_periodo_a_listar_anterior_
para_todos` pone `PeriodoAListar = 'Anterior'` en TODO Profesional y
TODA PersonaFamilia (sin importar categoría/estado), sin tocar
`IncluirListadoFacturacion` (queda en `0` para los 206 profesionales +
4 personas de la base real, confirmado antes de cerrar). Reemplaza por
completo a la migración pendiente de la ronda anterior (precargar
concepto/listado/período solo para "activos"/"Pacientes de Celeste"),
que queda descartada.

Pedido explícito de la clienta, varias pantallas en el mismo mensaje:

> "Solapa 'Vista rápida y configuración' de 'Espacio Ramos
> Consultorios': En el cuadro largo sacale las lineas blancas que
> separan las tres partes internas del contenido, al sacarlas bajá el
> contenido, y arriba ponele título al cuadro sobre fondo blanco como
> en los otros cuadros que diga 'Estadísticas económicas del mes'...
> Tendría que quedar el cuadro sin nececidad de escrolear."

`_armar_tarjeta_estadisticas_principales` (`app/gui/pantallas/
vista_rapida_espacio.py`) vuelve a usar `_tarjeta("Estadísticas
económicas del mes")` (con encabezado, como el resto de los 8
cuadritos) en vez de `_tarjeta_sin_titulo()` — una ronda anterior lo
había sacado justamente para no escrolear; el espacio que devuelve el
título se recupera sacando los dos `_separador_estadisticas()` entre
las 3 secciones internas. `_tarjeta_sin_titulo`/`_separador_
estadisticas` quedan sin uso en ningún lado — se eliminan (y la regla
QSS `separadorEstadisticas` de `estilos.py`) en vez de dejarlos como
código muerto. Confirmado con medición real (`QScrollArea.
verticalScrollBar().maximum()` da 0) y captura de pantalla que sigue
sin necesitar scroll.

> "Solapa 'Personas de la familia': Agregame una relación, 'Miembro de
> la familia' para poder asignarle a Celeste y a Marcelo, y al cargar
> en esa solapa que sea la unica relación seteada por defecto para
> evitar errores en el ingreso."
>
> "Solapa 'Empresas y comercios': Al cargar en esa solapa que sea
> 'Comercio vinculado' y 'Empresa vinculada' las únicas relaciones
> seteadas por defecto para evitar errores en el ingreso."
>
> "Solapa 'Obras sociales, prepagas y equipos terapéuticos' (Nuevo
> nombre): Al cargar en esa solapa que sea 'Comercio vinculado' y
> 'Empresa vinculada' las únicas relaciones seteadas por defecto para
> evitar errores en el ingreso."
>
> "Solapa 'Pacientes de Celeste': Al cargar en esa solapa que sea
> 'Pacientes de Celeste' la unica relación seteada por defecto para
> evitar errores en el ingreso."

El pedido sobre "Obras sociales, prepagas y equipos terapéuticos"
repetía literalmente el texto del pedido de "Empresas y comercios"
("Comercio vinculado"/"Empresa vinculada") — interpretado como un error
de tipeo (copiado de la pregunta anterior), no como lo pedido de
verdad: se usan en cambio las dos relaciones que ya existían para ESTE
catálogo desde que se creó ("Obra social vinculada a Celeste"/"Prepaga
vinculada a Celeste", ver la ronda "Nuevos catálogos..." — esas cuatro
relaciones se agregaron 1 a 1 para estos dos catálogos). Confirmado
contra la base real de la clienta: "Obra social vinculada a Celeste" ya
está en uso ahí, en la categoría "Obras sociales y prepagas" — ningún
registro usa "Comercio vinculado"/"Empresa vinculada" en esa categoría.
Catálogo renombrado (solo el título visible de la pantalla/solapa, la
`Categoria` interna en `PersonaFamilia` sigue "Obras sociales y
prepagas" — mismo criterio de siempre: cambia el texto, no la clave).

`_opciones_relacion_restringida(*valores)` nueva (`app/gui/pantallas/
catalogos.py`) — reemplaza, en `_pantalla_persona_familia`, el
`opciones_lista("RelacionFacturacionMensual")` compartido por uno
restringido a las relaciones que tienen sentido en cada pantalla
puntual. Con una sola opción (Personas de la familia/Pacientes de
Celeste), un alta nueva la deja sola y ya seleccionada sin código
extra: `_crear_entrada` de `crud_generico.py` no fija ningún valor
cuando `registro is None`, así que el combo cae solo en su primer (y
único) ítem — eso es "la única relación seteada por defecto". "Miembro
de la familia" (`ListasEditables`/`seed.py`) llega sola a una base ya
sembrada vía el mecanismo genérico YA existente (`_precargar_listas_
control_pagos`, que ya itera `LISTAS_EDITABLES["RelacionFacturacion
Mensual"]`) — no hizo falta ninguna migración nueva para insertarla
(evita a propósito el bug ya documentado de esa función: insertar
directo en `ListasEditables` durante el armado de una base NUEVA
rompería el sembrado de TODOS los demás tipos de lista). Migración
nueva `_agregar_relacion_miembro_de_la_familia` solo reclasifica
`PersonaFamilia.Relacion` para Marcelo/Celeste (categoría "Personas de
la familia" con un valor viejo, ej. "Profesional del espacio" en la
base real) — corre DESPUÉS de `_clasificar_categoria_persona_familia`
en el orden de `aplicar_migraciones`, así que un "Paciente de Celeste"
mal cargado en esa categoría ya se reclasificó de categoría antes de
llegar acá y no se pisa por error.

> "Solapa actual 'Ingreso de datos': Cambiale el nombre a la solapa,
> que diga 'Transferencias recibidas'. Dale el ancho del cuadro de
> filtro 'Filtrar por nombre' a los cuadros 'Filtrar por CUIT',
> 'Filtrar por período' y 'Filtrar por cuenta receptora', esos pocos
> pixeles que necesitás sacáselos a los altos de los 5 botones, empeza
> de arriba para abajo y andá subiendo los elementos. Tiene que quedar
> el formulario sin necesidad de escrolear."
>
> "Solapa 'Listado por período': Le cambiamos el nombre a 'Facturas
> para emitir', y la ponemos en primer lugar en el formulario."

`PantallaFacturacionMensual`: `panel_listado_periodo` se agrega PRIMERO
(`addTab(..., "Facturas para emitir")`), `panel_ingreso_datos` segundo
(`addTab(..., "Transferencias recibidas")`) — las variables Python se
dejan sin tocar, solo el texto visible y el orden. Filtros de
"Transferencias recibidas" (`_PanelIngresoDatos`): CUIT/Período dejan
de compartir una fila a media columna (fusión de una ronda anterior) y
pasan a una fila propia de ancho completo cada uno, igual que Nombre/
Cuenta receptora — `_ALTO_BOTON_INGRESO` baja de 36 a 30px para
recuperar el alto que suma esa fila nueva (medido contra la geometría
real: el margen quedó más cómodo que antes del cambio, confirmado sin
necesidad de scroll).

Siete pedidos más, todos sobre "Facturas para emitir":

> "El botón 'Editar CUIT/CF' cambialo a 'Editar', al presionarlo
> primero quiero que me habilite la posibilidad de editar cualquier
> dato, ya sea del registro en sí como lo que aplique a la base de
> datos. Para eso se ponen todos los campos a disposición para ser
> editados, Fecha, Nombre, CUIT, Condición Fiscal, Relación (si aplica
> posibilidad de cambios), Cuenta receptora, Importe."
>
> "Cambiamos el orden de los botones al final de cada registro.
> 'Editar' primero, 'Facturado' segundo, 'Archivar' tercero, Flecha
> Deshacer cuarto, '{ícono de copiar}CUIT' quinto, '{ícono de
> copiar}Concepto' sexto."
>
> "Dentro del cuadro de diálogo que abre al poner editar registro
> agregame un botón para subir un comprobante o factura, cuando lo hago
> levanta y borra un archivo de la ruta que selecciono y lo guarda en
> una nueva carpeta... dentro de 'Facturas emitidas', dentro de
> '{yyyy}', dentro de '{yyyy-mm}'."
>
> "Agregame un botón al lado de 'Exportar a PDF' para duplicar un
> registro seleccionado que diga 'Duplicar registro' por si tengo que
> hacer mas de una factura... Cuando duplico me genera la linea y me
> ofrecer cargar los datos necesarios para completar el registro."
>
> "Agregame un check al lado... 'Mostrar registros anteriores' — Si
> está seleccionado, muestra los registros anteriores al período
> seleccionado; si no esta seleccionado solo muestra desde el período
> seleccionado en adelante."
>
> "Quiero que un registro que esté facturado o archivado se pueda
> revertir... con la flecha deshacer."
>
> "Quiero que los conceptos cargados en las fichas... estén siempre
> disponibles en el botón mas allá de que esté el check seleccionado o
> no de 'Incluir dentro del listado de facturación'."

**"Editar" con todos los campos:** qué campos quedan HABILITADOS (los
demás se ven pero no se pueden tocar) depende del tipo de fila — nueva
`campos_editables_facturacion(fila)` (`app/negocio/facturacion_
mensual.py`): manual de un único movimiento → los siete; manual
ACUMULADA (`_acumular_manuales`, varios movimientos del mismo CUIT/
Estado) → Fecha/Titular/Importe no tienen un único valor real (el
acumulado ya muestra fecha más reciente/titular "(varios)"/importe
sumado), solo Nombre/CUIT/Condición fiscal/Relación, aplicados a TODOS
los ids agrupados; auto (`InstanciaFacturacionMensual`, nunca una
transferencia real) → Fecha/Titular/Importe no existen en absoluto,
CUIT/Condición fiscal siempre aplican (escriben al origen real),
Nombre/Relación SOLO si el origen es una PersonaFamilia (un Profesional
no tiene Relación propia —fija, "Profesional del espacio"— ni un único
Nombre editable —se arma de tres campos de su ficha—, "si aplica
posibilidad de cambios" literal del pedido). `FilaFacturacion` suma
`origen_tipo` (`None` para manual, "Profesional"/"PersonaFamilia" para
auto) para que esta función no tenga que inferirlo de texto. Reemplaza
a la vieja `editar_cuit_condicion_fiscal` con `editar_registro_
facturacion(conn, tipo, id_fila, cambios: dict)`, genérica sobre
cualquier subconjunto de campos (`_DialogoEditarRegistroFacturacion`,
antes `_DialogoEditarCuitCondicionFiscal`, nuevo en `app/gui/pantallas/
facturacion_mensual.py`).

**Botón "Subir comprobante o factura":** `carpeta_facturas_emitidas`/
`ruta_factura_emitida`/`subir_factura_emitida` nuevas (`app/negocio/
archivos_generados.py`) — mismo patrón que Comprobantes de pago
(mueve y borra el origen) pero UN único archivo por fila (mismo
criterio que Factura maestra: subir uno nuevo reemplaza al anterior),
identificado por Nombre+CUIT (no hay "Afectación" acá). `periodo_fila`
(pasado al diálogo) es el período REAL de la fila tocada: su propia
Fecha para una manual, el período que esté mirando la pantalla para
una automática (que no tiene Fecha propia).

**"Duplicar registro" + "Mostrar registros anteriores":** la tabla de
"Facturas para emitir" no tenía ningún concepto de "fila seleccionada"
hasta ahora (cada botón ya actuaba sobre SU propia fila) — se suma
selección de fila completa (`SelectRows`/`SingleSelection`, "al
seleccionar algo de la tabla aplica... al registro entero"). "Duplicar
registro" (al lado de "Exportar a PDF") solo se habilita para una fila
MANUAL de un único movimiento (nunca una instancia automática, que no
tiene ningún registro propio; nunca una fila acumulada, sin un único
movimiento al que apuntar) — `duplicar_registro_manual` copia los
siete campos a un registro nuevo en "Pendiente", y la pantalla abre
"Editar" de inmediato sobre esa fila nueva. **Bug real encontrado al
escribir el test**: la fila recién duplicada comparte CUIT/Estado con
la original, así que `listar_facturacion` la acumularía con ella en
una sola fila ANTES de que la clienta llegue a completarla — `editar`
sobre esa fila acumulada le sacaría la posibilidad de tocar Fecha/
Importe/Titular justo cuando más falta hace (un pago parcial necesita
un Importe distinto). Fix: `fila_facturacion_manual(conn, id_registro)`
nueva arma la `FilaFacturacion` de la recién duplicada SIN pasar por
`_acumular_manuales`, así "Editar" la trata siempre como un único
movimiento con los siete campos habilitados.

"Mostrar registros anteriores" (check, default destildado, al lado de
"Duplicar registro"): `listar_facturacion` suma `incluir_anteriores:
bool = False` — destildado, sigue mostrando solo el período
seleccionado (como siempre); tildado, suma las filas MANUALES de
cualquier período ANTERIOR (`Fecha[:7] < periodo`) — solo manuales, una
instancia automática está atada 1:1 a su propio período por diseño
(`UNIQUE (OrigenTipo, IdOrigen, Periodo)`) y no tiene sentido "traer"
instancias de otro período. F5 lo resetea a destildado, igual que el
resto de los filtros de esta solapa.

**Deshacer desde Facturado/Archivado:** ya era el comportamiento
(`deshacer` escribe `Estado='Pendiente'` sin mirar el estado previo,
y el botón ya se habilitaba con `fila.estado != "Pendiente"`) — sin
cambios de código, se suma un test parametrizado (manual/auto ×
facturado/archivado) que lo confirma explícitamente, ya que el test
existente que sugería cubrir esto (`test_facturar_archivar_deshacer_
instancia_automatica`) en realidad nunca llamaba a `deshacer`.

**Concepto siempre disponible, sin importar el check:** hasta esta
ronda, "Concepto" (botón de copiar) solo existía para una fila
AUTOMÁTICA (`concepto_a_facturar` quedaba en `None` para toda fila
manual) — y una instancia automática solo se genera con el check
tildado, así que con el check destildado (el estado de TODOS después
de esta migración) el botón nunca tenía nada que copiar para nadie.
`_concepto_desde_origen_por_cuit(conn, cuit, periodo)` nueva resuelve
el concepto de una fila MANUAL buscando por CUIT contra Profesional/
PersonaFamilia (sin mirar `IncluirListadoFacturacion`, que solo
gobierna si se genera la instancia automática, no si el concepto en sí
existe en la ficha) — se aplica tanto a una fila manual simple como a
una acumulada (usa el CUIT/Fecha del movimiento más reciente del
grupo).

Tests nuevos: `tests/test_facturacion_mensual.py` (24: `campos_
editables_facturacion` en sus cuatro casos, `editar_registro_
facturacion` reescrito para los cuatro casos de `editar_cuit_
condicion_fiscal` + Nombre/Relación de una PersonaFamilia,
`duplicar_registro_manual`, `fila_facturacion_manual` no se acumula,
`listar_facturacion` con `incluir_anteriores` en sus tres casos,
Concepto disponible para una fila manual con y sin match de CUIT,
deshacer parametrizado facturado/archivado × manual/auto);
`tests/test_gui_facturacion_mensual.py` (23: tabs renombradas/
reordenadas con sus 8 tests de geometría reubicados a la solapa
correcta, filtros de "Transferencias recibidas" apilados al mismo
ancho, botones de fila en el orden pedido, diálogo "Editar" habilita/
deshabilita por tipo de fila, "Subir comprobante o factura" mueve el
archivo, check "Mostrar registros anteriores" en sus tres casos,
selección de fila habilita "Duplicar registro" solo para manual
simple, duplicar abre "Editar" y persiste el valor cargado);
`tests/test_gui_vista_rapida_espacio.py` (2: título nuevo, sin
separadores); `tests/test_catalogos.py` (4: relación restringida por
catálogo); `tests/test_archivos_generados.py` (4: carpeta/subir/leer
factura emitida); `tests/test_migraciones.py` (3: PeriodoAListar para
todos sin tocar el check, set de relaciones actualizado en dos tests
existentes); `tests/test_gui_base_datos_personal.py` (1: nombre de
solapa actualizado). pyflakes limpio en los nueve archivos de `app/`
tocados y los siete de `tests/`. Migración de `PeriodoAListar` + la
reclasificación de "Miembro de la familia" probadas contra una copia
de la base real de la clienta (206 profesionales, 4 personas) antes de
darlas por buenas. Capturas de pantalla (Qt offscreen) de "Facturas
para emitir"/"Transferencias recibidas" y de la tarjeta de
Estadísticas económicas confirmando todo lo de arriba visualmente
antes de cerrar la ronda.


## Facturación mensual: tooltip de celda completa, acumulado al re-facturar, categoría al agregar a la base

Pedidos explícitos de la clienta, adjuntando una BD real con el caso
puntual del tercer punto:

> "Solapa 'Facturas para emitir': En la tabla quedaron muy angostas
> muchas columnas por la cantidad de botones que hay, sin modificar
> nada de eso quería saber si se puede agregar un cuadro flotante
> cuando el cursor pasa arriba de una celda como para muestre el
> contenido completo de dicha celda, algo parecido a los comentarios
> que se pueden agregar a las planillas de excel. La parte que mas me
> interesa es la del nombre completo, pero ya que está que se aplique a
> todas las celdas que están en dicha tabla."
>
> "Si se carga una transferencia a un cuit que ya está marcado como
> facturado o archivo dentro del período del movimiento, ahi tiene que
> generar otro concepto para facturar esa diferencia en el caso de que
> el cuit esté marcado para acumular los montos. En el caso de que esté
> se cargue ese concepto y yo había marcado como facturado o archivado
> antes a ese cuit, deshago la acción, el monto viejo ahi si lo tiene
> que acumular con el nuevo que se ingresó."
>
> "Solapa 'Transferencias recibidas': Cuando se carga un registro que
> vuelva al campo 'Buscar profesional o persona (por CUIT o nombre)' y
> que ese campo si esté en blanco en ese momento."
>
> "Lo que yo estoy cargando como 'Pacientes de Celeste' tiene que ir al
> catálogo 'Pacientes de Celeste' y no a 'Personas de la familia',
> adjunto BD, tengo a Natalia, Viviana y Noelia... en el catálogo
> 'Personas de la familia' que tendrían que haber ido a 'Pacientes de
> Celeste'. Si se puede corregir los existentes, estos registros mas
> catalogados, ya sea con el código mismo o con la BD."

**Tooltip de celda completa** ("Facturas para emitir"): el loop YA
existente en `_PanelListadoPorPeriodo.actualizar()` que recorre
`_COL_FECHA.._COL_ESTADO` (las ocho columnas de datos, sin tocar las
seis de botones — esas ya se dimensionan a su propio texto fijo, nunca
truncan nada) para pintar fondo/texto según Estado suma una línea más:
`item.setToolTip(item.text())` — sin crear ningún mecanismo nuevo ni
tocar un solo ancho de columna. Cubre las ocho columnas de una sola
vez (no solo "Nombre completo", la de más interés, sino todas, pedido
explícito).

**Re-facturar un CUIT ya facturado/archivado, y deshacer**: investigado
antes de escribir código — `_acumular_manuales` (ver más arriba, "ME1
Control de pagos"/"Facturación mensual: Condición fiscal, orden de
tablas y acumulado por CUIT") agrupa por `(CUIT, Estado)`, no solo por
CUIT, desde la ronda en que se implementó el acumulado. Confirmado con
un script aislado contra una base de prueba: una transferencia nueva
(Pendiente) de un CUIT que ya tiene un movimiento Facturado/Archivado
cae en un grupo `(CUIT, "Pendiente")` DISTINTO del grupo `(CUIT,
"Facturado")`/`(CUIT, "Archivado")` — aparece sola, con el importe
nuevo, sin mezclarse con el ya procesado ("genera otro concepto para
facturar esa diferencia", resuelto). Al "deshacer" el movimiento viejo
(vuelve a Pendiente), la siguiente lectura de `listar_facturacion` los
agrupa de nuevo, esta vez los dos bajo `(CUIT, "Pendiente")`, sumando
los importes ("el monto viejo ahi si lo tiene que acumular con el
nuevo", resuelto). **Los dos puntos ya eran el comportamiento
existente, sin ningún cambio de código** — se suman tests nuevos que lo
confirman explícitamente (mismo criterio que "Confirmar Deshacer
funciona desde Facturado y Archivado", ronda anterior).

**Categoría al "Agregar a la base"/"Editar de la base"**: bug real
confirmado contra la BD adjuntada — `_DialogoPersonaRapida.guardar()`
nunca seteaba `Categoria` en la `PersonaFamilia` nueva (o editada),
así que quedaba siempre en el default de esquema "Personas de la
familia" sin importar qué Relación se haya elegido en ese mismo
diálogo (ej. "Paciente de Celeste"). `categoria_desde_relacion`
(`app/negocio/facturacion_mensual.py`, nueva, pública — también la usa
`app/db/migraciones.py`) deriva la `Categoria` correcta a partir de la
Relación elegida, con el mismo mapeo que ya rige los catálogos
restringidos (`_pantalla_persona_familia`,
`app/gui/pantallas/catalogos.py`): "Paciente de Celeste" → "Pacientes
de Celeste"; "Empresa vinculada"/"Comercio vinculado" → "Empresas y
comercios"; "Obra social vinculada a Celeste"/"Prepaga vinculada a
Celeste" → "Obras sociales y prepagas"; cualquier otro valor
("Miembro de la familia" incluido, o vacío) cae al default "Personas
de la familia". Se aplica tanto al crear como al editar — un "Editar
de la base" sobre un registro ya mal categorizado lo recategoriza de
rebote al guardar, sin pedir nada extra.

**Corregir los tres registros reales** (Natalia Anastasia Zebracky,
Viviana Graciela Foresi, Noelia Vanea Bagnato — `IdPersonaFamilia`
6/7/8 en la BD adjuntada): investigado antes de escribir ninguna
migración nueva — `_clasificar_categoria_persona_familia` (ya existe
desde la ronda de "dividir el catálogo de Personas", corre en CADA
arranque) YA reclasifica cualquier fila con `Relacion = 'Paciente de
Celeste'` que siga en `Categoria = 'Personas de la familia'`.
Confirmado corriendo `aplicar_migraciones` a mano contra una copia de
la BD real adjuntada: los tres quedan en "Pacientes de Celeste" sin
ningún cambio de código — la razón por la que seguían mal
categorizados en el archivo que mandó la clienta es que `PeriodoAListar`
de los tres está en `NULL` (no "Anterior", a diferencia del resto de
los registros ya migrados), lo que indica que se cargaron DESPUÉS de
la última vez que el sistema arrancó con la migración puesta —
probablemente los cargó, y exportó/mandó la BD, sin haber cerrado y
reabierto el sistema en el medio. **No hizo falta ninguna migración
nueva para estos tres registros**: van a quedar bien categorizados
solos la próxima vez que la clienta abra el sistema actualizado.

Se generaliza igual `_clasificar_categoria_persona_familia` (antes
solo cubría "Paciente de Celeste") a las cuatro Relaciones de
`CATEGORIAS_POR_RELACION`, usando el mismo mapeo — esto no lo pedía la
clienta directamente, pero cierra un bug latente real encontrado al
investigar: `_agregar_relacion_miembro_de_la_familia` (corre
DESPUÉS, mismo `aplicar_migraciones`) pisa `Relacion = 'Miembro de la
familia'` en CUALQUIER fila que siga viendo `Categoria = 'Personas de
la familia'` en ese momento — antes de esta ronda, una PersonaFamilia
cargada (desde una versión vieja del diálogo, o directo en la base)
con, por ejemplo, Relacion='Empresa vinculada' se hubiera quedado para
siempre en 'Personas de la familia' (sin ninguna migración que la
sacara de ahí) y, encima, la próxima migración le hubiera borrado esa
Relación real pisándola por 'Miembro de la familia'. Generalizar la
clasificación PRIMERO (mismo orden de siempre: corre antes que la de
"Miembro de la familia") cierra el hueco para las cuatro Relaciones,
no solo una.

Tests nuevos: `tests/test_facturacion_mensual.py` (acumulado con
reingreso a un CUIT ya Facturado/Archivado en sus dos destinos,
reacumulado tras deshacer en sus dos destinos, seis tests de
`categoria_desde_relacion` cubriendo las cuatro Relaciones + default);
`tests/test_gui_facturacion_mensual.py` (tooltip en las ocho columnas
de datos de "Facturas para emitir", combo_busqueda vuelve a
"(elegir de la base)" tras Crear, "Agregar a la base" categoriza según
la Relación elegida en los seis casos, "Editar de la base"
recategoriza al corregir la Relación de un registro ya mal
categorizado); `tests/test_migraciones.py` (clasificación de las otras
tres categorías por Relación, y que `_agregar_relacion_miembro_de_la_
familia` ya no pisa la Relación de una fila recién reclasificada).
pyflakes limpio en los seis archivos tocados (`app/db/migraciones.py`,
`app/gui/pantallas/facturacion_mensual.py`, `app/negocio/facturacion_
mensual.py`, los tres archivos de test). Migración probada contra una
copia de la BD real adjuntada por la clienta (confirmando que los tres
registros reales quedan bien categorizados) antes de darla por buena.
Capturas de pantalla (Qt offscreen) de las dos solapas confirmando el
tooltip con el texto completo y el buscador en blanco tras crear un
registro.


## Facturación mensual: renombre de catálogo, concepto/período por defecto parejos, diálogos sin scroll, tablas ordenables

Pedidos explícitos de la clienta, adjuntando otra BD real:

> "Solapa catálogo 'Personas de la familia': Cambiale el nombre a
> 'Familia y personas relacionadas'. Agregar una relación, 'Persona
> vinculada con la familia', aplica a este catálogo unicamente."
>
> "Solapas 'Profesionales' y catálogos de personas en general: Los
> conceptos a facturar en todos los profesionales del sistema, los que
> ya están y los que se van a agregar, tienen que tener el siguiente
> texto: 'Servicios período {mm-yyyy}'. Para los pacientes de Celeste
> 'Servicios período {mm-yyyy}'. El check de 'Incluir dentro del
> listado de facturación' tiene que estar desltidado para todas las
> personas. El período a listar por defecto tiene que ser el anterior
> para todas las personas... Luego obviamente voy haciendo los cambios
> puntuales caso por caso, pero la regla general tienen que ser estas
> que te estoy detallando."
>
> "Catálogos del Formulario 'Base de datos' sección 'Módulo personal y
> familiar': Ampliar los cuadros de diálogo para que salgan enteros sin
> necesidad de escrolear... como por ejemplo el de 'Obras sociales,
> prepagas y equipos terapéuticos'."
>
> "Solapa 'Transferencias recibidas': Si ingreso un concepto con un
> filtro activo, al terminar de ingresarlo quiero que resetee a su
> estado original a todos los filtros en los cuales había seleccionado
> algo. Al pinchar en la tabla que sea ordenable y con F5 que devuelva
> todo a su estado original."
>
> "Solapa 'Facturas para emitir': Al pinchar en la tabla que sea
> ordenable y con F5 que devuelva todo a su estado original."
>
> "Casos testigos para revisar en el formulario de facturación: Laura
> Garrido acumula $173.000... pero tiene transferencias por un total
> de $273.000... Micaela Casagrande acumula $52.780... pero tiene
> transferencias por un total de $95.004... Abril Rodriguez y Vanina
> Orsino tienen dos y tres transferencias cada una... pero en esos
> casos acumula bien el importe."

**Catálogo renombrado + relación nueva exclusiva**: `pantalla_personas_
de_la_familia` (`app/gui/pantallas/catalogos.py`) cambia `titulo` a
"Familia y personas relacionadas" (solo texto visible — la `Categoria`
interna en `PersonaFamilia` sigue "Personas de la familia", mismo
criterio de siempre) y suma "Persona vinculada con la familia" a sus
`relaciones=(...)` restringidas, junto a "Miembro de la familia" (que
sigue siendo la que cae por default en un alta nueva — `_opciones_
relacion_restringida` preserva el orden pasado). El literal de la
etiqueta de la solapa en `base_datos_personal.py` (`addTab(...)`, no
deriva de `titulo`) se actualiza por separado. La relación nueva se
suma a `seed.py` (`LISTAS_EDITABLES["RelacionFacturacionMensual"]`) —
mismo mecanismo genérico ya existente (`_precargar_listas_control_
pagos`) que la sincroniza a una base ya sembrada, sin ninguna migración
nueva.

**Concepto/Incluir listado/Período a listar parejos para todos**:
`CONCEPTO_A_FACTURAR_DEFAULT = "Servicios período {mm-yyyy}"`
(`app/negocio/facturacion_mensual.py`, constante compartida) pasa a ser
el DEFAULT de esquema de `Profesional.ConceptoAFacturar`/
`PersonaFamilia.ConceptoAFacturar` (`schema.sql`, cubre "los que se van
a agregar") y `PeriodoAListar` pasa a tener default `'Anterior'` en el
mismo esquema (antes solo se fijaba por migración, nunca en una fila
nueva creada después). `IncluirListadoFacturacion` ya tenía default `0`
desde siempre — confirmado contra la BD real adjuntada que sigue en
`0` para los 206 profesionales + 18 personas, sin necesitar ninguna
migración nueva.

Para los YA cargados, migración nueva `_fijar_concepto_a_facturar_
default_para_todos` (`app/db/migraciones.py`) fuerza el texto parejo
sin importar el valor actual (confirmado contra la BD real: pisa
incluso un "Hola a todos" de prueba que tenía un profesional). **A
diferencia de `_fijar_periodo_a_listar_anterior_para_todos`** (que se
re-aplica sin problema en cada arranque, porque todavía nadie pidió
variar `PeriodoAListar` por fila), esta migración corre **UNA SOLA
VEZ**: la clienta documentó explícitamente que de acá en más va a
personalizar el concepto caso por caso, y esa personalización tiene
que sobrevivir a que cierre y vuelva a abrir el sistema — un `UPDATE`
incondicional en cada arranque se la pisaría de vuelta la próxima vez.
Se gatilla con un flag nuevo, `Configuracion.ConceptoAFacturarInicializado`
(booleano, mismo patrón de "marca de una sola vez" que ya usan otras
columnas singleton de `Configuracion`) — confirmado con un script que
simula dos arranques seguidos: el primero carga el texto parejo, una
personalización hecha a mano entre medio sobrevive intacta al segundo.

**Diálogos de catálogo sin necesidad de escrolear**: `_DialogoRegistro`
(`app/gui/crud_generico.py`) calculaba el alto con `60 + 40 *
len(campos)` (techo fijo 640px) — una estimación pareja por campo que
no contaba filas extra (ej. la del botón de variables de "Concepto a
facturar") ni que cada tipo de campo mide distinto. Mismo criterio que
ya tenía el ancho (`formulario.sizeHint().width()`): ahora el alto se
calcula contra `formulario.sizeHint().height()` real + el alto de los
botones, con techo en el alto DISPONIBLE DE LA PANTALLA (`QGuiApplication.
primaryScreen()`, ya resuelto antes para la posición) en vez de un
número fijo — un catálogo con muchos campos (ej. "Obras sociales,
prepagas y equipos terapéuticos", 11 campos) ya no queda cortado adentro
del `QScrollArea` que ya existía.

**"Transferencias recibidas"/"Facturas para emitir": tablas
ordenables, F5 resetea todo**: `self.tabla.setSortingEnabled(True)` en
las dos tablas — Qt resuelve solo el click-para-ordenar en el
encabezado, sin conectar nada a mano. Apagado/prendido alrededor del
repoblado de `actualizar()` (patrón estándar de Qt: si queda prendido
mientras se puebla fila por fila, reordena a mitad de carga y mezcla
columnas de filas todavía incompletas). **Bug evitado a propósito**: con
la tabla ordenada por click, la posición VISUAL de una fila ya no
coincide con su posición en `self._registros`/`self._filas` —
`_seleccionar_fila`/`_al_cambiar_seleccion`/`_aplicar_filtros` (las
tres funciones que antes asumían esa correspondencia 1 a 1) se
corrigen para resolver cada fila por un índice ORIGINAL guardado como
`Qt.ItemDataRole.UserRole` en la celda de Fecha al poblar, en vez de
por la posición de la fila en la tabla. Confirmado con un script
aislado que los `QPushButton` por fila de "Facturas para emitir"
(`setCellWidget`, seis columnas) sí siguen a su fila bajo el
`sortItems()`/`setSortingEnabled` nativo de esta versión de PySide6 —
sin eso confirmado, un botón podría terminar actuando sobre la fila
visual equivocada después de ordenar (los botones en sí ya estaban a
salvo: `_armar_botones_fila` los arma con una clausura sobre la propia
`FilaFacturacion`, no sobre un índice).

F5 (`reiniciar()`) de las dos solapas suma `self.tabla.horizontalHeader
().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)` antes de
repoblar — confirmado con un script aislado que, sin esto, Qt
"recuerda" la columna ordenada entre un repoblado y el siguiente
(`setSortingEnabled(False)`→`True` con el indicador todavía puesto
vuelve a ordenar solo); con el indicador en -1, el repoblado siguiente
queda en el orden natural (`clave_orden_facturacion`) sin que nada lo
pise.

**"Transferencias recibidas": filtros se resetean tras Crear**: además
del buscador (ya resuelto en la ronda anterior), ahora `_crear()`
también limpia los cuatro filtros de visualización (Nombre/CUIT/
Período/Cuenta receptora) — nuevo helper compartido `_resetear_
filtros()`, reusado también por `reiniciar()` (F5) para no duplicar
las cuatro líneas.

**Casos testigo (Laura Garrido/Micaela Casagrande/Abril Rodriguez/
Vanina Orsino)**: investigado antes de tocar nada — armado un script
aislado que llama a `listar_facturacion` contra una COPIA de la BD
real adjuntada, con el período real de sus movimientos (2026-11): los
cuatro casos YA suman correctamente ($273.000/$95.004/$160.377/
$14.107, exactamente los montos totales que dio la clienta) con el
código tal cual estaba, sin ningún cambio. `_acumular_manuales` agrupa
por `(CUIT, Estado)` desde la ronda en que se implementó el acumulado
— los cuatro casos tienen el mismo CUIT y mismo Estado ("Pendiente")
en sus dos/tres movimientos, así que se suman sin problema. **No se
encontró ningún bug que reproducir** — se agrega un test de regresión
permanente con los mismos montos reales (`test_casos_testigo_
acumulado_contra_bd_real`) como resguardo contra que esto se rompa en
el futuro, y se le informa a la clienta que lo más probable es que
haya visto esto en una versión anterior del sistema, antes de que
llegaran las correcciones de rondas previas.

Tests nuevos: `tests/test_facturacion_mensual.py` (acumulado con los
montos reales de los cuatro casos testigo); `tests/test_gui_
facturacion_mensual.py` (combo de Relación con las dos opciones de
"Familia y personas relacionadas", ordenar por encabezado + selección
correcta tras ordenar + F5 resetea el orden, en las dos solapas;
filtros se resetean tras Crear); `tests/test_crud_generico.py`
(diálogo con muchos campos no necesita escrolear); `tests/test_
migraciones.py` (relación nueva en base ya sembrada, concepto parejo
para todos incluyendo uno con valor previo, no pisa una personalización
posterior, sin tabla Configuracion no rompe); `tests/test_catalogos.py`/
`tests/test_gui_base_datos_personal.py` (literales actualizados al
catálogo renombrado). pyflakes limpio en los nueve archivos de `app/`
tocados y los seis de `tests/`. Migración de concepto a facturar
probada contra una copia de la BD real adjuntada antes de darla por
buena. Capturas de pantalla (Qt offscreen) del catálogo renombrado con
las dos relaciones y del diálogo de "Obras sociales..." entero sin
scroll. Suite completa: sin regresiones nuevas más allá de los fallos
ya documentados del sandbox/contenedor.


## Hotfix: "Facturas para emitir"/"Transferencias recibidas" no se refrescaban al reingresar sin reiniciar el sistema

Bug real reportado por la clienta, con capturas de pantalla del caso
exacto:

> "Ahi me di cuenta de que si cerraba el sistema y lo volvía abrir
> actualizaba lo de Garrido al menos. Se podría corregir esto para que
> se refresque la info a medida de que se carga?"

El caso: Laura Garrido tenía $173.000 ya acumulados en "Facturas para
emitir"; cargó una segunda transferencia de $100.000 desde
"Transferencias recibidas" y, al pasar a "Facturas para emitir" SIN
cerrar y reabrir el sistema entero, el acumulado seguía mostrando
$173.000 — recién se veían los $273.000 correctos después de
reiniciar.

Investigado: `_PanelListadoPorPeriodo.showEvent` (ronda anterior, "tabla
ordenable") solo ponía el foco en `combo_periodo`, nunca llamaba a
`actualizar()` — reingresar a la solapa no volvía a consultar la base,
así que la tabla quedaba con lo que tenía desde la última vez que se
había llamado a `actualizar()` (al construirse la pantalla, o al tocar
un filtro). Mismo gap, exacto, en el sentido inverso:
`_PanelIngresoDatos.showEvent` solo llamaba a `_repoblar_busqueda()`
(repuebla el combo de búsqueda) sin refrescar la TABLA de registros —
un "Facturado"/"Archivar"/"Editar" hecho desde "Facturas para emitir"
tampoco se veía reflejado en "Transferencias recibidas" al volver ahí.

**Fix:** las dos `showEvent` pasan a llamar a `self.actualizar()`
completo (que para "Ingreso de datos" ya incluye `_repoblar_busqueda()`
internamente, así que no hace falta llamarla aparte) — mismo criterio
ya establecido en CLAUDE.md ("F5... reinicia desde cero, distinto de
showEvent"): `actualizar()` es exactamente el refresco NO destructivo
que corresponde acá (preserva filtros, selección de fila, orden de
tabla ya aplicado — a diferencia de F5/`reiniciar()`, que sí resetea
todo eso), así que llamarlo desde `showEvent` no pierde nada que el
operador ya haya elegido al reingresar a la solapa.

Tests nuevos: `tests/test_gui_facturacion_mensual.py`
(`test_reingresar_a_facturas_para_emitir_refresca_el_acumulado`, el
caso real exacto de Laura Garrido —$173.000 → $273.000 al reingresar
sin reiniciar—; `test_reingresar_a_ingreso_de_datos_refresca_la_tabla_
de_registros`, mismo bug en el sentido inverso, facturar desde la otra
solapa se refleja al volver). pyflakes limpio. Confirmado además con un
script aislado fuera de pytest, reproduciendo el caso real paso a paso.
Suite de `test_gui_facturacion_mensual.py`: 88 passed.


## Ronda nueva (BD adjuntada + PDF modelo "IT Expert SRL"): tres ajustes rápidos ya cerrados

Pedido explícito de la clienta, un solo mensaje largo con varios pedidos
grandes (BD real + PDF de referencia adjuntados) — de los ~10 ítems del
mensaje, estos tres quedan cerrados en esta ronda (bajo riesgo, sin
ambigüedad); el resto (rediseño completo de color/orden/estado
"Invalido" de "Facturas para emitir", y las tres solapas nuevas de
casos especiales de Facturación mensual — "Myrian Castro"/
"Inquilinos"/"Rendición IT Expert SRL" — con cálculos reales de
facturación/impuestos) necesita preguntas de aclaración a la clienta
antes de implementarse (pendiente, ver más abajo).

**1. "Catálogo 'Pacientes de Celeste' — En el concepto prefijado que
quede 'Servicios profesionales período {mm-yyyy}'":** texto propio de
esta categoría (`CONCEPTO_A_FACTURAR_PACIENTES_DE_CELESTE`,
`app/negocio/facturacion_mensual.py`) en vez del general
(`CONCEPTO_A_FACTURAR_DEFAULT`). Investigado antes de escribir nada:
el DEFAULT de columna de `schema.sql` NUNCA se aplica al crear desde el
diálogo completo del catálogo (`_DialogoRegistro.valores()` siempre
manda el valor actual de cada campo, aunque esté en blanco), así que
hizo falta un pre-llenado explícito (`_pantalla_persona_familia` suma
un parámetro `concepto_default`, compuesto con `habilitar_segun_
incluir_listado` vía un `al_abrir_dialogo` propio) que solo actúa en un
alta nueva (`dialogo.registro is None`) y solo si el campo está en
blanco — nunca pisa un concepto ya cargado/editado. "Agregar a la
base"/"Editar de la base" (`_DialogoPersonaRapida`) tenía el mismo
gap por otra vía (nunca mandaba `ConceptoAFacturar` en absoluto): se
agrega SOLO al crear (`self._persona is None`), nunca al editar.
Migración nueva `_fijar_concepto_pacientes_de_celeste` sincroniza a lo
ya cargado — a diferencia de `_fijar_concepto_a_facturar_default_para_
todos` (que necesita un flag de "una sola vez" en `Configuracion`),
esta no lo necesita: el `WHERE` pisa específicamente el texto GENERAL
viejo, así que una vez corregida (por esta migración o a mano por la
clienta) deja de encontrarla para siempre.

**2. "Base de datos 'Inmuebles personales' — En la lista para marcar
el tipo de inmueble poneme 'Vivienda', 'Local comercial', 'Otro'":** el
`Campo` del combo (`pantalla_inmuebles_personales`) ya existía con
`tipo="combo"`/`combo_editable=True` — solo faltaba sembrar la lista
("TipoInmueble" nunca tuvo valores en `seed.py` ni en la base real
adjuntada, confirmado por consulta directa; los dos valores ya
cargados a mano por la clienta, "Vivienda"/"Local comercial", quedan
intactos). **Bug encontrado al implementar esto:** `_precargar_listas_
control_pagos` (el mecanismo que sincroniza una lista nueva a una base
YA en uso) no es genérico sobre TODO `LISTAS_EDITABLES` como asumía la
documentación de una ronda anterior — itera una tupla FIJA de 3 tipos
("CategoriaControlPagos"/"MedioPagoControlPagos"/
"RelacionFacturacionMensual"); se le suma "TipoInmueble" a esa tupla
(y, en el punto 3, ahí mismo ya estaba "RelacionFacturacionMensual",
así que "Inquilino" no necesitó este fix).

**3. "Base de datos, nueva solapa 'Inquilinos' — Agregame una solapa
al final de la BD... La relación que se tiene que agregar es
'Inquilino', y para cargar a esa BD sería la única opción válida
disponible":** `pantalla_inquilinos` nueva (`catalogos.py`), mismo
patrón que los otros cuatro catálogos de `PersonaFamilia`
(`_pantalla_persona_familia` con `categoria="Inquilinos"`,
`relaciones=("Inquilino",)`) — se agrega como última solapa de
`base_datos_personal.py`. `CATEGORIAS_POR_RELACION` suma `"Inquilino":
"Inquilinos"` (`app/negocio/facturacion_mensual.py`) — esto extiende
gratis, sin ningún código nuevo, la migración ya generalizada
`_clasificar_categoria_persona_familia` (que itera ese dict) para que
una `PersonaFamilia` con esa Relación cargada de cualquier forma
anterior se reclasifique sola.

Tests nuevos: `tests/test_catalogos.py` (7: pre-llenado de concepto en
alta nueva/no pisa uno editado/no se precarga al editar/otros catálogos
no lo heredan, combo TipoInmueble con los tres valores sembrados,
Relación restringida a "Inquilino"); `tests/test_gui_facturacion_
mensual.py` (2: "Agregar a la base" setea el concepto según categoría,
"Editar de la base" no lo pisa); `tests/test_migraciones.py` (6: fija/
no pisa personalización/no toca otras categorías/sin tabla no rompe —
concepto Pacientes de Celeste; agrega TipoInmueble a base ya sembrada;
clasifica Inquilinos por relación) + 2 tests preexistentes actualizados
(conjunto completo de valores de "RelacionFacturacionMensual", ahora
con "Inquilino"); `tests/test_gui_base_datos_personal.py` (7 solapas en
vez de 6, catálogo nuevo solo ve/crea su propia categoría). pyflakes
limpio en los nueve archivos de `app/` tocados y los cuatro de
`tests/`. Capturas de pantalla (Qt offscreen) confirmando la solapa
"Inquilinos" nueva y el pre-llenado de "Concepto a facturar" en
"Pacientes de Celeste". Suite de `test_catalogos.py`/`test_gui_base_
datos_personal.py`/`test_migraciones.py`/`test_facturacion_mensual.py`/
`test_gui_facturacion_mensual.py`/`test_control_pagos.py`/`test_gui_
control_pagos.py`: 393 passed.

Pendiente de esta misma ronda, a confirmar con la clienta antes de
implementar (ver el resto del mensaje original, reproducido completo
en el historial de la conversación — demasiado extenso para citarlo
acá entero):
- "Facturas para emitir": rediseño completo de color (5 niveles por
  Condición fiscal: rojo Responsable Inscripto/naranja Exento/amarillo
  Monotributo/verde Consumidor Final, dentro del grupo "pendiente") +
  orden (período, después ese nivel) + un botón "X" nuevo entre
  "Archivar" y "Deshacer" que manda a un estado nuevo "Invalido" y
  acumula el importe en una fila sintética "Total para CF" (violeta,
  entre los pendientes y los grises) + una regla de visibilidad de los
  grises atada al período filtrado que llegó redactada de forma
  ambigua y necesita confirmarse antes de tocar código, para no
  esconder u mostrar mal información real de facturación ya cargada.
- Tres solapas nuevas de Facturación mensual para casos de facturación
  individualizados ("Myrian Castro", "Inquilinos", "Rendición IT
  Expert SRL" — con el PDF modelo adjuntado ya verificado a mano,
  aritmética confirmada exacta contra sus propios totales impresos)
  — cada una con cálculos reales de plata/impuestos (conteo de lunes de
  un mes, tarifas por consultorio con un descuento del 18% para esta
  profesional puntual, reconciliación de IVA/percepciones/retenciones
  para la rendición a un familiar) que hace falta precisar con la
  clienta antes de escribir ninguna fórmula — en particular, de dónde
  sale "el valor hora regular del mes anterior del consultorio 4 de la
  unidad del EP 'K'" (no se encontró ninguna tabla de tarifas por
  consultorio en el esquema todavía).

**Aclaraciones recibidas, ya resueltas:**

1. **Regla de visibilidad de los grises con "Mostrar registros
   anteriores".** La clienta confirmó la lectura unificada: de los
   registros de períodos ANTERIORES al seleccionado, solo se siguen
   viendo los Pendientes — un Facturado/Archivado de un período viejo
   desaparece de la vista; el período EXACTAMENTE seleccionado sigue
   mostrando sus grises como siempre (sin este filtro adicional).
2. **"Valor hora regular del mes anterior del consultorio 4 de la
   unidad del EP 'K'".** La clienta explicó la fórmula completa
   ("Es el valor por hora regular del consultorio elegido. A ese valor
   se le aplica el descuento que le corresponde al profesional, el 18%
   ... se multiplica por la cantidad total de lunes del mes anterior y
   por 4, que es un valor editable, son las horas que tiene ese
   profesional ese día") — y, investigando el esquema con ese dato en
   mano, SÍ existe la tabla: `Consultorio.ValorHoraRegularAnterior`
   (`app/db/schema.sql`, sección 3.3 — ya usada por `app/negocio/
   valores.py` para liquidaciones/vacaciones, no se había encontrado
   antes por buscar "tarifa" en vez de "ValorHoraRegular"). Confirmado
   contra la BD real adjuntada: Myrian Castro (R54) tiene exactamente
   una `ReservaRegular` de los Lunes de 17 a 21hs (4 horas) en
   `IdConsultorio=11` (NumeroConsultorio=4, `Unidad.Departamento='EP
   "K"'`, Edificio "Imperio") — coincide exacto con la descripción.


## Facturas para emitir: rediseño de color/orden + botón "X" (Invalido) + "Total para CF"

Pedido explícito de la clienta (ver la cita completa en la ronda
anterior) — cierre de los tres puntos de "Facturas para emitir" que
quedaban pendientes de aclaración:

**1. Color por Condición fiscal + orden.** `nivel_color_facturas_para_
emitir(fila)` nueva (`app/negocio/facturacion_mensual.py`): para una
fila Pendiente real, el nivel depende de su Condición fiscal
("Responsable Inscripto" → rojo, "Exento" → naranja, "Monotributo" →
amarillo, "Consumidor Final" o cualquier otra/en blanco → verde,
default seguro); Facturado/Archivado/Invalido son todos "gris"
(mismo criterio que ya agrupaba Facturado/Archivado); "Total para CF"
(ver el punto 2) es su propio nivel, "violeta". `COLOR_NARANJA` nueva
en `app/gui/estilos.py` (mismo valor que `mensajeria._COLOR_FONDO
["naranja"]`, ya usado en otras pantallas del sistema).
`clave_orden_facturas_para_emitir(fila, periodo_vista)` nueva ordena
primero por período (más reciente arriba — relevante con "Mostrar
registros anteriores"), luego por ese nivel (rojo, naranja, amarillo,
verde, violeta, gris, en ese orden) — reemplaza a `clave_orden_
facturacion` (que se queda sin tocar, sigue usada por "Transferencias
recibidas") SOLO en `listar_facturacion`.

**Bug real encontrado al implementar esto** (no pedido, hallazgo
propio): `self.tabla.setSortingEnabled(True)` deja a Qt con un
indicador de orden DEFAULT (columna 0/Fecha, descendente) ya activo
desde la primera vez que se llama — así que cada `actualizar()`
siguiente volvía a aplicar ESE sort nativo (por el TEXTO de la celda
Fecha) por encima del orden ya calculado en Python, invisible hasta
ahora porque el orden viejo (Fecha descendente) coincidía con ese
default; el nuevo orden (período + nivel de color) ya no coincide, así
que la tabla real seguía mostrando el orden viejo aunque `self._filas`
ya estuviera bien ordenada — confirmado armando un script aislado,
comparando con y sin el fix, y con una captura de pantalla antes/
después. Fix: `self.tabla.horizontalHeader().setSortIndicator(-1,
Qt.SortOrder.AscendingOrder)` una sola vez en la construcción de la
tabla de "Facturas para emitir" (y, preventivamente, también en
"Transferencias recibidas" — ahí el bug no llega a manifestarse porque
Fecha es la clave PRIMARIA en los dos esquemas de orden, misma
dirección, así que nunca diverge, pero se limpia igual por consistencia)
— confirmado que no se "repierde" en los `setSortingEnabled(False)`/
`True` que hace cada `actualizar()`, así que el orden por encabezado
que el usuario elija a mano (clienta hace click para ordenar) sigue
funcionando exactamente igual.

**2. Botón "X" → Invalido + "Total para CF".** `RegistroFacturacionMensual.
Estado` suma un cuarto valor, "Invalido" (CHECK ensanchado con el patrón
estándar de este módulo — tabla nueva, copiar, reemplazar; migración
`_ampliar_estado_registro_facturacion_a_invalido`, lee la definición
real desde `sqlite_master` y reemplaza solo el CHECK viejo, igual
criterio que `_permitir_profesional_sin_apellido`). Botón nuevo "X"
(`_COL_INVALIDAR`, entre "Archivar" y "↩" Deshacer, habilitado solo
para una fila "manual" Pendiente — una instancia "auto" no tiene
Importe propio que acumular) llama a `invalidar_y_acumular_total_cf
(conn, id_fila, periodo)` nueva: pone el/los registro/s en "Invalido" y
busca-o-crea la fila sintética "Total para CF" (Fecha = último día de
`periodo`, identificada por Nombre+Fecha, nunca por un id propio),
acumulando el Importe invalidado en su propio Importe (un segundo click
en el mismo período suma al mismo lugar en vez de duplicar la fila,
tal como pidió la clienta con su ejemplo de $45000+$5000).

**3. Foco al primer registro tras Facturar/Archivar.** `_enfocar_
primera_fila()` nueva, llamada al final de `_facturar`/`_archivar`
("estilo el centro de mensajería" — el reordenado en sí ya lo da
gratis el nuevo nivel "gris" al final; esto solo mueve el foco/
selección al primer renglón de la tabla ya reordenada).

Tests nuevos: `tests/test_facturacion_mensual.py` (13: nivel de color
en sus seis casos — cuatro Condición fiscal + gris parametrizado ×3
estados + violeta "Total para CF"; orden por período; invalidar cambia
estado/crea Total para CF/acumula dos veces/fila acumulada invalida
todos los ids agrupados); `tests/test_gui_facturacion_mensual.py` (9:
colores por Condición fiscal en la tabla real, Condición fiscal en
blanco cae a verde, orden por nivel dentro del mismo período, grises al
final, regresión específica del bug de sort nativo de Qt con Fechas
que DIFIEREN entre niveles, botón X invalida y acumula con captura real
de color violeta, X deshabilitado para fila automática/para una fila
que ya no está Pendiente, foco a la primera fila tras Facturar);
`tests/test_migraciones.py` (ensanchar el CHECK, mismo patrón de
pruebas que el resto del módulo). pyflakes limpio en los cinco archivos
tocados (`app/db/schema.sql`, `app/db/migraciones.py`, `app/gui/
estilos.py`, `app/negocio/facturacion_mensual.py`, `app/gui/pantallas/
facturacion_mensual.py`) + los dos archivos de test. Capturas de
pantalla (Qt offscreen) confirmando los cinco colores, el orden
correcto, y la fila "Total para CF" acumulando dos invalidaciones antes
y después del fix del bug de sort nativo. Suite de `test_facturacion_
mensual.py`/`test_gui_facturacion_mensual.py`/`test_pdf_facturacion_
mensual.py`: 186 passed.

Con esto queda cerrado el rediseño completo de "Facturas para emitir".
Pendiente de esta misma ronda: las tres solapas nuevas de Facturación
mensual (Myrian Castro/Inquilinos/Rendición IT Expert SRL), todavía sin
empezar.


## Facturación mensual: nueva solapa "Myrian Castro"

Pedido explícito de la clienta (parte de la misma tanda grande de
pedidos sobre casos especiales de facturación — ver la cita completa en
la sección "Facturas para emitir: rediseño..." más arriba):

> "A Myrian le hago dos facturas por mes, una por los módulos que da en
> el consultorio y otra por el saldo restante contra lo que se le
> liquida. Necesito una solapa nueva para armar esas dos facturas... vos
> lo acomodás en base a la estética y a la organización de las solapas
> y los diseños que venimos manejando."

Dos preguntas de aclaración antes de escribir código, ambas respondidas
por la clienta:

1. **Regla de visibilidad de los grises con "Mostrar registros
   anteriores"** (pregunta que en realidad pertenecía al punto anterior,
   "Facturas para emitir" — se resolvió ahí, ver esa sección).
2. **"Valor hora regular del mes anterior del consultorio 4 de la
   unidad del EP 'K'"** — la clienta explicó la fórmula completa: "Es el
   valor por hora regular del consultorio elegido. A ese valor se le
   aplica el descuento que le corresponde al profesional, el 18% en
   este caso si no me equivoco. A ese valor con descuento se multiplica
   por la cantidad total de lunes del mes anterior y por 4, que es un
   valor editable, son las horas que tiene ese profesional ese día, eso
   se configura desde la solapa igualmente." Investigando el esquema
   con ese dato en mano, ya existía `Consultorio.ValorHoraRegularAnterior`
   (usada por `app/negocio/valores.py` para liquidaciones/vacaciones) —
   confirmado contra la BD real adjuntada que Myrian Castro (R54) tiene
   exactamente una `ReservaRegular` de los Lunes de 17 a 21hs (4 horas)
   en el Consultorio 4 de la Unidad `Departamento='EP "K"'` (Edificio
   "Imperio"), coincide exacto con la descripción.

**Diseño tomado sin preguntar** (latitud explícita de la clienta: "vos
lo acomodás..."): panel de un solo formulario dentro de un
`QScrollArea`/`panelSolapa` (sin tabla — acá no hay "muchos registros",
solo una configuración + dos conceptos calculados por período), mismo
criterio visual que el resto del sistema.

**Módulo nuevo** `app/negocio/facturacion_myrian_castro.py`:
- `contar_dias_semana_en_periodo(periodo, dia_semana)`: cuenta TODAS las
  ocurrencias de un día de la semana en un período "yyyy-mm", incluyendo
  los feriados (a diferencia de `es_feriado_relevante`, que sí los
  excluye en otros lugares del sistema — acá la clienta pidió contar el
  total de lunes del mes, literal).
- Tabla nueva `ConfiguracionMyrianCastro` (singleton, mismo patrón que
  otras tablas de una sola fila del sistema) con CADA número de la
  fórmula como campo editable — profesional, día de la semana a contar,
  multiplicador del primer concepto (12 por defecto), valor hora para
  la factura, consultorio de referencia, multiplicador del cuadro
  informativo (4 por defecto), % de descuento (18 por defecto), cuenta
  receptora — resuelve el pedido implícito de que "por si la forma de
  hacer la cuenta va cambiando" nada quede hardcodeado. Tabla nueva
  `InstanciaFacturacionMyrianCastro` rastrea qué fila de
  `RegistroFacturacionMensual` corresponde a cada concepto (1 o 2) de
  cada período — hace que "Generar facturas" sea idempotente (un
  segundo click sobre el mismo período actualiza las mismas dos filas
  en vez de duplicarlas), mismo criterio que `InstanciaFacturacionMensual`/
  `InstanciaControlPago`. Ninguna de las dos tablas necesitó entrada en
  `migraciones.py` — son tablas nuevas, `init_database` las crea solas
  en cualquier base ya existente (`CREATE TABLE IF NOT EXISTS`, mismo
  criterio que `AnchoColumnaPlanilla`).
- `calcular_datos(conn, periodo)`: arma los dos importes (concepto 1 =
  cantidad de días × multiplicador × valor hora; concepto 2 = monto
  liquidado del período − concepto 1, "saldo restante") y sus tres
  textos (concepto 1 con dirección/localidad del consultorio
  configurado; concepto 2 genérico; cuadro informativo con la fórmula
  de descuento explicada arriba). `monto_liquidado_periodo` (nueva,
  sin helper previo exacto para esto) toma la liquidación MÁS RECIENTE
  de ese profesional/período (`ORDER BY FechaHoraGeneracion DESC`, "la
  última reemisión gana" — mismo criterio ya establecido en otras partes
  del sistema para elegir el monto vigente de un período).
- `generar_facturas(conn, periodo, *, importe_concepto1, importe_concepto2)`:
  crea/actualiza las dos filas de `RegistroFacturacionMensual` (mismo
  tratamiento "Pendiente" que cualquier otro ítem de "Transferencias
  recibidas") — tira `ValueError` si no hay profesional configurado.
  **Decisión de diseño**: los textos de los dos conceptos NUNCA se
  guardan en `RegistroFacturacionMensual` ni pasan por el mecanismo
  genérico `_concepto_desde_origen_por_cuit` (que resolvería el
  `ConceptoAFacturar` genérico de la ficha de Myrian, no estos textos a
  medida) — los campos de texto propios de esta solapa (con sus
  botones de copiar) son la única fuente de la redacción exacta de la
  factura, mismo criterio ya usado para el cuadro informativo de otras
  rondas.

**Pantalla** (`_PanelMyrianCastro`, nueva solapa "Myrian Castro" en
`PantallaFacturacionMensual`, después de "Transferencias recibidas"):
combo de Profesional (buscable), combo de Período (Actual/Anterior,
default "Anterior" SOLO al construirse la pantalla por primera vez —
"por defecto el periodo anterior al ingresar a cada solapa" se
interpreta como "default a la primera entrada", no "se resetea cada vez
que se reingresa", porque reingresar a la solapa NO tiene que perder lo
ya editado/calculado — mismo criterio que el resto del sistema
distingue `showEvent` de F5), combo de Consultorio de referencia, combo
de Día de la semana, los cuatro spin de multiplicadores/porcentaje/
valor hora, combo de Cuenta receptora, botón "Guardar configuración"
(con cartel de éxito) y botón "Calcular" (persiste la configuración en
silencio — sin cartel, ver el bug corregido abajo — y puebla los tres
textos + dos importes), cada texto con su propio botón de copiar al
portapapeles, y "Generar facturas" al final.

**Bug real encontrado y corregido durante esta misma ronda, antes de
cerrarla** (via el test automatizado, no reportado por la clienta):
`_generar_facturas()` llamaba directo a la función de negocio sin
guardar antes lo elegido en los combos de la GUI — si el operador
cambiaba el Profesional y apretaba "Generar facturas" sin haber tocado
antes "Guardar configuración"/"Calcular", la base todavía tenía
`IdProfesional` vacío y la función tiraba `ValueError` (atrapado por el
propio `try/except` de la pantalla, mostrando el cartel de advertencia
correcto, pero sin generar nada) — detectado armando el test de
"Generar facturas crea los dos registros", que fallaba con 0 registros
creados en vez de 2. Fix: `_generar_facturas()` llama primero a
`self._persistir_configuracion()` (el mismo helper interno que ya usa
`_calcular()`), así que lo que esté elegido en la pantalla en ese
momento se guarda antes de que la función de negocio lo vuelva a leer
— corrige tanto el test como el caso real de uso (un operador no
debería necesitar apretar "Calcular" primero solo para que "Generar
facturas" funcione).

**Otro ajuste de UX corregido antes de cerrar**: `_calcular()` en un
borrador inicial reusaba `_guardar_configuracion()` completo, que
muestra un cartel de "Configuración guardada con éxito" — cada click en
"Calcular" disparaba ese cartel sin sentido. Se separó en
`_persistir_configuracion()` (sin cartel, usado por los dos botones) +
`_guardar_configuracion()` (que además de persistir muestra el cartel,
solo para su propio botón).

Tests nuevos: `tests/test_facturacion_myrian_castro.py` (16: conteo de
días de la semana, configuración default/idempotente/persistencia,
`monto_liquidado_periodo` en sus dos casos, `calcular_datos` contra el
caso real de la clienta —5 lunes de noviembre 2026, $60.000 concepto 1,
$582.688,56 de saldo restante, "68617.60" de cuadro informativo— más
casos sin profesional/consultorio configurado y con multiplicadores
reconfigurados, `generar_facturas` en sus cuatro casos —sin profesional
tira ValueError, crea las dos filas, un segundo llamado actualiza en
vez de duplicar, dos períodos no se mezclan—, opciones de día de la
semana y de consultorio); `tests/test_gui_myrian_castro.py` (9: orden
de las tres solapas, período default "Anterior", la configuración
sobrevive a una reconstrucción de la pantalla, "Calcular" puebla todos
los campos contra el caso real, cambiar de período no borra lo ya
editado, "Generar facturas" crea los dos registros en "Facturas para
emitir", sin profesional configurado no rompe, los botones de copiar al
portapapeles, `showEvent` refresca el combo de profesional preservando
la selección vigente). `tests/test_gui_facturacion_mensual.py` ajustado
(la pantalla ahora tiene 3 solapas, no 2). pyflakes limpio en los tres
archivos de `app/` tocados (`app/db/schema.sql`,
`app/negocio/facturacion_myrian_castro.py`,
`app/gui/pantallas/facturacion_mensual.py`) y los tres archivos de
test. Capturas de pantalla (Qt offscreen) confirmando el formulario
completo, los tres textos/importes calculados correctamente contra el
caso real, y el cuadro informativo. Suite de
`test_facturacion_myrian_castro.py`/`test_gui_myrian_castro.py`/
`test_gui_facturacion_mensual.py`/`test_facturacion_mensual.py`: 207
passed.

Pendiente de esta misma ronda: las otras dos solapas nuevas de
Facturación mensual (Inquilinos/Rendición IT Expert SRL), todavía sin
empezar.


## Facturación mensual: nueva solapa "Inquilinos"

Pedido explícito de la clienta (misma tanda de casos especiales de
facturación que "Myrian Castro" — ver esa sección para la cita
completa del mensaje):

> "Le tengo que hacer dos facturas por mes a dos inquilinos, uno por
> cada local comercial que tengo cargado en el base. Se pueden agregar
> y sacar locales comerciales, en este caso quiero que los dos que
> estan cargados se los considere para el pedido. Los conceptos que
> quiero generar son para el primer local 'Locación de inmueble de la
> calle Venezuela 2796, CABA, período {mm-yyyy(mes anterior)}'; y para
> el segundo local 'Locación de inmueble de la calle Thames 706, CABA,
> {mm-yyyy(mes anterior)}'. Para el local de Venezuela tengo que
> cargar y vincular a este inquilino en la nueva BD: GUANCO LEONARDO
> NICOLAS, CUIT 20336078645, Responsable inscripto. Para el local de
> Thames a este otro: MORALES HUAMAN EDGAR, CUIT 20948229251,
> Monotributo. El valor de los montos que se trasladan a la solapa de
> facturación se definen en esta nueva solapa. Los conceptos que sean
> editables dentro de la misma también, lo mismo en la solapa de
> Myrian Castro. A ambas solapas también tengo que setear la cuenta
> receptora para que llegue la info completa a la solapa de
> facturación."

A diferencia de Myrian Castro (un solo profesional fijo, singleton),
acá el conjunto de locales a facturar es CONFIGURABLE ("se pueden
agregar y sacar locales comerciales") — diseño tomado con la misma
latitud explícita de la clienta: tabla con Agregar/Editar/Dar de baja
(permanente, mismo criterio ya establecido que "Dar de baja concepto"
de Control de pagos — conserva el historial de facturas ya generadas,
nunca borra la fila) en vez de un formulario único.

**Esquema** (sin migración — tablas nuevas, `init_database` las crea
solas en cualquier base ya existente, mismo criterio que
`ConfiguracionMyrianCastro`): `ConfiguracionInquilino` (una fila por
local — InmueblePersonal vinculado, PersonaFamilia inquilino vinculado,
Concepto a facturar, Importe, Cuenta receptora, Activo) +
`InstanciaFacturacionInquilino` (rastrea Período+local→
RegistroFacturacionMensual, mismo mecanismo de idempotencia por
período que `InstanciaFacturacionMyrianCastro`).

**Módulo nuevo** `app/negocio/facturacion_inquilinos.py`:
- `concepto_default(conn, id_inmueble)`: arma el concepto por defecto a
  partir de Dirección/Localidad del inmueble elegido + el token
  "{mm-yyyy}" literal (no resuelto) — reusa el mecanismo YA existente
  de `texto_concepto_facturar` (`app/negocio/facturacion_mensual.py`,
  el mismo que ya usan `Profesional.ConceptoAFacturar`/
  `PersonaFamilia.ConceptoAFacturar`) en vez de inventar uno nuevo, así
  el concepto sigue sirviendo mes a mes sin que la clienta tenga que
  reescribirlo a mano — y queda completamente editable, "los conceptos
  que sean editables", calcado del propio ejemplo de la clienta
  ("Locación de inmueble de la calle {dirección}, {localidad}, período
  {mm-yyyy}").
- `opciones_inmueble`/`opciones_inquilino`: el segundo solo trae
  `PersonaFamilia` de categoría "Inquilinos" (la BD nueva de la ronda
  anterior).
- CRUD de configuraciones (`agregar_configuracion`/
  `editar_configuracion`/`dar_de_baja_configuracion`/
  `listar_configuraciones`) — `listar_configuraciones` trae TODAS
  (activas e inactivas, una dada de baja sigue a la vista en gris,
  mismo criterio que `ConceptoControlPago.Activo`).
- `generar_facturas(conn, periodo)`: crea/actualiza un
  `RegistroFacturacionMensual` por cada local ACTIVO configurado
  (idempotente por período), resolviendo Nombre/CUIT/Condición fiscal/
  Relación EN VIVO contra la `PersonaFamilia` vinculada — mismo
  criterio que una fila automática de la Facturación mensual general.
  Tira `ValueError` nombrando el local si alguno activo todavía no
  tiene inquilino vinculado (no hay nada que facturar sin eso).
- `texto_concepto_resuelto`: concepto final con "{mm-yyyy}" ya
  sustituido por el período — solo para previsualizar/copiar desde la
  pantalla, nunca se persiste (mismo criterio que Myrian Castro: el
  texto de factura vive en la pantalla, no en
  `_concepto_desde_origen_por_cuit`).

**Refactor de paso, antes de escribir este módulo**: `mes_anio(periodo)`
nueva y pública en `app/negocio/dias.py` ("mm-yyyy" a partir de
"AAAA-MM") — `facturacion_myrian_castro.py` tenía una `_mes_anio`
privada idéntica desde la ronda anterior; se promueve al módulo
compartido (ya usado ahí) para no duplicarla acá.

**Pantalla** (`_PanelInquilinos`, nueva solapa "Inquilinos" en
`PantallaFacturacionMensual`, al final, después de "Myrian Castro"):
tabla (Local/Inquilino/Concepto a facturar/Importe/Cuenta receptora/
Activo — una fila dada de baja se pinta en gris) + botones "Agregar
local"/"Editar local"/"Dar de baja local" (diálogo
`_DialogoConfiguracionInquilino`, mismo patrón que
`_DialogoPersonaRapida` — combo de Local, combo de Inquilino, concepto
editable con precarga automática SOLO en un local nuevo —nunca pisa un
concepto ya editado en "Editar local"—, importe, cuenta receptora) +
combo de Período (Actual/Anterior, default "Anterior" solo al
construirse la pantalla, mismo criterio que Myrian Castro) + "Generar
facturas". La columna "Concepto a facturar" de la tabla muestra el
texto YA RESUELTO contra el período elegido (no el token "{mm-yyyy}"
literal) con un tooltip que conserva la plantilla cruda — se refresca
sola al cambiar de período (`combo_periodo.currentIndexChanged.
connect(self.actualizar)`, sin romper "mantener lo editado" porque acá
nada de la tabla es un campo que la clienta esté editando a mano en
ese momento, solo una vista derivada).

**Bug real encontrado y corregido durante esta misma ronda** (vía el
script de verificación manual, no reportado por la clienta):
`_DialogoConfiguracionInquilino.spin_importe` (`_SpinMonto`) se
instanciaba sin `.setRange(...)` — el default de `QDoubleSpinBox` es
`(0, 99.99)`, así que cualquier importe de más de $99,99 cargado se
clampeaba en silencio a $99,99 sin ningún aviso. Confirmado con un
script que cargaba $150.000/$120.000 y obtenía $99,99 en los dos casos
— fix: `setRange(0, 100_000_000)`, mismo rango ya usado para
`spin_importe` en "Transferencias recibidas" y "Facturas para emitir".

Tests nuevos: `tests/test_facturacion_inquilinos.py` (14: concepto por
defecto con dirección/localidad/token, opciones de inmueble/inquilino,
CRUD de configuraciones en sus cuatro casos, `texto_concepto_resuelto`
sustituye el período, `generar_facturas` en sus cinco casos —crea un
registro por local activo, idempotente, un segundo click actualiza el
importe cambiado, dos períodos no se mezclan, salta locales dados de
baja, tira ValueError nombrando el local sin inquilino—);
`tests/test_gui_inquilinos.py` (11: cuatro solapas con "Inquilinos" al
final, período default "Anterior", tabla vacía deshabilita Editar/Dar
de baja, precarga del concepto por defecto en el diálogo, Agregar/
Editar/Dar de baja local actualizan la tabla, "Generar facturas" crea
el registro y se refleja en "Facturas para emitir", sin inquilino
vinculado avisa sin romper, cambiar de período actualiza el concepto
resuelto en la tabla, `showEvent` refresca sin tocar el período).
`tests/test_gui_myrian_castro.py`/`tests/test_gui_facturacion_
mensual.py`/`tests/test_dias.py` ajustados (cuarta solapa nueva, test
de `mes_anio`). pyflakes limpio en los siete archivos de `app/`
tocados (`app/db/schema.sql`, `app/negocio/dias.py`,
`app/negocio/facturacion_inquilinos.py`,
`app/negocio/facturacion_myrian_castro.py`,
`app/gui/pantallas/facturacion_mensual.py`) y los cinco archivos de
test. Capturas de pantalla (Qt offscreen) confirmando los dos locales
reales de la clienta (Venezuela 2796/Guanco Leonardo Nicolás, Thames
706/Morales Huaman Edgar) con sus conceptos/importes/cuentas
receptoras correctos, y los dos registros aparecidos en "Facturas para
emitir". Suite completa (3905 passed, 10 failed — los 10 ya
documentados del sandbox/contenedor, ninguno nuevo).

Pendiente de esta misma ronda: la última solapa nueva de Facturación
mensual ("Rendición IT Expert SRL"), todavía sin empezar.


## Facturación mensual: nueva solapa "Rendición IT Expert SRL"

Pedido explícito de la clienta (misma tanda de casos especiales de
facturación que "Myrian Castro"/"Inquilinos" — ver esas secciones para
la cita completa del mensaje):

> "Tengo un familiar que tiene una empresa, a la cual le hago facturas
> y también compro cosas a nombre de la empresa de él. Por cada
> factura propia que le genero el me reintegra el 3,5% del total
> facturado, y de las facturas de terceros detalladas el me devuelve
> el IVA y las distintas percepciones y retenciones que se le generan
> en cada factura. Te adjunto un PDF en la cual te muestro como hacía
> la cuenta para darle a este familiar con la planilla que tenía
> antes. Quiero generar algo similar, algo que me haga la cuenta, que
> me permita imprimirla en un archivo PDF y que a su vez me permita ir
> subiendo información y cargar comprobantes si es necesario para que
> queden guardados, esto de las facturas de terceros. De las facturas
> propias, yo tendría que setear los importes que quiero facturar, la
> cantidad de facturas que quiero hacer y los conceptos que quiero
> incluír en cada uno... Los conceptos que sean editables y los montos
> a facturar también. Luego de las facturas a terceros que en el
> cuadro de diálogo me ofrezca la opción de cargar el comprobante por
> si quiero guardarlo. Me gustaría si se puede que haya algún cuadro
> de previsualización de los comprobantes subidos si es que entra en
> la pantalla y no rompe la estética."

El PDF adjuntado ("Modelo_IT_Expert_SRL.pdf") se leyó directo (no solo
de memoria del hilo de la conversación) antes de escribir una sola
línea de código — es el modelo exacto a replicar: dos tablas
("FACTURAS DE MARCELO A ARIEL"/"FACTURAS POR COMPRAS VARIAS HECHAS POR
MARCELO", mismas 10 columnas en las dos: Fecha/Comprobante/Emisor/
Total facturado/IVA/Percepción IVA/Perc. IB Pcia/Perc. IB CABA/Costo
envíos/Otros impuestos) + un "RESUMEN GENERAL" de cinco líneas más un
subtotal en negrita.

**A diferencia de Myrian Castro/Inquilinos, esta solapa NO genera nada
en "Facturas para emitir"** — es una herramienta de rendición de
cuentas aparte (reconciliación de lo que el familiar tiene que
devolverle), con su propio PDF ("Exportar a PDF") y comprobantes
subidos por archivo.

**Esquema** (sin migración — tablas nuevas, mismo criterio que las
otras dos solapas de esta ronda): `ConfiguracionRendicionITExpert`
(singleton, un solo número configurable: el % de reintegro, default
3,5) + `FacturaPropiaITExpert` (Fecha/Comprobante/Emisor/Concepto/
Importe, todo editable) + `FacturaTerceroITExpert` (mismas 10 columnas
del modelo). A diferencia de Inquilinos (que sí necesita "dar de baja"
permanente porque sus configuraciones alimentan facturas ya generadas
en otra tabla), acá "Eliminar factura" borra de verdad — nada más
depende de estas filas.

**Módulo nuevo** `app/negocio/rendicion_it_expert.py`: CRUD simple de
las dos tablas (`agregar_factura_propia`/`editar_factura_propia`/
`eliminar_factura_propia` + sus tres gemelas para terceros) +
`calcular_resumen(conn, periodo)` — arma el "RESUMEN GENERAL" exacto
del modelo: `Porcentaje facturas Marcelo (%) × suma(Importe de
facturas propias)`, y las sumas de IVA/Percepción IVA/Perc. IB Pcia/
Perc. IB CABA de las facturas de terceros, más el subtotal de las
cinco. "Costo envíos"/"Otros impuestos" se guardan por fila y entran en
la fila de totales de su propia tabla, pero el modelo NO los suma en
"Resumen general" — se respeta esa misma exclusión acá.

**Verificado a mano contra el modelo real** (`tests/test_rendicion_
it_expert.py::test_calcular_resumen_contra_el_modelo_adjuntado_por_la_
clienta`, cargando las 2 facturas propias + 13 facturas de terceros
EXACTAS del PDF adjuntado): todos los totales coinciden exactamente
con los suyos — **salvo el subtotal final**: su PDF imprime
"$ 949.770,00", pero la suma EXACTA de sus propias cinco líneas
(141.750,00 + 704.820,59 + 0,00 + 95.299,38 + 7.900,28) da
"$ 949.770,25" — un desvío de $0,25 que ya existía en su planilla
vieja (probablemente un redondeo manual al tipear el subtotal a mano
en algún momento), no un bug de este cálculo. Se documenta acá en vez
de "ajustar" el resultado para que coincida con el número viejo —
`calcular_resumen` suma lo que de verdad hay que sumarle.

**Diseño tomado sin preguntar** (latitud explícita de la clienta: "vos
lo acomodás..."): fechas sin ceros a la izquierda en el PDF ("30/11/
2026", calcado literal del modelo) pero `dd-mm-yyyy` en la pantalla
(formato estándar del sistema, CLAUDE.md); el "Comprobante" (número de
factura real) es texto libre que la clienta tipea después de emitir la
factura real por fuera del sistema, no se auto-genera.

**Pantalla** (`_PanelRendicionITExpert`, nueva solapa "Rendición IT
Expert SRL" en `PantallaFacturacionMensual`, al final, después de
"Inquilinos"): combo de Período (Actual/Anterior, default "Anterior" al
construirse — mismo criterio que las otras dos solapas) + dos tablas
con Agregar/Editar/Eliminar (diálogos `_DialogoFacturaPropiaITExpert`/
`_DialogoFacturaTerceroITExpert`) + botón "Subir comprobante" (actúa
sobre la fila de terceros seleccionada, `QFileDialog.getOpenFileName`,
mismo patrón que "Subir comprobante o factura" de "Facturas para
emitir") + un cuadro de previsualización al costado de la tabla de
terceros (imagen si el comprobante es una imagen, nombre de archivo si
no — reusa `es_imagen` de `app.negocio.imagenes`, sin la maquinaria
completa de Vista previa de "Gestor de archivos", solo lo necesario) +
el resumen general (cinco líneas + subtotal en negrita, % editable que
se persiste solo al cambiarlo) + "Exportar a PDF". A diferencia de
Myrian Castro/Inquilinos (donde cambiar el período NUNCA dispara nada
solo, para no pisar un cálculo en curso), acá cambiar el período SÍ
recarga las dos tablas de ese período — no hay ningún estado "editado
sin guardar" que perder (Agregar/Editar persisten de inmediato, mismo
criterio que Inquilinos), así que no hay ninguna tensión con "mantener
lo editado".

**Bug real encontrado y corregido durante esta misma ronda** (vía el
script de verificación manual, no reportado por la clienta): el cuadro
de previsualización solo se actualizaba dentro de `actualizar()`
(repoblado completo de la tabla), pero cambiar la fila seleccionada a
mano (`itemSelectionChanged`) no lo tocaba — y, peor, `actualizar()`
reconstruye la tabla entera (`setRowCount(0)` + reinsertar), lo que
pierde la selección vigente, así que subir un comprobante y volver a
mirar la pantalla SIEMPRE mostraba "Seleccioná una factura..." en vez
del archivo recién subido. Fix de dos partes: `_al_cambiar_seleccion_
tercero` ahora llama a `_actualizar_preview()` (se actualiza con
cualquier cambio de selección, no solo al repoblar), y `_subir_
comprobante` reselecciona la misma fila después de `actualizar()`
(`_reseleccionar_tercero`, por Id — nunca por posición, que puede
cambiar).

Tests nuevos: `tests/test_rendicion_it_expert.py` (12: configuración
singleton, CRUD de las dos tablas en sus tres casos cada una,
`calcular_resumen` contra el caso real completo del modelo adjuntado
—incluida la verificación del desvío de $0,25 documentada arriba—, el
% configurado se usa en el cálculo, sin datos da todo cero);
`tests/test_pdf_rendicion_it_expert.py` (4: nombre de archivo, PDF
vacío válido, datos del modelo real presentes en el texto del PDF,
sobrescribe el anterior); `tests/test_gui_rendicion_it_expert.py` (15:
quinta solapa al final, período default "Anterior", tablas vacías
deshabilitan Editar/Eliminar, Agregar/Editar/Eliminar en las dos
tablas, resumen general recalculado contra el modelo real, cambiar el
% se persiste, Subir comprobante marca la fila y la reselecciona,
Exportar a PDF con y sin carpeta base configurada, cambiar de período
recarga las tablas, `showEvent` sin tocar el período). pyflakes limpio
en los seis archivos de `app/` tocados (`app/db/schema.sql`,
`app/negocio/archivos_generados.py`, `app/negocio/rendicion_it_
expert.py`, `app/pdf/rendicion_it_expert_pdf.py`,
`app/gui/pantallas/facturacion_mensual.py`) y los tres archivos de
test. Capturas de pantalla (Qt offscreen) confirmando el formulario
completo con los datos reales del modelo (2 facturas propias, 13
facturas de terceros, resumen general correcto), el PDF generado
visualmente idéntico al modelo salvo el desvío de $0,25 ya documentado,
y la previsualización de un comprobante subido (imagen de prueba)
funcionando tras el fix de selección. Suite de `test_rendicion_it_
expert.py`/`test_pdf_rendicion_it_expert.py`/`test_gui_rendicion_it_
expert.py`/`test_facturacion_inquilinos.py`/`test_gui_inquilinos.py`/
`test_facturacion_myrian_castro.py`/`test_gui_myrian_castro.py`/
`test_gui_facturacion_mensual.py`/`test_facturacion_mensual.py`/
`test_dias.py`/`test_pdf_facturacion_mensual.py`/`test_archivos_
generados.py`: 373 passed.

Con esto quedan completas las tres solapas nuevas de casos especiales
de Facturación mensual (Myrian Castro/Inquilinos/Rendición IT Expert
SRL) pedidas en la misma ronda grande.


## Tres ajustes rápidos (Listas editables, Facturas para emitir, Transferencias recibidas)

> "Formulario 'Archivos y listas' - Solapa 'Listas editables del
> sistema': Agregar 'Marcelo - CA Banco Provincia' como cuenta
> receptora."

Sumado a `LISTAS_EDITABLES["CuentaReceptora"]` (`app/db/seed.py`) +
migración nueva (mismo mecanismo genérico `_precargar_listas_control_
pagos` ya existente, ahora itera también `"CuentaReceptora"` — bug de
rebote encontrado al implementar esto: esa función no era genérica
sobre TODO `LISTAS_EDITABLES` como decía una documentación de una ronda
anterior, iteraba una tupla fija de 4 tipos; se le suma el quinto).

> "Formulario 'Facturación Mensual' - Solapa 'Facturas por emitir':
> Quiero que por defecto el período seleccionado sea el anterior."

`_PanelListadoPorPeriodo.__init__` suma `self.combo_periodo.
setCurrentIndex(1)` — único panel de las 5 solapas de Facturación
mensual que todavía arrancaba en "Período actual" (índice 0), sin razón
documentada para esa excepción. F5/`reiniciar()` se deja sin tocar a
propósito (sigue reseteando a índice 0 — mismo criterio ya establecido
para el resto de los filtros de esta pantalla: F5 es "empezar de cero",
no "mantener la última preferencia").

> "En la solapa no se porque a las profesionales R84 y R20 no se les
> habilita el botón para copiar el concepto... hago el comentario por
> si esto es causa o consecuencia de algún bug."

Investigado contra la BD real adjuntada: NO es un bug de código. R20
(Belkis Orellano) y R84 (Dora Endelman) tienen `Profesional.CUIT` en
blanco en su propia ficha — `_concepto_desde_origen_por_cuit` busca el
concepto por CUIT contra la ficha del profesional, y sin CUIT cargado
ahí no hay nada contra qué matchear, aunque la transferencia SÍ tenga un
CUIT tipeado a mano. Confirmado cruzando contra varios profesionales que
sí tienen el botón habilitado (todos con CUIT cargado en su ficha que
coincide con el de su transferencia) y contando 147 de los ~206
profesionales de la base real sin CUIT en su ficha — el fix acá es
cargar el CUIT en la ficha de Profesionales de R84/R20 (la clienta ya
tiene esos valores a mano, visibles en sus propias transferencias), no
un cambio de código.

> "Formulario 'Facturación Mensual' - Solapa 'Transferencias
> recibidas': Quiero que si selecciono a un profesional del espacio al
> pinchar en 'Editar de la base' abra un cuadro similar a de las
> personas para editar unicamente CUIT y condición fiscal. Quiero que
> al pinchar en un registro lleve el nombre de la persona, profesional,
> empresa, etc al campo de búsqueda."

`_DialogoEditarCuitCondicionFiscalProfesional` nuevo (`app/gui/
pantallas/facturacion_mensual.py`) — mismo patrón que `_DialogoPersona
Rapida` pero acotado a los dos únicos campos que tiene sentido editar
de un Profesional desde acá (su ficha completa vive en "Profesionales",
no en Facturación mensual). `_editar_de_base` bifurca según el tipo de
origen precargado (`self._origen_precargado[0]`): "Profesional" abre
este diálogo nuevo, "PersonaFamilia" sigue el camino de siempre, sin
tocar. `_seleccionar_fila` (click en una fila de la tabla) suma `self.
combo_busqueda.setCurrentText(registro["NombreCompleto"] or "")` antes
de precargar el resto del formulario.

Tests nuevos: `tests/test_migraciones.py` (1, cuenta receptora nueva en
base ya sembrada); `tests/test_gui_facturacion_mensual.py` (4: default
período anterior en "Facturas para emitir", diálogo de CUIT/Condición
fiscal para un Profesional vía "Editar de la base", ese diálogo no
toca Nombre/Relación, click en fila lleva el nombre al buscador). Fix
delegado a un fork en background para los 35 tests que asumían el
viejo default "Período actual" en "Facturas para emitir" (+2 ajustes
de rebote en Myrian Castro/Inquilinos por el mismo cambio de período
default). pyflakes limpio. Suite combinada: 267 passed.


## Myrian Castro: corrección del saldo restante, redondeo, nuevo campo, % dinámico y reubicación de layout

> "Agregame otro cuadro que diga cantidad de horas por día a facturar
> ... por defecto 12. El porcentaje lo trae solo de la liquidación a
> la que hace referencia el período seleccionado, eso va cambiando si
> hay cambio en la cantidad de horas que reserva la profesional. Por
> defecto queda R54 Myrian Castro como profesional seleccionada. Todos
> los valores seteados se conservan con el avance de mes... Tengo una
> diferencia... La diferencia con lo liquidado en noviembre ($514.782)
> tendría que ser de $154.782... pero lo que calcula para ese cuadro es
> $153.670, una diferencia de $1112. Lo del tercer cuadro... que
> redondee el importe sin centavos de la misma manera y con el mismo
> criterio que se redondean las liquidaciones."

**El bug de los $1.112**, investigado contra la BD real + el PDF de
liquidación adjuntado: `monto_liquidado_periodo` leía directo `Liquidacion
Emitida.MontoGenerado` ($513.670) — ese campo, por diseño (`Liquidacion.
monto_generado`, docstring: "Todo lo que esta liquidación aporta, SIN el
saldo anterior"), EXCLUYE la línea "Saldo pendiente de la liquidación
anterior: $1.112,00" que el PDF real sí suma a su propio total
($514.782, el número que la clienta esperaba). Reescrita por completo:
ahora lee `Profesional.SaldoCuentaActual`/`SaldoCuentaAnterior` (según
si `periodo` es el período actual o no) y le REVIERTE cualquier
`HistorialPagos` ya imputado a ese `PeriodoImputado` exacto —
reconstruye así "lo que ese período aportó en total", que es lo que de
verdad hace falta acá (el saldo de cuenta ya absorbió ese aporte más
cualquier pago hecho desde entonces). Verificado exacto contra el caso
real: $514.782 → concepto 2 = $154.782, calzando con lo que esperaba la
clienta.

**Cuadro informativo redondeado**: mismo criterio exacto que
`Liquidacion.ajuste_redondeo`/`decimales_total_liquidacion` — `round()`
a un peso entero solo cuando `Configuracion.DecimalesTotalLiquidacion =
0` (confirmado con la configuración real de la clienta: cae en ese
caso, "$68617.60" sin redondear pasa a "$68618").

**Nuevo campo "Cantidad de horas por día a facturar"**: el campo que
antes se llamaba "Multiplicador del primer concepto" (default 12) — la
etiqueta cambia, el campo y su rol en la cuenta del primer concepto NO
(sigue siendo cantidad de días × ESTE número × valor hora).

**% de descuento dinámico**: `ConfiguracionMyrianCastro.Porcentaje
DescuentoCuadroInformativo` (antes un número fijo configurable) se
ELIMINA — se reemplaza por una consulta en vivo a `calcular_liquidacion`
del profesional/período configurados (`descuento_horas_pct`), así que
cambia solo si cambian las horas reservadas de la profesional, sin que
la clienta tenga que tocar nada a mano.

**R54 por defecto + persistencia entre avances de mes**:
`obtener_configuracion` resuelve `IdProfesional` a R54 SOLO en el alta
inicial de la fila singleton (nunca se re-impone después de que la
clienta elija otro profesional a mano); `ConfiguracionMyrianCastro` ya
era una tabla normal sin ningún `DELETE` en `avanzar_mes`, así que ya
sobrevivía — se suma un test que lo confirma explícitamente.

**Reubicación de layout**: `_armar_ui` pasa de una columna única a dos
columnas (`QHBoxLayout`) — izquierda: toda la configuración + Guardar/
Calcular; derecha (`stretch=1`): Concepto 1/Importe 1/Concepto 2/
Importe 2/Cuadro informativo/Generar facturas, con los tres cuadros de
texto más altos para aprovechar el alto de la pantalla sin escrolear.

Tests nuevos: `tests/test_facturacion_myrian_castro.py` (10: el bug de
los $1.112 con los números reales, no cuenta pagos de otro período, %
de descuento cambia con las horas reservadas, redondeo igual que
liquidaciones, R54 por defecto solo en el alta, configuración sobrevive
a un avance de mes); `tests/test_gui_myrian_castro.py` (2: profesional
por defecto R54, etiqueta nueva del campo de horas). pyflakes limpio en
`app/db/schema.sql`/`app/negocio/facturacion_myrian_castro.py`/`app/gui/
pantallas/facturacion_mensual.py` + los dos archivos de test. Captura de
pantalla (Qt offscreen) confirmando el layout de dos columnas y los
valores recalculados correctos contra el caso real.


## Deshacer: doble función según el nivel de la fila (Myrian Castro/Inquilinos)

> "Estoy pensando si me equivoco y mando eso a la solapa [Facturas para
> emitir] como lo revierto... Para mi con el botón 'Deshacer' sería lo
> ideal, tendría dos funciones, deshace cuando se pone el item en la
> lista, y revierte el estado cuando se baja como facturado o
> archivado, es decir mueve el item de nivel de acuerdo a donde esté
> parado." (pedido igual para Inquilinos: "Botón deshacer, analizar
> hacer lo mismo que sugerí con la solapa 'Myrian Castro'.")

`origen_generado_automaticamente(conn, fila)` nueva (`app.negocio.
facturacion_mensual`) — `True` solo para una fila "manual" simple (no
lista/acumulada) rastreada por `InstanciaFacturacionMyrianCastro`/
`InstanciaFacturacionInquilino`. Deliberadamente EXCLUYE las filas
"auto" del mecanismo general (Profesional/PersonaFamilia con "Incluir
en el listado de facturación"): esas se regeneran solas en cada
`actualizar()` vía `generar_instancias_facturacion`, así que "deshacer
su generación" sería un no-op confuso (reaparecerían de inmediato) —
la clienta solo pidió esto para los dos casos especiales con su propio
botón "Generar facturas" explícito.

`deshacer_generacion(conn, id_fila)` nueva borra el `RegistroFacturacion
Mensual` y su fila de instancia correspondiente en cualquiera de las dos
tablas de rastreo. En la GUI, `boton_deshacer` de "Facturas para
emitir" se habilita también para una fila Pendiente generada así
(antes solo para Facturado/Archivado) y `_deshacer` bifurca: Pendiente
→ confirma y llama a `deshacer_generacion` (saca la fila de la lista
por completo); cualquier otro estado → el comportamiento de siempre
(vuelve a Pendiente).

Tests nuevos: `tests/test_facturacion_mensual.py` (5: `origen_generado_
automaticamente` en sus cuatro casos —manual, auto, Myrian Castro/
Inquilinos, fila acumulada—, `deshacer_generacion` borra el registro y
su instancia); `tests/test_gui_facturacion_mensual.py` (incluido en la
suite de 105 passed de la ronda anterior). pyflakes limpio.


## Inquilinos: fix del bug de duplicado + renombre a "inmueble"

> "Al presionar el botón me genera un registro único los datos de un
> inquilino solo, sumando los dos importes que tengo cargados, tiene
> que salir uno por linea, cada uno con su importe... recordá que me
> tiene que arreglar este bug que me dejó en la lista unificado en un
> inquilino los dos importes."

Investigado: NO reproducible desde cero (`generar_facturas` llamado dos
veces seguidas actualiza en vez de duplicar, confirmado con un script
aislado). La BD real adjuntada tenía dos filas `RegistroFacturacion
Mensual` de $406.000 cada una para "Edgar Morales Huaman" (mismo CUIT)
sin NINGUNA fila de rastreo en `InstanciaFacturacionInquilino` — origen
exacto desconocido/no recuperable (probablemente de una build anterior
de la función, ya superada), pero `_acumular_manuales` (agrupa por CUIT+
Estado cuando la Relación acumula, que es el caso de "Inquilino") las
mostraba juntas en una sola fila con el importe sumado — el síntoma
exacto reportado.

**Fix:** `generar_facturas` ahora, antes de crear una fila nueva, busca
si existe un `RegistroFacturacionMensual` HUÉRFANO (mismo Fecha/CUIT/
Relación='Inquilino', sin ninguna fila de `InstanciaFacturacionInquilino`
que lo referencie) y lo "adopta" (lo actualiza y lo vincula) en vez de
crear uno nuevo — previene que un tercer click sobre datos ya corrompidos
sume un TERCER duplicado, y corrige el patrón hacia adelante. Las dos
filas ya duplicadas de la clienta no se tocan automáticamente (una
limpieza de datos reales sin confirmación explícita es demasiado
riesgosa) — se le indica que puede borrar la de más a mano desde
"Transferencias recibidas" → "Eliminar registro".

**Renombre "local" → "inmueble"** en los tres botones/etiquetas/
carteles de la solapa (`_DialogoConfiguracionInquilino`, tabla,
mensajes de éxito) — ningún cambio de columna/clave interna, solo
texto visible. "Generar facturas" ya tenía su cartel de éxito desde la
ronda en que se creó esta solapa (confirmado, sin cambio necesario) —
auditado de paso TODO el resto de los botones de acción del formulario
completo (Myrian Castro/IT Expert incluidos): todos ya tenían su
cartel, ninguno necesitó el agregado.

Tests nuevos: `tests/test_facturacion_inquilinos.py` (2: adopta un
huérfano en vez de duplicar —reproduce el caso real exacto—,
configuraciones sobreviven a un avance de mes); `tests/test_gui_
inquilinos.py` (1: botones/columna dicen "inmueble"). pyflakes limpio
en `app/negocio/facturacion_inquilinos.py`/`app/gui/pantallas/
facturacion_mensual.py` + los dos archivos de test.


## Rendición IT Expert SRL: reorganización completa de layout, diálogos nuevos y ajustes de PDF

Pedido más largo de la ronda, sobre la última solapa de Facturación
mensual — varios puntos distintos, todos sobre la misma pantalla:

**Layout** ("La etiqueta 'Período' ponela en negrita... abajo del
selector de período ubicame el botón 'Exportar a PDF'. A la derecha...
el resumen general... y a la derecha de eso el cuadro de
previsualización... La segunda tabla ampliala para que ocupe el ancho
de la pantalla... en la primera [tabla] deja la altura como para que
se vean tres registros sin escrolear, y en la segunda dale el resto del
alto"): `_armar_ui` reescrito con una fila superior de tres columnas
(Período+negrita+Exportar a PDF / Resumen general+% / Previsualización)
y, debajo, las dos tablas a ancho completo — `tabla_propias.
setFixedHeight(_alto_para_filas(self.tabla_propias, 3))` (mismo helper
ya usado en Llaves y otros conceptos, importado cross-módulo) y
`tabla_terceros` con `stretch=1` para reclamar el resto del alto
disponible del `QScrollArea`.

**Renombres**: "Facturas de Marcelo a Ariel" → "Facturas familiares a
IT Expert SRL" (GUI, ronda anterior) y, en esta ronda, el PDF saca sus
propios renombres ("Facturas propias"/"Facturas de terceros") — GUI y
PDF quedan con textos DISTINTOS a propósito, cada uno según lo que
pidió la clienta para ese lugar puntual.

**Diálogo de factura propia** (Emisor/Concepto): `combo_emisor` (antes
texto libre) ahora lista `PersonaFamilia` con Relación "Miembro de la
familia" (`opciones_emisor`, nueva), default "Marcelo Díaz" en un alta
nueva. `combo_modelo_concepto` nuevo ofrece los tres modelos prefijados
+ "Texto libre" — elegir un modelo PRECARGA el texto completo (con
"{mm-yyyy}" ya resuelto contra el período de la factura vía `texto_
concepto_facturar`); "Texto libre" no toca lo ya escrito. Fecha default
= último día del período (al revés del diálogo de factura de tercero,
que usa el PRIMER día — "en este caso" período anterior, confirmado con
la cita literal). `setMinimumWidth(560)` para que los tres modelos
completos entren legibles.

**Diálogo de factura de tercero** (columna "Detalle" + nombre de
comprobante): campo "Detalle" nuevo (`FacturaTerceroITExpert.Detalle`,
columna nueva — "para poner ahi lo que se está comprando") después de
"Emisor", en el diálogo Y en la tabla — el PDF NO la incluye (pedido
explícito: "así como está está bien"). Fecha default = PRIMER día del
período. El comprobante subido se renombra con el formato pedido,
"{yyyy-mm} - {Detalle} - {Emisor}{extensión real}" — `_nombre_base_
comprobante_tercero_it_expert` nueva (`app/negocio/archivos_
generados.py`, mismo criterio "se arriesga a un choque de nombre" ya
aceptado para Facturas emitidas); `ruta_comprobante_tercero_it_expert`/
`subir_comprobante_tercero_it_expert` cambian de identificar la fila
por su Id (ya no visible en el nombre) a identificarla por Período+
Detalle+Emisor, el mismo texto con el que se nombra el archivo.

**Previsualización de PDF, bug corregido**: "no estoy pudiendo ver el
contenido de un PDF que subí a modo prueba" — `_actualizar_preview`
solo intentaba `QPixmap(ruta)` (nunca decodifica un PDF, Qt no lo
soporta como imagen) y caía directo al nombre de archivo. Fix: para un
`.pdf`, usa `_pixmap_primera_pagina_pdf` (el mismo helper ya usado por
Archivos varios/Profesionales para miniaturas de PDF vía PyMuPDF,
importado cross-módulo) antes de caer al nombre de archivo.

**PDF, siete ajustes de formato**: título "RESUMEN {MES} {AÑO}" →
"RESUMEN PERÍODO {MM/YYYY}" con fuente más grande (`_titulo_grande`
nueva, mismo look que `encabezado()` pero con un tamaño propio de este
PDF, sin tocar la constante compartida `_NIVELES`); celdas "Total" de
las dos tablas combinadas (`SPAN`) en las primeras tres columnas,
alineadas a la izquierda, en mayúsculas; "Costo envíos"/"Otros
impuestos" se suman al "Resumen general" SOLO si no son cero ("lo que
está en cero no lo incluyas"); valores del resumen ya estaban alineados
a la derecha (confirmado, sin cambio); línea final del resumen en
mayúsculas (ya tenía negrita/fondo/texto blanco de una ronda anterior);
sobrescribir al regenerar el mismo período ya era el comportamiento
(confirmado, sin cambio).

Tests nuevos: `tests/test_rendicion_it_expert.py` (3: `opciones_emisor`
trae solo "Miembro de la familia", los tres modelos tienen clave propia
+ token "{mm-yyyy}"); `tests/test_gui_rendicion_it_expert.py` (9: Emisor
default Marcelo Díaz + fecha fin de mes en un alta nueva de factura
propia, modelo de concepto precarga el texto resuelto, factura de
tercero con fecha primer día del período, "Editar" precarga Detalle,
Agregar guarda Detalle y lo muestra en la tabla, el nombre del
comprobante subido usa Período+Detalle+Emisor, la previsualización
muestra una miniatura real de un PDF subido —con un PDF generado de
verdad vía reportlab, no un stub de bytes inválidos, para ejercitar de
verdad la rama de PyMuPDF—); `tests/test_archivos_generados.py` (5: el
nuevo esquema de nombre/búsqueda del comprobante de terceros, con y sin
Detalle); `tests/test_pdf_rendicion_it_expert.py` (2: título nuevo +
TOTAL combinado/sin Detalle/sin ítems en cero, costo envíos se incluye
solo si no es cero). pyflakes limpio en los siete archivos de `app/`
tocados (`app/gui/pantallas/facturacion_mensual.py`, `app/negocio/
rendicion_it_expert.py`, `app/negocio/archivos_generados.py`, `app/pdf/
rendicion_it_expert_pdf.py`, `app/gui/pantallas/imagenes.py` —solo el
import cross-módulo de `_pixmap_primera_pagina_pdf`—) + los cuatro
archivos de test. Captura de pantalla (Qt offscreen) del PDF generado
confirmando título grande, TOTAL combinado en mayúsculas a la
izquierda, y el resumen general con Costo envíos/Otros impuestos
incluidos (no cero en el caso de prueba) y la línea final en mayúsculas
sobre fondo naranja.


## Textos del sistema: suma de los textos prefijados de Myrian Castro/Inquilinos/IT Expert

> "Todos los textos prefijados que estamos trabajando en estas solapas
> si se puede incluílos dentro de los textos de sistema para que el
> operador los pueda editar en algún momento."

Tercera sección nueva en "Textos del sistema" ("FACTURACIÓN MENSUAL
(CASOS ESPECIALES)", `TEXTOS_FACTURACION_MENSUAL` — armada en `app.gui.
pantallas.textos_sistema`, NO en `app.negocio.plantillas_texto`, para
evitar un import circular: los tres módulos de negocio de estos casos
especiales ya importan `resolver_plantilla`/`sustituir_variables` de
ese módulo compartido para resolver cada texto en el momento de
generarlo, así que ese módulo no puede a su vez importarlos a ellos
para armar este listado): los tres textos de Myrian Castro (Concepto 1/
Concepto 2/Cuadro informativo), el concepto por defecto de Inquilinos
(ya no necesita escapar "{{mm-yyyy}}" como con `.format()` — `sustituir_
variables` deja cualquier variable no pasada tal cual, sin tocarla), y
los tres modelos de concepto de IT Expert (`MODELOS_CONCEPTO_FACTURA_
PROPIA` pasa de tuplas `(etiqueta, texto)` a `(clave, etiqueta, texto)`
para que cada modelo tenga su propia clave de "Textos del sistema").

Cada uno de los tres módulos de negocio (`facturacion_myrian_castro.py`/
`facturacion_inquilinos.py`/`rendicion_it_expert.py`) sigue guardando su
propia constante de texto de FÁBRICA (sin cambios), pero ahora la pasa
por `resolver_plantilla(conn, clave, DEFAULT)` antes de `sustituir_
variables` (en vez de un `.format()` directo) — una personalización
guardada desde "Textos del sistema" se refleja de inmediato la próxima
vez que se calcula/precarga ese texto, sin reiniciar el sistema.

Tests nuevos: `tests/test_facturacion_myrian_castro.py` (1, override se
refleja en `calcular_datos`); `tests/test_facturacion_inquilinos.py` (1,
override se refleja en `concepto_default`); `tests/test_gui_rendicion_
it_expert.py` (1, override se refleja al elegir un modelo); `tests/
test_gui_textos_sistema.py` (2: la sección nueva lista los 7 textos,
guardar/restablecer un override desde ahí). pyflakes limpio en los
cuatro archivos de `app/` tocados (`app/gui/pantallas/textos_sistema.
py`, `app/negocio/facturacion_myrian_castro.py`, `app/negocio/
facturacion_inquilinos.py`, `app/gui/pantallas/facturacion_mensual.py`)
+ los cuatro archivos de test.

Suite completa de la ronda: sin regresiones nuevas más allá de los
fallos ya documentados del sandbox/contenedor ("Fallos conocidos, del
sandbox/contenedor y no de la app", más arriba en este archivo).


## Myrian Castro/Inquilinos: bug real — las facturas generadas se fusionaban en una sola fila

Dos reportes de la clienta, con la misma causa de fondo:

> "Me hizo bien los cálculos, pero cuando pinche en el botón para
> generar las facturas me trasladó solo la del primer concepto, no la
> del segundo, me tendría que haber pasado ambas en registros
> distintos." (Myrian Castro)
>
> "Tengo bien precargados los inquilinos... Toco el botón y no hace
> nada, ni cartel alerta ni pasa los dos conceptos a la otra solapa."
> (Inquilinos)

Investigado contra el código real (no se pudo reproducir el segundo
reporte con un script aislado — el negocio de Inquilinos funciona bien
incluso con el escenario de huérfano ya documentado): el primero sí
tenía una causa concreta y reproducible. Las DOS facturas de Myrian
Castro (concepto 1/concepto 2) comparten CUIT, Relación ("Profesional
del espacio") y Estado ("Pendiente") — `_acumular_manuales`
(`app.negocio.facturacion_mensual`, pensada para "si un mismo CUIT
tiene varios movimientos... mostrar un solo registro con el
acumulado") las agrupaba en una sola fila con el importe sumado, sin
que ninguna de las dos se hubiera perdido realmente en la base — el
síntoma reportado ("me trasladó solo la del primer concepto") era
puramente de VISUALIZACIÓN, no de datos: las dos filas ya estaban bien
generadas y rastreadas por separado en `InstanciaFacturacionMyrianCastro`,
solo que `listar_facturacion` las mostraba fusionadas.

**Fix:** `_acumular_manuales` ahora excluye de la agrupación cualquier
fila rastreada por un caso especial (`origen_generado_automaticamente`,
ya existente — Myrian Castro/Inquilinos/Rendición IT Expert SRL, ver
`_TABLAS_INSTANCIA_CASO_ESPECIAL`) — estas filas ya son, por diseño,
conceptos a facturar individuales e independientes, nunca deben
fusionarse entre sí. Con el fix, no hizo falta ningún arreglo manual de
datos para este mes: las dos facturas de Myrian Castro ya estaban bien
generadas, solo mal mostradas — van a aparecer como dos filas
separadas la próxima vez que se abra "Facturas para emitir", sin tener
que volver a generar nada.

Sobre el reporte de Inquilinos ("no hace nada, ni cartel alerta"): no
se encontró una causa reproducible en el código — un script aislado con
el escenario exacto que describe la clienta (dos inquilinos
configurados, un registro huérfano con el importe de ambos sumado)
generó las dos facturas correctamente, sin excepciones. Posible que sea
el mismo síntoma de fusión visual que Myrian Castro (si el registro
huérfano terminó con el mismo CUIT que uno de los dos inquilinos
configurados) — ya resuelto de rebote por el mismo fix de arriba. Para
que CUALQUIER error futuro, sea cual sea su causa, se vea en vez de
desaparecer en silencio, los dos botones "Generar facturas" (y el nuevo
de "Rendición IT Expert SRL", ver más abajo) pasan de capturar solo
`ValueError` a capturar cualquier excepción y mostrarla con
`QMessageBox.critical` — un error no manejado en un slot de Qt no
propaga ni crashea, simplemente desaparece sin dejar rastro, que es
exactamente lo que describía la clienta. También se suma un chequeo
defensivo en `generar_facturas` de Inquilinos (`app.negocio.
facturacion_inquilinos`): si el inquilino vinculado a un local se borró
de la base (FK, no debería pasar desde la GUI), tira un `ValueError`
legible en vez de un `TypeError` críptico.

Sobre "No tengo opción de eliminar ese registro mal hecho, si lo
podría editar" — no es un bug: "Facturas para emitir" nunca tuvo un
botón "Eliminar" (solo Editar/Facturado/Archivar/X/Deshacer/CUIT/
Concepto) — eliminar un registro manual siempre se hizo desde
"Transferencias recibidas" (seleccionando la fila → "Eliminar
registro"). Se le aclara a la clienta en vez de agregar un botón
nuevo — no lo pidió explícitamente, y ya existe ese camino.


## Facturas para emitir: el botón "Concepto" ahora respeta el contenido de la solapa especial

Pedido explícito de la clienta:

> "En la solapa 'Facturas para emitir' si yo toco ese botón de copiar
> concepto me trae lo cargado en la ficha del profesional y no lo
> generado desde la solapa 'Myrian Castro'. Este es un caso especial,
> por eso tiene una solapa distinta, en este caso el contenido de la
> solapa especial 'pisa' a lo cargado en la ficha del profesional."

`_concepto_caso_especial(conn, id_registro, periodo)` nueva
(`app.negocio.facturacion_mensual`) — para un `RegistroFacturacionMensual`
rastreado por cualquiera de las tablas de un caso especial, resuelve el
concepto EN VIVO contra la fórmula propia de esa solapa (Myrian Castro:
`calcular_datos(conn, periodo).texto_concepto1`/`texto_concepto2` según
`NumeroConcepto`; Inquilinos: `texto_concepto_resuelto` de la
`ConfiguracionInquilino` vinculada; Rendición IT Expert SRL: el
`Concepto` ya guardado en la fila de `FacturaPropiaITExpert`) ANTES de
caer a `_concepto_desde_origen_por_cuit` (que solo mira
`ConceptoAFacturar` de la ficha). Import local a cada función (no al
principio del módulo) para evitar un import circular — los tres
módulos de los casos especiales ya importan de `facturacion_mensual.py`.
`_fila_desde_registro` pasa a intentar primero `_concepto_caso_especial`.

Tests nuevos: `tests/test_facturacion_mensual.py`
(`test_listar_facturacion_no_fusiona_filas_de_un_caso_especial_con_el_
mismo_cuit`, el caso real de Myrian Castro con el fix de arriba;
`test_concepto_de_fila_myrian_castro_pisa_al_de_la_ficha_del_
profesional`); `tests/test_facturacion_inquilinos.py` (el chequeo
defensivo del inquilino borrado); `tests/test_gui_myrian_castro.py`/
`tests/test_gui_inquilinos.py` (cartel crítico ante un error
inesperado). pyflakes limpio en `app/negocio/facturacion_mensual.py`/
`facturacion_inquilinos.py`/`app/gui/pantallas/facturacion_mensual.py`
y los cuatro archivos de test.


## Inquilinos: triple de alto en la tabla

Pedido explícito de la clienta: "Dale el triple de alto a la tabla
donde están los datos." `_PanelInquilinos.tabla` pasa de el alto
automático de Qt (sin ningún `setFixedHeight`, quedaba en unas pocas
filas visibles) a `self.tabla.sizeHint().height() * 3`, calculado una
sola vez al construir la tabla. Test nuevo: `tests/test_gui_
inquilinos.py` (`test_tabla_tiene_el_triple_del_alto_automatico_de_qt`).


## Rendición IT Expert SRL: comprobante en "Facturas familiares", previsualización ampliable, renombres, resumen alineado y botón "Generar facturas"

Pedidos explícitos de la clienta, varios sobre la misma solapa:

> "Que los botones de arriba de la tabla 'Facturas familiares a IT
> Expert SRL' sean los mismo e iguales que los que están arriba de
> 'Facturas por compras varias hechas por Marcelo'. Es decir agregá el
> botón de 'Subir comprobante' con el mismo comportamiento arriba de
> la primer tabla."

`_nombre_base_comprobante_propia_it_expert`/`ruta_comprobante_propia_
it_expert`/`subir_comprobante_propia_it_expert` nuevas (`app.negocio.
archivos_generados`) — mismo patrón exacto que las ya existentes para
"Facturas de terceros", identificando la fila por Comprobante (el
número de factura, hace ese rol de "Detalle" acá) + Emisor en vez de
Detalle + Emisor. Columna nueva "Comprobante" (Sí/No) en
`tabla_propias` (`_COL_P_COMPROBANTE_SUBIDO`) + botón
`boton_subir_comprobante_propia` (el viejo `boton_subir_comprobante`
de terceros se renombra a `boton_subir_comprobante_tercero` para
distinguirlos). El cuadro de previsualización, antes exclusivo de
"Facturas de terceros", ahora sirve a las dos tablas —
`self._preview_origen` (`("propia"|"tercero", fila)` o `None`) guarda
cuál de las dos cambió su selección por última vez; seleccionar en una
tabla sin deseleccionar la otra no pierde la previsualización vigente a
menos que las dos queden sin selección a la vez.

> "En el cuadro de previsualización de la factura lo mas que se pueda
> me gustaría si se puede que cuando paso el cursor por arriba
> preferentemente o si pincho en la imagen si no queda otra que
> seleccionarlo que se abra un cuadro flotante grande que ocupe el
> alto de la pantalla para ver la imagen mas grande, si luego corro el
> punto afuera de la imagen ahi ese cuadro vuelve a su estado
> original."

Hover elegido sobre click (la clienta lo marcó como preferencia:
"preferentemente"). `_EtiquetaPreviewAmpliable` nueva (`app.gui.
pantallas.facturacion_mensual`) — subclase de `QLabel` que dispara dos
callbacks del panel contenedor en `enterEvent`/`leaveEvent`:
`_mostrar_preview_ampliada` (usa el PIXMAP COMPLETO guardado por
`_actualizar_preview` en `self._pixmap_preview_completo`, no la
versión ya achicada a 180x180 del cuadro chico, que perdería calidad al
agrandarla — una ventana `QLabel` con `Qt.WindowType.ToolTip` sin
marco, escalada al 90% del alto de la pantalla y CENTRADA en ella, no
pegada al cuadro chico: si se superpusiera con él, el cursor "saldría"
del cuadro chico en cuanto la ventana grande aparece encima,
disparando `leaveEvent` y cerrándola de inmediato) / `_ocultar_preview_
ampliada` (cierra esa ventana al salir el cursor).

> "La etiqueta 'Facturas por compras varias hechas por Marcelo'
> cambiala a 'Facturas de terceros'." + (segundo mensaje) "la tabla
> 'Facturas familiares a IT Expert SRL' (renombrala a 'Facturas
> familiares' de paso esa tabla)."

Los dos subtítulos de tabla (`_subtitulo_seccion`) se renombran tal
cual se pidió — ningún cambio de columna/clave interna, solo texto
visible.

> "La alineación de los importes de la cuenta realizada en la sección
> 'Resumen general' que sea a la derecha, es decir todos los importes
> que se vean bien encolumnados, los centavos arriba de los centavos."
> + "El subtitulo final que dice 'SUBTOTAL ITEMS ANTERIORES' pasalo a
> fuente blanca."

`_recalcular_resumen` (`_PanelRendicionITExpert`) pasa de un `QLabel`
RichText con líneas de texto libre separadas por `<br>` (nunca alinea
columnas de verdad, por más que las etiquetas sean de distinto largo)
a una TABLA HTML (sí soportada por el subconjunto RichText de Qt) con
los importes en su propia celda `align="right"` — "los centavos arriba
de los centavos" resuelto de raíz, no con un truco de espaciado. La
fila final ("SUBTOTAL ITEMS ANTERIORES", en mayúsculas igual que el
PDF) usa `bgcolor="{COLOR_NARANJA}"` + texto en `<span style="color:
#FFFFFF;">` — mismo criterio visual exacto que ya tiene esa misma fila
en el PDF (`COLOR_NARANJA` == `COLOR_NIVEL_2` del PDF, confirmado que
son el mismo valor hex).

> (segundo mensaje) "Abajo del botón 'Exportar a PDF' agregame un
> botón que diga 'Generar facturas'. Similar comportamiento al de las
> solapas 'Myrian Castro' e 'Inquilinos'. Tiene que pasar los datos de
> las facturas detalladas en la tabla 'Facturas familiares a IT Expert
> SRL'... a la solapa 'Facturas para emitir'. En el proceso que tenga
> las precauciones que estoy pidiendo en las solapas de 'Myrian
> Castro' e 'Inquilinos', que pase todas las facturas y no solo una,
> si por un bug se pasó algo que quedó mal y luego se corrige que ese
> registro mal generado se pueda revertir, etc."

Tabla nueva `InstanciaFacturacionITExpert` (`IdFacturaPropiaITExpert`
ÚNICO, sin período en la clave — a diferencia de Myrian Castro/
Inquilinos, que repiten su propio Profesional/local período tras
período, cada fila de `FacturaPropiaITExpert` YA pertenece a un único
período propio y nunca se reusa para otro, así que alcanza con rastrear
por su id solo). `generar_facturas(conn, periodo)` nueva
(`app.negocio.rendicion_it_expert`) traslada TODAS las facturas de
"Facturas familiares" de ese período a `RegistroFacturacionMensual`,
idempotente por factura (un segundo click actualiza en vez de
duplicar) — el Emisor se resuelve contra `PersonaFamilia` (misma
Relación "Miembro de la familia" que ya usa `opciones_emisor`) para
CUIT/Condición fiscal; si no matchea a nadie, quedan en blanco sin
impedir la generación. Sumar esta tabla nueva a `_TABLAS_INSTANCIA_
CASO_ESPECIAL` (`app.negocio.facturacion_mensual`) habilita de rebote,
sin código adicional, tanto la exclusión de la fusión de filas (ver
arriba) como el "Deshacer" reversible que pidió la clienta ("que ese
registro mal generado se pueda revertir") — mismo mecanismo ya
construido para Myrian Castro/Inquilinos. Botón `boton_generar_
facturas` nuevo, debajo de "Exportar a PDF", mismo criterio defensivo
de excepciones (`QMessageBox.critical` ante cualquier error, no solo
`ValueError`) que los otros dos casos especiales.

Tests nuevos: `tests/test_archivos_generados.py` (6: carpeta/subir/leer
comprobante de factura propia); `tests/test_gui_rendicion_it_expert.py`
(9: botón nuevo habilitado/columna Comprobante, previsualización sirve
a las dos tablas, hover real vía `QEnterEvent`/`QEvent.Type.Leave`
abre/cierra el cuadro flotante, sin comprobante no hace nada, tabla con
importes alineados `align="right"`, subtotal con fondo naranja/texto
blanco, "Generar facturas" traslada a "Facturas para emitir", cartel
crítico ante error inesperado); `tests/test_rendicion_it_expert.py` (7:
`generar_facturas` crea un registro por factura/sin match de emisor
deja CUIT en blanco/idempotente/no mezcla períodos/concepto propio pisa
a la ficha/reversible con Deshacer). pyflakes limpio en los seis
archivos de `app/` tocados (`app/db/schema.sql`, `app/negocio/
archivos_generados.py`, `app/negocio/rendicion_it_expert.py`,
`app/negocio/facturacion_mensual.py`, `app/gui/pantallas/facturacion_
mensual.py`, `app/gui/estilos.py` — sin cambios, solo reusado
`COLOR_NARANJA` ya existente) + los cuatro archivos de test.

Suite de `test_facturacion_mensual.py`/`test_facturacion_myrian_
castro.py`/`test_facturacion_inquilinos.py`/`test_rendicion_it_
expert.py`/`test_gui_facturacion_mensual.py`/`test_gui_myrian_castro.
py`/`test_gui_inquilinos.py`/`test_gui_rendicion_it_expert.py`/`test_
archivos_generados.py`: 423 passed. Suite completa del proyecto: sin
regresiones nuevas más allá de los 10 fallos ya documentados del
sandbox/contenedor.


## Bug crítico: FK rota hacia "RegistroFacturacionMensual_vieja" + ajustes de Inquilinos/IT Expert SRL

Pedido explícito de la clienta, varios puntos sobre Facturación mensual
(con BD real adjuntada):

> "Formulario 'Facturación mensual' - Solapa 'Inquilinos': Reducí el
> alto de la tabla de manera que el botón 'Generar facturas' se vea
> dentro de la pantalla sin necesidad de escrolear."
>
> "Formulario 'Facturación mensual' - Solapas 'Myrian Castro' e
> 'Inquilinos': Pincho en el botón 'Generar facturas' y me sale un
> alerta que dice 'No se pudieron genarar las facturas . No such
> table: RegistroFacturaciónMensual_vieja'. Veo un registro en la
> tabla de Myrian Castro por $720.000, el doble de $360.000, una de
> las facturas, revisar. Veo un registro de Edgar por $812.000, la
> suma de los inquilinos, revisar."

**Causa raíz, confirmada contra la BD real adjuntada**: `_ampliar_
estado_registro_facturacion_a_invalido` (`app/db/migraciones.py`, la
migración que ensanchó `RegistroFacturacionMensual.Estado` para
incluir 'Invalido', ronda de "Facturas para emitir: botón X") hacía el
patrón estándar de este módulo (RENAME a "_vieja", CREATE con el CHECK
nuevo, copiar, DROP) SIN el resguardo que ya tiene `_permitir_
profesional_sin_apellido` para este mismo problema (`legacy_alter_
table = ON` + `foreign_keys = OFF`, con `conn.commit()` antes para
cerrar cualquier transacción implícita abierta — `PRAGMA foreign_keys`
es un no-op en medio de una transacción). Sin ese resguardo, el propio
`ALTER TABLE ... RENAME TO RegistroFacturacionMensual_vieja` reescribe
SOLO (comportamiento de SQLite, no de este código) la FK de cualquier
OTRA tabla que ya le apuntara en ese momento — confirmado contra
`sqlite_master` de la BD real: `InstanciaFacturacionMyrianCastro`/
`InstanciaFacturacionInquilino` (creadas en rondas ANTERIORES a esta
migración) quedaron con su FK reescrita a `REFERENCES "RegistroFacturacion
Mensual_vieja"(...)` — tabla que el DROP final de la migración borra
para siempre. `InstanciaFacturacionITExpert` (creada en una ronda
POSTERIOR a esta migración) nunca se vio afectada, por eso el error
solo se reportó en Myrian Castro/Inquilinos.

Con la FK rota, cada INSERT de rastreo en esas dos tablas (el mecanismo
de idempotencia de "Generar facturas") tira "no such table" al validar
la FK — pero el `RegistroFacturacionMensual` del concepto SÍ se llega
a crear (commit propio de `Repositorio.crear`) ANTES de que falle el
rastreo, así que cada click sin excepción visible (antes de la ronda
de "endurecer manejo de excepciones") dejaba un registro MÁS, sin
rastrear — exactamente los duplicados reportados ($720.000 = dos
registros de $360.000 del concepto 1 de Myrian Castro, nunca se llegó
a generar el concepto 2 completo; $812.000 = dos registros de
$406.000 de Edgar/Inquilinos) — `_acumular_manuales` los mostraba
fusionados por compartir CUIT+Estado, al no estar rastreados como
`origen_generado_automaticamente`.

**Fix de la causa**: `_ampliar_estado_registro_facturacion_a_invalido`
suma el mismo resguardo que `_permitir_profesional_sin_apellido`.
**Fix de lo ya roto**: `_corregir_fk_hacia_registro_facturacion_
mensual_vieja` nueva (`app/db/migraciones.py`) — genérica sobre QUÉ
tabla esté afectada (no hardcodea los dos nombres ya confirmados, por
si otra quedó con el mismo problema sin notarse): busca en
`sqlite_master` cualquier definición que mencione
"RegistroFacturacionMensual_vieja" y la reconstruye con la FK
corregida, mismo patrón rename-copiar-reemplazar con el mismo
resguardo. Idempotente.

**Fix de los duplicados hacia adelante**: `generar_facturas` de Myrian
Castro (`app/negocio/facturacion_myrian_castro.py`) suma la misma
"adopción de huérfanos" que ya tenía Inquilinos desde una ronda
anterior (mismo bug de origen, por eso ya existía ahí) — antes de crear
un registro nuevo para un concepto, busca un `RegistroFacturacionMensual`
huérfano (mismo Fecha/CUIT/Relación, sin ninguna instancia que lo
rastree) y lo ADOPTA. Verificado contra una copia de la BD real
adjuntada: con la FK ya arreglada, un solo click de "Generar facturas"
en Myrian Castro adopta los DOS huérfanos existentes (uno por
concepto, sin crear ninguna fila nueva) y los deja bien rastreados; en
Inquilinos, el mecanismo de adopción ya existente adopta uno de los
dos huérfanos de Edgar (el otro queda para que la clienta lo borre a
mano desde "Transferencias recibidas" → "Eliminar registro", mismo
criterio ya establecido en la ronda que creó esa adopción — no se
toca dato real sin confirmación explícita).

**Alto de la tabla de Inquilinos**: el triplicado literal de una ronda
anterior (`sizeHint() * 3`) dejaba "Generar facturas" fuera de pantalla
— se reemplaza por `_alto_para_filas(self.tabla, 5)` (mismo mecanismo
ya usado en Llaves/Reservas/IT Expert), un alto fijo en cantidad de
filas en vez de un múltiplo del alto automático.

Tests nuevos: `tests/test_migraciones.py` (3: la migración ensanchada
no rompe la FK de una tabla ya existente que le apunta, repara una FK
ya rota preservando los datos, idempotencia); `tests/test_facturacion_
myrian_castro.py` (1: adopción de los dos huérfanos del caso real);
`tests/test_gui_inquilinos.py` (actualizado: alto fijo de 5 filas en
vez del triple). pyflakes limpio en los cuatro archivos tocados
(`app/db/migraciones.py`, `app/negocio/facturacion_myrian_castro.py`,
`app/gui/pantallas/facturacion_mensual.py`) + los tres archivos de
test. Verificado paso a paso contra una copia de la BD real adjuntada
(no solo con tests sintéticos) antes de dar el fix por bueno.

### Rendición IT Expert SRL: diálogo de factura propia con Destinatario/CUIT destinatario/Cuenta receptora

Pedidos explícitos de la clienta sobre la misma solapa:

> "Cambiame el cuadro de diálogo de la primer tabla, que aparezca
> comprobante, Emisor, CUIT emisor, Destinatario (por defecto IT
> Expert SRL), CUIT destinatario (por defecto el CUIT de la empresa),
> Cuenta receptora."
>
> "Agregame los botones en ese cuadro con los modelos de concepto que
> te había pedido en las anteriores tareas." — ya estaban (combo
> "Modelo de concepto" de una ronda anterior); se confirma que sigue
> presente tras el rediseño, sin sacarlo.
>
> "Al ingresar a la solapa o al refrescar con F5 que por defecto el
> período seleccionado sea el anterior." — "al ingresar a la solapa"
> ya lo hacía `__init__`; esta solapa no tenía ningún `reiniciar()`
> todavía (F5 no hacía nada) — se agrega, resetea el período a
> "Anterior" (índice 1) sin tocar `showEvent` (que por diseño no
> resetea filtros al reingresar, mismo criterio de CLAUDE.md).
>
> "Al pasar la info a 'Facturas para emitir' que pase el nombre de la
> empresa en lugar del mío, el cuit de la empresa en lugar del mío, la
> relación de la empresa con nosotros, y la cuenta receptora
> vinculada."

**Decisión de diseño investigada antes de escribir código**: "IT
Expert SRL" YA está cargada como `PersonaFamilia` (catálogo "Empresas
y comercios", Relación "Empresa vinculada", con su CUIT real) —
confirmado contra la BD real adjuntada. Esto resuelve de raíz el
pedido sin necesitar ninguna configuración nueva: `opciones_
destinatario(conn)` nueva (`app/negocio/rendicion_it_expert.py`) lista
los nombres de esa categoría, mismo criterio que `opciones_emisor`
(Relación "Miembro de la familia") — "Destinatario" es un combo igual
de criterio, default "IT Expert SRL" si está cargada. `datos_persona_
familia(conn, nombre)` nueva resuelve CUIT/CondicionFiscal/Relacion en
vivo contra la `PersonaFamilia` de ese nombre — usada para mostrar
"CUIT emisor"/"CUIT destinatario" (dos `QLineEdit` de solo lectura en
el diálogo, actualizados al cambiar cada combo) y, más importante,
para `generar_facturas`.

`FacturaPropiaITExpert` suma dos columnas (`Destinatario`/
`CuentaReceptora`, vía `_COLUMNAS_NUEVAS` — ALTER TABLE simple, no
hace falta el patrón de recrear tabla) — el nombre elegido se guarda
por fila (igual criterio que `Emisor`: así un cambio futuro de cuál es
el destinatario "default" no corre el piso de facturas ya emitidas);
CUIT/CondicionFiscal/Relacion NUNCA se duplican, se resuelven siempre
en vivo. "CUIT emisor"/"CUIT destinatario" tampoco se guardan — son
de solo lectura, puramente informativos.

`generar_facturas` (`app/negocio/rendicion_it_expert.py`) se reescribe
para resolver Nombre/CUIT/CondicionFiscal/Relacion del DESTINATARIO
(antes resolvía del Emisor) y `TitularCuentaReceptora` de la
`CuentaReceptora` propia de la factura (antes quedaba siempre en
blanco) — conceptualmente, estas facturas se le emiten A la empresa
(quien tiene que devolver el reintegro), así que es su identidad la
que tiene sentido rastrear en "Facturas para emitir" (a quién hay que
cobrarle/reclamarle), no la del familiar que las emite.

Tests nuevos/actualizados: `tests/test_rendicion_it_expert.py`
(`_armar_it_expert` nuevo helper; los seis tests de `generar_facturas`
reescritos para afirmar Nombre/CUIT/Relación del destinatario, no del
emisor); `tests/test_gui_rendicion_it_expert.py` (6: default
Destinatario "IT Expert SRL", CUIT emisor/destinatario de solo lectura
y en vivo, Cuenta receptora en `valores()`, F5 resetea el período,
traslado a "Facturas para emitir" con la identidad de la empresa).
pyflakes limpio en los tres archivos de `app/` tocados (`app/db/
schema.sql`, `app/negocio/rendicion_it_expert.py`, `app/gui/pantallas/
facturacion_mensual.py`) + los tres archivos de test. Suite de
`test_facturacion_mensual.py`/`test_gui_facturacion_mensual.py`/`test_
facturacion_myrian_castro.py`/`test_gui_myrian_castro.py`/`test_
facturacion_inquilinos.py`/`test_gui_inquilinos.py`/`test_rendicion_
it_expert.py`/`test_gui_rendicion_it_expert.py`/`test_pdf_rendicion_
it_expert.py`/`test_pdf_facturacion_mensual.py`/`test_migraciones.py`:
403 passed.


## Transferencias recibidas: "Eliminar registro" avisa en vez de desaparecer en silencio sobre un registro de caso especial

Pregunta explícita de la clienta: "borrar los duplicados viejos de Edgar
en Transferencias recibidas y lo de Myrian para empezar de nuevo con el
pase de info a esa solapa, como hago?"

Investigado antes de responder: en la BD real, esos duplicados quedaron
SIN ninguna fila de rastreo (el bug de la FK rota, ver "Bug crítico" más
arriba, hacía que el INSERT en `InstanciaFacturacionMyrianCastro`/
`InstanciaFacturacionInquilino` nunca llegara a completarse) — así que
borrarlos a mano desde "Transferencias recibidas" → "Eliminar registro"
no choca con ninguna restricción, es el camino correcto y seguro para
este caso puntual.

**Bug real de rebote encontrado al investigar esto** (no reportado
todavía, pero con el mismo potencial de "desaparecer en silencio" que
los de la ronda de "Endurecer manejo de excepciones"): `_eliminar`
(`_PanelIngresoDatos`, `app/gui/pantallas/facturacion_mensual.py`)
llamaba a `repositorio.eliminar(id)` sin atrapar nada — con `PRAGMA
foreign_keys = ON` (la conexión real de la app), intentar borrar un
registro que SÍ está rastreado por `InstanciaFacturacionMyrianCastro`/
`InstanciaFacturacionInquilino`/`InstanciaFacturacionITExpert` tira
`sqlite3.IntegrityError` — y, al no atraparse en ningún lado, un error
no manejado en un slot de Qt no propaga ni crashea, simplemente
desaparece sin dejar rastro (mismo mecanismo ya documentado para
"Generar facturas"). El operador apretaría "Eliminar registro", vería
el cartel de confirmación "¿Eliminar este registro?", diría que sí... y
no pasaría nada, sin ningún aviso de por qué.

**Fix:** `_eliminar` atrapa `sqlite3.IntegrityError` y avisa con
`QMessageBox.warning`, indicando el camino correcto: el botón de
deshacer (↩) de ese registro en "Facturas para emitir" borra la fila Y
su vínculo juntos (`deshacer_generacion`, ya existente desde la ronda de
"Deshacer: doble función...").

**Respuesta a la clienta** sobre cómo borrar los duplicados de Edgar/
Myrian puntuales: desde "Transferencias recibidas", filtrar por Nombre o
CUIT, seleccionar cada fila duplicada y "Eliminar registro" — en su caso
funciona directo (están sin rastrear), y después puede volver a tocar
"Generar facturas" en "Myrian Castro"/"Inquilinos" para recrearlas
limpias.

Test nuevo: `tests/test_gui_facturacion_mensual.py`
(`test_eliminar_sobre_registro_de_caso_especial_avisa_en_vez_de_romper`
— genera un registro real vía "Myrian Castro" → "Generar facturas",
confirma que `_eliminar` no lo borra y muestra el aviso en vez de
fallar en silencio). pyflakes limpio en los dos archivos tocados. Suite
de `test_gui_facturacion_mensual.py`/`test_facturacion_mensual.py`/
`test_facturacion_myrian_castro.py`/`test_facturacion_inquilinos.py`/
`test_migraciones.py`: 313 passed.


## Transferencias recibidas: fix real — el botón "Eliminar registro" quedaba recortado fuera de pantalla (sin QScrollArea)

Pregunta explícita de la clienta tras la respuesta anterior: "No hay
botón eliminar registro como lo describís vos en el paso 3, cual sería
ese botón?"

Investigado: el botón SÍ existe en el código (abajo de "Crear", al lado
de "Editar registro"), pero `_PanelIngresoDatos` ("Transferencias
recibidas") era la ÚNICA solapa de "Facturación mensual" — y una de las
pocas pantallas de TODO el sistema — cuyo panel izquierdo (buscador +
formulario + los tres pares de botones + los cuatro filtros, una
columna larga) nunca estuvo envuelto en un `QScrollArea`, a diferencia
de la convención general de CLAUDE.md ("todo el panel... dentro de un
`QScrollArea`") y de las otras tres solapas de casos especiales de este
mismo archivo (Myrian Castro/Inquilinos/Rendición IT Expert SRL, que sí
lo tienen). Reproducido con una ventana de 1000x420: el contenido corta
justo después de "Relación", dejando "Titular cuenta receptora",
"Importe", "Crear" y la fila "Editar registro"/"Eliminar registro" por
completo fuera del área visible, SIN ninguna forma de desplazarse para
alcanzarlos — exactamente el síntoma que describió la clienta. Las
rondas anteriores que ajustaron esta solapa apuntaban a "que no haga
falta escrolear" en una ventana de tamaño normal, pero ninguna contempló
qué pasa en una ventana/resolución más chica que la usada para medir en
ese momento.

**Fix:** se envuelve TODO el contenido de la solapa (panel izquierdo +
tabla) en un `QScrollArea` (`setWidgetResizable(True)`, mismo patrón
"anidado" exacto que usa `PantallaCRUD`/`crud_generico.py` y las otras
tres solapas de casos especiales) — invisible en una ventana de tamaño
normal (no se nota ningún cambio visual), pero da una salida real
cuando el contenido no entra: aparece la barra de scroll y cualquier
control, por abajo que esté, queda alcanzable.

**Respuesta a la clienta**: el botón se llama igual, "Eliminar
registro", justo abajo de "Crear" y al lado de "Editar registro" (se
habilita recién al seleccionar una fila de la tabla) — si no lo veía
era porque la ventana no tenía alto suficiente para mostrar todo el
panel y no había forma de bajar; con este fix ya se puede scrollear
para llegar a él.

Verificado con capturas de pantalla (Qt offscreen) a 1000x420: sin el
fix el contenido corta antes de "Titular cuenta receptora"; con el fix
aparece la barra de scroll y, al bajarla al máximo, se ven "Editar
registro"/"Eliminar registro" y los cuatro filtros. pyflakes limpio en
`app/gui/pantallas/facturacion_mensual.py`. Suite de `test_gui_
facturacion_mensual.py`: 106 passed (sin regresiones por el cambio de
jerarquía de widgets — las mediciones de geometría de otros tests ya
existentes siguen dando igual, `mapToGlobal` resuelve la posición real
en pantalla sin importar el anidado nuevo).


## Facturas para emitir: doble fila de botones por columna (gana ancho para las columnas de datos)

Pregunta explícita de la clienta:

> "Consulta, para hacer la tabla mas visible, mas ancho de columna, se
> le puede dar mas alto a la fila y hacer una doble fila de botones al
> final de la linea para ganar ese espacio de ancho y redistribuirlo
> en las columnas..?"

Sí se pudo — los siete botones por fila (antes una columna cada uno:
Editar/Facturado/Archivar/X/Deshacer/CUIT/Concepto) pasan a cuatro
columnas de dos botones apilados cada una (la última, uno solo), mismo
orden de lectura de siempre leyendo cada columna de arriba hacia abajo
antes de pasar a la siguiente: Editar/Facturado, Archivar/X, Deshacer/
CUIT, Concepto. `_armar_botones_fila` (`_PanelListadoPorPeriodo`,
`app/gui/pantallas/facturacion_mensual.py`) arma cada columna con un
`QWidget`/`QVBoxLayout` propio en vez de pasarle el botón directo a
`setCellWidget`; `actualizar()` suma `self.tabla.resizeRowsToContents()`
al final del repoblado para que la fila crezca sola hasta el alto que
esos dos botones apilados necesitan, sin fijar ningún número a mano
(crece/encoge solo si el contenido cambia). Con 4 columnas de botones
en vez de 7, las columnas de datos (sobre todo "Nombre completo"/
"Titular cuenta receptora", que se estiran) ganan bastante más ancho
real.

Tests actualizados: `tests/test_gui_facturacion_mensual.py` — los
cuatro `cellWidget(fila, columna)` que antes devolvían el botón directo
ahora pasan por un helper nuevo (`_boton_de_fila(tabla, fila_idx,
columna, posicion=0)`, 0=botón de arriba/1=el de abajo dentro del
contenedor apilado) y `test_botones_de_fila_quedan_en_el_orden_pedido`
confirma que el orden de lectura (arriba→abajo, columna por columna)
sigue siendo el mismo de siempre. pyflakes limpio en `app/gui/
pantallas/facturacion_mensual.py` y el archivo de test. Captura de
pantalla (Qt offscreen) confirmando el layout nuevo con datos reales.
Suite de `test_gui_facturacion_mensual.py`: 106 passed.


## Facturas para emitir: botón "Acumular" + botón "Importe" nuevo + F5 a período anterior

Pedido, en el mismo mensaje, sobre Licencias/Aisladas (mismo criterio
de "no congelar" que Vacaciones) — ver `docs/historial/novedades.md`
— y sobre "Carga y control" de Control de pagos (foco por "Subir
comprobante de pago") — ver `docs/historial/control_pagos.md`.

**Facturas para emitir: botón "X" → "Acumular" + botón "Importe".**
Solo cambia el texto visible del botón que invalida/acumula (`_boton(
"Acumular", ...)` en vez de `"X"` — el método `_invalidar` y toda la
lógica de "Total para CF" quedan intactos). `importe_sin_formato
(importe)` nueva (`app/negocio/facturacion_mensual.py`) reusa
`formatear_moneda` y le saca el signo de moneda y el separador de
miles (`.replace("$ ", "").replace(".", "")`), conservando la "," 
decimal — mismo criterio argentino de todo el sistema. Botón nuevo
"📋 Importe" debajo de "📋 Concepto" (cuarta columna de botones pasa a
tener dos, como las otras tres), deshabilitado si `fila.importe is
None` (una fila automática no tiene Importe propio) — mismo criterio
que "Concepto".

**F5 en "Facturas para emitir": período anterior, no actual.**
`_PanelListadoPorPeriodo.reiniciar()` pasa de `setCurrentIndex(0)` a
`setCurrentIndex(1)` — mismo índice que el default de `__init__` desde
la ronda de "default período anterior". Revierte, solo para esta
solapa, el criterio general "F5 siempre resetea a 0" que regía antes
acá — pedido explícito y puntual de la clienta.

Tests nuevos/actualizados: `tests/test_facturacion_mensual.py` (2:
`importe_sin_formato` en sus dos casos); `tests/test_gui_
facturacion_mensual.py` (2 nuevos — botón "Acumular"/"Importe" en el
orden esperado, "Importe" copia sin signo/separador de miles,
deshabilitado para una fila automática —, más 2 tests existentes
actualizados al nuevo default de F5: `test_reiniciar_vuelve_el_
filtro_a_anterior_y_todos` —antes "...actual_y_todos"— y `test_f5_en_
facturas_para_emitir_resetea_tambien_el_orden_de_la_tabla` —datos
movidos a período anterior, coincidiendo con el nuevo default—).
pyflakes limpio en los dos archivos de `app/` tocados (`app/negocio/
facturacion_mensual.py`, `app/gui/pantallas/facturacion_mensual.py`) +
los dos archivos de test. Suite de `test_gui_facturacion_mensual.py`:
108 passed; suites relacionadas (Myrian Castro/Inquilinos/IT Expert):
62 passed.

## Facturas para emitir: corrección del botón "Importe" — separador decimal con punto (formato ARCA)

**Corrección inmediata de la clienta sobre el botón "Importe":**

> "Solo una correción más, el nuevo botón de copiar importe dentro de
> la solapa 'Facturas para emitir' que copie el importe como está,
> pero en lugar de la separación decimal con una coma que la haga con
> un punto, es la forma en que la toma la página de ARCA, que es donde
> pienso usar esa función."

`importe_sin_formato` pasa de conservar la "," decimal (criterio
argentino del resto del sistema) a reemplazarla por "." — agrega
`.replace(",", ".")` al final de la cadena de `.replace(...)` ya
existente, después de sacar el separador de miles (si se hiciera antes,
el "." del separador de miles terminaría pisado junto con el decimal).
"150000,00" pasa a copiarse como "150000.00" — formato que acepta la
página de ARCA, donde la clienta pega el valor. Tests actualizados
(mismos nombres, valores esperados con "." en vez de ","):
`tests/test_facturacion_mensual.py`
(`test_importe_sin_formato_quita_signo_de_moneda_y_separador_de_miles`/
`test_importe_sin_formato_sin_valor_devuelve_cero`); `tests/test_gui_
facturacion_mensual.py`
(`test_boton_importe_copia_el_numero_sin_signo_de_moneda_ni_separador_
de_miles`). pyflakes limpio en `app/negocio/facturacion_mensual.py` y
los dos archivos de test. Suite de `test_facturacion_mensual.py`/`test_
gui_facturacion_mensual.py`: 199 passed.
