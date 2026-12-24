# -*- coding: utf-8 -*-
"""从真实源码构建 submit_assignment() 的控制流图，并计算环形复杂度与独立路径基。

统计口径（全部在脚本中显式实现，可复现）：
- 每个 if 语句         = 1 个判定（2 条出边）
- 每个 except 处理器   = 1 个判定（异常边）
- 每个条件表达式 IfExp = 1 个判定
- 每个短路布尔运算     = 1 个判定（or / and）
- 单一出口：所有 return 与 raise 都连到同一个 EXIT 节点（McCabe 标准约定）
- 辅助函数内部的异常分支不计入本函数（在辅助函数自己的 V(G) 中统计）

输出：cfg_nodes.csv / cfg_edges.csv / independent_paths.csv
用法：python cfg_analysis.py（在 03_white_box 目录下）
"""

import ast
import csv
import itertools
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "02_source_code" / "backend" / "app" / "services" / "submission_service.py"
FUNCTION = "submit_assignment"

EXIT = -1


class CFG:
    def __init__(self):
        self.nodes = []
        self.edges = []

    def node(self, label, line):
        nid = len(self.nodes) + 1
        self.nodes.append({"id": nid, "line": line, "label": label})
        return nid

    def edge(self, u, v):
        if (u, v) not in self.edges:
            self.edges.append((u, v))

    def connect(self, sources, target):
        for source in sources:
            self.edge(source, target)


def snippet(source_lines, node):
    line = node["line"]
    if not line or line > len(source_lines):
        return ""
    return source_lines[line - 1].strip()


def walk_block(stmts, entries, cfg, source_lines):
    pending = list(entries)
    for stmt in stmts:
        pending = walk_stmt(stmt, pending, cfg, source_lines)
        if not pending:
            break
    return pending


def walk_expr_decisions(value, entries, cfg, source_lines, line):
    """处理赋值右侧的短路布尔运算与条件表达式，返回决定后的入口节点列表。"""
    if isinstance(value, ast.BoolOp):
        is_or = isinstance(value.op, ast.Or)
        label = "if %s 短路判断" % (" or ".join(ast.unparse(v) for v in value.values)
                                    if is_or else " and ".join(ast.unparse(v) for v in value.values))
        decision = cfg.node(label, line)
        cfg.connect(entries, decision)
        branches = []
        for index, sub in enumerate(value.values):
            if index < len(value.values) - 1:
                short_circuit = ("左操作数为真：短路，不计算后续操作数" if is_or
                                 else "左操作数为假：短路，不计算后续操作数")
                skip = cfg.node("%s：%s" % (ast.unparse(sub), short_circuit), line)
                cfg.edge(decision, skip)
                branches.append([skip])
            else:
                node = cfg.node("求值 %s（最后一个操作数）" % ast.unparse(sub), line)
                cfg.edge(decision, node)
                branches.append(walk_expr_decisions(sub, [node], cfg, source_lines, line))
        return [n for group in branches for n in group]
    if isinstance(value, ast.IfExp):
        decision = cfg.node("if %s" % ast.unparse(value.test), line)
        cfg.connect(entries, decision)
        true_entry = cfg.node("取值 %s" % ast.unparse(value.body), line)
        false_entry = cfg.node("取值 %s" % ast.unparse(value.orelse), line)
        cfg.edge(decision, true_entry)
        cfg.edge(decision, false_entry)
        return ([true_entry, false_entry]
                + walk_expr_decisions(value.body, [], cfg, source_lines, line)
                + walk_expr_decisions(value.orelse, [], cfg, source_lines, line))
    return list(entries)


def walk_stmt(stmt, entries, cfg, source_lines):
    line = getattr(stmt, "lineno", None)

    if isinstance(stmt, ast.If):
        decision = cfg.node("if %s" % ast.unparse(stmt.test), line)
        cfg.connect(entries, decision)
        true_exits = walk_block(stmt.body, [decision], cfg, source_lines)
        false_exits = walk_block(stmt.orelse, [decision], cfg, source_lines) if stmt.orelse else [decision]
        return true_exits + false_exits

    if isinstance(stmt, ast.Try):
        body_entry = cfg.node("try 块入口", line)
        cfg.connect(entries, body_entry)
        body_exits = walk_block(stmt.body, [body_entry], cfg, source_lines)
        normal_exits = list(body_exits)
        handler_exits = []
        for handler in stmt.handlers:
            handler_entry = cfg.node("except %s" % ast.unparse(handler.type) if handler.type else "except",
                                     handler.lineno)
            # 异常边：本项目的 try 块只在 commit 处可能抛 IntegrityError，
            # 因此从 try 块的出口语句连一条异常边（与 coverage.py 实测弧一致）。
            cfg.connect(body_exits, handler_entry)
            handler_exits += walk_block(handler.body, [handler_entry], cfg, source_lines)
        if stmt.orelse:
            normal_exits = walk_block(stmt.orelse, normal_exits, cfg, source_lines)
        if stmt.finalbody:
            normal_exits = walk_block(stmt.finalbody, normal_exits, cfg, source_lines)
            handler_exits = walk_block(stmt.finalbody, handler_exits, cfg, source_lines)
        return normal_exits + handler_exits

    if isinstance(stmt, ast.Raise):
        node = cfg.node("raise %s" % (ast.unparse(stmt.exc) if stmt.exc else ""), line)
        cfg.connect(entries, node)
        cfg.edge(node, EXIT)
        return []

    if isinstance(stmt, ast.Return):
        node = cfg.node("return %s" % (ast.unparse(stmt.value) if stmt.value else ""), line)
        cfg.connect(entries, node)
        cfg.edge(node, EXIT)
        return []

    if isinstance(stmt, ast.Assign):
        value = stmt.value
        if isinstance(value, (ast.BoolOp, ast.IfExp)):
            entries = walk_expr_decisions(value, entries, cfg, source_lines, line)
        node = cfg.node(ast.unparse(stmt), line)
        cfg.connect(entries, node)
        return [node]

    node = cfg.node(ast.unparse(stmt), line)
    cfg.connect(entries, node)
    return [node]


