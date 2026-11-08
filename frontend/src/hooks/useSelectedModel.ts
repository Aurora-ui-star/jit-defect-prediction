import { findModelById } from "../api/models";
import type { ModelRun } from "../api/models";
import { setConsoleState, useConsoleState } from "../state/consoleState";

/**
 * 跨页面共用的模型选择。
 *
 * `model` 存在 URL 里，评估、预测、模型管理都读同一个 id；没有显式选择时
 * 回落到当前生效模型，再回落到清单第一条。这样用户从评估切到预测时，
 * 不需要在第二个下拉框里重新找一遍模型。
 */
export function useSelectedModel(models: ModelRun[]) {
  const { model } = useConsoleState();
  const selected =
    findModelById(models, model) ??
    models.find((item) => item.is_active) ??
    models[0] ??
    null;

  const select = (id: number) => setConsoleState({ model: id });

  return { selected, select };
}
