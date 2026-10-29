import { describe, expect, it } from "vitest";

import {
  MAX_COMMITS_RANGE,
  REPO_STATUS_LABELS,
  URL_MAX_LENGTH,
  hasPendingRepositories,
  isFormValid,
  removalSummary,
  repoSlug,
  isPendingStatus,
  parseMaxCommits,
  validateRepositoryForm,
} from "./repositories";
import type { RepoStatus } from "../api/types";

describe("REPO_STATUS_LABELS", () => {
  it("四种状态都有中文标签，且互不相同", () => {
    const values = Object.values(REPO_STATUS_LABELS);
    expect(values).toHaveLength(4);
    expect(new Set(values).size).toBe(4);
  });

  it("覆盖后端的 TaskStatus 全部取值", () => {
    const statuses: RepoStatus[] = ["QUEUED", "RUNNING", "DONE", "FAILED"];
    statuses.forEach((status) => expect(REPO_STATUS_LABELS[status]).toBeTruthy());
  });
});

describe("isPendingStatus", () => {
  it("QUEUED 与 RUNNING 属于处理中", () => {
    expect(isPendingStatus("QUEUED")).toBe(true);
    expect(isPendingStatus("RUNNING")).toBe(true);
  });

  it("DONE 与 FAILED 属于终态", () => {
    expect(isPendingStatus("DONE")).toBe(false);
    expect(isPendingStatus("FAILED")).toBe(false);
  });
});

describe("hasPendingRepositories", () => {
  it("空列表不再轮询", () => {
    expect(hasPendingRepositories([])).toBe(false);
  });

  it("全部终态时停止轮询", () => {
    expect(hasPendingRepositories([{ status: "DONE" }, { status: "FAILED" }])).toBe(false);
  });

  it("只要有一个未完成就继续轮询", () => {
    expect(hasPendingRepositories([{ status: "DONE" }, { status: "QUEUED" }])).toBe(true);
    expect(hasPendingRepositories([{ status: "RUNNING" }])).toBe(true);
  });
});

describe("validateRepositoryForm", () => {
  it("合法输入无错误", () => {
    expect(
      validateRepositoryForm({ url: "https://github.com/octocat/hello-world", maxCommits: "2000" }),
    ).toEqual({});
    expect(isFormValid(validateRepositoryForm({ url: "http://a.com/b", maxCommits: "" }))).toBe(true);
  });

  it("地址为空或纯空白时报错", () => {
    expect(validateRepositoryForm({ url: "", maxCommits: "" }).url).toBe("请填写仓库地址");
    expect(validateRepositoryForm({ url: "   ", maxCommits: "" }).url).toBe("请填写仓库地址");
  });

  it("地址缺少 http(s) 前缀时报错", () => {
    expect(validateRepositoryForm({ url: "github.com/a/b", maxCommits: "" }).url).toContain(
      "http:// 或 https://",
    );
    expect(validateRepositoryForm({ url: "ftp://a/b", maxCommits: "" }).url).toContain(
      "http:// 或 https://",
    );
  });

  it("地址超长时报错，边界长度合法", () => {
    const prefix = "https://github.com/";
    const exact = prefix + "a".repeat(URL_MAX_LENGTH - prefix.length);
    expect(exact).toHaveLength(URL_MAX_LENGTH);
    expect(validateRepositoryForm({ url: exact, maxCommits: "" }).url).toBeUndefined();

    const tooLong = exact + "a";
    expect(validateRepositoryForm({ url: tooLong, maxCommits: "" }).url).toContain("不能超过");
  });

  it("提交数上限留空合法（由后端使用默认值）", () => {
    expect(validateRepositoryForm({ url: "https://a.com/b", maxCommits: "" }).max_commits).toBeUndefined();
    expect(validateRepositoryForm({ url: "https://a.com/b", maxCommits: "  " }).max_commits).toBeUndefined();
  });

  it("提交数上限的合法边界", () => {
    const { min, max } = MAX_COMMITS_RANGE;
    expect(validateRepositoryForm({ url: "https://a.com/b", maxCommits: String(min) }).max_commits).toBeUndefined();
    expect(validateRepositoryForm({ url: "https://a.com/b", maxCommits: String(max) }).max_commits).toBeUndefined();
  });

  it("提交数上限越界时报错", () => {
    const { min, max } = MAX_COMMITS_RANGE;
    expect(validateRepositoryForm({ url: "https://a.com/b", maxCommits: String(min - 1) }).max_commits).toContain("之间");
    expect(validateRepositoryForm({ url: "https://a.com/b", maxCommits: String(max + 1) }).max_commits).toContain("之间");
    expect(validateRepositoryForm({ url: "https://a.com/b", maxCommits: "0" }).max_commits).toContain("之间");
    expect(validateRepositoryForm({ url: "https://a.com/b", maxCommits: "-5" }).max_commits).toContain("之间");
  });

  it("提交数上限非整数时报错", () => {
    expect(validateRepositoryForm({ url: "https://a.com/b", maxCommits: "2000.5" }).max_commits).toContain("整数");
    expect(validateRepositoryForm({ url: "https://a.com/b", maxCommits: "abc" }).max_commits).toContain("整数");
    // 回归：parseInt("12abc") 会得到 12，必须被判为非法
    expect(validateRepositoryForm({ url: "https://a.com/b", maxCommits: "2000abc" }).max_commits).toContain("整数");
  });

  it("两个字段可同时报错", () => {
    const errors = validateRepositoryForm({ url: "", maxCommits: "abc" });
    expect(errors.url).toBeTruthy();
    expect(errors.max_commits).toBeTruthy();
    expect(isFormValid(errors)).toBe(false);
  });
});

