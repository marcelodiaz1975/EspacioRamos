# Historial archivado — Archivos y listas: Gestor de archivos, tipo Enlace, Textos del sistema

Rondas de trabajo ya cerradas, movidas aquí desde CLAUDE.md para aligerar lo que se carga en cada sesión nueva (ver CLAUDE.md, sección "Historial archivado"). Contenido tal cual se escribió en su momento — el texto no se reescribió, solo se reubicó.

## Gestor de archivos (administrador de archivos, no un catálogo)

`app/gui/pantallas/imagenes.py` (título "Gestor de archivos", solapa
"Archivos del espacio" — hoy es la única; una eventual "Archivos de los
profesionales" quedó descartada, ver más abajo el criterio que se siguió
para la documentación de Profesionales en su lugar) sigue el mismo
lenguaje visual que los catálogos (filtros a la izquierda, tabla
escroleable a la derecha, botones debajo de los filtros, con más ancho
que el `resizeColumnsToContents` justo — mismo criterio que `novedades.
_ajustar_columnas`, con la columna Descripción todavía más generosa)
pero NO usa `PantallaCRUD`: no hay un cuadro de diálogo con campos de un
registro, es un administrador de archivos por alcance. Por lo mismo no
lleva los tres campos libres — no es un registro de catálogo. La tabla
tiene el ancho justo de sus columnas (sin stretch); el panel de vista
previa a la derecha es el que se estira y come el resto del ancho
disponible, para que no quede un espacio en blanco entre el final de la
tabla y el panel — pedido puntual de la clienta al revisar esta pantalla.

Tipo de archivo: además de imágenes (JPG/PNG) se pueden cargar
documentos (PDF/Word/TXT) — combo "Tipo de archivo" justo debajo de
Alcance (Imagen/Documento), que filtra la tabla y decide con qué
extensiones se abre el selector de archivo y qué lista de categorías se
ofrece al agregar. La distinción es pura extensión (`app.negocio.
imagenes.es_imagen`/`es_documento`), no hay columna propia en la base.
Vista previa: imágenes con QPixmap directo, PDF renderizando la primera
página con PyMuPDF (dependencia opcional en tiempo de ejecución — si no
está instalado cae al mensaje de "sin vista", no rompe la pantalla), TXT
mostrando las primeras líneas como texto. Word no tiene vista previa
todavía — mismo cartel "No hay vista disponible" que cualquier archivo
que no se pudo leer.

El alcance (`app.negocio.imagenes.ALCANCES`) tiene 5 niveles: "Espacio"
(imágenes generales del sistema, sin atarse a ningún edificio — logos,
flyers, banners), "Localidad" (referencia el catálogo `Localidad` de
arriba — mismo criterio de ID estable que el resto), "Edificio",
"Unidad" y "Consultorio". El combo Alcance define hasta qué nivel de la
cadena Localidad → Edificio → Unidad → Consultorio hace falta elegir un
valor concreto: los combos de nivel superior al elegido quedan
deshabilitados (si Alcance = "Espacio" los cuatro quedan grises; si
Alcance = "Unidad" se puede setear Localidad/Edificio/Unidad pero no
Consultorio). El valor que efectivamente determina qué imágenes se
listan/agregan es el del combo en el nivel EXACTO del alcance elegido —
los de niveles inferiores solo acotan en cascada las opciones de ese
combo (mismo criterio de cascada que Aumentos y descuentos). El combo
Localidad lista el catálogo completo (no solo las localidades que ya
tienen algún Edificio cargado).

El combo Alcance tiene además, como primera opción, "Todos los
archivos": lista TODAS las imágenes del sistema sin filtrar (Espacio,
todas las Localidades, todos los Edificios/Unidades/Consultorios
juntos), ordenadas por nivel (Espacio, Localidad, Edificio, Unidad,
Consultorio, en ese orden) y después por Descripción —
`app.negocio.imagenes.imagenes_todas`, con columnas propias (Alcance,
Localidad, Edificio, Unidad, Consultorio, además de Descripción/
Categoría/Principal/Activo) para poder distinguir cada fila. En este
modo los filtros en cascada y los botones Agregar/Subir/Bajar/Marcar
como principal quedan deshabilitados — no tiene sentido agregar o
reordenar sin haber elegido un alcance puntual; Eliminar/Activar-
Desactivar/Descargar siguen funcionando sobre la fila seleccionada.

Categoría y principal (pedido de la clienta al revisar esta pantalla):
cada alcance tiene, para cada tipo (Imagen/Documento), su propia lista
cerrada de categorías (`app.negocio.imagenes.
CATEGORIAS_IMAGEN_POR_ALCANCE`/`CATEGORIAS_DOCUMENTO_POR_ALCANCE`, ej.
Edificio-Imagen: "Fachada", "Ascensor"...; Unidad-Documento: "Planos de
instalación", "Habilitación"...; Espacio-Documento: "Manual del
usuario"...) que se elige en el cuadro "Agregar archivo"
(`_DialogoAgregarArchivo`) junto con un check "Marcar como principal".
Las categorías "Otras imágenes"/"Otros documentos" (siempre las últimas
de su lista, una por tipo) no tienen nombre propio: piden además un
detalle libre (`Imagen.EtiquetaLibre`) que se suma a la Descripción y al
nombre de archivo para poder identificarlas — el resto de las
categorías arma la Descripción sola, sin pedir nada más.

Dentro de cada (alcance, entidad, categoría) puede haber varios archivos
cargados, pero solo uno es el "principal" (`NumeroOrden = 1`): los demás
quedan de respaldo. Para promover uno ya cargado sin volver a subirlo
está el botón "Marcar como principal" en la lista (intercambia el orden
con el que era principal, que no se borra, solo pasa a ser uno más —
`app.negocio.imagenes.marcar_principal`). La Descripción y el nombre del
archivo en disco se arman solos como "{Alcance} - {Categoría} [-
{detalle}] - {Orden}" (`_descripcion_automatica`) y se recalculan/
renombran solos cada vez que el orden cambia (Subir/Bajar, Marcar como
principal) — pasando los archivos por un nombre temporal primero para
que un intercambio 1↔2 no pise el nombre del otro antes de liberarlo
(`_intercambiar_orden`).

`app.negocio.imagenes.obtener_principal(conn, categoria, ...)`: para
cuando algún PDF necesite buscar, por ejemplo, el logo — devuelve la
imagen principal de esa categoría en el nivel más específico indicado;
si es alcance Localidad y esa localidad no tiene ninguna marcada ahí,
cae al alcance Espacio (el logo general pisa por defecto, pero una
localidad con su propio logo usa el suyo). Edificio/Unidad/Consultorio
no tienen ese respaldo: si no cargaste una Fachada para ese edificio
puntual, no hay ninguna.

Botón "Descargar": copia el archivo de la imagen seleccionada a donde
elija el operador (selector nativo "Guardar como") — las imágenes en sí
siguen viviendo solo dentro de la carpeta base configurada, esto es
para sacar una copia hacia afuera cuando hace falta.

En disco, cada alcance guarda sus archivos en una carpeta separada
(`app.negocio.archivos_generados.carpeta_imagenes`): `Imagenes/Espacio`
para el nivel general, `Imagenes/{Alcance}_{Id}` para el resto (Id =
el ID interno de la tabla correspondiente, Localidad incluida).

## Gestor de archivos: tipo "Enlace" (videos de YouTube, etc.)