def build():
    lines = SOURCE.read_text(encoding="utf-8").splitlines()
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    function = next(n for n in ast.walk(tree)
                    if isinstance(n, ast.FunctionDef) and n.name == FUNCTION)
    cfg = CFG()
    entry = cfg.node("Entry（函数入口）", function.lineno)
    exits = walk_block(function.body, [entry], cfg, lines)
    cfg.connect(exits, EXIT)
    cfg.nodes.append({"id": EXIT, "line": None, "label": "Exit（统一出口）"})
    return cfg, function, lines


def count_decisions(function):
    decisions = []
    for node in ast.walk(function):
        if isinstance(node, ast.If):
            decisions.append(("if", node.lineno))
        elif isinstance(node, ast.ExceptHandler):
            decisions.append(("except", node.lineno))
        elif isinstance(node, ast.IfExp):
            decisions.append(("ifexp", node.lineno))
        elif isinstance(node, ast.BoolOp):
            decisions.append(("boolop", node.lineno))
    return decisions


def all_paths(cfg):
    outgoing = {}
    for u, v in cfg.edges:
        outgoing.setdefault(u, []).append(v)
    entry = cfg.nodes[0]["id"]
    results = []

    def walk(node, path, edges):
        if node == EXIT:
            results.append((list(path), list(edges)))
            return
        for nxt in outgoing.get(node, []):
            walk(nxt, path + [nxt], edges + [(node, nxt)])

    walk(entry, [entry], [])
    return results


def rank(matrix):
    rows = [list(map(int, row)) for row in matrix]
    r = 0
    for column in range(len(rows[0]) if rows else 0):
        pivot = next((i for i in range(r, len(rows)) if rows[i][column]), None)
        if pivot is None:
            continue
        rows[r], rows[pivot] = rows[pivot], rows[r]
        for i in range(len(rows)):
            if i != r and rows[i][column]:
                rows[i] = [a ^ b for a, b in zip(rows[i], rows[r])]
        r += 1
    return r


def main():
    cfg, function, lines = build()
    edge_index = {edge: i for i, edge in enumerate(cfg.edges)}
    paths = all_paths(cfg)
    vectors = []
    for _, edges in paths:
        vector = [0] * len(cfg.edges)
        for edge in edges:
            vector[edge_index[edge]] = 1
        vectors.append(vector)

    decisions = count_decisions(function)
    n_nodes = len(cfg.nodes)
    n_edges = len(cfg.edges)
    vg = n_edges - n_nodes + 2

    # 贪心选取独立路径基：按路径长度从短到长，每条新路径的边向量必须使秩增加，
    # 这样得到的基路径最短、最易读。
    order = sorted(range(len(vectors)), key=lambda i: (len(paths[i][1]), i))
    basis = []
    current = []
    for index in order:
        if rank(current + [vectors[index]]) > rank(current):
            basis.append(index)
            current.append(vectors[index])

    names = {"if": "if", "except": "except", "ifexp": "IfExp", "boolop": "BoolOp"}
    summary = {}
    for kind, _ in decisions:
        summary[kind] = summary.get(kind, 0) + 1

    print("函数：%s（%s 第 %d-%d 行）" % (FUNCTION, SOURCE.name, function.lineno, function.end_lineno))
    print("节点数 N = %d，边数 E = %d" % (n_nodes, n_edges))
    print("判定统计：", ", ".join("%s=%d" % (names[k], v) for k, v in summary.items()),
          "总计 P =", len(decisions))
    print("V(G) = E - N + 2 = %d - %d + 2 = %d" % (n_edges, n_nodes, vg))
    print("V(G) = P + 1    = %d + 1 = %d" % (len(decisions), len(decisions) + 1))
    print("枚举到的全部入口-出口路径数 = %d" % len(paths))
    print("独立路径基大小（边向量矩阵的秩）= %d" % rank(vectors))
    print("贪心选出的基路径数 = %d" % len(basis))
    assert vg == len(decisions) + 1 == rank(vectors) == len(basis)
    print("三种口径一致：V(G) = %d" % vg)

    out = Path(__file__).resolve().parent
    with (out / "cfg_nodes.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["node_id", "source_line", "node_type", "code", "meaning"])
        for node in cfg.nodes:
            writer.writerow([node["id"], node["line"] or "", "entry" if node["id"] == 1
                             else ("exit" if node["id"] == EXIT else "statement"),
                             snippet(lines, node), node["label"]])
    with (out / "cfg_edges.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["edge_id", "from_node", "to_node", "edge_type"])
        for index, (u, v) in enumerate(cfg.edges, 1):
            kind = "ret/raise" if v == EXIT else "normal"
            writer.writerow([index, u, v, kind])
    with (out / "independent_paths.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["path_id", "node_sequence", "edge_count", "edge_vector"])
        for order, index in enumerate(basis, 1):
            nodes, edges = paths[index]
            writer.writerow(["P%d" % order, " -> ".join(str(n) for n in nodes), len(edges),
                             "".join(str(vectors[index][edge_index[e]]) for e in cfg.edges)])
    return 0


if __name__ == "__main__":
    sys.exit(main())
