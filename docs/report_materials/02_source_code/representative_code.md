# 代表性模块核心代码摘录

> 全部代码直接摘自项目真实源码，保留原始函数名、变量名与逻辑。
> 每段注明原始文件路径与起止行号，可按行号在 `02_source_code/` 中对应文件里复核。
> 未做任何简化改写。

---

## 模块一：基于 NeuMF 的个性化课程推荐

### 1.1 NeuMF 网络结构：GMF 分支、MLP 分支与融合

原始文件：`ml/models/neumf.py`，第 38-45 行

```python
        mlp_layers = []
        input_dim = mlp_dim * 2 + history_dim
        for hidden in hidden_dims:
            mlp_layers += [nn.Linear(input_dim, hidden), nn.ReLU(), nn.Dropout(dropout)]
            input_dim = hidden
        self.mlp = nn.Sequential(*mlp_layers)

        self.fusion = nn.Linear(gmf_dim + hidden_dims[-1], 1)
```

### 1.2 前向传播：Embedding 相乘 + 拼接 + 融合打分

原始文件：`ml/models/neumf.py`，第 56-63 行

```python
    def forward(self, user_ids: torch.Tensor, item_ids: torch.Tensor,
                history: torch.Tensor) -> torch.Tensor:
        gmf_vector = self.gmf_user(user_ids) * self.gmf_item(item_ids)
        mlp_input = torch.cat(
            [self.mlp_user(user_ids), self.mlp_item(item_ids), history], dim=-1)
        mlp_vector = self.mlp(mlp_input)
        fused = torch.cat([gmf_vector, mlp_vector], dim=-1)
        return self.fusion(fused).squeeze(-1)
```

### 1.3 14 维历史行为特征（在线与离线共用）

原始文件：`ml/data/feature_engineering.py`，第 40-70 行

```python
def history_features(
    logs: Sequence[Dict],
    course_category: Dict[int, int],
    cutoff: float,
    window: int = HISTORY_WINDOW,
) -> List[float]:
    """从截点前最近 window 条学习行为提取轻量辅助特征（不使用序列模型）。"""
    past = [log for log in logs if log["day"] < cutoff][-window:]
    cat_logs = np.zeros(N_CATEGORIES)
    cat_minutes = np.zeros(N_CATEGORIES)
    chapters_done = 0
    for log in past:
        category = course_category.get(log["course_id"], 0)
        if not 0 <= category < N_CATEGORIES:
            # 未知类别不并入任何一个类别桶，避免越界或错误复用。
            continue
        cat_logs[category] += 1
        cat_minutes[category] += log["minutes"]
        chapters_done += int(log.get("progress_delta", 0) >= 0.15)
    log_total = cat_logs.sum()
    min_total = cat_minutes.sum()
    if log_total > 0:
        cat_logs = cat_logs / log_total
    if min_total > 0:
        cat_minutes = cat_minutes / min_total
    span_days = 0.0
    if past:
        span_days = max(1.0, past[-1]["day"] - past[0]["day"])
    activity = float(np.clip(len(past) / max(span_days, 1.0) / 5.0, 0, 1))
    completion = float(np.clip(chapters_done / max(len(past), 1), 0, 1))
    return [round(float(x), 6) for x in list(cat_logs) + list(cat_minutes) + [completion, activity]]
```

维度构成：6 个类别日志占比 + 6 个类别学习分钟占比 + 完成度 + 活跃度 = 14 维。

### 1.4 候选课程批量打分与 Top-K 排序

原始文件：`ml/inference/recommender.py`，第 16-38 行

