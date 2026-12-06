import * as THREE from "three";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import { buildHeadphoneGeometry } from "./headphone-geometry.js";

// AirPods-style concept geometry; not a specific model's engineering teardown.
const clamp = THREE.MathUtils.clamp;
const smooth = (value) => { const t = clamp(value, 0, 1); return t * t * (3 - 2 * t); };
const TAU = Math.PI * 2;
function canvasTexture(draw, width = 512, height = 512) {
  const canvas = document.createElement("canvas");
  canvas.width = width; canvas.height = height;
  draw(canvas.getContext("2d"), width, height);
  const map = new THREE.CanvasTexture(canvas);
  map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = 4;
  return map;
}
function wovenMesh() {
  return canvasTexture((ctx, w, h) => {
    ctx.fillStyle = "#14191c"; ctx.fillRect(0, 0, w, h); ctx.lineWidth = 1.3;
    for (let i = -h; i < w + h; i += 8) {
      ctx.strokeStyle = "#58636a";
      ctx.beginPath(); ctx.moveTo(i, 0); ctx.lineTo(i + h, h); ctx.stroke();
      ctx.strokeStyle = "#2c363d";
      ctx.beginPath(); ctx.moveTo(i, 0); ctx.lineTo(i - h, h); ctx.stroke();
    }
  });
}
function circuitTexture() {
  return canvasTexture((ctx, w, h) => {
    ctx.fillStyle = "#143b35"; ctx.fillRect(0, 0, w, h); ctx.lineWidth = 2;
    for (let i = 0; i < 18; i++) {
      const y = i * 28 + 14, stop = 55 + (i % 4) * 25;
      ctx.strokeStyle = i % 3 ? "#798c56" : "#bb9c5d";
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(stop, y);
      ctx.lineTo(stop + 20, y + 12); ctx.lineTo(w, y + 12); ctx.stroke();
      ctx.fillStyle = "#d8b56c";
      ctx.fillRect(8, y - 4, 16, 8); ctx.fillRect(w - 24, y - 4, 16, 8);
    }
  });
}
function makeLathe(profile, start, length, segments) {
  return new THREE.LatheGeometry(profile.map(([r, y]) => new THREE.Vector2(r, y)), segments, start, length);
}
function headShell(profile, compact) {
  const curve = new THREE.SplineCurve(profile.map(([r, y]) => new THREE.Vector2(r, y)));
  const points = curve.getPoints(profile.length * (compact ? 2 : 5));
  for (const point of points) point.x = Math.max(0, point.x);
  points.push(points[0].clone());
  const geometry = new THREE.LatheGeometry(points, compact ? 30 : 80);
  geometry.rotateZ(-Math.PI / 2);
  const p = geometry.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), y = p.getY(i), z = p.getZ(i);
    p.setXYZ(i, x + .115 * y, y * .97 + .045 * x, z * .86);
  }
  geometry.computeVertexNormals();
  return geometry;
}

