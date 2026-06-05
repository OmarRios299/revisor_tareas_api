import sys
import os

# Agregar raíz del proyecto al PYTHONPATH
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db.base import Base
from app.db.init_db import SessionLocal, init_db
from app.models.entrega import Alumno, Actividad

# Inicializar DB y tablas
init_db(Base)

db = SessionLocal()

# Crear alumnos de prueba
alumnos = [
    Alumno(nombre="Juan Perez", correo="juan@example.com", grupo="A"),
    Alumno(nombre="Maria Lopez", correo="maria@example.com", grupo="A"),
    Alumno(nombre="Carlos Ruiz", correo="carlos@example.com", grupo="B")
]

for alumno in alumnos:
    db.add(alumno)

# Crear una actividad de prueba
actividad = Actividad(
    nombre="Reflexión 1",
    descripcion="Escribe tu reflexión sobre IA",
    min_palabras=50,
    criterios="Debe incluir conceptos de IA y ejemplos personales"
)
db.add(actividad)

db.commit()
db.close()
print("Datos de prueba agregados correctamente.")