Pedido de la clienta, ya con la reorganización de formularios en curso
("¿se puede agregar tipo de archivo Enlace? Es para ir guardando los
enlaces de videos de YouTube que voy creando, como recorrido de las
unidades o consultorios en particular. Esos enlaces una vez
identificados se los pego por WhatsApp al interesado"). Antes de
implementar se consultaron tres decisiones abiertas (`AskUserQuestion`):

- **Alcance**: "todos los niveles" — Espacio/Localidad/Edificio/Unidad/
  Consultorio, los mismos 5 que Imagen/Documento (no solo Unidad/
  Consultorio, el ejemplo puntual de la clienta).
- **Acciones en la lista** (en vez de "Descargar" + vista previa de
  archivo, que no aplican a un enlace): "Copiar enlace" nomás — se
  descartó sumar además "Abrir enlace" (no lo pidió).
- **Varios enlaces por categoría**: "sí, como con las imágenes" — mismo
  mecanismo de orden/"principal" que Imagen/Documento, no "el nuevo
  reemplaza al anterior".

Mecánicamente (`app.negocio.imagenes`): "Enlace" se suma a
`TIPOS_ARCHIVO` como tercer tipo, con su propia
`CATEGORIAS_ENLACE_POR_ALCANCE` (una categoría con nombre propio por
nivel — "Recorrido de la unidad"/"...del consultorio"/"...del
edificio"/"...de la localidad", "Video institucional" para Espacio —
más "Otros enlaces" al final de cada lista, mismo patrón "Otras
imágenes"/"Otros documentos" con etiqueta libre obligatoria). Nombrado
de categorías a criterio propio, igual que el agrupamiento de solapas
de Configuración general en su momento — fácil de renombrar si la
clienta prefiere otra cosa, es solo texto en un dict.

Un enlace no se distingue por extensión (no tiene) sino por el prefijo
`http://`/`https://` (`es_enlace`) — mismo criterio "sin columna propia
en la base" que ya usaban Imagen/Documento entre sí.
`Imagen.RutaArchivo` guarda la URL tal cual en vez de una ruta de
archivo. `agregar_enlace` (paralela a `agregar_imagen`, sin copiar nada
a disco ni validar extensión/tamaño) escribe la fila con el mismo
mecanismo de orden/categoría/principal de siempre.

Ojo con `pathlib.Path` sobre una URL: `_sincronizar_descripcion_y_
archivo`/`_intercambiar_orden` (las dos únicas funciones que antes
convertían `RutaArchivo` a `Path` para renombrar el archivo en disco)
ahora cortan camino cuando `es_enlace(RutaArchivo)` da `True` — sin ese
corte, pasar "https://youtu.be/xyz" por `Path(...)` colapsa el "//"
después de "https:" a un solo "/", corrompiendo el enlace guardado
(confirmado con un test dedicado, `test_agregar_enlace_guarda_la_url_
sin_corromperla`). `eliminar_imagen` no necesitó ningún cambio: ya
comprobaba `Path(...).is_file()` antes de intentar borrar el archivo,
que para una URL da `False` sin más.

GUI (`_PanelGestorArchivos`): el combo "Tipo de archivo" no abre ningún
`QFileDialog` cuando está en "Enlace" — `_DialogoAgregarArchivo` suma un
parámetro `pedir_url` que agrega un campo de URL arriba de Categoría (se
pide ahí mismo, validada contra `es_enlace` antes de aceptar). El botón
"Descargar" pasa a "Copiar enlace" (copia la URL al portapapeles,
`QApplication.clipboard()`, mismo criterio de test que ya usaba Reservas
para su propio "copiar al portapapeles") mientras el Tipo de archivo
elegido sea Enlace, y vuelve a "Descargar" para Imagen/Documento — un
solo botón, cambia de texto y de acción según el combo
(`_al_cambiar_tipo`/`_descargar_o_copiar`). La Vista previa, para un
enlace, muestra la URL como texto ("Enlace:\n{url}") en vez de intentar
renderizar nada.

## Textos del sistema (mensajes automáticos y ayuda F1 editables)

Pedido de la clienta ("los mensajes que se generan en el centro de
mensajería y todo otro texto que se genere en el sistema quiero que sea
editable"), consultado antes de implementar (`AskUserQuestion`, tres
decisiones):

- **Alcance**: los 7 mensajes automáticos del Centro de mensajería
  (situación 1/2/3/5, envío de liquidación, mensaje grupal, recordatorio
  de fin de mes/Bordó) + la ayuda contextual F1 de cada pantalla —
  prosa simple, bajo riesgo. Quedan AFUERA de esta vuelta
  `mensaje_detalle_reserva_aislada` (arma listas de reservas/cargos/
  edificios con loops) y los textos de WhatsApp de Oferta/Disponibilidad
  (`generar_texto_oferta_busqueda`, loops de franjas) — misma
  complejidad estructural, candidatos a una vuelta aparte. Los PDFs
  (tablas de ReportLab, no texto libre) quedan fuera de cualquier vuelta
  de "texto editable" — es un proyecto de maquetación, no de redacción.
- **Condicionales**: el sistema sigue decidiendo CUÁNDO aparece una
  sección condicional (la línea de sobres solo si hay deuda, el bloque
  de feriados solo si hay alguno cargado) — a la plantilla le llega ya
  armada como una variable más (`{bloque_feriados}`, `{estado_cuenta}`),
  nunca como lógica editable dentro del texto. Evita que una plantilla
  mal escrita rompa quién recibe qué contenido, a costa de que la
  redacción de esos bloques en sí no sea editable en esta primera
  vuelta (ej. las 3 líneas de "FERIADOS MES DE..." del Mensaje grupal).
- **Ubicación**: quinta solapa de "Archivos y listas" (no una pantalla
  propia del menú, ni una solapa de Configuración general ni de Listas
  editables, pensada para valores cortos de catálogo, no párrafos).

### Mecanismo (`app/negocio/plantillas_texto.py`)

Reusa `sustituir_variables` (mudada acá desde `app.negocio.mensajes`,
reexportada ahí para no romper a quien ya la importaba de ese módulo) —
mismo patrón ya aprobado para `MensajePredefinido`, en vez de inventar
uno nuevo. Tabla nueva, `PlantillaTexto` (`Clave` única + `TextoPersonalizado`
opcional): sin alta/baja desde la GUI, los "slots" son un conjunto FIJO
que define el código. `resolver_plantilla(conn, clave, default)` — el
texto personalizado si existe, si no el de fábrica (hardcodeado como
`DEFAULT_*` en este módulo, extraído literal de las funciones viejas de
`mensajes.py`). `guardar_texto_personalizado(conn, clave, texto)` con
`texto` vacío/`None` BORRA la fila en vez de guardar una cadena vacía —
"nunca se personalizó" y "se personalizó a propósito como texto vacío"
son estados distintos.

Cada `mensaje_situacion_N`/`mensaje_grupal`/`mensaje_envio_liquidacion`/
`mensaje_recordatorio_fin_de_mes` (`app/negocio/mensajes.py`) pasa de
armar el string a mano a: calcular las mismas variables de siempre en
un `dict`, resolver la plantilla (personalizada o de fábrica) y
sustituir — mismo resultado exacto que antes cuando no hay
personalización (confirmado: los tests de redacción existentes
siguieron pasando sin tocarlos). `MENSAJES_EDITABLES` (lista de
`PlantillaMensaje`: clave, nombre legible, default, variables
disponibles) es el registro que lee la pantalla para armar su lista —
vive acá, no en `mensajes.py`, para que la GUI no tenga que importar ni
ejecutar ninguna función de armado solo para mostrar nombres/variables.

La ayuda F1 (`VentanaPrincipal._mostrar_ayuda`, `app/gui/main_window.py`)
pasa a resolver `resolver_plantilla(conn, f"ayuda:{seccion.nombre}",
seccion.ayuda or "...")` en vez de leer `seccion.ayuda` directo — la
clave usa el nombre de la `Seccion` del menú (mismo criterio que
`PermisoPantalla.NombrePantalla`, que ya identifica pantallas por su
nombre de menú en vez de un ID propio).

### GUI (`app/gui/pantallas/textos_sistema.py`, `_PanelTextosDelSistema`)

No usa `PantallaCRUD` (mismo criterio que Usuarios y permisos/Gestor de
archivos: no hay alta/baja, es edición de un conjunto fijo) — una lista
a la izquierda (`QListWidget`, ancho fijo 360px) agrupada en dos
secciones con separadores no seleccionables (mismo mecanismo
`Qt.ItemFlag.NoItemFlags` que ya usan los separadores de categoría del
menú lateral): "MENSAJES AUTOMÁTICOS" (los 7 de `MENSAJES_EDITABLES`) y
"AYUDA CONTEXTUAL (F1)" (una por cada `Seccion` recibida — mismo dato
`secciones` que ya le llegaba a "Archivos y listas" para el botón
"Manual del usuario" de Gestor de archivos, reenviado también acá).
Un ítem ya personalizado muestra "(personalizado)" al final de su
nombre en la lista.

A la derecha: nombre del texto elegido, una línea con las variables
disponibles (o "Este texto no tiene variables" para la ayuda F1, que no
tiene ninguna), el editor (`QPlainTextEdit`, precargado con el texto
EFECTIVO — personalizado o de fábrica) y dos botones del mismo ancho
(`botonPrimario`/`botonSecundario`): "Guardar" y "Restablecer al
original" (deshabilitado si no hay override para ese texto todavía).
"Restablecer" pide confirmación (se pierde la personalización) y borra
la fila en vez de guardarla vacía.

Guardarraíl liviano (no bloqueante): al guardar, si el texto tipeado
tiene algún `{token}` que no es ninguna de las variables disponibles
para ESE mensaje puntual, se avisa con un cartel Sí/No antes de guardar
igual — para avisar de un typo en el nombre de una variable (quedaría
visible tal cual en el mensaje real, sin reemplazar) sin impedir
guardar si la clienta de verdad quiere ese texto literal.

### Corrección de paso

El docstring de `mensajes_predefinidos.py` mencionaba una categoría
"Situaciones centro de mensajería" y una función `_DESCRIPCION_SITUACION`
que nunca llegaron a existir en el código (quedó de una etapa de diseño
anterior, nunca se corrigió) — se actualizó para apuntar a este
mecanismo nuevo (`PlantillaTexto`), que es el que realmente cubre ese
caso.

### Segunda vuelta: se suma `mensaje_detalle_reserva_aislada`

Pedido explícito de la clienta: sumar el octavo mensaje que había
quedado afuera de la primera vuelta por su complejidad estructural
(arma casi todo su cuerpo con loops — llaves, reservas, saldo, pagos,
ítems libres, reservas posteriores, edificios mencionados, nota de
sobres). Mismo criterio ya usado para `{bloque_feriados}` del Mensaje
grupal: en vez de dejar cada línea del cuerpo editable (lo que
rompería en cuanto cambiara algo que el código necesita seguir
calculando), todo ese cuerpo se le entrega a la plantilla como una
ÚNICA variable ya armada, `{detalle_items}` — no editable línea por
línea, solo reubicable dentro del texto. Lo que SÍ queda editable de
verdad es el encabezado: título ("DETALLE RESERVA {mes_mayus}") y
nombre del profesional (`{nombre_profesional}`).

`DEFAULT_DETALLE_RESERVA_AISLADA` (`app/negocio/plantillas_texto.py`):
`"DETALLE RESERVA {mes_mayus}\n{nombre_profesional}\n\n{detalle_items}"`
— reproduce exacto el formato de siempre (confirmado: los tests de
redacción existentes de `mensaje_detalle_reserva_aislada`, que no
personalizan nada, siguieron pasando sin tocarlos). `mensajes.py` pasa
de armar `lineas` con el encabezado adentro a arrancar esa lista vacía
(solo el cuerpo) y resolver la plantilla al final, igual que el resto
de los 7 mensajes ya editables.

Los textos de WhatsApp de Oferta/Disponibilidad (loops de franjas,
misma complejidad estructural) siguen sin ser parte de esta
funcionalidad — no fueron parte de este pedido.

Tests nuevos en `tests/test_plantillas_texto.py`:
`test_mensaje_detalle_reserva_aislada_solo_el_encabezado_es_editable`
(personaliza el encabezado, confirma que `{detalle_items}` sigue
armado por el código) y `test_mensaje_detalle_reserva_aislada_sin_
personalizar_sigue_igual_que_antes`. El conteo de `MENSAJES_EDITABLES`
en `test_claves_de_mensajes_editables_son_unicas` sube de 7 a 8.

### Tercera vuelta: se suma `oferta_busqueda_whatsapp` y auditoría de cierre

Pedido explícito de la clienta: sumar el texto de WhatsApp de "Oferta
de consultorios"/"Disponibilidad" (`generar_texto_oferta_busqueda`,
`app/negocio/oferta_busqueda_whatsapp.py`) — el otro candidato que había
quedado afuera de la primera vuelta, misma complejidad estructural que
`mensaje_detalle_reserva_aislada` — y de paso auditar el resto del
sistema por si quedaba algún otro texto generado que mereciera entrar a
"Textos del sistema", "así tenemos todo cubierto en este aspecto".

**Auditoría de cierre** (agente de exploración, sin escribir código):
barrido de todo `app/` fuera de `app/pdf/` buscando cualquier función
que arme y devuelva un texto de varias líneas pensado para ser leído/
copiado/enviado por la clienta a un profesional o a un tercero. Resultado:
ningún otro candidato real.
- `mensaje_conflicto_aislada` (`app.negocio.conflictos_aisladas`):
  cartel de error en un `QMessageBox.warning`, solo para la operadora,
  nunca se envía a nadie — mismo descarte que cualquiera de los demás
  carteles de advertencia/información sueltos por el sistema (no son
  "texto de fábrica" con una redacción fija que tenga sentido poder
  reescribir, son mensajes de validación puntual con datos en vivo).
- `texto_para_imprimir` de Placas (`app.negocio.placas`): no es prosa
  de fábrica — es el nombre estándar del profesional O un texto YA
  libre que la clienta tipea por placa (`NombreGrabado`); no hay nada
  fijo ahí que haga falta volver editable, el mecanismo de "texto
  libre por registro" ya cumple ese rol.
- PDFs (`app/pdf/`): quedan fuera de cualquier vuelta de esta
  funcionalidad — son tablas/Paragraphs de ReportLab, un proyecto de
  maquetación, no de redacción de texto corrido.
- Revisadas puntualmente y descartadas por ser resúmenes de datos para
  mostrar en una celda/tooltip, no mensajes: `app.gui.widgets.
  resumen_saldo` (etiquetas de saldo con color), `_texto_condiciones`
  de Lista de espera (resumen de filtros en una celda).

Con esto, "Textos del sistema" queda en 9 slots de mensaje (los 7 del
Centro de mensajería + `mensaje_detalle_reserva_aislada` +
`oferta_busqueda_whatsapp`) más la ayuda F1 de cada pantalla — no
queda pendiente ningún otro texto generado por el sistema con este
perfil.

**Mecánica de `oferta_busqueda_whatsapp`**: mismo criterio que
`mensaje_detalle_reserva_aislada` — el texto tiene tres secciones
armadas con loops (detalle de la búsqueda, listado de alternativas,
comentario de edificios/avisos) que se entregan a la plantilla como
tres variables de bloque ya resueltas (`{bloque_detalle_busqueda}`/
`{bloque_alternativas}`/`{bloque_comentario}`), nunca editables línea
por línea. Lo editable de verdad son los tres títulos en negrita de
WhatsApp ("*Búsqueda requerida por el profesional*", "*Detalle de la
búsqueda*", "*Listado de alternativas encontradas*"). El título propio
de la sección de comentario, "*Comentario*", queda DENTRO de
`{bloque_comentario}` (no como texto fijo aparte) — mismo truco que
`{bloque_feriados}` del Mensaje grupal: así toda la sección, título
incluido, desaparece junto cuando no hay ni edificios que aclarar ni
avisos. Los marcadores estructurales de WhatsApp (viñetas "- ", la
numeración "_Alternativa N_", la frase "Sin disponibilidad...") quedan
del lado del código, dentro de `{bloque_alternativas}` — el sistema
sigue decidiendo cuándo y cómo, nunca una plantilla mal escrita.

`DEFAULT_OFERTA_BUSQUEDA_WHATSAPP` reproduce exacto el formato de
siempre (confirmado: los 13 tests ya existentes de
`generar_texto_oferta_busqueda`, que no personalizan nada, siguieron
pasando sin tocarlos). `generar_texto_oferta_busqueda` pasa de armar
`lineas` a mano y unirlas con `"\n".join` a juntar cada sección en su
propia lista (`detalle_lineas`/`alternativas_lineas`/`comentario`),
resolver la plantilla y sustituir — mismo patrón que el resto de los
mensajes editables.

Tests nuevos en `tests/test_plantillas_texto.py`:
`test_oferta_busqueda_whatsapp_solo_los_titulos_son_editables`
(personaliza los tres títulos, confirma que los tres bloques siguen
armados por el código) y `test_oferta_busqueda_whatsapp_sin_
personalizar_sigue_igual_que_antes`. El conteo de `MENSAJES_EDITABLES`
sube de 8 a 9.

## Gestor de archivos: cartel de descarga exitosa + migración masiva de carpetas de imágenes (hilo nuevo, nov-2026)

Dos pedidos puntuales de la clienta sobre esta solapa.

**"Descargar"/"Copiar enlace" quedaban silenciosos al terminar** — a
diferencia de "Agregar archivo"/"Eliminar archivo", que ya mostraban
"Archivo agregado/eliminado con éxito". `_descargar()` (botón
"Descargar", copia el archivo al destino elegido) suma "Archivo
descargado con éxito." después de un `shutil.copy2` exitoso (nunca si
se cancela el diálogo "Guardar como" o si la copia falla — ahí ya
avisaba el `warning` de siempre); `_copiar_enlace()` (mismo botón, con
el texto cambiado a "Copiar enlace" para el tipo Enlace) suma "Enlace
copiado con éxito." Las acciones rápidas de la tabla (reordenar,
activar/desactivar, marcar principal) se dejaron como estaban —
silenciosas a propósito, no es el proceso del que habló la clienta.

