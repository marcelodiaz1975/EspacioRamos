-- ═══════════════════════════════════════════════════════════════════════
-- SISTEMA ESPACIO RAMOS — Esquema de base de datos (Etapa 1)
-- Basado en la sección 3 (Modelo de datos) de Sistema_Espacio_Ramos_v1.0.docx
--
-- Convención: identificadores en ASCII (sin tildes/ñ) para evitar problemas
-- de codificación al empaquetar con PyInstaller en Windows. Los campos
-- booleanos se guardan como INTEGER (0/1). Las fechas se guardan como TEXT
-- en formato ISO (AAAA-MM-DD).
-- ═══════════════════════════════════════════════════════════════════════

PRAGMA foreign_keys = ON;

-- 3.0 Localidad -------------------------------------------------------------
-- Catálogo propio (pedido de la clienta al revisar Imágenes): antes
-- Edificio.DomicilioLocalidad era texto libre, ahora es una referencia a
-- esta tabla — le da a cada localidad un ID estable, necesario para las
-- rutas de archivos por localidad (ver app.negocio.imagenes) y para que
-- un futuro armado de PDF por localidad pueda buscar, por ejemplo, un
-- logo propio de esa localidad. Partido/Provincia/País se guardan como
-- dato de referencia; el sistema hoy no filtra ni agrupa por ellos, solo
-- por Localidad.
CREATE TABLE IF NOT EXISTS Localidad (
    IdLocalidad INTEGER PRIMARY KEY AUTOINCREMENT,
    Localidad TEXT NOT NULL,
    Partido TEXT,
    Provincia TEXT,
    Pais TEXT,
    CampoLibre1 TEXT,
    CampoLibre2 TEXT,
    CampoLibre3 TEXT
);

-- 3.1 Edificio ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS Edificio (
    IdEdificio INTEGER PRIMARY KEY AUTOINCREMENT,
    Nombre TEXT NOT NULL,
    Domicilio TEXT,
    IdLocalidad INTEGER REFERENCES Localidad(IdLocalidad),
    CampoLibre1 TEXT,
    CampoLibre2 TEXT,
    CampoLibre3 TEXT
);

-- 3.2 Unidad ----------------------------------------------------------------
CREATE TABLE IF NOT EXISTS Unidad (
    IdUnidad INTEGER PRIMARY KEY AUTOINCREMENT,
    IdEdificio INTEGER NOT NULL REFERENCES Edificio(IdEdificio),
    Departamento TEXT NOT NULL,
    Cocina INTEGER NOT NULL DEFAULT 0,
    SalaDeEspera INTEGER NOT NULL DEFAULT 0,
    Banos INTEGER NOT NULL DEFAULT 0,
    AreaGuardado INTEGER NOT NULL DEFAULT 0,
    AreaDescanso INTEGER NOT NULL DEFAULT 0,
    AreaFumadores INTEGER NOT NULL DEFAULT 0,
    Recepcionista INTEGER NOT NULL DEFAULT 0,
    BalconComun INTEGER NOT NULL DEFAULT 0,
    EntradaProfesionalExclusiva INTEGER NOT NULL DEFAULT 0,
    WiFi INTEGER NOT NULL DEFAULT 0,
    CantLimitePlacas INTEGER NOT NULL DEFAULT 0,
    CampoLibre1 TEXT,
    CampoLibre2 TEXT,
    CampoLibre3 TEXT
);

-- 3.3 Consultorio -----------------------------------------------------------
CREATE TABLE IF NOT EXISTS Consultorio (
    IdConsultorio INTEGER PRIMARY KEY AUTOINCREMENT,
    IdUnidad INTEGER NOT NULL REFERENCES Unidad(IdUnidad),
    NumeroConsultorio INTEGER NOT NULL,
    Largo REAL,
    Ancho REAL,
    -- Tamaño del escritorio del consultorio (mueble), distinto de Largo/
    -- Ancho de arriba (que son del AMBIENTE) — pedido puntual de la
    -- clienta, puramente informativo por ahora (sin filtro propio en
    -- Oferta de consultorios, a diferencia de TamanoClasificacion).
    LargoEscritorio REAL,
    AnchoEscritorio REAL,
    TamanoClasificacion TEXT,
    Ventana INTEGER NOT NULL DEFAULT 0,
    Placard INTEGER NOT NULL DEFAULT 0,
    AireAcondicionado INTEGER NOT NULL DEFAULT 0,
    VentiladorTecho INTEGER NOT NULL DEFAULT 0,
    Sillones INTEGER NOT NULL DEFAULT 0,
    AptoCamilla INTEGER NOT NULL DEFAULT 0,
    Balcon INTEGER NOT NULL DEFAULT 0,
    ValorHoraRegularActual REAL NOT NULL DEFAULT 0,
    ValorHoraRegularAnterior REAL NOT NULL DEFAULT 0,
    ValorHoraAisladaActual REAL NOT NULL DEFAULT 0,
    ValorHoraAisladaAnterior REAL NOT NULL DEFAULT 0,
    CampoLibre1 TEXT,
    CampoLibre2 TEXT,
    CampoLibre3 TEXT
);

-- 3.20 Profesion (antes de Profesional porque este la referencia) ----------
CREATE TABLE IF NOT EXISTS Profesion (
    IdProfesion INTEGER PRIMARY KEY AUTOINCREMENT,
    Nombre TEXT NOT NULL,
    NombreMasculino TEXT,
    NombreFemenino TEXT,
    NombreNeutro TEXT,
    TratamientoDefaultMasculino TEXT,
    TratamientoDefaultFemenino TEXT,
    TieneMultiplesTratamientos INTEGER NOT NULL DEFAULT 0,
    OpcionesTratamientoMasculino TEXT,
    OpcionesTratamientoFemenino TEXT,
    -- Fecha fija anual del "día de la profesión" (MM-DD, ej. "10-13" para
    -- el 13 de octubre) — no cambia de un año a otro, a diferencia de
    -- FechasEspeciales (que guarda fechas puntuales de un año concreto).
    -- Alimenta el cuadrito "Cumpleaños y días de profesión" de Panel de
    -- control (ver app.negocio.panel_control). Opcional: una profesión sin
    -- este dato cargado simplemente no aparece en ese cuadrito.
    DiaProfesion TEXT,
    CampoLibre1 TEXT,
    CampoLibre2 TEXT,
    CampoLibre3 TEXT
);

-- 3.4 Profesional -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS Profesional (
    IdProfesional INTEGER PRIMARY KEY AUTOINCREMENT,
    CategoriaProfesional TEXT NOT NULL CHECK (CategoriaProfesional IN ('R','A','B','E','X','C')),
    IdCodigo TEXT,
    -- Sin NOT NULL (ronda "Ingreso de profesionales"): la categoría "C"
    -- no lo exige (alcanza con Nombre/Profesión/Fecha de contacto, ver
    -- `app.gui.pantallas.profesionales._campos_profesional`) — la UI ya
    -- no lo pedía, pero quedaba este NOT NULL de cuando se creó la tabla
    -- (antes de que existiera ninguna categoría sin apellido) y tiraba
    -- un error de SQLite al guardar. Una base ya en uso lo pierde con
    -- `app.db.migraciones._permitir_profesional_sin_apellido`.
    Apellido TEXT,
    NombreCompleto TEXT,
    NombrePila TEXT,
    Apodo TEXT,
    Sexo TEXT CHECK (Sexo IN ('Masculino','Femenino','No binario')),
    DNI TEXT,
    CUIT TEXT,
    CondicionFiscal TEXT,
    FechaNacimiento TEXT,
    Domicilio TEXT,
    DomicilioLocalidad TEXT,
    TelefonoParticular TEXT,
    Celular TEXT,
    Email TEXT,
    IdProfesion INTEGER REFERENCES Profesion(IdProfesion),
    Tratamiento TEXT,
    MatriculaNacional TEXT,
    MatriculaProvincial TEXT,
    FechaContacto TEXT,
    ProfesionalCabezaEquipo INTEGER REFERENCES Profesional(IdProfesional),
    SaldoCuentaActual REAL NOT NULL DEFAULT 0,
    SaldoCuentaAnterior REAL NOT NULL DEFAULT 0,
    -- DC-06 §5.2: si un pago imputado al mes anterior hace que el saldo
    -- vuelva a estar dentro de la tolerancia, el operador decide si se le
    -- restablece el descuento por horas semanales para ESA liquidación
    -- puntual (AAAA-MM) o si queda perdido igual. No aplica a otros meses.
    DescuentoSuspendidoPeriodo TEXT,
    PlazoPagoExtendido TEXT,
    MotivoPlazoExtra TEXT,
    DiaPlazoExtendidoAutomatico INTEGER CHECK (
        DiaPlazoExtendidoAutomatico IS NULL OR DiaPlazoExtendidoAutomatico BETWEEN 1 AND 31
    ),
    -- Centro de mensajería, categoría X con deuda (marrón/gris, ver
    -- app.negocio.mensajeria): fecha (ISO) del último "Generar texto" del
    -- recordatorio de deuda — NULL todavía no se le generó ninguno.
    -- Cuando pasan DiasRecordatorioProfesionalXDejoEspacio días desde
    -- esta fecha, vuelve a marrón.
    FechaUltimoRecordatorioDeudaX TEXT,
    -- Pedido explícito de la clienta: "por defecto que se vea la hora
    -- real, si pongo el check activo esa diferencia a aplicar en el
    -- PDF" — default 0 (hora real visible en "Hora liberación" del
    -- PDF de liquidación), 1 muestra "-" en esa columna SOLO para este
    -- profesional (ver `_tabla_bloques_horarios`, `app/pdf/
    -- liquidacion_pdf.py`).
    OcultarHoraLiberacionPdf INTEGER NOT NULL DEFAULT 0,
    -- Pedido explícito de la clienta: "que me saque de las condiciones
    -- que se imprimen en el PDF de las liquidaciones lo que aclara en
    -- los puntos referidos a 'Vacaciones' (3), Licencia por maternidad
    -- (11), Licencia por matrimonio (12)" — default 0 (los 21 puntos
    -- de Condiciones y normas se ven completos, como siempre), 1 omite
    -- esos tres puntos SOLO para este profesional y renumera el resto
    -- desde 1 sin saltear ningún número (ver `condiciones_normas`,
    -- `app/pdf/valores_pdf.py`).
    OcultarCondicionesVacacionesLicenciasPdf INTEGER NOT NULL DEFAULT 0,
    -- Facturación mensual (módulo extendido ME1, "Módulo personal y
    -- familiar"): pedido explícito de la clienta — "agregaría un check
    -- en la ficha de los profesionales que diga 'Incluír dentro del
    -- listado de facturación'... para que los que estén tildados me
    -- los incluya en el listado de facturación automáticamente". Con el
    -- check tildado, `PeriodoAListar` ("Actual"/"Anterior") y
    -- `ConceptoAFacturar` (texto libre, puede tener la variable
    -- "{mm-yyyy}") quedan habilitados — ver `app.negocio.facturacion_
    -- mensual.generar_instancias_facturacion`.
    -- Pedido explícito de la clienta: "Los conceptos a facturar en
    -- todos los profesionales del sistema, los que ya están y los que
    -- se van a agregar, tienen que tener el siguiente texto: 'Servicios
    -- período {mm-yyyy}'... El período a listar por defecto tiene que
    -- ser el anterior para todas las personas" — DEFAULT acá cubre
    -- TODO profesional nuevo de acá en más; una migración (`app/db/
    -- migraciones.py`) sincroniza los dos valores para los ya
    -- cargados antes de esta ronda.
    IncluirListadoFacturacion INTEGER NOT NULL DEFAULT 0,
    PeriodoAListar TEXT CHECK (PeriodoAListar IS NULL OR PeriodoAListar IN ('Actual', 'Anterior')) DEFAULT 'Anterior',
    ConceptoAFacturar TEXT DEFAULT 'Servicios período {mm-yyyy}',
    CampoLibre1 TEXT,
    CampoLibre2 TEXT,
    CampoLibre3 TEXT
);

