# -*- coding: utf-8 -*-
"""补绘报告缺少的结构图（系统架构、NeuMF 推荐流程、MLP 成绩预测流程）。

这些图依据真实源码的调用关系绘制，不是截图，也不是虚构的运行画面。
统一的白色背景、300 dpi、中文字体（项目自带 Noto Sans CJK）。
"""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
FONT = PROJECT / "ml" / "assets" / "fonts" / "NotoSansCJKsc-Regular.otf"
font_manager.fontManager.addfont(str(FONT))
matplotlib.rcParams["font.family"] = font_manager.FontProperties(fname=str(FONT)).get_name()
matplotlib.rcParams["axes.unicode_minus"] = False

PALETTE = {"layer": "#dbeafe", "biz": "#e8f5e9", "ml": "#fde2c8", "db": "#f3e8ff", "decision": "#fff7cc"}


def box(ax, x, y, text, kind="layer", w=1.7, h=0.62, size=8):
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02",
                               linewidth=1.0, edgecolor="#333333", facecolor=PALETTE[kind], zorder=3))
    ax.text(x, y, text, ha="center", va="center", fontsize=size, zorder=4, linespacing=1.25)


def arrow(ax, start, end, style="-|>", color="#555555", rad=0.0, label=None, label_offset=(0, 0)):
    ax.add_patch(FancyArrowPatch(start, end, arrowstyle=style, mutation_scale=10,
                                linewidth=0.9, color=color, shrinkA=2, shrinkB=2, zorder=2,
                                connectionstyle="arc3,rad=%s" % rad))
    if label:
        ax.text((start[0] + end[0]) / 2 + label_offset[0], (start[1] + end[1]) / 2 + label_offset[1],
                label, fontsize=6.5, ha="center", va="center", color="#444444", zorder=5,
                bbox=dict(boxstyle="round,pad=0.15", facecolor="white", edgecolor="none"))


