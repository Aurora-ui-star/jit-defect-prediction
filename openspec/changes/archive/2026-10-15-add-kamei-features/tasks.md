
## 4. 特征工程与样本构建

- [x] 4.1 建立离线分析层骨架（`backend/app/offline/`）
- [x] 4.2 实现变更规模与分散度特征（LA / LD / LT / NF / ND / NS / Entropy）
- [x] 4.3 实现历史与经验特征（FIX / NDEV / AGE / SEXP / REXP / EXP / NUC）
- [x] 4.4 实现特征幂等落库

## 5. 验证

- [x] 5.1 验证 4.1：模块可导入，`ruff check .` 与 `pytest -q` 通过
- [x] 5.2 验证 4.2：单测用已知 diff 校验各项取值
- [x] 5.3 验证 4.3：单测覆盖「首次提交无历史上下文」边界且不报错
- [x] 5.4 验证 4.4：同一提交重复计算后 feature_vector 行数不变
