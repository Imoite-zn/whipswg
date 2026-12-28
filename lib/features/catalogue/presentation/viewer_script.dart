import 'dart:convert';

import 'package:ride_swg/features/catalogue/data/build_spec.dart';

/// Recolours the car inside `<model-viewer>`, without loading the file again.
/// Must give the same look as `build.py`: FINISHES is copied from there, and a
/// test compares the two.
const viewerScript = r'''
(function () {
  if (window.rsShow) return;
  var FINISHES = {gloss:[0,0.35,1],metallic:[0.55,0.38,1],satin:[0.35,0.45,0],matte:[0,0.8,0],chrome:[1,0.06,0]};
  var looks = {};
  function coat(m, c) {
    var f = FINISHES[c.finish], p = m.pbrMetallicRoughness;
    if (p.baseColorTexture && p.baseColorTexture.texture) p.baseColorTexture.setTexture(null);
    if (p.metallicRoughnessTexture && p.metallicRoughnessTexture.texture) p.metallicRoughnessTexture.setTexture(null);
    p.setBaseColorFactor(c.hex);
    p.setMetallicFactor(f[0]);
    p.setRoughnessFactor(f[1]);
    m.setClearcoatFactor(f[2]);
    if (f[2]) m.setClearcoatRoughnessFactor(0.04);
  }
  async function paint(v, look) {
    if (!v.model) return;
    for (var m of v.model.materials) {
      var role = (/^rs_(paint|hood|rims|glass)(_\d+)?$/.exec(m.name) || [])[1];
      if (!role) continue;
      if (m.ensureLoaded) await m.ensureLoaded();
      if ((role === 'paint' || role === 'hood') && look.paint) coat(m, look.paint);
      if (role === 'rims' && look.rims) coat(m, look.rims);
      if (role === 'glass' && look.tint != null) {
        m.setAlphaMode('BLEND');
        m.pbrMetallicRoughness.setBaseColorFactor([0.01, 0.01, 0.012, Math.max(look.tint, 12) / 100]);
      }
    }
  }
  window.rsShow = function (id, look, orbit, tries) {
    var v = document.getElementById(id);
    if (!v) { if ((tries || 0) < 100) setTimeout(function () { rsShow(id, look, orbit, (tries || 0) + 1); }, 100); return; }
    looks[id] = look;
    if (v.getAttribute('camera-orbit') !== orbit) v.setAttribute('camera-orbit', orbit);
    if (!v.rsReady) {
      v.rsReady = true;
      v.addEventListener('load', function () { paint(v, looks[id]); });
    }
    paint(v, look);
  };
})();
''';

/// One call that brings the viewer in line with [spec].
String showCall(String viewerId, BuildSpec spec, String orbit) {
  final look = {'paint': spec.paint?.toJson(), 'rims': spec.rims?.toJson(), 'tint': spec.tint};
  return 'rsShow(${jsonEncode(viewerId)}, ${jsonEncode(look)}, ${jsonEncode(orbit)});';
}
