// 生成 Sprint 1 答辩 PPT —— 遵循 .opencode/skills/pptx 的设计规范
const pptxgen = require("pptxgenjs");

const BG = "0E1525";
const CARD = "182238";
const CARD2 = "1F2A42";
const TEXT = "EAF0FA";
const MUTED = "8FA0BF";
const RED = "F2545B";
const BLUE = "6EA8FE";
const GREEN = "3DD68C";
const FONT = "Microsoft YaHei";
const W = 13.333, H = 7.5;

const deck = new pptxgen();
deck.layout = "LAYOUT_WIDE";
deck.author = "JIT 缺陷预测团队";
deck.title = "即时软件缺陷预测系统 · Sprint 1 汇报";

const bg = (s) => s.addShape(deck.ShapeType.rect, { x: 0, y: 0, w: W, h: H, fill: { color: BG }, line: { color: BG } });

const badge = (s, n, label) => {
  s.addShape(deck.ShapeType.roundRect, { x: 0.7, y: 0.5, w: 0.62, h: 0.62, rectRadius: 0.31, fill: { color: RED }, line: { color: RED } });
  s.addText(String(n).padStart(2, "0"), { x: 0.7, y: 0.5, w: 0.62, h: 0.62, align: "center", valign: "middle", fontFace: FONT, fontSize: 15, bold: true, color: "FFFFFF", margin: 0 });
  s.addText(label.toUpperCase(), { x: 1.45, y: 0.62, w: 8, h: 0.4, fontFace: FONT, fontSize: 11, color: MUTED, charSpacing: 2, margin: 0 });
};

const title = (s, value, sub) => {
  s.addText(value, { x: 0.7, y: 1.15, w: 11.9, h: 0.8, fontFace: FONT, fontSize: 32, bold: true, color: TEXT, margin: 0 });
  if (sub) s.addText(sub, { x: 0.7, y: 1.95, w: 11.9, h: 0.4, fontFace: FONT, fontSize: 14, color: MUTED, margin: 0 });
};

const card = (s, x, y, w, h, color = CARD) => {
  s.addShape(deck.ShapeType.roundRect, { x, y, w, h, rectRadius: 0.1, fill: { color }, line: { color: CARD2, width: 0.75 } });
};

const page = (s, n) => s.addText(`${String(n).padStart(2, "0")} / 14   ·   即时软件缺陷预测`, { x: 9.4, y: 6.95, w: 3.2, h: 0.3, align: "right", fontFace: FONT, fontSize: 9, color: "5C6B85", margin: 0 });

// ---------- P1 封面 ----------
{
  const s = deck.addSlide();
  bg(s);
  s.addShape(deck.ShapeType.ellipse, { x: -2.2, y: -2.6, w: 7.5, h: 7.5, fill: { color: "16203A" }, line: { color: "16203A" } });
  s.addShape(deck.ShapeType.ellipse, { x: 9.6, y: 3.6, w: 6.5, h: 6.5, fill: { color: "1A2745" }, line: { color: "1A2745" } });
  s.addText("即时软件缺陷预测系统", { x: 0.9, y: 1.9, w: 11.5, h: 1.0, fontFace: FONT, fontSize: 48, bold: true, color: TEXT, margin: 0 });
  s.addText("在合并前拦住高风险提交", { x: 0.9, y: 3.0, w: 11.5, h: 0.6, fontFace: FONT, fontSize: 24, color: RED, margin: 0 });
  s.addShape(deck.ShapeType.line, { x: 0.9, y: 3.95, w: 2.2, h: 0, line: { color: RED, width: 3 } });
  s.addText("Sprint 1 汇报", { x: 0.9, y: 4.35, w: 6, h: 0.4, fontFace: FONT, fontSize: 16, bold: true, color: TEXT, margin: 0 });
  s.addText("吴琦 · 苏雪燕 · 云泓宇 · 韦东川", { x: 0.9, y: 4.85, w: 9, h: 0.4, fontFace: FONT, fontSize: 14, color: MUTED, margin: 0 });
  s.addText("2026.10", { x: 10.8, y: 6.7, w: 1.8, h: 0.4, align: "right", fontFace: FONT, fontSize: 12, color: "5C6B85", margin: 0 });
}

