import 'dart:typed_data';

import 'package:image_picker/image_picker.dart';

/// A video on the phone. It is sent straight from storage: loading it whole
/// could use up the phone's memory.
class CaptureVideo {
  const CaptureVideo({required this.name, required this.bytes, required this.open});

  final String name;

  /// Size in bytes.
  final int bytes;
  final Stream<List<int>> Function() open;

  /// Must match MAX_VIDEO_BYTES in the service's `api.py`.
  static const maxMegabytes = 400;
  bool get tooBig => bytes > maxMegabytes * 1024 * 1024;
  String get size => '${(bytes / (1024 * 1024)).ceil()} MB';
}

/// Where photos and videos come from. Tests swap in a fake.
abstract class PhotoSource {
  Future<Uint8List?> camera();
  Future<Uint8List?> gallery();
  Future<List<Uint8List>> galleryMany();

  /// Android can close the app while the camera is open. This gets back a photo
  /// taken just before that happened.
  Future<List<Uint8List>> recoverLost();

  Future<CaptureVideo?> recordVideo();
  Future<CaptureVideo?> galleryVideo();
  Future<CaptureVideo?> recoverLostVideo();
}

class DevicePhotoSource implements PhotoSource {
  DevicePhotoSource([ImagePicker? picker]) : _picker = picker ?? ImagePicker();
  final ImagePicker _picker;

  // Enough detail for the service (it works at 1600 px) without 10 MB uploads.
  // Asking for a quality also makes iPhones hand over JPEG instead of HEIC.
  static const _side = 2400.0, _quality = 88;

  @override
  Future<Uint8List?> camera() => _pick(ImageSource.camera);

  @override
  Future<Uint8List?> gallery() => _pick(ImageSource.gallery);

  Future<Uint8List?> _pick(ImageSource source) async {
    final file = await _picker.pickImage(
      source: source,
      maxWidth: _side,
      maxHeight: _side,
      imageQuality: _quality,
      // Skips the full photo-library permission prompt on iOS.
      requestFullMetadata: false,
    );
    return file?.readAsBytes();
  }

  @override
  Future<List<Uint8List>> galleryMany() async {
    final files = await _picker.pickMultiImage(
      maxWidth: _side,
      maxHeight: _side,
      imageQuality: _quality,
      requestFullMetadata: false,
    );
    return [for (final f in files) await f.readAsBytes()];
  }

  // The phone hands this over only once, so photos and videos share the answer.
  Future<LostDataResponse>? _lost;

  Future<List<XFile>> _recover({required bool video}) async {
    try {
      final lost = await (_lost ??= _picker.retrieveLostData());
      return (lost.type == RetrieveType.video) == video ? lost.files ?? const [] : const [];
    } catch (_) {
      return const []; // only Android supports this
    }
  }

  @override
  Future<List<Uint8List>> recoverLost() async =>
      [for (final f in await _recover(video: false)) await f.readAsBytes()];

  @override
  Future<CaptureVideo?> recordVideo() => _video(ImageSource.camera);

  @override
  Future<CaptureVideo?> galleryVideo() => _video(ImageSource.gallery);

  @override
  Future<CaptureVideo?> recoverLostVideo() async {
    final files = await _recover(video: true);
    return files.isEmpty ? null : _wrap(files.first);
  }

  Future<CaptureVideo?> _video(ImageSource source) async {
    final file = await _picker.pickVideo(source: source, maxDuration: const Duration(seconds: 60));
    return file == null ? null : _wrap(file);
  }

  Future<CaptureVideo> _wrap(XFile f) async =>
      CaptureVideo(name: f.name, bytes: await f.length(), open: () => f.openRead());
}
