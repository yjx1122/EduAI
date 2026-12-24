# Phase 04 测试结果

## 1. 后端回归（Phase 03C 基线 192 passed）

```
Running 192 items in this shard
192 passed  (exit code 0)
```

数据库：项目原业务库 `data/eduai.db`（未修改）。

## 2. ML 回归（基线 55 passed）

```
Running 55 items in this shard
55 passed in 9.25s
```

## 3. 前端

| 检查 | 命令 | 结果 |
| --- | --- | --- |
| TypeScript | `npm run typecheck`（vue-tsc --noEmit） | PASS |
| 生产构建 | `npm run build`（vue-tsc + vite build） | PASS（14.02s） |

> 系统 Node 为 v16，低于 Vite 6 要求；构建使用环境中编辑器自带的 Node 22 二进制，
> 未修改系统 Node。

## 4. 六条业务闭环（真实 HTTP）

`python scripts/verify_phase04_closures.py --base http://127.0.0.1:8011/api/v1`
运行在业务数据库副本上，结果：**26 passed, 0 failed**。

| 闭环 | 关键结果 |
| --- | --- |
| A 教学管理 | 教师建课/3 章节/发布 → 学生选课 → 12 条学习事件计入 1080 秒 → 重复 event_id 幂等 → 进度 67% → 教师学情可见 |
| B 作业管理 | 发布作业 → 学生提交 → 教师批改 92 分 → 学生查看评语 → 已批改重交被拒（409） |
| C 深度学习推荐 | 推荐真实返回、已选课程被排除；新用户如实降级；演示学生走 NeuMF 个性化 |
| D 深度学习预测 | 六维特征来自业务库，返回等级「优」和四类概率；学习计划可生成 |
| E 正式成绩 | 88/91 → 后端总评 89.8（Decimal）→ 发布 → 学生可见 → 预测转为 `official_grade_published` |
| F 系统权限 | 学生访问教师接口 403；他人课程 403；他人提交 404；教师访问管理员接口 403；禁用后旧令牌失效 |

## 5. 真实浏览器验证（Playwright + Chromium）

`python scripts/phase04_browser_check.py`，结果：**23 passed, 0 failed, 0 console errors**。

覆盖登录页与三种角色的 17 个列表/详情页面、在线学习计时、教师学情/章节编辑/作业批改、
学生越权访问拦截。截图见 `docs/screenshots/phase04/`。

## 6. 模型完整性

`sha256sum` 于本轮开始前后对比 `ml/artifacts/` 下 NeuMF、MLP 权重与配置：完全一致。