// ---------- P2 问题 ----------
{
  const s = deck.addSlide();
  bg(s); badge(s, 1, "Problem");
  title(s, "代码评审，靠的是经验", "缺陷往往在合并之后才被发现");
  const items = [
    ["先看哪个？", "没有量化依据，全凭直觉"],
    ["发现太晚？", "缺陷常在上线后才暴露"],
    ["说不清原因", "只知道有 bug，不知道为什么"],
  ];
  items.forEach(([h, d], i) => {
    const x = 0.7 + 4.05 * i;
    card(s, x, 2.65, 3.75, 1.9);
    s.addShape(deck.ShapeType.ellipse, { x: x + 0.3, y: 2.95, w: 0.5, h: 0.5, fill: { color: RED }, line: { color: RED } });
    s.addText("!", { x: x + 0.3, y: 2.95, w: 0.5, h: 0.5, align: "center", valign: "middle", fontFace: FONT, fontSize: 16, bold: true, color: "FFFFFF", margin: 0 });
    s.addText(h, { x: x + 0.95, y: 2.98, w: 2.6, h: 0.4, fontFace: FONT, fontSize: 17, bold: true, color: TEXT, margin: 0 });
    s.addText(d, { x: x + 0.3, y: 3.6, w: 3.15, h: 0.7, fontFace: FONT, fontSize: 13, color: MUTED, margin: 0 });
  });
  s.addText("目标用户：代码评审员 · 技术负责人 · 质量工程师", { x: 0.7, y: 5.1, w: 11.9, h: 0.4, fontFace: FONT, fontSize: 15, color: BLUE, margin: 0 });
  page(s, 2);
}

// ---------- P3 价值 ----------
{
  const s = deck.addSlide();
  bg(s); badge(s, 2, "Value");
  title(s, "把质量保障，提前到合并之前", "质量左移：从事后修 bug 到事前预警");
  const items = [
    ["省时间", "只审最可疑的 5%", BLUE],
    ["可解释", "说清是哪几个特征推高了风险", GREEN],
    ["可追溯", "模型 → 特征 → 提交，链路完整", RED],
  ];
  items.forEach(([h, d, c], i) => {
    const x = 0.7 + 4.05 * i;
    card(s, x, 2.8, 3.75, 2.0);
    s.addShape(deck.ShapeType.rect, { x: x + 0.3, y: 3.1, w: 0.5, h: 0.08, fill: { color: c }, line: { color: c } });
    s.addText(h, { x: x + 0.3, y: 3.35, w: 3.1, h: 0.45, fontFace: FONT, fontSize: 20, bold: true, color: TEXT, margin: 0 });
    s.addText(d, { x: x + 0.3, y: 3.9, w: 3.1, h: 0.7, fontFace: FONT, fontSize: 13, color: MUTED, margin: 0 });
  });
  page(s, 3);
}

// ---------- P4 全貌 ----------
{
  const s = deck.addSlide();
  bg(s); badge(s, 3, "How it works");
  title(s, "一条链路，从仓库到风险", "离线处理耗时任务，在线只做毫秒级查询");
  const steps = ["接入仓库", "解析标注", "特征提取", "模型训练", "批量预测", "前端展示"];
  steps.forEach((st, i) => {
    const x = 0.55 + 2.06 * i;
    card(s, x, 2.6, 1.72, 1.15, i === 5 ? RED : CARD);
    s.addText(st, { x, y: 2.95, w: 1.72, h: 0.45, align: "center", fontFace: FONT, fontSize: 14, bold: true, color: i === 5 ? "FFFFFF" : TEXT, margin: 0 });
    if (i < 5) s.addText("›", { x: x + 1.74, y: 2.88, w: 0.3, h: 0.5, fontFace: FONT, fontSize: 20, color: "43537A", margin: 0 });
  });
  card(s, 0.7, 4.3, 11.9, 1.5, CARD);
  s.addText("在线只读 / 离线只写", { x: 1.0, y: 4.55, w: 5, h: 0.4, fontFace: FONT, fontSize: 16, bold: true, color: BLUE, margin: 0 });
  s.addText("面试接口与 worker 通过数据库队列解耦：长任务不阻塞接口，worker 崩溃不影响在线服务。", { x: 1.0, y: 5.05, w: 11.3, h: 0.5, fontFace: FONT, fontSize: 13, color: MUTED, margin: 0 });
  page(s, 4);
}

