import { describe, expect, it } from "vitest";

import {
  formatRepositoryLabel,
  formatRepositoryLabelById,
  repositoryName,
} from "./repositoryLabel";

describe("仓库展示标签", () => {
  it("使用独立序号而不是数据库主键", () => {
    expect(
      formatRepositoryLabel({
        sequence_no: 5,
        url: "https://github.com/apache/activemq.git",
      }),
    ).toBe("#5 apache/activemq");
  });

  it("序号缺失时只显示仓库名，不泄露内部 id", () => {
    expect(
      formatRepositoryLabel({
        sequence_no: null,
        url: "https://github.com/eclipse-jgit/jgit.git",
      }),
    ).toBe("eclipse-jgit/jgit");
  });

  it("按内部 id 查找时仍输出稳定序号与仓库名", () => {
    const repositories = [
      {
        id: 98,
        sequence_no: 2,
        url: "https://github.com/github/gitignore.git",
      },
    ];

    expect(formatRepositoryLabelById(98, repositories)).toBe("#2 github/gitignore");
    expect(formatRepositoryLabelById(null, repositories)).toBe("全局兜底");
  });

  it("从 Git URL 中只提取 owner/name", () => {
    expect(repositoryName("https://example.com/local/modrepo.git")).toBe(
      "local/modrepo",
    );
  });
});
