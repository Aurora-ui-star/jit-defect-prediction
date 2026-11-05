## B1 用户与登录（图 3①）

- [x] B1.1 新增 `user` 表与迁移（id / username 唯一 / password_hash / display_name / created_at）
  - 迁移 `0008_user`；密码 PBKDF2-HMAC-SHA256 + 随机盐。
- [x] B1.2 实现 `POST /auth/register`、`POST /auth/login`、`GET /auth/me`
  - 见 `backend/app/api/v1/endpoints/auth.py` 与 `backend/app/core/security.py`。
- [x] B1.3 除 `/health`、`/auth/*` 外的路由统一要求登录，未登录返回 401
  - 路由聚合层统一挂 `Depends(get_current_user)`；新增错误码 UNAUTHORIZED / INVALID_CREDENTIALS / USERNAME_TAKEN。
- [x] B1.4 `conftest.py` 的 client fixture 带测试用户与 token，既有用例全部通过
  - 新增 `anon_client` 供 401 用例；全量后端测试通过。

## B2 用户设置持久化（图 3① 注）

- [ ] B2.1 新增 `user_setting` 表与迁移
- [ ] B2.2 实现 `GET /me/settings`、`PUT /me/settings`

## B3 数据集展示与统计（图 3②③）

- [x] B3.1 实现 `GET /repositories/{id}/samples` 分页（哈希/作者/时间/标签/14 维）
  - 支持 `feature_set` 与 `labeled_only` 过滤；见 `backend/app/services/sample_browser.py`。
- [x] B3.2 实现 `GET /repositories/{id}/sample-stats`
  - 返回总数 / 已标注 / 缺陷数 / 正例率，与列表同口径。
- [ ] B3.3 实现 `GET /repositories/{id}/feature-distribution?feature=&stage=before|after`
  - 依赖 A4 清洗流程数据，待吴琦的清洗落库后实现。

## B4 SZZ 标注溯源（图 3②）

- [ ] B4.1 实现 `GET /commits/{hash}/szz`
- [ ] B4.2 实现 `GET /repositories/{id}/label-stats`

## B5 数据集接入可用（图 2 方案二）

- [ ] B5.1 支持上传 CSV（commit_hash / is_defect_introducing），解析为样本并登记质量结论
- [ ] B5.2 上传后的样本可参与训练

## B6 源码展示（图 3⑧）

- [ ] B6.1 实现 `GET /commits/{hash}/diff?file=` 返回新增/删除行与行号

## B8 模型产物清理

- [ ] B8.1 删除模型记录时同步删除产物文件
- [ ] B8.2 启动时清理孤儿产物

## B9 删除接口（图 3①②）

- [ ] B9.1 `DELETE /models/{id}`（生效模型需先切换）
- [ ] B9.2 `DELETE /datasets/{id}`
- [ ] B9.3 `DELETE /repositories/{id}`（级联清理）

## B10 算法清单（图 3①④）

- [x] B10.1 实现 `GET /algorithms`，返回 8 种算法的名称、类别、可调参数与简介
  - 见 `backend/app/services/algorithms.py` 与 `backend/app/api/v1/endpoints/algorithms.py`；经典 / 深度各 4 种。
