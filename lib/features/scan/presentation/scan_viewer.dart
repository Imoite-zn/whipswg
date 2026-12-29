import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:model_viewer_plus/model_viewer_plus.dart';
import 'package:ride_swg/features/scan/presentation/run_js_stub.dart'
    if (dart.library.js_interop) 'package:ride_swg/features/scan/presentation/run_js_web.dart';

/// Repaints a car without loading it again.
///
/// A scan has one paint material, `rs_paint`, and HEADROOM must match `glb.py`
/// (a test compares the two). Any other GLB is searched by material name, because
/// artists name things their own way. If a colour that was asked for cannot be
/// applied, the viewer says so instead of doing nothing.
const scanViewerScript = r'''
(function () {
  if (window.rsScan) return;
  var HEADROOM = 1.25, looks = {};
  function linear(hex, i) { var c = parseInt(hex.substr(i, 2), 16) / 255; return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); }
  function factor(hex, boost) { return [1, 3, 5].map(function (i) { return Math.min(1, linear(hex, i) * boost); }).concat(1); }
  // The first rule that finds something wins, so "CarPaint" beats "body".
  var PAINT = [/car_?paint/i, /paint/i, /body(?!shell)|exterior/i];
  var NOT_PAINT = /interior|glass|window|light|lamp|logo|badge|under|tire|tyre|brake|caliper/i;
  var RIMS = /wheel|rim(?![a-z])|felge|alloy/i;
  var NOT_RIMS = /steer|spare|logo|badge|brake|caliper|arch|well|tire|tyre|rubber/i;
  function find(all, rules, not) {
    for (var rule of rules) {
      var hits = all.filter(function (m) { return rule.test(m.name || '') && !not.test(m.name); });
      if (hits.length) return hits;
    }
    return [];
  }
  async function coat(m, hex, rough) {
    if (m.ensureLoaded) await m.ensureLoaded();
    var p = m.pbrMetallicRoughness;
    if (p.baseColorTexture && p.baseColorTexture.texture) p.baseColorTexture.setTexture(null);
    if (p.metallicRoughnessTexture && p.metallicRoughnessTexture.texture) p.metallicRoughnessTexture.setTexture(null);
    p.setBaseColorFactor(factor(hex, 1));
    p.setMetallicFactor(0);
    p.setRoughnessFactor(rough);
    m.setClearcoatFactor(rough < 0.5 ? 1 : 0);
  }
  // Rims often share one "black" material with the grille and dashboard, so
  // colouring that material would colour all of them. Instead, find the wheel
  // shapes by name and place (low, and at the sides) and give them a material of
  // their own. The viewer has no public way to do this, so it reads its scene.
  function findRims(v) {
    if (v.rsRims && v.rsRims.model === v.model) return v.rsRims;
    var found = [], key = Object.getOwnPropertySymbols(v).find(function (s) { return s.description === 'scene'; });
    var scene = key && v[key], root = scene && scene._model;
    if (root) {
      var parts = [], lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
      root.updateWorldMatrix(true, true);
      var home = root.matrixWorld.clone().invert();
      root.traverse(function (o) {
        if (!o.isMesh) return;
        if (!o.geometry.boundingBox) o.geometry.computeBoundingBox();
        var b = o.geometry.boundingBox.clone().applyMatrix4(home.clone().multiply(o.matrixWorld));
        var a = b.min.toArray(), z = b.max.toArray();
        for (var i = 0; i < 3; i++) { lo[i] = Math.min(lo[i], a[i]); hi[i] = Math.max(hi[i], z[i]); }
        parts.push({o: o, lo: a, hi: z, name: o.name + ' ' + (o.parent ? o.parent.name : '')});
      });
      var side = hi[0] - lo[0] < hi[2] - lo[2] ? 0 : 2, tall = hi[1] - lo[1];
      parts.forEach(function (p) {
        var out = Math.abs((p.lo[side] + p.hi[side]) / 2 - (lo[side] + hi[side]) / 2);
        var low = p.hi[1] - lo[1] < 0.6 * tall, outside = out > 0.25 * (hi[side] - lo[side]);
        if (low && outside && RIMS.test(p.name) && !NOT_RIMS.test(p.name + ' ' + p.o.material.name)) found.push(p.o);
      });
      found.forEach(function (o) { o.material = o.material.clone(); });
    }
    found.model = v.model;
    found.scene = scene;
    return v.rsRims = found;
  }
  function coatRims(rims, hex) {
    var c = factor(hex, 1);
    rims.forEach(function (o) {
      var m = o.material;
      m.map = m.metalnessMap = m.roughnessMap = null;
      m.color.setRGB(c[0], c[1], c[2]);
      m.metalness = 0.3;
      m.roughness = 0.35;
      m.needsUpdate = true;
    });
    if (rims.scene && rims.scene.queueRender) rims.scene.queueRender();
  }
  function say(v, text) {
    var box = v.querySelector('.rs-note');
    if (!box) {
      box = document.createElement('div');
      box.className = 'rs-note';
      box.style.cssText = 'position:absolute;left:12px;right:12px;top:44px;font:12px sans-serif;color:#fff;text-align:center;pointer-events:none;text-shadow:0 0 4px #000';
      v.appendChild(box);
    }
    box.textContent = text;
  }
  async function paint(v, look) {
    if (!v.model) return;
    var all = v.model.materials, own = all.filter(function (m) { return m.name === 'rs_paint'; });
    var scan = all.some(function (m) { return /^rs_(paint|rest)$/.test(m.name); });
    var body = scan ? own : find(all, PAINT, NOT_PAINT), rims = scan || !look.rims ? [] : findRims(v);
    if (look.hex) for (var m of body) {
      if (!scan) { await coat(m, look.hex, look.rough); continue; }
      if (m.ensureLoaded) await m.ensureLoaded();
      m.pbrMetallicRoughness.setBaseColorFactor(factor(look.hex, HEADROOM));
      m.pbrMetallicRoughness.setRoughnessFactor(look.rough);
    }
    if (look.rims) coatRims(rims, look.rims);
    var stuck = [];
    if (look.asked && look.hex && !body.length) stuck.push('paint');
    if (look.rims && !rims.length) stuck.push('rims');
    say(v, stuck.length ? 'Cannot recolour the ' + stuck.join(' or ') + ': this 3D file has no part named that way.' : '');
  }
  window.rsScan = function (id, look, orbit, tries) {
    var v = document.getElementById(id);
    if (!v) { if ((tries || 0) < 100) setTimeout(function () { rsScan(id, look, orbit, (tries || 0) + 1); }, 100); return; }
    looks[id] = look;
    if (v.getAttribute('camera-orbit') !== orbit) v.setAttribute('camera-orbit', orbit);
    v.toggleAttribute('auto-rotate', !!look.spin);
    if (!v.rsReady) { v.rsReady = true; v.addEventListener('load', function () { paint(v, looks[id]); }); }
    paint(v, look);
  };
})();
''';

