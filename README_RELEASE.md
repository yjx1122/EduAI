# EduAI 最终交付包

本目录为 `release/EduAI_Final.zip` 解压后的完整项目，可独立部署运行。

## 快速开始

Linux / macOS：

```bash
./setup.sh
./start.sh      # 打开 http://127.0.0.1:5173
./stop.sh
```

Windows：

```bat
setup.bat
start.bat
stop.bat
```

演示账号（密码均为 `EduAI@123`）：`student` / `teacher` / `admin`。

## 内容说明

| 目录 | 内容 |
| --- | --- |
| `backend/` | FastAPI 源码与 192 项自动化测试 |
| `frontend/` | Vue 3 源码、本地资源、生产构建产物 `dist/` |
| `ml/` | NeuMF / MLP 模型代码、正式权重与配置（`ml/artifacts/`）、评估结果、55 项测试 |
| `data/` | 演示数据库 `eduai.db` |
| `docs/` | 技术文档、最终验收材料、真实运行截图 |
| `scripts/` | 演示数据、备份、验收脚本 |

训练用大规模模拟数据未包含在内，可用 `ml/run_training.py` 重新生成。

## 注意

- 演示数据为模拟数据，不含真实私人信息。
- 正式部署请修改默认密码并设置 `JWT_SECRET`。
- 详见根目录 `README.md`。
