"""Punto de entrada de la interfaz gráfica (Etapa 8+: ensamblado de GUI)."""
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QLibraryInfo, QLocale, Qt, QTimer, QTranslator
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from app.db.connection import DB_PATH_DEFAULT
from app.db.init_db import init_database
from app.db.seed import sembrar_valores_por_defecto
from app.gui.dialogos_seguridad import DialogoBaseDesactualizada, DialogoLogin, MonitorInactividad
from app.gui.main_window import Seccion, VentanaPrincipal
from app.gui.recursos import RUTA_ICONO
from app.gui.widgets.pantalla_carga import crear_pantalla_carga
from app.gui.widgets.sonidos import establecer_conexion as establecer_conexion_sonidos
from app.gui.widgets.sonidos import instalar_sonidos_alerta
from app.gui.pantallas.archivos_y_listas import PantallaArchivosYListas
from app.gui.pantallas.balance import PantallaBalanceDelNegocio
from app.gui.pantallas.base_datos_espacio import PantallaBaseDatosEspacio
from app.gui.pantallas.base_datos_personal import PantallaBaseDatosPersonal
from app.gui.pantallas.configuracion import ConfiguracionGeneral
from app.gui.pantallas.control_pagos import PantallaControlPagos
from app.gui.pantallas.disponibilidad import PantallaDisponibilidad
from app.gui.pantallas.estadisticas import PantallaEstadisticas
from app.gui.pantallas.facturacion_mensual import PantallaFacturacionMensual
from app.gui.pantallas.grilla_y_mensajeria import PantallaGrillaYMensajeria
from app.gui.pantallas.liquidacion import ProcesoLiquidacion
from app.gui.pantallas.llaves_y_otros_conceptos import PantallaLlavesYOtrosConceptos
from app.gui.pantallas.novedades import PantallaRegistroAusencias
from app.gui.pantallas.pagos import PantallaPagos
from app.gui.pantallas.panel_control import PantallaBackupYAvanceMes
from app.gui.pantallas.placas_para_timbres import PantallaPlacasParaTimbres
from app.gui.pantallas.profesionales import PantallaProfesionales
from app.gui.pantallas.reservas import PantallaReservas
from app.gui.pantallas.usuarios import PantallaUsuarios
from app.gui.pantallas.valores import PantallaValores
from app.gui.pantallas.vista_rapida_espacio import PantallaVistaRapidaYConfiguracionEspacio
from app.gui.pantallas.vista_rapida_personal import PantallaVistaRapidaYConfiguracionPersonal
from app.negocio.backup import (
    activar_modo_sin_sincronizar,
    generar_backup,
    hay_backup_mas_reciente_sin_sincronizar,
    modo_sin_sincronizar_activo,
    restaurar_backup,
)
from app.negocio.instancia_unica import BloqueoInstanciaUnica, InstanciaYaAbierta
from app.negocio.secciones_activas import asegurar_secciones_activas, secciones_inactivas
from app.negocio.seguridad import asegurar_permisos_pantalla
from app.version import NOMBRE_PROGRAMA


