from datetime import date
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import ValidationError
from sqlalchemy.orm import Session
from app.core.n1_cedsp_catalog import TORRES, TorreOperativa
from app.database.sqlserver import get_sqlserver_db
from app.schemas.n1_cedsp_schema import (
    N1CedspExploradorOut, N1CedspFiltersOut, N1CedspFiltros, N1CedspKPIOut,
    N1CedspMatrizOut, N1CedspVolumenItem, N1CedspExploradorAgrupadoOut, N1CedspDetalleTicketOut,
)
from app.services import n1_cedsp_service as service
from app.services.consolidated_dashboard_cache import cached_consolidated_read

router = APIRouter(prefix='/n1-cedsp', tags=['N1 CEDSP'])


def _filtros_dashboard(
    desde: date | None = None,
    hasta: date | None = None,
    grupo_resolutor: list[TorreOperativa] | None = Query(default=None),
    proyectos: list[str] | None = Query(default=None),
    todos_proyectos: bool = False,
) -> N1CedspFiltros:
    try:
        return N1CedspFiltros(desde=desde, hasta=hasta,
                              grupo_resolutor=tuple(grupo_resolutor) if grupo_resolutor is not None else TORRES,
                              proyectos=tuple(proyectos or ()), todos_proyectos=todos_proyectos)
    except ValidationError as exc:
        raise HTTPException(422, detail='; '.join(e['msg'] for e in exc.errors())) from exc

def _ejecutar_cache(db, filtros, operacion, loader):

    def cargar():
        resultado = loader()

        if isinstance(resultado, list):
            return [
                item.model_dump(mode='json')
                if hasattr(item, 'model_dump')
                else item
                for item in resultado
            ]

        if hasattr(resultado, 'model_dump'):
            return resultado.model_dump(mode='json')

        return resultado

    return _ejecutar(
        cached_consolidated_read,
        db,
        'n1_cedsp',
        operacion,
        filtros,
        {},
        cargar,
    )

def _ejecutar(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except service.FiltrosInvalidos as exc:
        raise HTTPException(422, detail=str(exc)) from exc


@router.get('/filters', response_model=N1CedspFiltersOut)
def obtener_filtros(
    filtros: N1CedspFiltros = Depends(_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
):
    return _ejecutar_cache(
        db,
        filtros,
        'obtener_filtros',
        lambda: service.obtener_filtros(db, filtros),
    )


@router.get('/kpis', response_model=N1CedspKPIOut)
def obtener_kpis(
    filtros: N1CedspFiltros = Depends(_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
):
    return _ejecutar_cache(
        db,
        filtros,
        'obtener_kpis',
        lambda: service.obtener_kpis(db, filtros),
    )


@router.get(
    '/volumen-mensual',
    response_model=list[N1CedspVolumenItem]
)
def obtener_volumen_mensual(
    filtros: N1CedspFiltros = Depends(_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
):
    return _ejecutar_cache(
        db,
        filtros,
        'obtener_volumen_mensual',
        lambda: service.obtener_volumen_mensual(db, filtros),
    )


@router.get(
    '/tiempos-resolutores-matriz',
    response_model=N1CedspMatrizOut
)
def obtener_matriz_resolutores(
    filtros: N1CedspFiltros = Depends(_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
):
    return _ejecutar_cache(
        db,
        filtros,
        'obtener_matriz_resolutores',
        lambda: service.obtener_matriz(
            db,
            filtros,
            'resolutor',
        ),
    )


@router.get(
    '/tiempos-proyectos-matriz',
    response_model=N1CedspMatrizOut
)
def obtener_matriz_proyectos(
    filtros: N1CedspFiltros = Depends(_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
):
    return _ejecutar_cache(
        db,
        filtros,
        'obtener_matriz_proyectos',
        lambda: service.obtener_matriz(
            db,
            filtros,
            'proyecto',
        ),
    )


@router.get('/explorador-tickets', response_model=N1CedspExploradorOut)
def obtener_explorador(
    resolutor_id: int | None = Query(default=None, ge=1, le=11),
    buscar_ticket: str = Query(default='', max_length=20),
    periodo: str | None = Query(default=None, pattern=r'^[0-9]{4}-(0[1-9]|1[0-2])$'),
    pagina: int = Query(default=1, ge=1, le=100000),
    tamano: int = Query(default=25, ge=1, le=100),
    filtros: N1CedspFiltros = Depends(_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
):
    return _ejecutar(service.obtener_explorador, db, filtros, resolutor_id=resolutor_id,
                     buscar_ticket=buscar_ticket, periodo=periodo, pagina=pagina, tamano=tamano)



@router.get('/explorador-tickets-agrupados', response_model=N1CedspExploradorAgrupadoOut)
def obtener_explorador_agrupado(
    resolutor_id: int | None = Query(default=None, ge=1, le=11),
    buscar_ticket: str = Query(default='', max_length=20),
    periodo: str | None = Query(default=None, pattern=r'^[0-9]{4}-(0[1-9]|1[0-2])$'),
    tipo_ticket: str | None = Query(default=None, max_length=100),
    pagina: int = Query(default=1, ge=1, le=100000),
    tamano: int = Query(default=25, ge=1, le=100),
    filtros: N1CedspFiltros = Depends(_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
):
    return _ejecutar(service.obtener_explorador_agrupado, db, filtros, resolutor_id=resolutor_id,
                     buscar_ticket=buscar_ticket, periodo=periodo, pagina=pagina, tamano=tamano, tipo_ticket=tipo_ticket)


@router.get('/explorador-tickets/detalle', response_model=N1CedspDetalleTicketOut)
def obtener_detalle_ticket(
    ticket_id: str = Query(min_length=1, max_length=20),
    resolutor_id: int | None = Query(default=None, ge=1, le=11),
    periodo: str | None = Query(default=None, pattern=r'^[0-9]{4}-(0[1-9]|1[0-2])$'),
    tipo_ticket: str | None = Query(default=None, max_length=100),
    pagina: int = Query(default=1, ge=1, le=100000),
    tamano: int = Query(default=25, ge=1, le=100),
    filtros: N1CedspFiltros = Depends(_filtros_dashboard),
    db: Session = Depends(get_sqlserver_db),
):
    return _ejecutar(service.obtener_detalle_ticket, db, filtros, ticket_id=ticket_id,
                     resolutor_id=resolutor_id, periodo=periodo, pagina=pagina, tamano=tamano, tipo_ticket=tipo_ticket)
