import 'dart:convert';
import 'dart:typed_data';

import 'package:ride_swg/core/service/service_client.dart';

/// Guided photo positions. `id` must match `services/reconstruction/recon/slots.py`.
enum CaptureSlot {
  front('front', 'Front', 0),
  frontLeft('front_left', 'Front left', 45),
  left('left', 'Left side', 90),
  rearLeft('rear_left', 'Rear left', 135),
  rear('rear', 'Rear', 180),
  rearRight('rear_right', 'Rear right', 225),
  right('right', 'Right side', 270),
  frontRight('front_right', 'Front right', 315),
  highFront('high_front', 'High front', 0, high: true),
  highLeft('high_left', 'High left', 90, high: true),
  highRear('high_rear', 'High rear', 180, high: true),
  highRight('high_right', 'High right', 270, high: true);

  const CaptureSlot(this.id, this.label, this.angle, {this.high = false});

  final String id;
  final String label;

  /// Degrees round the car. "Left" is the driver's own left when seated.
  final int angle;

  /// Phone held up high, looking down at the car.
  final bool high;
}

class CapturePhoto {
  const CapturePhoto({required this.bytes, this.slot});

  final Uint8List bytes;

  /// Null for walk-around photos with no fixed position.
  final CaptureSlot? slot;
}

extension CaptureUpload on List<CapturePhoto> {
  List<UploadFile> get files =>
      [for (var i = 0; i < length; i++) UploadFile('photo_$i.jpg', this[i].bytes)];

  /// JSON list of positions, in the same order as [files].
  String get slotsJson => jsonEncode([for (final p in this) p.slot?.id]);
}