def construir_secciones(usuario: sqlite3.Row | None = None, conn: sqlite3.Connection | None = None) -> list[Seccion]:
    # Se arma como lista mutable (en vez de un literal) porque la sección
    # "Archivos y listas" necesita la lista completa para poder armar el
    # manual de usuario (junta la ayuda de todas las demás, vía el botón
    # "Manual del usuario" de su solapa Gestor de archivos del espacio) —
    # su fábrica captura `secciones` por referencia y para cuando de
    # verdad se llama (al construir VentanaPrincipal) la lista ya está
    # completa.
    #
    # `usuario` (Seguridad): el usuario ya logueado (`gui_main.main` hace
    # el login antes de armar esta lista) — solo lo necesita "Usuarios y
    # permisos", para poder registrar quién resetea una contraseña ajena.
    # `None` (el default que usan los tests que llaman esta función sin
    # loguearse) deja esa pantalla sin ese dato, ver `PantallaUsuarios`.
    secciones: list[Seccion] = []

    # Categorías finales (puntos 19/20 de "Correcciones para próxima
    # versión", SistemaDF v0.11.2026.10): "Sistema" pasa a llamarse
    # "Parámetros del sistema", y "Operativa diaria" pasa a mostrar el
    # nombre del espacio ya configurado (en mayúsculas, mismo criterio
    # que el resto del sistema) en vez de un nombre de categoría fijo.
    # Como `VentanaPrincipal` arma un separador cada vez que la categoría
    # cambia respecto de la sección anterior (no agrupa por nombre
    # repetido en toda la lista), las de "Parámetros del sistema" van
    # todas juntas primero, las de la categoría del espacio después y
    # las de "Módulo personal y familiar" al final — el orden dentro de
    # cada categoría es un orden pedido explícito de la clienta (ver
    # CLAUDE.md, "Rediseño/reubicación de algunos formularios y
    # solapas").
    # Fallback de "nombre del espacio" PROPIO de este menú (distinto del
    # fallback "Espacio Ramos Consultorios" que usan los PDFs/textos del
    # negocio, sección "Localidad (catálogo propio...)"): pedido
    # explícito de la clienta — una base recién instalada, sin "Nombre
    # del espacio" configurado todavía, tiene que mostrar "SISTEMA DF"
    # en el menú lateral (el nombre del PROGRAMA, no el de un negocio de
    # ejemplo que no es el suyo) hasta que se cargue el nombre real
    # desde la solapa "Configuración" de "Vista rápida y configuración".
    categoria_sistema = "Parámetros del sistema"
    if conn is not None:
        fila_cfg = conn.execute("SELECT NombreEspacio FROM Configuracion WHERE IdConfiguracion = 1").fetchone()
        nombre_espacio = (fila_cfg["NombreEspacio"] if fila_cfg else None) or "Sistema DF"
    else:
        nombre_espacio = "Sistema DF"
    categoria_espacio = nombre_espacio.upper()
    categoria_modulos_extendidos = "Módulo personal y familiar"

    secciones.extend([
        Seccion(
            "Backup y avance de mes", lambda conn: PantallaBackupYAvanceMes(conn), categoria=categoria_sistema,
            ayuda="Solapa Backup y avance de mes: generación de backup manual, restaurar backup y avance "
            "de mes. Solapa Importación datos desde Excel: importación masiva inicial de datos desde una "
            "planilla Excel.",
        ),
        Seccion(
            "Archivos y listas", lambda conn: PantallaArchivosYListas(conn, secciones), categoria=categoria_sistema,
            ayuda="Solapa Gestor de archivos {Nombre espacio}: fotos y documentos de edificios, unidades y "
            "consultorios usados en Propuesta/Disponibilidad/Liquidación/Oferta, más el botón "
            "\"Manual del usuario\" para regenerarlo contra el estado actual del sistema. Solapa "
            "Listas editables del sistema: listas de referencia usadas por otras pantallas.",
        ),
        Seccion(
            "Configuración general", lambda conn: ConfiguracionGeneral(conn, secciones), categoria=categoria_sistema,
            ayuda="Modo oscuro y cantidad de decimales en los montos (alcance general del sistema). "
            "Solapa Archivos y backup: carpeta base de archivos generados y carpeta de backup. Solapa "
            "Modo QA: fecha ficticia para pruebas. Solapa Seguridad: minutos de inactividad para "
            "bloqueo automático. Solapa Sonidos de alerta: sonido configurable por tipo de cartel. "
            "Solapa Secciones activas: check por Seccion del menú, desactivarlo la oculta del sistema.",
        ),
        Seccion(
            "Usuarios y permisos",
            lambda conn: PantallaUsuarios(conn, usuario["IdUsuario"] if usuario else None),
            categoria=categoria_sistema,
            ayuda="Alta y baja de usuarios del sistema, nivel de acceso de cada uno, reseteo de "
            "contraseña, historial de cambios de contraseña, y qué nivel mínimo requiere cada "
            "pantalla del menú.",
        ),
        Seccion(
            "Vista rápida y configuración",
            lambda conn: PantallaVistaRapidaYConfiguracionEspacio(conn),
            categoria=categoria_espacio,
            ayuda="Solapa Vista rápida: resumen del estado actual del espacio (ocupación, estadísticas "
            "principales, próximos vencimientos). Solapa Configuración: nombre del espacio, logo y otros "
            "parámetros propios del espacio, más Grilla y ocupación/Bloques rígidos/Valores y "
            "liquidación/Porcentajes de días especiales. Solapas Saldos iniciales/Depurar historial de "
            "prueba: ajuste manual del saldo anterior de cada profesional R/A y borrado de historial de "
            "prueba hasta un período de corte (pide la contraseña maestra, es irreversible).",
        ),
        Seccion(
            "Base de datos", lambda conn: PantallaBaseDatosEspacio(conn, secciones), categoria=categoria_espacio,
            ayuda="Localidades, Edificios, Unidades, Consultorios y Responsables — la estructura física y "
            "de contacto del espacio, en el orden de la cadena de referencias entre ellos. Solapas "
            "Condiciones y normas/Detalles complementarios de la propuesta/Textos del sistema: listas y "
            "textos de referencia usados por otras pantallas y por el PDF de Propuesta.",
        ),
        Seccion(
            "Grilla y mensajería", lambda conn: PantallaGrillaYMensajeria(conn), categoria=categoria_espacio,
            ayuda="Solapa Grilla semanal: grilla filtrable por localidad/edificio/unidad/día/profesional, "
            "con período propio y dos modos de visualización (reservas regulares o aisladas), más "
            "referencias de colores. Solapa Centro de mensajería: arma los mensajes de WhatsApp "
            "predefinidos (individuales o grupales) para las distintas situaciones habituales de "
            "comunicación con los profesionales. Solapa Mensajes predefinidos: plantillas de mensaje "
            "propias, editables.",
        ),
        Seccion(
            "Reservas", lambda conn: PantallaReservas(conn), categoria=categoria_espacio,
            ayuda="Alta, edición y baja de reservas (regulares y aisladas) por profesional, consultorio y "
            "franja. Solapa Reserva extraordinaria: un cobro de ítem libre y monto manual para un "
            "profesional categoría A, con el mismo mensaje de detalle que una aislada común.",
        ),
        Seccion(
            "Valores", lambda conn: PantallaValores(conn), categoria=categoria_espacio,
            ayuda="Solapa Valores vigentes: valor hora regular/aislada de cada consultorio, filtrable, "
            "con resumen de promedios. Solapas Aumentos/Esquema de descuentos: simula el impacto de un "
            "aumento de valores antes de confirmarlo (y lo aplica a todos los valores correspondientes), "
            "y define los tramos del esquema de descuentos por horas semanales.",
        ),
        Seccion(
            "Liquidaciones", lambda conn: ProcesoLiquidacion(conn), categoria=categoria_espacio,
            ayuda="Solapas Emisión de archivos/Estado de cuenta: genera la liquidación PDF de cada "
            "profesional para el período seleccionado, con descuentos por feriados/licencias/"
            "vacaciones ya aplicados, y el estado de cuenta con su historial de liquidaciones "
            "emitidas. Solapa Feriados y fechas especiales: catálogo de feriados y días no "
            "laborables, cargados a mano.",
        ),
        Seccion(
            "Pagos", lambda conn: PantallaPagos(conn), categoria=categoria_espacio,
            ayuda="Registro de pagos recibidos, planes de pago con refinanciación e interés por saldos "
            "atrasados, y estado de cuenta del profesional.",
        ),
        Seccion(
            "Registro de ausencias", lambda conn: PantallaRegistroAusencias(conn), categoria=categoria_espacio,
            ayuda="Solapas Vacaciones/Licencias/Ausencias por motivos varios: plazos por inactividad de un "
            "profesional cargados manualmente, con su vista previa de la grilla operativa. Solapa Tipos "
            "de licencia: catálogo de tipos de licencia disponibles para cargarle a un profesional.",
        ),
        Seccion(
            "Disponibilidad", lambda conn: PantallaDisponibilidad(conn), categoria=categoria_espacio,
            ayuda="Solapa Oferta de consultorios: búsqueda de horarios libres que cumplen criterios "
            "combinados (franjas, días, consultorio) para armar una oferta en PDF a un profesional "
            "interesado. Solapa Lista de espera: profesionales interesados en un horario que hoy está "
            "ocupado — el sistema avisa automáticamente cuando ese horario se libera. Solapa Archivos "
            "para enviar: regenerar a demanda los documentos que ya se generan solos en el avance de "
            "mes (Propuesta, Disponibilidad).",
        ),
        Seccion(
            "Profesionales", lambda conn: PantallaProfesionales(conn), categoria=categoria_espacio,
            ayuda="Solapa Listado de profesionales: alta, baja y edición de profesionales, con su "
            "categoría, código y la documentación adjunta de cada uno. Solapa Profesiones y "
            "tratamientos: catálogo de profesiones disponibles para asignarle a un profesional.",
        ),
        Seccion(
            "Llaves y otros conceptos", lambda conn: PantallaLlavesYOtrosConceptos(conn), categoria=categoria_espacio,
            ayuda="Solapa Movimientos y tenencias de llaves: entrega y devolución de llaves con depósito, "
            "y definición de a qué edificio/unidad da acceso cada llave. Solapas Registro de cargos "
            "especiales/Estado de cuenta: cargos extraordinarios (ajustes puntuales) que se suman a la "
            "liquidación de un profesional, y su historial.",
        ),
        Seccion(
            "Placas para timbres", lambda conn: PantallaPlacasParaTimbres(conn), categoria=categoria_espacio,
            ayuda="Solapa Búsqueda y asignación de placas: qué profesional tiene placa en qué posición "
            "del tablero de cada unidad, filtrable por localidad/edificio/unidad/profesional; desde ahí "
            "se asigna, reasigna o libera una posición. Solapa Impresión de placas en papel: arma una "
            "selección puntual de profesionales y genera la hoja para cortar e imprimir.",
        ),
        Seccion(
            "Estadísticas", lambda conn: PantallaEstadisticas(conn), categoria=categoria_espacio,
            ayuda="Indicadores generales del espacio: ocupación, ingresos y otras métricas agregadas.",
        ),
        Seccion(
            "Balance del negocio", lambda conn: PantallaBalanceDelNegocio(conn), categoria=categoria_espacio,
            ayuda="Solapa Gastos: gastos operativos del espacio, usados en los cálculos de estadísticas. "
            "Solapa Ingresos: ingresos por horas regulares/aisladas/feriados trabajados de un período. "
            "Solapa Resultado: ingresos menos gastos del período, para el mismo alcance de ubicación.",
        ),
    ])

    # "Módulo personal y familiar": pedido explícito de la clienta —
    # categoría PROPIA, siempre visible (antes condicionada a
    # `Configuracion.ModulosExtendidos`; el check se eliminó de
    # Configuración general — "damos por sentado que siempre se
    # muestran los módulos extendidos de ahora en más"). Acá va
    # cualquier módulo extendido que se sume más adelante (ME2-ME6), no
    # solo "Control de pagos"/"Facturación mensual".
    secciones.extend([
        Seccion(
            "Vista rápida y configuración",
            lambda conn: PantallaVistaRapidaYConfiguracionPersonal(conn),
            categoria=categoria_modulos_extendidos,
            ayuda="Solapa Vista rápida: todavía sin contenido asignado. Solapa Configuración: todavía sin "
            "parámetros propios.",
        ),
        Seccion(
            "Base de datos", lambda conn: PantallaBaseDatosPersonal(conn), categoria=categoria_modulos_extendidos,
            ayuda="Solapas Inmuebles personales/Rodados/Personas: catálogos de Afectación para lo que no "
            "es del espacio, usados por Control de pagos y Facturación mensual.",
        ),
        Seccion(
            "Control de pagos", lambda conn: PantallaControlPagos(conn), categoria=categoria_modulos_extendidos,
            ayuda="Solapa Carga y control: control mes a mes de todo lo que hay que abonar, del espacio o "
            "personal/familiar, con generación automática de período y sincronización con Balance del "
            "negocio para lo imputado al espacio. Solapa Historial: consulta de todo lo cargado, filtrable "
            "por categoría/concepto/afectación/medio de pago.",
        ),
        Seccion(
            "Facturación mensual", lambda conn: PantallaFacturacionMensual(conn),
            categoria=categoria_modulos_extendidos,
            ayuda="Solapa Ingreso de datos: carga manual de una transferencia recibida ya identificada, con "
            "búsqueda por CUIT/nombre contra profesionales del espacio u otras personas ya cargadas. Solapa "
            "Listado por período: lo cargado a mano más lo que se genera solo para cualquier profesional o "
            "persona con 'Incluír en el listado de facturación' tildado, con botones de Facturado/Archivar/"
            "Deshacer y de copiar CUIT/Concepto al portapapeles.",
        ),
    ])

    # Pedido explícito de la clienta ("Secciones activas", solapa nueva
    # de "Configuración general"): una Seccion desactivada ahí no tiene
    # que mostrarse más en el sistema — se filtra EN EL MISMO objeto
    # `secciones` (no una lista nueva) porque "Archivos y listas"/"Base
    # de datos" ya capturaron esta lista por referencia más arriba (para
    # el Manual del usuario/la ayuda contextual): filtrar in-place hace
    # que esos dos también dejen de listar la Seccion oculta. Sin `conn`
    # (algunos tests llaman esta función sin loguearse) no hay nada para
    # filtrar — ninguna Seccion nace oculta.
    if conn is not None:
        asegurar_secciones_activas(conn, [(s.nombre, s.categoria) for s in secciones])
        inactivas = secciones_inactivas(conn)
        secciones[:] = [s for s in secciones if (s.nombre, s.categoria) not in inactivas]
    return secciones


