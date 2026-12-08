"""应用配置：统一从环境变量 / .env 读取，前缀 JIT_。"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

#: 内置开发密钥；启动时若仍在使用它，`lifespan` 会打一条告警。
DEFAULT_SECRET_KEY = "dev-secret-change-me"


class Settings(BaseSettings):
    """后端与离线分析共用的运行配置。"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_prefix="JIT_",
        extra="ignore",
    )

    app_name: str = "JIT Defect Prediction API"
    api_prefix: str = "/api/v1"
    debug: bool = False

    database_url: str = "sqlite+pysqlite:///:memory:"
    database_echo: bool = False

    default_max_commits: int = 2000
    min_max_commits: int = 100
    max_max_commits: int = 10000

    #: 缺陷判定阈值：概率大于等于该值判为有缺陷（HIGH），否则无缺陷（LOW）。
    #:
    #: 老师验收口径为 0.5；仓库可通过 `PUT /repositories/{id}/threshold` 覆盖。
    defect_threshold: float = 0.5

    page_size_default: int = 20
    page_size_max: int = 100

    hf_endpoint: str = "https://hf-mirror.com"

    # ---- 登录（B1） ----
    #: token 的 HMAC 密钥；生产环境必须通过 `JIT_SECRET_KEY` 覆盖。
    secret_key: str = DEFAULT_SECRET_KEY
    #: 登录 token 有效期（小时）。
    token_ttl_hours: int = 24

    # ---- 租户隔离（见 openspec/changes/add-tenant-isolation） ----
    #: 是否按账号隔离数据。默认开启；出问题时设为 false 可退回升级前的全量可见行为
    #: （数据本身仍带 owner_id，只是不再参与过滤，重新打开立即生效）。
    tenancy_enabled: bool = True
    #: 训练执行方式：thread = API 进程内线程（默认，单机简单）；queue = 写入任务表由
    #: `python -m app.offline.train_worker` 领取，适合多进程部署。
    training_execution: str = "thread"
    #: 同一账号允许同时跑的批次数；超过返回 409。
    training_max_per_owner: int = 2
    #: 全库允许同时跑的批次数；超过返回 409，避免把机器压死。
    training_max_concurrent: int = 4
    #: 每账号配额（数量口径）：仓库 / 数据集 / 模型。
    quota_max_repositories: int = 20
    quota_max_datasets: int = 20
    quota_max_models: int = 200

    #: 启动时清理没有对应模型记录的孤儿 `.pkl` 产物（B8）。
    #:
    #: 默认关闭：删除是破坏性操作，「库为空 / 连错库 / 目录配错」时无法区分
    #: 「孤儿」与「真实模型」，需要持久化清理的环境请显式设置
    #: `JIT_CLEANUP_ORPHANS_ON_START=true`。测试环境（pytest）始终跳过。
    cleanup_orphans_on_start: bool = False

    # ---- 定时同步（A7，图 3⑨ 最小形态） ----
    #: worker 是否定期巡检已接入仓库并拉取新提交；默认关闭，避免意外触发克隆流量。
    sync_enabled: bool = False
    #: 巡检间隔（秒），默认 30 分钟。
    sync_interval_seconds: int = 1800

    # ---- 克隆镜像（可选） ----
    #: 克隆 GitHub 仓库时改用的镜像前缀，留空表示直连。
    #:
    #: 用途：部分网络环境访问不了 github.com 主域名（代理返回 502、或被防火墙
    #: 超时），但镜像站可用。镜像的地址形式是把完整 URL 拼在前缀后面：
    #:
    #:     JIT_GIT_MIRROR_PREFIX=https://ghfast.top/
    #:     https://github.com/apache/activemq.git
    #:     → https://ghfast.top/https://github.com/apache/activemq.git
    #:
    #: **只改写实际用于克隆的地址**：`repository.url` 仍存原始 GitHub 地址，
    #: 同一份数据换网络环境后无需重新录入仓库。
    #: 只对 http(s) 地址生效，避免把自定义协议也拼上去。
    git_mirror_prefix: str = ""

    # ---- 修复建议大模型（C5，可选） ----
    #: 是否用大模型生成修复建议；默认关闭，关闭时走确定性模板，不发起任何外部请求。
    llm_enabled: bool = False
    #: OpenAI 兼容端点，如 `https://api.deepseek.com/v1`；留空即视为未配置。
    llm_base_url: str = ""
    #: API Key，只从环境变量读取；不写日志、不进响应、不入库。
    llm_api_key: str = ""
    #: 模型名，如 `deepseek-chat`。
    llm_model: str = ""
    #: 单次调用超时（秒）；超时后回落到模板，不影响详情页。
    llm_timeout_seconds: float = 8.0


@lru_cache
def get_settings() -> Settings:
    """返回进程内缓存的配置单例。"""
    return Settings()
