# scripts/crear_archivos_prueba.py
import os
from docx import Document
from fpdf import FPDF
import zipfile

# Carpeta temporal
TMP_DIR = "entregas_tmp"
os.makedirs(TMP_DIR, exist_ok=True)

alumnos = ["Juan_Perez", "Maria_Lopez", "Carlos_Ruiz"]

for alumno in alumnos:
    alumno_dir = os.path.join(TMP_DIR, alumno)
    os.makedirs(alumno_dir, exist_ok=True)

    # Crear un DOCX de ejemplo
    doc = Document()
    doc.add_heading("Reflexión", 0)
    doc.add_paragraph("Esta es una reflexión de prueba sobre IA.")
    docx_path = os.path.join(alumno_dir, "reflexion.docx")
    doc.save(docx_path)

    # Crear un PDF de ejemplo
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)
    pdf.multi_cell(0, 10, "Esta es una reflexión en PDF de prueba sobre IA.")
    pdf_path = os.path.join(alumno_dir, "reflexion.pdf")
    pdf.output(pdf_path)

# Crear ZIP
zip_path = "entregas_prueba.zip"
with zipfile.ZipFile(zip_path, "w") as zipf:
    for root, dirs, files in os.walk(TMP_DIR):
        for file in files:
            file_path = os.path.join(root, file)
            zipf.write(file_path, arcname=os.path.relpath(file_path, TMP_DIR))

print(f"ZIP de prueba creado: {zip_path}")
