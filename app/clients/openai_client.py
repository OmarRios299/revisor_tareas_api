# app/clients/openai_client.py
import os
import json
import re
import logging
from dotenv import load_dotenv
from openai import OpenAI
from typing import Optional

load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

logger = logging.getLogger(__name__)

# ------ CONFIG ------
MODEL = "gpt-4o-mini"
TEMPERATURE = 0.0
MAX_TOKENS = 800
CONFIDENCE_UMBRAL = 0.6  # si confidence < umbral -> marcar dudosa
# --------------------

def _extract_json_from_text(text: str) -> Optional[str]:
    """
    Extrae el primer objeto JSON válido encontrando llaves balanceadas.
    Devuelve la cadena JSON o None.
    """
    if not text:
        return None
    text = str(text)
    start_idx = text.find("{")
    while start_idx != -1:
        depth = 0
        for i in range(start_idx, len(text)):
            ch = text[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    candidate = text[start_idx:i+1]
                    try:
                        json.loads(candidate)
                        return candidate
                    except Exception:
                        break
        start_idx = text.find("{", start_idx + 1)
    return None

def _heuristic_fallback_score(word_count: int, min_palabras: Optional[int]) -> float:
    ref = max(1, (min_palabras or 100))
    score = round(min(100.0, (word_count / ref) * 100.0), 1)
    return float(score)

def _parse_score(value) -> Optional[float]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        v = float(value)
        if 0.0 <= v <= 100.0:
            return v
        return None
    s = str(value).strip()
    m = re.search(r"(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)", s)
    if m:
        try:
            num = float(m.group(1)); den = float(m.group(2))
            if den > 0:
                val = (num / den) * 100.0
                return max(0.0, min(100.0, round(val, 2)))
        except Exception:
            pass
    m = re.search(r"(\d+(?:\.\d+)?)\s*%", s)
    if m:
        try:
            val = float(m.group(1))
            return max(0.0, min(100.0, val))
        except Exception:
            pass
    m = re.search(r"(\d+(?:\.\d+)?)", s)
    if m:
        try:
            val = float(m.group(1))
            if 0.0 <= val <= 100.0:
                return val
        except Exception:
            pass
    return None

def _parse_confidence(value) -> Optional[float]:
    """
    Normaliza confidence a escala 0.0-1.0.
    Acepta 0-1, 0-100, o etiquetas 'high','medium','low'.
    """
    if value is None:
        return None
    # manejar etiquetas cualitativas comunes
    if isinstance(value, str):
        s = value.strip().lower()
        if s in ("high", "alta", "alto", "muy alta"):
            return 0.9
        if s in ("medium", "med", "media", "medio", "moderate"):
            return 0.6
        if s in ("low", "baja", "bajo", "poca", "baja confianza"):
            return 0.25
    try:
        v = float(value)
    except Exception:
        m = re.search(r"(\d+(?:\.\d+)?)", str(value))
        if not m:
            return None
        try:
            v = float(m.group(1))
        except Exception:
            return None
    if 0.0 <= v <= 1.0:
        return v
    if 1.0 < v <= 100.0:
        return v / 100.0
    return None

def generar_resumen(texto: str, max_tokens: int = 150) -> str:
    if not texto or not texto.strip():
        return ""
    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": "Eres un asistente que resume textos académicos concisamente."},
                {"role": "user", "content": f"Resume el siguiente texto de forma clara y breve:\n\n---TEXTO_INICIO---\n{texto}\n---TEXTO_FIN---"}
            ],
            max_tokens=max_tokens,
            temperature=0.3
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        logger.exception("generar_resumen: error llamando a OpenAI")
        return ""