```python
def score_candidates(manager: ModelManager, student_id: int, logs: Sequence[Dict],
                     course_category: Dict[int, int], candidates: Sequence[int],
                     cutoff_day: float) -> Dict[int, float]:
    """用 NeuMF 对候选课程批量打分。logs 需为按时间升序的近期学习行为。"""
    user_index = manager.mapping["user_id_to_index"]
    course_index = manager.mapping["course_id_to_index"]
    user_key = str(int(student_id))
    if user_key not in user_index:
        raise KeyError("unknown user: %s" % student_id)

    history = history_features(logs, course_category, cutoff_day, HISTORY_WINDOW)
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

### 1.5 业务主入口：已选过滤、冷启动与降级链路

原始文件：`backend/app/services/recommendation_service.py`，第 138-183 行

```python
def recommend_courses(db: Session, student: User, top_k: int = 10) -> Dict:
    """主入口：返回个性化推荐或带原因的降级热门推荐。"""
    if not 1 <= top_k <= MAX_TOP_K:
        raise AppError("top_k 取值范围为 1-20", 422)
    manager = _manager()
    version = manager.ncf.version

    try:
        logs = _recent_activity(db, student.id)
        enrolled = _enrolled_course_ids(db, student.id)
        published = (
            db.query(Course).options(joinedload(Course.category), joinedload(Course.teacher))
            .filter(Course.status == "published").all()
        )
        candidates = [c for c in published if c.id not in enrolled]
        if not candidates:
            return _degraded_result(db, "popularity", "no_candidate", top_k, enrolled, version)
        if len(logs) < MIN_BEHAVIOR_FOR_PERSONALIZED:
            return _degraded_result(db, "popularity", "cold_start", top_k, enrolled, version)
        if not manager.ncf_ready:
            return _degraded_result(db, "popularity", "model_unavailable", top_k, enrolled, version)
        if str(int(student.id)) not in manager.mapping.get("user_id_to_index", {}):
            return _degraded_result(db, "popularity", "unknown_user", top_k, enrolled, version)

        raw_category_map = _course_category_map(db)
        index_map = category_index_map(raw_category_map.values())
        category_map = {course_id: index_map[category]
                        for course_id, category in raw_category_map.items() if category in index_map}
        scores = score_candidates(
            manager, student.id, logs, category_map, [c.id for c in candidates],
            cutoff_day=1.0,  # 在线推理的时间截点在未来：所有历史行为都可用。
        )
        preferred_category = top_category_preference(logs, category_map)
        category_names = {row[0]: row[1] for row in db.query(Category.id, Category.name).all()}
        ranked = sorted(candidates, key=lambda c: -scores.get(c.id, 0.0))[:top_k]
        items = []
        for course in ranked:
            same_category = course.category_id == preferred_category
            reason = ("与你近期学习偏好一致的「%s」类课程" % category_names.get(course.category_id, "")
                      if same_category else "基于历史学习行为的模型推荐")
            items.append(_serialize(course, scores.get(course.id), reason))
        return {
            "items": items, "strategy": "neumf", "degraded": False, "degrade_reason": None,
            "model_version": version, "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "candidate_count": len(candidates),
        }
```

---

## 模块二：基于 MLP 的成绩预测

### 2.1 网络结构 6→64→32→4

原始文件：`ml/models/score_mlp.py`，第 13-26 行

```python
class ScoreMLP(nn.Module):
    def __init__(self, input_dim: int = 6, hidden_dims: Sequence[int] = (64, 32),
                 output_dim: int = 4, dropout: float = 0.2) -> None:
        super().__init__()
        layers = []
        dim = input_dim
        for hidden in hidden_dims:
            layers += [nn.Linear(dim, hidden), nn.ReLU(), nn.Dropout(dropout)]
            dim = hidden
        layers.append(nn.Linear(dim, output_dim))
        self.net = nn.Sequential(*layers)

    def forward(self, features: torch.Tensor) -> torch.Tensor:
        return self.net(features)
```

### 2.2 六维特征计算（严格时间截点）

原始文件：`ml/data/feature_engineering.py`，第 88-125 行

```python
    logs = [log for log in course_logs if log["day"] < cutoff]
    minutes = [log["minutes"] for log in logs]
    total_minutes = float(sum(minutes))
    recent_7 = float(sum(log["minutes"] for log in logs if log["day"] >= cutoff - 7))
    active_days = len({int(log["day"]) for log in logs if log["day"] >= cutoff - 14})
    if completed_chapters is None:
        chapter_total = defaultdict(float)
        for log in logs:
            chapter_total[log["chapter_index"]] += log.get("progress_delta", 0.0)
        completed = sum(1 for value in chapter_total.values() if value >= 1.0)
    else:
        completed = int(completed_chapters)
    completed_ratio = float(np.clip(completed / chapter_count, 0, 1)) if chapter_count else 0.0

    published = [a for a in assignments if a["release_day"] < cutoff]
    submitted = {s["assignment_key"] for s in submissions
                 if s["submitted"] and s["submitted_day"] is not None and s["submitted_day"] < cutoff}
    applicable = {a["assignment_key"] for a in published}
    submission_rate = (len(submitted & applicable) / len(applicable)) if applicable else None

    # 离线训练样本的 score 为百分制原始分；在线推理直接用 score_ratio（得分 / 满分）。
    # 先算每次作业的得分率，再取平均。
    graded_scores = [
        s["score_ratio"] if s.get("score_ratio") is not None else s["score"] / 100.0
        for s in submissions
        if (s.get("score_ratio") is not None or s["score"] is not None)
        and s["graded_day"] is not None and s["graded_day"] < cutoff
    ]
    mean_score = float(np.mean(graded_scores)) if graded_scores else None

    return {
        "total_effective_minutes": round(total_minutes, 2),
        "recent_7d_minutes": round(recent_7, 2),
        "completed_chapter_ratio": round(completed_ratio, 4),
        "active_days_14d": float(active_days),
        "assignment_submission_rate": None if submission_rate is None else round(submission_rate, 4),
        "graded_assignment_mean_score": None if mean_score is None else round(mean_score, 4),
    }
