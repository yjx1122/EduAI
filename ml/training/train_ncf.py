"""训练 NeuMF 课程推荐模型并做完整候选集合评估。

- 按学生时间顺序划分（最后正交互测试、倒数第二验证），固定划分。
- 以验证集 NDCG@10 选择最优模型，早停。
- 每轮记录准确率、损失、Recall / NDCG 等指标到 CSV。
- 保存最优权重、ID 映射、特征 schema 与模型配置。
"""

import copy
import csv
import json
import time
from pathlib import Path
from typing import Dict, List

import numpy as np
import torch
from torch import nn

from ml.config import (
    ARTIFACTS_DIR, GMF_EMBEDDING_DIM, MLP_EMBEDDING_DIM, NCF_BATCH_SIZE, NCF_DROPOUT,
    NCF_HIDDEN_DIMS, NCF_LR, NCF_MAX_EPOCHS, NCF_PATIENCE, NCF_WEIGHT_DECAY, PROCESSED_DIR,
    RESULTS_DIR, SEED,
    set_seed, select_device,
)
from ml.data.feature_engineering import HISTORY_FEATURE_NAMES, build_id_mapping
from ml.models.neumf import NeuMF
from ml.training.evaluate import ranking_metrics


def load_dataset() -> Dict:
    return json.loads((PROCESSED_DIR / "ncf_dataset.json").read_text(encoding="utf-8"))


def build_arrays(dataset: Dict) -> Dict:
    splits = dataset["splits"]
    all_rows = splits["train"] + splits["val"] + splits["test"]
    user_ids = [r["user_id"] for r in all_rows]
    course_ids = [r["course_id"] for r in all_rows]
    mapping = build_id_mapping(user_ids, course_ids)
    user_index = mapping["user_id_to_index"]
    course_index = mapping["course_id_to_index"]
    tensors = {}
    for name, rows in splits.items():
        tensors[name] = {
            "users": torch.tensor([user_index[str(r["user_id"])] for r in rows], dtype=torch.long),
            "items": torch.tensor([course_index[str(r["course_id"])] for r in rows], dtype=torch.long),
            "history": torch.tensor([r["history"] for r in rows], dtype=torch.float32),
            "labels": torch.tensor([float(r["label"]) for r in rows], dtype=torch.float32),
            "raw": rows,
        }
    return {"tensors": tensors, "mapping": mapping,
            "n_users": len(user_index), "n_items": len(course_index)}


def full_candidate_rankings(model: NeuMF, users: List[int], histories: List[List[float]],
                            user_index: Dict[str, int], course_ids: List[int],
                            excluded: Dict[int, set], device: torch.device,
                            user_batch: int = 256, item_batch: int = 512) -> Dict[int, List[int]]:
    """对评估用户的完整候选空间（全部课程，排除已知交互）批量打分并排序。

    只在小候选集上计算 Recall@10 会失去区分度，因此验证/测试统一使用完整候选集合。
    course_ids 按 embedding 索引顺序排列，返回的是真实课程 ID。
    """
    n_items = len(course_ids)
    model.eval()
    rankings: Dict[int, List[int]] = {}
    with torch.inference_mode():
        for start in range(0, len(users), user_batch):
            chunk_users = users[start:start + user_batch]
            user_ids = torch.tensor([user_index[str(u)] for u in chunk_users], dtype=torch.long,
                                    device=device)
            chunk_history = torch.tensor(histories[start:start + user_batch], dtype=torch.float32,
                                         device=device)
            score_chunks = []
            for item_start in range(0, n_items, item_batch):
                items = torch.arange(item_start, min(item_start + item_batch, n_items),
                                     dtype=torch.long, device=device)
                n_u, n_i = user_ids.shape[0], items.shape[0]
                u = user_ids.repeat_interleave(n_i)
                i = items.repeat(n_u)
                h = chunk_history.repeat_interleave(n_i, dim=0)
                logits = torch.sigmoid(model(u, i, h)).view(n_u, n_i)
                score_chunks.append(logits.cpu())
            scores = torch.cat(score_chunks, dim=1).numpy()
            for row_index, user in enumerate(chunk_users):
                blocked = excluded.get(user, set())
                order = np.argsort(-scores[row_index])
                rankings[user] = [course_ids[int(i)] for i in order if course_ids[int(i)] not in blocked]
    return rankings