def calificar_entrega(texto: str, min_palabras: Optional[int] = None, criterios: str = "") -> dict:
    """
    Llama a OpenAI con la rúbrica y devuelve una estructura normalizada.
    Implementa overrides: si nuestro conteo local cumple min_palabras, ignoramos la afirmación del modelo sobre falta de palabras.
    """
    word_count = len(texto.split()) if texto else 0
    char_count = len(texto) if texto else 0

    system_instructions = (
        "Eres un asistente evaluador académico. Recibirás un texto y una rúbrica. "
        "Debes evaluar siguiendo la rúbrica y devolver SOLO un JSON válido (sin texto adicional). "
        "El JSON debe contener keys: score, feedback, confidence, doubt, raw_evidence."
    )


    user_prompt_template = """
    Rúbrica de evaluación (ponderaciones sugeridas):
    - Elabora un prompt educativo completo y bien estructurado (30): incluye nivel educativo, tema/asignatura, enfoque metodológico y formato esperado.
    - Presenta la planeación generada por IA claramente (25): la planeación debe ser coherente, comprensible y estar organizada según el formato solicitado.
    - Redacta una reflexión crítica sobre cómo adaptaría la planeación (25): explica cambios, ajustes y ventajas del uso de IA en comparación con su práctica habitual.
    - Coherencia, ortografía y estilo formal (10): redacción fluida, sin errores gramaticales u ortográficos.
    - Extensión y cumplimiento del mínimo de palabras (10): al menos {MIN_PALABRAS} palabras en la reflexión.

    Instrucciones para el texto a evaluar:
    El texto debe contener dos partes claramente diferenciadas:
    1. Un **prompt educativo** que solicite a una IA generar una **planeación didáctica real**, e incluya obligatoriamente:
    - Nivel educativo
    - Tema o asignatura
    - Enfoque metodológico (ej. aprendizaje basado en proyectos, enseñanza diferenciada)
    - Formato esperado de la planeación (lista, tabla o secciones por etapas)

    2. Una **reflexión escrita** de al menos {MIN_PALABRAS} palabras que aborde:
    - ¿Qué ajustes harías a la planeación generada?
    - ¿Qué elementos cambiarías o reforzarías según el contexto de tu grupo?
    - ¿Qué ventajas observaste al trabajar con IA?
    - ¿Qué diferencias tiene la planeación generada con IA en comparación con las que tú preparas?

    Reglas adicionales:
    - Devuelve un JSON válido y **solo** el JSON, sin texto extra.
    - El JSON debe contener las claves: score, feedback, confidence, doubt, raw_evidence.
    - "score" debe ser un número entre 0 y 100.
    - En "feedback" incluye un breve análisis por criterio, indicando la puntuación parcial (ej.: "Prompt: 30/30").
    - Si el texto tiene menos palabras que el mínimo requerido ({MIN_PALABRAS}), pon "doubt": true y "score": null.
    - Si detectas incoherencias, respuestas superficiales o formato incorrecto, pon "doubt": true.
    - Usa el conteo local de palabras de la **reflexión** ({WORD_COUNT}) para decidir sobre el mínimo.

    Evalúa el siguiente texto delimitado por ---TEXTO_INICIO--- y ---TEXTO_FIN--- según esta rúbrica:
    ---TEXTO_INICIO---
    {TEXTO}
    ---TEXTO_FIN---
    """

    user_prompt = user_prompt_template.replace("{MIN_PALABRAS}", str(min_palabras or 0))\
                                     .replace("{WORD_COUNT}", str(word_count))\
                                     .replace("{TEXTO}", texto or "")

    # Log antes de llamar
    logger.debug("calificar_entrega: preparando llamada OpenAI. word_count=%s min_palabras=%s char_count=%s texto_head=%s texto_tail=%s",
                 word_count, min_palabras, char_count, (texto[:200] if texto else ""), (texto[-200:] if texto else ""))

    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": system_instructions},
                {"role": "user", "content": user_prompt}
            ],
            temperature=TEMPERATURE,
            max_tokens=MAX_TOKENS
        )
        raw_text = response.choices[0].message.content.strip()
        logger.debug("calificar_entrega: OpenAI raw_text (truncado 2000): %s", raw_text[:2000])

        json_str = _extract_json_from_text(raw_text)
        logger.debug("calificar_entrega: extracted json_str: %s", json_str)

        if not json_str:
            raise ValueError("No se extrajo JSON válido de la respuesta de la IA.")

        parsed = json.loads(json_str)

        # campos tolerantes
        score_raw = parsed.get("score") if "score" in parsed else parsed.get("score_value") if "score_value" in parsed else parsed.get("score_pct")
        feedback = parsed.get("feedback") or parsed.get("comments") or parsed.get("comentarios") or ""
        confidence_raw = parsed.get("confidence") or parsed.get("confianza") or parsed.get("confidence_score")
        doubt_raw = parsed.get("doubt") if "doubt" in parsed else parsed.get("is_doubt") if "is_doubt" in parsed else parsed.get("doubt_flag")

        norm_score = _parse_score(score_raw)
        norm_conf = _parse_confidence(confidence_raw)

        # Normalizar doubt
        if doubt_raw is not None:
            try:
                doubt = bool(doubt_raw)
            except Exception:
                doubt = str(doubt_raw).strip().lower() in ("true", "1", "yes", "si", "sí")
        else:
            inferred = False
            if (min_palabras is not None and word_count < min_palabras):
                inferred = True
            if (norm_conf is not None and norm_conf < CONFIDENCE_UMBRAL):
                inferred = True
            doubt = inferred

        # ===== OVERRIDE AGRESIVO: si nuestro conteo local cumple min_palabras, ignoramos la afirmación del modelo sobre falta de palabras =====
        override_note = None
        if (min_palabras is not None) and (word_count >= min_palabras):
            raw_evidence = parsed.get("raw_evidence") or ""
            evidencia_low_words = False
            if isinstance(raw_evidence, str) and re.search(r"menos de|menos que|no cumple|minimo de|menos de \d+ palabras", raw_evidence, re.I):
                evidencia_low_words = True
            if evidencia_low_words or re.search(r"menos de|no cumple con el mínimo", str(feedback), re.I):
                if doubt is True:
                    override_note = f"Override: IA indicó falta de palabras, pero conteo local={word_count} >= min_palabras={min_palabras} -> ignorada."
                    logger.info("calificar_entrega: %s parsed=%s", override_note, parsed)
                doubt = False
                if norm_score is None:
                    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:/|of|de)\s*(\d+(?:\.\d+)?)", str(feedback))
                    if m:
                        try:
                            num = float(m.group(1)); den = float(m.group(2))
                            if den > 0:
                                norm_score = max(0.0, min(100.0, round((num/den)*100.0, 2)))
                                logger.info("calificar_entrega: score extraído desde feedback por override: %s", norm_score)
                        except Exception:
                            pass

        # reglas de sanidad adicionales si todavía no hay score
        if norm_score is None:
            m2 = re.search(r"(\d+(?:\.\d+)?)\s*%", str(feedback))
            if m2:
                try:
                    norm_score = max(0.0, min(100.0, float(m2.group(1))))
                except Exception:
                    pass

        # si no hay score y no hay doubt -> forzar doubt=True y anotar
        if norm_score is None and not doubt:
            doubt = True
            feedback = (feedback or "") + "\n\n(Atención: no se pudo extraer una calificación numérica de la respuesta del evaluador automático.)"

        es_dudosa_flag = bool(doubt)

        result = {
            "calificacion": norm_score,
            "comentarios": feedback,
            "es_dudosa": es_dudosa_flag,
            "confidence": norm_conf,
            "raw": {
                "model_text": raw_text,
                "parsed_json": parsed,
                "response_obj": getattr(response, "__dict__", None),
                "override_note": override_note
            },
            "error": False,
            "error_message": None
        }

        # Inconsistencias a loguear
        if norm_score is None and (norm_conf is not None and norm_conf >= CONFIDENCE_UMBRAL):
            logger.warning("calificar_entrega: inconsistencia detectada - score None pero confidence alta. word_count=%s min_palabras=%s parsed=%s",
                           word_count, min_palabras, parsed)

        # Log si aplicamos override
        if result.get("raw", {}).get("override_note"):
            logger.info("calificar_entrega: Override aplicado: %s", result["raw"]["override_note"])

        return result

    except Exception as e:
        logger.exception("calificar_entrega: error llamando o parseando respuesta de OpenAI")
        fallback_score = _heuristic_fallback_score(word_count, min_palabras)
        fallback_feedback = f"Calificación automática no disponible: {str(e)}. Se aplicó heurística local."
        is_dudosa = True

        return {
            "calificacion": float(fallback_score),
            "comentarios": fallback_feedback,
            "es_dudosa": is_dudosa,
            "confidence": None,
            "raw": str(e),
            "error": True,
            "error_message": str(e)
        }
