# -*- coding: utf-8 -*-
"""打包前的自检：代码片段一致性、CSV 可解析、UTF-8、敏感信息、图片有效性。

逐项输出 PASS / FAIL，任一 FAIL 时退出码为 1。
用法：python check_materials.py（在 docs/report_materials 目录下）
"""

import csv
import io
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]

failures = []


def check(name, ok, detail=""):
    print("%-4s %-58s %s" % ("PASS" if ok else "FAIL", name, detail))
    if not ok:
        failures.append(name)


def md_snippets():
    """解析 representative_code.md 中所有 '原始文件：path，第 a-b 行' + 代码块。"""
    text = (HERE / "02_source_code" / "representative_code.md").read_text(encoding="utf-8")
    pattern = re.compile(r"原始文件：`([^`]+)`，第 (\d+)-(\d+) 行\s*```python\n(.*?)```", re.S)
    return pattern.findall(text)


def main():
    # 1. 代码片段与真实源码逐字一致
    total = 0
    for path, start, end, code in md_snippets():
        source = (PROJECT / path).read_text(encoding="utf-8").splitlines()
        expected = "\n".join(source[int(start) - 1:int(end)])
        total += 1
        check("代码片段 %s:%s-%s" % (path, start, end),
              expected.rstrip() == code.rstrip(),
              "一致" if expected.rstrip() == code.rstrip() else "不一致")
    check("代码片段总数 >= 18", total >= 18, "共 %d 段" % total)

    # 2. 所有 CSV 可以正常解析
    for csv_file in sorted(HERE.rglob("*.csv")):
        try:
            with csv_file.open(encoding="utf-8", newline="") as f:
                rows = list(csv.reader(f))
            check("CSV 可解析 %s" % csv_file.relative_to(HERE),
                  len(rows) > 1 and all(len(r) == len(rows[0]) for r in rows),
                  "%d 行 x %d 列" % (len(rows), len(rows[0])))
        except Exception as error:
            check("CSV 可解析 %s" % csv_file.relative_to(HERE), False, str(error))

    # 3. 所有 JSON 可以正常解析
    for json_file in sorted(HERE.rglob("*.json")):
        try:
            json.loads(json_file.read_text(encoding="utf-8"))
            check("JSON 可解析 %s" % json_file.relative_to(HERE), True)
        except Exception as error:
            check("JSON 可解析 %s" % json_file.relative_to(HERE), False, str(error))

    # 4. Markdown / Python / CSV 均为 UTF-8
    for file in sorted(HERE.rglob("*")):
        if file.suffix in (".md", ".py", ".csv", ".json", ".txt", ".mmd") and file.is_file():
            try:
                file.read_text(encoding="utf-8")
                ok = True
            except UnicodeDecodeError:
                ok = False
            check("UTF-8 %s" % file.relative_to(HERE), ok)

    # 5. 敏感信息扫描
    patterns = [
        (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "私钥"),
        (re.compile(r"eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}\."), "JWT"),
        (re.compile(r"\$argon2id\$"), "argon2 密码哈希"),
        (re.compile("EduAI" + "@" + "1" + "23"), "演示明文密码"),
        (re.compile(r"(?i)(password|secret|api[_-]?key)\s*[:=]\s*['\"][^'\"]{8,}['\"]"), "疑似密钥赋值"),
    ]
    hits = []
    for file in sorted(HERE.rglob("*")):
        if not file.is_file() or file.suffix in (".png", ".svg", ".zip", ".coverage_whitebox"):
            continue
        text = file.read_text(encoding="utf-8", errors="ignore")
        for pattern, label in patterns:
            for match in pattern.finditer(text):
                line = text[:match.start()].count("\n") + 1
                hits.append("%s:%d %s" % (file.relative_to(HERE), line, label))
    check("无真实密码/JWT/私钥", not hits, "; ".join(hits[:5]))

    # 6. 图片有效且为 PNG
    from PIL import Image

    for image in sorted(HERE.rglob("*.png")):
        try:
            with Image.open(image) as im:
                im.verify()
            with Image.open(image) as im:
                dpi = im.info.get("dpi")
                check("PNG 有效 %s" % image.relative_to(HERE), True,
                      "%dx%d dpi=%s" % (im.size[0], im.size[1],
                                       "%.0f" % dpi[0] if dpi else "默认"))
        except Exception as error:
            check("PNG 有效 %s" % image.relative_to(HERE), False, str(error))

    # 7. 独立路径与用例对应关系
    with (HERE / "03_white_box" / "path_coverage.csv").open(encoding="utf-8") as f:
        paths = list(csv.DictReader(f))
    with (HERE / "03_white_box" / "independent_paths.csv").open(encoding="utf-8") as f:
        independent = list(csv.DictReader(f))
    check("独立路径表与路径覆盖表一一对应",
          [p["path_id"] for p in paths] == [p["path_id"] for p in independent],
          "%d 条路径，其中已覆盖 %d 条" % (len(paths), sum(p["covered"] == "YES" for p in paths)))

    # 8. 等价类与黑盒用例能够对应
    with (HERE / "04_black_box" / "equivalence_classes.csv").open(encoding="utf-8") as f:
        classes = {row["valid_class_id"] for row in csv.DictReader(f)} | {
            row["invalid_class_id"] for row in csv.DictReader(open(
                HERE / "04_black_box" / "equivalence_classes.csv", encoding="utf-8"))}
    with (HERE / "04_black_box" / "black_box_cases.csv").open(encoding="utf-8") as f:
        cases = list(csv.DictReader(f))
    referenced = set()
    for case in cases:
        referenced |= {x.strip() for x in case["equivalence_id"].split(",")}
    known = {c.split(" ")[0] for c in classes if c}
    unmapped = {r for r in referenced if not any(r.startswith(k) for k in known)}
    check("黑盒用例引用的等价类都已定义", not unmapped, "未定义：%s" % sorted(unmapped))

    # 9. 模型指标与原始结果一致
    mlp = json.loads((HERE / "05_model_results" / "mlp_experiments_v2.json").read_text(encoding="utf-8"))
    d2 = mlp["experiments"]["D2"]["test"]
    with (HERE / "05_model_results" / "algorithm_comparison.csv").open(encoding="utf-8") as f:
        rows = {r["model"]: r for r in csv.DictReader(f)}
    check("D2 测试 Macro-F1 与原始 JSON 一致",
          abs(float(rows["D2（部署）"]["macro_f1"]) - d2["macro_f1"]) < 1e-9,
          "CSV %s vs JSON %s" % (rows["D2（部署）"]["macro_f1"], d2["macro_f1"]))
    summary = mlp["multi_seed"]["summary"]["macro_f1"]
    with (HERE / "05_model_results" / "multi_seed_summary.csv").open(encoding="utf-8") as f:
        seeds = {r["metric"]: r for r in csv.DictReader(f)}
    check("多种子 Macro-F1 均值/标准差一致",
          abs(float(seeds["macro_f1"]["mean"]) - summary["mean"]) < 1e-9
          and abs(float(seeds["macro_f1"]["std"]) - summary["std"]) < 1e-9,
          "%s ± %s" % (summary["mean"], summary["std"]))

    print()
    if failures:
        print("FAILED: %d 项" % len(failures))
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
