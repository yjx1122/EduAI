# -*- coding: utf-8 -*-
"""生成前端本地 SVG 资源（课程封面、用户头像、插画）。

数据库中的 course.cover / user.avatar 字段引用 /assets/... 路径，
本脚本按相同路径幂等生成简洁的本地矢量资源，不依赖外部图片。
"""

from pathlib import Path

FRONTEND = Path(__file__).resolve().parents[1] / "frontend" / "public" / "assets"

COVERS = {
    "python": ("Python", "#2563eb", "#0ea5e9", "Py"),
    "algorithms": ("数据结构与算法", "#7c3aed", "#a855f7", "Al"),
    "os": ("操作系统", "#0f766e", "#14b8a6", "OS"),
    "database": ("数据库原理", "#b45309", "#f59e0b", "DB"),
    "software-engineering": ("软件工程", "#be123c", "#f43f5e", "SE"),
    "network": ("计算机网络", "#1d4ed8", "#38bdf8", "Net"),
    "deep-learning": ("深度学习", "#4c1d95", "#8b5cf6", "DL"),
    "machine-learning": ("机器学习", "#065f46", "#10b981", "ML"),
    "vue": ("Vue 前端开发", "#047857", "#34d399", "Vue"),
    "java": ("Java 程序设计", "#9a3412", "#fb923c", "Jv"),
    "data-viz": ("数据分析与可视化", "#155e75", "#22d3ee", "Viz"),
    "linux": ("Linux 系统", "#334155", "#64748b", "Lx"),
}

AVATARS = {
    "admin": ("管", "#1e293b", "#475569"),
    "teacher-chen": ("陈", "#1d4ed8", "#60a5fa"),
    "teacher-wang": ("王", "#7c3aed", "#c4b5fd"),
    "teacher-li": ("李", "#0f766e", "#5eead4"),
    "student": ("林", "#b45309", "#fcd34d"),
    "student-2": ("周", "#be123c", "#fda4af"),
    "student-3": ("吴", "#065f46", "#6ee7b7"),
}


def cover_svg(title: str, c1: str, c2: str, mark: str) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="640" height="360" viewBox="0 0 640 360">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{c1}"/>
      <stop offset="1" stop-color="{c2}"/>
    </linearGradient>
  </defs>
  <rect width="640" height="360" fill="url(#g)"/>
  <circle cx="560" cy="70" r="120" fill="#ffffff" opacity="0.08"/>
  <circle cx="90" cy="320" r="90" fill="#ffffff" opacity="0.10"/>
  <text x="48" y="190" font-family="Segoe UI, PingFang SC, sans-serif" font-size="72" font-weight="700" fill="#ffffff" opacity="0.92">{mark}</text>
  <text x="48" y="250" font-family="Segoe UI, PingFang SC, sans-serif" font-size="30" font-weight="600" fill="#ffffff">{title}</text>
  <text x="48" y="288" font-family="Segoe UI, PingFang SC, sans-serif" font-size="16" fill="#ffffff" opacity="0.75">EduAI 在线课程</text>
</svg>
"""


def avatar_svg(initial: str, c1: str, c2: str) -> str:
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">
  <defs>
    <linearGradient id="a" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{c1}"/>
      <stop offset="1" stop-color="{c2}"/>
    </linearGradient>
  </defs>
  <circle cx="64" cy="64" r="64" fill="url(#a)"/>
  <text x="64" y="80" text-anchor="middle" font-family="PingFang SC, Microsoft YaHei, sans-serif" font-size="48" font-weight="600" fill="#ffffff">{initial}</text>
</svg>
"""


ILLUSTRATIONS = {
    "learning.svg": """<svg xmlns="http://www.w3.org/2000/svg" width="320" height="200" viewBox="0 0 320 200">
  <rect width="320" height="200" rx="16" fill="#eef2ff"/>
  <rect x="60" y="100" width="40" height="60" rx="6" fill="#93c5fd"/>
  <rect x="120" y="70" width="40" height="90" rx="6" fill="#60a5fa"/>
  <rect x="180" y="40" width="40" height="120" rx="6" fill="#2563eb"/>
  <path d="M60 90 L100 70 L140 55 L200 30 L260 20" stroke="#1e3a8a" stroke-width="4" fill="none" stroke-linecap="round"/>
</svg>
""",
    "empty.svg": """<svg xmlns="http://www.w3.org/2000/svg" width="240" height="160" viewBox="0 0 240 160">
  <rect x="40" y="40" width="160" height="90" rx="12" fill="#f1f5f9" stroke="#cbd5e1" stroke-dasharray="6 6"/>
  <line x1="70" y1="70" x2="170" y2="70" stroke="#cbd5e1" stroke-width="6" stroke-linecap="round"/>
  <line x1="70" y1="95" x2="140" y2="95" stroke="#cbd5e1" stroke-width="6" stroke-linecap="round"/>
</svg>
""",
}


def main() -> None:
    for name, (title, c1, c2, mark) in COVERS.items():
        target = FRONTEND / "covers" / f"{name}.svg"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(cover_svg(title, c1, c2, mark), encoding="utf-8")
    for name, (initial, c1, c2) in AVATARS.items():
        target = FRONTEND / "avatars" / f"{name}.svg"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(avatar_svg(initial, c1, c2), encoding="utf-8")
    for name, content in ILLUSTRATIONS.items():
        target = FRONTEND / "illustrations" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    print("generated", len(COVERS), "covers,", len(AVATARS), "avatars,", len(ILLUSTRATIONS), "illustrations")


if __name__ == "__main__":
    main()
