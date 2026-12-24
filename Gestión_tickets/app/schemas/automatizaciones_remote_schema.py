from pydantic import BaseModel


class EstadoNavegador(BaseModel):
    habilitado: bool
    disponible: bool
    estado: str
    visor_conectado: bool
    puede_abrir: bool
