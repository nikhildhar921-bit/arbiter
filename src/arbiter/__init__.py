import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastmcp.utilities.lifespan import combine_lifespans
from arbiter.controllers.processdata import keepRunning
from arbiter.mcp_server.server import mcp
from arbiter.routers import router

BASE_DIR = Path(__file__).resolve().parent.parent.parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    publisher_task = asyncio.create_task(keepRunning())
    yield
    publisher_task.cancel()


# MCP endpoint at /mcp; OAuth routes (/authorize, /token, /register, /login,
# /.well-known/*) sit at the root, where Claude's discovery expects them
mcp_app = mcp.http_app(path="/mcp")

app = FastAPI(lifespan=combine_lifespans(lifespan, mcp_app.lifespan))
app.include_router(router)
app.mount("/samples", StaticFiles(directory=BASE_DIR / "sample-documents"), name="samples")


@app.get("/", include_in_schema=False)
async def demo_page():
    return FileResponse(BASE_DIR / "static" / "index.html")


# Mounted last so the FastAPI routes above take precedence
app.mount("/", mcp_app)


__all__ = ["app"]