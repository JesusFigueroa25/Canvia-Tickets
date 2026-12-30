"""Correspondencia determinista. El catálogo verifica, nunca genera opciones."""
from collections import defaultdict
from pathlib import Path
import json
import logging
import unicodedata

logger = logging.getLogger(__name__)
SIN_NOMBRE = "Sin especificar"
CATALOGO = Path(__file__).resolve().parents[1] / "data" / "catalogo_resolutores.json"

# Marcas tipográficas constatadas. No suprimir guiones, apóstrofos, tokens
# ni la tilde de Ñ; no aproximaciones ni corrección ortográfica automática.
_TILDES = str.maketrans("ÁÉÍÓÚÜÀÈÌÒÙÂÊÎÔÛ", "AEIOUUAEIOUAEIOU")


def texto_clave(valor):
    if not isinstance(valor, str):
        return ""
    texto = unicodedata.normalize("NFC", valor).upper()
    texto = texto.translate(_TILDES).replace("\u200c", "").replace(",", " ")
    return " ".join(texto.split())


def clave(valor):
    t = texto_clave(valor)
    if not t or t == "SIN ESPECIFICAR":
        return ()
    return tuple(sorted(t.split()))


def nombre_visible(valor):
    # Mantener etiqueta exacta de RT para la selección. Solo vacíos al bucket.
    if not clave(valor):
        return SIN_NOMBRE
    return valor


def cargar_catalogo(ruta=CATALOGO):
    try:
        contenido = json.loads(ruta.read_text(encoding="utf-8-sig"))
        return contenido["usuarios"]
    except (OSError, ValueError, TypeError, KeyError):
        logger.warning("RESOLUTORES_HORAS: catálogo no disponible; solo equivalencias completas")
        return []


class Identidades:
    """Resuelve nombres observados. No filtra por estado ni pertenencia."""
    def __init__(self, filas, asignados, catalogo):
        self.asignados = sorted(set(asignados or []))
        self.autores = defaultdict(set)
        self.partes = defaultdict(set)
        for fila in filas:
            autor = nombre_visible(fila["nombre_resolutor"])
            self.autores[autor].add(clave(autor))
            if clave(autor) and clave(fila.get("nombres")) and clave(fila.get("apellidos")):
                firma = clave(f'{fila["nombres"]} {fila["apellidos"]}')
                self.autores[autor].add(firma)
                self.partes[autor].add(firma)

        self.catalogo = defaultdict(set)
        for persona in catalogo:
            if not isinstance(persona, dict):
                continue
            ident = persona.get("usuario_id")
            if ident is None:
                continue
            alias = persona.get("aliases_report_times") or []
            if not isinstance(alias, list):
                alias = []
            for nombre in [persona.get("nombre_catalogo"), *alias]:
                if clave(nombre):
                    self.catalogo[clave(nombre)].add(ident)
        self._ids_rt = {autor: self._ids(firmas) for autor, firmas in self.autores.items()}
        self._firmas_asignados = {nombre: clave(nombre) for nombre in self.asignados}
        self._ids_asignados = {nombre: self._ids({firma}) for nombre, firma in self._firmas_asignados.items()}
        # Índices nominales pequeños: no hay producto cartesiano para generar
        # las opciones en cada petición y no se escanean acciones en Python.
        self._rt_por_firma, self._rt_por_id = defaultdict(set), defaultdict(set)
        self._asignado_por_firma, self._asignado_por_id = defaultdict(set), defaultdict(set)
        for autor, firmas in self.autores.items():
            for firma in firmas:
                if firma:
                    self._rt_por_firma[firma].add(autor)
            for ident in self._ids_rt[autor]:
                self._rt_por_id[ident].add(autor)
        for nombre, firma in self._firmas_asignados.items():
            if firma:
                self._asignado_por_firma[firma].add(nombre)
            for ident in self._ids_asignados[nombre]:
                self._asignado_por_id[ident].add(nombre)

    def _ids(self, claves):
        return set().union(*(self.catalogo.get(k, set()) for k in claves))

    def _conflicto_rt(self, autor):
        partes = self.partes[autor]
        return len(self._ids_rt[autor]) > 1 or len(partes) > 1 or (
            bool(partes) and clave(autor) not in partes
        )

    def _relacion(self, nombre, autor):
        firma = self._firmas_asignados.get(nombre)
        if firma is None:
            firma = clave(nombre)
        if not firma:
            return False, False
        ids_nombre = self._ids_asignados.get(nombre)
        if ids_nombre is None:
            ids_nombre = self._ids({firma})
        ids_autor = self._ids_rt[autor]
        coincide = firma in self.autores[autor] or bool(ids_nombre & ids_autor)
        conflicto = (
            self._conflicto_rt(autor) or len(ids_nombre) > 1
            or bool(ids_nombre and ids_autor and not ids_nombre & ids_autor)
        )
        return coincide, conflicto

    def seleccionar_autor(self, seleccionado):
        """Elige una única etiqueta RT o falla cerrado. Exacto RT es selección
        directa, no una fusión de variantes. No buscar fuera del universo."""
        if seleccionado is None or not seleccionado.strip():
            return None, "todos", []
        # La opción desconocida permite consultar acciones sin autor, tal como
        # Tickets permite Sin especificar; nunca se mapea a una persona.
        if seleccionado == SIN_NOMBRE:
            if SIN_NOMBRE in self.autores:
                return SIN_NOMBRE, "exacta", [SIN_NOMBRE]
            return None, "sin_correspondencia", []
        # No ignorar candidatos o conflictos al traducir una etiqueta asignada.
        # Si la selección es exactamente un autor observado, se conserva su
        # identidad ORIGINAL sin añadir horas de otras etiquetas.
        if seleccionado in self.autores:
            return seleccionado, "exacta", [seleccionado]
        firma = clave(seleccionado)
        posibles = set(self._rt_por_firma.get(firma, set()))
        for ident in self._ids({firma}):
            posibles.update(self._rt_por_id.get(ident, set()))
        pares = [(a, conflicto) for a in posibles if a != SIN_NOMBRE
                 for coincide, conflicto in [self._relacion(seleccionado, a)] if coincide]
        candidatos = sorted(a for a, _ in pares)
        if len(pares) == 1 and not pares[0][1]:
            return pares[0][0], "unica", candidatos
        return None, ("ambigua" if pares else "sin_correspondencia"), candidatos

    def opciones(self):
        resultado = []
        for autor in sorted(self.autores):
            if autor == SIN_NOMBRE:
                candidatos = [a for a in self.asignados if not clave(a)]
                conflicto = False
            else:
                posibles = set()
                for firma in self.autores[autor]:
                    posibles.update(self._asignado_por_firma.get(firma, set()))
                for ident in self._ids_rt[autor]:
                    posibles.update(self._asignado_por_id.get(ident, set()))
                pares = [(a, conflicto) for a in posibles
                         for coincide, conflicto in [self._relacion(a, autor)] if coincide]
                candidatos = sorted(a for a, _ in pares)
                conflicto = any(c for _, c in pares) or self._conflicto_rt(autor)
            unico = len(candidatos) == 1 and not conflicto
            estado = "unica" if unico else ("ambigua" if conflicto or candidatos else "sin_correspondencia")
            resultado.append({
                "nombre_resolutor": autor,
                "nombre_resolutor_asignado": candidatos[0] if unico else None,
                "estado_asignado": estado,
                "candidatos_asignados": candidatos,
            })
        return resultado
