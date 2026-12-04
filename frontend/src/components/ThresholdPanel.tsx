import { Alert, Button, InputNumber, Slider } from "antd";

import { DEFECT_THRESHOLD } from "../utils/risk";

interface ThresholdPanelProps {
  /** 当前值（受控） */
  value: number;
  onChange: (value: number) => void;
  /** 保存中：按钮转圈且不可重复点 */
  saving?: boolean;
  onSave: () => void;
  /** 保存失败的原因；为 null 时不占位 */
  error?: string | null;
  /** 保存成功后的说明；为 null 时不占位 */
  note?: string | null;
  /** 保存按钮文案，默认「保存阈值」 */
  saveText?: string;
}

/**
 * 缺陷阈值控件：输入框 + 滑块 + 保存。
 *
 * 抽成组件而不是两页各写一份：评估页和风险提交页控制的是**同一个仓库级设置**，
 * 交互（步长、范围、marks、校验时机）一旦分叉，用户在两边看到的刻度就会不一样，
 * 会以为自己改错了地方。
 *
 * 滑块范围 0.10~0.90，输入框放宽到 0.01~0.99：滑块给的是常用区间，
 * 真需要极端值时还能在输入框里敲。两侧受同一个 value 控制，不会互相打架。
 */
export function ThresholdPanel({
  value,
  onChange,
  saving = false,
  onSave,
  error = null,
  note = null,
  saveText = "保存阈值",
}: ThresholdPanelProps) {
  return (
    <>
      <div className="threshold-panel">
        <div className="threshold-readout">
          <span className="threshold-caption">当前阈值</span>
          <InputNumber
            aria-label="缺陷阈值"
            className="threshold-input"
            min={0.01}
            max={0.99}
            step={0.01}
            precision={2}
            controls={false}
            value={value}
            onChange={(v) => onChange(Number(v ?? DEFECT_THRESHOLD))}
          />
        </div>
        <div className="threshold-slider">
          <Slider
            ariaLabelForHandle="缺陷阈值滑块"
            min={0.1}
            max={0.9}
            step={0.01}
            value={value}
            onChange={onChange}
            marks={{ 0.1: "0.10", 0.5: "0.50", 0.9: "0.90" }}
            tooltip={{ formatter: (v) => Number(v).toFixed(2) }}
          />
        </div>
        <Button type="primary" size="large" loading={saving} onClick={onSave}>
          {saveText}
        </Button>
      </div>
      {error && <Alert type="error" showIcon message={error} style={{ marginBottom: 12 }} />}
      {note && <Alert type="success" showIcon message={note} style={{ marginBottom: 12 }} />}
    </>
  );
}
