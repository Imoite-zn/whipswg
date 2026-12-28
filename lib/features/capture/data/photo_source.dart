import 'dart:typed_data';

import 'package:image_picker/image_picker.dart';

/// Where photos come from. Tests swap in a fake.
abstract class PhotoSource {
  Future<Uint8List?> camera();
  Future<Uint8List?> gallery();
  Future<List<Uint8List>> galleryMany();

  /// Android can close the app while the camera is open. This gets back a photo
  /// taken just before that happened.
  Future<List<Uint8List>> recoverLost();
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

  @override
  Future<List<Uint8List>> recoverLost() async {
    try {
      final lost = await _picker.retrieveLostData();
      return [for (final f in lost.files ?? const <XFile>[]) await f.readAsBytes()];
    } catch (_) {
      return const []; // only Android supports this
    }
  }
}
