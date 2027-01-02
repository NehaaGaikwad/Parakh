"""Production entry point: the website and the API on one address.

The API is served under /api and everything else is the built web app. One address
means the sign-in cookie is same-site without needing a custom domain.
"""

from __future__ import annotations

import os
from pathlib import Path

from starlette.exceptions import HTTPException
from starlette.middleware.gzip import GZipMiddleware
from starlette.responses import PlainTextResponse
from starlette.staticfiles import StaticFiles

from .main import app as api_app


def with_site(api, directory: str | Path):
    files = StaticFiles(directory=directory, html=True, check_dir=False)

    async def pages(scope, receive, send):
        try:
            response = await files.get_response(files.get_path(scope), scope)
        except HTTPException as error:
            missing_page = error.status_code == 404 and not scope["path"].startswith("/assets/")
            if missing_page and scope["method"] in ("GET", "HEAD"):
                # A page address such as /products/123 is routed by the web app itself.
                response = await files.get_response("index.html", scope)
            else:
                response = PlainTextResponse("Not found" if error.status_code == 404 else "Not allowed", status_code=error.status_code)
        await response(scope, receive, send)

    compressed = GZipMiddleware(pages, minimum_size=1024)

    async def app(scope, receive, send):
        if scope["type"] != "http":  # start-up and shut-down belong to the API
            return await api(scope, receive, send)
        path = scope["path"]
        if path == "/api" or path.startswith("/api/"):
            inner = path[4:] or "/"
            return await api({**scope, "path": inner, "raw_path": inner.encode()}, receive, send)
        await compressed(scope, receive, send)

    return app


app = with_site(api_app, os.getenv("PARAKH_WEB_DIR", "/app/web"))