-- 3.5 HistorialCodigo ---------------------------------------------------------
CREATE TABLE IF NOT EXISTS HistorialCodigo (
    IdHistorialCodigo INTEGER PRIMARY KEY AUTOINCREMENT,
    IdProfesional INTEGER NOT NULL REFERENCES Profesional(IdProfesional),
    CategoriaAnterior TEXT,
    CodigoAnterior TEXT,
    CategoriaNueva TEXT,
    CodigoNuevo TEXT,
    FechaCambio TEXT,
    Observacion TEXT
);

-- 3.6 HistorialPagos ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS HistorialPagos (
    IdPago INTEGER PRIMARY KEY AUTOINCREMENT,
    IdProfesional INTEGER NOT NULL REFERENCES Profesional(IdProfesional),
    Fecha TEXT,
    Monto REAL NOT NULL,
    MedioPago TEXT,
    CuentaReceptora TEXT,
    FechaHoraCarga TEXT,
    FechaTransferencia TEXT,
    HoraTransferencia TEXT,
    PeriodoImputado TEXT,
    FechaHoraAperturaBuzon TEXT,
    FechaHoraRecogidaSobres TEXT,
    EsAjuste INTEGER NOT NULL DEFAULT 0,
    Observacion TEXT,
    -- Saldo del profesional (en el campo que corresponda, Actual o
    -- Anterior según el período imputado) antes y después de este
    -- movimiento — snapshot histórico para la columna de la lista, no se
    -- recalcula después.
    SaldoAnterior REAL,
    SaldoNuevo REAL,
    -- 1 si el registro se editó con "Modificar pago" después de creado
    -- (en ese caso conserva su FechaHoraCarga original).
    RegistroModificado INTEGER NOT NULL DEFAULT 0,
    -- Delta real que este movimiento aplicó a cada campo de
    -- Profesional (Saldo{Anterior,Actual} ya no es invariante: un pago
    -- que se pasa del saldo del período al que se imputa cae en
    -- cascada sobre el otro período si tiene saldo pendiente — ver
    -- `app.negocio.pagos._aplicar_pago_con_cascada`). Para un pago sin
    -- cascada, uno de los dos vale 0. Es lo que usan `modificar_pago`/
    -- `eliminar_pago` para revertir este movimiento con exactitud, sin
    -- volver a adivinar un solo campo.
    ImpactoSaldoAnterior REAL,
    ImpactoSaldoActual REAL
);

-- 3.7 Llave / LlaveAcceso / LlaveMovimiento -----------------------
-- Llave es el TIPO de llave (el patrón/combinación): define a qué
-- edificio(s)/unidad(es) abre (LlaveAcceso) y su valor de depósito. Nombre
-- se arma solo ("Tipo llave E1"/"U3"/...) a partir de Tipo + un correlativo
-- por letra, para que la clienta pueda identificar rápido de qué llave se
-- habla; no es editable a mano ni cambia si se edita el registro.
--
-- Reemplantado en conversación con la clienta (Etapa F18, segunda vuelta):
-- las copias físicas dejaron de tener identidad individual ("Copia 1",
-- "Copia 2") porque para ella son todas iguales -- se entregan sueltas, sin
-- distinguir cuál es cuál. En cambio, LlaveMovimiento es un libro único de
-- movimientos por Tipo de llave: Ingreso (entra stock nuevo, Cantidad puede
-- ser > 1 para cargar varias copias de una), Asignación (se le da una
-- copia a un profesional), Devolución (vuelve al stock) y Pérdida (se da
-- de baja para siempre, el depósito cobrado queda perdido sin reintegro).
-- Una Devolución/Pérdida referencia en IdAsignacion la fila de Asignación
-- que cierra; una Asignación sin ninguna fila que la referencie está
-- "abierta" (esa copia sigue en poder del profesional). Copias asignadas =
-- asignaciones abiertas; Copias disponibles = (suma Cantidad de Ingreso -
-- cantidad de Pérdida) - asignadas.
CREATE TABLE IF NOT EXISTS Llave (
    IdLlave INTEGER PRIMARY KEY AUTOINCREMENT,
    Nombre TEXT,
    Tipo TEXT CHECK (Tipo IN ('Edificio','Unidad','No especificada')),
    ValorDepositoActual REAL NOT NULL DEFAULT 0,
    ValorDepositoAnterior REAL NOT NULL DEFAULT 0,
    Observacion TEXT,
    Activo INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS LlaveAcceso (
    IdLlaveAcceso INTEGER PRIMARY KEY AUTOINCREMENT,
    IdLlave INTEGER NOT NULL REFERENCES Llave(IdLlave),
    IdEdificio INTEGER NOT NULL REFERENCES Edificio(IdEdificio),
    IdUnidad INTEGER REFERENCES Unidad(IdUnidad),
    Nombre TEXT,
    Observacion TEXT
);

CREATE TABLE IF NOT EXISTS LlaveMovimiento (
    IdMovimiento INTEGER PRIMARY KEY AUTOINCREMENT,
    IdLlave INTEGER NOT NULL REFERENCES Llave(IdLlave),
    Tipo TEXT NOT NULL CHECK (Tipo IN ('Ingreso','Asignación','Devolución','Pérdida')),
    Fecha TEXT NOT NULL,
    IdProfesional INTEGER REFERENCES Profesional(IdProfesional),
    Cantidad INTEGER NOT NULL DEFAULT 1,
    IdAsignacion INTEGER REFERENCES LlaveMovimiento(IdMovimiento),
    DepositoCobrado INTEGER NOT NULL DEFAULT 0,
    MontoCobrado REAL,
    DepositoReintegrado INTEGER NOT NULL DEFAULT 0,
    MontoReintegrado REAL,
    PeriodoImputado TEXT,
    Observacion TEXT,
    AjusteSinCobro INTEGER NOT NULL DEFAULT 0
);

-- 3.8 Placa ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS Placa (
    IdPlaca INTEGER PRIMARY KEY AUTOINCREMENT,
    IdUnidad INTEGER NOT NULL REFERENCES Unidad(IdUnidad),
    PosicionTablero INTEGER,
    IdProfesional INTEGER REFERENCES Profesional(IdProfesional),
    NombreGrabado TEXT,
    EsPersonalizada INTEGER NOT NULL DEFAULT 0,
    Activo INTEGER NOT NULL DEFAULT 1
);

-- Pedido explícito de la clienta: "Cuando cargo placas quiero que
-- conserve los nombres cargados al cerrar el sistema... en generar
-- suelo acumular algunas placas para hacer y en determinado momento
-- las imprimo" — la cola de "Placas a imprimir" (solapa "Impresión de
-- placas en papel") vivía SOLO en memoria (`_cola_impresion`,
-- `app/gui/pantallas/placas.py`), se perdía siempre al cerrar el
-- programa. EtiquetaLista guarda el texto ya armado tal cual se ve en
-- la lista (snapshot, no se recalcula al recargar) — mismo criterio
-- simple que CeldaPlanilla para este tipo de estado de UI persistido.
-- Orden preserva el orden de carga (Agregar a impresión siempre suma
-- al final).
CREATE TABLE IF NOT EXISTS ColaImpresionPlaca (
    IdItemCola INTEGER PRIMARY KEY AUTOINCREMENT,
    IdProfesional INTEGER NOT NULL REFERENCES Profesional(IdProfesional),
    Linea1 TEXT,
    Linea2 TEXT,
    EtiquetaLista TEXT NOT NULL,
    Orden INTEGER NOT NULL
);

-- 3.9 ReservaRegular --------------------------------------------------------------
-- FechaCarga: cuándo se cargó el registro en el sistema (no la fecha en
-- la que la reserva arranca, VigenciaInicio) — mismo criterio exacto que
-- FeriadoTrabajado.FechaCarga: decide si una reserva nueva, cargada con
-- Vigencia desde DENTRO de un mes ya emitido y ENVIADO, entra en el
-- bruto de ESE mes (cargada antes de esa emisión) o se traslada como
-- "horas regulares agregadas" al mes siguiente (cargada después). Antes
-- de esta columna, `_ids_reservas_tardias`/`_calcular_horas_regulares_
-- agregadas` comparaban `VigenciaInicio` contra la fecha de esa emisión
-- — bug real confirmado contra la base real de la clienta (caso R90
-- Coltro): una reserva cargada el 3/11 con Vigencia desde 9/11 (unos
-- días por delante, a propósito) ya quedaba incluida en el bruto de
-- noviembre en el momento de cargarla (todavía no había ninguna emisión
-- de noviembre ENVIADA, así que no había nada que excluir) — pero el
-- mes siguiente volvía a sumarla como "agregada", comparando contra la
-- fecha de la emisión de noviembre que SÍ se terminó enviando (después,
-- ya con la reserva nueva adentro): el 9/11 (VigenciaInicio) quedaba
-- DESPUÉS de esa fecha de envío, así que el sistema la daba por "no
-- cobrada todavía" y la cobraba una segunda vez en diciembre. Con
-- FechaCarga (3/11, anterior a cualquier envío de noviembre) el
-- resultado es el correcto: ya estaba cargada a tiempo, no se vuelve a
-- cobrar. Nullable (no se migra a las filas viejas, ya existentes antes
-- de esta columna): `NULL` se trata como "siempre existió, nunca
-- tardía" en ambas funciones — no reabre nada de lo ya liquidado.
CREATE TABLE IF NOT EXISTS ReservaRegular (
    IdReservaRegular INTEGER PRIMARY KEY AUTOINCREMENT,
    IdProfesional INTEGER NOT NULL REFERENCES Profesional(IdProfesional),
    IdConsultorio INTEGER NOT NULL REFERENCES Consultorio(IdConsultorio),
    DiaSemana TEXT NOT NULL CHECK (DiaSemana IN ('Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo')),
    HoraInicio REAL NOT NULL,
    HoraFin REAL NOT NULL,
    VigenciaInicio TEXT NOT NULL,
    VigenciaFin TEXT,
    EsExcepcion INTEGER NOT NULL DEFAULT 0,
    Observacion TEXT,
    FechaCarga TEXT
);

