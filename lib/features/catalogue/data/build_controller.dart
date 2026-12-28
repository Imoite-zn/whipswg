import 'package:flutter/foundation.dart';
import 'package:ride_swg/core/service/service_client.dart';
import 'package:ride_swg/features/catalogue/data/build_spec.dart';
import 'package:ride_swg/features/catalogue/data/catalogue_api.dart';

/// Holds one car's build while it is being changed, and keeps the 3D file up to date.
class BuildController extends ChangeNotifier {
  BuildController({required this.api, required this.carId, BuildSpec spec = const BuildSpec(), String? modelUrl})
      : _spec = spec,
        _modelUrl = modelUrl,
        _fileSpec = modelUrl == null ? null : spec;

  final CatalogueApi api;
  final String carId;

  BuildSpec _spec;
  BuildSpec get spec => _spec;

  /// The file on screen. Its colours may lag behind [spec]; the viewer fixes that.
  String? _modelUrl;
  String? get modelUrl => _modelUrl;
  String? get viewerUrl => _modelUrl == null ? null : api.client.resolve(_modelUrl!);

  /// What [_modelUrl] was made from.
  BuildSpec? _fileSpec;

  /// What the file now on its way is made from.
  BuildSpec? _pending;

  bool _busy = false;
  bool get busy => _busy;
  String? _error;
  String? get error => _error;

  int _request = 0;
  bool _gone = false;

  Future<void> start() async {
    if (_modelUrl == null) await _fetch();
  }

  Future<void> update(BuildSpec next) async {
    _spec = next;
    notifyListeners();
    // Compare with the file on its way, if any. Otherwise undoing a change
    // while it loads would leave the wrong shape on screen.
    final latest = _pending ?? _fileSpec;
    if (latest == null || next.needsNewFile(latest)) await _fetch();
  }

  Future<void> retry() => _fetch();

  /// Makes a file that holds every change, for saving. Null if it fails.
  Future<String?> finish() async => await _fetch() ? _modelUrl : null;

  Future<bool> _fetch() async {
    final request = ++_request, wanted = _spec;
    _pending = wanted;
    _busy = true;
    _error = null;
    notifyListeners();
    try {
      final url = await api.build(carId, wanted);
      // A newer change overtook this one, so its answer no longer matters.
      if (_gone || request != _request) return false;
      _modelUrl = url;
      _fileSpec = wanted;
      return true;
    } on ServiceException catch (e) {
      if (!_gone && request == _request) _error = e.message;
      return false;
    } finally {
      if (!_gone && request == _request) {
        _busy = false;
        _pending = null;
        notifyListeners();
      }
    }
  }

  @override
  void dispose() {
    _gone = true;
    super.dispose();
  }
}
