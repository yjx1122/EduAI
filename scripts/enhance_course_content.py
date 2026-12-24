# -*- coding: utf-8 -*-
"""补充重点课程的示例代码与知识点表格（增量、可重复执行）。

只处理满足以下条件的章节：
1. 属于六门重点课程（Python、数据结构、操作系统、数据库、软件工程、深度学习）。
2. 内容仍是演示数据生成的原始结构（以「## 学习目标」开头且包含「## 本节小结」）。
3. 尚未包含代码块或表格，避免重复插入。

教师后来编辑过的真实章节会被跳过，章节 ID 永不改变，历史学习进度不受影响。
"""

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR / "backend"))

from app.core.database import SessionLocal  # noqa: E402
from app.models.course import Chapter, Course  # noqa: E402

FOCUS_COURSES = {
    "Python程序设计",
    "数据结构与算法",
    "计算机操作系统",
    "数据库系统原理",
    "软件工程",
    "深度学习基础",
}

# 章节 ID -> (代码段落, 表格段落)
ENHANCEMENTS = {
    # ---------------- Python ----------------
    1: (
        "```python\n# hello.py\nname = input('你的名字：')\nprint(f'你好，{name}！欢迎学习 Python')\n```",
        "| 工具 | 用途 |\n| --- | --- |\n| Python 解释器 | 运行 `.py` 脚本 |\n| pip | 安装第三方包 |\n| VS Code / PyCharm | 代码编辑与调试 |",
    ),
    2: (
        "```python\nage = 20            # int\nheight = 1.75       # float\nname = '林同学'      # str\nis_student = True  # bool\n\nprint(type(age), age + 1)\nprint(name * 2, height / 2)\n```",
        "| 类型 | 示例 | 说明 |\n| --- | --- | --- |\n| int | `42` | 整数 |\n| float | `3.14` | 浮点数 |\n| str | `'abc'` | 字符串 |\n| bool | `True` | 布尔值 |",
    ),
    3: (
        "```python\nscore = 86\nif score >= 90:\n    level = '优秀'\nelif score >= 60:\n    level = '及格'\nelse:\n    level = '不及格'\n\nfor i in range(1, 4):\n    print(i, level)\n```",
        "| 运算符 | 含义 |\n| --- | --- |\n| `==` | 等于 |\n| `!=` | 不等于 |\n| `and` / `or` | 逻辑与 / 或 |",
    ),
    4: (
        "```python\ndef average(numbers):\n    \"\"\"计算平均值，空列表返回 0。\"\"\"\n    if not numbers:\n        return 0\n    return sum(numbers) / len(numbers)\n\nprint(average([80, 92, 75]))\n```",
        "| 概念 | 说明 |\n| --- | --- |\n| 参数 | 函数接收的输入 |\n| 返回值 | `return` 输出结果 |\n| 模块 | 一个 `.py` 文件就是一个模块 |",
    ),
    5: (
        "```python\nstudent = {'name': '林同学', 'scores': [88, 92, 79]}\nstudent['scores'].append(95)\nprint(student['name'], sum(student['scores']) / len(student['scores']))\n```",
        "| 容器 | 是否可变 | 典型场景 |\n| --- | --- | --- |\n| list | 可变 | 有序集合 |\n| tuple | 不可变 | 固定记录 |\n| dict | 可变 | 键值映射 |",
    ),
    6: (
        "```python\ntry:\n    with open('notes.txt', 'w', encoding='utf-8') as f:\n        f.write('第一行内容\\n')\n    with open('notes.txt', encoding='utf-8') as f:\n        print(f.read())\nexcept OSError as exc:\n    print('文件操作失败：', exc)\n```",
        "| 异常 | 常见原因 |\n| --- | --- |\n| `FileNotFoundError` | 文件不存在 |\n| `ValueError` | 类型正确但值不合法 |\n| `KeyError` | 字典键不存在 |",
    ),
    7: (
        "```python\nclass Course:\n    def __init__(self, title, chapters=0):\n        self.title = title\n        self.chapters = chapters\n\n    def progress(self, done):\n        return round(done / self.chapters * 100) if self.chapters else 0\n\nc = Course('Python程序设计', chapters=7)\nprint(c.progress(3))\n```",
        "| 概念 | 说明 |\n| --- | --- |\n| 类 | 描述一类对象的模板 |\n| 实例 | 由类创建的具体对象 |\n| 方法 | 定义在类中的函数 |",
    ),
    # ---------------- 数据结构 ----------------
    8: (
        "```python\ndef find_max(items):\n    best = items[0]\n    for value in items:\n        if value > best:\n            best = value\n    return best\n\n# 时间复杂度 O(n)，额外空间 O(1)\n```",
        "| 复杂度 | 记号 | 例子 |\n| --- | --- | --- |\n| 常数 | O(1) | 数组下标访问 |\n| 线性 | O(n) | 顺序查找 |\n| 对数 | O(log n) | 二分查找 |\n| 平方 | O(n²) | 冒泡排序 |",
    ),
    9: (
        "```python\nstack = []\nstack.append('a')\nstack.append('b')\nprint(stack.pop())  # 后进先出：b\n\nfrom collections import deque\nqueue = deque([1, 2, 3])\nqueue.append(4)\nprint(queue.popleft())  # 先进先出：1\n```",
        "| 结构 | 规则 | 典型应用 |\n| --- | --- | --- |\n| 栈 | 后进先出 | 函数调用、撤销 |\n| 队列 | 先进先出 | 任务调度、BFS |",
    ),
    10: (
        "```python\nclass Node:\n    def __init__(self, value):\n        self.value = value\n        self.next = None\n\nhead = Node(1)\nhead.next = Node(2)\ncur = head\nwhile cur:\n    print(cur.value)\n    cur = cur.next\n```",
        "| 操作 | 顺序表 | 链表 |\n| --- | --- | --- |\n| 随机访问 | O(1) | O(n) |\n| 头部插入 | O(n) | O(1) |\n| 内存 | 连续 | 分散 |",
    ),
    11: (
        "```python\nclass TreeNode:\n    def __init__(self, value):\n        self.value = value\n        self.left = None\n        self.right = None\n\ndef inorder(node):\n    if node is None:\n        return []\n    return inorder(node.left) + [node.value] + inorder(node.right)\n```",
        "| 遍历 | 顺序 | 用途 |\n| --- | --- | --- |\n| 前序 | 根-左-右 | 复制树 |\n| 中序 | 左-根-右 | 二叉搜索树有序输出 |\n| 后序 | 左-右-根 | 释放节点 |",
    ),
    12: (
        "```python\ngraph = {'A': ['B', 'C'], 'B': ['D'], 'C': ['D'], 'D': []}\n\ndef bfs(start):\n    seen, order, queue = {start}, [start], [start]\n    while queue:\n        node = queue.pop(0)\n        for nxt in graph[node]:\n            if nxt not in seen:\n                seen.add(nxt)\n                order.append(nxt)\n                queue.append(nxt)\n    return order\n\nprint(bfs('A'))\n```",
        "| 表示法 | 空间 | 适用 |\n| --- | --- | --- |\n| 邻接矩阵 | O(n²) | 稠密图 |\n| 邻接表 | O(n+m) | 稀疏图 |",
    ),
    13: (
        "```python\ndef merge_sort(items):\n    if len(items) <= 1:\n        return items\n    mid = len(items) // 2\n    left, right = merge_sort(items[:mid]), merge_sort(items[mid:])\n    merged, i, j = [], 0, 0\n    while i < len(left) and j < len(right):\n        if left[i] <= right[j]:\n            merged.append(left[i]); i += 1\n        else:\n            merged.append(right[j]); j += 1\n    return merged + left[i:] + right[j:]\n```",
        "| 算法 | 平均 | 最坏 | 稳定 |\n| --- | --- | --- | --- |\n| 冒泡 | O(n²) | O(n²) | 是 |\n| 归并 | O(n log n) | O(n log n) | 是 |\n| 快速 | O(n log n) | O(n²) | 否 |",
    ),
    14: (
        "```python\nphone = {'林同学': '13800000001', '陈老师': '13800000002'}\nprint(phone.get('林同学', '无记录'))\n\ndef binary_search(arr, target):\n    lo, hi = 0, len(arr) - 1\n    while lo <= hi:\n        mid = (lo + hi) // 2\n        if arr[mid] == target:\n            return mid\n        if arr[mid] < target:\n            lo = mid + 1\n        else:\n            hi = mid - 1\n    return -1\n```",
        "| 查找 | 前提 | 复杂度 |\n| --- | --- | --- |\n| 顺序查找 | 无 | O(n) |\n| 二分查找 | 有序 | O(log n) |\n| 哈希表 | 哈希函数 | 平均 O(1) |",
    ),
    # ---------------- 操作系统 ----------------
    15: (
        "```bash\n# 查看内核与系统信息\nuname -a\ncat /etc/os-release\n```",
        "| 组件 | 职责 |\n| --- | --- |\n| 进程管理 | 创建、调度、回收进程 |\n| 内存管理 | 分配与保护地址空间 |\n| 文件系统 | 组织持久化数据 |\n| 设备驱动 | 屏蔽硬件差异 |",
    ),
    16: (
        "```python\nimport threading\n\ndef worker(name):\n    print(f'{name} 正在运行')\n\nt = threading.Thread(target=worker, args=('线程A',))\nt.start(); t.join()\n```",
        "| 对比 | 进程 | 线程 |\n| --- | --- | --- |\n| 地址空间 | 独立 | 共享 |\n| 开销 | 大 | 小 |\n| 通信 | IPC | 共享内存 |\n| 崩溃影响 | 相互隔离 | 可能导致整个进程崩溃 |",
    ),
    17: (
        "```python\n# 先来先服务（FCFS）的等待时间示例\nbursts = [8, 4, 9, 5]\nwaiting, elapsed = [], 0\nfor b in bursts:\n    waiting.append(elapsed)\n    elapsed += b\nprint('平均等待时间：', sum(waiting) / len(waiting))\n```",
        "| 算法 | 特点 | 缺点 |\n| --- | --- | --- |\n| FCFS | 简单公平 | 长作业拖慢短作业 |\n| SJF | 平均等待最短 | 可能饿死长作业 |\n| 时间片轮转 | 响应快 | 时间片大小敏感 |",
    ),
    18: (
        "```python\nimport threading\nlock = threading.Lock()\nbalance = 100\n\ndef transfer(amount):\n    global balance\n    with lock:\n        balance += amount\n```",
        "| 死锁条件 | 说明 |\n| --- | --- |\n| 互斥 | 资源一次只能被一个进程使用 |\n| 占有并等待 | 持有资源同时申请其他资源 |\n| 不可剥夺 | 资源只能主动释放 |\n| 循环等待 | 形成资源等待环 |",
    ),
    19: (
        "```text\n进程页表示例：\n虚拟页号 -> 物理页框\n0 -> 12\n1 -> 5\n2 -> 9\n```",
        "| 概念 | 说明 |\n| --- | --- |\n| 分页 | 固定大小页块 |\n| 分段 | 按逻辑单元划分 |\n| 外部碎片 | 空闲块过小无法利用 |\n| 内部碎片 | 分配块内部未使用空间 |",
    ),
    20: (
        "```python\ndef fifo_evict(pages, frames):\n    memory, queue, faults = [], [], 0\n    for p in pages:\n        if p not in memory:\n            faults += 1\n            if len(memory) == frames:\n                memory.remove(queue.pop(0))\n            memory.append(p); queue.append(p)\n    return faults\n```",
        "| 算法 | 淘汰依据 | 备注 |\n| --- | --- | --- |\n| FIFO | 最早进入 | 可能出现 Belady 异常 |\n| LRU | 最久未使用 | 效果较好 |\n| Clock | 访问位轮转 | LRU 的近似实现 |",
    ),
    21: (
        "```bash\n# 查看 inode 与磁盘使用\nls -li /etc/hosts\nstat /etc/hosts\ndf -h\n```",
        "| 概念 | 说明 |\n| --- | --- |\n| inode | 保存文件元数据 |\n| 目录项 | 文件名到 inode 的映射 |\n| 挂载 | 将文件系统接入目录树 |",
    ),
    # ---------------- 数据库 ----------------
    22: (
        "```sql\nCREATE TABLE course (\n  id INTEGER PRIMARY KEY,\n  title VARCHAR(128) NOT NULL,\n  hours INT DEFAULT 0\n);\nINSERT INTO course (title, hours) VALUES ('数据库系统原理', 32);\n```",
        "| 概念 | 说明 |\n| --- | --- |\n| 关系 | 二维表 |\n| 主键 | 唯一标识元组 |\n| 外键 | 引用其他关系的主键 |",
    ),
    23: (
        "```sql\nSELECT title, hours\nFROM course\nWHERE hours >= 30\nORDER BY hours DESC\nLIMIT 5;\n```",
        "| 子句 | 作用 |\n| --- | --- |\n| `WHERE` | 行过滤 |\n| `ORDER BY` | 排序 |\n| `LIMIT` | 限制返回行数 |",
    ),
    24: (
        "```sql\nSELECT c.title, COUNT(*) AS students\nFROM course c\nJOIN enrollment e ON e.course_id = c.id\nGROUP BY c.id\nHAVING COUNT(*) > 10;\n```",
        "| 连接 | 结果 |\n| --- | --- |\n| INNER JOIN | 仅匹配行 |\n| LEFT JOIN | 左表全部 + 匹配右表 |\n| RIGHT JOIN | 右表全部 + 匹配左表 |",
    ),
    25: (
        "```sql\nBEGIN;\nUPDATE enrollment SET status = 'completed' WHERE id = 1;\nCOMMIT; -- 出错时使用 ROLLBACK;\n```",
        "| 特性 | 含义 |\n| --- | --- |\n| 原子性 A | 全部成功或全部失败 |\n| 一致性 C | 约束始终成立 |\n| 隔离性 I | 并发事务互不干扰 |\n| 持久性 D | 提交后不丢失 |",
    ),
    26: (
        "```sql\nEXPLAIN QUERY PLAN\nSELECT * FROM learning_logs WHERE student_id = 5 ORDER BY created_at DESC;\n```",
        "| 索引类型 | 适用 |\n| --- | --- |\n| B+ 树 | 范围查询、排序 |\n| 哈希 | 等值查询 |\n| 联合索引 | 最左前缀 |",
    ),
    27: (
        "```text\n未规范化的选课表：\n学号 | 姓名 | 课程 | 教师\n规范化后：\nstudent(id, name)\ncourse(id, title, teacher_id)\nenrollment(student_id, course_id)\n```",
        "| 范式 | 要求 |\n| --- | --- |\n| 1NF | 属性原子 |\n| 2NF | 消除部分依赖 |\n| 3NF | 消除传递依赖 |",
    ),
    28: (
        "```sql\nCREATE USER 'app'@'localhost' IDENTIFIED BY 'strong-password';\nGRANT SELECT, INSERT ON eduai.* TO 'app'@'localhost';\n```",
        "| 措施 | 目的 |\n| --- | --- |\n| 最小权限 | 降低误操作与攻击面 |\n| 定期备份 | 防止数据丢失 |\n| 加密传输 | 防止窃听 |",
    ),
    # ---------------- 软件工程 ----------------
    29: (
        "```text\n需求 -> 设计 -> 编码 -> 测试 -> 部署 -> 维护\n敏捷迭代：每个 Sprint 交付可运行增量\n```",
        "| 模型 | 特点 |\n| --- | --- |\n| 瀑布 | 阶段清晰，变更成本高 |\n| 敏捷 | 快速迭代，响应变化 |\n| DevOps | 持续集成与交付 |",
    ),
    30: (
        "```text\n用例：学生选课\n参与者：学生\n前置条件：已登录且课程已发布\n主流程：打开课程 -> 点击加入 -> 系统创建选课记录\n异常：已选课 -> 提示已选过，不重复创建\n```",
        "| 要素 | 说明 |\n| --- | --- |\n| 参与者 | 与系统交互的角色 |\n| 用例 | 一个完整目标 |\n| 前置条件 | 开始前必须满足 |",
    ),
    31: (
        "```python\n# 依赖倒置示例\nclass CourseRepository:\n    def get(self, course_id):\n        raise NotImplementedError\n\nclass Service:\n    def __init__(self, repo: CourseRepository):\n        self.repo = repo\n```",
        "| 原则 | 含义 |\n| --- | --- |\n| 单一职责 | 一个类只做一件事 |\n| 开闭原则 | 对扩展开放，对修改关闭 |\n| 依赖倒置 | 依赖抽象而非实现 |",
    ),
    32: (
        "```text\n类图示例：\nCourse <|-- Chapter      （组合）\nUser <|-- Student        （继承）\nEnrollment *-- Course    （关联）\n```",
        "| 图 | 用途 |\n| --- | --- |\n| 用例图 | 需求范围 |\n| 类图 | 静态结构 |\n| 时序图 | 交互顺序 |",
    ),
    33: (
        "```python\nimport pytest\n\ndef test_average_empty():\n    assert average([]) == 0\n\ndef test_average_values():\n    assert average([2, 4]) == 3\n```",
        "| 层次 | 说明 |\n| --- | --- |\n| 单元测试 | 函数级 |\n| 集成测试 | 模块协作 |\n| 端到端测试 | 用户流程 |",
    ),
    34: (
        "```bash\ngit checkout -b feature/enroll\ngit add .\ngit commit -m \"feat: 支持学生选课\"\ngit push -u origin feature/enroll\n```",
        "| 概念 | 说明 |\n| --- | --- |\n| 分支 | 隔离并行开发 |\n| Pull Request | 代码评审与合并 |\n| 冲突 | 同一行被不同修改 |",
    ),
    35: (
        "```text\n里程碑：\nM1 基础工程（2 周）\nM2 课程学习闭环（2 周）\nM3 测试与交付（1 周）\n```",
        "| 指标 | 含义 |\n| --- | --- |\n| 缺陷密度 | 每千行代码缺陷数 |\n| 覆盖率 | 被测试执行的比例 |\n| 燃尽图 | 剩余工作量趋势 |",
    ),
    # ---------------- 深度学习 ----------------
    43: (
        "```python\nimport numpy as np\n\ndef step(x):\n    return 1 if x >= 0 else 0\n\nw, b = np.array([0.5, -0.2]), 0.1\nx = np.array([1.0, 2.0])\nprint(step(float(w @ x + b)))\n```",
        "| 概念 | 说明 |\n| --- | --- |\n| 神经元 | 加权求和 + 激活 |\n| 权重 | 可学习参数 |\n| 偏置 | 平移决策边界 |",
    ),
    44: (
        "```python\nimport torch\n\nx = torch.tensor(2.0, requires_grad=True)\ny = x ** 2 + 3 * x\ny.backward()\nprint(x.grad)  # 2x + 3 = 7\n```",
        "| 概念 | 说明 |\n| --- | --- |\n| 前向传播 | 计算输出 |\n| 损失 | 输出与目标的差距 |\n| 反向传播 | 链式法则求梯度 |",
    ),
    45: (
        "```python\nimport torch\nimport torch.nn.functional as F\n\nlogits = torch.tensor([[2.0, 0.5, -1.0]])\ntarget = torch.tensor([0])\nprint(F.cross_entropy(logits, target))\n```",
        "| 激活/损失 | 场景 |\n| --- | --- |\n| ReLU | 隐藏层 |\n| Sigmoid | 二分类概率 |\n| Softmax + 交叉熵 | 多分类 |\n| MSE | 回归 |",
    ),
    46: (
        "```python\nimport torch.nn as nn\n\nconv = nn.Conv2d(in_channels=1, out_channels=8, kernel_size=3, padding=1)\nprint(conv)\n```",
        "| 组件 | 作用 |\n| --- | --- |\n| 卷积层 | 提取局部特征 |\n| 池化层 | 降低空间尺寸 |\n| 全连接层 | 输出分类 |",
    ),
    47: (
        "```python\nimport torch.nn as nn\n\nrnn = nn.LSTM(input_size=16, hidden_size=32, batch_first=True)\n```",
        "| 模型 | 特点 |\n| --- | --- |\n| RNN | 简单但梯度易消失 |\n| LSTM | 门控记忆长期依赖 |\n| GRU | 参数更少的门控结构 |",
    ),
    48: (
        "```python\noptimizer = torch.optim.Adam(model.parameters(), lr=1e-3)\n# Dropout、权重衰减、早停都是常见的正则化手段\n```",
        "| 技术 | 目的 |\n| --- | --- |\n| Dropout | 减少过拟合 |\n| 权重衰减 | 限制参数大小 |\n| 早停 | 防止训练过度 |\n| 学习率调度 | 后期更稳定 |",
    ),
    49: (
        "```python\nimport torch\n\nmodel = torch.nn.Linear(4, 2)\noptimizer = torch.optim.SGD(model.parameters(), lr=0.1)\nloss_fn = torch.nn.CrossEntropyLoss()\n\nfor epoch in range(3):\n    optimizer.zero_grad()\n    out = model(torch.randn(8, 4))\n    loss = loss_fn(out, torch.randint(0, 2, (8,)))\n    loss.backward()\n    optimizer.step()\n    print(epoch, round(loss.item(), 4))\n```",
        "| 指标 | 用途 |\n| --- | --- |\n| 准确率 | 分类正确比例 |\n| 精确率/召回率 | 关注某一类时的权衡 |\n| F1 | 精确率与召回率的调和平均 |",
    ),
}


def is_original_demo_content(content: str) -> bool:
    return (
        content.startswith("## 学习目标")
        and "## 本节小结" in content
        and "```" not in content
        and "| --- |" not in content
    )


def main() -> None:
    db = SessionLocal()
    updated, skipped = 0, 0
    try:
        rows = db.query(Chapter, Course).join(Course, Course.id == Chapter.course_id).all()
        for chapter, course in rows:
            if course.title not in FOCUS_COURSES or chapter.id not in ENHANCEMENTS:
                continue
            content = chapter.content or ""
            if not is_original_demo_content(content):
                skipped += 1
                continue
            code_block, table = ENHANCEMENTS[chapter.id]
            marker = "## 动手实践"
            extra = "\n### 示例代码\n\n%s\n\n### 知识点速查\n\n%s\n\n" % (code_block, table)
            if marker in content:
                content = content.replace(marker, extra + marker, 1)
            else:
                content = content + "\n" + extra
            chapter.content = content
            updated += 1
        db.commit()
    finally:
        db.close()
    print("增强章节：%d，跳过（已被编辑或已增强）：%d" % (updated, skipped))


if __name__ == "__main__":
    main()
