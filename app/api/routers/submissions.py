# app/api/routers/submissions.py
from fastapi import APIRouter, UploadFile, HTTPException
from sqlalchemy.orm import Session
import os, zipfile, tempfile
from app.db.init_db import SessionLocal
from app.models.entrega import Entrega
from app.utils.extractors import extraer_texto_pdf, extraer_texto_docx
from app.clients.openai_client import generar_calificacion_feedback

router = APIRouter(prefix="/entregas")

MIN_PALABRAS_DEFAULT = 50  # valor por defecto de la rúbrica

def procesar_archivo(path: str):
    text = ""
    if path.lower().endswith(".pdf"):
        text = extraer_texto_pdf(path)
    elif path.lower().endswith(".docx"):
        text = extraer_texto_docx(path)
    word_count = len(text.split())
    summary = " ".join(text.split()[:30]) + "..." if word_count > 30 else text
    is_dudoso = word_count < MIN_PALABRAS_DEFAULT
    return text, word_count, summary, is_dudoso

@router.post("/subir_zip")
async def subir_zip(archivo: UploadFile):
    if not archivo.filename.endswith(".zip"):
        raise HTTPException(status_code=400, detail="El archivo debe ser un ZIP")

    # Carpeta temporal
    tmp_dir = tempfile.mkdtemp()
    zip_path = os.path.join(tmp_dir, archivo.filename)

    # Guardar ZIP
    with open(zip_path, "wb") as f:
        f.write(await archivo.read())

    # Extraer ZIP
    with zipfile.ZipFile(zip_path, "r") as zip_ref:
        zip_ref.extractall(tmp_dir)

    # Conectar DB
    db: Session = SessionLocal()

    # Recorrer archivos extraídos
    for root, dirs, files in os.walk(tmp_dir):
        for file in files:
            if file.lower().endswith((".pdf", ".docx")):
                file_path = os.path.join(root, file)
                text, word_count, summary, is_dudoso = procesar_archivo(file_path)

                # Llamar a la IA para calificación preliminar
                calificacion, feedback = generar_calificacion_feedback(
                    texto=text,
                    min_palabras=MIN_PALABRAS_DEFAULT,
                    criterios="Debe incluir conceptos de IA y ejemplos personales"
                )

                # Guardar en DB
                entrega = Entrega(
                    student_name=os.path.basename(root),
                    archivo=file,
                    text=text,
                    word_count=word_count,
                    summary=summary,
                    calificacion_preliminar=calificacion,
                    feedback=feedback,
                    is_dudoso=is_dudoso
                )
                db.add(entrega)

    db.commit()
    db.close()

    return {"detalle": "Archivos procesados y calificados por IA correctamente"}
