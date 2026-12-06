const PARTS = {
  band: ["减压头梁", "分散头顶的支撑和夹持压力。"],
  hinge: ["转轴与滑轨", "连接头梁和耳罩，用于调节位置。"],
  pad: ["缓冲耳垫", "耳垫决定接触面积，也会影响密封。"],
  tip: ["硅胶耳塞", "耳塞尺寸会影响贴合、密封和佩戴感受。"],
  mesh: ["声学网罩", "覆盖出声通道，阻挡异物。"],
  front: ["声口与前壳", "前壳决定声口朝向和佩戴接触位置。"],
  baffle: ["单元支架", "支撑发声单元并形成前腔。"],
  driver: ["发声单元", "图示采用通用动圈结构。"],
  rear: ["后壳与调音腔", "容纳声学组件并形成后腔。"],
  rearCase: ["外壳与拾音模块", "外壳保护内部结构，拾音位置随具体型号而异。"],
  battery: ["电池", "为无线电路供电，形状与容量因型号而异。"],
  board: ["主控与供电", "承载连接、信号处理与电源管理。"],
  mic: ["通话麦克风", "采集语音。"],
  ancMic: ["降噪拾音麦克风", "部分降噪方案通过麦克风采集环境声或反馈。"],
  antenna: ["天线", "负责无线信号的收发。"],
  stem: ["耳柄后盖与触点", "保护内部电路并可承载充电触点。"],
  sensor: ["佩戴检测传感器", "部分型号用它识别佩戴状态。"],
  hook: ["柔性耳挂", "绕过耳廓固定发声模块。"],
  clip: ["C 形弹性夹桥", "连接前后模块，通过弹性夹持固定于耳廓。"],
  counter: ["后机身与接触垫", "与前端形成双侧支撑。"],
  neckband: ["后挂骨架", "绕过后脑，把两侧接触面保持在佩戴位置。"],
  transducer: ["骨传导振子", "通过接触面传递机械振动。"],
  face: ["皮肤接触面", "将振动传到接触位置，贴合度随佩戴方式变化。"],
  damper: ["减振与密封件", "辅助接触头密封并隔离机身振动。"],
  control: ["按键与密封件", "负责操控，并保护按键周围的结构。"],
};

const HEAD_WORN = "band hinge rearCase board driver mesh pad";
const definitions = {
  "over-ear": ["头戴包耳式", HEAD_WORN],
  "on-ear": ["头戴压耳式", HEAD_WORN],
  "in-ear": ["入耳式", "tip mesh front driver rear battery board mic ancMic antenna stem sensor"],
  "semi-in-ear": ["半入耳式", "mesh front baffle driver rear battery board mic ancMic antenna stem sensor"],
  "open-hook": ["开放式耳挂", "hook mesh front driver rear rearCase baffle battery board mic antenna"],
  "ear-clip": ["开放式耳夹", "clip mesh front driver rear counter battery board mic antenna"],
  "bone-conduction": ["骨传导", "neckband face damper transducer rear baffle rearCase battery board mic control"],
};

export const FORMS = Object.fromEntries(Object.entries(definitions).map(([id, [label, ids]]) => [id, {
  id, label, parts: ids.split(" ").map((partId, index) => ({
    id: partId, number: index + 1, label: PARTS[partId][0], detail: PARTS[partId][1],
    status: "reference", statusLabel: "形态结构示意",
  })),
}]));

export const FORM_CHOICES = {
  in_ear: "in-ear", semi_in_ear: "semi-in-ear", open_hook: "open-hook", ear_clip: "ear-clip",
  over_ear: "over-ear", on_ear: "on-ear", bone_conduction: "bone-conduction",
};

export function productStructure(product) {
  const form = product?.form;
  if (form?.status !== "known") return { label: "形态待核实" };
  const { ear_contact: contact, fixation = [], transduction } = form;
  if (transduction === "hybrid") return { label: "混合传导 · 特殊形态" };
  if (transduction === "bone" || transduction === "bone-conduction") return FORMS["bone-conduction"];
  if (contact === "open" && fixation.includes("ear-fit")) return { label: "开放式环形 · 特殊形态" };
  if (contact === "open" && fixation.includes("ear-clip")) return FORMS["ear-clip"];
  if (contact === "open" && fixation.includes("ear-hook")) return FORMS["open-hook"];
  const id = { "in-ear": "in-ear", "half-in-ear": "semi-in-ear", clip: "ear-clip", "over-ear": "over-ear", "on-ear": "on-ear" }[contact];
  return FORMS[id] || { label: contact === "open" ? "开放式 · 特殊形态" : "形态待核实" };
}

const MODULE_PARTS = {
  acoustic: ["mesh", "baffle", "driver", "rear", "transducer"],
  noise: ["mic", "ancMic", "rearCase", "mesh"], microphone: ["mic", "ancMic", "rearCase"],
  battery: ["battery", "board"], connection: ["board", "antenna"], case: ["stem", "counter", "hinge"],
  fit: ["tip", "pad", "band", "clip", "hook", "neckband", "face", "front"],
  shell: ["front", "rear", "rearCase", "hinge", "mesh"],
};

export function focusedParts(structure, modules) {
  const matched = new Set(modules.flatMap((module) => MODULE_PARTS[module] || []));
  return structure.parts.filter((part) => matched.has(part.id)).map((part) => part.id);
}
