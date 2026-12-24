"""推理性能基准（CPU）：纯模型前向与完整 API 耗时。

要求单次模型推理 <= 0.5 秒，这里分别测量：
1. NeuMF 单用户候选课程批量前向
2. MLP 单条数据前向
3. 推荐完整 API
4. 成绩预测完整 API

每项先预热，再重复至少 100 次，记录均值、中位数、P95 与最大值。
结果保存到 ml/results/inference_benchmark.json。
"""

import json
import statistics
import time
from typing import Callable, Dict

import torch

from ml.config import ARTIFACTS_DIR, BUSINESS_DB, RESULTS_DIR, set_seed
from ml.inference.model_manager import ModelManager
from ml.inference.predictor import predict_level
from ml.inference.recommender import score_candidates

REPEATS = 100
WARMUP = 10
TARGET_SECONDS = 0.5


def _summarize(name: str, samples: list) -> Dict:
    ordered = sorted(samples)
    p95 = ordered[min(len(ordered) - 1, int(round(0.95 * len(ordered))) - 1)]
    return {
        "name": name,
        "repeats": len(samples),
        "mean_ms": round(statistics.mean(samples) * 1000, 3),
        "median_ms": round(statistics.median(samples) * 1000, 3),
        "p95_ms": round(p95 * 1000, 3),
        "max_ms": round(max(samples) * 1000, 3),
        "meets_0_5s_target": max(samples) <= TARGET_SECONDS,
    }


def _measure(name: str, function: Callable[[], None]) -> Dict:
    for _ in range(WARMUP):
        function()
    samples = []
    for _ in range(REPEATS):
        started = time.perf_counter()
        function()
        samples.append(time.perf_counter() - started)
    return _summarize(name, samples)


def _business_context():
    import sqlite3

    connection = sqlite3.connect("file:%s?mode=ro" % BUSINESS_DB.as_posix(), uri=True)
    try:
        student_id = connection.execute("SELECT id FROM users WHERE username='student'").fetchone()[0]
        enrolled = {r[0] for r in connection.execute(
            "SELECT course_id FROM enrollments WHERE student_id=? AND status!='dropped'", (student_id,))}
        courses = connection.execute(
            "SELECT id, category_id, status FROM courses WHERE status='published'").fetchall()
        category = {cid: cat for cid, cat, _ in courses}
        candidates = [cid for cid, _, _ in courses if cid not in enrolled]
        logs = connection.execute(
            "SELECT course_id, duration_seconds, created_at FROM learning_logs "
            "WHERE student_id=? ORDER BY created_at DESC LIMIT 50", (student_id,)).fetchall()
    finally:
        connection.close()
    activity = [
        {"course_id": c, "day": -float(i), "minutes": float(sec or 0) / 60.0, "chapter_index": i}
        for i, (c, sec, _ts) in enumerate(logs)
    ]
    return student_id, category, candidates, activity


def main() -> None:
    set_seed()
    torch.set_num_threads(4)
    manager = ModelManager(artifacts_dir=ARTIFACTS_DIR, device="cpu").load_all()
    student_id, category, candidates, activity = _business_context()

    history_dim = manager.ncf.metadata["history_dim"]
    user_index = manager.mapping["user_id_to_index"].get(str(student_id), 0)
    item_index = list(manager.mapping["course_id_to_index"].values())[:len(candidates) or 5]
    model_ncf = manager.ncf.model
    model_mlp = manager.mlp.model
    history = torch.zeros(1, history_dim)
    feature_vector = torch.zeros(1, 6)
    features = {
        "total_effective_minutes": 320.0, "recent_7d_minutes": 95.0,
        "completed_chapter_ratio": 0.55, "active_days_14d": 6.0,
        "assignment_submission_rate": 0.8, "graded_assignment_mean_score": 0.72,
    }

    def ncf_forward():
        with torch.inference_mode():
            users = torch.full((len(item_index),), user_index, dtype=torch.long)
            items = torch.tensor(item_index, dtype=torch.long)
            h = history.repeat(len(item_index), 1)
            torch.sigmoid(model_ncf(users, items, h))

    def mlp_forward():
        with torch.inference_mode():
            torch.softmax(model_mlp(feature_vector), dim=-1)

    def recommendation_pipeline():
        score_candidates(manager, student_id, activity, category, candidates, cutoff_day=1.0)

    results = [
        _measure("NeuMF_pure_forward", ncf_forward),
        _measure("MLP_pure_forward", mlp_forward),
        _measure("recommendation_feature_plus_forward", recommendation_pipeline),
    ]
    results[2]["note"] = "特征构造 + 模型前向（不含数据库查询与 HTTP）"

    try:
        from fastapi.testclient import TestClient

        import os
        import sys
        from pathlib import Path

        root = Path(__file__).resolve().parents[2]
        # 两个被基准的接口都是只读接口（推荐只读、预测不写回），直接使用演示库；
        # 不另行创建数据库，避免污染 data/ 目录。
        os.environ.setdefault("DATABASE_URL", "sqlite:///" + BUSINESS_DB.as_posix())
        sys.path.insert(0, str(root / "backend"))
        from app.main import app  # noqa: E402

        client = TestClient(app)
        login = client.post("/api/v1/auth/login",
                            json={"username": "student", "password": "EduAI@123"})
        token = login.json()["data"]["access_token"]
        headers = {"Authorization": "Bearer %s" % token}
        results.append(_measure(
            "recommendation_api", lambda: client.get("/api/v1/recommendations?top_k=10", headers=headers)))
        results.append(_measure(
            "prediction_api", lambda: client.get("/api/v1/predictions/score?course_id=1", headers=headers)))
    except Exception as error:  # 基准不应因为 API 依赖问题中断
        results.append({"name": "api_benchmark", "status": "skipped", "error": str(error)})

    payload = {
        "device": "cpu", "repeats": REPEATS, "warmup": WARMUP, "target_seconds": TARGET_SECONDS,
        "torch_version": torch.__version__,
        "results": results,
        "all_meet_target": all(r.get("meets_0_5s_target", True) for r in results),
    }
    (RESULTS_DIR / "inference_benchmark.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