**Migración masiva de carpetas de imágenes con formato viejo**:
pregunta de la clienta ("¿cómo hago para pasarlas al nuevo formato de
una manera sencilla?") sobre el cambio de formato de carpetas de
`docs/historial/catalogos.md` ("Carpetas de imágenes: formato con
Localidad..."), que hasta ahora solo migraba una carpeta a la vez,
cuando se accedía a ESE registro puntual (`carpeta_imagenes` ya hacía
la migración sola, pero había que entrar uno por uno a cada
Localidad/Edificio/Unidad/Consultorio para dispararla).

`resincronizar_carpetas_imagenes(conn)` (`app/negocio/
archivos_generados.py`) recorre TODOS los registros de los cuatro
alcances y, para cada uno que tenga una carpeta vieja en disco (basada
en ID, o — solo Consultorio — el formato descriptivo anterior con
guiones), dispara la misma migración que ya hacía `carpeta_imagenes`
registro por registro. No crea carpetas nuevas vacías para registros
que nunca tuvieron imágenes (a diferencia de llamar a `carpeta_
imagenes` directo, que siempre crea la carpeta si no existe) — solo
actúa cuando encuentra algo concreto para migrar. Se llama sola en
cada arranque (`app.db.init_db.init_database`, mismo criterio y mismo
lugar que `app.negocio.pagos.reconciliar_saldos_cruzados`) — no hace
falta ningún paso manual de la clienta: alcanza con reabrir el sistema.

Tests nuevos: `tests/test_gui_imagenes.py`
(`test_descargar_con_exito_muestra_cartel_de_operacion_exitosa`,
`test_descargar_sin_destino_elegido_no_muestra_cartel`,
`test_copiar_enlace_copia_la_url_al_portapapeles` extendido para
confirmar también el cartel), `tests/test_archivos_generados.py`
(`test_resincronizar_carpetas_imagenes_migra_los_cuatro_alcances_de_
una`, `..._migra_el_formato_anterior_con_guiones`, `..._no_crea_
carpetas_vacias`, `..._sin_carpeta_base_no_hace_nada`,
`test_init_database_resincroniza_carpetas_de_imagenes_al_reabrir_la_
base` — mismo patrón que el test de wiring de `reconciliar_saldos_
cruzados` en `test_pagos.py`).

## Gestor de archivos: columnas de la tabla al mínimo, "1" es la principal (hilo nuevo, nov-2026)

Pregunta de la clienta: "la foto principal sería la que enumera como
'1' en cada categoría?" — sí, confirmado directo en el código:
`_llenar_tabla_normal`/`_llenar_tabla_todos` arman la columna
"Principal" con `"Sí" if img["NumeroOrden"] == 1 else "No"`, y el
propio docstring del módulo (`app/negocio/imagenes.py`) ya lo documenta:
"el de orden 1 es el 'principal'".

Pedido explícito sobre las columnas de la tabla:

- **"Categoría"/"Principal"/"Activo" al mínimo de ancho, sin cortar el
  título**: ya estaban en `columnas_minimas` (sin el padding extra de
  `_PADDING_COLUMNA` que sí llevan el resto) "Orden"/"Principal"/
  "Activo" (vista por alcance) o "Consultorio"/"Principal"/"Activo"
  (vista "Todos los archivos") — faltaba sumar "Categoría". Bug real
  encontrado al implementar esto: `QTableWidget.resizeColumnsToContents()`
  mide el ancho necesario por el CONTENIDO de las celdas, no por el
  título del encabezado — con celdas cortas ("Sí"/"No", una categoría
  corta) pero un título más largo y en negrita ("Categoría"), el título
  quedaba cortado. `_ajustar_columnas` ahora calcula, para cada columna
  "mínima", el ancho real del título con `QFontMetrics` sobre la fuente
  REAL del encabezado (`tabla.horizontalHeader().font()`, ya con el
  peso que le aplica `estilos.py`) + un colchón chico
  (`_COLCHON_TITULO_COLUMNA`), y usa el máximo entre eso y el ancho que
  ya daba `resizeColumnsToContents()`.
- **Centrar "Principal"/"Activo"**: usan el helper ya compartido
  `item_centrado` (`app/gui/widgets/items_tabla.py`) en vez de un
  `QTableWidgetItem` liso (alineado a la izquierda por default).
- **Achicar "Descripción" lo necesario**: tenía un piso propio
  (`_ANCHO_MINIMO_DESCRIPCION`, 300px, pedido de una ronda anterior) más
  generoso que el resto de las columnas — se saca ese piso; Descripción
  queda con el mismo criterio que las demás columnas "con aire"
  (`resizeColumnsToContents` + `_PADDING_COLUMNA`), ni más ni menos.

Tests nuevos en `tests/test_gui_imagenes.py`:
`test_columnas_categoria_principal_activo_no_cortan_el_titulo`,
`test_principal_y_activo_quedan_centrados`, `test_descripcion_sin_
piso_minimo_artificial`.


## Gestor de archivos del espacio: layout en dos filas, tabla a todo el ancho (nov-2026)

Pedido explícito de la clienta sobre esta pantalla:

1. **Columnas "Unidad"/"Consul" (vista "Todos los archivos")**: "Unidad"
   pasa a mostrarse centrada (`item_centrado`, excepción puntual a la
   regla general de "texto a la izquierda" — igual que "Principal"/
   "Activo"). "Consultorio" se renombra a "Consul" y también queda
   centrada, con el mismo ancho mínimo (ajustado a la etiqueta) que ya
   tenían "Categoría"/"Principal"/"Activo" — ya estaba en
   `columnas_minimas`, solo cambió el texto del encabezado y la
   alineación de la celda (antes `item_numero`, right-aligned).

2. **Layout: de "filtros | tabla | vista previa" en una sola fila a dos
   filas.** Arriba, tres columnas de igual alto: filtros (antes
   mezclados con los botones en una sola columna, ahora separados),
   botones de acción (de "Agregar archivo" a "Manual del usuario") y
   Vista previa (la única con `stretch=1`). Abajo, la tabla sola,
   ocupando todo el ancho de la fila. `QHBoxLayout` ya estira sus
   widgets hijos directos al alto de la fila sin necesitar nada extra
   — alcanzó con que cada columna nueva tenga su propio `addStretch()`
   al final (antes solo existía uno, al final de la columna combinada)
   para que el contenido quede arriba y el alto de sobra no se reparta
   adentro de cada columna.

3. **La tabla pasa a ocupar todo el ancho disponible de la pantalla**
   (antes quedaba con `setFixedWidth` al ancho justo de sus columnas, y
   el ancho sobrante se lo llevaba la Vista previa, que compartía fila
   con ella) — al vivir ahora en su propia fila, sin nada al lado, el
   ancho sobrante lo reparte ella misma entre sus columnas. Pedido
   explícito: "Descripción" es la que puede tener más ancho, y el resto
   del sobrante se reparte entre las otras columnas.

   `_ajustar_columnas` (`app/gui/pantallas/imagenes.py`) ya no fija el
   ancho de la tabla — calcula el ancho natural de cada columna como
   antes (contenido + `_PADDING_COLUMNA`, o el piso de la etiqueta para
   las columnas "mínimas") y después reparte lo que sobra
   (`disponible = tabla.viewport().width()` menos la suma de los
   anchos naturales) con la nueva `_repartir_sobrante` (función pura,
   sin nada de Qt, separada a propósito para poder testearla con
   números simples): la mitad entera del sobrante va completa para
   "Descripción", la otra mitad se reparte en partes iguales entre el
   resto de las columnas que NO son "mínimas" (esas se quedan siempre
   en su ancho mínimo) — sin ninguna otra columna así (caso típico de
   la vista por alcance, donde las únicas columnas no-mínimas son
   "Orden"/Descripción), "Descripción" se lleva el sobrante entero. Sin
   sobrante (ventana angosta), no se reparte nada — "Descripción" sigue
   sin ningún piso artificial propio, ni éste ni ningún otro.

   Nueva `_TablaConAnchoDinamico` (subclase mínima de `QTableWidget`
   que notifica a un callback en cada `resizeEvent`): como la tabla
   recién conoce su ancho real disponible después de que termine de
   resolverse el layout (en la construcción, y de nuevo si se
   redimensiona la ventana — no alcanza con calcularlo una sola vez al
   cargar los datos), `_PanelGestorArchivos._reajustar_ancho_tabla`
   vuelve a llamar a `_ajustar_columnas` con el `indice_descripcion`/
   `columnas_minimas` de la vista activa (guardados como atributos de
   instancia en `_llenar_tabla_normal`/`_llenar_tabla_todos`) cada vez
   que la tabla cambia de tamaño.

Tests actualizados/nuevos en `tests/test_gui_imagenes.py`:
`test_panel_izquierdo_tiene_fondo_blanco_no_gris` (ahora espera 3
`panelSolapa` anidados, no 2, por la columna nueva de botones);
`test_descripcion_sin_piso_minimo_artificial_sin_sobrante_que_repartir`
reemplaza al viejo `test_descripcion_sin_piso_minimo_artificial` (que
asumía que la tabla nunca podía crecer más allá de su ancho natural —
ya no es así a propósito); `test_repartir_sobrante_*` (cinco casos,
función pura, sin Qt: mitad a Descripción + resto parejo, reparto del
residuo cuando no divide exacto, sin otras columnas, columnas mínimas
excluidas, sobrante cero o negativo); `test_tabla_crece_para_ocupar_
todo_el_ancho_disponible` (integración real, mostrando la pantalla a
un ancho generoso).

## Ventana principal: mitigación de "no abre realmente maximizada" (nov-2026)

Bug real reportado por la clienta, intermitente, en su PC con Windows:
"a veces veo que cuando ingreso al sistema no abre con la pantalla
maximizada... al presionar el botón de minimizar y maximizar ahí se
acomoda". Clásico de Windows/Qt: `showMaximized()` llamado sobre una
ventana recién creada, en el mismo instante en que se construye, puede
calcular mal el "ancho disponible de la pantalla" (`availableGeometry`)
si Windows todavía no terminó de asentar la ventana nueva — minimizar y
volver a maximizar fuerza a recalcular contra la geometría ya resuelta.

Mitigación en `gui_main.main()`: `ventana.showNormal()` + `app.
processEvents()` ANTES de `ventana.showMaximized()` (antes se llamaba
`showMaximized()` directo apenas construida) — le da a Windows una
ventana ya mostrada y asentada contra la que calcular el maximizado,
en vez de pedírselo en el mismo golpe que la crea. No reproducible en
este sandbox Linux (el bug es puntual de Windows, y `main()` no es
testeable sin una base real + diálogo de login, mismo criterio ya
documentado para el resto de lo que pasa ahí) — queda como mitigación
de buena fe hasta que la clienta confirme si sigue pasando.

## Gestor de archivos del espacio: columnas más anchas, Vista previa sin tamaño fijo (nov-2026)

Ajuste puntual sobre el layout en dos filas de la ronda anterior:

1. **Filtros y botones (columnas 1 y 2) un poco más anchos**:
   `_ANCHO_CAMPO` sube de 240 a 270 — como todos los combos/botones de
   las dos columnas usan esa misma constante, el cambio las ensancha
   a las dos de una.

2. **Vista previa (columna 3) deja de tener tamaño fijo (400x400) y se
   estira hasta el borde de la pantalla**, para no tener que escrolear.
   `self.etiqueta_preview` pasa de `setFixedSize` a `setMinimumSize`
   (`_ANCHO_MINIMO_PREVISUALIZACION`/`_ALTO_MINIMO_PREVISUALIZACION`,
   un piso para que no quede degenerada) + `stretch=1` dentro de su
   propio layout — así ocupa todo el ancho que le deja su columna y
   todo el alto que le deje la fila.

   Como ya no tiene un tamaño fijo, la imagen/PDF que tenga cargada en
   ese momento necesita volver a escalarse cada vez que cambia de
   tamaño (si no, se queda con el tamaño de cuando se seleccionó el
   archivo) — nueva `_EtiquetaConAnchoDinamico` (subclase mínima de
   `QLabel`, mismo patrón que `_TablaConAnchoDinamico` de la ronda
   anterior: notifica a un callback en cada `resizeEvent`). El panel
   guarda el pixmap SIN escalar (`self._pixmap_original`) para poder
   reescalarlo las veces que haga falta sin perder calidad — reescalar
   la versión ya escalada, en vez de la original, iría degradándola en
   redimensionados sucesivos.

3. **Bug real encontrado al medir la pantalla ya armada**: la fila de
   arriba terminaba más alta que lo que de verdad necesitaban filtros/
   botones — Vista previa (ahora con `stretch=1` en su propio layout)
   estaba, de rebote, absorbiendo el alto de sobra que el
   `QScrollArea` (`setWidgetResizable(True)`) le fuerza a `contenido`
   cuando la ventana es más alta que el contenido natural, en vez de
   que ese sobrante se lo llevara la tabla de abajo. Se corrigió
   dándole el `stretch=1` explícito a `self.tabla` en
   `layout_contenido` (antes sin stretch) y dejando `fila_superior`
   sin stretch (antes tampoco lo tenía, pero sin nadie más
   reclamándolo, el sobrante terminaba repartiéndose para cualquier
   lado) — ahora la fila de arriba se queda en su alto natural
   (filtros o botones, el que sea más alto) y la tabla se lleva
   cualquier alto de sobra, pedido explícito de la clienta ("la altura
   que te la defina lo que ocupan los botones o los filtros... luego
   de ahí para abajo acomodás la tabla").

Tests nuevos en `tests/test_gui_imagenes.py`:
`test_anchos_de_filtros_y_botones_son_mas_generosos`,
`test_vista_previa_no_tiene_tamano_fijo_se_estira_al_ancho_disponible`,
`test_alto_de_la_fila_superior_lo_define_filtros_o_botones_no_vista_
previa`, `test_vista_previa_reescala_la_imagen_al_cambiar_de_tamano`.

## Gestor de archivos del espacio: "Categoría" al doble, "Unidad" al mínimo (nov-2026)

Pedido explícito de la clienta sobre la vista "Todos los archivos":
"Dale el doble de ancho a la columna 'Categoría', ajustá al mínimo el
ancho de la columna 'Unidad' para que entre la etiqueta sin cortar, si
falta algo mas de ancho sacáselo a la columna 'Descripción'".

`_ajustar_columnas` (`app/gui/pantallas/imagenes.py`) suma un parámetro
`columnas_dobles`: después de repartir el sobrante igual que siempre
(ver ronda anterior, `_repartir_sobrante`), cada columna de esa lista
se duplica, descontándole ese mismo extra a `indice_descripcion` — nunca
al resto de las columnas, tal cual pidió la clienta ("si falta algo
más de ancho, sacáselo a Descripción"). Como las columnas de
`columnas_dobles` siempre están también en `columnas_minimas` (nunca
las toca el reparto del sobrante), el ancho de partida para duplicar es
siempre el mínimo que ya tenían (ajustado al título del encabezado, no
al contenido) — "Categoría" en ambas vistas (`_llenar_tabla_normal` y
`_llenar_tabla_todos`), "Unidad" sumada a `columnas_minimas` solo en la
vista "Todos los archivos" (es la única que tiene esa columna).

Tests nuevos en `tests/test_gui_imagenes.py`:
`test_ajustar_columnas_duplica_columnas_dobles_restandole_a_descripcion`
(mecanismo puro, con una tabla chica armada a mano) y
`test_unidad_y_categoria_vista_todos_los_archivos` (integración, sobre
el panel real).

## Textos del sistema: lista a 2/3, editor a 1/3 (nov-2026)

Pedido explícito de la clienta: "Dale mas ancho a la primer columna,
que quede dos tercios del ancho la primer columna y un tercio del
ancho de la pantalla el cuadro de la vista del contenido". Antes la
lista (`self.lista`, izquierda) tenía un ancho FIJO (`setFixedWidth`,
360px) y el editor (derecha) se llevaba todo el resto vía `stretch=1` —
en una ventana ancha quedaba al revés de lo pedido: la lista angosta y
fija, el editor llevándose casi toda la pantalla.

`_PanelTextosDelSistema._armar_ui` (`app/gui/pantallas/textos_
sistema.py`) saca el `setFixedWidth` de `self.lista` y pasa a repartir
el ancho entre `panel_izquierda`/`panel_derecha` con factores de
stretch de `QHBoxLayout` (`_STRETCH_LISTA = 2`, `_STRETCH_EDITOR = 1`)
en vez de un ancho en píxeles — proporción, no un valor fijo, así que
se mantiene 2:1 sea cual sea el tamaño real de la ventana. Un widget
con `setFixedWidth` no responde a los factores de stretch de su layout
(tiene política de tamaño Fija, el layout no lo puede estirar más allá
de eso), por eso había que sacarlo del todo, no solo ajustar el número.

Test nuevo: `tests/test_gui_textos_sistema.py::
test_lista_ocupa_dos_tercios_y_editor_un_tercio` (resize a 1500×800,
confirma que la proporción real cae entre 0.60 y 0.70).

## Rutas de los archivos: separar "{Espacio}" de "Módulo personal y familiar"

Pedido explícito de la clienta (sobre la importación de extractos
bancarios para Facturación mensual, que queda en stand by — ver más
abajo): "tendría en principio dos carpetas con los nombres de las
secciones que tengo en el menú lateral actualmente... 'Espacio Ramos
Consultorios' y 'Módulo personal y familiar'... el del espacio puede
llegar a cambiar si dentro de parámetros cambio el nombre del espacio
en algún momento. En ese momento habría que renombrar la carpeta." Y,
sobre el resto de #205 una vez separado el tema de la importación:
"Prefiero dejar stand by el tema de la importación por el momento,
avanzá con el resto, reestructuración, nuevo formulario y solapas,
etc. Cualquier duda decime."

Hasta esta ronda, todo lo que genera el sistema (Propuesta,
Disponibilidad, liquidaciones de Profesionales, imágenes, etc.) vivía
directo bajo la carpeta base configurada en Configuración general
("Archivos varios", "Profesionales", ...). Ahora esas carpetas pasan a
vivir dentro de `{base}/{NombreEspacio}/...` — `{NombreEspacio}` es
`Configuracion.NombreEspacio` tal cual lo escribió la clienta (sin
mayúsculas forzadas, eso es solo cosmético del menú lateral), saneado
para nombre de carpeta; sin configurar todavía, cae al mismo fallback
que usa el menú ("Sistema DF"). Se renombra sola si se cambia
`NombreEspacio` desde Configuración general (`renombrar_carpeta_
espacio`, hook de `ConfiguracionGeneral._guardar`) y se muda sola, en
cada arranque, lo que ya estaba generado antes de esta ronda
(`migrar_estructura_espacio`, llamada desde `init_database` ANTES de
`resincronizar_carpetas_imagenes`). "Módulo personal y familiar" queda
preparada como la segunda carpeta, con nombre FIJO (coincide con el
literal de esa categoría del menú) — ahí viven, de esta misma ronda,
"Comprobantes de pagos" y "Factura maestra" (ver debajo).

Todo esto nuevo (`carpeta_espacio`, `carpeta_modulo_personal`,
`migrar_estructura_espacio`, `renombrar_carpeta_espacio`) vive en
`app/negocio/archivos_generados.py`, mismo módulo que ya tenía el resto
de las rutas generadas — ver su docstring para el detalle completo de
la estructura de carpetas y las garantías de cada función. Tests:
`tests/test_archivos_generados.py` (16 tests nuevos sobre `{Espacio}` +
toda la suite existente actualizada para la carpeta intermedia nueva).


## Reestructuración de rutas: actualización de la suite existente

Como consecuencia de "{Espacio}" (arriba), cualquier test que ya
armaba una ruta esperada tipo `tmp_path / "Archivos varios" / ...` o
`tmp_path / "Profesionales" / ...` necesitaba la carpeta intermedia
nueva (`"Sistema DF"`, el fallback real para un `conn` de test que
nunca configura `NombreEspacio`). Se actualizaron, sin cambiar ninguna
garantía que ya probaban: `tests/test_archivos_generados.py`, `tests/
test_catalogos.py`, `tests/test_gui_archivos_varios.py`, `tests/
test_gui_imagenes.py`, `tests/test_gui_liquidacion.py`, `tests/
test_gui_oferta.py`, `tests/test_gui_pagos.py`, `tests/test_gui_
placas.py`, `tests/test_liquidaciones.py`, `tests/test_profesionales.py`,
`tests/test_avance_mes.py`. Suite completa: 3552 passed, 10 failed —
los 10 son exactamente los ya documentados en "Fallos conocidos,
del sandbox/contenedor y no de la app" (7 de calibración de fuentes +
3 de `test_avance_mes.py` por el reloj real), ninguno nuevo.

Pendiente de #205 (a pedido explícito de la clienta, implementado en
orden): Facturación mensual (BD Personas, nuevos campos en la ficha de
Profesional, pantalla nueva con solapas "Ingreso de datos"/"Listado por
período") — la importación de extractos bancarios queda en stand by,
el resto se retoma en la próxima ronda.


## Hotfix: `migrar_estructura_espacio` tiraba abajo el arranque en Windows

Bug real reportado por la clienta, con captura de pantalla y traceback,
al abrir el sistema por primera vez después de la ronda de "Rutas de
los archivos":

```
PermissionError: [WinError 5] Acceso denegado:
'D:\Programas\SistemaDF - Archivos\Profesionales' ->
'D:\Programas\SistemaDF - Archivos\Espacio Ramos Consultorios\Profesionales'
  File "app\negocio\archivos_generados.py", line 211, in migrar_estructura_espacio
  File "app\negocio\archivos_generados.py", line 374, in _mover_contenido_carpeta
  File "pathlib\__init__.py", line 1277, in rename
```

Investigado: `_mover_contenido_carpeta` (compartida por `migrar_
estructura_espacio`, `renombrar_carpeta_espacio` y el resto de los
`renombrar_carpeta_imagenes_*`/`renombrar_carpeta_profesional`) hacía
`origen.rename(destino)` sin atrapar nada cuando `destino` todavía no
existía — el camino rápido, el que toma CUALQUIER instalación existente
en su primer arranque después de esa ronda. En Windows, renombrar una
carpeta ENTERA puede tirar `PermissionError` si el Explorador, un
antivirus, OneDrive, etc. la tiene abierta/bloqueada en ese instante —
mismo tipo de bloqueo que ya se había documentado (y resuelto) para el
`rmdir()` de `_migrar_carpeta_imagenes_al_nivel_viejo`, pero acá nadie
lo atrapaba, y como esto corre en CADA arranque (`init_database`), la
excepción sin atrapar tiraba abajo el arranque entero de la
aplicación — justo lo que el propio docstring de la función ya decía
que tenía que evitar ("Pedido explícito: que esto no haga explotar el
sistema la primera vez que se abre"), sin que el código lo cumpliera
de verdad todavía.

**Fix**, en dos capas:
1. `_mover_contenido_carpeta`: si `origen.rename(destino)` tira
   `OSError`, en vez de propagarlo cae al mismo camino que "destino ya
   existe" (mover archivo por archivo con `shutil.move`) — un lock
   sobre la carpeta ENTERA no necesariamente bloquea cada archivo
   individual uno por uno. Si algún archivo puntual sigue bloqueado
   incluso así, se lo deja en `origen` (se reintenta solo en el
   próximo arranque, mismo criterio que el resto de las migraciones de
   este módulo) en vez de interrumpir el resto del proceso — y el
   `rmdir()` final también queda atrapado, por la misma razón que ya
   tenía `_migrar_carpeta_imagenes_al_nivel_viejo`.
2. `migrar_estructura_espacio`: cada una de las cuatro carpetas del
   loop ("Profesionales", "Archivos varios", "Imagenes", "Liquidaciones
   simuladas") se intenta por separado, atrapando `OSError` — que una
   siga sin poder migrarse no tiene que impedir que las demás sí lo
   hagan, ni tirar abajo el arranque.

Arreglado en el mecanismo COMPARTIDO (`_mover_contenido_carpeta`), no
solo en `migrar_estructura_espacio`: `renombrar_carpeta_espacio` y los
`renombrar_carpeta_imagenes_*`/`renombrar_carpeta_profesional` quedan
cubiertos de rebote, sin tocarlos — la misma clase de bloqueo de
Windows podía repetirse ahí (ej. renombrar el espacio desde
Configuración general con la carpeta de Profesionales abierta en el
Explorador).

Test nuevo: `tests/test_archivos_generados.py`
(`test_migrar_estructura_espacio_no_rompe_si_el_rename_de_carpeta_da_
permission_error` — reproduce el `PermissionError` exacto del
traceback con `monkeypatch` sobre `Path.rename`, confirma que no
rompe Y que el contenido de la carpeta bloqueada migra igual, archivo
por archivo, sin afectar a las demás carpetas del loop). pyflakes
limpio en `app/negocio/archivos_generados.py`. Suite de `test_
archivos_generados.py`/`test_gui_configuracion.py`/`test_migraciones.
py`: 179 passed.


## Hotfix: `Imagen.RutaArchivo` quedaba apuntando a la ubicación vieja al mover carpetas

Pregunta explícita de la clienta, ANTES de probar el hotfix de arriba
(adjuntó su base real para confirmar, buen criterio): "Tendria que
volver a cargar las imágenes que ya tengo cargadas por la nueva ruta o
hace el cambio con eso también..? Confirmame eso antes de probar, por
ahi necesita ser contemplado antes."

Investigado contra su base real (24 imágenes cargadas, todas bajo
"Archivos varios/Imagenes/..."): NO, hasta este hotfix. `Imagen.
RutaArchivo` guarda la ruta ABSOLUTA COMPLETA del archivo en disco —
a diferencia de `LiquidacionEmitida.NombreArchivo`, que guarda solo el
nombre y deriva la carpeta en el momento (`carpeta_profesional`),
`RutaArchivo` es la única columna del sistema con este diseño (`RutaLogo`/
los cuatro `Sonido*` de Configuración también guardan una ruta elegida
tal cual, pero esos archivos NUNCA se copian a una carpeta gestionada —
quedan donde la clienta los eligió, así que ninguna migración de
carpetas los toca). Ninguna de las funciones que mueven carpetas
(`migrar_estructura_espacio`, `renombrar_carpeta_espacio`, los cuatro
`renombrar_carpeta_imagenes_*`) actualizaba esta columna — el archivo
se movía bien en disco, pero la fila de `Imagen` seguía apuntando a la
ubicación de antes, así que SÍ hubiera hecho falta volver a cargar cada
imagen a mano (exactamente lo que la clienta sospechaba y preguntó
antes de probar).

**Fix:** `_actualizar_rutas_imagenes_bajo_prefijo(conn, prefijo_
anterior, prefijo_nuevo)` nueva, llamada desde el mecanismo COMPARTIDO
`_mover_contenido_carpeta` (que ahora recibe `conn` como primer
parámetro, threadeado por los ocho call sites del módulo) — por cada
fila de `Imagen` cuyo `RutaArchivo` caiga bajo `prefijo_anterior`
(`Path.relative_to`, que de paso deja afuera sin chequeo aparte
cualquier fila "Enlace", que guarda una URL en vez de una ruta real),
reescribe la ruta para que seguir apuntando al archivo real ya movido.
Se actualiza POR ENTRADA de `origen.iterdir()`, no de una sola vez
sobre toda la carpeta — si alguna entrada puntual no llega a moverse
(ver el hotfix de arriba, el mismo tipo de bloqueo de Windows), su
imagen tiene que seguir apuntando a `origen` (donde el archivo real
sigue estando), no a un `destino` donde nunca llegó.

Con este fix, las imágenes ya cargadas de la clienta migran solas junto
con sus carpetas, en cualquiera de las migraciones de este módulo —
tanto la nueva de "{Espacio}" como las ya existentes (`renombrar_
carpeta_imagenes_localidad/edificio/unidad/consultorio`, que tenían
este mismo gap desde antes de esta ronda, sin que nadie lo hubiera
reportado todavía). No hace falta volver a cargar nada a mano.

Tests nuevos: `tests/test_archivos_generados.py`
(`test_migrar_estructura_espacio_actualiza_ruta_archivo_de_imagenes_ya_
cargadas` — el caso real de la clienta; `test_migrar_estructura_
espacio_no_toca_una_imagen_tipo_enlace`; `test_renombrar_carpeta_
espacio_actualiza_ruta_archivo_de_imagenes_ya_cargadas`; `test_
renombrar_carpeta_imagenes_consultorio_actualiza_ruta_archivo_de_la_
imagen`; `test_mover_contenido_carpeta_si_un_archivo_no_se_mueve_su_
imagen_sigue_apuntando_al_origen` — combina este fix con el de
`PermissionError` de arriba, confirma que una entrada bloqueada no deja
la imagen correspondiente apuntando a la nada). pyflakes limpio en
`app/negocio/archivos_generados.py`. Suite de `test_archivos_
generados.py`/`test_catalogos.py`/`test_profesionales.py`/`test_gui_
imagenes.py`/`test_gui_configuracion.py`/`test_migraciones.py`/`test_
control_pagos.py`/`test_gui_control_pagos.py`: 482 passed, 1 failed —
el 1 es el ya documentado de calibración de fuentes del sandbox, ajeno
a esta ronda.


## Rutas de los archivos: aplanar "Archivos varios" al nivel de "Profesionales"

Pedido explícito de la clienta (arrepentimiento sobre "Rutas de los
archivos", la ronda anterior que introdujo esta carpeta intermedia):

> "Perdón pero me arrepentí de algo..! Quisiera que dentro de la ruta
> 'Espacio Ramos Consultorios' estén todas las carpetas a la par de
> 'Profesionales', es decir todo el contenido de 'Archivos varios'
> bajarlo a ese nivel, y esa carpeta ('Archivos varios') eliminarla.
> Habría que tomar las precauciones del caso que tomamos antes para el
> primer ingreso y todo eso, para que también reconozca los archivos
> que ya están cargados dentro del sistema."

Estructura resultante (ver el docstring de `app/negocio/archivos_
generados.py`): `{base}/{Espacio}/Propuesta|Disponibilidad|Oferta|
Placas|Manual|Imagenes/.../Liquidaciones simuladas`, todas a la par de
`Profesionales` — ya no hay ningún nivel "Archivos varios" en el medio.

**Implementado con las mismas precauciones que "Rutas de los
archivos"**: `_aplanar_archivos_varios(conn, base_espacio)` nueva —
mueve cada subcarpeta de "Archivos varios" (con `_mover_contenido_
carpeta`, resiliente a bloqueos de Windows y que de rebote actualiza
`Imagen.RutaArchivo` de cualquier imagen ya cargada bajo esa carpeta) y
borra "Archivos varios" al final si quedó vacía — si alguna subcarpeta
sigue bloqueada, no impide que las demás se aplanen, y "Archivos
varios" no se borra todavía (se reintenta sola en el próximo arranque).
Se llama desde `migrar_estructura_espacio`, en cada arranque, DESPUÉS
de mover "Archivos varios" entero dentro de "{Espacio}" — mismo
criterio de "corre sola, sin tocar nada a mano" que toda migración de
este módulo.

Simplificaciones de rebote, ahora que el destino final vuelve a ser el
mismo nivel que usaban las rondas más viejas (antes de que existiera
"Archivos varios"): `carpeta_archivos_varios`/`carpeta_imagenes`/
`carpeta_liquidaciones_simuladas` ya no necesitan ninguna migración
PROPIA (`migrar_estructura_espacio` + `_aplanar_archivos_varios` ya
corrieron para cuando se llaman) — se simplifican a un simple `mkdir`.
`_migrar_carpeta_imagenes_al_nivel_viejo` (que movía "{Espacio}/
Imagenes" suelta hacia "Archivos varios/Imagenes") se elimina por
completo: su destino de siempre es ahora, literalmente, el mismo lugar
que el origen que buscaba migrar, así que había quedado en un no-op.

Tests actualizados: `tests/test_archivos_generados.py` (todas las
rutas esperadas, sin "Archivos varios" en el medio; se sacan 3 tests
que quedaron sin sentido con el cambio — probaban exactamente la
migración hacia "Archivos varios" que ahora se revierte — y se suma
`test_aplanar_archivos_varios_no_rompe_si_una_subcarpeta_no_se_mueve`,
mismo criterio de resiliencia que el resto del módulo, acá para el
propio paso de aplanado), `tests/test_catalogos.py`, `tests/test_
avance_mes.py`, `tests/test_gui_oferta.py`, `tests/test_gui_
liquidacion.py`, `tests/test_gui_imagenes.py`, `tests/test_gui_
placas.py`, `tests/test_gui_archivos_varios.py`. pyflakes limpio en
todos los archivos tocados. Suite completa: sin regresiones nuevas más
allá de los 10 fallos ya documentados del sandbox/contenedor.

Pendiente de confirmar con la clienta (preguntado, sin bug encontrado):
"Observación aparte, creo que no me tomó antes el cambio de ruta del
logo" — revisado el flujo completo de guardado de "Ruta del logo" en
Configuración general (`_CampoRuta`, `_PanelCampos.actualizar`/
`_guardar`): se guarda y se relee exactamente igual que cualquier otro
campo de texto, sin ninguna lógica especial ni validación que pudiera
bloquearlo en silencio — no se encontró ningún bug. La explicación más
probable es simplemente no haber tocado "Guardar" después de elegir el
archivo nuevo con el botón "Elegir". A confirmar con la clienta la
próxima vez que lo intente.