// ---------- P5 架构决策 ----------
{
  const s = deck.addSlide();
  bg(s); badge(s, 4, "Decisions");
  title(s, "四个关键取舍", "每一个都来自踩过的坑");
  const items = [
    ["离线写 / 在线读", "长任务不阻塞接口", "分析一次要几分钟，放在 HTTP 请求里会超时"],
    ["每仓库独立建模", "避免跨仓库分布差异", "代码风格、缺陷模式不同，串用模型会失真"],
    ["增量分析", "重复分析 8 分钟 → 25 秒", "特征与语义向量落库复用，只算新提交"],
    ["两套特征集", "同台对比，结论可复现", "14 维专家与 +语义两套，同一批模型、同一份切分"],
  ];
  items.forEach(([h, t, d], i) => {
    const x = 0.7 + 6.0 * (i % 2);
    const y = 2.4 + 2.0 * Math.floor(i / 2);
    card(s, x, y, 5.6, 1.75);
    s.addText(String(i + 1), { x: x + 0.25, y: y + 0.2, w: 0.5, h: 0.4, fontFace: FONT, fontSize: 22, bold: true, color: "2D3B5C", margin: 0 });
    s.addText(h, { x: x + 0.85, y: y + 0.18, w: 4.4, h: 0.4, fontFace: FONT, fontSize: 16, bold: true, color: TEXT, margin: 0 });
    s.addText(t, { x: x + 0.85, y: y + 0.62, w: 4.4, h: 0.35, fontFace: FONT, fontSize: 12, color: BLUE, margin: 0 });
    s.addText(d, { x: x + 0.85, y: y + 1.0, w: 4.4, h: 0.55, fontFace: FONT, fontSize: 11.5, color: MUTED, margin: 0 });
  });
  page(s, 5);
}

// ---------- P6 场景 ----------
{
  const s = deck.addSlide();
  bg(s); badge(s, 5, "Demo");
  title(s, "一次完整的使用", "四步看到结果");
  const steps = [
    ["01", "接入仓库", "填写地址，可选提交上限"],
    ["02", "查看进度", "真实阶段 + 百分比 + 心跳"],
    ["03", "浏览风险", "按概率排序，红黄绿分级"],
    ["04", "读懂原因", "14 维特征 + SHAP 归因"],
  ];
  steps.forEach(([n, h, d], i) => {
    const x = 0.7 + 3.05 * i;
    card(s, x, 2.5, 2.85, 2.7);
    s.addText(n, { x: x + 0.25, y: 2.7, w: 1, h: 0.7, fontFace: FONT, fontSize: 34, bold: true, color: "2D3B5C", margin: 0 });
    s.addText(h, { x: x + 0.25, y: 3.45, w: 2.4, h: 0.4, fontFace: FONT, fontSize: 16, bold: true, color: TEXT, margin: 0 });
    s.addText(d, { x: x + 0.25, y: 3.95, w: 2.4, h: 0.9, fontFace: FONT, fontSize: 12.5, color: MUTED, margin: 0 });
  });
  page(s, 6);
}