-- 3.10 ReservaAislada ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ReservaAislada (
    IdReservaAislada INTEGER PRIMARY KEY AUTOINCREMENT,
    IdProfesional INTEGER NOT NULL REFERENCES Profesional(IdProfesional),
    IdConsultorio INTEGER NOT NULL REFERENCES Consultorio(IdConsultorio),
    Fecha TEXT NOT NULL,
    HoraInicio REAL NOT NULL,
    HoraFin REAL NOT NULL,
    Estado TEXT NOT NULL CHECK (Estado IN ('Confirmada','Cancelada')) DEFAULT 'Confirmada',
    AplicaRecargo INTEGER NOT NULL DEFAULT 0,
    EsReubicacion INTEGER NOT NULL DEFAULT 0,
    Observacion TEXT,
    EsExtraordinaria INTEGER NOT NULL DEFAULT 0,
    ItemExtraordinario TEXT,
    MontoExtraordinario REAL,
    PeriodoImputado TEXT,
    ValorHoraAlMomentoDeLaReserva REAL
);

-- 3.11 BloqueRigido -------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS BloqueRigido (
    IdBloqueRigido INTEGER PRIMARY KEY AUTOINCREMENT,
    HoraInicio REAL NOT NULL,
    HoraFin REAL NOT NULL,
    DiasLogica TEXT,
    DiasVisualizacion TEXT,
    Activo INTEGER NOT NULL DEFAULT 1
);

-- 3.12 Vacacion -----------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS Vacacion (
    IdVacacion INTEGER PRIMARY KEY AUTOINCREMENT,
    IdProfesional INTEGER NOT NULL REFERENCES Profesional(IdProfesional),
    FechaDesde TEXT NOT NULL,
    FechaHasta TEXT NOT NULL,
    ValorSemanalAlMomentoDelRegistro REAL,
    ValorBonificado REAL,
    FraccionSemanaConsumida REAL,
    CupoConsumidoPorcentaje REAL,
    CupoRestantePorcentaje REAL
);

-- 3.13 TipoLicencia / Licencia ---------------------------------------------------------
CREATE TABLE IF NOT EXISTS TipoLicencia (
    IdTipoLicencia INTEGER PRIMARY KEY AUTOINCREMENT,
    Nombre TEXT NOT NULL,
    PorcentajeBonificacion REAL NOT NULL DEFAULT 100,
    DuracionMaximaDias INTEGER,
    EsManual INTEGER NOT NULL DEFAULT 1,
    Activo INTEGER NOT NULL DEFAULT 1,
    CampoLibre1 TEXT,
    CampoLibre2 TEXT,
    CampoLibre3 TEXT
);

CREATE TABLE IF NOT EXISTS Licencia (
    IdLicencia INTEGER PRIMARY KEY AUTOINCREMENT,
    IdProfesional INTEGER NOT NULL REFERENCES Profesional(IdProfesional),
    IdTipoLicencia INTEGER NOT NULL REFERENCES TipoLicencia(IdTipoLicencia),
    FechaDesde TEXT NOT NULL,
    FechaHasta TEXT NOT NULL,
    PorcentajeBonificacionAplicado REAL,
    ValorSemanalAlMomentoDelRegistro REAL,
    ValorBonificado REAL
);

-- 3.14 Ausencia -------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS Ausencia (
    IdAusencia INTEGER PRIMARY KEY AUTOINCREMENT,
    IdProfesional INTEGER NOT NULL REFERENCES Profesional(IdProfesional),
    IdConsultorio INTEGER REFERENCES Consultorio(IdConsultorio),
    FechaDesde TEXT NOT NULL,
    FechaHasta TEXT NOT NULL,
    Motivo TEXT,
    Observacion TEXT,
    -- Reservas > reubicación (F16): de qué reserva aislada surgió esta
    -- ausencia, para poder revisarlas vinculadas. NULL en las que se
    -- cargan directamente desde la pantalla de Ausencias.
    IdReservaAislada INTEGER REFERENCES ReservaAislada(IdReservaAislada),
    -- Horario puntual opcional (solo tiene sentido cuando FechaDesde =
    -- FechaHasta, un único día): ambos NULL significa "todo el día",
    -- como siempre funcionó esta tabla.
    HoraInicio REAL,
    HoraFin REAL
);

-- 3.15 CargoEspecial ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS CargoEspecial (
    IdCargo INTEGER PRIMARY KEY AUTOINCREMENT,
    IdProfesional INTEGER NOT NULL REFERENCES Profesional(IdProfesional),
    Tipo TEXT NOT NULL CHECK (Tipo IN ('Débito','Crédito')),
    Subtipo TEXT NOT NULL DEFAULT 'Ítem libre',
    Concepto TEXT NOT NULL,
    Monto REAL NOT NULL,
    Fecha TEXT,
    PeriodoImputado TEXT,
    IdLlave INTEGER REFERENCES Llave(IdLlave),
    IdUnidad INTEGER REFERENCES Unidad(IdUnidad),
    Observacion TEXT
);

-- 3.16 LiquidacionEmitida ------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS LiquidacionEmitida (
    IdLiquidacion INTEGER PRIMARY KEY AUTOINCREMENT,
    IdProfesional INTEGER NOT NULL REFERENCES Profesional(IdProfesional),
    Periodo TEXT NOT NULL,
    FechaEmision TEXT,
    NombreArchivo TEXT,
    FechaHoraGeneracion TEXT,
    EsReemision INTEGER NOT NULL DEFAULT 0,
    EstadoEnvio TEXT NOT NULL CHECK (EstadoEnvio IN ('Enviada','No enviada','Regenerada no enviada')) DEFAULT 'No enviada',
    -- Monto que ESTA emisión aportó a SaldoCuentaActual (total sin el saldo
    -- anterior). Al reemitir se usa para calcular el delta contra la emisión
    -- previa sin pisar pagos ya registrados contra el mes en curso.
    MontoGenerado REAL NOT NULL DEFAULT 0
);

-- EstadoMensajeriaPeriodo (DC-02 sec. 2) ------------------------------------------------------
-- Trackea, por profesional y período, las transiciones de color del Centro
-- de mensajería que no se pueden derivar de otra tabla: marrón (mensaje
-- previo pendiente) -> amarillo (mensaje previo ya generado) para categoría R,
-- celeste (mensaje aisladas pendiente) -> azul (ya generado) para categoría
-- A, y gris -> bordó (recordatorio de fin de mes) -> gris de nuevo una vez
-- copiado el mensaje, también para categoría R. Sin fila para (profesional,
-- período) = arranque de mes (marrón/celeste según corresponda, nunca
-- bordó). No se resetea con un paso explícito de avance de mes: un período
-- nuevo simplemente no tiene fila todavía.
CREATE TABLE IF NOT EXISTS EstadoMensajeriaPeriodo (
    IdEstadoMensajeria INTEGER PRIMARY KEY AUTOINCREMENT,
    IdProfesional INTEGER NOT NULL REFERENCES Profesional(IdProfesional),
    Periodo TEXT NOT NULL,
    MensajePrevioGenerado INTEGER NOT NULL DEFAULT 0,
    MensajeAisladaGenerado INTEGER NOT NULL DEFAULT 0,
    RecordatorioMensajeriaGenerado INTEGER NOT NULL DEFAULT 0,
    FueVioletaEstePeriodo INTEGER NOT NULL DEFAULT 0,
    UNIQUE (IdProfesional, Periodo)
);

-- FeriadoTrabajado (DC-01 sec. 1.5, DC-11 caso 2, aclarado en conversación) -----------------
-- Horas que un profesional trabajó en un feriado en lugar de tomarse el
-- descuento habitual. El consultorio es independiente del que usa en su
-- reserva regular (el operador lo asigna al coordinar). Se calcula en vivo
-- al armar la liquidación: horas x ValorHoraRegularActual del consultorio
-- asignado x (1 - descuento por horas semanales, igual que las horas
-- regulares) x (1 + recargo aisladas si aplica). Igual que las aisladas,
-- no se congela ningún valor acá.
-- FechaCarga: cuándo se cargó el registro (no la fecha del feriado). Sirve
-- para decidir si entra en la liquidación del mes del feriado (avisado
-- antes de emitirla) o se traslada a la del mes siguiente (avisado después).
CREATE TABLE IF NOT EXISTS FeriadoTrabajado (
    IdFeriadoTrabajado INTEGER PRIMARY KEY AUTOINCREMENT,
    IdProfesional INTEGER NOT NULL REFERENCES Profesional(IdProfesional),
    IdConsultorio INTEGER NOT NULL REFERENCES Consultorio(IdConsultorio),
    Fecha TEXT NOT NULL,
    HoraInicio REAL NOT NULL,
    HoraFin REAL NOT NULL,
    AplicaRecargo INTEGER NOT NULL DEFAULT 0,
    FechaCarga TEXT NOT NULL,
    Observacion TEXT
);

-- AumentoAplicado (Etapa 5, DC-10 sec. 1) -----------------------------------------------
-- Registro de cada corrida del análisis de aumentos. Sirve para saber si
-- ya se aplicó un aumento en este mes calendario: si es la primera corrida
-- se congela ValorHoraXAnterior; si es una corrección dentro del mismo mes
-- se deja el "anterior" como estaba (el del proceso original).
CREATE TABLE IF NOT EXISTS AumentoAplicado (
    IdAumento INTEGER PRIMARY KEY AUTOINCREMENT,
    Periodo TEXT NOT NULL,
    PorcentajeGeneral REAL NOT NULL,
    FechaAplicacion TEXT,
    Observacion TEXT,
    EsquemaNuevosIds TEXT,
    EsquemaAnterioresIds TEXT,
    LiquidacionesRegeneradasJson TEXT
);

