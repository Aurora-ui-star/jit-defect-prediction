## 4. 特征工程与样本构建

- [x] 4.0 建立离线分析层骨架（`backend/app/offline/`），验证：模块可导入，`ruff check .` 与 `pytest -q` 通过
- [x] 4.1 实现变更规模与分散度特征（LA / LD / LT / NF / ND / NS / Entropy），验证：单测用已知 diff 校验各项取值
- [x] 4.2 实现历史与经验特征（FIX / NDEV / AGE / SEXP / REXP / EXP / NUC），验证：单测覆盖「首次提交无历史上下文」边界且不报错
- [x] 4.3 实现特征幂等落库，验证：同一提交重复计算后 feature_vector 行数不变
