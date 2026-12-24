# EduAI 编码规范分析

> 所有条目都附有项目中的真实代码实例（文件路径 + 行号），可逐条复核。
> 规范不是事先规定的，而是从现有源码归纳出来的实际约定。

## 1. 命名规范

### 1.1 Python

| 对象 | 规则 | 真实示例 |
| --- | --- | --- |
| 模块/文件 | 全小写 + 下划线 | `submission_service.py`、`feature_engineering.py` |
| 类 | PascalCase | `Submission`、`ScoreMLP`、`ModelManager`、`AppError` |
| 函数/变量 | 小写 + 下划线 | `submit_assignment`、`predict_course_score`、`six_dim_features` |
| 私有辅助函数 | 前置单下划线 | `_is_late`、`_serialize`、`_enrollment`、`_published_assignment` |
| 常量 | 全大写 | `MAX_CONTENT_LENGTH`、`MIN_BEHAVIOR_EVENTS`、`FEATURE_NAMES`、`HISTORY_WINDOW` |
| 数据库表 | 小写复数 | `users`、`courses`、`submissions`、`learning_logs` |
| 数据库列 | 小写蛇形 | `assignment_id`、`submitted_at`、`is_completed` |

实例（`backend/app/services/submission_service.py:26`）：

```python
MAX_CONTENT_LENGTH = 5000
```

实例（`ml/data/feature_engineering.py:16-23`）：

```python
FEATURE_NAMES = [
    "total_effective_minutes",
    "recent_7d_minutes",
    "completed_chapter_ratio",
    "active_days_14d",
    "assignment_submission_rate",
    "graded_assignment_mean_score",
]
```

### 1.2 TypeScript / Vue

| 对象 | 规则 | 真实示例 |
| --- | --- | --- |
| 接口/类型 | PascalCase，`I` 前缀 | `ApiResponse<T>`、`RecommendationItem`、`PredictionData`、`AuthUser` |
| 函数 | camelCase，动作前缀 | `fetchRecommendations`、`fetchScorePrediction` |
| store | `use` + 名称 + `Store` | `useAuthStore` |
| 常量 | 全大写 | `TOKEN_KEY`、`USER_KEY` |
| 组件文件 | PascalCase + `.vue` | `RecommendationView.vue`、`ScorePredictionView.vue` |

实例（`frontend/src/api/http.ts:25-29`）：

```typescript
export interface ApiResponse<T> {
  code: number
  message: string
  data: T
}
```

## 2. 类型注解规范

后端全部函数都带完整类型注解，且使用 SQLAlchemy 2.0 的 `Mapped[...]` 声明式类型。

实例（`backend/app/services/submission_service.py:78-79`）：

```python
def submit_assignment(db: Session, student: User, assignment_id: int, content: str,
                      now: Optional[datetime] = None) -> Dict:
```

实例（`ml/inference/predictor.py:52`）：

```python
def evaluate_conditions(features: Dict[str, Optional[float]], confidence: float) -> Dict[str, bool]:
```

实例（`backend/app/models/assessment.py:44-60`，ORM 字段用 `Mapped` 标注类型）：

```python
class Submission(Base):
    __tablename__ = "submissions"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    assignment_id: Mapped[int] = mapped_column(ForeignKey("assignments.id"), nullable=False, index=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    content: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
```

## 3. 注释与文档字符串规范

- 每个模块有模块级 docstring，说明职责和关键约束。
- 每个公开函数有 docstring；私有小函数也常有。
- 注释只解释"为什么"或非直观约束，不复述代码。
- 关键不变式在注释中显式写出（如"恰好等于截止时间视为准时"）。

实例（`backend/app/services/submission_service.py:1-11`）：

```python
"""M7 学生作业提交与教师批改。

核心规则（后端强制执行，不只依赖前端）：
1. 必须登录且为已选课的学生。
2. 作业必须存在、已发布且属于学生已选课程。
3. 提交内容去空白后非空，最长 5000 字符。
4. 恰好等于截止时间视为准时；晚于截止时间但作业未关闭标记为迟交；已关闭拒绝。
5. 已批改的提交不能再修改（409）。
6. 同一学生同一作业只有一条提交记录（数据库 UNIQUE 约束兜底）。
7. 并发重复提交通过唯一约束 + IntegrityError 回退为“更新已有记录”处理。
"""
```

实例（`ml/data/feature_engineering.py:81-87`）：

```python
    """计算 M5 六维特征；不可用的特征返回 None，由训练集拟合的填补参数处理。

    离线训练与在线推理共用本函数：
    - 离线：章节完成率按“截点前每章累计进度 >= 100%”统计。
    - 在线：直接传入数据库中已完成的章节数 completed_chapters。
    时间均以“相对截点的天数”（cutoff=0 表示现在）表示。
    """
```

## 4. 结构体 / 数据模型设计

