// Display-only example. No generation, price or performance is inferred from
// the supplied photo or the conceptual geometry.
export const EARBUD_PRODUCT = {
  id: "airpods", category: "headphone", brand: "Apple", model: "AirPods",
  name: "AirPods", price: null, priceLabel: "具体型号待确认",
  photo: "/assets/airpods-reference.png", tagline: "入耳式结构示例 · 非精确拆机",
  pros: [], cons: [], metrics: {},
  colors: { shell: "#f1f3f5", band: "#f1f3f5", pad: "#252d33", rim: "#cbd3dc", dot: "#0071e3" },
};
export const isEarbudProduct = (product) => product?.id === "airpods";
export const EARBUD_FOCUS = {
  metrics: { anc: "依型号", comfort: "需试戴", multi: "需核对", fold: "看场景" },
  anc: { label: "ACOUSTICS / 环境声与声音", value: "依型号", badge: "声学网罩 · 动圈 · 声腔", parts: ["mesh", "driver", "rear"], note: "网罩、动圈与声腔一起影响声音体验；此结构图不代表图示型号具备主动降噪。" },
  comfort: { label: "FIT / 佩戴舒适", value: "需试戴", badge: "前壳 · 后壳 · 接触轮廓", parts: ["front", "rear"], note: "耳机的外形与接触位置关系到佩戴体验。是否适合你的耳形，需要实际试戴。" },
  multi: { label: "CONNECTION / 设备连接", value: "需核对", badge: "主板与麦克风", parts: ["board"], note: "主板承载连接与控制。切换设备和系统兼容性，应以具体型号及设备组合为准。" },
  fold: { label: "BATTERY / 续航与携带", value: "待核对", badge: "电池 · 耳柄后盖", parts: ["battery", "stem"], note: "电池位置用于解释续航关注点。单次使用时间、充电盒续航与补电速度尚未录入。" },
};
export const EARBUD_PARTS = {
  front: { focus: "comfort", badge: "前壳与耳柄", detail: "外壳轮廓、出音口和耳柄的相对位置，用来理解佩戴接触与整体设计。" },
  mesh: { focus: "anc", badge: "声学网罩", detail: "网罩是声学通路的一部分。图中只展示结构关系，不给出隔音或降噪性能结论。" },
  driver: { focus: "anc", badge: "动圈单元", detail: "振膜、支架与音圈共同构成发声单元；这里没有对实际音质进行评分。" },
  rear: { focus: "anc", badge: "后壳与声腔", detail: "后壳与前壳围成声腔。示意结构用于说明空间关系，不对应某一代的精确零件。" },
  battery: { focus: "fold", badge: "圆柱电池", detail: "耳柄中的圆柱电池用于解释续航需求，容量和实际使用时间仍待核实。" },
  board: { focus: "multi", badge: "主板与麦克风", detail: "主板与麦克风用于解释设备连接和通话关注点，功能仍需核对具体型号。" },
  stem: { focus: "fold", badge: "耳柄后盖", detail: "耳柄后盖保护内部电子部件。展开后可以看清它与电池、主板的装配位置。" },
};
export const EARBUD_QUESTIONS = [
  { id: "noise", logLabel: "使用环境", focus: "anc", q: "你经常在地铁、公交等嘈杂环境里使用耳机吗？", hint: "先记录环境声需求；是否需要主动降噪，要结合具体型号确认。", yes: "是", no: "不是", yesSub: "通勤 / 出行", noSub: "主要在安静环境", basis: ["环境声", "使用场景"], why: "场景会影响隔音和降噪需求，但不能由示意图判断实际效果。" },
  { id: "long", logLabel: "连续佩戴", focus: "comfort", q: "你经常连续佩戴耳机超过一小时吗？", hint: "长时间使用时，耳形适配和接触位置值得优先试戴。", yes: "是", no: "不是", yesSub: "长时间使用", noSub: "短时间使用", basis: ["佩戴时长", "耳形适配"], why: "佩戴感受有个体差异，结构示意只能帮助你找到试戴时要关注的位置。" },
  { id: "multi", logLabel: "设备连接", focus: "multi", q: "你需要经常在手机和电脑之间切换吗？", hint: "记录你的设备组合，再核对具体型号的系统支持。", yes: "需要", no: "不需要", yesSub: "多个设备", noSub: "主要一台设备", basis: ["设备组合", "系统兼容"], why: "跨系统与同一生态下的切换体验可能不同，不能只凭外形判断。" },
  { id: "fold", logLabel: "续航场景", focus: "fold", q: "你经常需要连续使用很久，途中又不方便充电吗？", hint: "要核对单次续航和补电条件，而不是只看充电盒总续航。", yes: "是", no: "不是", yesSub: "长时间外出", noSub: "方便补电", basis: ["连续使用", "补电条件"], why: "续航数字取决于测试条件，应核对具体型号和使用方式。" },
];
export function buildEarbudResult(answer) {
  return {
    kind: "conditional", code: "MORE INFO", title: "先核对具体型号。",
    summary: "使用需求已经记录。当前 AirPods 页面只演示结构，尚未接入具体代际的已核验参数，因此暂不给购买推荐。",
    reasons: EARBUD_QUESTIONS.map((question, index) => ({
      pos: true, title: question.logLabel,
      desc: answer(question.id, index) ? question.yesSub : question.noSub,
    })),
    costs: ["结构示意不等于产品实测。", "型号、价格、实际续航和兼容性尚未核对。"],
    next: "确认具体型号、官方资料和可试戴/退换条件后，再做购买判断。",
    productId: "airpods", stillBuy: false,
  };
}