/// Shows a car. [paintHex] recolours only the painted parts, [rimHex] only the
/// rims. A scan has no separate rims.
class ScanViewer extends StatefulWidget {
  const ScanViewer({
    super.key,
    required this.url,
    required this.label,
    this.paintHex,
    this.rimHex,
    this.asked = false,
    this.spin = false,
    this.exposure = 1,
    this.roughness = 0.45,
    this.orbit = '35deg 75deg 105%',
  });

  final String url;
  final String label;
  final String? paintHex;
  final String? rimHex;

  /// The person chose this colour, so say so if it cannot be applied.
  final bool asked;
  final bool spin;
  final double exposure;
  final double roughness;
  final String orbit;

  /// Tests have no web view, so they show this instead.
  @visibleForTesting
  static Widget Function(ScanViewer viewer)? standIn;

  @override
  State<ScanViewer> createState() => _ScanViewerState();
}

class _ScanViewerState extends State<ScanViewer> {
  static int _count = 0;
  final String _id = 'rs-scan-${_count++}';
  void Function(String code)? _run;

  String get _script {
    final look = {
      'hex': widget.paintHex,
      'rims': widget.rimHex,
      'asked': widget.asked,
      'spin': widget.spin,
      'rough': widget.roughness,
    };
    return '${scanViewerScript}rsScan(${jsonEncode(_id)}, ${jsonEncode(look)}, ${jsonEncode(widget.orbit)});';
  }

  void _show() {
    if (ScanViewer.standIn == null) _run?.call(_script);
  }

  @override
  void initState() {
    super.initState();
    if (kIsWeb) {
      _run = runPageScript;
      _show();
    }
  }

  @override
  void didUpdateWidget(ScanViewer old) {
    super.didUpdateWidget(old);
    if (old.url != widget.url) _run = kIsWeb ? runPageScript : null; // a new page is on its way
    _show();
  }

  @override
  Widget build(BuildContext context) =>
      ScanViewer.standIn?.call(widget) ??
      ModelViewer(
        key: ValueKey(widget.url),
        id: _id,
        src: widget.url,
        alt: widget.label,
        cameraControls: true,
        cameraOrbit: widget.orbit,
        shadowIntensity: 1,
        shadowSoftness: 0.8,
        exposure: widget.exposure,
        autoRotate: widget.spin,
        backgroundColor: Colors.transparent,
        ar: false,
        // On phones this runs inside the page itself.
        relatedJs: kIsWeb ? null : _script,
        onWebViewCreated: (controller) {
          _run = (code) => controller.runJavaScript(code);
          _show();
        },
      );
}