- 业务实体用 SQLAlchemy ORM 类，一张表一个类，集中在 `backend/app/models/`。
- 所有表都有自增主键、`created_at`、`updated_at`（`onupdate=datetime.utcnow`）。
- 业务约束优先放到数据库：`CheckConstraint`、`UniqueConstraint`、`ForeignKey`。
- 请求/响应用 pydantic 模型，位于 `backend/app/schemas/`，与 ORM 实体分离。
- 深度学习模型统一继承 `torch.nn.Module`，在 `__init__` 中构建层，`forward` 中只做前向。

实例（`backend/app/models/assessment.py:44-50`，数据库级三重约束）：

```python
class Submission(Base):
    __tablename__ = "submissions"
    __table_args__ = (
        UniqueConstraint("assignment_id", "student_id", name="uq_submissions_assignment_student"),
        CheckConstraint("status IN ('submitted','late','graded')", name="ck_submissions_status"),
        CheckConstraint("score IS NULL OR (score >= 0 AND score <= 100)", name="ck_submissions_score"),
    )
```

实例（`backend/app/schemas/assignment.py:66-72`）：

```python
class SubmissionCreateRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=5000)


class GradeRequest(BaseModel):
    score: float = Field(..., ge=0, allow_inf_nan=False)
    feedback: Optional[str] = Field(None, max_length=1000)
```

## 5. 函数划分

- 单一职责：router 只做参数校验与依赖注入，业务规则全部在 service 层。
  （`backend/app/routers/assignments.py:3-4`："只做参数校验与依赖注入，业务逻辑全部在 service 层。"）
- 长函数拆成有名字的私有辅助函数，而不是深层嵌套。
- 纯计算逻辑单独成函数，便于单元测试（如 `_is_late`、`evaluate_conditions`、`fit_preprocessor`）。

实例（`backend/app/services/submission_service.py:29-31`，把边界规则抽成可独立测试的纯函数）：

```python
def _is_late(now: datetime, deadline: datetime) -> bool:
    """恰好等于截止时间视为准时。"""
    return now > deadline
```

实例（`backend/app/routers/predictions.py:13-19`，router 只做三件事）：

```python
@router.get("/predictions/score", response_model=ApiResponse[dict])
def score_prediction(
    course_id: int = Query(..., ge=1),
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=predict_course_score(db, current_user, course_id))
```

## 6. 链表 / 集合操作方式

本项目业务层不使用手写链表，集合操作全部交给 SQLAlchemy 查询构造器与关系映射：

- 一对多/多对多通过 `relationship(back_populates=...)` 表达。
- 级联删除使用 `cascade="all, delete-orphan"`。
- 排序、过滤、聚合用 `order_by`、`filter`、`func.count`、`group_by`。
- 批量打分时用列表推导构造 tensor，而不是逐个循环查询。

实例（`backend/app/models/course.py:55-60`）：

```python
    chapters: Mapped[List["Chapter"]] = relationship(
        back_populates="course", cascade="all, delete-orphan", order_by="Chapter.sort_order"
    )
    enrollments: Mapped[List["Enrollment"]] = relationship(
        back_populates="course", cascade="all, delete-orphan"
    )
```

实例（`ml/inference/recommender.py:27-38`，批量前向代替逐条推理）：

```python
    mapped = [(c, course_index[str(c)]) for c in candidates if str(c) in course_index]
    if not mapped:
        return {}
    model = manager.ncf.model
    device = manager.device
    user_tensor = torch.full((len(mapped),), user_index[user_key], dtype=torch.long, device=device)
    item_tensor = torch.tensor([index for _, index in mapped], dtype=torch.long, device=device)
    history_tensor = torch.tensor([history] * len(mapped), dtype=torch.float32, device=device)
    with torch.inference_mode():
        logits = model(user_tensor, item_tensor, history_tensor)
        scores = torch.sigmoid(logits).cpu().numpy()
    return {course_id: float(score) for (course_id, _), score in zip(mapped, scores)}
```

## 7. API 输入验证

- 路径/查询参数用 FastAPI `Query(..., ge=1)`、`Path` 约束。
- 请求体用 pydantic `Field(min_length=..., max_length=..., ge=..., le=...)`。
- service 层再做业务级二次校验（不信任上层已经校验过）。

实例（`backend/app/routers/recommendations.py:14-15`）：

```python
def recommendations(
    top_k: int = Query(10, ge=1, le=20),
```

实例（`backend/app/services/submission_service.py:69-75`，业务层二次校验）：

```python
def validate_content(content: str) -> str:
    text = (content or "").strip()
    if not text:
        raise AppError("提交内容不能为空", 422)
    if len(content) > MAX_CONTENT_LENGTH:
        raise AppError("提交内容不能超过 %d 个字符" % MAX_CONTENT_LENGTH, 422)
    return text
```

## 8. 异常处理

