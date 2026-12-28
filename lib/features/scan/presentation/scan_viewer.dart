import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:model_viewer_plus/model_viewer_plus.dart';
import 'package:ride_swg/features/scan/presentation/run_js_stub.dart'
    if (dart.library.js_interop) 'package:ride_swg/features/scan/presentation/run_js_web.dart';

/// Repaints a scan without loading it again. HEADROOM must match `glb.py`; a
/// test compares the two.
const scanViewerScript = r'''
(function () {
  if (window.rsScan) return;
  var HEADROOM = 1.25, looks = {};
  function linear(hex, i) { var c = parseInt(hex.substr(i, 2), 16) / 255; return c <= 0.04045 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); }
  async function paint(v, look) {
    if (!v.model || !look.hex) return;
    for (var m of v.model.materials) {
      if (m.name !== 'rs_paint') continue;
      if (m.ensureLoaded) await m.ensureLoaded();
      m.pbrMetallicRoughness.setBaseColorFactor([1, 3, 5].map(function (i) { return Math.min(1, linear(look.hex, i) * HEADROOM); }).concat(1));
      m.pbrMetallicRoughness.setRoughnessFactor(look.rough);
    }
  }
  window.rsScan = function (id, look, orbit, tries) {
    var v = document.getElementById(id);
    if (!v) { if ((tries || 0) < 100) setTimeout(function () { rsScan(id, look, orbit, (tries || 0) + 1); }, 100); return; }
    looks[id] = look;
    if (v.getAttribute('camera-orbit') !== orbit) v.setAttribute('camera-orbit', orbit);
    if (!v.rsReady) { v.rsReady = true; v.addEventListener('load', function () { paint(v, looks[id]); }); }
    paint(v, look);
  };
})();
''';

/// Shows a scan. [paintHex] recolours only the painted parts.
class ScanViewer extends StatefulWidget {
  const ScanViewer({
    super.key,
    required this.url,
    required this.label,
    this.paintHex,
    this.roughness = 0.45,
    this.orbit = '35deg 75deg 105%',
  });

  final String url;
  final String label;
  final String? paintHex;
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
    final look = {'hex': widget.paintHex, 'rough': widget.roughness};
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
