# app/services/processing.py
import time
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any
import json
import logging

from app.models.entrega import Alumno, Actividad, Entrega
from app.utils.extractors import extraer_texto, contar_palabras
from app.clients.openai_client import generar_resumen, calificar_entrega

import re
import unicodedata
from sqlalchemy import func


logger = logging.getLogger(__name__)

BATCH_SIZE = 5  # archivos por commit

def retry_commit(session: Session, retries: int = 5, base_delay: float = 0.1) -> None:
    """
    Intenta hacer session.commit() con reintentos exponenciales en caso de OperationalError
    (p. ej. database is locked de SQLite).
    Lanza la última excepción si no logra commitear.
    """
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
            logger.warning("retry_commit: OperationalError en commit, reintentando %d/%d (sleep %.2fs): %s",
                           attempt, retries, sleep_time, exc)
            time.sleep(sleep_time)
        except Exception:
            session.rollback()
            logger.exception("retry_commit: error no recuperable en commit")
            raise

# ---------- Normalización robusta de nombre de alumno ----------
def limpiar_nombre_alumno(raw: str) -> str:
    """
    Normaliza el nombre de alumno extraído del nombre de carpeta.
    - Quita sufijos comunes de Moodle y caracteres no alfabéticos sobrantes.
    - Normaliza acentos y caracteres Unicode.
    - Collapsa espacios y convierte a mayúsculas para comparaciones consistentes.
    Ejemplos:
      "PEDRO BELTRAN MORA_23270432_assignsubmission_file" -> "PEDRO BELTRAN MORA"
      "Juana-Pérez(12345)" -> "JUANA PEREZ"
    """
    if not raw:
        return raw

    # 1) cortar en el primer separador común que suele acompañar ids/sufijos
    partes = re.split(r"[_\-\(\)\[\]\|]", raw, 1)
    name = partes[0]

    # 2) eliminar "assignsubmission..." u otros residuos típicos
    name = re.sub(r"assignsubmission.*$", "", name, flags=re.IGNORECASE).strip()

    # 3) eliminar dígitos pegados al final (ej: MORA23270432)
    name = re.sub(r"\d+$", "", name)

    # 4) reemplazar múltiples guiones/underscores por espacio y colapsar espacios
    name = re.sub(r"[_\-]+", " ", name)
    name = re.sub(r"\s+", " ", name).strip()

    # 5) Normalizar Unicode (NFKD) y eliminar diacríticos (tildes)
    name_norm = unicodedata.normalize("NFKD", name)
    name_norm = "".join(c for c in name_norm if not unicodedata.combining(c))

    # 6) Eliminar caracteres no imprimibles / no alfabéticos (permitir letras, números y espacios)
    name_norm = re.sub(r"[^0-9A-Za-z\sÁÉÍÓÚÑáéíóúñÜü]", "", name_norm)

    # 7) Collapsar espacios y convertir a mayúsculas para comparación consistente
    name_norm = re.sub(r"\s+", " ", name_norm).strip().upper()

    return name_norm


