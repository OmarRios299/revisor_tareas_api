# app/repositories/entrega_repository.py
from sqlalchemy.orm import Session
from typing import Tuple, List, Optional
from sqlalchemy import func
from app.models.entrega import Entrega, Alumno, Actividad
from datetime import datetime

def get_entregas(
    db: Session,
    actividad_id: int,
    page: int = 1,
    per_page: int = 25,
    q: Optional[str] = None,
    es_dudosa: Optional[bool] = None,
) -> Tuple[List[Entrega], int]:
    """
    Retorna (items, total) de entregas filtradas por actividad.
    q hace match con alumno.nombre o alumno.correo o nombre_archivo
    """
    query = db.query(Entrega).filter(Entrega.id_actividad == actividad_id)

    if es_dudosa is not None:
        query = query.filter(Entrega.es_dudosa == es_dudosa)

    if q:
        q_like = f"%{q.lower()}%"
        # join con alumno para buscar por nombre/correo
        query = query.join(Alumno, Entrega.id_alumno == Alumno.id_alumno).filter(
            func.lower(Alumno.nombre).like(q_like) |
            func.lower(Alumno.correo).like(q_like) |
            func.lower(func.coalesce(Entrega.nombre_archivo, "")).like(q_like)
        )

    total = query.count()
    items = query.order_by(Entrega.fecha_subida.desc()).offset((page - 1) * per_page).limit(per_page).all()
    return items, total

def get_entrega(db: Session, id_entrega: int) -> Optional[Entrega]:
    return db.query(Entrega).filter(Entrega.id_entrega == id_entrega).first()

def aplicar_revision(
    db: Session,
    entrega: Entrega,
    comentario: Optional[str] = None,
    calificacion: Optional[float] = None,
    es_dudosa: Optional[bool] = None
) -> Entrega:
    """
    Actualiza campos de revisión en la entrega y persiste.
    """
    if comentario is not None:
        # concatena comentarios previos con nuevo comentario si ya hay texto
        prev = entrega.comentarios or ""
        if prev:
            entrega.comentarios = prev + "\n\n" + comentario
        else:
            entrega.comentarios = comentario

    if calificacion is not None:
        entrega.calificacion = float(calificacion)

    if es_dudosa is not None:
        entrega.es_dudosa = bool(es_dudosa)

    entrega.fecha_subida = entrega.fecha_subida  # no cambiamos fecha_subida
    db.add(entrega)
    db.commit()
    db.refresh(entrega)
    return entrega
