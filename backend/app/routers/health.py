import logging
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import BASE_DIR, settings
from app.core.database import get_db
from app.schemas.common import ApiResponse

router = APIRouter(tags=["系统"])
logger = logging.getLogger("eduai.health")


class HealthData(dict):
    pass


@router.get("/health", response_model=ApiResponse[dict])
def health_check(db: Session = Depends(get_db)):
    db_status = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Database health check failed")
        db_status = "error"

    demo_seeded = (BASE_DIR / "data" / ".demo_seeded").exists()
    # 模型状态来自真实加载结果（含冒烟推理），不是简单地检查权重文件是否存在。
    try:
        from app.services.model_runtime import model_status_payload

        model_status = model_status_payload()
    except Exception:
        logger.exception("Model status unavailable")
        model_status = {"ncf_recommendation": {"status": "load_failed"},
                        "mlp_grade_prediction": {"status": "load_failed"}}
    payload = {
        "status": "ok" if db_status == "ok" else "degraded",
        "database": {
            "status": "connected" if db_status == "ok" else "disconnected",
            "type": "sqlite" if settings.is_sqlite else "mysql",
        },
        "version": settings.APP_VERSION,
        "demo_data": demo_seeded,
        "models": {
            "ncf_recommendation": model_status["ncf_recommendation"]["status"],
            "mlp_grade_prediction": model_status["mlp_grade_prediction"]["status"],
            "inference_device": model_status.get("device", "cpu"),
            "ncf_version": model_status["ncf_recommendation"].get("version"),
            "mlp_version": model_status["mlp_grade_prediction"].get("version"),
        },
        "server_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    return ApiResponse(data=payload)