def evaluate_epoch(model: NeuMF, data: Dict, device: torch.device,
                   user_index: Dict[str, int] = None, course_ids: List[int] = None,
                   excluded: Dict[int, set] = None) -> Dict[str, float]:
    """先计算损失；给定候选空间时再在完整候选集合上计算 Recall/NDCG。"""
    model.eval()
    criterion = nn.BCEWithLogitsLoss()
    with torch.inference_mode():
        logits = model(data["users"].to(device), data["items"].to(device), data["history"].to(device))
        loss = float(criterion(logits, data["labels"].to(device)).item())
    metrics = {"loss": round(loss, 4)}
    if course_ids and user_index:
        by_user: Dict[int, List[float]] = {}
        targets: Dict[int, List[int]] = {}
        for row in data["raw"]:
            by_user.setdefault(row["user_id"], row["history"])
            if row["label"] == 1:
                targets.setdefault(row["user_id"], []).append(row["course_id"])
        users = list(by_user)
        rankings = full_candidate_rankings(
            model, users, [by_user[u] for u in users], user_index, course_ids,
            excluded or {}, device)
        metrics.update(ranking_metrics(rankings, targets, (5, 10)))
    return metrics


def train(device: torch.device, epochs: int = NCF_MAX_EPOCHS) -> Dict:
    set_seed(SEED)
    arrays = build_arrays(load_dataset())
    tensors = arrays["tensors"]
    model = NeuMF(
        n_users=arrays["n_users"], n_items=arrays["n_items"],
        history_dim=len(HISTORY_FEATURE_NAMES),
        gmf_dim=GMF_EMBEDDING_DIM, mlp_dim=MLP_EMBEDDING_DIM,
        hidden_dims=NCF_HIDDEN_DIMS, dropout=NCF_DROPOUT,
    ).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=NCF_LR, weight_decay=NCF_WEIGHT_DECAY)
    criterion = nn.BCEWithLogitsLoss()

    user_index = arrays["mapping"]["user_id_to_index"]
    course_index = arrays["mapping"]["course_id_to_index"]
    course_ids = sorted((int(c) for c in course_index), key=lambda c: course_index[str(c)])
    n_items = arrays["n_items"]

    def positives(split: str) -> Dict[int, set]:
        result: Dict[int, set] = {}
        for row in tensors[split]["raw"]:
            if row["label"] == 1:
                result.setdefault(row["user_id"], set()).add(row["course_id"])
        return result

    train_pos, val_pos = positives("train"), positives("val")
    excluded_val = {u: set(c) for u, c in train_pos.items()}
    excluded_test: Dict[int, set] = {}
    for user, courses in train_pos.items():
        excluded_test[user] = set(courses)
    for user, courses in val_pos.items():
        excluded_test.setdefault(user, set()).update(courses)

    train = tensors["train"]
    n_samples = train["users"].shape[0]
    generator = torch.Generator().manual_seed(SEED)
    history = []
    best_state, best_ndcg, best_epoch, wait = None, -1.0, 0, 0
    started = time.time()
    for epoch in range(1, epochs + 1):
        model.train()
        epoch_started = time.time()
        permutation = torch.randperm(n_samples, generator=generator)
        total_loss = 0.0
        for start in range(0, n_samples, NCF_BATCH_SIZE):
            batch = permutation[start:start + NCF_BATCH_SIZE]
            optimizer.zero_grad()
            logits = model(train["users"][batch].to(device), train["items"][batch].to(device),
                           train["history"][batch].to(device))
            loss = criterion(logits, train["labels"][batch].to(device))
            loss.backward()
            optimizer.step()
            total_loss += float(loss.item()) * batch.shape[0]
        val = evaluate_epoch(model, tensors["val"], device, user_index=user_index,
                             course_ids=course_ids, excluded=excluded_val)
        row = {
            "epoch": epoch, "train_loss": round(total_loss / n_samples, 4),
            "validation_loss": val["loss"], "validation_recall@5": val["Recall@5"],
            "validation_recall@10": val["Recall@10"], "validation_ndcg@5": val["NDCG@5"],
            "validation_ndcg@10": val["NDCG@10"], "learning_rate": NCF_LR,
            "elapsed_time": round(time.time() - epoch_started, 2),
        }
        history.append(row)
        print(row)
        if val["NDCG@10"] > best_ndcg:
            best_ndcg, best_epoch, wait = val["NDCG@10"], epoch, 0
            best_state = copy.deepcopy(model.state_dict())
        else:
            wait += 1
            if wait >= NCF_PATIENCE:
                print("early stopping at epoch", epoch)
                break
    model.load_state_dict(best_state)
    test = evaluate_epoch(model, tensors["test"], device, user_index=user_index,
                          course_ids=course_ids, excluded=excluded_test)
    elapsed = round(time.time() - started, 2)
    return {"model": model, "history": history, "test": test, "best_epoch": best_epoch,
            "best_ndcg": best_ndcg, "elapsed": elapsed, "arrays": arrays, "device": str(device)}


