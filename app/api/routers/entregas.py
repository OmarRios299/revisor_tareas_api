# api/routers/entregas
from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends, Query, Path
import tempfile, zipfile, shutil
import pathlib
from app.services.processing import procesar_zip_y_guardar
from typing import Optional
from app.db.init_db import get_db
from sqlalchemy.orm import Session
from app.schemas.entrega import PaginatedEntregas, EntregaOut, RevisarRequest
from app.repositories.entrega_repo import get_entregas, get_entrega
from app.services.entrega import revisar_entrega
from fastapi.responses import JSONResponse

router = APIRouter(prefix="/entregas", tags=["entregas"])

@router.post("/subir_zip")
async def subir_zip(
    id_actividad: int = Form(...),
    zip_file: UploadFile = File(...),
    db = Depends(get_db)
):
    if not zip_file.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Se requiere un archivo ZIP.")

    tmpdir = pathlib.Path(tempfile.mkdtemp())
    try:
        zip_path = tmpdir / zip_file.filename
        with open(zip_path, "wb") as f:
            shutil.copyfileobj(zip_file.file, f)

        # Extraer ZIP
        with zipfile.ZipFile(zip_path, "r") as z:
            z.extractall(tmpdir)

        # Delegar todo el procesamiento al servicio
        resultado = procesar_zip_y_guardar(tmpdir, id_actividad, db)
        return {"mensaje": "ZIP procesado correctamente", "detalle": resultado}
    finally:
        shutil.rmtree(tmpdir)




@router.get("", response_model=PaginatedEntregas)
def listar_entregas(
    actividadId: int = Query(..., alias="actividadId"),
    page: int = Query(1, ge=1),
    per_page: int = Query(25, ge=1, le=500),
    q: Optional[str] = Query(None, description="Buscar por alumno, correo o nombre de archivo"),
    es_dudosa: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
):
    items, total = get_entregas(db=db, actividad_id=actividadId, page=page, per_page=per_page, q=q, es_dudosa=es_dudosa)
    return {"items": items, "page": page, "per_page": per_page, "total": total}

@router.get("/{id_entrega}", response_model=EntregaOut)
def detalle_entrega(id_entrega: int = Path(..., ge=1), db: Session = Depends(get_db)):
    ent = get_entrega(db, id_entrega)
    if not ent:
        raise HTTPException(status_code=404, detail="Entrega no encontrada")
    return ent

@router.post("/{id_entrega}/revisar")
def revisar(id_entrega: int, body: RevisarRequest, db: Session = Depends(get_db)):
    try:
        ent = revisar_entrega(db, id_entrega, body.comentario, body.calificacion, body.es_dudosa)
        return JSONResponse({"success": True, "message": "Revisión guardada", "data": {"id_entrega": ent.id_entrega}})
    except ValueError:
        raise HTTPException(status_code=404, detail="Entrega no encontrada")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))