# app/services/processing.py
import time
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from pathlib import Path
from datetime import datetime
from typing import List, Any
import logging
import re
import unicodedata
from sqlalchemy import func

from app.models.entrega import Alumno, Actividad, Entrega

logger = logging.getLogger(__name__)
BATCH_SIZE = 5


def retry_commit(session: Session, retries: int = 5, base_delay: float = 0.1) -> None:
    """Intenta hacer commit con reintentos en caso de errores (ej. SQLite locked)."""
    attempt = 0
    while True:
        try:
            session.commit()
            return
        except OperationalError as exc:
            attempt += 1
            session.rollback()
            if attempt > retries:
                logger.exception("retry_commit: máximo reintentos alcanzado")
                raise
            sleep_time = base_delay * (2 ** (attempt - 1))
            logger.warning(
                "retry_commit: OperationalError en commit, reintentando %d/%d (%.2fs): %s",
                attempt, retries, sleep_time, exc
            )
            time.sleep(sleep_time)
        except Exception:
            session.rollback()
            logger.exception("retry_commit: error no recuperable en commit")
            raise


def limpiar_nombre_alumno(raw: str) -> str:
    """Normaliza nombres de alumno quitando sufijos, acentos y caracteres raros."""
    if not raw:
        return raw

    partes = re.split(r"[_\-\(\)\[\]\|]", raw, 1)
    name = partes[0]
    name = re.sub(r"assignsubmission.*$", "", name, flags=re.IGNORECASE).strip()
    name = re.sub(r"\d+$", "", name)
    name = re.sub(r"[_\-]+", " ", name)
    name = re.sub(r"\s+", " ", name).strip()

    name_norm = unicodedata.normalize("NFKD", name)
    name_norm = "".join(c for c in name_norm if not unicodedata.combining(c))
    name_norm = re.sub(r"[^0-9A-Za-z\sÁÉÍÓÚÑáéíóúñÜü]", "", name_norm)
    name_norm = re.sub(r"\s+", " ", name_norm).strip().upper()

    return name_norm


def procesar_zip_y_guardar(zip_dir: Path, id_actividad: int, db: Session) -> dict[str, Any]:
    """
    Procesa los archivos extraídos del zip y registra entregas vacías.
    Solo obtiene el nombre del alumno y marca la entrega como recibida.
    (Sin IA, sin conteo de palabras, sin resumen)
    """
    actividad = db.query(Actividad).filter_by(id_actividad=id_actividad).first()
    if not actividad:
        raise ValueError(f"Actividad {id_actividad} no encontrada")

    entregas_creadas: List[Entrega] = []
    errores: List[str] = []
    archivos_saltados: List[str] = []
    lote: List[Entrega] = []
    procesados_por_zip_nombres: set[str] = set()

    logger.info("Procesamiento básico (solo registro) en %s para actividad %s", zip_dir, id_actividad)

    for file_path in zip_dir.rglob("*"):
        if file_path.suffix.lower() not in {".pdf", ".PDF", ".docx", ".txt"}:
            continue

        nombre_alumno_raw = file_path.parent.name or ""
        nombre_alumno = limpiar_nombre_alumno(nombre_alumno_raw.strip()) or nombre_alumno_raw.strip()
        logger.debug("Archivo %s -> alumno normalizado: %s", file_path.name, nombre_alumno)

        if nombre_alumno in procesados_por_zip_nombres:
            archivos_saltados.append(file_path.name)
            continue

        try:
            alumno = db.query(Alumno).filter(func.lower(Alumno.nombre) == nombre_alumno.lower()).first()
        except Exception as exc:
            logger.exception("Error consultando Alumno %s: %s", nombre_alumno, exc)
            errores.append(f"Error consultando alumno {nombre_alumno}: {exc}")
            procesados_por_zip_nombres.add(nombre_alumno)
            continue

        alumno_id = getattr(alumno, "id_alumno", None)

        # Saltar si ya existe entrega previa
        if alumno is not None:
            try:
                existe_entrega = db.query(Entrega).filter_by(
                    id_alumno=alumno_id,
                    id_actividad=actividad.id_actividad
                ).first()
            except Exception as exc:
                logger.exception("Error consultando entrega existente %s", exc)
                errores.append(f"Error consultando entrega existente {file_path.name}: {exc}")
                procesados_por_zip_nombres.add(nombre_alumno)
                continue

            if existe_entrega:
                logger.info("Ignorando %s: %s ya tiene entrega previa", file_path.name, nombre_alumno)
                archivos_saltados.append(file_path.name)
                procesados_por_zip_nombres.add(nombre_alumno)
                continue

        # Crear alumno si no existe
        if alumno is None:
            alumno = Alumno(nombre=nombre_alumno)
            db.add(alumno)
            try:
                db.flush()
            except Exception as exc:
                db.rollback()
                logger.exception("Error creando alumno %s", nombre_alumno)
                errores.append(f"Error creando alumno {nombre_alumno}: {exc}")
                procesados_por_zip_nombres.add(nombre_alumno)
                continue

        alumno_id = getattr(alumno, "id_alumno", None)

        # Crear entrega sin IA (texto, resumen, calificación vacíos)
        try:
            entrega = Entrega(
                id_alumno=alumno_id,
                id_actividad=actividad.id_actividad,
                nombre_archivo=file_path.name,
                texto="",
                conteo_palabras=0,
                resumen="",
                calificacion=None,
                comentarios="",
                es_dudosa=False,
                fecha_subida=datetime.utcnow(),
            )
            db.add(entrega)
            lote.append(entrega)
            procesados_por_zip_nombres.add(nombre_alumno)
            logger.info("Entrega registrada: %s (alumno %s id=%s)", file_path.name, nombre_alumno, alumno_id)
        except Exception as exc:
            logger.exception("Error creando Entrega para %s", file_path.name)
            errores.append(f"Error creando entrega {file_path.name}: {exc}")
            procesados_por_zip_nombres.add(nombre_alumno)
            continue

        if len(lote) >= BATCH_SIZE:
            try:
                retry_commit(db)
                for ent in lote:
                    db.refresh(ent)
                    entregas_creadas.append(ent)
            except Exception as exc:
                logger.exception("Error guardando lote")
                errores.extend([f"Error guardando {ent.nombre_archivo}: {exc}" for ent in lote])
            finally:
                lote = []

    if lote:
        try:
            retry_commit(db)
            for ent in lote:
                db.refresh(ent)
                entregas_creadas.append(ent)
        except Exception as exc:
            logger.exception("Error guardando último lote")
            errores.extend([f"Error guardando {ent.nombre_archivo}: {exc}" for ent in lote])

    return {
        "ok": True,
        "count": len(entregas_creadas),
        "files_processed": [e.nombre_archivo for e in entregas_creadas],
        "files_skipped": archivos_saltados,
        "errors": errores,
    }
