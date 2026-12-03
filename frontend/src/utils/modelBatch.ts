/**
 * 「刚训练」的判定，评估页与预测页共用。
 *
 * 两处对同一个词给出不同答案，用户会以为是两个功能，所以口径必须只写一次。
 *
 * 判定依据是**批次号**而不是单个模型的训练时间：同一次训练产出的 8 个模型
 * 共享 `batch_id`，整批一起算「刚训练」才说得通。若只看最新那一条的时间，
 * 同批其余 7 个会被打成历史，用户会以为它们过期了。
 * 老数据没有 `batch_id` 时退回按训练时间比对。
 */

import type { ModelRun } from "../api/models";

export interface LatestBatch {
  /** 批次 id；老数据没有批次号时为 null，此时只能按时间比 */
  batchId: string | null;
  /** 该批次里最新一条的训练时间，用于没有批次号时的比对 */
  trainedAt: string;
}

/** 找出一组模型里最近训练的那一批；这组模型都没有训练时间时返回 null。 */
export function findLatestBatch(models: ModelRun[]): LatestBatch | null {
  let newest: ModelRun | null = null;
  for (const model of models) {
    if (!model.trained_at) continue;
    if (
      newest === null ||
      model.trained_at > (newest.trained_at ?? "") ||
      (model.trained_at === newest.trained_at && model.id > newest.id)
    ) {
      newest = model;
    }
  }
  if (newest === null) return null;
  // 循环里已跳过没有训练时间的记录，这里再收窄一次，让类型也对得上
  const trainedAt = newest.trained_at;
  if (!trainedAt) return null;
  return { batchId: newest.batch_id ?? null, trainedAt };
}

/** 某条模型是否属于最近那一批。没有批次信息时一律算「不是」。 */
export function isFromLatestBatch(model: ModelRun, latest: LatestBatch | null): boolean {
  if (latest === null) return false;
  if (latest.batchId && model.batch_id) {
    return model.batch_id === latest.batchId;
  }
  return model.trained_at === latest.trainedAt;
}

/**
 * 按「训练目标」分别算出最近一批的模型 id。
 *
 * 为什么要分开算：预测页的仓库模型下拉把本仓库和别的仓库的模型放在同一组里。
 * 如果只按全局最新一批筛，可能因为别的仓库刚训完，把当前仓库的模型全藏起来，
 * 用户选中的仓库反而一个模型都没有。分开算之后，每个仓库各自保留自己最新的一批。
 *
 * 返回空集合表示这组模型都没有训练时间（很老的数据），调用方应当不过滤，
 * 否则下拉会空成一片。
 */
export function latestIdsByTarget(
  models: ModelRun[],
  targetOf: (model: ModelRun) => string,
): Map<string, Set<number>> {
  const grouped = new Map<string, ModelRun[]>();
  for (const model of models) {
    const key = targetOf(model);
    const list = grouped.get(key);
    if (list) list.push(model);
    else grouped.set(key, [model]);
  }
  const result = new Map<string, Set<number>>();
  for (const [key, list] of grouped) {
    const latest = findLatestBatch(list);
    result.set(
      key,
      latest === null
        ? new Set<number>()
        : new Set(list.filter((model) => isFromLatestBatch(model, latest)).map((model) => model.id)),
    );
  }
  return result;
}