```

### 2.3 缺失值中位数填补 + z-score 标准化（参数只在训练集拟合）

原始文件：`ml/data/feature_engineering.py`，第 128-154 行

```python
def fit_preprocessor(matrix: np.ndarray) -> Dict:
    """仅在训练集拟合：缺失值用列中位数填补，再做 z-score 标准化。"""
    matrix = np.asarray(matrix, dtype=np.float64)
    medians, means, stds = [], [], []
    for column in range(matrix.shape[1]):
        values = matrix[:, column]
        known = values[~np.isnan(values)]
        median = float(np.median(known)) if known.size else 0.0
        filled = np.where(np.isnan(values), median, values)
        mean = float(filled.mean())
        std = float(filled.std())
        medians.append(median)
        means.append(mean)
        stds.append(std if std > 1e-8 else 1.0)
    return {"impute_median": medians, "mean": means, "std": stds,
            "feature_names": list(FEATURE_NAMES), "method": "median_impute_then_zscore"}


def transform(matrix: np.ndarray, preprocessor: Dict) -> np.ndarray:
    """使用已拟合参数转换（验证集 / 测试集 / 在线推理共用同一函数）。"""
    matrix = np.asarray(matrix, dtype=np.float64)
    result = np.empty_like(matrix)
    for column in range(matrix.shape[1]):
        values = matrix[:, column]
        values = np.where(np.isnan(values), preprocessor["impute_median"][column], values)
        result[:, column] = (values - preprocessor["mean"][column]) / preprocessor["std"][column]
    return result
```

### 2.2b 按学生分组划分（防止同一学生同时出现在训练/测试集）

原始文件：`ml/data/feature_engineering.py`，第 157-172 行

```python
def group_split_by_student(student_ids: Sequence[int], seed: int = 3407,
                           ratios: Sequence[float] = (0.7, 0.15, 0.15)) -> Dict[str, List[int]]:
    """按学生分组划分，避免同一学生的样本同时出现在训练集和测试集。"""
    unique = sorted(set(int(s) for s in student_ids))
    rng = np.random.default_rng(seed)
    shuffled = list(rng.permutation(unique))
    n = len(shuffled)
    n_train = int(n * ratios[0])
    n_val = int(n * ratios[1])
    train = set(shuffled[:n_train])
    val = set(shuffled[n_train:n_train + n_val])
    split = {"train": [], "val": [], "test": []}
    for index, student_id in enumerate(student_ids):
        key = "train" if student_id in train else "val" if student_id in val else "test"
        split[key].append(index)
    return split
```

### 2.4 推理：组装向量 → 标准化 → 前向 → softmax → 等级映射

原始文件：`ml/inference/predictor.py`，第 27-49 行

```python
def build_feature_vector(features: Dict[str, Optional[float]]) -> List[float]:
    """按训练时固定的特征顺序组装 6 维向量，缺失值保留 NaN 交由训练集参数填补。"""
    return [np.nan if features.get(name) is None else float(features[name]) for name in FEATURE_NAMES]


def predict_level(manager: ModelManager, features: Dict[str, Optional[float]]) -> Dict:
    """执行 MLP 前向，返回四类概率、预测等级与置信度。"""
    vector = np.asarray([build_feature_vector(features)], dtype=np.float64)
    scaled = transform(vector, manager.scaler)
    model = manager.mlp.model
    with torch.inference_mode():
        logits = model(torch.tensor(scaled, dtype=torch.float32, device=manager.device))
        probabilities = torch.softmax(logits, dim=-1).cpu().numpy()[0]
    label = int(probabilities.argmax())
    return {
        "level": label,
        "level_label": GRADE_LEVEL_NAMES[label],
        "confidence": round(float(probabilities[label]), 4),
        "probabilities": {
            GRADE_LEVEL_NAMES[i]: round(float(probabilities[i]), 4) for i in range(len(probabilities))
        },
        "probabilities_raw": [float(p) for p in probabilities],
    }
