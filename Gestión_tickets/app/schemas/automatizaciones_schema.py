from typing import Literal
from pydantic import BaseModel

class Config(BaseModel):
    enabled: bool
    hour: str
    mode: Literal['validar', 'importar'] = 'validar'

class Run(BaseModel):
    desde: str
    hasta: str
    mode: Literal['validar', 'importar'] = 'validar'



class AccionSesion(BaseModel):
    accion: Literal['verificar', 'login', 'logout']
