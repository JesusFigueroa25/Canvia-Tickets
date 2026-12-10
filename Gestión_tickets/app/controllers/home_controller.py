from datetime import date
from fastapi import (APIRouter,Depends,)
from sqlalchemy.orm import Session
from app.database.sqlserver import get_sqlserver_db
from app.schemas.home_schema import (HomeResumenOut,)
from app.services import (home_service,)
from app.services.consolidated_dashboard_cache import cached_consolidated_read

router = APIRouter(prefix="/home", tags=["Home"])


@router.get("/resumen", response_model=HomeResumenOut)
def obtener_resumen(db: Session = Depends(get_sqlserver_db)):
    return cached_consolidated_read(
        db, 'home', 'resumen', None, {'fecha_servidor': date.today()},
        lambda: home_service.obtener_resumen(db),
    )
