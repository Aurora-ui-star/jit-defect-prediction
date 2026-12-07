import { useEffect, useMemo, useState } from "react";
import { Table, Tag } from "antd";
import type { ColumnsType } from "antd/es/table";

import { fetchSamples } from "../api/samples";
import type { FeatureSet, SampleItem } from "../api/samples";
import { formatAuthor, formatDateTime } from "../utils/format";
import { LabelWithTip } from "./HelpTip";

interface SplitTableProps {
  repositoryId: number;
  featureSet: FeatureSet;
  /** 训练集条数：样本按提交时间升序，前这么多条属于训练集，其后属于测试集 */
  trainSamples: number;
  /** 测试集条数 */
  testSamples: number;
  /** 训练集比例，用于说明切点是怎么定的 */
  ratio: number | null;
}

const PAGE_SIZE = 10;

/**
 * 训练集 / 测试集的逐条明细。
 *
 * 原来这里只有一根进度条和两个数字，用户看不出「哪些提交进了训练、哪些没进」，
 * 而这是训练页最容易被误解的一处：会以为系统随机挑了两堆。
 *
 * 实际做法是按提交时间从早到晚排序后切一刀，所以只要把样本按时间列出来、
 * 逐条标上归属，切分就不再是个抽象概念。后端 `GET /repositories/{id}/samples`
 * 默认按 `committed_at` 升序返回，与训练时的排序一致。
 *
 * 归属靠**全局序号**判断，不是当前页的序号：翻到第 3 页时第 1 条仍然是第 21 条，
 * 用页内序号会让同一批数据在两页里显示出不同的归属。
 *
 * 排版上不再折叠、也不自带头部说明：外层是统一的小节容器（`.result-section`），
 * 标题与总数都由这里给出，与下面的「模型结果」共用同一套标题层级，
 * 两块内容才不会像拼在一起的两个独立卡片刻度。
 */
export function SplitTable({
  repositoryId,
  featureSet,
  trainSamples,
  testSamples,
  ratio,
}: SplitTableProps) {
  const total = trainSamples + testSamples;
  const trainPercent = total === 0 ? 0 : (trainSamples / total) * 100;
  const [page, setPage] = useState(1);
  const [items, setItems] = useState<SampleItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // 换仓库或特征集时回到第一页：页码留着会落到别的数据集的中间，
  // 用户会以为数据错乱
  useEffect(() => {
    setPage(1);
  }, [repositoryId, featureSet]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    // labeled_only：只取已标注样本。训练集切分只在已标注样本上做，
    // 混进未标注的会让序号对不上，标出来的归属就是错的。
    fetchSamples(repositoryId, {
      page,
      size: PAGE_SIZE,
      featureSet,
      labeledOnly: true,
    })
      .then((data) => {
        if (cancelled) return;
        setItems(data.items);
      })
      .catch((cause) => {
        if (cancelled) return;
        setError(cause instanceof Error ? cause.message : "样本明细加载失败");
        setItems([]);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [repositoryId, featureSet, page]);

  const columns = useMemo<ColumnsType<SampleItem>>(
    () => [
      {
        title: "序号",
        key: "index",
        width: 56,
        // 左对齐而不是居中：表头和数据从同一条竖线起，翻页时数字位数变多
        // 也不会左右晃
        render: (_: unknown, __: SampleItem, index: number) => (
          <span className="muted mono">
            {((page - 1) * PAGE_SIZE + index + 1).toString()}
          </span>
        ),
      },
      {
        title: "提交",
        dataIndex: "commit_hash",
        width: 96,
        render: (value: string) => <code className="mono">{value.slice(0, 8)}</code>,
      },
      {
        title: "提交时间",
        dataIndex: "committed_at",
        width: 160,
        render: (value: string) => <span className="mono">{formatDateTime(value)}</span>,
      },
      {
        // 唯一不给宽度的列，由它吃掉剩余空间，表格才会铺满。
        // 但作者名本身不该这么宽：「Christopher L. Shannon (cshannon)」之外
        // 大量是两三个字的名字，全给作者列会让左边挤成一堆、右边空一片。
        // 所以内容左对齐、剩余宽度留白在右侧，靠 ellipsis 兜长名字。
        title: "作者",
        dataIndex: "author",
        ellipsis: true,
        render: (value: string | null) => (
          <span title={value ?? undefined}>{formatAuthor(value)}</span>
        ),
      },
      {
        // 116 是「引入缺陷」这个三字标签加两侧内边距的宽度，再窄就会被截成「引入缺…」
        title: "标签",
        dataIndex: "label",
        width: 116,
        align: "center" as const,
        render: (value: boolean | null) =>
          value === null ? (
            <span className="muted">未标注</span>
          ) : value ? (
            <Tag color="red">引入缺陷</Tag>
          ) : (
            <Tag color="green">未引入</Tag>
          ),
      },
      {
        title: "归属",
        key: "split",
        width: 104,
        align: "center" as const,
        render: (_: unknown, __: SampleItem, index: number) => {
          const globalIndex = (page - 1) * PAGE_SIZE + index;
          const isTrain = globalIndex < trainSamples;
          return isTrain ? (
            <Tag color="blue">训练集</Tag>
          ) : (
            <Tag color="default">测试集</Tag>
          );
        },
      },
    ],
    [page, trainSamples],
  );

  return (
    <section className="result-section">
      <div className="result-section-head">
        <h3 className="result-section-title">
          <LabelWithTip label="数据切分" title="训练集与测试集是怎么分的">
            <p>
              把该样本来源下<strong>所有已标注样本按提交时间从早到晚排序</strong>，然后在
              {ratio === null ? "设定" : ` ${(ratio * 100).toFixed(0)}% `}
              的位置切一刀：
            </p>
            <ul>
              <li>
                <strong>训练集</strong>：切口之前的提交，比较早，模型从这些样本学规律；
              </li>
              <li>
                <strong>测试集</strong>：切口之后的提交，比较新，模型训练时完全没看过，
                只用来检验对没见过的提交判得准不准。
              </li>
            </ul>
            <p>
              按时间切而不用随机切，是因为真实场景就是用过去的数据预测将来的提交。
              随机切会让模型提前见过未来，指标虚高。
            </p>
          </LabelWithTip>
        </h3>
        <span className="result-section-meta">
          共 {total} 条 · 训练 {trainSamples} · 测试 {testSamples}
        </span>
      </div>

      {/* 比例条紧贴在标题下面、表格上面：它和表格的「归属」列是同一件事的
          粗看与细看，放在一起才读得通，不必再单起一段说明文字。 */}
      <div
        className="split-bar"
        role="img"
        aria-label={`训练集 ${trainSamples} 条、测试集 ${testSamples} 条`}
      >
        <span className="split-bar-train" style={{ width: `${trainPercent}%` }}>
          训练 {trainSamples}
        </span>
        <span className="split-bar-test" style={{ width: `${100 - trainPercent}%` }}>
          测试 {testSamples}
        </span>
      </div>

      {error ? (
        <p className="muted">{error}</p>
      ) : (
        <Table<SampleItem>
          rowKey="commit_hash"
          size="small"
          className="result-table"
          columns={columns}
          dataSource={items}
          loading={loading}
          pagination={{
            current: page,
            pageSize: PAGE_SIZE,
            total,
            showSizeChanger: false,
            // 总数已经写在标题右侧，这里再报一遍是重复
            showTotal: undefined,
            size: "small",
            onChange: setPage,
          }}
          locale={{ emptyText: "该仓库还没有已标注样本" }}
        />
      )}
    </section>
  );
}