def instalar_traduccion_es(app: QApplication) -> QTranslator:
    """Pedido de la clienta: los botones de los cuadros de diálogo del
    sistema (`QMessageBox.question`, etc.) tienen que decir "Sí"/"No",
    no "Yes"/"No" como vienen por default. Esos textos no son nuestros
    — son los botones ESTÁNDAR de Qt (`QMessageBox.StandardButton.Yes`/
    `.No`, también Aceptar/Cancelar/Guardar en otros diálogos), que Qt
    muestra en inglés salvo que se cargue su propia traducción oficial
    al español (`qt_es.qm`, instalada junto con PySide6) — no hace
    falta tocar ninguno de los `QMessageBox` del sistema uno por uno.

    `traductor` queda con `app` como padre (se destruye con ella) —
    devolverlo además es solo para poder comprobarlo desde un test."""
    traductor = QTranslator(app)
    traductor.load("qt_es", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath))
    app.installTranslator(traductor)
    return traductor


def _ofrecer_restaurar_backup(db_path: Path) -> None:
    """Instalación en máquina nueva (sección 2): si no hay base de datos
    todavía, ofrece restaurar el último backup desde una carpeta de
    Google Drive que el operador ya tenga sincronizada en esta máquina
    (ver app.negocio.backup — el backup en sí ya asume esa carpeta, acá
    solo se recorre en sentido inverso)."""
    respuesta = QMessageBox.question(
        None, NOMBRE_PROGRAMA,
        "No se encontró una base de datos en esta máquina.\n\n"
        "¿Querés restaurar el último backup desde una carpeta de Google Drive ya sincronizada acá?",
    )
    if respuesta != QMessageBox.StandardButton.Yes:
        return
    carpeta = QFileDialog.getExistingDirectory(None, "Elegir la carpeta de backups de Google Drive")
    if not carpeta:
        return
    try:
        origen = restaurar_backup(Path(carpeta), db_path)
    except ValueError as error:
        QMessageBox.warning(None, "Restaurar backup", str(error))
        return
    QMessageBox.information(None, "Restaurar backup", f"Se restauró: {origen.name}")


