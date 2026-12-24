# EduAI 课程报告素材总索引

> 项目：EduAI《基于深度学习的在线教育管理系统》
> 项目目录：`/opt/data/private/软件工程大作业`（Phase 03C 完成后冻结）
> 用途：为《软件开发综合实训——编码与测试》报告提供真实、可核验的素材。
> 本目录不含 Word 文档，只提供源码、测试证据、数据与图表。

## 学校模板章节对照

| 报告章节 | 使用的素材 |
| --- | --- |
| 1.1 编码 | |
| 1.1.1 编码规则简介 | `01_project_overview/project_overview.md`、`01_project_overview/coding_standards.md`、`01_project_overview/project_structure.txt` |
| 1.1.2 代表性模块示例 | `02_source_code/representative_code.md`（NeuMF 推荐、MLP 成绩预测、作业提交三大模块的逐字摘录）、`02_source_code/` 下的完整源文件 |
| 1.2 测试 | |
| 1.2.1 白盒测试 | `03_white_box/` |
| 1.2.1.1 作业提交模块独立路径分析 | `03_white_box/white_box_analysis.md` 第 1.2.1.1 节、`cfg_nodes.csv`、`cfg_edges.csv`、`independent_paths.csv`、`submit_assignment_cfg.png/.svg/.mmd` |
| 1.2.1.2 作业提交模块测试用例设计 | `03_white_box/white_box_analysis.md` 第 1.2.1.2 节、`path_coverage.csv` |
| 1.2.1.3 作业提交模块测试情况分析 | `03_white_box/white_box_analysis.md` 第 1.2.1.2 节 (2)(3)(5)、`07_test_evidence/` |
| 1.2.2 黑盒测试 | `04_black_box/` |
| 1.2.2.1 成绩预测模块的等价类分析 | `04_black_box/api_contract.md`、`equivalence_classes.csv`、`boundary_values.csv` |
| 1.2.2.2 成绩预测模块测试用例设计 | `04_black_box/black_box_cases.csv`、`decision_table.csv` |
| 1.2.2.3 成绩预测模块测试情况分析 | `04_black_box/black_box_analysis.md`、`probe_results.json` |
| 深度学习实验结果（可选章节） | `05_model_results/model_results.md` 及同目录 CSV/JSON |
| 图表 | `06_figures/` 与 `figure_index.md` |
| 测试记录 | `07_test_evidence/test_evidence.md` |

## 目录说明

```
01_project_overview/   系统概况、功能模块、技术栈与版本、分层架构、数据库表、模型流程、编码规范
02_source_code/        三个代表性模块的真实 Python/TS 源文件（保留原目录结构）+ 核心代码摘录
03_white_box/          作业提交 submit_assignment() 的控制流图、复杂度、独立路径、路径覆盖
04_black_box/          成绩预测接口的契约、等价类、边界值、20 条实测用例、16 组合判定表
05_model_results/      NeuMF 与 MLP 的真实评估指标、混淆矩阵、训练曲线数据、确认集、多种子
06_figures/            14 张报告图表（300 dpi PNG，3 张结构图另附 SVG）
07_test_evidence/      pytest 完整日志、192+55 个测试函数清单、覆盖率报告
```

## 关键结论速览

| 项目 | 结果 |
| --- | --- |
| 自动化测试 | 后端 192 passed、ML 55 passed，合计 247，0 skipped，0 failed |
| 后端覆盖率 | 语句 89%，分支 86% |
| 作业提交 `submit_assignment` | V(G) = 9（边点法、判定法、路径基秩三种方法一致），9 条独立路径，实测覆盖 8 条 |
| 成绩预测接口黑盒用例 | 20 条全部通过（其中 2 条使用 Mock，已标注） |
| MLP D2 测试集 | Macro-F1 0.6134，Accuracy 0.6095 |
| MLP 多种子（验证集） | Macro-F1 0.6159 ± 0.0007 |
| MLP 独立确认集 | Macro-F1 0.5439 |
| NeuMF vs Popularity | Recall@10 0.4310 vs 0.3655，NDCG@10 0.2316 vs 0.1707 |

## 重要声明与口径说明

1. **数据全部为模拟数据**（`SYNTHETIC_EDUCATIONAL_DATA` / `_V2`），不是真实教学数据。
2. **0.6134 与 0.6159 口径不同**：前者是 D2 在测试集的单次结果，后者是三个随机种子在验证集的均值 ± 标准差。
   详见 `05_model_results/model_results.md` 第 2.11 节。
3. **V(G) 由 10 变为 9 是统计口径差异**，不是源码变化。详见 `03_white_box/white_box_analysis.md` 第 (6) 节。
4. 黑盒中的 `model_unavailable`、`infer_error` 两条用例使用 Mock 注入故障，已明确标注；
   其余用例均为真实 HTTP 请求与真实模型推理。
5. 案例 F 被预测为"差"只代表底层前向函数在全零输入下的输出，完整业务接口会返回 `insufficient_data`。

## 可复现方式

所有派生数据都由脚本从真实源码或原始结果生成，可重新运行：

```bash
source .venv_linux/bin/activate      # Python 3.10.12

cd docs/report_materials/03_white_box
python cfg_analysis.py              # 控制流图、复杂度、独立路径
python plot_cfg.py                  # 控制流图 PNG/SVG/Mermaid
#   path_coverage.py 需要先有 pytest --cov-context=test 产生的 /tmp/whitebox.coverage

cd ../04_black_box
python probe_api.py                 # 在独立测试库上真实请求接口

cd ../05_model_results
python extract_results.py           # 从 ml/results/phase03c 提取 CSV

cd ../06_figures
python make_diagrams.py             # 补绘架构图与流程图

cd ..
python check_materials.py           # 打包前自检（全部 PASS）
```

## 完整性自检

`check_materials.py` 在打包前运行，检查：代码片段与源码逐字一致、所有 CSV/JSON 可解析、
所有文本为 UTF-8、无真实密码/JWT/私钥、所有 PNG 有效、独立路径与用例对应、
等价类与黑盒用例对应、模型指标与原始 JSON 一致。结果：**142 项全部 PASS**。
