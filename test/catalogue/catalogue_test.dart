import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ride_swg/core/service/service_client.dart';
import 'package:ride_swg/features/capture/data/photo_source.dart';
import 'package:ride_swg/features/catalogue/data/build_controller.dart';
import 'package:ride_swg/features/catalogue/data/build_spec.dart';
import 'package:ride_swg/features/catalogue/data/catalogue_api.dart';
import 'package:ride_swg/features/catalogue/presentation/add_catalogue_car_screen.dart';
import 'package:ride_swg/features/catalogue/presentation/car_viewer.dart';
import 'package:ride_swg/features/catalogue/presentation/viewer_script.dart';
import 'package:ride_swg/features/garage/data/car_model.dart';
import 'package:ride_swg/features/garage/data/garage_provider.dart';
import 'package:ride_swg/features/mod_builder/data/mod_options_data.dart';
import 'package:ride_swg/features/mod_builder/data/mod_to_spec.dart';
import 'package:ride_swg/features/mod_builder/presentation/mod_builder_screen.dart';

final _png = base64Decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==');

class _Gallery implements PhotoSource {
  @override
  Future<Uint8List?> camera() async => _png;
  @override
  Future<Uint8List?> gallery() async => _png;
  @override
  Future<List<Uint8List>> galleryMany() async => [_png, _png];
  @override
  Future<List<Uint8List>> recoverLost() async => [];
  @override
  Future<CaptureVideo?> recordVideo() async =>
      CaptureVideo(name: 'walk.mp4', bytes: 3, open: () => Stream.value([1, 2, 3]));
  @override
  Future<CaptureVideo?> galleryVideo() async => null;
  @override
  Future<CaptureVideo?> recoverLostVideo() async => null;
}

/// Answers like the real service, and remembers what it was asked to build.
class _Service {
  final specs = <Map<String, dynamic>>[];
  String match = 'exact';
  bool failBuilds = false;
  String upload = '';

  late final api = CatalogueApi(ServiceClient(baseUrl: 'http://svc', client: MockClient(_answer)));

  Future<http.Response> _answer(http.Request r) async {
    http.Response json(Object body, [int code = 200]) => http.Response(jsonEncode(body), code);
    if (r.url.path == '/v1/cars/match') {
      return json({
        'match': match,
        'car': match == 'none'
            ? null
            : {
                'id': 'bmw-x7', 'make': 'BMW', 'model': 'X7', 'name': 'BMW X7', 'year_from': 2023, 'year_to': 2026,
                'credit': 'Someone', 'carbon_hood': true,
                'addons': [
                  {'id': 'spoiler_gt_wing', 'type': 'spoiler', 'name': 'GT wing'},
                  {'id': 'wheels_mesh', 'type': 'wheels', 'name': 'Mesh wheels'},
                ],
              },
      });
    }
    if (r.url.path.endsWith('/read-photos')) {
      upload = latin1.decode(r.bodyBytes);
      return json({
        'reader': 'vision',
        'certainty': <String, String>{},
        'notes': ['Also seen, not in 3D yet: roof box.'],
        'spec': {'paint': {'hex': '#123456', 'finish': 'satin'}, 'rims': null, 'tint': 60, 'carbon_hood': false, 'addons': ['spoiler_gt_wing']},
      });
    }
    if (failBuilds) return json({'detail': 'Builder is resting.'}, 422);
    specs.add((jsonDecode(r.body) as Map)['spec'] as Map<String, dynamic>);
    return json({'model_url': '/v1/builds/${specs.length}.glb'});
  }
}

class _Garage extends GarageNotifier {
  @override
  List<CarModel> build() => [];
  @override
  Future<void> addCar(CarModel car) async => state = [car, ...state];
}