export function createEarbudView(host, labelHost, onFailure, options = {}) {
  const { structure, onSelect, compact } = options;
  const headWorn = structure.id === "on-ear" || structure.id === "over-ear";
  const detail = (segments) => compact ? Math.max(6, Math.round(segments / 2)) : segments;
  const lathe = (profile, start = 0, length = TAU) => makeLathe(profile, start, length, detail(64));
  const shell = (profile) => headShell(profile, compact);
  const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: !compact, powerPreference: "low-power" });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, compact ? 1.25 : 1.75));
  renderer.setClearColor(0xffffff, 0);
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = .95;
  const scene = new THREE.Scene();
  const camera = new THREE.OrthographicCamera(-5, 5, 3, -3, .1, 80);
  camera.position.set(-4.3, 2.4, 13); camera.lookAt(0, .02, 0);
  let environmentTarget;
  if (!compact) {
    const environment = new RoomEnvironment();
    const pmrem = new THREE.PMREMGenerator(renderer);
    environmentTarget = pmrem.fromScene(environment, .06);
    scene.environment = environmentTarget.texture; scene.environmentIntensity = .65;
    environment.dispose(); pmrem.dispose();
  }
  scene.add(new THREE.HemisphereLight(0xffffff, 0x7d8996, .65));
  const key = new THREE.DirectionalLight(0xffffff, 2.6);
  key.position.set(-4, 6, 7); scene.add(key);
  const fill = new THREE.DirectionalLight(0xd8e6ff, .7);
  fill.position.set(5, 2, -4); scene.add(fill);
  const root = new THREE.Group(); scene.add(root);
  const assemblyContext = new THREE.Group(); root.add(assemblyContext);
  const parts = [], resources = new Set();
  function material(Type, props) { const m = new Type(props); resources.add(m); return m; }
  const porcelain = material(THREE.MeshPhysicalMaterial, { color: 0xf1f3f5, roughness: .23, metalness: .015, clearcoat: .75, clearcoatRoughness: .2 });
  const inside = material(THREE.MeshStandardMaterial, { color: 0xcbd3dc, roughness: .42, metalness: .03 });
  const aluminium = material(THREE.MeshStandardMaterial, { color: 0xb3bdc6, roughness: .27, metalness: .88 });
  const chrome = material(THREE.MeshStandardMaterial, { color: 0xe0e4e8, roughness: .16, metalness: 1 });
  const graphite = material(THREE.MeshStandardMaterial, { color: 0x252d33, roughness: .44, metalness: .45 });
  const rubber = material(THREE.MeshStandardMaterial, { color: 0x11191e, roughness: .72, metalness: .05 });
  const copper = material(THREE.MeshStandardMaterial, { color: 0xb97a43, roughness: .3, metalness: .86 });
  const gold = material(THREE.MeshStandardMaterial, { color: 0xcba35d, roughness: .27, metalness: .85 });
  const meshMap = wovenMesh(), pcbMap = circuitTexture();
  resources.add(meshMap); resources.add(pcbMap);
  const fabric = material(THREE.MeshStandardMaterial, { map: meshMap, roughness: .8, metalness: .18, side: THREE.DoubleSide });
  const pcb = material(THREE.MeshStandardMaterial, { map: pcbMap, roughness: .55, metalness: .15 });
  const missing = material(THREE.MeshStandardMaterial, {
    color: 0x8a8a8a, roughness: .75, transparent: true, opacity: .37, depthWrite: false,
  });
  const selectionColor = new THREE.Color(0xf89562);
  function mesh(g, geometry, mat, pos = [0, 0, 0], rot = [0, 0, 0]) {
    resources.add(geometry);
    const item = new THREE.Mesh(geometry, mat);
    item.position.set(...pos); item.rotation.set(...rot); g.add(item); return item;
  }
  function box(g, size, mat, pos, radius = .025) {
    return mesh(g, new RoundedBoxGeometry(...size, compact ? 1 : 3, radius), mat, pos);
  }
  function disc(g, r, depth, mat, x = 0) {
    return mesh(g, new THREE.CylinderGeometry(r, r, depth, detail(64)), mat, [x, 0, 0], [0, 0, -Math.PI / 2]);
  }
  function ring(g, r, tube, mat, x = 0) {
    return mesh(g, new THREE.TorusGeometry(r, tube, detail(10), detail(72)), mat, [x, 0, 0], [0, Math.PI / 2, 0]);
  }
  function part(id, assembled, exploded, build, { rotation = [0, 0, 0], scale = 1, row = 0 } = {}) {
    const spec = structure.parts.find((entry) => entry.id === id);
    if (!spec) throw new Error(`Missing structure definition for ${id}`);
    const group = new THREE.Group(); root.add(group); build(group);
    const label = document.createElement("button"); label.className = "part-label";
    label.type = "button";
    label.textContent = String(spec.number).padStart(2, "0");
    label.setAttribute("aria-label", `${spec.label}，${spec.statusLabel}`);
    label.setAttribute("aria-pressed", "false");
    label.title = `${spec.label} · ${spec.statusLabel}`;
    label.dataset.partId = id;
    label.dataset.status = spec.status;
    label.dataset.label = spec.label;
    label.addEventListener("click", () => onSelect(id));
    const selectedMaterials = [];
    const copies = new Map();
    group.traverse((item) => {
      if (!item.isMesh) return;
      if (spec.status === "absent") { item.material = missing; return; }
      const copyMaterial = (original) => {
        if (!copies.has(original)) {
          const copy = original.clone(); resources.add(copy);
          copies.set(original, copy);
          selectedMaterials.push({ material: copy, color: copy.color.clone() });
        }
        return copies.get(original);
      };
      item.material = Array.isArray(item.material) ? item.material.map(copyMaterial) : copyMaterial(item.material);
    });
    group.userData.partId = id;
    parts.push({ id, spec, group, label, selectedMaterials, assembled: new THREE.Vector3(...assembled), exploded: new THREE.Vector3(...exploded), baseScale: group.scale.clone(), baseRotation: group.rotation.toArray().slice(0, 3), rotation, scale, row });
  }

  if (structure.id !== "in-ear") {
    buildHeadphoneGeometry(structure.id, {
      detail,
      add: part, context: (build) => build(assemblyContext), mesh, box, disc, ring, lathe, material,
      materials: { porcelain, aluminium, graphite, rubber, copper, gold, pcb, fabric },
    });
  } else {
  part("tip", [-1.06, 1.03, 0], [-4.2, .98, 0], (g) => {
    const silicone = material(THREE.MeshPhysicalMaterial, { color: 0xf4f3f0, roughness: .49, transmission: .13 });
    mesh(g, lathe([[.13, -.38], [.27, -.35], [.4, -.15], [.46, .1], [.38, .42], [.25, .45], [.18, .37], [.19, -.32], [.13, -.38]]), silicone, [0, 0, 0], [0, 0, -Math.PI / 2]);
    ring(g, .19, .028, inside, .34);
  });
  // Matching cut planes, a real speaker opening, an oval head, tapered stem.
  part("front", [0, 1.03, 0], [-.1, .99, 0], (g) => {
    mesh(g, shell([
      [.31, -1.0], [.4, -.95], [.59, -.78], [.77, -.48], [.86, -.16], [.86, .07],
      [.78, .07], [.78, -.16], [.69, -.45], [.51, -.72], [.33, -.88], [.245, -.94],
    ]), porcelain);
    const vent = mesh(g, new THREE.SphereGeometry(.19, 28, 20), fabric, [-.48, .68, .36], [.3, -.2, .15]);
    vent.scale.set(1.32, .19, .54);
    mesh(g, lathe([
      [.19, -2.5], [.232, -2.43], [.242, -2.28], [.254, -.71], [.3, -.48],
      [.225, -.48], [.184, -.73], [.176, -2.27], [.168, -2.39], [.15, -2.46],
    ], -Math.PI / 2, Math.PI), porcelain, [.11, 0, 0]);
    const neck = mesh(g, new THREE.SphereGeometry(.32, 32, 24, -Math.PI / 2, Math.PI), porcelain, [.07, -.6, 0]);
    neck.scale.set(.86, 1.18, .83);
    mesh(g, new THREE.CylinderGeometry(.23, .22, .12, 48), chrome, [.11, -2.48, 0]);
    mesh(g, new THREE.CylinderGeometry(.169, .17, .13, 40), rubber, [.11, -2.489, 0]);
    for (const y of [-.83, -1.48, -2.13]) box(g, [.05, .08, .29], inside, [.11, y, -.015], .012);
  }, { rotation: [0, -.08, -.025], scale: .67 });

  part("mesh", [-.99, 1.03, 0], [-2.2, .98, 0], (g) => {
    disc(g, .323, .045, graphite);
    for (const sign of [-1, 1]) mesh(g, new THREE.CircleGeometry(.303, 64), fabric, [sign * .025, 0, 0], [0, sign * Math.PI / 2, 0]);
    ring(g, .32, .014, aluminium); g.scale.set(1, 1.1, .9);
  }, { rotation: [0, -.08, 0] });

  part("driver", [-.31, 1.03, 0], [2.05, .98, 0], (g) => {
    disc(g, .615, .16, graphite); disc(g, .55, .18, aluminium, -.035);
    for (let i = 0; i < 5; i++) ring(g, .28 + i * .056, .014, aluminium, -.133 - i * .008);
    const dome = mesh(g, new THREE.SphereGeometry(.29, 40, 24), aluminium, [-.14, 0, 0]); dome.scale.x = .25;
    ring(g, .602, .025, graphite, -.1);
    for (let i = 0; i < 5; i++) ring(g, .54, .011, copper, .045 + i * .024);
    disc(g, .29, .22, graphite, .2);
    for (let i = 0; i < 8; i++) {
      const a = i / 8 * TAU;
      mesh(g, new THREE.SphereGeometry(.035, 12, 8), chrome, [-.13, Math.cos(a) * .58, Math.sin(a) * .58]);
    }
  }, { rotation: [0, -.08, .02] });

  part("rear", [.07, 1.03, 0], [4.05, .98, 0], (g) => {
    mesh(g, shell([
      [.86, 0], [.84, .24], [.7, .54], [.44, .75], [0, .84],
      [0, .75], [.38, .66], [.63, .48], [.76, .21], [.78, 0],
    ]), porcelain);
    ring(g, .8, .027, inside);
    for (const z of [-.44, .44]) {
      box(g, [.18, .16, .1], inside, [.09, -.42, z], .025);
      mesh(g, new THREE.SphereGeometry(.05, 16, 12), chrome, [.005, -.42, z]);
    }
    box(g, [.2, .13, .045], rubber, [.35, .22, .61], .045);
  }, { rotation: [0, .08, .025] });

  part("battery", [.11, -.47, -.025], [-4.05, -1.28, .04], (g) => {
    mesh(g, new THREE.CylinderGeometry(.196, .196, 1.55, 48), aluminium);
    mesh(g, new THREE.CylinderGeometry(.2, .2, .16, 48), gold, [0, .72, 0]);
    mesh(g, new THREE.CylinderGeometry(.183, .183, .055, 48), graphite, [0, -.79, 0]);
    mesh(g, new THREE.CylinderGeometry(.093, .093, .035, 32), chrome, [0, .815, 0]);
    const map = canvasTexture((ctx, w, h) => {
      ctx.fillStyle = "#b8c1c8"; ctx.fillRect(0, 0, w, h);
      ctx.fillStyle = "#45515c"; ctx.textAlign = "center"; ctx.font = "40px sans-serif";
      ctx.fillText("Li-ion", w / 2, h * .43); ctx.font = "30px sans-serif";
      ctx.fillText("+", w / 2, h * .2); ctx.fillText("−", w / 2, h * .83);
    }, 256, 512);
    resources.add(map);
    const labelMaterial = material(THREE.MeshStandardMaterial, { map, roughness: .45, metalness: .45 });
    mesh(g, new THREE.CylinderGeometry(.198, .198, 1.2, 36, 1, true, -.58, 1.16), labelMaterial, [0, -.03, 0]);
  }, { rotation: [0, -.12, -.04], scale: .76, row: 1 });

  part("board", [.11, -.47, .035], [-2.7, -1.28, .04], (g) => {
    box(g, [.39, 1.74, .055], pcb, [0, 0, 0], .055);
    box(g, [.27, .36, .07], rubber, [0, .32, .06], .025);
    box(g, [.2, .22, .055], graphite, [.025, -.22, .055], .015);
    for (let i = 0; i < 7; i++) for (const x of [-.163, .163]) box(g, [.04, .045, .025], gold, [x, -.56 + i * .175, .045], .007);
    const flex = new THREE.CatmullRomCurve3([new THREE.Vector3(0, .86, 0), new THREE.Vector3(.12, 1.03, .01), new THREE.Vector3(.25, 1.12, .05)]);
    mesh(g, new THREE.TubeGeometry(flex, 16, .027, 8, false), copper);
  }, { rotation: [0, -.22, .035], scale: .73, row: 1 });

  part("stem", [.11, -.47, 0], [2.7, -1.28, .04], (g) => {
    mesh(g, lathe([
      [.19, -.99], [.232, -.92], [.242, -.77], [.254, .8], [.3, 1.03],
      [.225, 1.03], [.184, .78], [.176, -.76], [.168, -.88], [.15, -.95],
    ], Math.PI / 2, Math.PI), porcelain);
    const vent = mesh(g, new THREE.SphereGeometry(.1, 24, 20), fabric, [0, -.32, -.24]); vent.scale.set(.6, 1.8, .16);
  }, { rotation: [0, 2.62, -.035], scale: .65, row: 1 });

  const microphone = (g) => {
    box(g, [.25, .34, .2], aluminium, [0, 0, 0], .029);
    disc(g, .052, .018, rubber, -.129);
    box(g, [.25, .17, .026], gold, [0, -.08, .101], .01);
  };
  part("mic", [.11, -1.12, .09], [-1.35, -1.28, .04], microphone, { row: 1 });
  part("ancMic", [.34, 1.35, .39], [0, -1.28, .04], microphone, { row: 1 });
  part("antenna", [.11, -.62, -.13], [1.35, -1.28, .04], (g) => {
    box(g, [.26, .84, .028], rubber, [0, 0, 0], .013);
    for (const y of [-.28, -.1, .08, .26]) box(g, [.19, .043, .034], gold, [0, y, .022], .01);
    box(g, [.038, .63, .038], copper, [.074, 0, .022], .012);
  }, { row: 1 });
  part("sensor", [-.48, 1.07, .64], [4.05, -1.28, .04], (g) => {
    const sensor = mesh(g, new THREE.SphereGeometry(.145, 28, 20), rubber); sensor.scale.set(.6, 1.5, .32);
    box(g, [.12, .22, .034], aluminium, [0, 0, -.045], .016);
  }, { row: 1 });
  }

  parts.sort((a, b) => a.spec.number - b.spec.number);
  if (parts.length !== structure.parts.length) throw new Error(`Incomplete geometry for ${structure.id}`);
  labelHost.replaceChildren(...parts.map((entry) => entry.label));

  const guideMaterial = material(THREE.LineDashedMaterial, { color: 0xadb8c4, transparent: true, opacity: 0, dashSize: .04, gapSize: .065 });
  const guideY = headWorn ? .18 : .98;
  const guideGeometry = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(-4.4, guideY, -.22), new THREE.Vector3(4.4, guideY, -.22)]);
  resources.add(guideGeometry);
  const guide = new THREE.Line(guideGeometry, guideMaterial); guide.computeLineDistances(); root.add(guide);
  let progress = 0, width = 1, height = 1, disposed = false;
  const projected = new THREE.Vector3();
  function draw() {
    if (disposed) return;
    labelHost.style.opacity = progress > .78 ? "1" : "0";
    labelHost.inert = progress <= .78;
    labelHost.setAttribute("aria-hidden", String(progress <= .78));
    const framing = THREE.MathUtils.lerp(1.43, 1, smooth(progress / .7));
    root.scale.setScalar(framing);
    assemblyContext.visible = progress < .3;
    for (const [index, entry] of parts.entries()) {
      const offset = .14 + index * .009;
      const separation = smooth((progress - offset) / (1 - offset));
      entry.group.position.lerpVectors(entry.assembled, entry.exploded, separation);
      entry.group.rotation.set(...entry.rotation.map((r, index) => entry.baseRotation[index] + r * separation));
      entry.group.scale.copy(entry.baseScale).multiplyScalar(THREE.MathUtils.lerp(1, entry.scale, separation));
      entry.group.visible = entry.spec.status !== "absent" || progress >= .59;
    }
    guideMaterial.opacity = smooth((progress - .7) / .3) * .55;
    scene.updateMatrixWorld(true);
    for (const entry of parts) {
      projected.copy(entry.group.position); root.localToWorld(projected); projected.project(camera);
      const x = (projected.x * .5 + .5) * width;
      entry.label.style.left = clamp(x, 15, width - 15) + "px";
      entry.label.style.top = height * (headWorn ? .72 : entry.row ? .82 : .51) + "px";
    }
    renderer.render(scene, camera);
  }
  function resize() {
    if (!host.clientWidth || !host.clientHeight) return;
    width = Math.max(1, host.clientWidth); height = Math.max(1, host.clientHeight);
    const aspect = width / height;
    const viewHeight = Math.max(5.8, 10.4 / aspect);
    camera.left = -viewHeight * aspect / 2; camera.right = viewHeight * aspect / 2;
    camera.top = viewHeight / 2; camera.bottom = -viewHeight / 2;
    camera.updateProjectionMatrix(); renderer.setSize(width, height, false); draw();
  }
  host.append(renderer.domElement);
  const observer = new ResizeObserver(resize); observer.observe(host);
  const lost = (event) => { event.preventDefault(); onFailure("三维显示已中断。请刷新页面重新加载模型。"); };
  renderer.domElement.addEventListener("webglcontextlost", lost); resize();
  const raycaster = new THREE.Raycaster();
  const pointer = new THREE.Vector2();
  function pickPart(event) {
    const rect = renderer.domElement.getBoundingClientRect();
    pointer.set((event.clientX - rect.left) / rect.width * 2 - 1, -(event.clientY - rect.top) / rect.height * 2 + 1);
    raycaster.setFromCamera(pointer, camera);
    const hittable = parts.filter((part) => part.group.visible).map((part) => part.group);
    const hit = raycaster.intersectObjects(hittable, true)[0];
    let node = hit?.object;
    while (node && !node.userData.partId) node = node.parent;
    if (node?.userData.partId) onSelect(node.userData.partId);
  }
  renderer.domElement.addEventListener("click", pickPart);
  return {
    setProgress(value) { progress = clamp(value, 0, 1); draw(); },
    rotate() { root.rotation.y += Math.PI / 6; draw(); },
    zoom() { camera.zoom = camera.zoom === 1 ? 1.22 : 1; camera.updateProjectionMatrix(); draw(); },
    setFocus(ids = []) {
      const selected = new Set(Array.isArray(ids) ? ids : [ids]);
      for (const part of parts) {
        const active = selected.has(part.id);
        part.label.classList.toggle("is-selected", active);
        part.label.setAttribute("aria-pressed", String(active));
        for (const item of part.selectedMaterials) {
          item.material.color.copy(item.color);
          if (active) item.material.color.lerp(selectionColor, .17);
          item.material.emissive.setHex(active ? 0x9f3f1d : 0x000000);
          item.material.emissiveIntensity = active ? .14 : 0;
        }
      }
      draw();
    },
    dispose() {
      disposed = true; observer.disconnect();
      renderer.domElement.removeEventListener("webglcontextlost", lost);
      renderer.domElement.removeEventListener("click", pickPart);
      for (const resource of resources) resource.dispose();
      environmentTarget?.dispose(); renderer.dispose(); renderer.forceContextLoss();
      renderer.domElement.remove(); labelHost.replaceChildren();
    },
  };
}
