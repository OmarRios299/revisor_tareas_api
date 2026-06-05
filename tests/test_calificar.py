# tests/test_calificar.py
import logging
from pathlib import Path
from app.clients.openai_client import calificar_entrega

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger("test_calificar")

def run_test(file_path: str, min_palabras: int = 350):
    text = Path(file_path).read_text(encoding="utf-8")
    result = calificar_entrega(texto=text, min_palabras=min_palabras, criterios="")
    logger.debug("RESULT: %s", result)
    print("calificacion:", result.get("calificacion"))
    print("es_dudosa:", result.get("es_dudosa"))
    print("confidence:", result.get("confidence"))
    print("comentarios (trunc):", (result.get("comentarios") or "")[:500])
    # show raw parsed json if present
    raw = result.get("raw") or {}
    parsed = raw.get("parsed_json") if isinstance(raw, dict) else None
    print("parsed_json:", parsed)

if __name__ == "__main__":
    run_test("tests/sample_problematic_text.txt", min_palabras=350)
