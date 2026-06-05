# app/models/schemas/entrega_schemas.py
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
from sqlalchemy.orm import Session

class AlumnoOut(BaseModel):
    id_alumno: int
    nombre: Optional[str]
    correo: Optional[str]
    grupo: Optional[str]

    class Config:
        orm_mode = True

class ActividadOut(BaseModel):
    id_actividad: int
    nombre: Optional[str]
    descripcion: Optional[str]

    class Config:
        orm_mode = True

class EntregaOut(BaseModel):
    id_entrega: int
    id_alumno: int
    id_actividad: int
    nombre_archivo: Optional[str]
    texto: Optional[str]
    conteo_palabras: Optional[int]
    resumen: Optional[str]
    calificacion: Optional[float]
    comentarios: Optional[str]
    es_dudosa: Optional[bool]
    fecha_subida: Optional[datetime]

    alumno: Optional[AlumnoOut]
    actividad: Optional[ActividadOut]

    class Config:
        orm_mode = True

class PaginatedEntregas(BaseModel):
    items: List[EntregaOut]
    page: int
    per_page: int
    total: int

class RevisarRequest(BaseModel):
    comentario: Optional[str] = Field(None, description="Comentario de la revisión")
    calificacion: Optional[float] = Field(None, description="Calificación numérica")
    es_dudosa: Optional[bool] = Field(None, description="Marcar como dudosa o no")
    revisor: Optional[str] = Field(None, description="Nombre o id del revisor (opcional)")

def revisar_entrega(db: Session, id_entrega: int, comentario: Optional[str], calificacion: Optional[float], es_dudosa: Optional[bool]):
    ent = get_entrega(db, id_entrega)
    if not ent:
        raise ValueError("Entrega no encontrada")
    ent = aplicar_revision(db, ent, comentario=comentario, calificacion=calificacion, es_dudosa=es_dudosa)
    return ent