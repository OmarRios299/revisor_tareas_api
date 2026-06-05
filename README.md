# Revisor de Tareas API

Backend desarrollado para soportar la plataforma de revisión de tareas académicas.

La API gestiona la recepción, procesamiento y almacenamiento de entregas realizadas por alumnos, permitiendo a los docentes revisar actividades desde una interfaz web centralizada.

## Contexto

Este proyecto forma parte de una solución creada para administrar y evaluar tareas de grupos con más de 500 alumnos activos.

El objetivo principal fue automatizar tareas repetitivas relacionadas con la organización y revisión de entregas académicas.

## Funcionalidades

* Recepción de archivos ZIP exportados desde Moodle.
* Procesamiento masivo de entregas.
* Registro automático de alumnos.
* Gestión de actividades académicas.
* Almacenamiento de entregas.
* Consulta paginada.
* Filtros de búsqueda.
* Registro de revisiones manuales.
* Detección de entregas potencialmente dudosas.

## Tecnologías

### Backend

* Python
* FastAPI
* SQLAlchemy
* SQLite
* Pydantic

### Procesamiento de documentos

* PyPDF2
* python-docx

### Inteligencia Artificial

* OpenAI API
* GPT-4o-mini

## Arquitectura

ZIP Moodle
↓
Procesamiento de archivos
↓
Extracción de información
↓
Persistencia en base de datos
↓
API REST
↓
Panel docente

## Características destacadas

### Procesamiento masivo

Permite importar lotes completos de entregas mediante archivos ZIP exportados desde plataformas educativas.

### Normalización automática

Identifica y normaliza nombres de alumnos a partir de la estructura generada por Moodle.

### Prevención de duplicados

Evita registrar múltiples entregas para una misma actividad y alumno.

### Preparado para IA

El proyecto incluye una capa de integración con modelos de lenguaje para:

* Resumir entregas.
* Analizar contenido.
* Generar evaluaciones preliminares.
* Detectar inconsistencias.

## Estado del proyecto

🚧 Desarrollo pausado.

La API se encuentra funcional para el flujo principal de revisión de entregas. Algunas capacidades avanzadas relacionadas con inteligencia artificial y administración continúan como trabajo futuro.

## Motivación

El proyecto fue creado para resolver una necesidad real de evaluación académica a gran escala, reduciendo significativamente el trabajo manual asociado a la revisión de tareas.

## Aprendizajes

* Diseño de APIs con FastAPI.
* Procesamiento masivo de archivos.
* Integración con modelos de IA.
* Arquitecturas orientadas a automatización.
* Gestión de información académica a gran escala.
