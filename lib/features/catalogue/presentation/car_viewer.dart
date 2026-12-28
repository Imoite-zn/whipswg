import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:model_viewer_plus/model_viewer_plus.dart';
import 'package:ride_swg/features/catalogue/data/build_spec.dart';
import 'package:ride_swg/features/catalogue/presentation/run_js_stub.dart'
    if (dart.library.js_interop) 'package:ride_swg/features/catalogue/presentation/run_js_web.dart';
import 'package:ride_swg/features/catalogue/presentation/viewer_script.dart';

/// Shows a prepared car. Colour, tint and camera changes are instant; only a new
/// [url] loads a file.
class CarViewer extends StatefulWidget {
  const CarViewer({super.key, required this.url, required this.spec, required this.label, this.orbit = '35deg 78deg 105%'});

  final String url;
  final BuildSpec spec;
  final String label;
  final String orbit;

  /// Tests have no web view, so they show this instead.
  @visibleForTesting
  static Widget Function(CarViewer viewer)? standIn;

  @override
  State<CarViewer> createState() => _CarViewerState();
}

class _CarViewerState extends State<CarViewer> {
  static int _count = 0;
  final String _id = 'rs-viewer-${_count++}';
  void Function(String code)? _run;

  @override
  void initState() {
    super.initState();
    if (kIsWeb) {
      _run = runPageScript;
      _show();
    }
  }

  @override
  void didUpdateWidget(CarViewer old) {
    super.didUpdateWidget(old);
    if (old.url != widget.url) {
      _run = kIsWeb ? runPageScript : null; // a new page is on its way
    }
    _show();
  }

  void _show() => _run?.call('$viewerScript${showCall(_id, widget.spec, widget.orbit)}');

  @override
  Widget build(BuildContext context) => CarViewer.standIn?.call(widget) ?? ModelViewer(
        key: ValueKey(widget.url),
        id: _id,
        src: widget.url,
        alt: widget.label,
        cameraControls: true,
        cameraOrbit: widget.orbit,
        shadowIntensity: 1,
        shadowSoftness: 0.8,
        exposure: 1.1,
        backgroundColor: Colors.transparent,
        ar: false,
        // On phones this runs inside the page, so the first look is right
        // even before the controller is ready.
        relatedJs: kIsWeb ? null : '$viewerScript${showCall(_id, widget.spec, widget.orbit)}',
        onWebViewCreated: (controller) {
          _run = (code) => controller.runJavaScript(code);
          _show();
        },
      );
}
