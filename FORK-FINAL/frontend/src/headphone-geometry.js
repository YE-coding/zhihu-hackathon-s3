import * as THREE from "three";

const HALF_PI = Math.PI / 2;

export function buildHeadphoneGeometry(id, { add, context, mesh, box, disc, ring, lathe, material, materials, detail }) {
  const { porcelain, aluminium, graphite, rubber, copper, gold, pcb, fabric } = materials;
  const coat = (color, roughness = .38, metalness = .08) => material(THREE.MeshStandardMaterial, { color, roughness, metalness });
  const tint = { "on-ear": 0x3e444d, "over-ear": 0xd7d0c5, "open-hook": 0x527e77, "ear-clip": 0xb2a1cc, "bone-conduction": 0x334b68 }[id];
  const casing = tint ? coat(tint) : porcelain;

  function tube(g, points, radius, finish = casing) {
    const curve = new THREE.CatmullRomCurve3(points.map((p) => new THREE.Vector3(...p)));
    return mesh(g, new THREE.TubeGeometry(curve, detail(40), radius, detail(12), false), finish);
  }

  function arc(g, size, start, end, thickness, finish) {
    const points = Array.from({ length: 19 }, (_, index) => {
      const angle = THREE.MathUtils.lerp(start, end, index / 18);
      return [Math.cos(angle) * size[0], Math.sin(angle) * size[1], 0];
    });
    return tube(g, points, thickness, finish);
  }

  function shell(g, radius, depth, finish = casing) {
    const p = [[0, -1], [.7, -.88], [.94, -.52], [1, .2], [.99, .98], [.84, .98], [.84, .54], [.74, .04], [.48, -.4], [0, -.5]];
    return mesh(g, lathe(p.map(([r, x]) => [r * radius, x * depth])), finish, [0, 0, 0], [0, 0, -HALF_PI]);
  }

  function driver(g, r, membrane = true) {
    disc(g, r, r * .25, graphite);
    disc(g, r * .72, r * .42, aluminium, r * .22);
    for (let i = 0; i < 4; i++) ring(g, r * .56, r * .025, copper, r * (.13 + i * .06));
    ring(g, r * .94, r * .035, aluminium, -r * .15);
    if (membrane) mesh(g, new THREE.CircleGeometry(r * .78, 36), fabric, [-r * .18, 0, 0], [0, -HALF_PI, 0]);
  }

  function meshGrille(g, radius) {
    disc(g, radius, .062, graphite);
    mesh(g, new THREE.CircleGeometry(radius * .93, 40), fabric, [-.036, 0, 0], [0, -HALF_PI, 0]);
    ring(g, radius, .024, aluminium);
  }

  function board(g, length, width) {
    box(g, [width, length, .075], pcb, [0, 0, 0], .032);
    box(g, [width * .52, length * .25, .092], rubber, [0, length * .18, .065]);
    box(g, [width * .45, length * .15, .068], aluminium, [0, -length * .17, .052]);
    for (const sign of [-1, 1]) for (let i = 0; i < 5; i++) {
      box(g, [.062, .055, .022], gold, [sign * width * .39, length * (.09 * i - .29), .051], .008);
    }
  }

  function battery(g, length, width) {
    box(g, [width, length, .26], aluminium, [0, 0, 0], .09);
    box(g, [width * .9, .11, .23], gold, [0, length / 2 - .04, 0], .045);
    for (const sign of [-1, 1]) box(g, [.04, .15, .05], copper, [sign * width * .2, length / 2 + .035, .02], .012);
  }

  function microphone(g) {
    box(g, [.34, .38, .18], aluminium, [0, 0, 0], .035);
    disc(g, .058, .013, rubber, -.174);
    for (const sign of [-1, 1]) box(g, [.11, .064, .03], gold, [sign * .085, -.15, .103], .009);
  }

  function antenna(g) {
    box(g, [.58, .42, .023], rubber, [0, 0, 0], .01);
    tube(g, [[-.24, -.12, .02], [-.16, .14, .02], [.03, .1, .02], [.04, -.1, .02], [.23, -.05, .02]], .017, gold);
  }

  function layOut(chain, controls) {
    for (const [row, [items, y]] of [[chain, .98], [controls, -1.22]].entries()) {
      const step = items.length > 1 ? 8.1 / (items.length - 1) : 0;
      items.forEach(([key, home, geometry, scale = 1], index) => {
        const x = items.length > 1 ? -4.05 + step * index : 0;
        add(key, home, [x, y, 0], geometry, { scale, row });
      });
    }
  }

  if (id === "over-ear" || id === "on-ear") {
    const around = id === "over-ear";
    const r = around ? .94 : .72;
    const y = -.4;
    const padGeometry = (g) => { g.scale.y = around ? 1.18 : 1; ring(g, r * .79, around ? .19 : .11, rubber); };
    const coverGeometry = (g) => { g.scale.y = around ? 1.18 : 1; shell(g, r, .28); ring(g, r * .82, .035, aluminium, -.21); };
    context((g) => {
      const cover = new THREE.Group(); g.add(cover); cover.position.set(-1.58, y, 0); coverGeometry(cover);
      const pad = new THREE.Group(); g.add(pad); pad.position.set(-1.2, y, 0); padGeometry(pad);
      box(g, [.17, .84, .21], casing, [-1.54, y + .72, 0], .07);
    });
    const attach = (parent, position, build) => {
      const group = new THREE.Group(); parent.add(group); group.position.set(...position); build(group);
    };
    const groups = [
      ["band", [0, .2, 0], (g) => {
        arc(g, [1.6, 1.97], 0, Math.PI, around ? .17 : .115, casing);
        arc(g, [1.47, 1.81], Math.PI * .27, Math.PI * .73, around ? .16 : .1, rubber);
      }, .45, [0, .75, -.53]],
      ["hinge", [1.56, y + .68, 0], (g) => {
        box(g, [.16, .92, .22], casing, [0, 0, 0], .06);
        box(g, [.1, .53, .24], aluminium, [0, .36, 0], .035);
        box(g, [.37, .25, .25], graphite, [0, -.34, 0], .07);
      }, 1],
      ["rearCase", [1.76, y, 0], (g) => {
        attach(g, [0, 0, 0], (cover) => { cover.rotation.y = Math.PI; coverGeometry(cover); });
        attach(g, [-.15, -.45, .44], microphone);
        attach(g, [-.15, .48, -.42], microphone);
      }, .83],
      ["board", [1.64, y, 0], (g) => {
        attach(g, [0, .19, .06], (layer) => board(layer, 1.15, .73));
        attach(g, [-.14, -.32, -.16], (layer) => battery(layer, .58, .5));
      }, .9],
      ["driver", [1.47, y, 0], (g) => {
        ring(g, r * .72, .069, graphite); driver(g, r * .59);
      }, .88],
      ["mesh", [1.27, y, 0], (g) => meshGrille(g, r * .79), .88],
      ["pad", [1.16, y, 0], padGeometry, .82],
    ];
    groups.forEach(([key, home, build, scale, rotation], index) => {
      add(key, home, [-3.92 + index * 1.34, .18, 0], build, { scale, rotation });
    });
    return;
  }

  if (id === "semi-in-ear") {
    layOut([
      ["mesh", [-.67, .68, 0], (g) => meshGrille(g, .32)],
      ["front", [-.39, .68, 0], (g) => {
        shell(g, .62, .35, porcelain).scale.set(1, 1.14, .94);
        box(g, [.44, 1.45, .46], porcelain, [.18, -.94, -.04], .19);
        box(g, [.07, .27, .08], graphite, [-.23, .22, .51], .029);
      }],
      ["baffle", [-.27, .68, 0], (g) => ring(g, .41, .055, graphite)],
      ["driver", [-.19, .68, 0], (g) => driver(g, .38)],
      ["rear", [-.1, .68, 0], (g) => { const cap = new THREE.Group(); g.add(cap); cap.rotation.y = Math.PI; shell(cap, .61, .33, porcelain); }],
    ], [
      ["battery", [-.17, -.26, 0], (g) => battery(g, .95, .32)],
      ["board", [-.13, -.29, .12], (g) => board(g, 1.06, .37)],
      ["mic", [-.16, -.8, .12], microphone, .8],
      ["ancMic", [-.21, .79, .18], microphone, .8],
      ["antenna", [-.22, -.39, -.13], antenna],
      ["stem", [-.16, -.27, -.25], (g) => {
        box(g, [.47, 1.43, .21], porcelain, [0, 0, 0], .091);
        box(g, [.23, .075, .16], aluminium, [0, -.69, -.019], .031);
      }],
      ["sensor", [-.37, .67, .3], (g) => box(g, [.2, .28, .16], graphite, [0, 0, 0], .042)],
    ]);
    return;
  }

  if (id === "open-hook" || id === "ear-clip") {
    const clip = id === "ear-clip";
    const head = clip ? [-.3, .83, 0] : [-.93, -.6, 0];
    const base = clip ? [-.26, -.84, 0] : [.87, -.6, 0];
    const shift = (location, x, z = 0) => [location[0] + x, location[1], location[2] + z];
    layOut([
      [clip ? "clip" : "hook", [.1, .0, 0], (g) => {
        if (clip) arc(g, [.68, .94], -Math.PI * .72, Math.PI * .72, .16, casing);
        else {
          tube(g, [[-.77, -.53, 0], [-1, .23, 0], [-.68, 1.14, -.15], [.18, 1.26, -.16], [.84, .64, 0], [.89, -.51, 0]], .17);
          tube(g, [[-.68, 1.07, -.09], [.16, 1.16, -.08], [.78, .64, 0]], .09, rubber);
        }
      }, .77],
      ["mesh", shift(head, -.36), (g) => meshGrille(g, .32)],
      ["front", shift(head, -.19), (g) => shell(g, .55, .28)],
      ["driver", shift(head, -.08), (g) => driver(g, .35)],
      ["rear", shift(head, .06), (g) => { const cap = new THREE.Group(); g.add(cap); cap.rotation.y = Math.PI; shell(cap, .53, .31); }],
      [clip ? "counter" : "rearCase", base, (g) => {
        const cap = mesh(g, new THREE.SphereGeometry(.54, detail(48), detail(28)), casing); cap.scale.set(clip ? 1.03 : 1.35, .79, .95);
        const cushion = mesh(g, new THREE.SphereGeometry(.31, detail(32), detail(20)), rubber, [.06, .15, .3]); cushion.scale.set(1.13, .81, .37);
      }],
    ], [
      ...(!clip ? [["baffle", shift(head, -.02), (g) => ring(g, .39, .068, graphite)]] : []),
      ["battery", shift(base, .06), (g) => battery(g, .79, .48)],
      ["board", shift(base, .04, .09), (g) => board(g, .87, .54)],
      ["mic", shift(head, .11, .2), microphone],
      ["antenna", shift(base, .05, -.08), antenna],
    ]);
    return;
  }

  if (id === "bone-conduction") {
    const head = [-1.31, .4, .17];
    context((g) => {
      const head = new THREE.Group(); g.add(head); head.position.set(1.35, .36, .12);
      box(head, [.61, .78, .55], casing, [0, 0, 0], .22);
      box(head, [.18, .64, .47], rubber, [-.28, 0, 0], .079);
    });
    layOut([
      ["neckband", [0, 0, 0], (g) => {
        tube(g, [[-1.5, .37, .2], [-1.74, .67, -.52], [-1.53, .19, -1.22], [0, -.13, -1.71], [1.53, .19, -1.22], [1.74, .67, -.52], [1.55, .37, .2]], .115);
      }, .61],
      ["face", [-1.59, .4, .18], (g) => box(g, [.18, .67, .53], rubber, [0, 0, 0], .084)],
      ["damper", [-1.47, .4, .16], (g) => { ring(g, .29, .045, rubber); disc(g, .22, .045, aluminium); }],
      ["transducer", head, (g) => {
        box(g, [.4, .62, .55], graphite, [0, 0, 0], .08);
        disc(g, .245, .11, aluminium, -.196);
        for (let i = 0; i < 4; i++) ring(g, .16, .023, copper, -.22 + .038 * i);
        box(g, [.12, .48, .39], casing, [.16, 0, 0], .054);
      }],
      ["baffle", [-1.2, .4, .16], (g) => box(g, [.12, .64, .54], aluminium, [0, 0, 0], .052)],
      ["rear", [-1.1, .4, .16], (g) => box(g, [.27, .71, .58], casing, [0, 0, 0], .12)],
    ], [
      ["rearCase", [-1.49, .39, -.47], (g) => box(g, [.47, .55, .94], casing, [0, 0, 0], .17)],
      ["battery", [-1.47, .35, -.53], (g) => battery(g, .9, .38)],
      ["board", [-1.5, .35, -.51], (g) => board(g, .92, .5)],
      ["mic", [-1.45, .68, -.48], microphone],
      ["control", [-1.44, .32, -.02], (g) => {
        box(g, [.38, .77, .16], graphite, [0, 0, 0], .065);
        for (const y of [-.19, .19]) box(g, [.23, .2, .15], rubber, [0, y, .08], .05);
      }],
    ]);
  }
}
