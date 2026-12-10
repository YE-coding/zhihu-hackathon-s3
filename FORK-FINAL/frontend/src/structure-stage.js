import { FORMS, focusedParts, productStructure } from "./headphone-structure.js";

export function createStructureStage(root) {
  const get = (id) => root.querySelector(`#${id}`);
  const host = get("modelHost"), labels = get("modelLabels"), status = get("modelStatus");
  const controls = get("structureControls"), angle = get("structureAngle");
  const slider = get("structureProgress"), output = get("structurePercent"), toggle = get("structureToggle");
  const photo = get("structurePhoto"), photoButton = get("structurePhotoButton"), photoFallback = get("structurePhotoFallback");
  const photoPane = photoButton.closest(".structure-photo-pane");
  const photoToggle = get("structurePhotoToggle");
  const title = get("structureTitle"), modeLabel = get("structureScope"), partDetail = get("structurePartDetail");
  const exampleLabel = get("structureExampleLabel"), exampleSelect = get("structureExample");
  let scene, loading, model, context, example, selection, currentModules = [];
  let displayedKey, generation = 0, frame = 0, value = 1, target = 1;

  for (const form of Object.values(FORMS)) exampleSelect.add(new Option(form.label, form.id));

  function progress(next) {
    value = next;
    slider.value = String(Math.round(value * 100));
    output.value = `${slider.value}%`;
    slider.setAttribute("aria-valuetext", `${slider.value}% 已展开`);
    toggle.textContent = target > .5 ? "−　收拢结构" : "+　展开拆解";
    photoToggle.textContent = target > .5 ? "− 收拢结构" : "+ 展开拆解";
    toggle.setAttribute("aria-expanded", String(target > .5));
    photoButton.setAttribute("aria-expanded", String(target > .5));
    scene?.setProgress(next);
  }

  function animate(next) {
    target = next;
    cancelAnimationFrame(frame);
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) return progress(next);
    const from = value, start = performance.now();
    function tick(now) {
      const t = Math.min(1, (now - start) / 525);
      progress(from + (next - from) * (1 - (1 - t) ** 3));
      if (t < 1) frame = requestAnimationFrame(tick);
    }
    frame = requestAnimationFrame(tick);
  }

  function updateFocus() {
    const part = model?.parts.find((item) => item.id === selection);
    const ids = part ? [part.id] : model ? focusedParts(model, currentModules) : [];
    scene?.setFocus(ids);
    partDetail.textContent = part ? `${part.label} · ${part.detail}` :
      ids.length ? `当前判断关联 · ${model.parts.filter((item) => ids.includes(item.id)).map((item) => item.label).join("、")}` :
        model ? "点击部件查看说明，或拖动进度拆解。" : "";
    if (part?.url) {
      const source = document.createElement("a");
      source.href = part.url;
      source.target = "_blank";
      source.rel = "noopener";
      source.textContent = part.status === "absent" ? "同型号拆解 ↗" : "原始出处 ↗";
      partDetail.append(" ", source);
    }
    partDetail.hidden = !model;
  }

  function selectPart(id) {
    selection = selection === id ? null : id;
    if (target < .8) animate(1);
    updateFocus();
  }

  function stopScene() {
    generation++;
    cancelAnimationFrame(frame);
    scene?.dispose();
    scene = null;
    host.replaceChildren();
    labels.replaceChildren();
  }

  function setReady(ready) {
    for (const control of [toggle, slider, get("structureReplay"), angle, photoButton, photoToggle]) control.disabled = !ready;
  }

  function display() {
    const product = context.product;
    const profile = product ? productStructure(product) : FORMS[example || context.exampleForm || "in-ear"];
    const next = profile?.id ? profile : null;
    const modelKey = next ? `${next.id}:${product?.product_id || product?.id || "example"}` : "";
    title.textContent = context.multi ? `${context.inspected ? "正在查看" : product.rank === 1 ? "当前第 1 名" : "当前候选"} · ${product.name}` :
      product ? profile.label : `${profile.label} · 通用示例`;
    modeLabel.textContent = next ? `${context.multi ? `${profile.label} · ` : ""}${String(next.parts.length).padStart(2, "0")} 组部件 · 形态示意` :
      context.multi ? profile.label : product?.name || "";
    exampleLabel.hidden = Boolean(product);
    exampleSelect.value = next?.id || "";
    root.dataset.product = product?.product_id || product?.id || "";
    root.dataset.form = next?.id || "";
    root.dataset.headWorn = String(next?.id === "over-ear" || next?.id === "on-ear");
    photoFallback.textContent = product ? "暂无该型号的产品图" : "七类耳机结构示例";
    photoPane.hidden = Boolean(context.multi && next);
    const image = photoPane.hidden ? null : product?.image || null;
    if (photo.getAttribute("src") !== image) {
      photo.hidden = !image;
      photoFallback.hidden = Boolean(image);
      if (image) photo.src = image;
      else photo.removeAttribute("src");
    }
    photo.alt = product?.name || "";
    controls.hidden = !next;
    photoToggle.hidden = !next;
    if (displayedKey === modelKey) {
      if (!next) status.textContent = `${profile.label} · 请参考产品外观与规格资料。`;
      updateFocus();
      return;
    }

    stopScene();
    model = next;
    displayedKey = modelKey;
    setReady(false);
    status.hidden = false;
    root.dataset.modelState = next ? "loading" : "photo";
    if (!next) {
      status.textContent = `${profile.label} · 请参考产品外观与规格资料。`;
      updateFocus();
      return;
    }

    status.textContent = "正在加载三维结构…";
    target = 1;
    progress(1);
    updateFocus();
    const ticket = generation;
    const fail = () => {
      if (ticket !== generation) return;
      stopScene();
      setReady(false);
      root.dataset.modelState = "unavailable";
      status.textContent = "当前环境无法显示 3D，仍可查看产品资料并继续判断。";
      status.hidden = false;
    };
    loading ||= import("./earbud-model.js");
    loading.then(({ createEarbudView }) => {
      if (ticket !== generation) return;
      scene = createEarbudView(host, labels, fail, { structure: next, onSelect: selectPart, compact: matchMedia("(max-width: 700px)").matches });
      root.dataset.modelState = "ready";
      status.hidden = true;
      setReady(true);
      progress(value);
      updateFocus();
    }).catch(fail);
  }

  toggle.addEventListener("click", () => animate(target > .5 ? 0 : 1));
  photoButton.addEventListener("click", () => animate(target > .5 ? 0 : 1));
  photoToggle.addEventListener("click", () => animate(target > .5 ? 0 : 1));
  photo.addEventListener("error", () => { photo.hidden = true; photoFallback.hidden = false; });
  get("structureReplay").addEventListener("click", () => { progress(0); animate(1); });
  angle.addEventListener("click", () => scene?.rotate());
  slider.addEventListener("input", () => { cancelAnimationFrame(frame); target = Number(slider.value) / 100; progress(target); });
  exampleSelect.addEventListener("change", () => { example = exampleSelect.value; selection = null; display(); });

  return {
    render(next, { reset = false } = {}) {
      if (reset || context?.product?.product_id !== next.product?.product_id) selection = null;
      if (reset) example = null;
      context = next;
      currentModules = next.modules || [];
      display();
    },
    clear() {
      stopScene();
      model = undefined;
      displayedKey = undefined;
      selection = null;
      example = null;
    },
  };
}
