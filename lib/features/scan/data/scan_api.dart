import 'dart:async';

import 'package:ride_swg/core/service/service_client.dart';
import 'package:ride_swg/features/capture/data/capture_photo.dart';
import 'package:ride_swg/features/capture/data/photo_source.dart';

enum ScanKind { car, part }

enum ScanStatus { waiting, running, done, failed }

/// Where a scanned part goes on a car. Names match `Spot` in the service's `fit.py`.
enum PartSpot {
  rear('Rear'),
  roof('Roof'),
  bonnet('Bonnet'),
  front('Front'),
  left('Left side'),
  right('Right side');

  const PartSpot(this.label);
  final String label;
}

class Scan {
  Scan.fromJson(Map<String, dynamic> j)
      : id = j['id'] as String,
        status = ScanStatus.values.byName(j['status'] as String),
        stage = j['stage'] as String? ?? '',
        progress = (j['progress'] as num?)?.toDouble() ?? 0,
        modelUrl = j['model_url'] as String?,
        paint = j['paint'] as String?,
        error = j['error'] as String?,
        correctedCar = (j['corrected'] as Map?)?['car'] as String?,
        warnings = (j['warnings'] as List? ?? const []).cast<String>();

  final String id;
  final ScanStatus status;
  final String stage;
  final double progress;
  final String? modelUrl;

  /// "#RRGGBB" as measured from the photos.
  final String? paint;
  final String? error;

  /// The car whose real size corrected this scan, or null if we do not know it.
  final String? correctedCar;
  final List<String> warnings;

  String get stageLabel => switch (stage) {
        'waiting' => 'Waiting for a free place',
        'video' => 'Picking the best moments of your video',
        'cutout' => 'Cutting out the background',
        'cameras' => 'Working out where you stood',
        'shape' => 'Carving the shape',
        'colour' => 'Adding the colours',
        _ => 'Finishing up',
      };

  /// The scan behind a saved link, or null if the link is something else.
  static String? idFrom(String modelUrl) =>
      RegExp(r'^/v1/scans/([0-9a-f]{32})/model\.glb$').firstMatch(modelUrl)?.group(1);
}

/// What the person says the car is. The service uses its real size to correct the scan.
class CarIdentity {
  const CarIdentity(this.make, this.model, this.year);
  final String make, model;
  final int? year;
  Map<String, String> get fields => {'make': make, 'model': model, if (year != null) 'year': '$year'};
}

class ScanApi {
  ScanApi([ServiceClient? client, this.pollEvery = const Duration(seconds: 2)]) : client = client ?? ServiceClient();

  final ServiceClient client;
  final Duration pollEvery;

  Future<Scan> start(List<CapturePhoto> photos, ScanKind kind, {double? lengthM, CarIdentity? car}) async => Scan.fromJson(
        await client.upload('/v1/scans', photos: photos.files, fields: {
          'slots': photos.slotsJson,
          'kind': kind.name,
          if (lengthM != null) 'length_m': '$lengthM',
          ...?car?.fields,
        }) as Map<String, dynamic>,
      );

  /// The service picks the still pictures it needs from the video.
  Future<Scan> startVideo(CaptureVideo video, ScanKind kind,
          {double? lengthM, CarIdentity? car, void Function(double done)? onProgress}) async =>
      Scan.fromJson(await client.uploadVideo(
        '/v1/scans',
        stream: video.open(),
        length: video.bytes,
        name: video.name,
        fields: {'kind': kind.name, if (lengthM != null) 'length_m': '$lengthM', ...?car?.fields},
        onProgress: onProgress,
      ) as Map<String, dynamic>);

  /// Reports until the scan is done or has failed. Short network drops are ignored.
  Stream<Scan> follow(String id) async* {
    var misses = 0;
    while (true) {
      try {
        final scan = Scan.fromJson(await client.getJson('/v1/scans/$id') as Map<String, dynamic>);
        misses = 0;
        yield scan;
        if (scan.status == ScanStatus.done || scan.status == ScanStatus.failed) return;
      } on ServiceException catch (e) {
        if (e.statusCode != null && e.statusCode! < 500 || ++misses >= 5) rethrow;
      }
      await Future<void>.delayed(pollEvery);
    }
  }

  Future<void> delete(String id) => client.delete('/v1/scans/$id');

  /// Returns a new model: the car with the part on it. The car itself is kept.
  Future<Scan> addPart(String carId, String partId, PartSpot spot,
          {double turnDeg = 0, double raiseCm = 0, double forwardCm = 0}) async =>
      Scan.fromJson(await client.postJson('/v1/scans/$carId/parts', {
        'part_id': partId,
        'spot': spot.name,
        'turn_deg': turnDeg,
        'raise_cm': raiseCm,
        'forward_cm': forwardCm,
      }) as Map<String, dynamic>);
}
