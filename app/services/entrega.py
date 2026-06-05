# app/services/entrega_service.py
from sqlalchemy.orm import Session
from app.repositories.entrega_repo import get_entrega, aplicar_revision
from typing import Optional

def revisar_entrega(db: Session, id_entrega: int, comentario: Optional[str], calificacion: Optional[float], es_dudosa: Optional[bool]):
    ent = get_entrega(db, id_entrega)
    if not ent:
        raise ValueError("Entrega no encontrada")
    ent = aplicar_revision(db, ent, comentario=comentario, calificacion=calificacion, es_dudosa=es_dudosa)
    return ent
