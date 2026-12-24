# -*- coding: utf-8 -*-
"""根据 cfg_nodes.csv / cfg_edges.csv 绘制 submit_assignment 的控制流图（PNG + SVG + Mermaid）。

布局算法（可复现）：控制流图是有向无环图（本函数无循环），
- 纵向：节点的层 = 从 Entry 出发的最长路径长度（保证所有边自上而下）；
- 横向：同一层的节点按编号顺序居中排开，主干节点排在中间。

输出：submit_assignment_cfg.png（300 dpi）/ .svg / .mmd
用法：python plot_cfg.py
"""

import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

matplotlib.rcParams["axes.unicode_minus"] = False

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parents[2]
FONT = PROJECT_ROOT / "ml" / "assets" / "fonts" / "NotoSansCJKsc-Regular.otf"
font_manager.fontManager.addfont(str(FONT))
matplotlib.rcParams["font.family"] = font_manager.FontProperties(fname=str(FONT)).get_name()
EXIT = -1


def load():
    nodes = {}
    with (HERE / "cfg_nodes.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            nodes[int(row["node_id"])] = row
    edges = []
    with (HERE / "cfg_edges.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            edges.append((int(row["from_node"]), int(row["to_node"])))
    return nodes, edges


def layout(nodes, edges, max_rows=14):
    depth = {1: 0}

    def longest(node):
        if node in depth:
            return depth[node]
        preds = [u for u, v in edges if v == node]
        value = 0 if not preds else max(longest(p) + 1 for p in preds)
        depth[node] = value
        return value

    for node in nodes:
        longest(node)

    layers = {}
    for node, d in depth.items():
        layers.setdefault(d, []).append(node)

    # 蛇形多列：第 c 列放第 c*max_rows .. (c+1)*max_rows-1 层，
    # 奇数列上下翻转，使列间连接的跨度最小，整图接近 A4 比例。
    positions = {}
    for d, members in layers.items():
        members.sort()
        column, row = divmod(d, max_rows)
        if column % 2 == 1:
            row = max_rows - 1 - row
        count = len(members)
        for i, node in enumerate(members):
            positions[node] = (column * 4.2 + (i - (count - 1) / 2.0) * 1.55, -row * 0.95)
    return positions, layers


def node_text(row):
    meaning = row["meaning"]
    if len(meaning) > 46:
        meaning = meaning[:43] + "..."
    return "N%s %s" % (row["node_id"], meaning)


def main():
    nodes, edges = load()
    positions, layers = layout(nodes, edges)
    out_degree = {n: 0 for n in nodes}
    for u, _ in edges:
        out_degree[u] = out_degree.get(u, 0) + 1

    max_width = max(len(m) for m in layers.values())
    n_columns = (max(layers) // 14) + 1
    fig, ax = plt.subplots(figsize=(max(9, n_columns * 3.4), 15))
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")

    box_w, box_h = 1.42, 0.56
    for nid, (x, y) in positions.items():
        row = nodes[nid]
        is_decision = out_degree.get(nid, 0) > 1
        is_terminal = nid in (1, EXIT)
        face = "#fde2c8" if is_decision else ("#d7e8f7" if is_terminal else "#ffffff")
        style = "round,pad=0.02" if is_terminal else "square,pad=0.02"
        ax.add_patch(FancyBboxPatch((x - box_w / 2, y - box_h / 2), box_w, box_h,
                                   boxstyle=style, linewidth=1.0,
                                   edgecolor="#333333", facecolor=face, zorder=3))
        ax.text(x, y, node_text(row), ha="center", va="center", fontsize=6.2,
                zorder=4, linespacing=1.15)

    for u, v in edges:
        (x1, y1), (x2, y2) = positions[u], positions[v]
        start = (x1, y1 - box_h / 2)
        end = (x2, y2 + box_h / 2)
        ax.add_patch(FancyArrowPatch(start, end, arrowstyle="-|>", mutation_scale=7,
                                    linewidth=0.55, color="#555555", shrinkA=0, shrinkB=0,
                                    zorder=2, connectionstyle="arc3,rad=0.02"))

    xs = [p[0] for p in positions.values()]
    ys = [p[1] for p in positions.values()]
    ax.set_xlim(min(xs) - 1.1, max(xs) + 1.1)
    ax.set_ylim(min(ys) - 0.9, max(ys) + 0.9)
    ax.axis("off")
    ax.set_title("submit_assignment() 控制流图   N=%d, E=%d, V(G)=E-N+2=%d"
                 % (len(nodes), len(edges), len(edges) - len(nodes) + 2), fontsize=11)
    fig.tight_layout()
    for suffix, dpi in (("png", 300), ("svg", 300)):
        fig.savefig(HERE / ("submit_assignment_cfg.%s" % suffix), dpi=dpi,
                    facecolor="white", bbox_inches="tight")
    print("saved submit_assignment_cfg.png / .svg")

    lines = ["```mermaid", "flowchart TD"]
    for nid in sorted(nodes):
        label = nodes[nid]["meaning"].replace('"', "'")
        if len(label) > 40:
            label = label[:37] + "..."
        if nid == EXIT:
            lines.append('    Nexit(["Exit"])')
        elif nid == 1:
            lines.append('    N1(["Entry: submit_assignment"])')
        elif out_degree.get(nid, 0) > 1:
            lines.append('    N%d{"N%d: %s"}' % (nid, nid, label))
        else:
            lines.append('    N%d["N%d: %s"]' % (nid, nid, label))
    for u, v in edges:
        lines.append("    N%s --> N%s" % (u, "exit" if v == EXIT else v))
    lines.append("```")
    (HERE / "submit_assignment_cfg.mmd").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("saved submit_assignment_cfg.mmd")


if __name__ == "__main__":
    main()