# ---------- Procesamiento del ZIP optimizado (no procesar entregas ya existentes) ----------
def procesar_zip_y_guardar(zip_dir: Path, id_actividad: int, db: Session) -> dict[str, Any]:
    """
    Procesa archivos en zip_dir y guarda Entrega por cada archivo soportado.
    REGLA CLAVE: si el alumno ya tiene una entrega para la actividad, el archivo se IGNORA
    COMPLETAMENTE (sin extracción ni llamadas a IA).
    """
    actividad = db.query(Actividad).filter_by(id_actividad=id_actividad).first()
    if not actividad:
        raise ValueError(f"Actividad {id_actividad} no encontrada")

    entregas_creadas: List[Entrega] = []
    errores: List[str] = []
    archivos_saltados: List[str] = []
    lote: List[Entrega] = []

    # Evitar duplicados dentro del mismo zip por nombre normalizado
    procesados_por_zip_nombres: set[str] = set()

    logger.info("Iniciando procesamiento (skip si ya existe entrega) en %s para actividad %s", zip_dir, id_actividad)

    for file_path in zip_dir.rglob("*"):
        # solo extensiones soportadas
        if file_path.suffix.lower() not in {".pdf", ".docx", ".txt"}:
            continue

        # Extraer nombre de carpeta contenedora y normalizar
        nombre_alumno_raw = file_path.parent.name or ""
        nombre_alumno = limpiar_nombre_alumno(nombre_alumno_raw.strip()) or nombre_alumno_raw.strip()
        logger.debug("Archivo %s -> alumno normalizado: %s", file_path.name, nombre_alumno)

        # 1) Evitar múltiples archivos del mismo alumno dentro del zip
        if nombre_alumno in procesados_por_zip_nombres:
            logger.info("Saltando %s: ya procesado dentro del zip para alumno %s", file_path.name, nombre_alumno)
            archivos_saltados.append(file_path.name)
            continue

        # 2) Buscar alumno en BD (case-insensitive usando comparación con lower)
        try:
            # normalizamos la búsqueda comparando lower(nombre) == lower(normalizado)
            alumno = db.query(Alumno).filter(func.lower(Alumno.nombre) == nombre_alumno.lower()).first()
        except Exception as exc:
            logger.exception("Error consultando Alumno %s: %s", nombre_alumno, exc)
            errores.append(f"Error consultando alumno {nombre_alumno}: {exc}")
            # marcar como procesado para no intentar repetidamente en este zip
            procesados_por_zip_nombres.add(nombre_alumno)
            continue

        alumno_id = getattr(alumno, "id_alumno", None)

        # 3) Si existe alumno -> comprobar entrega persistida -> si existe SALTAR sin procesamiento
        if alumno is not None:
            try:
                existe_entrega = db.query(Entrega).filter_by(id_alumno=alumno_id, id_actividad=actividad.id_actividad).first()
            except Exception as exc:
                logger.exception("Error consultando entrega existente para alumno %s: %s", nombre_alumno, exc)
                errores.append(f"Error consultando entrega existente {file_path.name}: {exc}")
                procesados_por_zip_nombres.add(nombre_alumno)
                continue

            if existe_entrega:
                logger.info(
                    "Ignorando %s: alumno %s ya tiene entrega para actividad %s (id entrega %s)",
                    file_path.name, nombre_alumno, actividad.id_actividad, getattr(existe_entrega, "id_entrega", "?")
                )
                archivos_saltados.append(file_path.name)
                procesados_por_zip_nombres.add(nombre_alumno)
                continue

        # 4) Si llegamos acá: no existe entrega persistida -> procesar (extraer + IA)
        try:
            texto = extraer_texto(file_path)
        except Exception as exc:
            logger.exception("Error extrayendo texto de %s", file_path)
            errores.append(f"Extracción falló {file_path.name}: {exc}")
            procesados_por_zip_nombres.add(nombre_alumno)
            continue

        try:
            conteo = contar_palabras(texto)
            resumen = generar_resumen(texto)
            resultado_ia = calificar_entrega(texto, actividad.min_palabras, actividad.criterios or "")
        except Exception as exc:
            logger.exception("Error en funciones de IA para %s", file_path)
            conteo = 0
            resumen = ""
            resultado_ia = {
                "calificacion": None,
                "comentarios": "",
                "es_dudosa": True,
                "error": True,
                "error_message": str(exc)
            }

        # Mapear salida del cliente
        calificacion = resultado_ia.get("calificacion")
        comentarios = resultado_ia.get("comentarios")
        es_dudosa = resultado_ia.get("es_dudosa", False)
        ia_error = resultado_ia.get("error", False)
        error_message = resultado_ia.get("error_message")

        # Normalizar comentarios a string JSON
        if isinstance(comentarios, (dict, list)):
            try:
                comentarios = json.dumps(comentarios, ensure_ascii=False)
            except Exception:
                comentarios = str(comentarios)
        elif comentarios is None:
            comentarios = ""

        if ia_error:
            es_dudosa = True
            error_text = f"(Nota: calificación asistida no disponible: {error_message})"
            comentarios = f"{comentarios}\n\n{error_text}" if comentarios else error_text

        # Normalizar calificación
        norm_calificacion = None
        if calificacion is not None:
            try:
                norm_calificacion = float(calificacion)
            except Exception:
                norm_calificacion = None
                es_dudosa = True
                comentarios = (comentarios or "") + "\n\n(Se recibió calificación inválida del evaluador automático.)"

        # 5) Si no existe alumno -> crearlo ahora (ya sabemos que no tenía entrega)
        if alumno is None:
            alumno = Alumno(nombre=nombre_alumno)
            db.add(alumno)
            try:
                db.flush()  # para obtener alumno.id_alumno antes del commit
                logger.debug("Alumno creado temporalmente con id %s", getattr(alumno, "id_alumno", None))
            except Exception as exc:
                db.rollback()
                logger.exception("Error creando alumno %s", nombre_alumno)
                errores.append(f"Error creando alumno {nombre_alumno}: {exc}")
                procesados_por_zip_nombres.add(nombre_alumno)
                continue

        alumno_id = getattr(alumno, "id_alumno", None)

        # 6) Crear Entrega y añadir al lote
        try:
            entrega = Entrega(
                id_alumno=alumno_id,
                id_actividad=actividad.id_actividad,
                nombre_archivo=file_path.name,
                texto=texto,
                conteo_palabras=conteo,
                resumen=resumen,
                calificacion=norm_calificacion,
                comentarios=comentarios,
                es_dudosa=bool(es_dudosa),
                fecha_subida=datetime.utcnow()
            )
            db.add(entrega)
            lote.append(entrega)
            procesados_por_zip_nombres.add(nombre_alumno)
            logger.info("Añadida entrega a lote: %s (alumno %s id=%s)", file_path.name, nombre_alumno, alumno_id)
        except Exception as exc:
            logger.exception("Error creando Entrega en memoria para %s: %s", file_path.name, exc)
            errores.append(f"Error creando entrega {file_path.name}: {exc}")
            procesados_por_zip_nombres.add(nombre_alumno)
            continue

        # 7) Commit por lote
        if len(lote) >= BATCH_SIZE:
            try:
                retry_commit(db)
                for ent in lote:
                    try:
                        db.refresh(ent)
                        entregas_creadas.append(ent)
                    except Exception as exc:
                        logger.warning(
                            "No se pudo refresh de entrega %s: %s", getattr(ent, "nombre_archivo", "?"), exc
                        )
            except Exception as exc:
                logger.exception("Error guardando lote de entregas")
                errores.extend([f"Error guardando {getattr(ent, 'nombre_archivo', '<unknown>')}: {exc}" for ent in lote])
            finally:
                lote = []

    # Commit final de los restantes
    if lote:
        try:
            retry_commit(db)
            for ent in lote:
                try:
                    db.refresh(ent)
                    entregas_creadas.append(ent)
                except Exception as exc:
                    logger.warning("No se pudo refresh de entrega %s: %s", getattr(ent, "nombre_archivo", "?"), exc)
        except Exception as exc:
            logger.exception("Error guardando último lote de entregas")
            errores.extend([f"Error guardando {getattr(ent, 'nombre_archivo', '<unknown>')}: {exc}" for ent in lote])

    return {
        "ok": True,
        "count": len(entregas_creadas),
        "files_processed": [e.nombre_archivo for e in entregas_creadas],
        "files_skipped": archivos_saltados,
        "errors": errores
    }