```

### 2.5 学习建议：四项布尔条件与 16 种组合

原始文件：`ml/inference/predictor.py`，第 52-81 行

```python
def evaluate_conditions(features: Dict[str, Optional[float]], confidence: float) -> Dict[str, bool]:
    """四项判定条件。作业均分缺失（None）时不判定 C3 为真。"""
    chapter_ratio = features.get("completed_chapter_ratio") or 0.0
    weekly_minutes = features.get("recent_7d_minutes")
    homework = features.get("graded_assignment_mean_score")
    return {
        "C1_chapter_ratio_low": chapter_ratio < 0.5,
        "C2_weekly_minutes_low": weekly_minutes is not None and weekly_minutes < 60,
        "C3_homework_score_low": homework is not None and homework < 0.6,
        "C4_confidence_low": confidence < 0.5,
    }


def generate_learning_advice(features: Dict[str, Optional[float]], confidence: float) -> Dict:
    """根据四项条件（16 种组合全覆盖）生成学习建议。

    返回触发的条件、对应的建议动作，以及永远附带的“仅供参考”说明。
    """
    conditions = evaluate_conditions(features, confidence)
    triggered = [code for code, hit in conditions.items() if hit]
    actions = [ADVICE_ACTIONS[code] for code in triggered]
    # C4 的“仅供参考”提示无论是否触发都保留，避免用户误把模型概率当作真实成绩。
    if "A4：预测结果仅供参考，建议继续积累学习记录后再预测。" not in actions:
        actions.append("预测结果仅供参考，不代表正式成绩。")
    return {
        "conditions": conditions,
        "triggered": triggered,
        "advice": actions,
        "homework_missing": features.get("graded_assignment_mean_score") is None,
    }
```

### 2.6 业务入口：课程/选课/正式成绩/数据充分性/模型可用性依次判断

原始文件：`backend/app/services/prediction_service.py`，第 117-161 行

```python
def predict_course_score(db: Session, student: User, course_id: int) -> Dict:
    """主入口：校验 -> 构造特征 -> 标准化 -> MLP 推理 -> 建议。"""
    course = db.query(Course).filter(Course.id == course_id).first()
    if course is None:
        raise AppError("课程不存在", 404)
    enrollment = db.query(Enrollment).filter(
        Enrollment.student_id == student.id, Enrollment.course_id == course_id,
        Enrollment.status != "dropped").first()
    if enrollment is None:
        raise AppError("你尚未选修该课程", 403)
    manager = _manager()
    version = manager.mlp.version

    grade = db.query(Grade).filter(
        Grade.student_id == student.id, Grade.course_id == course_id,
        Grade.published_at.isnot(None)).first()
    built = _build_features(db, student, course)
    if grade is not None:
        result = _empty_result(course, "official_grade_published", version, built["features"])
        result["advice"] = [
            "该课程正式成绩已公布（总分 %s），请前往成绩页面查看，预测结果不替代正式成绩。"
            % (grade.total_score if grade.total_score is not None else "-")
        ]
        return result
    if built["behavior_count"] < MIN_BEHAVIOR_EVENTS or built["completed_ratio"] <= 0:
        return _empty_result(course, "insufficient_data", version, built["features"])
    if not manager.mlp_ready:
        return _empty_result(course, "model_unavailable", version, built["features"])

    try:
        prediction = predict_level(manager, built["features"])
    except Exception:
        logger.exception("成绩预测推理失败")
        return _empty_result(course, "infer_error", version, built["features"])

    advice = generate_learning_advice(built["features"], prediction["confidence"])
    return {
        "course_id": course.id, "course_title": course.title,
        "level": prediction["level"], "level_label": prediction["level_label"],
        "confidence": prediction["confidence"], "probabilities": prediction["probabilities"],
        "features": built["features"], "advice": advice["advice"],
        "advice_detail": advice, "model_version": version,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "degraded": False, "reason": None,
    }
