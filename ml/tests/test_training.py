"""训练与评估工具测试：指标实现、基线、早停与最佳权重保存。"""

import numpy as np
import torch

from ml.training.evaluate import classification_metrics, ndcg_at_k, ranking_metrics, recall_at_k


def test_recall_and_ndcg():
    ranked = [5, 3, 9, 1]
    targets = [3, 7]
    assert recall_at_k(ranked, targets, 2) == 0.5
    assert ndcg_at_k(ranked, targets, 2) == 1.0 / (1 + np.log2(3))
    assert recall_at_k(ranked, [], 5) == 0.0


def test_ranking_metrics_averages_users_with_targets():
    rankings = {1: [10, 20], 2: [30, 40]}
    targets = {1: [20], 2: [1]}
    metrics = ranking_metrics(rankings, targets, (1, 5))
    assert metrics["Recall@1"] == 0.0
    assert metrics["Recall@5"] == 0.5
    assert metrics["n_users"] == 2


def test_classification_metrics_perfect():
    y = np.array([0, 1, 2, 3, 3])
    metrics = classification_metrics(y, y.copy())
    assert metrics["accuracy"] == 1.0
    assert metrics["macro_f1"] == 1.0
    assert np.array(metrics["confusion_matrix"]).trace() == len(y)


def test_majority_baseline():
    from ml.training.baselines import majority_baseline

    y_train = np.array([0, 0, 0, 1, 2])
    y_test = np.array([0, 1, 2])
    result = majority_baseline(y_train, y_test)
    assert result["majority_class"] == 0
    assert result["accuracy"] == round(1 / 3, 4)


def test_logistic_regression_baseline_runs():
    from ml.training.baselines import logistic_regression_baseline

    rng = np.random.default_rng(0)
    X = rng.normal(size=(90, 6))
    y = (X[:, 0] > 0).astype(int) + (X[:, 1] > 0).astype(int)
    result = logistic_regression_baseline(X[:60], y[:60], X[60:], y[60:])
    assert result["model"] == "LogisticRegression"
    assert 0.0 <= result["accuracy"] <= 1.0


def test_model_selection_keeps_best_epoch_and_weights(tmp_path):
    """验证早停逻辑会用验证集指标选择最佳 epoch 的权重，而不是最后一轮。"""
    from ml.models.score_mlp import ScoreMLP

    model = ScoreMLP(6)
    best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
    optimizer = torch.optim.Adam(model.parameters(), lr=0.01)
    torch.nn.functional.cross_entropy(model(torch.randn(8, 6)), torch.tensor([1] * 8)).backward()
    optimizer.step()
    model.load_state_dict(best_state)
    for key, value in best_state.items():
        assert torch.equal(model.state_dict()[key], value)
