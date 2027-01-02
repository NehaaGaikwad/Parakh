"""Upload validation and isolated OCR worker integration."""

from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

from .image_security import ImageValidationError, validate_image


logger = logging.getLogger("parakh.ocr")


class NutritionOcrError(Exception):
    def __init__(self, message: str, *, code: str = "ocr_unreadable", status_code: int = 422) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code


ROOT = Path(__file__).resolve().parents[3]
LOCAL_WORKER_PYTHON = ROOT / ".venv-ocr" / "Scripts" / "python.exe"
WORKER_SCRIPT = ROOT / "scripts" / "nutrition_ocr_worker.py"
# A small server reads one smaller photo at a time and is given longer to do it.
OCR_CONCURRENCY = asyncio.Semaphore(int(os.getenv("PARAKH_OCR_CONCURRENCY", "2")))
OCR_TIMEOUT = int(os.getenv("PARAKH_OCR_TIMEOUT", "45"))
OCR_MAX_SIDE = int(os.getenv("PARAKH_OCR_MAX_SIDE", "0"))  # 0 keeps the photo's own size


def worker_python() -> str:
    """Use the local OCR virtualenv in development and the container interpreter in production."""
    configured = os.getenv("PARAKH_OCR_PYTHON")
    if configured:
        return configured
    if LOCAL_WORKER_PYTHON.exists():
        return str(LOCAL_WORKER_PYTHON)
    return sys.executable


async def run_ocr(upload: UploadFile, *, mode: str = "nutrition") -> dict[str, object]:
    content = await upload.read(12 * 1024 * 1024 + 1)
    try:
        image = validate_image(content, max_side=OCR_MAX_SIDE)
    except ImageValidationError as exc:
        raise NutritionOcrError(str(exc), code="invalid_image") from exc
    if not WORKER_SCRIPT.exists():
        logger.error("ocr.worker_missing")
        raise NutritionOcrError("Label reading is temporarily unavailable. Please try again later.", code="ocr_unavailable", status_code=503)
    with tempfile.TemporaryDirectory(prefix="parakh-nutrition-") as directory:
        image_path = Path(directory) / f"upload-{uuid4()}{image.extension}"
        image_path.write_bytes(image.content)
        try:
            async with OCR_CONCURRENCY:
                completed = await asyncio.to_thread(
                    subprocess.run,
                    [worker_python(), str(WORKER_SCRIPT)],
                    input=json.dumps({"image_path": str(image_path), "mode": mode}),
                    text=True,
                    capture_output=True,
                    timeout=OCR_TIMEOUT,
                    check=True,
                )
            result = json.loads(completed.stdout)
        except subprocess.TimeoutExpired as exc:
            logger.warning("ocr.timeout mode=%s", mode)
            raise NutritionOcrError("Label reading took too long. Try a closer, clearer image.", code="ocr_timeout", status_code=504) from exc
        except FileNotFoundError as exc:
            logger.error("ocr.worker_interpreter_missing mode=%s", mode)
            raise NutritionOcrError("Label reading is temporarily unavailable. Please try again later.", code="ocr_unavailable", status_code=503) from exc
        except subprocess.CalledProcessError as exc:
            logger.warning("ocr.worker_failed mode=%s exit_code=%s stderr=%r", mode, exc.returncode, (exc.stderr or "")[:500])
            raise NutritionOcrError("The image could not be read. Try a sharper, well-lit label panel.", code="ocr_worker_failed") from exc
        except json.JSONDecodeError as exc:
            logger.error("ocr.worker_invalid_response mode=%s", mode)
            raise NutritionOcrError("Label reading is temporarily unavailable. Please try again later.", code="ocr_unavailable", status_code=503) from exc
    # NutritionReader.read returns nutrients, while NutritionReader.ocr returns
    # positioned words. Preserve both response shapes so the ingredient route
    # never silently turns successful OCR into an empty result.
    return {
        "state": "extracted",
        "analysis_kind": "extraction_candidate",
        "engine": result.get("engine"),
        "nutrients": result.get("nutrients", {}),
        "words": result.get("words", []),
        "warnings": result.get("warnings", []),
    }


async def extract_nutrition_candidates(upload: UploadFile) -> dict[str, object]:
    return await run_ocr(upload)


async def extract_ingredient_text(upload: UploadFile) -> dict[str, object]:
    result = await run_ocr(upload, mode="text")
    words = result.get("words", [])
    text = " ".join(word.get("text", "") for word in words if isinstance(word, dict)).strip()
    tokens = [token.strip() for token in text.replace(";", ",").split(",") if token.strip()]
    if not text:
        raise NutritionOcrError("No readable ingredient text was found. Try a closer image of the ingredient panel.", code="ocr_no_text")
    return {"state": "extracted", "analysis_kind": "extraction_candidate", "engine": result.get("engine"), "text": text, "tokens": tokens, "warnings": ["OCR text requires review before it is treated as a label statement."]}