-- Foto de los valores de cada consultorio justo antes de una corrida de
-- confirmar_aumento, para poder deshacerla (ver app.negocio.aumentos).
CREATE TABLE IF NOT EXISTS AumentoAplicadoDetalle (
    IdAumentoDetalle INTEGER PRIMARY KEY AUTOINCREMENT,
    IdAumento INTEGER NOT NULL REFERENCES AumentoAplicado(IdAumento),
    IdConsultorio INTEGER NOT NULL REFERENCES Consultorio(IdConsultorio),
    ValorRegularActualPrevio REAL NOT NULL,
    ValorRegularAnteriorPrevio REAL NOT NULL,
    ValorAisladaActualPrevio REAL NOT NULL,
    ValorAisladaAnteriorPrevio REAL NOT NULL
);

-- 3.17 FechasEspeciales --------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS FechasEspeciales (
    IdFecha INTEGER PRIMARY KEY AUTOINCREMENT,
    Fecha TEXT NOT NULL,
    Descripcion TEXT,
    Tipo TEXT,
    Activo INTEGER NOT NULL DEFAULT 1,
    PorcentajeOverride REAL,
    CampoLibre1 TEXT,
    CampoLibre2 TEXT,
    CampoLibre3 TEXT
);

-- 3.17b PorcentajeTipoFechaEspecial ---------------------------------------------------------
-- % de descuento que aplica cada Tipo de la lista editable "TipoFechaEspecial"
-- (ver app.negocio.feriados) — 0 (no descuenta) para cualquier tipo sin fila acá.
CREATE TABLE IF NOT EXISTS PorcentajeTipoFechaEspecial (
    Tipo TEXT PRIMARY KEY,
    Porcentaje REAL NOT NULL DEFAULT 0
);

-- 3.18 EsquemaDescuentos -------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS EsquemaDescuentos (
    IdEsquemaDescuento INTEGER PRIMARY KEY AUTOINCREMENT,
    HorasSemanalesDesde REAL NOT NULL,
    HorasSemanalesHasta REAL NOT NULL,
    PorcentajeDescuento REAL NOT NULL,
    FechaVigenciaDesde TEXT,
    Activo INTEGER NOT NULL DEFAULT 1
);

-- 3.19 ListasEditables ----------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ListasEditables (
    IdOpcion INTEGER PRIMARY KEY AUTOINCREMENT,
    TipoLista TEXT NOT NULL,
    Valor TEXT NOT NULL,
    Activo INTEGER NOT NULL DEFAULT 1,
    Orden INTEGER NOT NULL DEFAULT 0,
    CampoLibre1 TEXT,
    CampoLibre2 TEXT,
    CampoLibre3 TEXT
);

-- 3.21 ListaEspera --------------------------------------------------------------------------
-- Un pedido puede pedir varios bloques día(s)+horario a la vez (p. ej.
-- "martes o jueves de 14 a 18hs" Y/O "sábado de 9 a 12hs"): TipoCombinacion
-- acá arriba es la combinación ENTRE bloques (ListaEsperaBloque.IdPedido);
-- la combinación entre los días DENTRO de cada bloque vive en
-- ListaEsperaBloque.TipoCombinacionDias.
CREATE TABLE IF NOT EXISTS ListaEspera (
    IdPedido INTEGER PRIMARY KEY AUTOINCREMENT,
    IdProfesional INTEGER NOT NULL REFERENCES Profesional(IdProfesional),
    FechaPedido TEXT NOT NULL,
    TipoCombinacion TEXT CHECK (TipoCombinacion IN ('O','Y')),
    CondicionesConsultorio TEXT,
    Detalle TEXT,
    Estado TEXT NOT NULL CHECK (Estado IN ('Activo','Resuelto','Descartado')) DEFAULT 'Activo',
    ObservacionCierre TEXT
);

CREATE TABLE IF NOT EXISTS ListaEsperaBloque (
    IdBloque INTEGER PRIMARY KEY AUTOINCREMENT,
    IdPedido INTEGER NOT NULL REFERENCES ListaEspera(IdPedido),
    TipoCombinacionDias TEXT CHECK (TipoCombinacionDias IN ('O','Y')),
    Dias TEXT,
    HorarioDesde REAL,
    HorarioHasta REAL,
    CantidadHorasRequeridas REAL
);

-- 3.22 Responsable --------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS Responsable (
    IdResponsable INTEGER PRIMARY KEY AUTOINCREMENT,
    Nombre TEXT NOT NULL,
    Celular TEXT,
    Email TEXT,
    Rol TEXT,
    EsContactoPrincipal INTEGER NOT NULL DEFAULT 0,
    AptoPDF INTEGER NOT NULL DEFAULT 0,
    Activo INTEGER NOT NULL DEFAULT 1,
    CampoLibre1 TEXT,
    CampoLibre2 TEXT,
    CampoLibre3 TEXT
);

-- 3.23 PlanPago / CuotaPlan -----------------------------------------------------------------
-- DC-09 sec. 3: refinanciación con interés simple. Todas las cuotas tienen
-- el mismo importe (interés simple, no compuesto).
CREATE TABLE IF NOT EXISTS PlanPago (
    IdPlan INTEGER PRIMARY KEY AUTOINCREMENT,
    IdProfesional INTEGER NOT NULL REFERENCES Profesional(IdProfesional),
    MontoRefinanciado REAL NOT NULL,
    PorcentajeInteresMensual REAL NOT NULL DEFAULT 0,
    MontoTotalAPagar REAL NOT NULL,
    CantidadCuotas INTEGER NOT NULL,
    ImportePorCuota REAL NOT NULL,
    MesAnoInicio TEXT NOT NULL,
    Estado TEXT NOT NULL CHECK (Estado IN ('Activo','Finalizado','Cancelado')) DEFAULT 'Activo',
    EsRefinanciacion INTEGER NOT NULL DEFAULT 0,
    IdPlanAnterior INTEGER REFERENCES PlanPago(IdPlan),
    Observacion TEXT
);

CREATE TABLE IF NOT EXISTS CuotaPlan (
    IdCuota INTEGER PRIMARY KEY AUTOINCREMENT,
    IdPlan INTEGER NOT NULL REFERENCES PlanPago(IdPlan),
    NumeroCuota INTEGER NOT NULL,
    PeriodoImputado TEXT,
    Monto REAL NOT NULL,
    Pagado INTEGER NOT NULL DEFAULT 0,
    Estado TEXT NOT NULL CHECK (Estado IN ('Pendiente','Pagada','Cerrada')) DEFAULT 'Pendiente'
);

-- RefinanciacionProgramada (DC-09 §3.6, aclarado en conversación) -------------------------
-- Una refinanciación pedida para un MesAnoInicio futuro no se ejecuta al
-- cargarla (cancelar el plan vigente ahora inflaría SaldoCuentaActual antes
-- de tiempo): queda agendada acá y avance_mes.avanzar_mes la ejecuta sola
-- (pagos.refinanciar_plan) apenas el período que arranca alcanza o supera
-- MesAnoInicio. La fila se borra al ejecutarse.
CREATE TABLE IF NOT EXISTS RefinanciacionProgramada (
    IdRefinanciacion INTEGER PRIMARY KEY AUTOINCREMENT,
    IdProfesional INTEGER NOT NULL REFERENCES Profesional(IdProfesional),
    MontoARefinanciar REAL NOT NULL,
    CantidadCuotas INTEGER NOT NULL,
    MesAnoInicio TEXT NOT NULL,
    PorcentajeInteresMensual REAL NOT NULL DEFAULT 0,
    Observacion TEXT,
    FechaCreacion TEXT
);

-- 3.24 SnapshotMensual ----------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS SnapshotMensual (
    IdSnapshot INTEGER PRIMARY KEY AUTOINCREMENT,
    Periodo TEXT NOT NULL,
    FechaGeneracion TEXT NOT NULL,
    PorcentajeOcupacionGeneral REAL,
    PorOcupEdificio TEXT,
    PorOcupUnidad TEXT,
    PorOcupConsultorio TEXT,
    ValoresConsultorios TEXT,
    PorcentajeAumentoAplicado REAL,
    HorasRegularesSemanales REAL,
    MontoHorasRegulares REAL,
    MontoHorasAisladas REAL,
    Tipo TEXT NOT NULL DEFAULT 'Mensual',
    Observacion TEXT
);

-- 3.25 GastoOperativo -----------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS GastoOperativo (
    IdGasto INTEGER PRIMARY KEY AUTOINCREMENT,
    Periodo TEXT NOT NULL,
    Categoria TEXT,
    Concepto TEXT,
    Monto REAL NOT NULL,
    Alcance TEXT CHECK (Alcance IN ('Espacio general','Localidad','Edificio','Unidad','Consultorio')),
    IdLocalidad INTEGER REFERENCES Localidad(IdLocalidad),
    IdEdificio INTEGER REFERENCES Edificio(IdEdificio),
    IdUnidad INTEGER REFERENCES Unidad(IdUnidad),
    IdConsultorio INTEGER REFERENCES Consultorio(IdConsultorio),
    Origen TEXT CHECK (Origen IN ('Manual','Importado')),
    Observacion TEXT,
    CampoLibre1 TEXT,
    CampoLibre2 TEXT,
    CampoLibre3 TEXT,
    -- Identidad estable del ConceptoControlPago que sincronizó este gasto
    -- (solo Origen='Importado', ver app.negocio.control_pagos.
    -- sincronizar_gasto_operativo) — NO se puede usar "Concepto" (el
    -- nombre) para encontrar "el gasto de ESTE concepto": dos conceptos
    -- distintos pueden compartir el mismo nombre (ej. "Alquiler" de dos
    -- unidades distintas), y el nombre no es único.
    IdConceptoControlPago INTEGER REFERENCES ConceptoControlPago(IdConcepto)
);

-- 3.26 Imagen -------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS Imagen (
    IdImagen INTEGER PRIMARY KEY AUTOINCREMENT,
    Tipo TEXT,
    IdLocalidad INTEGER REFERENCES Localidad(IdLocalidad),
    IdEdificio INTEGER REFERENCES Edificio(IdEdificio),
    IdUnidad INTEGER REFERENCES Unidad(IdUnidad),
    IdConsultorio INTEGER REFERENCES Consultorio(IdConsultorio),
    NumeroOrden INTEGER,
    Descripcion TEXT,
    EtiquetaLibre TEXT,
    RutaArchivo TEXT,
    Activo INTEGER NOT NULL DEFAULT 1
);

-- 3.27 MensajePredefinido -------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS MensajePredefinido (
    IdMensaje INTEGER PRIMARY KEY AUTOINCREMENT,
    Categoria TEXT,
    Descripcion TEXT,
    IdLocalidad INTEGER REFERENCES Localidad(IdLocalidad),
    IdEdificio INTEGER REFERENCES Edificio(IdEdificio),
    IdUnidad INTEGER REFERENCES Unidad(IdUnidad),
    IdConsultorio INTEGER REFERENCES Consultorio(IdConsultorio),
    Mensaje TEXT,
    Activo INTEGER NOT NULL DEFAULT 1,
    CampoLibre1 TEXT,
    CampoLibre2 TEXT,
    CampoLibre3 TEXT
);