def save_artifacts(result: Dict) -> Dict:
    model: NeuMF = result["model"]
    arrays = result["arrays"]
    torch.save(model.state_dict(), ARTIFACTS_DIR / "ncf_best.pth")
    (ARTIFACTS_DIR / "id_mapping.json").write_text(
        json.dumps(arrays["mapping"], indent=2), encoding="utf-8")
    schema = {
        "history_feature_names": HISTORY_FEATURE_NAMES, "history_window": 50,
        "course_categories": 6, "n_users": arrays["n_users"], "n_items": arrays["n_items"],
    }
    (ARTIFACTS_DIR / "feature_schema.json").write_text(json.dumps(schema, ensure_ascii=False, indent=2),
                                                      encoding="utf-8")
    n_params = sum(p.numel() for p in model.parameters())
    config = {
        "model": "NeuMF", "version": "phase03a-v1", "gmf_dim": GMF_EMBEDDING_DIM,
        "mlp_dim": MLP_EMBEDDING_DIM, "hidden_dims": list(NCF_HIDDEN_DIMS),
        "dropout": NCF_DROPOUT, "history_dim": len(HISTORY_FEATURE_NAMES),
        "n_users": arrays["n_users"], "n_items": arrays["n_items"], "parameters": int(n_params),
        "seed": SEED, "trained_device": result["device"], "best_epoch": result["best_epoch"],
        "training_seconds": result["elapsed"],
    }
    config_path = ARTIFACTS_DIR / "model_config.json"
    merged = {}
    if config_path.exists():
        merged = json.loads(config_path.read_text(encoding="utf-8"))
    merged["ncf"] = config
    config_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")

    weight_size = (ARTIFACTS_DIR / "ncf_best.pth").stat().st_size
    metrics = {
        "data_source": "synthetic", "data_tag": "SYNTHETIC_EDUCATIONAL_DATA",
        "dataset": "synthetic_edu (business students/courses included in ID space)",
        "test": result["test"], "best_epoch": result["best_epoch"],
        "val_ndcg_at_10": result["best_ndcg"], "parameters": int(n_params),
        "weight_bytes": weight_size, "training_seconds": result["elapsed"],
        "device": result["device"], "epochs_ran": len(result["history"]),
    }
    return metrics


def main() -> None:
    device = select_device()
    print("device:", device)
    result = train(device)
    metrics = save_artifacts(result)
    with open(RESULTS_DIR / "ncf_history.csv", "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(result["history"][0].keys()))
        writer.writeheader()
        writer.writerows(result["history"])
    from ml.training.baselines import popularity_metrics

    baseline = popularity_metrics(result["arrays"])
    metrics["baselines"] = {"Popularity": baseline}
    (RESULTS_DIR / "ncf_metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2),
                                                  encoding="utf-8")
    print("NeuMF test:", result["test"])
    print("Popularity test:", baseline)


if __name__ == "__main__":
    main()