// ---------- P7 特征亮点（native chart） ----------
{
  const s = deck.addSlide();
  bg(s); badge(s, 6, "Feature");
  title(s, "深层语义特征，提升 21 个百分点", "同一份时间切分、同一批模型，只改特征集");
  s.addChart(deck.ChartType.bar, [{ name: "AUC", labels: ["仅 14 维", "14 维 + 语义"], values: [0.539, 0.744] }], {
    x: 0.9, y: 2.5, w: 6.4, h: 3.4,
    barDir: "col", showTitle: false, showValue: true, dataLabelPosition: "outEnd",
    dataLabelColor: TEXT, dataLabelFontSize: 16, dataLabelFontFace: FONT,
    chartColors: ["43537A", RED],
    catAxisLabelColor: MUTED, valAxisLabelColor: MUTED, catAxisLabelFontSize: 13, valAxisLabelFontSize: 11,
    valGridLine: { color: "223050", size: 0.5 }, catGridLine: { style: "none" },
    showLegend: false, valAxisMinVal: 0, valAxisMaxVal: 0.9,
  });
  card(s, 7.8, 2.6, 4.7, 1.5);
  s.addText("+0.21", { x: 8.0, y: 2.75, w: 4.3, h: 0.8, fontFace: FONT, fontSize: 44, bold: true, color: GREEN, margin: 0 });
  s.addText("AUC 从 0.539 提升到 0.744", { x: 8.0, y: 3.55, w: 4.3, h: 0.4, fontFace: FONT, fontSize: 13, color: MUTED, margin: 0 });
  s.addText("14 维 Kamei 专家特征 + 768 维 CodeBERT 语义向量 = 782 维输入", { x: 7.8, y: 4.4, w: 4.8, h: 0.9, fontFace: FONT, fontSize: 12, color: MUTED, margin: 0 });
  page(s, 7);
}

// ---------- P8 模型 ----------
{
  const s = deck.addSlide();
  bg(s); badge(s, 7, "Models");
  title(s, "8 种模型，两类指标", "满足课程「≥2 类、≥8 种」要求");
  const names = ["逻辑回归", "随机森林", "XGBoost", "朴素贝叶斯", "DNN", "LSTM", "CNN", "Transformer"];
  names.forEach((n, i) => {
    const x = 0.7 + 1.55 * i;
    card(s, x, 2.4, 1.38, 0.95, i < 4 ? CARD : CARD2);
    s.addText(n, { x, y: 2.65, w: 1.38, h: 0.45, align: "center", fontFace: FONT, fontSize: 12, color: TEXT, margin: 0 });
  });
  s.addText("经典机器学习", { x: 0.7, y: 3.45, w: 3, h: 0.3, fontFace: FONT, fontSize: 11, color: "5C6B85", margin: 0 });
  s.addText("深度学习", { x: 0.7 + 1.55 * 4, y: 3.45, w: 3, h: 0.3, fontFace: FONT, fontSize: 11, color: "5C6B85", margin: 0 });
  card(s, 0.7, 4.15, 5.8, 1.6);
  s.addText("Effort-unaware", { x: 1.0, y: 4.35, w: 5, h: 0.35, fontFace: FONT, fontSize: 14, bold: true, color: BLUE, margin: 0 });
  s.addText("AUC · F1 · Precision · MCC", { x: 1.0, y: 4.8, w: 5.2, h: 0.35, fontFace: FONT, fontSize: 18, color: TEXT, margin: 0 });
  card(s, 6.8, 4.15, 5.8, 1.6);
  s.addText("Effort-aware", { x: 7.1, y: 4.35, w: 5, h: 0.35, fontFace: FONT, fontSize: 14, bold: true, color: GREEN, margin: 0 });
  s.addText("Popt · Recall@20%LOC", { x: 7.1, y: 4.8, w: 5.2, h: 0.35, fontFace: FONT, fontSize: 18, color: TEXT, margin: 0 });
  page(s, 8);
}

