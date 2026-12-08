# 前端联调证据：每页实际发出的接口调用与响应体

- 采集时间：2026-12-08T13:04:13.423Z
- 采集方式：Edge（headless）经 CDP 抓取 Network 事件，响应体截取前 400 字符，未做任何改写
- 测试仓库：#8，采样提交：172c79de6ddb

> 说明：考核要求「截图包含请求参数与响应体」。页面截图本身不含 DevTools 面板，故此处以原始网络事件作为等价证据：每条包含方法、URL、状态码与响应体开头。

## US-S1 风险提交

- 页面地址：`http://localhost:5173/?view=risks&repo=999999`
- 截图：`usability_s1_风险提交.png`
- 接口调用数：11

| 方法 | URL | 状态 | 响应体开头 |
| --- | --- | --- | --- |
| GET | `http://localhost:5173/api/v1/health` | 200 | {"code":0,"message":"ok","data":{"status":"ok","app":"JIT Defect Prediction API","version":"0.1.0","database":"ok"},"traceId":"2911a37fc5b14843ad1bcb486b93c5c0"} |
| GET | `http://localhost:5173/api/v1/auth/me` | 200 | {"code":0,"message":"ok","data":{"id":95,"username":"usab_1796734990739","display_name":"usab_1796734990739","created_at":"2026-12-08T13:03:10"},"traceId":"ef23c2fc0d7340049dbdb5b2f61b8d44"} |
| GET | `http://localhost:5173/api/v1/health` | 200 | {"code":0,"message":"ok","data":{"status":"ok","app":"JIT Defect Prediction API","version":"0.1.0","database":"ok"},"traceId":"f54c724760d14e07b5430121c6201ac5"} |
| GET | `http://localhost:5173/api/v1/auth/me` | 200 | {"code":0,"message":"ok","data":{"id":95,"username":"usab_1796734990739","display_name":"usab_1796734990739","created_at":"2026-12-08T13:03:10"},"traceId":"369b190362f34392bf68efc1aed6338d"} |
| GET | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{},"traceId":"68d6982f01ce4e219f8493e8a6425ff3"} |
| GET | `http://localhost:5173/api/v1/repositories?page=1&size=100` | 200 | {"code":0,"message":"ok","data":{"total":5,"page":1,"size":100,"items":[{"id":8,"sequence_no":5,"url":"https://github.com/apache/activemq.git","default_branch":null,"max_commits":2000,"feature_sets":["kamei14"],"threshol |
| GET | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{},"traceId":"cb5eb265d45a4b0781d6647b946aa24f"} |
| GET | `http://localhost:5173/api/v1/models` | 200 | {"code":0,"message":"ok","data":{"total":66,"items":[{"id":99,"name":"global-logistic-4ece24","model_type":"logistic","feature_set":"kamei14","trained_at":"2026-12-04T13:20:26.016418","recall":0.0,"threshold":0.5,"auc":0 |
| GET | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{},"traceId":"b1956211450344d9baa4269408af092d"} |
| GET | `http://localhost:5173/api/v1/models` | 200 | {"code":0,"message":"ok","data":{"total":66,"items":[{"id":99,"name":"global-logistic-4ece24","model_type":"logistic","feature_set":"kamei14","trained_at":"2026-12-04T13:20:26.016418","recall":0.0,"threshold":0.5,"auc":0 |
| PUT | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{"last_repository":"999999","sidebar_collapsed":"false","theme":"light"},"traceId":"933dcd6adf3a4d6cb1c8746aef338a37"} |

## US-S2 提交详情

- 页面地址：`http://localhost:5173/?view=detail&repo=8&commit=deadbeefdeadbeefdeadbeef`
- 截图：`usability_s2_提交详情.png`
- 接口调用数：9

| 方法 | URL | 状态 | 响应体开头 |
| --- | --- | --- | --- |
| GET | `http://localhost:5173/api/v1/health` | 200 | {"code":0,"message":"ok","data":{"status":"ok","app":"JIT Defect Prediction API","version":"0.1.0","database":"ok"},"traceId":"8cecb4fb916e490a9877e264254423c4"} |
| GET | `http://localhost:5173/api/v1/auth/me` | 200 | {"code":0,"message":"ok","data":{"id":95,"username":"usab_1796734990739","display_name":"usab_1796734990739","created_at":"2026-12-08T13:03:10"},"traceId":"939cd90dae734c2db36db5be6d2bbf1e"} |
| GET | `http://localhost:5173/api/v1/health` | 200 | {"code":0,"message":"ok","data":{"status":"ok","app":"JIT Defect Prediction API","version":"0.1.0","database":"ok"},"traceId":"20f3cd58fcf74b06a90ba0b4ed9f9eb8"} |
| GET | `http://localhost:5173/api/v1/auth/me` | 200 | {"code":0,"message":"ok","data":{"id":95,"username":"usab_1796734990739","display_name":"usab_1796734990739","created_at":"2026-12-08T13:03:10"},"traceId":"6afaf5999c384f079bec453d9545afc0"} |
| GET | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{"last_repository":"999999","sidebar_collapsed":"false","theme":"light"},"traceId":"868ef518290345229271438c61d2bda8"} |
| GET | `http://localhost:5173/api/v1/repositories?page=1&size=100` | 200 | {"code":0,"message":"ok","data":{"total":5,"page":1,"size":100,"items":[{"id":8,"sequence_no":5,"url":"https://github.com/apache/activemq.git","default_branch":null,"max_commits":2000,"feature_sets":["kamei14"],"threshol |
| GET | `http://localhost:5173/api/v1/commits/deadbeefdeadbeefdeadbeef?method=shap` | 404 | {"code":"COMMIT_NOT_FOUND","message":"提交哈希不存在","data":null,"traceId":"43a20f4caf9249018cb7abde80e44497"} |
| GET | `http://localhost:5173/api/v1/commits/deadbeefdeadbeefdeadbeef?method=shap` | 404 | {"code":"COMMIT_NOT_FOUND","message":"提交哈希不存在","data":null,"traceId":"ba34ce61538b43e8acbfba82f2bec2a2"} |
| PUT | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{"last_repository":"8","sidebar_collapsed":"false","theme":"light"},"traceId":"29e6e1ad610c4faf8db349b55e549dbc"} |

## US-S3 风险提交

- 页面地址：`http://localhost:5173/?view=risks&repo=8&level=HIGH`
- 截图：`usability_s3_风险提交.png`
- 接口调用数：13

| 方法 | URL | 状态 | 响应体开头 |
| --- | --- | --- | --- |
| GET | `http://localhost:5173/api/v1/health` | 200 | {"code":0,"message":"ok","data":{"status":"ok","app":"JIT Defect Prediction API","version":"0.1.0","database":"ok"},"traceId":"30dac10ea01d42c2b5258ac5bfd014c9"} |
| GET | `http://localhost:5173/api/v1/auth/me` | 200 | {"code":0,"message":"ok","data":{"id":95,"username":"usab_1796734990739","display_name":"usab_1796734990739","created_at":"2026-12-08T13:03:10"},"traceId":"d2c1f7a6296a4bcfadb3c08aee84ff4e"} |
| GET | `http://localhost:5173/api/v1/health` | 200 | {"code":0,"message":"ok","data":{"status":"ok","app":"JIT Defect Prediction API","version":"0.1.0","database":"ok"},"traceId":"d99b3c9af88d4b438b687d13a63e89d3"} |
| GET | `http://localhost:5173/api/v1/auth/me` | 200 | {"code":0,"message":"ok","data":{"id":95,"username":"usab_1796734990739","display_name":"usab_1796734990739","created_at":"2026-12-08T13:03:10"},"traceId":"695af60a7de74a9fa5b3bc36d1c02189"} |
| GET | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{"last_repository":"8","sidebar_collapsed":"false","theme":"light"},"traceId":"8b06bf0c6061436f835ff5e6a8ee9e87"} |
| GET | `http://localhost:5173/api/v1/repositories?page=1&size=100` | 200 | {"code":0,"message":"ok","data":{"total":5,"page":1,"size":100,"items":[{"id":8,"sequence_no":5,"url":"https://github.com/apache/activemq.git","default_branch":null,"max_commits":2000,"feature_sets":["kamei14"],"threshol |
| GET | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{"last_repository":"8","sidebar_collapsed":"false","theme":"light"},"traceId":"fd3beda5a1ad4913994e78a3d8735c2c"} |
| GET | `http://localhost:5173/api/v1/models` | 200 |  |
| GET | `http://localhost:5173/api/v1/repositories/8/predictions?sort=risk_desc&risk_level=HIGH&page=1&size=20` | 200 | {"code":0,"message":"ok","data":{"total":89,"page":1,"size":20,"model_run_id":7,"model_scope":"repo","model_source_repository_id":8,"items":[{"commit_hash":"172c79de6ddb7249126b9d09c31a167bdf4361a1","author":"Matt Pavlov |
| GET | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{"last_repository":"8","sidebar_collapsed":"false","theme":"light"},"traceId":"f9d1460ff6f24b139b1ae4667944d169"} |
| GET | `http://localhost:5173/api/v1/models` | 200 | {"code":0,"message":"ok","data":{"total":66,"items":[{"id":99,"name":"global-logistic-4ece24","model_type":"logistic","feature_set":"kamei14","trained_at":"2026-12-04T13:20:26.016418","recall":0.0,"threshold":0.5,"auc":0 |
| GET | `http://localhost:5173/api/v1/repositories/8/predictions?sort=risk_desc&risk_level=HIGH&page=1&size=20` | 200 | {"code":0,"message":"ok","data":{"total":89,"page":1,"size":20,"model_run_id":7,"model_scope":"repo","model_source_repository_id":8,"items":[{"commit_hash":"172c79de6ddb7249126b9d09c31a167bdf4361a1","author":"Matt Pavlov |

## US-S4 风险提交

- 页面地址：`http://localhost:5173/?view=risks&repo=8`
- 截图：`usability_s4_风险提交.png`
- 接口调用数：14

| 方法 | URL | 状态 | 响应体开头 |
| --- | --- | --- | --- |
| GET | `http://localhost:5173/api/v1/health` | 200 | {"code":0,"message":"ok","data":{"status":"ok","app":"JIT Defect Prediction API","version":"0.1.0","database":"ok"},"traceId":"267da4d9c8994cedbb515210da17a1f9"} |
| GET | `http://localhost:5173/api/v1/auth/me` | 200 | {"code":0,"message":"ok","data":{"id":95,"username":"usab_1796734990739","display_name":"usab_1796734990739","created_at":"2026-12-08T13:03:10"},"traceId":"7802bdcaa49840a2a2e9a3812887cd3a"} |
| GET | `http://localhost:5173/api/v1/health` | 200 | {"code":0,"message":"ok","data":{"status":"ok","app":"JIT Defect Prediction API","version":"0.1.0","database":"ok"},"traceId":"e359868e77ed48f58ed8e72cea9c6de4"} |
| GET | `http://localhost:5173/api/v1/auth/me` | 200 | {"code":0,"message":"ok","data":{"id":95,"username":"usab_1796734990739","display_name":"usab_1796734990739","created_at":"2026-12-08T13:03:10"},"traceId":"bca84faa56ef4f27ad0610ae2a4f6de7"} |
| GET | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{"last_repository":"8","sidebar_collapsed":"false","theme":"light"},"traceId":"1425dcf14d2a4ed8af6165977e96ea12"} |
| GET | `http://localhost:5173/api/v1/repositories?page=1&size=100` | 200 | {"code":0,"message":"ok","data":{"total":5,"page":1,"size":100,"items":[{"id":8,"sequence_no":5,"url":"https://github.com/apache/activemq.git","default_branch":null,"max_commits":2000,"feature_sets":["kamei14"],"threshol |
| GET | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{"last_repository":"8","sidebar_collapsed":"false","theme":"light"},"traceId":"691a82e8f9c7476bacc1a6d465989f09"} |
| GET | `http://localhost:5173/api/v1/models` | 200 |  |
| GET | `http://localhost:5173/api/v1/repositories/8/predictions?sort=risk_desc&page=1&size=20` | 200 | {"code":0,"message":"ok","data":{"total":2010,"page":1,"size":20,"model_run_id":7,"model_scope":"repo","model_source_repository_id":8,"items":[{"commit_hash":"172c79de6ddb7249126b9d09c31a167bdf4361a1","author":"Matt Pavl |
| GET | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{"last_repository":"8","sidebar_collapsed":"false","theme":"light"},"traceId":"f7072caa66514cb4bb06ab72f81355b3"} |
| GET | `http://localhost:5173/api/v1/models` | 200 | {"code":0,"message":"ok","data":{"total":66,"items":[{"id":99,"name":"global-logistic-4ece24","model_type":"logistic","feature_set":"kamei14","trained_at":"2026-12-04T13:20:26.016418","recall":0.0,"threshold":0.5,"auc":0 |
| GET | `http://localhost:5173/api/v1/repositories/8/predictions?sort=risk_desc&page=1&size=20` | 200 | {"code":0,"message":"ok","data":{"total":2010,"page":1,"size":20,"model_run_id":7,"model_scope":"repo","model_source_repository_id":8,"items":[{"commit_hash":"172c79de6ddb7249126b9d09c31a167bdf4361a1","author":"Matt Pavl |

## US-S5 模型训练

- 页面地址：`http://localhost:5173/?view=training&repo=8`
- 截图：`usability_s5_模型训练.png`
- 接口调用数：15

| 方法 | URL | 状态 | 响应体开头 |
| --- | --- | --- | --- |
| GET | `http://localhost:5173/api/v1/health` | 200 | {"code":0,"message":"ok","data":{"status":"ok","app":"JIT Defect Prediction API","version":"0.1.0","database":"ok"},"traceId":"5d75f4ea06eb4b25809afb3c4ad24297"} |
| GET | `http://localhost:5173/api/v1/auth/me` | 200 | {"code":0,"message":"ok","data":{"id":95,"username":"usab_1796734990739","display_name":"usab_1796734990739","created_at":"2026-12-08T13:03:10"},"traceId":"33a19c0f64af4a889d06644a3071d6cd"} |
| GET | `http://localhost:5173/api/v1/health` | 200 | {"code":0,"message":"ok","data":{"status":"ok","app":"JIT Defect Prediction API","version":"0.1.0","database":"ok"},"traceId":"2622d778005945279355f673ec013e40"} |
| GET | `http://localhost:5173/api/v1/auth/me` | 200 | {"code":0,"message":"ok","data":{"id":95,"username":"usab_1796734990739","display_name":"usab_1796734990739","created_at":"2026-12-08T13:03:10"},"traceId":"e4447a668d2b4ea787b5eb012ee1fd54"} |
| GET | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{"last_repository":"8","sidebar_collapsed":"false","theme":"light"},"traceId":"6e1cffd39e7540898eb0d0e586ffa355"} |
| GET | `http://localhost:5173/api/v1/repositories?page=1&size=100` | 200 | {"code":0,"message":"ok","data":{"total":5,"page":1,"size":100,"items":[{"id":8,"sequence_no":5,"url":"https://github.com/apache/activemq.git","default_branch":null,"max_commits":2000,"feature_sets":["kamei14"],"threshol |
| GET | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{"last_repository":"8","sidebar_collapsed":"false","theme":"light"},"traceId":"045e7388c54c46789dacab49443b3b7f"} |
| GET | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{"last_repository":"8","sidebar_collapsed":"false","theme":"light"},"traceId":"6f72601788ac41beb5663af14faab63a"} |
| GET | `http://localhost:5173/api/v1/datasets` | 200 | {"code":0,"message":"ok","data":{"total":2,"items":[{"id":2,"dataset_key":"upload-e5c767d783b1","name":"bugzilla","source_url":null,"label_scheme":"bug","sample_count":4620,"quality_note":"共 4620 行；有效 4620；无效 0；重复 0；正例 1 |
| GET | `http://localhost:5173/api/v1/algorithms` | 200 | {"code":0,"message":"ok","data":{"total":8,"algorithms":[{"key":"logistic","name":"逻辑回归","category":"classic","description":"线性基线，可解释性强，适合小样本与快速对比。","params":[{"key":"C","name":"C","label":"C","type":"float","default":1. |
| GET | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{"last_repository":"8","sidebar_collapsed":"false","theme":"light"},"traceId":"c2bcfc7f84a944ddb66336a1929813d7"} |
| GET | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{"last_repository":"8","sidebar_collapsed":"false","theme":"light"},"traceId":"64c997a4db7a4abead8ffca9ac3c7543"} |

## US-S6 数据集

- 页面地址：`http://localhost:5173/?view=datasets&repo=8`
- 截图：`usability_s6_数据集.png`
- 接口调用数：19

| 方法 | URL | 状态 | 响应体开头 |
| --- | --- | --- | --- |
| GET | `http://localhost:5173/api/v1/health` | 200 | {"code":0,"message":"ok","data":{"status":"ok","app":"JIT Defect Prediction API","version":"0.1.0","database":"ok"},"traceId":"6f483bf0c1794b8a8dcc411512dc536f"} |
| GET | `http://localhost:5173/api/v1/auth/me` | 200 | {"code":0,"message":"ok","data":{"id":95,"username":"usab_1796734990739","display_name":"usab_1796734990739","created_at":"2026-12-08T13:03:10"},"traceId":"facf59a868004ced8d01072efbd107a2"} |
| GET | `http://localhost:5173/api/v1/health` | 200 | {"code":0,"message":"ok","data":{"status":"ok","app":"JIT Defect Prediction API","version":"0.1.0","database":"ok"},"traceId":"a3a958bd41a4466696e23d3d218e7957"} |
| GET | `http://localhost:5173/api/v1/auth/me` | 200 | {"code":0,"message":"ok","data":{"id":95,"username":"usab_1796734990739","display_name":"usab_1796734990739","created_at":"2026-12-08T13:03:10"},"traceId":"e5f91429e5fa414c82a7186f03e6a72f"} |
| GET | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{"last_repository":"8","sidebar_collapsed":"false","theme":"light"},"traceId":"5008eba6ab334ed3a3df2cd15cb23961"} |
| GET | `http://localhost:5173/api/v1/repositories?page=1&size=100` | 200 | {"code":0,"message":"ok","data":{"total":5,"page":1,"size":100,"items":[{"id":8,"sequence_no":5,"url":"https://github.com/apache/activemq.git","default_branch":null,"max_commits":2000,"feature_sets":["kamei14"],"threshol |
| GET | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{"last_repository":"8","sidebar_collapsed":"false","theme":"light"},"traceId":"8ed9a2d529df450fa0bfceb7e020a510"} |
| GET | `http://localhost:5173/api/v1/repositories/8/samples?page=1&size=20&feature_set=kamei14&labeled_only=false` | 200 | {"code":0,"message":"ok","data":{"total":2010,"page":1,"size":20,"items":[{"commit_hash":"26eab53723b11b82d3e6439950777b51182b6203","author":"Bernd","committed_at":"2017-02-16T20:16:36","label":false,"defect_type":null," |
| GET | `http://localhost:5173/api/v1/repositories/8/sample-stats?feature_set=kamei14` | 200 |  |
| GET | `http://localhost:5173/api/v1/repositories/8/label-stats?granularity=year` | 200 |  |
| GET | `http://localhost:5173/api/v1/repositories/8/feature-distribution?feature=f7_lt&stage=before&bins=10` | 200 | {"code":0,"message":"ok","data":{"feature":"f7_lt","stage":"before","available":true,"reason":null,"total":2010,"bins":[{"from":0.0,"to":120.0,"count":200},{"from":120.0,"to":256.0,"count":200},{"from":256.0,"to":539.0," |
| GET | `http://localhost:5173/api/v1/repositories/8/feature-distribution?feature=f7_lt&stage=after&bins=10` | 200 | {"code":0,"message":"ok","data":{"feature":"f7_lt","stage":"after","available":true,"reason":null,"total":2010,"bins":[{"from":0.0,"to":120.0,"count":200},{"from":120.0,"to":256.0,"count":200},{"from":256.0,"to":539.0,"c |

## US-S7 预测

- 页面地址：`http://localhost:5173/?view=predict&repo=8`
- 截图：`usability_s7_预测.png`
- 接口调用数：13

| 方法 | URL | 状态 | 响应体开头 |
| --- | --- | --- | --- |
| GET | `http://localhost:5173/api/v1/health` | 200 | {"code":0,"message":"ok","data":{"status":"ok","app":"JIT Defect Prediction API","version":"0.1.0","database":"ok"},"traceId":"f88fedfd47984b3bb48ee66a75f94605"} |
| GET | `http://localhost:5173/api/v1/auth/me` | 200 | {"code":0,"message":"ok","data":{"id":95,"username":"usab_1796734990739","display_name":"usab_1796734990739","created_at":"2026-12-08T13:03:10"},"traceId":"8151ee395fd347998f37ebd0534133be"} |
| GET | `http://localhost:5173/api/v1/health` | 200 | {"code":0,"message":"ok","data":{"status":"ok","app":"JIT Defect Prediction API","version":"0.1.0","database":"ok"},"traceId":"3c27d996beda4d4682dd722ab35c5df0"} |
| GET | `http://localhost:5173/api/v1/auth/me` | 200 | {"code":0,"message":"ok","data":{"id":95,"username":"usab_1796734990739","display_name":"usab_1796734990739","created_at":"2026-12-08T13:03:10"},"traceId":"3d0b865c3bbd4f7a8250b2ababbcbdb1"} |
| GET | `http://localhost:5173/api/v1/repositories?page=1&size=100` | 200 | {"code":0,"message":"ok","data":{"total":5,"page":1,"size":100,"items":[{"id":8,"sequence_no":5,"url":"https://github.com/apache/activemq.git","default_branch":null,"max_commits":2000,"feature_sets":["kamei14"],"threshol |
| GET | `http://localhost:5173/api/v1/models` | 200 | {"code":0,"message":"ok","data":{"total":66,"items":[{"id":99,"name":"global-logistic-4ece24","model_type":"logistic","feature_set":"kamei14","trained_at":"2026-12-04T13:20:26.016418","recall":0.0,"threshold":0.5,"auc":0 |
| GET | `http://localhost:5173/api/v1/datasets` | 200 | {"code":0,"message":"ok","data":{"total":2,"items":[{"id":2,"dataset_key":"upload-e5c767d783b1","name":"bugzilla","source_url":null,"label_scheme":"bug","sample_count":4620,"quality_note":"共 4620 行；有效 4620；无效 0；重复 0；正例 1 |
| GET | `http://localhost:5173/api/v1/repositories?page=1&size=100` | 200 | {"code":0,"message":"ok","data":{"total":5,"page":1,"size":100,"items":[{"id":8,"sequence_no":5,"url":"https://github.com/apache/activemq.git","default_branch":null,"max_commits":2000,"feature_sets":["kamei14"],"threshol |
| GET | `http://localhost:5173/api/v1/models` | 200 | {"code":0,"message":"ok","data":{"total":66,"items":[{"id":99,"name":"global-logistic-4ece24","model_type":"logistic","feature_set":"kamei14","trained_at":"2026-12-04T13:20:26.016418","recall":0.0,"threshold":0.5,"auc":0 |
| GET | `http://localhost:5173/api/v1/datasets` | 200 | {"code":0,"message":"ok","data":{"total":2,"items":[{"id":2,"dataset_key":"upload-e5c767d783b1","name":"bugzilla","source_url":null,"label_scheme":"bug","sample_count":4620,"quality_note":"共 4620 行；有效 4620；无效 0；重复 0；正例 1 |
| GET | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{"last_repository":"8","sidebar_collapsed":"false","theme":"light"},"traceId":"022ab8f4eeb548b0ac4ddae1606e9014"} |
| GET | `http://localhost:5173/api/v1/repositories?page=1&size=100` | 200 | {"code":0,"message":"ok","data":{"total":5,"page":1,"size":100,"items":[{"id":8,"sequence_no":5,"url":"https://github.com/apache/activemq.git","default_branch":null,"max_commits":2000,"feature_sets":["kamei14"],"threshol |

## US-S8 提交详情

- 页面地址：`http://localhost:5173/?view=detail&repo=8&commit=172c79de6ddb7249126b9d09c31a167bdf4361a1`
- 截图：`usability_s8_提交详情.png`
- 接口调用数：13

| 方法 | URL | 状态 | 响应体开头 |
| --- | --- | --- | --- |
| GET | `http://localhost:5173/api/v1/health` | 200 | {"code":0,"message":"ok","data":{"status":"ok","app":"JIT Defect Prediction API","version":"0.1.0","database":"ok"},"traceId":"fc11029eaf564311b991c618aa2167c2"} |
| GET | `http://localhost:5173/api/v1/auth/me` | 200 | {"code":0,"message":"ok","data":{"id":95,"username":"usab_1796734990739","display_name":"usab_1796734990739","created_at":"2026-12-08T13:03:10"},"traceId":"fae82f8cc5374b649045698372fc4e4c"} |
| GET | `http://localhost:5173/api/v1/health` | 200 | {"code":0,"message":"ok","data":{"status":"ok","app":"JIT Defect Prediction API","version":"0.1.0","database":"ok"},"traceId":"99c1ce2431d44985a8898e7beb076d21"} |
| GET | `http://localhost:5173/api/v1/auth/me` | 200 | {"code":0,"message":"ok","data":{"id":95,"username":"usab_1796734990739","display_name":"usab_1796734990739","created_at":"2026-12-08T13:03:10"},"traceId":"c337ace791244a8eb3b326c9e47285fb"} |
| GET | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{"last_repository":"8","sidebar_collapsed":"false","theme":"light"},"traceId":"2f7d9fe90b994e4ab996b3dcb4ca6129"} |
| GET | `http://localhost:5173/api/v1/repositories?page=1&size=100` | 200 | {"code":0,"message":"ok","data":{"total":5,"page":1,"size":100,"items":[{"id":8,"sequence_no":5,"url":"https://github.com/apache/activemq.git","default_branch":null,"max_commits":2000,"feature_sets":["kamei14"],"threshol |
| GET | `http://localhost:5173/api/v1/commits/172c79de6ddb7249126b9d09c31a167bdf4361a1?method=shap` | 200 | {"code":0,"message":"ok","data":{"commit_hash":"172c79de6ddb7249126b9d09c31a167bdf4361a1","model_run_id":7,"risk_probability":0.9345977306365967,"risk_level":"HIGH","features":{"f1_ns":3,"f2_nd":10,"f3_nf":54,"f4_entropy |
| GET | `http://localhost:5173/api/v1/commits/172c79de6ddb7249126b9d09c31a167bdf4361a1?method=shap` | 200 | {"code":0,"message":"ok","data":{"commit_hash":"172c79de6ddb7249126b9d09c31a167bdf4361a1","model_run_id":7,"risk_probability":0.9345977306365967,"risk_level":"HIGH","features":{"f1_ns":3,"f2_nd":10,"f3_nf":54,"f4_entropy |
| PUT | `http://localhost:5173/api/v1/me/settings` | 200 | {"code":0,"message":"ok","data":{"last_repository":"8","sidebar_collapsed":"false","theme":"light"},"traceId":"034d49fd0b17469da26ddb2bcc03153c"} |
| GET | `http://localhost:5173/api/v1/commits/172c79de6ddb7249126b9d09c31a167bdf4361a1/szz?repository_id=8` | 200 | {"code":0,"message":"ok","data":{"commit_hash":"172c79de6ddb7249126b9d09c31a167bdf4361a1","labeled":true,"is_defect_introducing":false,"defect_type":null,"fix_commits":[]},"traceId":"7d0ab37d59de4095af83e90571dfb57b"} |
| GET | `http://localhost:5173/api/v1/commits/172c79de6ddb7249126b9d09c31a167bdf4361a1/localization?repository_id=8` | 200 | {"code":0,"message":"ok","data":{"commit_hash":"172c79de6ddb7249126b9d09c31a167bdf4361a1","available":false,"note":"可疑度由风险归因分摊得到，仅作评审优先级提示，不代表该行存在缺陷。","reason":"该提交没有可用的风险归因数据，无法给出行级定位","lines":[]},"traceId":"1d90386d3ff |
| GET | `http://localhost:5173/api/v1/commits/172c79de6ddb7249126b9d09c31a167bdf4361a1/szz?repository_id=8` | 200 | {"code":0,"message":"ok","data":{"commit_hash":"172c79de6ddb7249126b9d09c31a167bdf4361a1","labeled":true,"is_defect_introducing":false,"defect_type":null,"fix_commits":[]},"traceId":"5e5c02772b9c49d997140b5bb3af00c1"} |
