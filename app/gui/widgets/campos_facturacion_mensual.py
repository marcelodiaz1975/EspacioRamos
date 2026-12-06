"""Los tres campos de "incluir en el listado de facturación" que comparten
Profesional (`app.gui.pantallas.profesionales`) y PersonaFamilia
(`app.gui.pantallas.catalogos._pantalla_persona_familia`, base de las
cuatro pantallas de catálogo — "Personas de la familia"/"Pacientes de
Celeste"/"Empresas y comercios"/"Obras sociales y prepagas") — pedido
explícito de la clienta ("Facturación mensual"):

> "Agregaría un check en la ficha de los profesionales que diga 'Incluír
> dentro del listado de facturación', por defecto destildado, para que
> los que estén tildados me los incluya en el listado de facturación
> automáticamente. Si el check está habilitado, habilitaría un segundo
> cuadro que diga 'Período a listar', puede ser período actual o
> período anterior. Con el mismo criterio habilitaría un tercer cuadro
> dentro de la ficha que diga 'Concepto a facturar', ahí cargaría un
> texto libre que es lo que le tengo que detallar al profesional en la
> factura, puede tener como variables el período, por ejemplo el texto
> diría 'Servicios profesionales período {mm-yyyy}'. [...] Lo mismo
> habría que hacer con esa BD paralela que habría que crear con los
> pacientes de Celeste, Obras Sociales, etc."

Factorizado en un solo lugar (en vez de duplicar los tres `Campo` y el
cableado de habilitado/deshabilitado en `profesionales.py` Y
`catalogos.py`) porque los dos orígenes alimentan el mismo motor de
generación por período (`app.negocio.facturacion_mensual.
generar_instancias_facturacion`) y tienen que evolucionar juntos — un
cambio en las opciones de "Período a listar" o en la variable
disponible de "Concepto a facturar" vale para los dos a la vez."""
from __future__ import annotations

import sqlite3

from app.gui.crud_generico import Campo

_VARIABLE_PERIODO_CONCEPTO = {"mm-yyyy": "Período a facturar (mes-año), ej. 11-2026"}


def _opciones_periodo_a_listar(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    return [("Actual", "Actual"), ("Anterior", "Anterior")]


def campos_incluir_listado_facturacion() -> list[Campo]:
    """Los tres `Campo` a sumar, en este orden, a la lista de campos del
    diálogo Nuevo/Editar de Profesional o PersonaFamilia."""
    return [
        Campo("IncluirListadoFacturacion", "Incluír dentro del listado de facturación", tipo="booleano"),
        Campo("PeriodoAListar", "Período a listar", tipo="combo", opciones=_opciones_periodo_a_listar),
        Campo(
            "ConceptoAFacturar", "Concepto a facturar", tipo="texto_largo",
            variables=_VARIABLE_PERIODO_CONCEPTO,
        ),
    ]


def habilitar_segun_incluir_listado(dialogo) -> None:
    """`al_abrir_dialogo` (o llamado a mano desde el propio `al_abrir_
    dialogo` de la pantalla, si ya tiene uno) de `PantallaCRUD`: "Período
    a listar"/"Concepto a facturar" quedan deshabilitados mientras el
    check esté destildado — mismo criterio que `_actualizar_cabeza_
    equipo` en `profesionales.py` (deshabilitar en vez de ocultar, para
    no reacomodar el formulario)."""
    checkbox = dialogo._entradas["IncluirListadoFacturacion"]
    combo_periodo = dialogo._entradas["PeriodoAListar"]
    campo_concepto = dialogo._entradas["ConceptoAFacturar"]

    def _actualizar(tildado: bool) -> None:
        combo_periodo.setEnabled(tildado)
        campo_concepto.setEnabled(tildado)

    checkbox.toggled.connect(_actualizar)
    _actualizar(checkbox.isChecked())
