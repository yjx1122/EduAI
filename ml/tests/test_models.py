"""模型单元测试：维度、可训练性、权重保存恢复、CPU 推理确定性与概率约束。"""

import copy

import pytest
import torch

from ml.config import HISTORY_WINDOW
from ml.data.feature_engineering import HISTORY_FEATURE_NAMES
from ml.models.neumf import NeuMF
from ml.models.score_mlp import ScoreMLP


@pytest.fixture()
def device():
    # 推理测试固定使用 CPU，与在线服务一致。
    return torch.device("cpu")


def test_neumf_output_shape(device):
    model = NeuMF(20, 30, len(HISTORY_FEATURE_NAMES)).to(device)
    out = model(torch.tensor([0, 1, 2]), torch.tensor([3, 4, 5]),
                torch.zeros(3, len(HISTORY_FEATURE_NAMES)))
    assert out.shape == (3,)


def test_neumf_history_features_affect_output():
    torch.manual_seed(0)
    model = NeuMF(5, 5, len(HISTORY_FEATURE_NAMES)).eval()
    user, item = torch.tensor([1]), torch.tensor([2])
    first = model(user, item, torch.zeros(1, len(HISTORY_FEATURE_NAMES)))
    second = model(user, item, torch.ones(1, len(HISTORY_FEATURE_NAMES)))
    # 行为特征必须真实参与前向计算，而不是只算不用。
    assert not torch.allclose(first, second)


def test_mlp_output_shape_and_probabilities(device):
    model = ScoreMLP(6).to(device).eval()
    with torch.inference_mode():
        logits = model(torch.zeros(4, 6))
        probs = torch.softmax(logits, dim=-1)
    assert logits.shape == (4, 4)
    assert torch.allclose(probs.sum(dim=-1), torch.ones(4), atol=1e-5)


def test_parameters_actually_update():
    torch.manual_seed(0)
    model = ScoreMLP(6)
    optimizer = torch.optim.Adam(model.parameters(), lr=0.01)
    before = copy.deepcopy(model.net[0].weight.detach())
    loss = torch.nn.functional.cross_entropy(model(torch.randn(8, 6)), torch.tensor([0, 1, 2, 3] * 2))
    loss.backward()
    optimizer.step()
    assert not torch.allclose(before, model.net[0].weight.detach())


def test_weight_save_and_restore(tmp_path, device):
    torch.manual_seed(0)
    model = ScoreMLP(6).to(device).eval()
    path = tmp_path / "mlp.pth"
    torch.save(model.state_dict(), path)
    restored = ScoreMLP(6).to(device)
    restored.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
    restored.eval()
    sample = torch.randn(3, 6)
    with torch.inference_mode():
        assert torch.allclose(model(sample), restored(sample), atol=1e-6)


def test_repeated_inference_is_deterministic(device):
    torch.manual_seed(0)
    model = NeuMF(10, 10, len(HISTORY_FEATURE_NAMES)).to(device).eval()
    user = torch.tensor([3, 4])
    item = torch.tensor([5, 6])
    history = torch.randn(2, len(HISTORY_FEATURE_NAMES))
    with torch.inference_mode():
        first = model(user, item, history)
        second = model(user, item, history)
    assert torch.equal(first, second)


def test_checkpoint_loads_on_cpu_from_any_device(tmp_path):
    """GPU 训练的权重必须能以 map_location 加载到 CPU。"""
    model = NeuMF(10, 10, len(HISTORY_FEATURE_NAMES))
    path = tmp_path / "ncf.pth"
    torch.save(model.state_dict(), path)
    restored = NeuMF(10, 10, len(HISTORY_FEATURE_NAMES))
    state = torch.load(path, map_location="cpu", weights_only=True)
    restored.load_state_dict(state)
    restored.eval()
    with torch.inference_mode():
        out = restored(torch.tensor([0]), torch.tensor([0]), torch.zeros(1, len(HISTORY_FEATURE_NAMES)))
    assert out.shape == (1,)
    assert all(tensor.device.type == "cpu" for tensor in restored.state_dict().values())


def test_history_window_constant():
    assert HISTORY_WINDOW == 50