-- 3.28 PlantillaTexto (pedido de la clienta: mensajes automáticos del Centro
-- de mensajería y ayuda contextual F1 editables sin tocar código). Clave fija
-- por "slot" del sistema (ej. "mensaje_situacion_1", "ayuda:Panel de
-- control") — no hay alta/baja desde la GUI, solo edición y "Restablecer al
-- original" (que borra la fila, no la deja en blanco: un texto vacío a
-- propósito es distinto de "no personalizado"). Sin fila para una clave =
-- usa el texto de fábrica (hardcodeado en app.negocio.plantillas_texto).
CREATE TABLE IF NOT EXISTS PlantillaTexto (
    IdPlantilla INTEGER PRIMARY KEY AUTOINCREMENT,
    Clave TEXT NOT NULL UNIQUE,
    TextoPersonalizado TEXT
);

-- 3.29 CondicionNorma (Etapa 7, sección 4.5: los 21 puntos editables de "Condiciones y
-- normas" que aparecen en el PDF de Liquidación) --------------------------------------------
CREATE TABLE IF NOT EXISTS CondicionNorma (
    IdCondicion INTEGER PRIMARY KEY AUTOINCREMENT,
    Numero INTEGER NOT NULL,
    Titulo TEXT NOT NULL,
    Texto TEXT NOT NULL,
    Activo INTEGER NOT NULL DEFAULT 1,
    CampoLibre1 TEXT,
    CampoLibre2 TEXT,
    CampoLibre3 TEXT
);

-- 3.30 DetalleComplementarioPropuesta (Etapa 7, sección 4.3: los ítems editables y
-- ordenables de "Detalles complementarios de la propuesta" del PDF de Propuesta al
-- profesional) ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS DetalleComplementarioPropuesta (
    IdDetalleComplementario INTEGER PRIMARY KEY AUTOINCREMENT,
    Orden INTEGER NOT NULL,
    Titulo TEXT NOT NULL,
    Texto TEXT NOT NULL,
    Activo INTEGER NOT NULL DEFAULT 1,
    CampoLibre1 TEXT,
    CampoLibre2 TEXT,
    CampoLibre3 TEXT
);

-- 3.28 Configuracion (tabla de una sola fila, IdConfiguracion siempre = 1) -------------------
CREATE TABLE IF NOT EXISTS Configuracion (
    IdConfiguracion INTEGER PRIMARY KEY CHECK (IdConfiguracion = 1),
    NombreEspacio TEXT,
    HoraInicioGrilla REAL NOT NULL DEFAULT 8,
    HoraFinGrilla REAL NOT NULL DEFAULT 22,
    DiasGrilla TEXT,
    FraccionGrilla INTEGER NOT NULL DEFAULT 30,
    UmbralGiroGrilla INTEGER NOT NULL DEFAULT 8,
    RecargoPorcentajeAisladas REAL NOT NULL DEFAULT 0,
    RecargoAisladasActivoPorDefecto INTEGER NOT NULL DEFAULT 0,
    FrecuenciaActualizacionValores TEXT,
    MesesPeriodoActualizacion TEXT,
    PorcentajeAjusteSaldoAtrasado REAL NOT NULL DEFAULT 3,
    ToleranciaDeudaDescuento REAL NOT NULL DEFAULT 0,
    PorcentajeDescuentoFeriado REAL NOT NULL DEFAULT 100,
    PorcentajeDescuentoNoLaborable REAL NOT NULL DEFAULT 100,
    SemanasVacacionesMaximasPorAnio INTEGER NOT NULL DEFAULT 2,
    DiasEnvioLiquidacionesRemanentes INTEGER NOT NULL DEFAULT 5,
    -- Cantidad de días antes de fin de mes para activar el recordatorio
    -- "bordó" del Centro de mensajería (ver EstadoMensajeriaPeriodo más
    -- abajo).
    DiasAntesFinMesRecordatorioGeneral INTEGER NOT NULL DEFAULT 5,
    -- Mensaje grupal (app.negocio.mensajes.mensaje_grupal): día del mes
    -- SIGUIENTE en que se van a enviar las liquidaciones (default 1 =
    -- primer día del mes siguiente) y último día del mes EN CURSO hasta
    -- el que se pueden informar cambios relacionados con las reservas
    -- (default 31 = último día real de cada mes, clampeado — ver
    -- `_dia_del_mes_clampeado`). Ninguno de los dos afecta ningún cálculo
    -- de saldo ya liquidado, solo el texto de ese mensaje.
    DiaEnvioLiquidaciones INTEGER NOT NULL DEFAULT 1,
    DiaLimiteInformarCambios INTEGER NOT NULL DEFAULT 31,
    -- Centro de mensajería, categoría X con deuda: días desde el último
    -- recordatorio generado (Profesional.FechaUltimoRecordatorioDeudaX)
    -- para que el profesional vuelva a aparecer marrón.
    DiasRecordatorioProfesionalXDejoEspacio INTEGER NOT NULL DEFAULT 30,
    RetencionHistorialListaEsperaAnios INTEGER NOT NULL DEFAULT 5,
    RangosEstadisticasOcupacion TEXT,
    ModulosExtendidos INTEGER NOT NULL DEFAULT 0,
    TamanoMaximoImagenMB REAL NOT NULL DEFAULT 5,
    FrecuenciaBackupDrive TEXT,
    ModoFechaFicticia INTEGER NOT NULL DEFAULT 0,
    FechaFicticia TEXT,
    -- 'AAAA-MM' en el que "Avanzar de mes" dejó parado al operador la
    -- última vez (ver app.negocio.dias.fecha_actual) — independiente del
    -- modo fecha ficticia (QA) de arriba, rige siempre, incluso en uso
    -- real. Se inicializa al período real de hoy (`sembrar_configuracion`/
    -- migración `_inicializar_periodo_operativo_actual`).
    PeriodoOperativoActual TEXT,
    MensajesPlural INTEGER NOT NULL DEFAULT 1,
    CantidadDecimales INTEGER NOT NULL DEFAULT 2,
    -- Distinto de CantidadDecimales (que solo controla cuántos decimales se
    -- VEN en los PDFs/textos de todo el sistema, sin tocar ningún número
    -- real): en 0, el TOTAL de la liquidación se fuerza a un peso entero de
    -- verdad (ver app.negocio.liquidaciones.Liquidacion.ajuste_redondeo),
    -- con una línea "Redondeo" que reconcilia los centavos exactos que
    -- hicieron falta — los demás ítems de la cuenta siguen con centavos.
    -- En cualquier otro valor (2 por defecto) no se toca nada.
    DecimalesTotalLiquidacion INTEGER NOT NULL DEFAULT 2,
    RutaLogo TEXT,
    CarpetaBaseArchivos TEXT,
    CarpetaBackup TEXT,
    -- Sonidos propios por tipo de alerta (pedido de la clienta: "si se
    -- puede el sonido de alerta por proceso exitoso, por error, etc...
    -- subirlo desde el mismo sistema"), elegidos con el mismo campo
    -- "Elegir archivo" que RutaLogo — ruta al archivo de audio, o NULL
    -- para el default (ver app.gui.widgets.sonidos). Un sonido parejo
    -- por tipo en TODO el sistema, sin distinción por sector/pantalla
    -- (alcance acotado a pedido explícito de la clienta).
    SonidoExito TEXT,
    SonidoError TEXT,
    SonidoAdvertencia TEXT,
    SonidoConfirmacion TEXT,
    -- Pedido explícito de la clienta: "me gustaría identificar con un
    -- check para las cuatro posibilidades si quiero mantener además ese
    -- sonido por defecto que viene con el sistema... elijo yo si quiero
    -- los dos, el que yo cargo solo, el que viene con el sistema solo, o
    -- sin sonido alguno" — si está tildado Y hay un sonido propio
    -- cargado (arriba), se reproducen los dos (default primero, el
    -- propio después); si no hay sonido propio cargado, no cambia nada
    -- (el default ya es el único sonido, ver app.gui.widgets.sonidos).
    SonidoExitoMantenerDefault INTEGER NOT NULL DEFAULT 0,
    SonidoErrorMantenerDefault INTEGER NOT NULL DEFAULT 0,
    SonidoAdvertenciaMantenerDefault INTEGER NOT NULL DEFAULT 0,
    SonidoConfirmacionMantenerDefault INTEGER NOT NULL DEFAULT 0,
    -- Pedido explícito de la clienta ("no hay forma de desactivar con
    -- el sistema los sonidos por defecto de Windows..?"): experimental,
    -- default apagado — con esto tildado, los cuatro carteles de alerta
    -- arman su ícono con `setIconPixmap` en vez de `setIcon` (ver
    -- `app.gui.widgets.sonidos._mostrar_sin_beep`), que es el truco ya
    -- documentado para evitar que Qt dispare el beep nativo de Windows
    -- asociado al ícono — mismo aspecto visual, sin confirmación
    -- posible desde este entorno (Linux) de que el beep realmente deja
    -- de sonar en Windows real.
    SuprimirSonidoNativoWindows INTEGER NOT NULL DEFAULT 0,
    -- Detección de base local desactualizada (sección "Backup y
    -- sincronización" de CLAUDE.md): timestamp (ISO) del backup que
    -- esta base dice ser — se actualiza al generar un backup propio o
    -- al restaurar uno. Si en la carpeta de Drive sincronizada hay un
    -- backup más nuevo que este valor, es que otra instalación avanzó
    -- más que esta base local.
    UltimoBackupPropio TEXT,
    -- Marcador de migración (ver `app.db.migraciones._invertir_formato_
    -- dia_profesion_a_dd_mm`): una base NUEVA nace en 1 (nunca tuvo el
    -- formato viejo MM-DD de Profesion.DiaProfesion, nada que invertir);
    -- una base ya en uso lo recibe en 0 vía ALTER TABLE y la migración
    -- invierte sus filas una sola vez antes de subirlo a 1.
    FormatoDiaProfesionInvertido INTEGER NOT NULL DEFAULT 1,
    ModoOscuro INTEGER NOT NULL DEFAULT 0,
    -- Tanda de sobres y recogida de sobres (DC-08 §5.2/§5.3, aclarado en
    -- conversación). FechaHoraRecogidaSobres es el valor por defecto que se
    -- precarga al registrar un pago (HistorialPagos ya tiene su propia
    -- columna del mismo nombre por pago; acá se guarda el último valor
    -- usado). TandaSobresApertura identifica la tanda abierta actual: los
    -- pagos por sobre que se registran mientras está abierta comparten ese
    -- mismo valor en HistorialPagos.FechaHoraAperturaBuzon, que es lo que
    -- permite sumar el subtotal en vivo sin necesitar una tabla aparte.
    FechaHoraRecogidaSobres TEXT,
    TandaSobresAbierta INTEGER NOT NULL DEFAULT 0,
    TandaSobresApertura TEXT,
    -- Muestra/oculta los tres campos libres (CampoLibre1/2/3) en todos los
    -- catálogos a la vez (ver crud_generico.campos_libres) — apagarlo no
    -- borra los valores ya cargados, solo deja de mostrarlos y de pedirlos.
    VisualizarCamposLibres INTEGER NOT NULL DEFAULT 1,
    -- Seguridad (login, bloqueo por inactividad y niveles de acceso — ver
    -- app.negocio.seguridad): minutos sin actividad del mouse/teclado antes
    -- de bloquear la pantalla (no cierra sesión, solo pide la contraseña
    -- de nuevo para desbloquear). La contraseña maestra es la red de
    -- seguridad para cuando se pierde el acceso de TODOS los usuarios
    -- Administrador a la vez — nunca se pide en el uso normal del sistema.
    MinutosInactividadBloqueo INTEGER NOT NULL DEFAULT 15,
    ContrasenaMaestraHash TEXT,
    ContrasenaMaestraSalt TEXT,
    -- Facturación mensual: marca que la migración "{Servicios período
    -- {mm-yyyy}} para todo Profesional/PersonaFamilia ya existente" (ver
    -- `app/db/migraciones.py::_fijar_concepto_a_facturar_default_para_
    -- todos`) ya corrió una vez — a diferencia de otras migraciones de
    -- este módulo (ej. `PeriodoAListar='Anterior'`, que se re-aplica en
    -- cada arranque sin problema porque nadie tiene pedido cambiarlo
    -- por fila todavía), ésta SÍ tiene que dejar de tocar la columna
    -- después de la primera vez: la clienta documentó explícitamente
    -- que después de esta carga pareja va a ir customizando el
    -- concepto caso por caso ("Luego obviamente voy haciendo los
    -- cambios puntuales caso por caso") y esas personalizaciones
    -- tienen que sobrevivir al próximo arranque del sistema, no
    -- pisarse de vuelta por el valor parejo de esta ronda.
    ConceptoAFacturarInicializado INTEGER NOT NULL DEFAULT 0
);

-- 3.31 NivelAcceso (Seguridad: catálogo de niveles de acceso — Orden define el
-- ranking para comparar "alcanza o no alcanza" contra el nivel mínimo que
-- pida cada pantalla en PermisoPantalla; mayor Orden = más privilegios) ------
CREATE TABLE IF NOT EXISTS NivelAcceso (
    IdNivelAcceso INTEGER PRIMARY KEY AUTOINCREMENT,
    Nombre TEXT NOT NULL,
    Orden INTEGER NOT NULL,
    Activo INTEGER NOT NULL DEFAULT 1,
    CampoLibre1 TEXT,
    CampoLibre2 TEXT,
    CampoLibre3 TEXT
);

-- 3.32 Usuario (Seguridad: login del sistema) ---------------------------------------
CREATE TABLE IF NOT EXISTS Usuario (
    IdUsuario INTEGER PRIMARY KEY AUTOINCREMENT,
    NombreUsuario TEXT NOT NULL UNIQUE,
    HashContrasena TEXT NOT NULL,
    Salt TEXT NOT NULL,
    IdNivelAcceso INTEGER NOT NULL REFERENCES NivelAcceso(IdNivelAcceso),
    Activo INTEGER NOT NULL DEFAULT 1,
    FechaCreacion TEXT NOT NULL,
    UltimoIngreso TEXT,
    CampoLibre1 TEXT,
    CampoLibre2 TEXT,
    CampoLibre3 TEXT
);

-- 3.33 HistorialContrasenas (Seguridad: auditoría de cambios de contraseña —
-- guarda el hash/salt ANTERIOR al cambio, nunca la contraseña en texto plano,
-- ni siquiera la nueva) --------------------------------------------------------------
CREATE TABLE IF NOT EXISTS HistorialContrasenas (
    IdHistorialContrasena INTEGER PRIMARY KEY AUTOINCREMENT,
    IdUsuario INTEGER NOT NULL REFERENCES Usuario(IdUsuario),
    FechaHora TEXT NOT NULL,
    HashContrasenaAnterior TEXT NOT NULL,
    SaltAnterior TEXT NOT NULL,
    Motivo TEXT NOT NULL,
    IdUsuarioQueRealizoElCambio INTEGER REFERENCES Usuario(IdUsuario)
);

-- 3.34 PermisoPantalla (Seguridad: nivel mínimo requerido para ver cada
-- pantalla del menú — NombrePantalla coincide con Seccion.nombre de
-- gui_main.construir_secciones(); se asegura una fila por pantalla al
-- arrancar la GUI, ver app.negocio.seguridad.asegurar_permisos_pantalla,
-- editable después desde la pantalla de Seguridad) ----------------------------------
CREATE TABLE IF NOT EXISTS PermisoPantalla (
    NombrePantalla TEXT PRIMARY KEY,
    IdNivelAcceso INTEGER NOT NULL REFERENCES NivelAcceso(IdNivelAcceso)
);

-- 3.34.1 SeccionActiva (pedido explícito de la clienta, solapa
-- "Secciones activas" de Configuración general: check por Seccion del
-- menú, activado por defecto — desactivarlo oculta esa Seccion del
-- sistema). A diferencia de `PermisoPantalla` (clave única por
-- NombrePantalla, sin distinguir categoría), esta SÍ necesita la
-- categoría en la clave: desde la reestructuración de formularios hay
-- nombres repetidos entre categorías (ej. "Vista rápida y
-- configuración", una por categoría) que tienen que poder activarse/
-- desactivarse de forma independiente. Se asegura una fila (Activa=1)
-- por Seccion real al arrancar la GUI, ver `app.negocio.secciones_
-- activas.asegurar_secciones_activas`.
CREATE TABLE IF NOT EXISTS SeccionActiva (
    NombreSeccion TEXT NOT NULL,
    Categoria TEXT NOT NULL,
    Activa INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (NombreSeccion, Categoria)
);

-- 3.34.2 SolapaActiva (pedido explícito de la clienta sobre "Secciones
-- activas": "me gustaría tener el control de solapas por solapas para
-- habilitar y deshabilitar... al pinchar en el nombre del formulario
-- que despliegue todas las solapas que hay en el formulario y que con
-- un check... poder realizar esa acción") — mismo criterio que
-- `SeccionActiva` (clave con Categoria, no solo NombreSeccion), más
-- `NombreSolapa` (el texto de la pestaña real, `QTabWidget.tabText`).
-- A diferencia de `SeccionActiva` (cuyos nombres se conocen todos de
-- antemano, sin construir ninguna pantalla), los nombres de solapa solo
-- se conocen construyendo la pantalla de esa Seccion — se descubren
-- recién al desplegar esa fila en la GUI (`asegurar_solapas_activas`,
-- llamada una sola vez por Seccion, la primera vez que se expande).
CREATE TABLE IF NOT EXISTS SolapaActiva (
    NombreSeccion TEXT NOT NULL,
    Categoria TEXT NOT NULL,
    NombreSolapa TEXT NOT NULL,
    Activa INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (NombreSeccion, Categoria, NombreSolapa)
);

-- 3.35 InmueblePersonal / Rodado / PersonaFamilia (módulo extendido ME1 -
-- "Control de pagos": catálogos livianos para que "Afectación" (ver
-- ConceptoControlPago) pueda apuntar a algo que NO es del espacio -
-- inmuebles propios fuera del negocio, vehículos y personas de la
-- familia) ----------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS InmueblePersonal (
    IdInmueblePersonal INTEGER PRIMARY KEY AUTOINCREMENT,
    TipoInmueble TEXT,
    Direccion TEXT NOT NULL,
    IdLocalidad INTEGER REFERENCES Localidad(IdLocalidad),
    CampoLibre1 TEXT,
    CampoLibre2 TEXT,
    CampoLibre3 TEXT
);

CREATE TABLE IF NOT EXISTS Rodado (
    IdRodado INTEGER PRIMARY KEY AUTOINCREMENT,
    Marca TEXT,
    Modelo TEXT,
    Dominio TEXT NOT NULL,
    CampoLibre1 TEXT,
    CampoLibre2 TEXT,
    CampoLibre3 TEXT
);

-- Pedido explícito de la clienta: "Me gustaría dividir el catalogo de
-- personas en dos para que quede mas claro y prolijo el tema de la
-- afectación y los listados" + "Quiero agregar un catálogo llamado
-- 'Empresas y comercios' y otro que diga 'Obras sociales y prepagas'
-- con el mismo diseño, campos y comportamientos que el de personas
-- también" — las cuatro pantallas de catálogo ("Personas de la
-- familia", "Pacientes de Celeste", "Empresas y comercios", "Obras
-- sociales y prepagas") comparten esta MISMA tabla (y por lo tanto
-- toda la lógica ya existente de Facturación mensual/Control de pagos
-- que opera sobre PersonaFamilia, sin duplicarla x4) — `Categoria`
-- discrimina a cuál de las cuatro pertenece cada fila
-- (`app.gui.crud_generico.PantallaCRUD.filtro_fijo`, que cada pantalla
-- pasa con su propio valor fijo). Default "Personas de la familia":
-- toda fila ya cargada antes de esta columna (sin migrar a mano) cae
-- ahí salvo que la migración `_clasificar_pacientes_de_celeste`
-- (`app/db/migraciones.py`) la reclasifique por su `Relacion`.
CREATE TABLE IF NOT EXISTS PersonaFamilia (
    IdPersonaFamilia INTEGER PRIMARY KEY AUTOINCREMENT,
    Nombre TEXT NOT NULL,
    Categoria TEXT NOT NULL DEFAULT 'Personas de la familia',
    -- Facturación mensual (pedido explícito de la clienta: "esa BD
    -- paralela que habría que crear con los pacientes de Celeste, Obras
    -- Sociales, etc" — reusa este catálogo YA existente en vez de uno
    -- nuevo, mismo criterio "cruce de info entre los módulos sin
    -- problema" de la ronda de renombre de "Módulo personal y
    -- familiar"). Mismos tres campos y mismo criterio que los de
    -- Profesional, arriba — ver su comentario para el detalle completo.
    CUIT TEXT,
    CondicionFiscal TEXT,
    -- A diferencia de un Profesional (siempre "Profesional del
    -- espacio" al generar su instancia, no hace falta guardarlo), una
    -- PersonaFamilia puede ser cualquier cosa ("paciente de mi mujer",
    -- una obra social, etc.) — se elige una vez por registro, no se
    -- vuelve a pedir cada período.
    Relacion TEXT,
    -- Mismo pedido/criterio que el `IncluirListadoFacturacion`/
    -- `PeriodoAListar`/`ConceptoAFacturar` de Profesional, arriba —
    -- default válido también para los Pacientes de Celeste/Empresas y
    -- comercios/Obras sociales y prepagas/Familia y personas
    -- relacionadas que comparten esta misma tabla.
    IncluirListadoFacturacion INTEGER NOT NULL DEFAULT 0,
    PeriodoAListar TEXT CHECK (PeriodoAListar IS NULL OR PeriodoAListar IN ('Actual', 'Anterior')) DEFAULT 'Anterior',
    ConceptoAFacturar TEXT DEFAULT 'Servicios período {mm-yyyy}',
    -- Control de pagos (pedido explícito de la clienta): no toda
    -- PersonaFamilia tiene que poder recibir una Afectación de "Persona"
    -- en un Concepto — solo Marcelo/Celeste (las dos originales de este
    -- catálogo) tienen sentido ahí; un paciente de Celeste, una obra
    -- social, etc. (sumados después para Facturación mensual) no. Default
    -- apagado — se habilita a mano por fila (catálogo "Personas").
    DisponibleParaAfectacion INTEGER NOT NULL DEFAULT 0,
    CampoLibre1 TEXT,
    CampoLibre2 TEXT,
    CampoLibre3 TEXT
);

-- Facturación mensual (módulo extendido ME1, "Módulo personal y
-- familiar"): pedido explícito de la clienta, ver CLAUDE.md
-- ("Facturación mensual") para la cita completa y el diseño. Dos
-- tablas, igual que Control de pagos separa "lo que se carga a mano"
-- de "lo que se genera solo por período":
--
-- RegistroFacturacionMensual: carga manual desde la solapa "Ingreso de
-- datos" — una transferencia recibida ya identificada, con sus propios
-- Fecha/Nombre/CUIT/Relación/Titular/Importe (texto plano, no FK — el
-- cuadro de búsqueda por CUIT/nombre contra Profesional/PersonaFamilia
-- es solo para PRECARGAR estos campos, el registro queda independiente
-- de dónde salió el dato una vez creado).
--
-- InstanciaFacturacionMensual: generada sola por período (`generar_
-- instancias_facturacion`, mismo criterio que `generar_instancias_
-- periodo` de Control de pagos) para cada Profesional/PersonaFamilia
-- con `IncluirListadoFacturacion` tildado — sin Fecha/Importe/Titular
-- propios (no es una transferencia, es un recordatorio de facturación
-- recurrente): Nombre/CUIT/Concepto se resuelven siempre en vivo contra
-- el Profesional/PersonaFamilia de origen (OrigenTipo + IdOrigen), igual
-- criterio que `texto_afectacion` en Control de pagos. UNIQUE evita
-- duplicar la instancia de un mismo origen para el mismo período.
CREATE TABLE IF NOT EXISTS RegistroFacturacionMensual (
    IdRegistroFacturacion INTEGER PRIMARY KEY AUTOINCREMENT,
    Fecha TEXT NOT NULL,
    NombreCompleto TEXT NOT NULL,
    CUIT TEXT,
    -- Pedido explícito de la clienta ("siete ajustes sobre Ingreso de
    -- datos"): mismo criterio que CUIT/Relacion — se precarga desde el
    -- Profesional/PersonaFamilia elegido en la búsqueda, pero el
    -- registro queda independiente de ahí en más.
    CondicionFiscal TEXT,
    Relacion TEXT,
    TitularCuentaReceptora TEXT,
    Importe REAL NOT NULL,
    -- 'Invalido' (pedido explícito de la clienta, botón "X" de "Facturas
    -- para emitir"): archiva el registro (gris, igual que Facturado/
    -- Archivado) y acumula su Importe en la fila sintética "Total para
    -- CF" — ver `invalidar_y_acumular_total_cf` (`app/negocio/
    -- facturacion_mensual.py`). Solo aplica acá (RegistroFacturacionMensual,
    -- "manual") — una InstanciaFacturacionMensual "auto" no tiene ningún
    -- Importe propio que acumular, así que ese botón no se ofrece ahí.
    Estado TEXT NOT NULL DEFAULT 'Pendiente' CHECK (Estado IN ('Pendiente', 'Facturado', 'Archivado', 'Invalido')),
    MotivoArchivado TEXT
);

CREATE TABLE IF NOT EXISTS InstanciaFacturacionMensual (
    IdInstanciaFacturacion INTEGER PRIMARY KEY AUTOINCREMENT,
    OrigenTipo TEXT NOT NULL CHECK (OrigenTipo IN ('Profesional', 'PersonaFamilia')),
    IdOrigen INTEGER NOT NULL,
    Periodo TEXT NOT NULL,
    Estado TEXT NOT NULL DEFAULT 'Pendiente' CHECK (Estado IN ('Pendiente', 'Facturado', 'Archivado')),
    MotivoArchivado TEXT,
    UNIQUE (OrigenTipo, IdOrigen, Periodo)
);

-- 3.36 ConceptoControlPago (módulo extendido ME1): el "maestro" recurrente
-- de cada cosa a controlar mes a mes (ej. "Edenor"). TipoAfectacion +
-- las cinco FK (una sola completa por fila, igual que GastoOperativo.
-- Alcance — ver app.negocio.control_pagos.sanear_afectacion) definen a
-- qué apunta: del espacio (Espacio general/Edificio/Unidad, referencia
-- real a las tablas de siempre) o fuera de él (Inmueble personal/
-- Rodado/Persona/Familia, sin referencia puntual esta última). Activo
-- en 0 = dado de baja para siempre, deja de generar instancias nuevas
-- pero conserva su historial --------------------------------------------------------
CREATE TABLE IF NOT EXISTS ConceptoControlPago (
    IdConcepto INTEGER PRIMARY KEY AUTOINCREMENT,
    Nombre TEXT NOT NULL,
    Categoria TEXT,
    TipoAfectacion TEXT NOT NULL CHECK (TipoAfectacion IN (
        'Espacio general', 'Edificio', 'Unidad', 'Inmueble personal', 'Rodado', 'Persona', 'Familia'
    )),
    IdEdificio INTEGER REFERENCES Edificio(IdEdificio),
    IdUnidad INTEGER REFERENCES Unidad(IdUnidad),
    IdInmueblePersonal INTEGER REFERENCES InmueblePersonal(IdInmueblePersonal),
    IdRodado INTEGER REFERENCES Rodado(IdRodado),
    IdPersonaFamilia INTEGER REFERENCES PersonaFamilia(IdPersonaFamilia),
    MedioPagoSugerido TEXT,
    Activo INTEGER NOT NULL DEFAULT 1
);

-- 3.37 InstanciaControlPago (módulo extendido ME1): una fila por Concepto
-- y Período — se genera en blanco (Vencimiento/Importe NULL) apenas
-- arranca un período nuevo para cada concepto Activo (ver
-- app.negocio.control_pagos.generar_instancias_periodo), y el operador
-- la va completando/archivando/marcando como abonada mes a mes --------------------
CREATE TABLE IF NOT EXISTS InstanciaControlPago (
    IdInstancia INTEGER PRIMARY KEY AUTOINCREMENT,
    IdConcepto INTEGER NOT NULL REFERENCES ConceptoControlPago(IdConcepto),
    Periodo TEXT NOT NULL,
    Vencimiento TEXT,
    Importe REAL,
    MedioPago TEXT,
    Estado TEXT NOT NULL DEFAULT 'Pendiente' CHECK (Estado IN ('Pendiente', 'Abonado', 'Archivado')),
    CampoLibre1 TEXT,
    CampoLibre2 TEXT,
    CampoLibre3 TEXT,
    UNIQUE (IdConcepto, Periodo)
);

-- 3.38 CeldaPlanilla (pedido de la clienta: planilla flotante de anotaciones/cálculos
-- simples que reemplaza a la calculadora en F2, ver app.negocio.planilla_flotante) —
-- una fila por celda con contenido o formato propio (sin fila = celda vacía, sin
-- estilo); IdCelda es la dirección tipo "A1"/"B12", no un id autoincremental ---------
CREATE TABLE IF NOT EXISTS CeldaPlanilla (
    IdCelda TEXT PRIMARY KEY,
    Contenido TEXT NOT NULL DEFAULT '',
    Negrita INTEGER NOT NULL DEFAULT 0,
    ColorTexto TEXT,
    ColorFondo TEXT,
    FormatoNumero INTEGER NOT NULL DEFAULT 0,
    Alineacion TEXT
);

-- 3.39 AnchoColumnaPlanilla (pedido de la clienta: que el ancho de columna
-- elegido a mano en la planilla flotante se conserve al cerrar el sistema
-- y volver a abrirlo, mismo criterio de persistencia permanente que el
-- resto de esa pantalla, ver app.negocio.planilla_flotante) — una fila por
-- columna con un ancho elegido a mano (sin fila = ancho default de Qt) ---
CREATE TABLE IF NOT EXISTS AnchoColumnaPlanilla (
    Columna INTEGER PRIMARY KEY,
    Ancho INTEGER NOT NULL
);

-- 3.40 Facturación mensual: caso especial "Myrian Castro" (pedido
-- explícito de la clienta: "le hago dos facturas por mes... vos lo
-- acomodás en base a la estética y a la organización de las solapas y
-- los diseños que venimos manejando") — configuración singleton (una
-- sola fila, igual criterio que `Configuracion`) con las variables que
-- la clienta pidió poder ajustar ("todo eso si se puede setear con
-- distintos checks... por si la forma de hacer la cuenta va
-- cambiando"): a qué Profesional aplica, qué día de la semana se
-- cuenta en el período (default Lunes), el multiplicador del primer
-- concepto (default 12, "cantidad de horas por día a facturar"), el
-- valor hora independiente que se factura, el Consultorio de referencia
-- para el cuadro informativo y el multiplicador de ESE cuadro (default
-- 4, las horas reales que tiene reservadas ese día), más la Cuenta
-- receptora de las dos facturas que genera. El % de descuento del
-- cuadro informativo YA NO es un campo configurable acá (quitado a
-- pedido explícito de la clienta: "El porcentaje lo trae solo de la
-- liquidación a la que hace referencia el período seleccionado, eso va
-- cambiando si hay cambio en la cantidad de horas que reserva la
-- profesional") — se calcula en vivo contra la liquidación real de ese
-- profesional/período (`app.negocio.facturacion_myrian_castro.
-- _porcentaje_descuento_vigente`).
CREATE TABLE IF NOT EXISTS ConfiguracionMyrianCastro (
    IdConfiguracionMyrianCastro INTEGER PRIMARY KEY CHECK (IdConfiguracionMyrianCastro = 1),
    IdProfesional INTEGER REFERENCES Profesional(IdProfesional),
    DiaSemana TEXT NOT NULL DEFAULT 'Lunes',
    MultiplicadorConcepto1 REAL NOT NULL DEFAULT 12,
    ValorHoraFactura REAL NOT NULL DEFAULT 0,
    IdConsultorioReferencia INTEGER REFERENCES Consultorio(IdConsultorio),
    MultiplicadorCuadroInformativo REAL NOT NULL DEFAULT 4,
    CuentaReceptora TEXT
);

-- 3.41 InstanciaFacturacionMyrianCastro: rastrea qué fila de
-- `RegistroFacturacionMensual` corresponde a cada (Período, Nº de
-- concepto 1 o 2) generada desde la solapa "Myrian Castro" — "Generar
-- facturas" es idempotente por período (un segundo click para el mismo
-- período ACTUALIZA esas dos filas en vez de duplicarlas), mismo
-- criterio UNIQUE que `InstanciaFacturacionMensual`.
CREATE TABLE IF NOT EXISTS InstanciaFacturacionMyrianCastro (
    IdInstancia INTEGER PRIMARY KEY AUTOINCREMENT,
    Periodo TEXT NOT NULL,
    NumeroConcepto INTEGER NOT NULL CHECK (NumeroConcepto IN (1, 2)),
    IdRegistroFacturacion INTEGER NOT NULL REFERENCES RegistroFacturacionMensual(IdRegistroFacturacion),
    UNIQUE (Periodo, NumeroConcepto)
);

-- 3.42 Facturación mensual: caso especial "Inquilinos" ("Le tengo que
-- hacer dos facturas por mes a dos inquilinos, uno por cada local
-- comercial que tengo cargado en el base. Se pueden agregar y sacar
-- locales comerciales..."). A diferencia de Myrian Castro (un solo
-- profesional fijo), acá la clienta pidió un conjunto CONFIGURABLE de
-- locales a facturar — una fila por local, no un singleton.
-- `ConfiguracionInquilino` guarda, por local: a qué InmueblePersonal
-- corresponde, a qué PersonaFamilia (el inquilino, categoría
-- "Inquilinos") se le factura, el texto del concepto (editable, "los
-- conceptos que sean editables también"), el importe a facturar
-- (manual — no hay fórmula para esto, a diferencia de Myrian Castro) y
-- la Cuenta receptora de ESE local en particular ("a ambas solapas
-- también tengo que setear la cuenta receptora").
CREATE TABLE IF NOT EXISTS ConfiguracionInquilino (
    IdConfiguracionInquilino INTEGER PRIMARY KEY AUTOINCREMENT,
    IdInmueble INTEGER NOT NULL REFERENCES InmueblePersonal(IdInmueblePersonal),
    IdPersonaFamilia INTEGER REFERENCES PersonaFamilia(IdPersonaFamilia),
    ConceptoAFacturar TEXT,
    Importe REAL NOT NULL DEFAULT 0,
    CuentaReceptora TEXT,
    -- Activo en 0 = "sacado" para siempre (pedido explícito: "se pueden
    -- agregar y sacar locales comerciales") — mismo criterio que
    -- `ConceptoControlPago.Activo`: deja de generar facturas nuevas pero
    -- conserva el historial de las ya generadas.
    Activo INTEGER NOT NULL DEFAULT 1
);

-- 3.43 InstanciaFacturacionInquilino: mismo criterio de idempotencia por
-- período que `InstanciaFacturacionMyrianCastro`, acá por
-- (Período, local configurado) en vez de (Período, Nº de concepto).
CREATE TABLE IF NOT EXISTS InstanciaFacturacionInquilino (
    IdInstancia INTEGER PRIMARY KEY AUTOINCREMENT,
    Periodo TEXT NOT NULL,
    IdConfiguracionInquilino INTEGER NOT NULL REFERENCES ConfiguracionInquilino(IdConfiguracionInquilino),
    IdRegistroFacturacion INTEGER NOT NULL REFERENCES RegistroFacturacionMensual(IdRegistroFacturacion),
    UNIQUE (Periodo, IdConfiguracionInquilino)
);

-- 3.44 Facturación mensual: caso especial "Rendición IT Expert SRL" —
-- pedido explícito de la clienta: "Tengo un familiar que tiene una
-- empresa, a la cual le hago facturas y también compro cosas a nombre
-- de la empresa de él. Por cada factura propia que le genero el me
-- reintegra el 3,5% del total facturado, y de las facturas de terceros
-- detalladas el me devuelve el IVA y las distintas percepciones...".
-- A diferencia de Myrian Castro/Inquilinos, acá NO se genera nada en
-- "Facturas para emitir" — es una herramienta de rendición de cuentas
-- aparte (réplica del modelo en PDF que adjuntó), con su propio PDF
-- propio. `ConfiguracionRendicionITExpert` (singleton) guarda el único
-- número configurable de la fórmula, el % de reintegro (default 3,5,
-- "Porcentaje facturas Marcelo (3,5%)" del modelo).
CREATE TABLE IF NOT EXISTS ConfiguracionRendicionITExpert (
    IdConfiguracionRendicionITExpert INTEGER PRIMARY KEY CHECK (IdConfiguracionRendicionITExpert = 1),
    PorcentajeReintegro REAL NOT NULL DEFAULT 3.5
);

-- 3.45 FacturaPropiaITExpert: fila de la tabla "FACTURAS DE MARCELO A
-- ARIEL" del modelo — una factura propia emitida en el período (Fecha/
-- Comprobante/Emisor/Concepto/Importe, todo editable, "los conceptos
-- que sean editables y los montos a facturar también"). El Comprobante
-- es el número de la factura real ya emitida (texto libre, no se
-- auto-genera). `Destinatario` (pedido explícito: "Destinatario (por
-- defecto IT Expert SRL)") es el NOMBRE de la `PersonaFamilia` elegida
-- (catálogo "Empresas y comercios") a la que se le factura — se guarda
-- el nombre, igual criterio que `Emisor`, para que un cambio futuro del
-- destinatario "default" no corra el piso de facturas ya emitidas.
-- `CuentaReceptora` (pedido explícito: "la cuenta receptora vinculada"
-- al trasladar a "Facturas para emitir") es la `ListaEditable`
-- "CuentaReceptora" ya usada en toda Facturación mensual. CUIT/
-- Condición fiscal/Relación del emisor Y del destinatario se resuelven
-- siempre EN VIVO contra su propia `PersonaFamilia` (`generar_facturas`),
-- nunca se duplican acá.
CREATE TABLE IF NOT EXISTS FacturaPropiaITExpert (
    IdFacturaPropiaITExpert INTEGER PRIMARY KEY AUTOINCREMENT,
    Periodo TEXT NOT NULL,
    Fecha TEXT,
    Comprobante TEXT,
    Emisor TEXT,
    Destinatario TEXT,
    Concepto TEXT,
    Importe REAL NOT NULL DEFAULT 0,
    CuentaReceptora TEXT
);

-- 3.46 FacturaTerceroITExpert: fila de la tabla "FACTURAS POR COMPRAS
-- VARIAS HECHAS POR MARCELO" del modelo — mismas columnas que el PDF
-- de referencia adjuntado (Total facturado/IVA/Percepción IVA/Perc. IB
-- Pcia/Perc. IB CABA/Costo envíos/Otros impuestos), todas opcionales
-- salvo que se completen (la mayoría de las facturas reales solo usan
-- una o dos). El comprobante subido para esta fila (si lo hay) no se
-- persiste acá — se resuelve escaneando la carpeta por el Id de esta
-- fila, mismo criterio que Factura maestra/Comprobantes de pago.
CREATE TABLE IF NOT EXISTS FacturaTerceroITExpert (
    IdFacturaTerceroITExpert INTEGER PRIMARY KEY AUTOINCREMENT,
    Periodo TEXT NOT NULL,
    Fecha TEXT,
    Comprobante TEXT,
    Emisor TEXT,
    -- Pedido explícito de la clienta: "agregame luego del 'Emisor' una
    -- columna que diga 'Detalle' como para poner ahi lo que se está
    -- comprando" — solo en la pantalla/comprobante subido, nunca en el
    -- PDF (el modelo adjuntado no tiene esta columna).
    Detalle TEXT,
    TotalFacturado REAL NOT NULL DEFAULT 0,
    IVA REAL NOT NULL DEFAULT 0,
    PercepcionIVA REAL NOT NULL DEFAULT 0,
    PercIBPcia REAL NOT NULL DEFAULT 0,
    PercIBCABA REAL NOT NULL DEFAULT 0,
    CostoEnvios REAL NOT NULL DEFAULT 0,
    OtrosImpuestos REAL NOT NULL DEFAULT 0
);

-- 3.47 InstanciaFacturacionITExpert: rastrea qué `RegistroFacturacionMensual`
-- ("Facturas para emitir") corresponde a cada fila de `FacturaPropiaITExpert`
-- ("Facturas familiares") ya trasladada con el botón "Generar facturas" de
-- la solapa "Rendición IT Expert SRL" — pedido explícito de la clienta:
-- "que pase todas las facturas y no solo una, si por un bug se pasó algo
-- que quedó mal y luego se corrige que ese registro mal generado se pueda
-- revertir". A diferencia de `InstanciaFacturacionMyrianCastro`/
-- `InstanciaFacturacionInquilino` (que rastrean por Período porque un
-- mismo Profesional/local se repite período tras período), acá alcanza
-- con `IdFacturaPropiaITExpert` solo: cada fila de "Facturas familiares"
-- ya pertenece a un único período propio y nunca se reusa para otro.
-- Sumada a `_TABLAS_INSTANCIA_CASO_ESPECIAL` (`app.negocio.facturacion_
-- mensual`), habilita de rebote el mismo mecanismo de "Deshacer" (revertir
-- la generación) ya usado por esos dos casos especiales.
CREATE TABLE IF NOT EXISTS InstanciaFacturacionITExpert (
    IdInstancia INTEGER PRIMARY KEY AUTOINCREMENT,
    IdFacturaPropiaITExpert INTEGER NOT NULL UNIQUE REFERENCES FacturaPropiaITExpert(IdFacturaPropiaITExpert),
    IdRegistroFacturacion INTEGER NOT NULL REFERENCES RegistroFacturacionMensual(IdRegistroFacturacion)
);
