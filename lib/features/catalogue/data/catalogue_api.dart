import 'package:ride_swg/core/service/service_client.dart';
import 'package:ride_swg/features/capture/data/capture_photo.dart';
import 'package:ride_swg/features/capture/data/photo_source.dart';
import 'package:ride_swg/features/catalogue/data/build_spec.dart';

class AddonOption {
  const AddonOption(this.id, this.type, this.name);
  final String id, type, name;
}

class CatalogueCar {
  CatalogueCar.fromJson(Map<String, dynamic> j)
      : id = j['id'] as String,
        make = j['make'] as String,
        model = j['model'] as String,
        name = j['name'] as String,
        yearFrom = j['year_from'] as int,
        yearTo = j['year_to'] as int,
        credit = j['credit'] as String? ?? '',
        carbonHood = j['carbon_hood'] as bool? ?? false,
        addons = [
          for (final a in j['addons'] as List? ?? const [])
            AddonOption(a['id'] as String, a['type'] as String, a['name'] as String),
        ];

  final String id, make, model, name, credit;
  final int yearFrom, yearTo;
  final bool carbonHood;
  final List<AddonOption> addons;

  String get years => yearFrom == yearTo ? '$yearFrom' : '$yearFrom to $yearTo';
}

enum MatchKind { exact, otherTrim, otherYear, none }

class CatalogueMatch {
  const CatalogueMatch(this.kind, this.car);
  final MatchKind kind;
  final CatalogueCar? car;
}

class PhotoReading {
  const PhotoReading(this.spec, this.notes, {required this.colourOnly});
  final BuildSpec spec;
  final List<String> notes;
  final bool colourOnly;
}

class CatalogueApi {
  CatalogueApi([ServiceClient? client]) : client = client ?? ServiceClient();
  final ServiceClient client;

  Future<CatalogueMatch> match({required String make, required String model, String trim = '', int? year}) async {
    final query = Uri(queryParameters: {
      'make': make,
      'model': model,
      'trim': trim,
      if (year != null) 'year': '$year',
    }).query;
    final j = await client.getJson('/v1/cars/match?$query') as Map<String, dynamic>;
    final car = j['car'] as Map<String, dynamic>?;
    if (car == null) return const CatalogueMatch(MatchKind.none, null);
    final kind = switch (j['match']) {
      'exact' => MatchKind.exact,
      'other_trim' => MatchKind.otherTrim,
      _ => MatchKind.otherYear,
    };
    return CatalogueMatch(kind, CatalogueCar.fromJson(car));
  }

  Future<PhotoReading> readPhotos(String carId, List<CapturePhoto> photos) async {
    final j = await client.upload(
      '/v1/cars/$carId/read-photos',
      photos: photos.files,
      fields: {'slots': photos.slotsJson},
    ) as Map<String, dynamic>;
    return _reading(j);
  }

  /// The service looks at a few still pictures from the video, then deletes it.
  Future<PhotoReading> readVideo(String carId, CaptureVideo video, {void Function(double done)? onProgress}) async =>
      _reading(await client.uploadVideo(
        '/v1/cars/$carId/read-photos',
        stream: video.open(),
        length: video.bytes,
        name: video.name,
        onProgress: onProgress,
      ) as Map<String, dynamic>);

  PhotoReading _reading(Map<String, dynamic> j) => PhotoReading(
        BuildSpec.fromJson(j['spec'])!,
        (j['notes'] as List).cast<String>(),
        colourOnly: j['reader'] == 'colour',
      );

  /// Returns the service link of the finished model.
  Future<String> build(String carId, BuildSpec spec) async {
    final j = await client.postJson('/v1/builds', {'car_id': carId, 'spec': spec.toJson()});
    return (j as Map)['model_url'] as String;
  }
}
