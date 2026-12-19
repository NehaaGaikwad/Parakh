"""Upload validation and isolated OCR worker integration."""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

from .image_security import ImageValidationError, validate_image


class NutritionOcrError(Exception):
    pass


ROOT = Path(__file__).resolve().parents[3]
LOCAL_WORKER_PYTHON = ROOT / ".venv-ocr" / "Scripts" / "python.exe"
WORKER_SCRIPT = ROOT / "scripts" / "nutrition_ocr_worker.py"
OCR_CONCURRENCY = asyncio.Semaphore(2)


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
        image = validate_image(content)
    except ImageValidationError as exc:
        raise NutritionOcrError(str(exc)) from exc
    if not WORKER_SCRIPT.exists():
        raise NutritionOcrError("The nutrition OCR worker is not available.")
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
                    timeout=45,
                    check=True,
                )
            result = json.loads(completed.stdout)
        except (subprocess.SubprocessError, json.JSONDecodeError) as exc:
            raise NutritionOcrError("Nutrition extraction could not read this image. Try a sharper, well-lit nutrition panel.") from exc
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
    return {"state": "extracted", "analysis_kind": "extraction_candidate", "engine": result.get("engine"), "text": text, "tokens": tokens, "warnings": ["OCR text requires review before it is treated as a label statement."]}