// ---------- P9 OpenSpec ----------
{
  const s = deck.addSlide();
  bg(s); badge(s, 8, "Process");
  title(s, "一个 change 的完整链路", "以「分析管线串联」为例");
  const stages = [["规格", "写清 7 个阶段与失败定位"], ["任务", "拆成 11 条可验收任务"], ["实现", "管线 + 阶段状态 + 训练接线"], ["测试", "管线、缓存、CLI 共 40+ 用例"], ["归档", "主规格与实现一致，校验通过"]];
  stages.forEach(([h, d], i) => {
    const x = 0.7 + 2.45 * i;
    card(s, x, 2.4, 2.2, 2.2);
    s.addText(h, { x, y: 2.65, w: 2.2, h: 0.4, align: "center", fontFace: FONT, fontSize: 17, bold: true, color: i === 4 ? GREEN : BLUE, margin: 0 });
    s.addText(d, { x: x + 0.2, y: 3.2, w: 1.8, h: 1.2, align: "center", fontFace: FONT, fontSize: 11.5, color: MUTED, margin: 0 });
    if (i < 4) s.addText("→", { x: x + 2.22, y: 3.3, w: 0.25, h: 0.4, fontFace: FONT, fontSize: 16, color: "43537A", margin: 0 });
  });
  s.addText("先写规范再写代码；归档后主规格与产品行为一致", { x: 0.7, y: 5.0, w: 11.9, h: 0.4, fontFace: FONT, fontSize: 14, color: MUTED, margin: 0 });
  page(s, 9);
}

// ---------- P10 测试 ----------
{
  const s = deck.addSlide();
  bg(s); badge(s, 9, "Testing");
  title(s, "测试覆盖正常、边界与异常", "核心链路可稳定跑通");
  const stats = [["250+", "后端自动化测试"], ["212", "前端用例"], ["21", "OpenSpec 校验"]];
  stats.forEach(([v, l], i) => {
    const x = 0.7 + 4.05 * i;
    card(s, x, 2.45, 3.8, 2.1);
    s.addText(v, { x, y: 2.7, w: 3.8, h: 0.9, align: "center", fontFace: FONT, fontSize: 46, bold: true, color: GREEN, margin: 0 });
    s.addText(l, { x, y: 3.7, w: 3.8, h: 0.4, align: "center", fontFace: FONT, fontSize: 13, color: MUTED, margin: 0 });
  });
  s.addText("异常输入不返回 500 · 非法地址 400 · 仓库不存在 404 · 未就绪 409", { x: 0.7, y: 5.0, w: 11.9, h: 0.4, fontFace: FONT, fontSize: 13, color: MUTED, margin: 0 });
  page(s, 10);
}

// ---------- P11 数据 ----------
{
  const s = deck.addSlide();
  bg(s); badge(s, 10, "Numbers");
  title(s, "关键数据", "2000 提交为基准");
  const data = [["8′", "首次分析", "克隆 + 标注 + 特征 + 语义"], ["25″", "增量分析", "特征与语义命中缓存"], ["30″", "训练 8 个模型", "早停 + 分批 + 限线程"], ["1.5G", "内存峰值", "CPU 限 2 线程，不卡机"]];
  data.forEach(([v, l, d], i) => {
    const x = 0.7 + 6.0 * (i % 2);
    const y = 2.4 + 2.0 * Math.floor(i / 2);
    card(s, x, y, 5.6, 1.7);
    s.addText(v, { x: x + 0.3, y: y + 0.2, w: 1.8, h: 0.9, fontFace: FONT, fontSize: 40, bold: true, color: RED, margin: 0 });
    s.addText(l, { x: x + 2.2, y: y + 0.3, w: 3.2, h: 0.35, fontFace: FONT, fontSize: 15, bold: true, color: TEXT, margin: 0 });
    s.addText(d, { x: x + 2.2, y: y + 0.75, w: 3.2, h: 0.7, fontFace: FONT, fontSize: 11.5, color: MUTED, margin: 0 });
  });
  page(s, 11);
}