void main() {
  late _Service service;
  setUp(() {
    service = _Service();
    CarViewer.standIn = (v) => Text('viewer ${v.url}');
  });
  tearDown(() => CarViewer.standIn = null);

  group('BuildSpec', () {
    test('survives saving and loading', () {
      const spec = BuildSpec(
          paint: Coat('#123456', 'matte'), tint: 60, carbonHood: true, addons: {'wheels': 'wheels_mesh', 'spoiler': 'spoiler_lip'});
      final back = BuildSpec.fromJson(jsonDecode(jsonEncode(spec.toJson())))!;
      expect(back.toJson(), spec.toJson());
      expect(back.withAddon('spoiler', null).addons, {'wheels': 'wheels_mesh'});
    });

    test('only shape changes need a new file', () {
      const base = BuildSpec(paint: Coat('#123456'));
      expect(base.copyWith(paint: const Coat('#FFFFFF'), tint: 50, rims: const Coat('#000000')).needsNewFile(base), isFalse);
      expect(base.copyWith(carbonHood: true).needsNewFile(base), isTrue);
      expect(base.withAddon('spoiler', 'spoiler_lip').needsNewFile(base), isTrue);
      expect(const BuildSpec().needsNewFile(base), isTrue);
    });
  });

  group('BuildController', () {
    test('undoing a change while it loads puts the old shape back', () async {
      final c = BuildController(api: service.api, carId: 'x', modelUrl: '/v1/builds/old.glb');
      final adding = c.update(c.spec.withAddon('spoiler', 'spoiler_gt_wing'));
      final undoing = c.update(c.spec.withAddon('spoiler', null));
      await Future.wait([adding, undoing]);
      expect(service.specs.last['addons'], isEmpty);
      expect(c.modelUrl, '/v1/builds/2.glb');
      expect(c.busy, isFalse);
    });

    test('a failure keeps the last model and can be retried', () async {
      final c = BuildController(api: service.api, carId: 'x', modelUrl: '/v1/builds/old.glb');
      service.failBuilds = true;
      await c.update(c.spec.copyWith(carbonHood: true));
      expect((c.error, c.modelUrl), ('Builder is resting.', '/v1/builds/old.glb'));
      service.failBuilds = false;
      await c.retry();
      expect((c.error, c.modelUrl), (null, '/v1/builds/1.glb'));
    });
  });

  test('viewer and service agree on every finish', () {
    final python = File('services/reconstruction/recon/build.py').readAsStringSync();
    final table = RegExp(r'FINISHES = \{(.*?)\}', dotAll: true).firstMatch(python)!.group(1)!;
    final js = RegExp(r'FINISHES = \{(.*?)\}').firstMatch(viewerScript)!.group(1)!;
    Map<String, List<double>> read(String s, String open, String close) => {
          for (final m in RegExp('"?(\\w+)"?:\\s*\\$open([^\\$close]*)\\$close').allMatches(s))
            m.group(1)!: m.group(2)!.split(',').map((x) => double.parse(x.trim())).toList(),
        };
    expect(read(js, '[', ']'), read(table, '(', ')'));
    expect(read(js, '[', ']').keys, unorderedEquals(Coat.finishes));
  });

  test('every shop part is linked to a model, or known to have none', () {
    for (final p in ModularBodyPart.allParts) {
      if (p.slot == 'Hood' || p.slot == 'Rear Diffuser') continue;
      expect(partModels, contains(p.id));
    }
    for (final w in WheelSetupOption.wheels) {
      expect(wheelModels, contains(w.id));
    }
  });

  test('cars without a build save without the new columns', () {
    final map = CarModel.demo.first.toSupabaseMap();
    expect(map.keys, isNot(contains('base_model_id')));
    expect(map.keys, isNot(contains('build_spec')));
    final car = CarModel.demo.first.copyWith(baseModelId: 'x', buildSpec: const BuildSpec(tint: 20));
    expect(CarModel.fromMap(car.toSupabaseMap()).buildSpec!.tint, 20);
  });

  Future<ProviderContainer> show(WidgetTester tester, Widget screen) async {
    tester.view.physicalSize = const Size(1200, 3200);
    tester.view.devicePixelRatio = 1.5;
    addTearDown(tester.view.reset);
    final container = ProviderContainer(overrides: [garageProvider.overrideWith(_Garage.new)]);
    addTearDown(container.dispose);
    final router = GoRouter(initialLocation: '/go', routes: [
      GoRoute(path: '/', builder: (_, _) => const Text('garage'), routes: [GoRoute(path: 'go', builder: (_, _) => screen)]),
      GoRoute(path: '/garage/upload-car', builder: (_, s) => Text('manual ${s.uri.queryParameters['make']}')),
    ]);
    await tester.pumpWidget(UncontrolledProviderScope(container: container, child: MaterialApp.router(routerConfig: router)));
    await tester.pumpAndSettle();
    return container;
  }

  Future<void> identify(WidgetTester tester) async {
    await tester.enterText(find.byType(TextFormField).at(0), 'BMW');
    await tester.enterText(find.byType(TextFormField).at(1), 'X7');
    await tester.enterText(find.byType(TextFormField).at(2), '2024');
    await tester.tap(find.text('Find my car'));
    await tester.pumpAndSettle();
  }

  testWidgets('identify, photograph, correct and save a car', (tester) async {
    final garage = await show(tester, AddCatalogueCarScreen(api: service.api, photoSource: _Gallery()));
    await tester.tap(find.text('Find my car'));
    await tester.pumpAndSettle();
    expect(find.text('Enter the make'), findsOneWidget, reason: 'make and model come first');

    await identify(tester);
    await tester.tap(find.byTooltip('Choose from gallery'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Read my photos'));
    await tester.pumpAndSettle();
    expect(find.text('viewer http://svc/v1/builds/1.glb'), findsOneWidget);
    expect(find.textContaining('roof box'), findsOneWidget);

    await tester.tap(find.text('Mesh wheels'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Add to garage'));
    await tester.pumpAndSettle();
    final car = garage.read(garageProvider).single;
    expect((car.brand, car.name, car.year, car.baseModelId), ('BMW', 'X7', 2024, 'bmw-x7'));
    expect(car.buildSpec!.addons, {'spoiler': 'spoiler_gt_wing', 'wheels': 'wheels_mesh'});
    expect((car.colorHex, car.modelUrl), ('#123456', '/v1/builds/${service.specs.length}.glb'));
  });

  testWidgets('a video can be read instead of photos', (tester) async {
    await show(tester, AddCatalogueCarScreen(api: service.api, photoSource: _Gallery()));
    await identify(tester);
    await tester.tap(find.text('Video'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Record'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Read my video'));
    await tester.pumpAndSettle();
    expect(service.upload, contains('name="video"; filename="walk.mp4"'));
    expect(find.text('viewer http://svc/v1/builds/1.glb'), findsOneWidget);
  });

  testWidgets('an unknown car can still be added by hand', (tester) async {
    service.match = 'none';
    await show(tester, AddCatalogueCarScreen(api: service.api, photoSource: _Gallery()));
    await identify(tester);
    await tester.tap(find.text('Add it without a matching 3D model'));
    await tester.pumpAndSettle();
    expect(find.text('manual BMW'), findsOneWidget);
  });

  testWidgets('a near match is offered, never assumed', (tester) async {
    service.match = 'other_year';
    await show(tester, AddCatalogueCarScreen(api: service.api, photoSource: _Gallery()));
    await identify(tester);
    expect(find.textContaining('BMW X7 (2023 to 2026)'), findsOneWidget);
    await tester.tap(find.text('Use this one'));
    await tester.pumpAndSettle();
    expect(find.text('Read my photos'), findsOneWidget);
  });

  testWidgets('mod builder changes and saves a catalogue car', (tester) async {
    final car = CarModel.demo.first.copyWith(
      modelUrl: '/v1/builds/old.glb', baseModelId: 'bmw-x7', buildSpec: const BuildSpec(paint: Coat('#123456')));
    final garage = await show(tester, ModBuilderScreen(car: car, catalogueApi: service.api));
    expect(find.text('viewer http://svc/v1/builds/old.glb'), findsOneWidget);
    expect(service.specs, isEmpty, reason: 'opening must not change the car');

    await tester.tap(find.text('Rosso Corsa Red').last);
    await tester.pumpAndSettle();
    expect(service.specs, isEmpty, reason: 'colour is instant');

    await tester.tap(find.text('WHEELS & STANCE'));
    await tester.pumpAndSettle();
    await tester.tap(find.textContaining('BBS CH-R'));
    await tester.pumpAndSettle();
    expect(service.specs.single['addons'], ['wheels_mesh']);

    await tester.tap(find.byTooltip('Save Build to Garage'));
    await tester.pumpAndSettle();
    final saved = garage.read(garageProvider).single;
    expect(saved.buildSpec!.paint, const Coat('#D62828'));
    expect(saved.modelUrl, '/v1/builds/2.glb');
  });
}
