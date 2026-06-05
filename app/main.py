from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.db.init_db import init_db
from app.models.entrega import Base
from app.api.routers import entregas

app = FastAPI(title="Revisor de Entregas Moodle")
origins = [
    "http://localhost:5173",   # Vite local
    "http://127.0.0.1:5173",
    # agrega dominios que necesites, p.ej. tu app en producción
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,            # NO usar ["*"] si usas credenciales
    allow_credentials=True,           # True si envías cookies o Authorization con withCredentials
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],              # o lista explícita ["Authorization", "Content-Type", ...]
)

# Inicializar DB
init_db(Base)

# Routers
app.include_router(entregas.router)