def finish(fig, ax, name, title, xlim, ylim):
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.axis("off")
    ax.set_title(title, fontsize=11, pad=8)
    fig.tight_layout()
    fig.savefig(HERE / ("%s.png" % name), dpi=300, facecolor="white", bbox_inches="tight")
    fig.savefig(HERE / ("%s.svg" % name), dpi=300, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    print("saved", name)


def architecture():
    fig, ax = plt.subplots(figsize=(9, 7))
    box(ax, 0, 6.4, "Vue 3 + TypeScript 前端\n(Pinia / Vue Router / Element Plus)", "layer", w=4.2, h=0.9)
    box(ax, 0, 5.1, "axios HTTP 客户端\nbaseURL = /api/v1，自动附加 Bearer JWT", "layer", w=4.2, h=0.8)
    box(ax, 0, 3.7, "FastAPI 路由层 app/routers/*.py\n参数校验 Query/Field + 依赖注入", "layer", w=4.6, h=0.9)
    box(ax, -2.9, 2.3, "认证依赖\nrequire_student/\nteacher/admin", "layer", w=2.2, h=0.95, size=7)
    box(ax, 0.4, 2.3, "业务服务层 app/services/*.py\n规则校验 / 事务 / 权限归属", "layer", w=3.4, h=0.95)
    box(ax, 3.7, 2.3, "ML 推理接口\nml/inference/*", "ml", w=2.2, h=0.95, size=7)
    box(ax, -2.6, 0.7, "SQLAlchemy 模型\napp/models/*.py", "db", w=2.6, h=0.8)
    box(ax, 0.6, 0.7, "SQLite 数据库\ndata/eduai.db", "db", w=2.4, h=0.8)
    box(ax, 3.7, 0.7, "模型产物 ml/artifacts/\n权重 + scaler + 映射", "ml", w=2.6, h=0.8, size=7)

    arrow(ax, (0, 5.95), (0, 5.5))
    arrow(ax, (0, 4.7), (0, 4.15))
    arrow(ax, (-1.2, 3.3), (-2.6, 2.78))
    arrow(ax, (0, 3.25), (0.2, 2.78))
    arrow(ax, (1.4, 3.3), (3.5, 2.78))
    arrow(ax, (-2.9, 1.82), (-2.6, 1.1))
    arrow(ax, (0.4, 1.82), (0.5, 1.1))
    arrow(ax, (2.2, 1.82), (3.4, 1.1))
    arrow(ax, (2.6, 2.3), (1.8, 2.3), style="<|-|>", label="predict/score")
    arrow(ax, (-1.8, 0.7), (-0.6, 0.7), style="<|-|>")
    finish(fig, ax, "fig_arch_system", "EduAI 系统整体架构（依据真实目录与调用关系绘制）",
           (-5.2, 5.2), (-0.1, 7.0))


def neumf_flow():
    fig, ax = plt.subplots(figsize=(8, 9))
    steps = [
        (7.6, "HTTP GET /api/v1/recommendations?top_k=10", "layer"),
        (6.6, "require_student：JWT → 当前学生", "layer"),
        (5.6, "读取最近 50 条学习行为（learning_logs）", "db"),
        (4.6, "查询已选课程集合（enrollments，排除 dropped）", "db"),
        (3.6, "候选 = 已发布课程 − 已选课程", "layer"),
        (2.6, "个性化条件判断\n候选为空 / 行为<5 / 模型未就绪 / 未知用户", "decision"),
        (1.6, "14 维历史特征 → NeuMF 批量打分 → 过滤 → 排序 TopK", "ml"),
        (0.6, "补充课程信息与推荐理由", "layer"),
    ]
    for y, text, kind in steps:
        box(ax, 0, y, text, kind, w=5.6, h=0.66, size=7.5)
    for (y1, _, _), (y2, _, _) in zip(steps, steps[1:]):
        arrow(ax, (0, y1 - 0.33), (0, y2 + 0.33))
    box(ax, 3.9, 2.6, "降级为热门课程排序\n（标记 degrade_reason）", "decision", w=2.5, h=0.8, size=7)
    arrow(ax, (2.8, 2.6), (2.65, 2.6), label="不满足", label_offset=(0, 0.18))
    arrow(ax, (0, 3.27), (0, 2.93), label="满足")
    finish(fig, ax, "fig_flow_recommendation", "NeuMF 课程推荐流程（backend/app/services/recommendation_service.py）",
           (-3.4, 5.4), (0.1, 8.2))


def mlp_flow():
    fig, ax = plt.subplots(figsize=(8, 10))
    steps = [
        (8.8, "HTTP GET /api/v1/predictions/score?course_id=..", "layer"),
        (8.0, "require_student：JWT → 当前学生", "layer"),
        (7.2, "课程不存在？→ 404", "decision"),
        (6.4, "未选修该课程？→ 403", "decision"),
        (5.6, "从业务库构造六维特征\n（与训练共用 six_dim_features）", "db"),
        (4.8, "已发布正式成绩？→ official_grade_published", "decision"),
        (4.0, "行为 < 10 或完成率 = 0？→ insufficient_data", "decision"),
        (3.2, "模型未就绪？→ model_unavailable", "decision"),
        (2.4, "中位数填补 + z-score 标准化（训练集参数）", "ml"),
        (1.6, "ScoreMLP 6→64→32→4 → Softmax", "ml"),
        (0.8, "argmax → 等级映射 → 四项条件生成学习建议", "layer"),
        (0.0, "返回 JSON（含概率、置信度、特征、建议）", "layer"),
    ]
    for y, text, kind in steps:
        box(ax, 0, y, text, kind, w=5.8, h=0.6, size=7.3)
    for (y1, _, _), (y2, _, _) in zip(steps, steps[1:]):
        arrow(ax, (0, y1 - 0.3), (0, y2 + 0.3))
    box(ax, 4.2, 4.0, "降级响应\nHTTP 200 + reason", "decision", w=2.1, h=0.75, size=7)
    for y in (4.8, 4.0, 3.2):
        arrow(ax, (2.9, y), (3.15, y), label="是", label_offset=(0, 0.16))
    finish(fig, ax, "fig_flow_prediction", "MLP 成绩预测流程（backend/app/services/prediction_service.py）",
           (-3.4, 5.6), (-0.45, 9.4))


if __name__ == "__main__":
    architecture()
    neumf_flow()
    mlp_flow()
