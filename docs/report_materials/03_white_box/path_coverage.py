# -*- coding: utf-8 -*-
"""用真实 pytest 运行产生的分支弧数据，逐条验证基本独立路径是否被实际执行。

数据来源：coverage.py 以 --cov-context=test 记录每个测试执行到的 (语句, 分支) 弧。
判定规则：一条基本路径被视为“已实际覆盖”，当且仅当该路径上的每一条弧
都在某个测试的实测弧集合中出现。

口径说明：
- coverage 以“行”为单位记录弧，同一行的多个节点会被合并，因此先把路径节点序列
  映射为行序列并去除连续重复，再取相邻行对作为所需弧。
- 函数入口弧记为 (-<函数起始行>, 第一行)，退出弧记为 (<最后一行>, -<函数起始行>)，
  这是 coverage.py 对函数进出边的表示约定。

用法：先运行 tests_runner.sh 生成 /tmp/whitebox.coverage，再运行本脚本。
"""

import csv
from pathlib import Path

import coverage

HERE = Path(__file__).resolve().parent
COVERAGE_FILE = "/tmp/whitebox.coverage"


def load_arcs():
    cov = coverage.Coverage(data_file=COVERAGE_FILE)
    cov.load()
    data = cov.get_data()
    target = next(f for f in data.measured_files() if f.endswith("submission_service.py"))
    arcs_by_context = {}
    for context in data.measured_contexts():
        data.set_query_context(context)
        arcs_by_context[context] = set(data.arcs(target) or [])
    return arcs_by_context


def path_arcs(node_sequence, nodes, entry_line):
    lines = [nodes[n]["line"] for n in node_sequence if nodes[n]["line"] is not None]
    collapsed = [lines[0]]
    for line in lines[1:]:
        if line != collapsed[-1]:
            collapsed.append(line)
    return list(zip(collapsed[:-1], collapsed[1:]))


def endpoints(arcs, entry_line):
    entry = [v for u, v in arcs if u == -entry_line]
    exit_ = [u for u, v in arcs if v == -entry_line]
    return (entry[0] if entry else None), (exit_[0] if exit_ else None)


def main():
    nodes = {}
    with (HERE / "cfg_nodes.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            nodes[int(row["node_id"])] = {
                "line": int(row["source_line"]) if row["source_line"] else None,
                "meaning": row["meaning"]}
    entry_line = nodes[1]["line"]
    paths = list(csv.DictReader((HERE / "independent_paths.csv").open(encoding="utf-8")))
    arcs_by_context = load_arcs()

    relevant = {ctx: arcs for ctx, arcs in arcs_by_context.items()
                if any(a[0] == -entry_line for a in arcs)}
    print("调用 submit_assignment 的测试上下文数：%d" % len(relevant))

    # 只有真正作为弧起点的行才是可执行语句（文档字符串、空行不会产生弧）。
    executable = {u for arcs in relevant.values() for u, _ in arcs}

    rows = []
    for row in paths:
        sequence = [int(x) for x in row["node_sequence"].split(" -> ")]
        wanted = [arc for arc in path_arcs(sequence, nodes, entry_line) if arc[0] in executable]
        exit_arc = (wanted[-1][1], -entry_line)
        matched = [ctx for ctx, arcs in relevant.items()
                   if all(arc in arcs for arc in wanted) and exit_arc in arcs]
        rows.append({
            "path_id": row["path_id"],
            "node_sequence": row["node_sequence"],
            "required_arcs": " ".join("%d->%d" % arc for arc in wanted) + " %d->EXIT" % exit_arc[0],
            "covered": "YES" if matched else "NO",
            "tests": " | ".join(sorted({c.split("|")[0].strip() for c in matched})),
        })

    with (HERE / "path_coverage.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["path_id", "node_sequence", "required_arcs",
                                              "covered", "tests"])
        writer.writeheader()
        writer.writerows(rows)
    for row in rows:
        print("%s %-3s %s" % (row["path_id"], row["covered"], row["tests"][:120]))
    print("已覆盖 %d / %d 条基本路径" % (sum(r["covered"] == "YES" for r in rows), len(rows)))


if __name__ == "__main__":
    main()
