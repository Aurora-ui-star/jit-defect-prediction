## 7. 接口与在线服务

- [x] 7.15 实现仓库详情接口（`GET /api/v1/repositories/{id}`），验证：接口测试覆盖正常返回、不存在仓库（`REPOSITORY_NOT_FOUND`）、统计字段与非法 id
  - 实现见 `backend/app/api/v1/endpoints/repositories.py::get_repository`，测试见 `backend/tests/test_api_repository_detail.py`（4 项）。
