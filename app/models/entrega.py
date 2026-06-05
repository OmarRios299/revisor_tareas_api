# models/entrega
from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, ForeignKey, Float
from sqlalchemy.orm import relationship
from app.db.base import Base
from datetime import datetime

class Alumno(Base):
    __tablename__ = "Alumnos"
    id_alumno = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, nullable=False)
    correo = Column(String)
    grupo = Column(String)

class Actividad(Base):
    __tablename__ = "Actividades"
    id_actividad = Column(Integer, primary_key=True, index=True)
    nombre = Column(String, nullable=False)
    descripcion = Column(Text)
    fecha_entrega = Column(DateTime)
    min_palabras = Column(Integer, default=100)
    criterios = Column(Text)

class Entrega(Base):
    __tablename__ = "Entregas"
    id_entrega = Column(Integer, primary_key=True, index=True)
    id_alumno = Column(Integer, ForeignKey("Alumnos.id_alumno"), nullable=False)
    id_actividad = Column(Integer, ForeignKey("Actividades.id_actividad"), nullable=False)
    nombre_archivo = Column(String)
    texto = Column(Text)
    conteo_palabras = Column(Integer)
    resumen = Column(Text)
    calificacion = Column(Float)
    comentarios = Column(Text)
    es_dudosa = Column(Boolean, default=False)
    fecha_subida = Column(DateTime, default=datetime.utcnow)

    alumno = relationship("Alumno")
    actividad = relationship("Actividad")
