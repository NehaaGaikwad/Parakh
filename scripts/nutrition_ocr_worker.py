"""JSON-lines worker run by the isolated Python 3.12 OCR environment."""

from __future__ import annotations

import json
import sys

from nutrilabel import NutritionReader


def main() -> None:
    request = json.loads(sys.stdin.read())
    reader = NutritionReader(engine="rapidocr")
    if request.get("mode") == "text":
        result = reader.ocr(request["image_path"])
        print(json.dumps(result.to_dict()))
        return
    result = reader.read(request["image_path"])
    print(json.dumps(result.to_dict()))


if __name__ == "__main__":
    main()
