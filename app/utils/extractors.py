# app/utils/extractors.py
from docx import Document
import PyPDF2
from pathlib import Path

def extraer_texto_docx(ruta_archivo):
    doc = Document(ruta_archivo)
    texto = "\n".join([p.text for p in doc.paragraphs])
    return texto

def extraer_texto_pdf(ruta_archivo):
    texto = ""
    with open(ruta_archivo, "rb") as f:
        lector = PyPDF2.PdfReader(f)
        for pagina in lector.pages:
            page_text = pagina.extract_text()
            if page_text:
                texto += page_text + "\n"
    return texto

def extraer_texto(ruta_archivo):
    ruta = Path(ruta_archivo)
    suffix = ruta.suffix.lower()
    if suffix == ".pdf":
        return extraer_texto_pdf(ruta)
    if suffix == ".docx":
        return extraer_texto_docx(ruta)
    if suffix == ".txt":
        with open(ruta, "r", encoding="utf-8") as f:
            return f.read()
    # Si no soportado, devolver vacío (consistente con tu flujo)
    return ""

def contar_palabras(texto):
    return len(texto.split())