- 业务异常统一用 `AppError(message, status_code)`，由全局处理器转成 `{code, message, data}`。
- 参数校验异常由 `RequestValidationError` 处理器统一转成 422。
- 未捕获异常统一转成 500，并记录日志，不泄漏堆栈给客户端。
- 需要回退的事务显式 `db.rollback()`。

实例（`backend/app/core/exceptions.py:22-27`）：

```python
class AppError(Exception):
    def __init__(self, message: str, status_code: int = 400, code: Optional[int] = None) -> None:
        self.message = message
        self.status_code = status_code
        self.code = code if code is not None else ERROR_CODES.get(status_code, 40000)
        super().__init__(message)
```

## 9. JWT 认证与角色权限校验

- token 载荷：`sub`（用户 ID）、`username`、`role`、`ver`（token_version）、`iat`、`exp`。
- 依赖注入 `get_current_user` 解析 token 并回查数据库确认用户仍存在、状态正常、版本一致。
- 角色校验用 `require_roles(*roles)` 工厂函数，派生 `require_student/teacher/admin`。

实例（`backend/app/core/dependencies.py:35-46`）：

```python
def require_roles(*roles: str) -> Callable[..., User]:
    def _guard(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in roles:
            raise AppError("权限不足，无法访问该功能", 403)
        return current_user

    return _guard


require_student = require_roles("student")
require_teacher = require_roles("teacher")
require_admin = require_roles("admin")
```

实例（`backend/app/core/dependencies.py:29-31`，令牌版本失效机制）：

```python
    # 密码重置等操作会递增 token_version，旧令牌随之失效。
    if int(payload.get("ver", 0)) != int(user.token_version or 0):
        raise AppError("登录状态已失效，请重新登录", 401)
```

## 10. 数据库事务及并发处理

- 一个请求一个 Session（`get_db` 依赖用 `finally: db.close()`）。
- 唯一约束作为并发兜底，捕获 `IntegrityError` 后回滚并转为更新。
- 条件更新（`UPDATE ... WHERE status != 'graded'`）避免并发覆盖。

实例（`backend/app/services/submission_service.py:107-116`）：

```python
    db.add(submission)
    try:
        db.commit()
    except IntegrityError:
        # 并发首次提交：另一个请求已经插入，回退为更新那条记录。
        db.rollback()
        current = db.query(Submission).filter(
            Submission.assignment_id == assignment_id, Submission.student_id == student.id).first()
        if current is None:
            raise AppError("提交失败，请重试", 409)
```

实例（`backend/app/services/submission_service.py:204-218`，条件更新）：

```python
    try:
        # 条件更新：只有尚未批改的记录会被更新，并发批改不会互相覆盖。
        updated = (
            db.query(Submission)
            .filter(Submission.id == submission_id, Submission.status != "graded")
            .update({
                Submission.score: float(score),
                Submission.feedback: feedback,
                Submission.status: "graded",
                Submission.graded_at: datetime.now(),
            }, synchronize_session=False)
        )
        if updated == 0:
            db.rollback()
            raise AppError("作业已经批改过，请刷新后查看", 409)
```

## 11. 模型权重及配置管理

- 权重、ID 映射、特征 schema、标准化参数、模型配置集中在 `ml/artifacts/`。
- 版本写入配置（`"version": "phase03c-v2"`），在线响应返回 `model_version`。
- 加载时校验维度一致性，不一致即失败而不是带病运行。
- 历史版本冻结在 `ml/baselines/`，并提供回滚目录。

实例（`ml/inference/model_manager.py:137-145`）：

```python
            state = torch.load(weight, map_location="cpu", weights_only=True)
            model.load_state_dict(state)
            model.eval().to(self.device)
            with torch.inference_mode():
                probe = model(torch.zeros(2, MLP_INPUT_DIM, device=self.device))
            if probe.shape != (2, MLP_OUTPUT_DIM):
                raise RuntimeError("MLP 冒烟推理输出维度异常: %s" % (tuple(probe.shape),))
            if len(self.scaler.get("mean", [])) != MLP_INPUT_DIM:
                raise RuntimeError("标准化参数维度与模型输入不一致")
```

## 12. 小结

| 规范维度 | 实际做法 | 评价 |
| --- | --- | --- |
| 命名 | 统一 snake_case / PascalCase，私有函数 `_` 前缀 | 一致，无例外 |
| 类型注解 | 全量注解，ORM 使用 `Mapped` | 一致 |
| 注释 | 模块 docstring + 关键约束说明 | 密度适中，不解释琐碎代码 |
| 分层 | Router / Service / Model / Schema 四层 | 严格单向依赖 |
| 防御 | Schema 校验 + Service 业务校验 + 数据库约束 | 三层防御 |
| 并发 | 唯一约束 + 条件更新 + 显式回滚 | 有真实测试覆盖 |
