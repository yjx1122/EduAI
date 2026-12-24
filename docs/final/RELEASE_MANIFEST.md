# 最终交付清单

## 压缩包

| 项目 | 值 |
| --- | --- |
| 路径 | `release/EduAI_Final.zip` |
| 大小 | 40,460,065 字节（约 38.6 MB） |
| 文件条目 | 664 |
| SHA256 | `2ee4532090cfd5437c626bb6f2df4793180d86a5f9c435f58fb58f6015be61c6` |
| 完整性 | `zipfile.testzip()` 返回 None（无损坏） |

## 目录结构（EduAI_Final/）

```
EduAI_Final/
├── backend/            FastAPI 源码 + 192 项测试
├── frontend/           Vue 3 源码 + public/assets + dist 构建产物
├── ml/                 模型代码、artifacts（正式权重/映射/scaler/配置）、results、baselines、55 项测试
├── data/eduai.db       演示数据库
├── docs/               技术文档、phase04、final、screenshots、report_materials
├── scripts/            演示数据、备份、验收脚本
├── README.md
├── README_RELEASE.md
├── .env.example
├── setup.sh / start.sh / stop.sh / train.sh
└── setup.bat / start.bat / stop.bat
```

## 已包含的关键文件

- 前后端完整源码与自动化测试源码
- NeuMF 权重 `ml/artifacts/ncf_best.pth`、MLP 权重 `ml/artifacts/mlp_best.pth`
- ID 映射 `id_mapping.json`、特征定义 `feature_schema.json`、`scaler.json`、`model_config.json`
- 演示数据库 `data/eduai.db`
- 真实实验指标（`ml/results/`）、核心技术文档与真实运行截图

## 明确排除

`.venv*`、`node_modules`、`.cache`、`__pycache__`、`.pytest_cache`、`.pyc`、`.jwt_secret`、`.env`、
历史数据库备份、训练用大规模模拟数据（`ml/data/raw`、`processed`、`generated_v2`）、release 目录自身递归副本。

## 复现训练

训练数据未打包，可按 `ml/README.md` 使用 `ml/run_training.py` 重新生成与训练。
