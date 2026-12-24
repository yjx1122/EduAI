"""NeuMF（Neural Matrix Factorization）课程推荐网络。

结构 = GMF 分支 + MLP 分支 + 历史行为辅助特征。
GMF：用户/课程 16 维 embedding 逐元素相乘。
MLP：用户/课程 32 维 embedding 与行为特征拼接后经过 128-64-32 三层。
融合：concat(GMF 输出 16 维, MLP 输出 32 维) -> Linear(48, 1) 输出 logits。
训练使用 BCEWithLogitsLoss，推理时再对 logits 做一次 sigmoid。
"""

from typing import Sequence

import torch
from torch import nn


class NeuMF(nn.Module):
    def __init__(
        self,
        n_users: int,
        n_items: int,
        history_dim: int,
        gmf_dim: int = 16,
        mlp_dim: int = 32,
        hidden_dims: Sequence[int] = (128, 64, 32),
        dropout: float = 0.2,
    ) -> None:
        super().__init__()
        self.n_users = n_users
        self.n_items = n_items
        self.history_dim = history_dim

        self.gmf_user = nn.Embedding(n_users, gmf_dim)
        self.gmf_item = nn.Embedding(n_items, gmf_dim)

        self.mlp_user = nn.Embedding(n_users, mlp_dim)
        self.mlp_item = nn.Embedding(n_items, mlp_dim)

        mlp_layers = []
        input_dim = mlp_dim * 2 + history_dim
        for hidden in hidden_dims:
            mlp_layers += [nn.Linear(input_dim, hidden), nn.ReLU(), nn.Dropout(dropout)]
            input_dim = hidden
        self.mlp = nn.Sequential(*mlp_layers)

        self.fusion = nn.Linear(gmf_dim + hidden_dims[-1], 1)
        self._init_weights()

    def _init_weights(self) -> None:
        for embedding in (self.gmf_user, self.gmf_item, self.mlp_user, self.mlp_item):
            nn.init.normal_(embedding.weight, std=0.01)
        for module in self.modules():
            if isinstance(module, nn.Linear):
                nn.init.xavier_uniform_(module.weight)
                nn.init.zeros_(module.bias)

    def forward(self, user_ids: torch.Tensor, item_ids: torch.Tensor,
                history: torch.Tensor) -> torch.Tensor:
        gmf_vector = self.gmf_user(user_ids) * self.gmf_item(item_ids)
        mlp_input = torch.cat(
            [self.mlp_user(user_ids), self.mlp_item(item_ids), history], dim=-1)
        mlp_vector = self.mlp(mlp_input)
        fused = torch.cat([gmf_vector, mlp_vector], dim=-1)
        return self.fusion(fused).squeeze(-1)