describe("parseMaxCommits", () => {
  it("留空返回 undefined，让后端使用默认值", () => {
    expect(parseMaxCommits("")).toBeUndefined();
    expect(parseMaxCommits("   ")).toBeUndefined();
  });

  it("合法整数返回数值", () => {
    expect(parseMaxCommits("2000")).toBe(2000);
    expect(parseMaxCommits(" 100 ")).toBe(100);
  });

  it("非整数返回 undefined，不产生 NaN 请求体", () => {
    expect(parseMaxCommits("abc")).toBeUndefined();
    expect(parseMaxCommits("2000.5")).toBeUndefined();
    expect(parseMaxCommits("2000abc")).toBeUndefined();
  });
});

describe("repoSlug", () => {
  it("取出 owner/name", () => {
    expect(repoSlug("https://github.com/apache/activemq")).toBe("apache/activemq");
  });

  it("去掉 .git 后缀与末尾斜杠", () => {
    expect(repoSlug("https://github.com/apache/activemq.git")).toBe("apache/activemq");
    expect(repoSlug("https://github.com/apache/activemq/")).toBe("apache/activemq");
    expect(repoSlug("https://github.com/apache/activemq.git/")).toBe("apache/activemq");
  });

  it("层级更深的地址仍只取最后两段", () => {
    expect(repoSlug("https://git.example.com/group/sub/repo.git")).toBe("sub/repo");
  });

  it("只有域名时返回域名，不带上多余的斜杠", () => {
    expect(repoSlug("https://github.com")).toBe("github.com");
    expect(repoSlug("https://example.com/")).toBe("example.com");
  });

  it("空串返回空串，不返回 undefined", () => {
    expect(repoSlug("")).toBe("");
  });
});

describe("removalSummary", () => {
  it("列出被删的各类数据", () => {
    const text = removalSummary({ commits: 600, feature_vectors: 598, predictions: 600 });
    expect(text).toBe("同时清除了 600 条提交、600 条预测、598 份特征");
  });

  it("0 的项不出现，避免堆一串 0", () => {
    expect(removalSummary({ commits: 3, feature_vectors: 0, predictions: 0 })).toBe(
      "同时清除了 3 条提交",
    );
  });

  it("全为 0 时说明该仓库本来就没有数据", () => {
    expect(removalSummary({ commits: 0, feature_vectors: 0, predictions: 0 })).toBe(
      "该仓库没有已入库的数据",
    );
  });
});