```

---

## 模块三：作业提交

### 3.1 核心函数 submit_assignment（完整，白盒测试对象）

原始文件：`backend/app/services/submission_service.py`，第 78-126 行

```python
def submit_assignment(db: Session, student: User, assignment_id: int, content: str,
                      now: Optional[datetime] = None) -> Dict:
    """学生提交作业（核心白盒测试函数）。"""
    now = now or datetime.now()
    assignment = _published_assignment(db, assignment_id)
    _enrollment(db, student.id, assignment.course_id)
    if assignment.status == "closed":
        raise AppError("作业已关闭，不能提交", 409)
    text = validate_content(content)

    late = _is_late(now, assignment.deadline)
    new_status = "late" if late else "submitted"

    existing = db.query(Submission).filter(
        Submission.assignment_id == assignment_id, Submission.student_id == student.id).first()
    if existing is not None:
        if existing.status == "graded":
            raise AppError("作业已批改，不能再修改提交", 409)
        existing.content = text
        existing.submitted_at = now
        existing.status = new_status
        db.commit()
        db.refresh(existing)
        return _serialize(existing, assignment)

    submission = Submission(
        assignment_id=assignment_id, student_id=student.id, content=text,
        submitted_at=now, status=new_status,
    )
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
        if current.status == "graded":
            raise AppError("作业已批改，不能再修改提交", 409)
        current.content = text
        current.submitted_at = now
        current.status = new_status
        db.commit()
        db.refresh(current)
        return _serialize(current, assignment)
    db.refresh(submission)
    return _serialize(submission, assignment)
```

### 3.2 前置校验辅助函数：选课状态、作业存在与发布、内容校验

原始文件：`backend/app/services/submission_service.py`，第 51-75 行

```python
def _enrollment(db: Session, student_id: int, course_id: int) -> Enrollment:
    enrollment = db.query(Enrollment).filter(
        Enrollment.student_id == student_id, Enrollment.course_id == course_id,
        Enrollment.status != "dropped").first()
    if enrollment is None:
        raise AppError("你尚未选修该课程", 403)
    return enrollment


def _published_assignment(db: Session, assignment_id: int) -> Assignment:
    assignment = db.query(Assignment).filter(Assignment.id == assignment_id).first()
    if assignment is None:
        raise AppError("作业不存在", 404)
    if assignment.status == "draft":
        raise AppError("作业尚未发布", 409)
    return assignment


def validate_content(content: str) -> str:
    text = (content or "").strip()
    if not text:
        raise AppError("提交内容不能为空", 422)
    if len(content) > MAX_CONTENT_LENGTH:
        raise AppError("提交内容不能超过 %d 个字符" % MAX_CONTENT_LENGTH, 422)
    return text
```

### 3.3 截止时间边界规则

原始文件：`backend/app/services/submission_service.py`，第 29-31 行

```python
def _is_late(now: datetime, deadline: datetime) -> bool:
    """恰好等于截止时间视为准时。"""
    return now > deadline
```

### 3.4 数据库唯一约束（并发兜底）

原始文件：`backend/app/models/assessment.py`，第 44-50 行

```python
class Submission(Base):
    __tablename__ = "submissions"
    __table_args__ = (
        UniqueConstraint("assignment_id", "student_id", name="uq_submissions_assignment_student"),
        CheckConstraint("status IN ('submitted','late','graded')", name="ck_submissions_status"),
        CheckConstraint("score IS NULL OR (score >= 0 AND score <= 100)", name="ck_submissions_score"),
    )
```

### 3.5 接口层：请求体校验与路由

原始文件：`backend/app/routers/assignments.py`，第 113-120 行

```python
@router.post("/student/assignments/{assignment_id}/submissions", response_model=ApiResponse[dict])
def submit(
    assignment_id: int,
    payload: SubmissionCreateRequest,
    current_user: User = Depends(require_student),
    db: Session = Depends(get_db),
):
    return ApiResponse(data=submission_service.submit_assignment(db, current_user, assignment_id, payload.content))
```

原始文件：`backend/app/schemas/assignment.py`，第 66-67 行

```python
class SubmissionCreateRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=5000)
```

### 3.6 教师批改：条件更新避免并发覆盖

原始文件：`backend/app/services/submission_service.py`，第 196-226 行

```python
    assignment = _owned_assignment(db, teacher, submission.assignment_id)
    if score is None or not math.isfinite(float(score)):
        raise AppError("分数必须是有限数值", 422)
    if score < 0 or score > assignment.total_score:
        raise AppError("分数必须在 0 到 %d 之间" % assignment.total_score, 422)
    if feedback is not None and len(feedback) > 1000:
        raise AppError("评语不能超过 1000 个字符", 422)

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
        db.commit()
    except AppError:
        raise
    except Exception:
        db.rollback()
        raise
    db.refresh(submission)
    return _serialize(submission, assignment)
```