def _abrir_en_solo_lectura(db_path: Path) -> tuple[sqlite3.Connection, Path]:
    """Opción "Ver solo lectura" de `DialogoBaseDesactualizada`: copia el
    archivo viejo a una carpeta temporal y arranca sobre ESA copia, no
    sobre el archivo real ni sobre nada sincronizado — lo que se haga
    en esta sesión se pierde al cerrar (la carpeta temporal no
    sobrevive, y el archivo viejo original queda sin tocar, así que el
    próximo arranque vuelve a detectar la misma base desactualizada y
    repite este mismo cartel, tal como pidió la clienta).

    No es un archivo SQLite abierto en modo de solo lectura real
    (`file:...?mode=ro`): `init_database`/`sembrar_valores_por_defecto`
    corren migraciones y siembra en CADA arranque, que necesitan poder
    escribir — una base vieja puede estar atrasada varias migraciones,
    y abrirla de verdad en solo lectura haría fallar el arranque mismo.
    Trabajar sobre una copia descartable da la misma garantía que
    importa (nada de lo que pase en esta sesión puede llegar a pisar
    la base real ni la sincronizada) sin romper el arranque por eso.

    `activar_modo_sin_sincronizar` se aplica sobre la COPIA (nunca
    sobre `db_path`, el archivo real) para que, si de todas formas se
    tocara algún botón de backup durante esta sesión, `generar_backup`
    se niegue — mismo mecanismo que ya existía para el modo "sin
    sincronizar" persistente, reutilizado acá para una sesión que de
    por sí ya es descartable."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="espacioramos_solo_lectura_"))
    copia = tmp_dir / db_path.name
    shutil.copy2(db_path, copia)
    activar_modo_sin_sincronizar(copia)
    conn = init_database(copia)
    sembrar_valores_por_defecto(conn)
    return conn, copia


def main() -> None:
    db_path = Path(sys.argv[1]) if len(sys.argv) > 1 else DB_PATH_DEFAULT

    # La política de redondeo de escala explícita evita que un factor
    # fraccionario (125%, 150%) introduzca un desajuste de redondeo entre
    # lo que se calculó a un tamaño lógico y lo que termina pintándose en
    # píxeles físicos. Tiene que fijarse ANTES de crear la QApplication —
    # después no tiene efecto.
    #
    # Se probó además fijar la fuente de toda la app a "Segoe UI"
    # (`app.setFont(...)`, para que el ancho real del texto no dependiera
    # de la fuente default de cada instalación de Windows) pero se
    # revirtió a pedido explícito de la clienta: esa fuente resolvía un
    # tamaño de punto más grande que el default que ya traía su Windows,
    # y contra los anchos/altos fijos calibrados pixel a pixel en todo el
    # sistema eso apelmazaba el contenido y dejaba cosas fuera de la
    # pantalla. Vuelve a usarse la fuente nativa de cada instalación,
    # como estaba antes de ese cambio — el ajuste visual de fondo (si
    # hace falta volver a independizar los tamaños de la máquina) queda
    # para retomar en una ronda aparte, después de pulir la lógica.
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    instalar_traduccion_es(app)
    # Sonidos de alerta configurables por tipo (éxito/error/advertencia/
    # confirmación) para TODOS los carteles del sistema (ver
    # app/gui/widgets/sonidos.py) — mismo criterio que `instalar_
    # traduccion_es`, un mecanismo compartido que se instala una sola vez
    # acá en vez de tocar cada pantalla. La conexión real recién se suma
    # más abajo (`establecer_conexion_sonidos`, cuando ya está resuelta
    # del todo) — hasta entonces los carteles (si los hay) suenan con el
    # comportamiento de siempre.
    instalar_sonidos_alerta()
    # Ícono del programa (ver app/gui/recursos y app/gui/widgets/pantalla_
    # carga.py) — aplicado a nivel de QApplication para que cualquier
    # ventana/diálogo del sistema (que no pise el suyo propio) lo herede,
    # mismo criterio que `app.setFont(...)` en su momento.
    app.setWindowIcon(QIcon(str(RUTA_ICONO)))
    # Pedido de la clienta: todos los selectores de fecha del sistema
    # arrancan la semana en lunes, no en domingo. `QLocale(Spanish)` ya
    # tiene `firstDayOfWeek() == Monday` por default (criterio ISO) —
    # fijarlo como locale POR DEFECTO de toda la aplicación alcanza para
    # que CUALQUIER `QDateEdit` (su calendario emergente incluido), lo
    # haya llamado o no con `.setLocale(_LOCALE_ES)` a mano en su propia
    # pantalla, herede este comportamiento sin tener que tocar cada
    # instancia una por una en todo el código.
    QLocale.setDefault(QLocale(QLocale.Language.Spanish))

    if not db_path.exists():
        _ofrecer_restaurar_backup(db_path)

    bloqueo = BloqueoInstanciaUnica(db_path)
    try:
        bloqueo.adquirir()
    except InstanciaYaAbierta as error:
        QMessageBox.critical(None, NOMBRE_PROGRAMA, str(error))
        sys.exit(1)

    conn = init_database(db_path)
    sembrar_valores_por_defecto(conn)

    # Detección de base local desactualizada (ver CLAUDE.md, sección
    # "Backup y sincronización"): salvo que esta máquina ya eligió
    # trabajar en "modo local, sin sincronizar" (no se vuelve a preguntar
    # cada vez que se abre el programa en ese estado — ver el docstring
    # de DialogoBaseDesactualizada), si apareció un backup más nuevo
    # sincronizado desde otra instalación, hay que restaurarlo o elegir
    # explícitamente seguir sin sincronizar antes de llegar al login.
    if not modo_sin_sincronizar_activo(db_path):
        backup_mas_nuevo = hay_backup_mas_reciente_sin_sincronizar(conn)
        if backup_mas_nuevo is not None:
            dialogo_desactualizada = DialogoBaseDesactualizada(conn, backup_mas_nuevo.name)
            if dialogo_desactualizada.exec() != DialogoBaseDesactualizada.DialogCode.Accepted:
                bloqueo.liberar()
                sys.exit(0)
            if dialogo_desactualizada.accion == "solo_lectura":
                # Cerrar la conexión vieja ANTES de copiar el archivo —
                # mismo motivo que en "restaurar" más abajo (una
                # conexión abierta encima de un archivo puede fallar al
                # copiarlo, sobre todo en Windows).
                conn.close()
                conn, db_path = _abrir_en_solo_lectura(db_path)
            elif dialogo_desactualizada.accion == "pisar_sincronizado":
                # No hace falta cerrar/reabrir la conexión: se sigue
                # trabajando sobre el mismo archivo de siempre, solo que
                # ahora pasa a ser la versión "oficial" — `generar_
                # backup` sube un backup nuevo (con esta copia vieja)
                # más reciente que cualquier otro ya sincronizado, y
                # actualiza `UltimoBackupPropio` en el lugar.
                try:
                    generar_backup(conn)
                except ValueError as error:
                    QMessageBox.warning(None, "Pisar lo sincronizado", str(error))
                else:
                    conn.commit()
            else:  # "restaurar"
                # Cerrar la conexión vieja ANTES de reescribir el archivo
                # — `restaurar_backup` lo sobreescribe en el lugar, y una
                # conexión todavía abierta encima puede fallar (sobre
                # todo en Windows, donde no se puede reescribir un
                # archivo que otro proceso tiene abierto).
                conn.close()
                carpeta = QFileDialog.getExistingDirectory(
                    None, "Elegir la carpeta de backups de Google Drive",
                )
                if carpeta:
                    try:
                        restaurar_backup(Path(carpeta), db_path)
                    except ValueError as error:
                        QMessageBox.warning(None, "Restaurar backup", str(error))
                conn = init_database(db_path)
                sembrar_valores_por_defecto(conn)

    # Seguridad (ver CLAUDE.md): login obligatorio antes de mostrar la
    # ventana principal — con la base recién creada, sin ningún usuario
    # todavía, el diálogo pide de alta el primer Administrador en vez de
    # un login que nadie podría pasar (ver DialogoLogin.hay_usuarios).
    dialogo_login = DialogoLogin(conn)
    if dialogo_login.exec() != DialogoLogin.DialogCode.Accepted:
        bloqueo.liberar()
        sys.exit(0)
    usuario = dialogo_login.usuario

    # Pantalla de carga (pedido explícito de la clienta): se muestra
    # apenas se confirma el login y se cierra recién cuando la ventana
    # principal ya está lista — cubre el tramo que de verdad puede
    # tardar un momento perceptible, que es `VentanaPrincipal.__init__`
    # armando sus ~18 pantallas de una sola vez (no la apertura de la
    # base, ya resuelta antes del login). `app.processEvents()` fuerza a
    # pintarla ANTES de arrancar ese armado pesado — sin esto quedaría
    # en cola sin dibujarse hasta que empiece `app.exec()`, mucho más
    # tarde, ya con la ventana principal encima.
    pantalla_carga = crear_pantalla_carga()
    pantalla_carga.show()
    app.processEvents()

    secciones = construir_secciones(usuario, conn)
    # "Configuración general" y "Usuarios y permisos" nacen directo en
    # Administrador (pedido explícito de la clienta) — no visibles para
    # cualquiera hasta que alguien las suba a mano, a diferencia del
    # resto de las pantallas nuevas del sistema. "Reinicio de prueba"
    # (antes en este mismo guardarraíl) dejó de ser una Seccion propia —
    # sus dos solapas se mudaron al final de "Vista rápida y
    # configuración" (Espacio Ramos Consultorios), que queda SIN esta
    # restricción a propósito (decisión confirmada con la clienta: esa
    # pantalla tiene que quedar abierta a cualquier usuario para uso
    # diario — "Depurar historial de prueba", la acción irreversible,
    # sigue protegida por la contraseña maestra aparte, no por el nivel
    # de acceso a la pantalla).
    asegurar_permisos_pantalla(
        conn, [s.nombre for s in secciones],
        nombres_nivel_alto=frozenset({"Configuración general", "Usuarios y permisos"}),
    )

    # Recién acá `conn` es la de verdad para el resto de la sesión (ya
    # pasado todo el reemplazo posible de arriba — detección de base
    # desactualizada, solo lectura, etc.) — ver el docstring de
    # `app.gui.widgets.sonidos` sobre por qué se establece justo en este
    # punto y no antes.
    establecer_conexion_sonidos(conn)
    ventana = VentanaPrincipal(conn, secciones, id_nivel_usuario=usuario["IdNivelAcceso"])
    # Pedido explícito de la clienta: arrancar siempre maximizada. Bug
    # real reportado después (intermitente, en su PC con Windows): a
    # veces no abría realmente maximizada del todo (se le tapaba la
    # barra de abajo con la leyenda de las funciones) — minimizar y
    # volver a maximizar a mano lo acomodaba, señal clásica de Windows
    # resolviendo el "ancho disponible de la pantalla" (`availableGeometry`)
    # antes de que la ventana recién creada esté del todo lista. Mostrar
    # primero en su tamaño normal y procesar esos eventos ANTES de pedir
    # maximizar le da a Windows una ventana ya asentada contra la que
    # calcular bien el maximizado, en vez de maximizar en el mismo golpe
    # que la crea. No reproducible en este sandbox Linux (el bug es
    # puntual de Windows) — mitigación de buena fe, a confirmar con la
    # clienta si sigue pasando.
    ventana.showNormal()
    app.processEvents()
    ventana.showMaximized()
    pantalla_carga.finish(ventana)

    # La mitigación de arriba (`showNormal()` + `processEvents()` +
    # `showMaximized()`) sigue sin alcanzar: la clienta reporta que
    # todavía tiene que maximizar dos veces a mano (restaurar y volver a
    # maximizar, con el botón al lado de la cruz) para que la ventana se
    # vea completa. Esas tres llamadas corren ANTES de `app.exec()` —
    # `processEvents()` despacha los eventos ya encolados, pero en
    # Windows el tamaño "disponible" definitivo de la pantalla (contra el
    # que `showMaximized()` calcula su geometría) puede no estar resuelto
    # todavía en ese momento puntual, antes de que el message loop nativo
    # esté de verdad corriendo. Se repite el mismo gesto manual (restaurar
    # y volver a maximizar) pero diferido con `QTimer.singleShot(0, ...)`
    # encadenado dos veces, para que ambos pasos corran DENTRO del loop
    # real (una vez que `app.exec()`, más abajo, arranca a despachar) en
    # vez de en estos `processEvents()` de antes de arrancarlo — cada
    # `singleShot(0, ...)` encola su callback para la vuelta siguiente del
    # loop, dándole a Windows una vuelta completa de más para terminar de
    # asentar la geometría entre un paso y el otro. No reproducible en
    # este sandbox Linux; mitigación de buena fe, a confirmar con la
    # clienta si sigue pasando.
    def _reafirmar_maximizado_en_el_loop() -> None:
        ventana.showNormal()
        QTimer.singleShot(0, ventana.showMaximized)

    QTimer.singleShot(0, _reafirmar_maximizado_en_el_loop)

    # Bloqueo por inactividad: se instala sobre la QApplication entera
    # (cualquier click/tecla en cualquier pantalla la reinicia), así que
    # una referencia local alcanza — vive mientras dure `app.exec()`.
    monitor_inactividad = MonitorInactividad(conn, ventana, usuario)
    app.installEventFilter(monitor_inactividad)

    codigo_salida = app.exec()
    bloqueo.liberar()
    sys.exit(codigo_salida)


if __name__ == "__main__":
    main()