// ---------- P12 分工 ----------
{
  const s = deck.addSlide();
  bg(s); badge(s, 11, "Team");
  title(s, "四个人，一条链路", "各自负责一段，接口对齐");
  const members = [["吴琦", "组长 · 特征工程与缺陷标注", "分析管线、语义接入训练、性能优化", BLUE], ["苏雪燕", "后端与工程化", "样本导出、异常路径加固、迁移与部署", GREEN], ["云泓宇", "模型训练与解释", "8 种模型、SHAP 归因、行级定位", RED], ["韦东川", "可视化前端", "仓库 / 风险 / 详情 / 趋势看板", "C4B5FD"]];
  members.forEach(([n, r, w, c], i) => {
    const y = 2.15 + 1.15 * i;
    card(s, 0.7, y, 11.9, 0.95);
    s.addShape(deck.ShapeType.ellipse, { x: 1.0, y: y + 0.22, w: 0.5, h: 0.5, fill: { color: c }, line: { color: c } });
    s.addText(n[0], { x: 1.0, y: y + 0.22, w: 0.5, h: 0.5, align: "center", valign: "middle", fontFace: FONT, fontSize: 15, bold: true, color: "0E1525", margin: 0 });
    s.addText(n, { x: 1.7, y: y + 0.16, w: 1.6, h: 0.35, fontFace: FONT, fontSize: 16, bold: true, color: TEXT, margin: 0 });
    s.addText(r, { x: 3.3, y: y + 0.16, w: 4.2, h: 0.35, fontFace: FONT, fontSize: 12.5, color: MUTED, margin: 0 });
    s.addText(w, { x: 7.6, y: y + 0.16, w: 4.8, h: 0.35, fontFace: FONT, fontSize: 12.5, color: TEXT, margin: 0 });
  });
  page(s, 12);
}

// ---------- P13 问题与下一步 ----------
{
  const s = deck.addSlide();
  bg(s); badge(s, 12, "Honest");
  title(s, "已知问题与下一步", "不回避问题");
  card(s, 0.7, 2.2, 5.8, 3.3);
  s.addText("已知问题", { x: 1.0, y: 2.4, w: 5, h: 0.4, fontFace: FONT, fontSize: 17, bold: true, color: RED, margin: 0 });
  ["SZZ 标签存在误差", "部分仓库测试集正例不足", "深度模型效果待调优", "概率尚未校准"].forEach((t, i) => {
    s.addText("·  " + t, { x: 1.0, y: 2.95 + 0.55 * i, w: 5.2, h: 0.4, fontFace: FONT, fontSize: 13, color: MUTED, margin: 0 });
  });
  card(s, 6.9, 2.2, 5.7, 3.3);
  s.addText("下一步", { x: 7.2, y: 2.4, w: 5, h: 0.4, fontFace: FONT, fontSize: 17, bold: true, color: GREEN, margin: 0 });
  ["模型调优与概率校准", "增量分析完善", "交付流水线固化"].forEach((t, i) => {
    s.addText("·  " + t, { x: 7.2, y: 2.95 + 0.55 * i, w: 5.2, h: 0.4, fontFace: FONT, fontSize: 13, color: MUTED, margin: 0 });
  });
  page(s, 13);
}

// ---------- P14 结尾 ----------
{
  const s = deck.addSlide();
  bg(s);
  s.addShape(deck.ShapeType.ellipse, { x: -3, y: 2.6, w: 8, h: 8, fill: { color: "16203A" }, line: { color: "16203A" } });
  s.addText("让每一次提交的风险", { x: 0.9, y: 2.55, w: 11.5, h: 0.8, fontFace: FONT, fontSize: 40, bold: true, color: TEXT, margin: 0 });
  s.addText("在合并前被看见", { x: 0.9, y: 3.4, w: 11.5, h: 0.8, fontFace: FONT, fontSize: 40, bold: true, color: RED, margin: 0 });
  s.addShape(deck.ShapeType.line, { x: 0.9, y: 4.45, w: 2.2, h: 0, line: { color: RED, width: 3 } });
  s.addText("谢谢 · 欢迎提问", { x: 0.9, y: 4.85, w: 8, h: 0.4, fontFace: FONT, fontSize: 16, color: MUTED, margin: 0 });
}

deck.writeFile({ fileName: process.argv[2] || "答辩PPT.pptx" }).then((f) => console.log("已生成", f));
