from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.core.pdf_extractor import EmptyPDFTextError
from app.core.plan_service import PlanService
from app.core.schemas import Plan
from app.core.validation import InvalidPDFError
from app.llm.client import LLMError
from app.llm.litellm_client import LiteLLMClient

app = FastAPI(
    title="AI Engineering Planner",
    description="Converts a PRD (PDF) into a structured engineering implementation plan.",
)

_service: PlanService | None = None


def get_service() -> PlanService:
    global _service
    if _service is None:
        _service = PlanService(llm=LiteLLMClient())
    return _service


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/plan", response_model=Plan)
async def create_plan(file: UploadFile = File(...)) -> Plan:
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=415, detail="Only .pdf files are accepted.")

    content = await file.read()

    try:
        return get_service().generate_plan(content, filename=file.filename)
    except InvalidPDFError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    except EmptyPDFTextError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.exception_handler(Exception)
async def unhandled_exception_handler(request, exc):  # pragma: no cover - safety net
    return JSONResponse(status_code=500, content={"detail": f"Internal error: {exc}"})


# Mounted last and at "/" so it never shadows the API routes above — StaticFiles
# with html=True serves app/static/index.html for the root path, plus any other
# static assets added later.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="ui")
