/** 统计数字卡片：数据集页与数据集资产卡片共用同一视觉口径。 */
export function StatTile({
  label,
  value,
  hint,
}: {
  label: string;
  value: string;
  hint?: string;
}) {
  return (
    <div className="stat-tile ui-kpi">
      <span className="stat-tile-label ui-kpi-label">{label}</span>
      <strong className="stat-tile-value ui-kpi-value">{value}</strong>
      {hint && <span className="stat-tile-hint ui-kpi-hint">{hint}</span>}
    </div>
  );
}
