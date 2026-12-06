// Adapter owns only rendering lifecycle. The application owns progress,
// product selection, questions and the selected experience dimension.
export function createNativeEarbud({ stage, viewport, host, labels, status, error, onSelect }) {
  let active = false, scene = null, loading = null, factory = null, failure = false;
  let progress = 0, focus = [];
  const controls = () => stage.querySelectorAll("#explodeToggle, #explodeSlider, #stagePhotoToggle, #earbudReplay");
  function fail(message) {
    failure = true; stage.dataset.earbudState = "error";
    error.textContent = message; error.hidden = false;
    status.textContent = "结构图暂不可用";
    if (active) controls().forEach((control) => { control.disabled = true; });
    host.removeAttribute("aria-busy");
  }
  function mount() {
    if (!active || scene || !factory || failure) return;
    try {
      scene = factory(host, labels, fail, { embedded: true, onSelect });
      scene.setProgress(progress); scene.setFocus(focus);
      stage.dataset.earbudState = "ready";
      status.textContent = "7 组部件 · 可直接点选";
      host.removeAttribute("aria-busy");
    } catch (cause) {
      console.error("Native earbud initialization failed", cause);
      fail("当前浏览器无法显示三维结构。完整产品图仍可查看；请使用支持 WebGL 2 的浏览器。");
    }
  }
  function ensure() {
    if (factory) { mount(); return; }
    if (loading || failure) return;
    stage.dataset.earbudState = "loading";
    status.textContent = "正在加载三维结构…";
    host.setAttribute("aria-busy", "true");
    loading = import("./earbud-model.js").then((module) => {
      factory = module.createEarbudView; mount();
    }).catch((cause) => {
      console.error("Native earbud module could not load", cause);
      fail("结构图加载失败。请刷新页面重试。");
    });
  }
  return {
    setActive(value) {
      active = value; viewport.hidden = !value;
      controls().forEach((control) => {
        control.disabled = control.id === "stagePhotoToggle" ? !value || failure : value && failure;
      });
      if (active) ensure();
    },
    setProgress(value) { progress = value; if (active && scene) scene.setProgress(progress); },
    setFocus(ids) { focus = ids; if (active && scene) scene.setFocus(focus); },
    dispose() { scene?.dispose(); scene = null; },
  };
}
