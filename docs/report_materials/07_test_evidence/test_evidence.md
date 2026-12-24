# 测试证据

> 本目录中的所有结果均为本次在 `/opt/data/private/软件工程大作业` 中实际运行所得，
> 不是引用历史汇报。完整输出以原始日志文件为准。

## 1. 执行环境

| 项目 | 值 |
| --- | --- |
| Python | 3.10.12（`.venv_linux`） |
| PyTorch | 2.3.0a0+6ddf5cf85e.nv24.04 |
| NumPy | 1.26.4 |
| scikit-learn | 1.7.2 |
| FastAPI | 0.115.6 |
| pytest | 8.3.4 |
| GCC | 11.4.0（仅用于编译检查，本报告未使用 C 代码） |
| 操作系统 | Linux 5.4.0-100-generic |

## 2. 实际执行命令与结果

### 2.1 后端测试

```bash
cd -- "/opt/data/private/软件工程大作业/backend"
source ../.venv_linux/bin/activate
python -m pytest -v -o addopts="" -p no:warnings --no-header
```

结果：**192 passed，0 skipped，0 failed**（17.43 秒）。
完整输出：`backend_pytest_verbose.log`；测试函数清单：`backend_test_functions.txt`（192 行）。

### 2.2 ML 模块测试

```bash
cd -- "/opt/data/private/软件工程大作业"
source .venv_linux/bin/activate
python -m pytest ml/tests -v
```

结果：**55 passed**（11.33 秒）。
完整输出：`ml_pytest_verbose.log`；测试函数清单：`ml_test_functions.txt`。

### 2.3 合计

| 套件 | 通过 | 跳过 | 失败 |
| --- | --- | --- | --- |
| 后端 | 192 | 0 | 0 |
| ML | 55 | 0 | 0 |
| **合计** | **247** | **0** | **0** |

与历史汇报（192 / 55 / 247、0 skipped）完全一致。

## 3. 覆盖率（coverage.py 实测）

命令：

```bash
cd backend
python -m pytest -q --cov=app --cov-report=term                 # 语句覆盖
python -m pytest -q --cov=app --cov-branch --cov-report=term-missing  # 分支覆盖
```

| 范围 | 覆盖率 |
| --- | --- |
| 整个后端（语句） | **89%**（2931 条语句，312 条未覆盖） |
| 整个后端（分支） | **86%**（600 个分支，110 个未完全覆盖） |

关键业务模块（分支覆盖）：

| 模块 | 覆盖率 | 未覆盖 |
| --- | --- | --- |
| `app/services/prediction_service.py` | **99%** | 分支 56→64 |
| `app/services/submission_service.py` | **95%** | 74、116、144、222-224 |
| `app/services/recommendation_service.py` | **95%** | 141、185、191-193 |
| `app/services/grade_service.py` | 97% | 4 行 |
| `app/services/assignment_service.py` | 94% | 7 行 |

完整表格：`backend_coverage_statement.log`、`backend_coverage_branch.log`。

说明：整体 86%-89% 而非 100%，主要缺口在 `teacher_service.py`（64%）、
`student_service.py`（69%）、`admin_service.py`（67%），这些是 CRUD 类管理接口；
本次的两个报告重点模块（作业提交、成绩预测）分别达到 95% 和 99%。

## 4. 白盒重点测试的实际结果

见 `../03_white_box/white_box_analysis.md` 与 `../03_white_box/path_coverage.csv`。

| 项目 | 结果 |
| --- | --- |
| `submit_assignment` 环形复杂度 | V(G) = 9（三种方法一致） |
| 基本独立路径 | 9 条 |
| 被真实测试覆盖的路径 | 8 条（88.9%） |
| 未覆盖路径 | P7（`current is None` 分支，无测试构造该状态） |
| 相关测试文件的用例数 | 52 个全部通过 |

## 5. 黑盒重点测试的实际结果

见 `../04_black_box/black_box_analysis.md` 与 `../04_black_box/probe_results.json`。

| 项目 | 结果 |
| --- | --- |
| 执行用例数 | 20 |
| 通过 | 20 |
| 失败 | 0 |
| 使用 Mock 的用例 | 2（BB-13 模型未加载、BB-14 推理异常） |
| 未验证 | 0 |

## 6. 真实 HTTP 联调证据

- 黑盒探针通过 `fastapi.testclient.TestClient` 对真实 app 发起 HTTP 请求，
  原始响应体保存在 `../04_black_box/probe_results.json`（含状态码、code、message、reason）。
- 后端测试中的 `test_phase03a_ai.py`、`test_phase03b_assignments.py` 等也全部走 HTTP 接口，
  使用独立测试数据库 `data/test_eduai.db`，不触碰业务库。
- Phase 03C 的部署验证曾用独立端口 8123 启动真实 API，
  健康检查显示两个模型均为 loaded（`docs/phase03c/06_online_validation.md`）。

## 7. 与历史汇报的差异说明

| 项目 | 历史 | 本次 | 说明 |
| --- | --- | --- | --- |
| 后端用例 | 192 passed | 192 passed | 一致 |
| ML 用例 | 55 passed | 55 passed | 一致 |
| 跳过 | 0 | 0 | 一致（Phase 03B 的 2 个 skip 已在 Phase 03C 修复为真实断言） |
| 失败 | 0 | 0 | 一致 |
| `submit_assignment` V(G) | 10 | **9** | 统计口径差异，不是源码变化，详见白盒分析第 (6) 节 |

本次没有删除任何测试，也没有弱化任何断言。
