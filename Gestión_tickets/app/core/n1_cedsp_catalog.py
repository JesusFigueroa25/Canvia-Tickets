"""Catálogo operativo cerrado de N1 CEDSP (independiente del grupo SQL)."""
from dataclasses import dataclass
from typing import Literal

TorreOperativa = Literal['APLICACIONES SAP', 'BASE DE DATOS Y EBS']
SAP: TorreOperativa = 'APLICACIONES SAP'
BD_EBS: TorreOperativa = 'BASE DE DATOS Y EBS'
TORRES = (SAP, BD_EBS)
TORRE_N1 = 'N1 Cross Enterprise Data & SAP Platforms'
COLLATION_NOMBRE = 'Latin1_General_100_CI_AI'


@dataclass(frozen=True, slots=True)
class Especialista:
    id: int
    nombre: str
    torre_operativa: TorreOperativa
    cargo: str


CATALOGO = (
    Especialista(1, 'Carlos Esteban Vega Moreno', SAP, 'Practicante PRE'),
    Especialista(2, 'John Cristopher Rojas Rivera', SAP, 'Practicante PRO'),
    Especialista(3, 'Leighton Hassler Campos Ricaldi', SAP, 'Practicante PRO'),
    Especialista(4, 'Cesar Antonio Quispe Reyes', SAP, 'Practicante PRO'),
    Especialista(5, 'David Mallqui Zavaleta', SAP, 'Practicante PRO'),
    Especialista(6, 'Alvaro Yañez Ponce', SAP, 'Practicante PRO'),
    Especialista(7, 'Pedro Tello Rosales', BD_EBS, 'Practicante PRO'),
    Especialista(8, 'Lisandro Reyes Cruz', BD_EBS, 'DBO'),
    Especialista(9, 'Henry Mendoza Requejo', BD_EBS, 'DBA'),
    Especialista(10, 'Estefany Santiago Rabines', BD_EBS, 'DBO'),
    Especialista(11, 'Nemberk Jesús Jara Figueroa', BD_EBS, 'Practicante PRO'),
)
POR_ID = {p.id: p for p in CATALOGO}


def especialistas(torres=TORRES):
    return tuple(p for p in CATALOGO if p.torre_operativa in torres)
