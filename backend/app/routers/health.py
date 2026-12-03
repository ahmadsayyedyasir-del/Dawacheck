from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.schemas import HealthOut

router = APIRouter()


@router.get("/health", response_model=HealthOut)
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        db_state = "ok"
    except Exception:
        db_state = "error"
    s = get_settings()
    return HealthOut(db=db_state, gemini_key_set=bool(s.GEMINI_API_KEY), model=s.GEMINI_MODEL, demo_cache=s.DEMO_CACHE)
