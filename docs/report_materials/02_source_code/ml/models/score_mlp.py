"""M5 学习成绩等级预测 MLP。

输入 6 维特征 -> 64 -> 32 -> 4 类 logits（差/中/良/优）。
训练使用 CrossEntropyLoss，推理使用 Softmax 输出四类概率。
"""

from typing import Sequence

import torch
from torch import nn


class ScoreMLP(nn.Module):
    def __init__(self, input_dim: int = 6, hidden_dims: Sequence[int] = (64, 32),
                 output_dim: int = 4, dropout: float = 0.2) -> None:
        super().__init__()
        layers = []
        dim = input_dim
        for hidden in hidden_dims:
            layers += [nn.Linear(dim, hidden), nn.ReLU(), nn.Dropout(dropout)]
            dim = hidden
        layers.append(nn.Linear(dim, output_dim))
        self.net = nn.Sequential(*layers)

    def forward(self, features: torch.Tensor) -> torch.Tensor:
        return self.net(features)
