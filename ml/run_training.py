"""一键训练入口：生成数据 -> 特征工程 -> 训练 NCF -> 训练 MLP -> 绘图。

用法（在项目根目录）：
    python -m ml.run_training
    python -m ml.run_training --steps data ncf
"""

import argparse
import subprocess
import sys
import time
from pathlib import Path

STEPS = ("data", "ncf", "mlp", "figures")
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def run(module: str) -> None:
    print("\n=== %s ===" % module, flush=True)
    started = time.time()
    subprocess.run([sys.executable, "-m", module], cwd=str(PROJECT_ROOT), check=True)
    print("=== %s done in %.1fs ===" % (module, time.time() - started), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="EduAI 深度学习模块训练流水线")
    parser.add_argument("--steps", nargs="*", default=list(STEPS), choices=STEPS)
    args = parser.parse_args()
    steps = set(args.steps)
    if "data" in steps:
        run("ml.data.generate_demo_data")
        run("ml.data.prepare_dataset")
    if "ncf" in steps:
        run("ml.training.train_ncf")
    if "mlp" in steps:
        run("ml.training.train_mlp")
    if "figures" in steps:
        run("ml.training.plot_results")


if __name__ == "__main__":
    main()
