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
import 'package:ride_swg/features/garage/data/car_model.dart';
import 'package:ride_swg/features/garage/data/garage_provider.dart';
import 'package:ride_swg/features/mod_builder/presentation/mod_builder_screen.dart';
import 'package:ride_swg/features/scan/data/scan_api.dart';
import 'package:ride_swg/features/scan/presentation/scan_screen.dart';
import 'package:ride_swg/features/scan/presentation/scan_viewer.dart';

final _png = base64Decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==');
final _carId = 'a' * 32, _partId = 'b' * 32, _bothId = 'c' * 32;
String _url(String id) => '/v1/scans/$id/model.glb';

class _Gallery implements PhotoSource {
  @override
  Future<Uint8List?> camera() async => _png;
  @override
  Future<Uint8List?> gallery() async => _png;
  @override
  Future<List<Uint8List>> galleryMany() async => List.filled(20, _png);
  @override
  Future<List<Uint8List>> recoverLost() async => [];
  @override
  Future<CaptureVideo?> recordVideo() async => _clip;
  @override
  Future<CaptureVideo?> galleryVideo() async => CaptureVideo(name: 'big.mp4', bytes: 900 << 20, open: () => const Stream.empty());
  @override
  Future<CaptureVideo?> recoverLostVideo() async => null;
}

final _clip = CaptureVideo(name: 'walk.mp4', bytes: 6, open: () => Stream.fromIterable([[1, 2, 3], [4, 5, 6]]));

class _Garage extends GarageNotifier {
  _Garage(this.start);
  final List<CarModel> start;
  @override
  List<CarModel> build() => start;
  @override
  Future<void> addCar(CarModel car) async => state = [car, ...state.where((c) => c.id != car.id)];
}

/// Answers like the real service. [answers] are the status replies, in order.
class _Service {
  _Service(this.id, this.answers);
  final String id;
  final List<Object> answers;
  Map<String, dynamic>? fit;
  String upload = '';

  late final api = ScanApi(ServiceClient(baseUrl: 'http://svc', client: MockClient(_answer)), Duration.zero);

  Future<http.Response> _answer(http.Request r) async {
    if (r.url.path.endsWith('/parts')) {
      fit = jsonDecode(r.body) as Map<String, dynamic>;
      return http.Response(jsonEncode({'id': _bothId, 'status': 'done', 'model_url': _url(_bothId)}), 200);
    }
    if (r.method == 'POST') {
      upload = latin1.decode(r.bodyBytes);
      return http.Response(jsonEncode({'id': id, 'status': 'waiting', 'stage': 'waiting', 'progress': 0}), 202);
    }
    final a = answers.length > 1 ? answers.removeAt(0) : answers.first;
    return a is int ? http.Response('', a) : http.Response(jsonEncode({'id': id, ...a as Map<String, Object?>}), 200);
  }
}

void main() {
  setUp(() => ScanViewer.standIn = (v) => Text('viewer ${v.url} ${v.paintHex} rims ${v.rimHex}'));
  tearDown(() => ScanViewer.standIn = null);

  Map<String, Object?> done(String id) =>
      {'status': 'done', 'progress': 1.0, 'model_url': _url(id), 'paint': '#C81E1E', 'warnings': ['Roughly matches.'], 'corrected': {'car': 'BMW X7'}};

  test('the app and the service use the same headroom for paint', () {
    final python = File('services/reconstruction/recon/glb.py').readAsStringSync();
    expect(RegExp(r'HEADROOM = ([\d.]+)').firstMatch(scanViewerScript)!.group(1),
        RegExp(r'HEADROOM = ([\d.]+)').firstMatch(python)!.group(1));
  });

  test('the app and the service allow the same video size', () {
    final python = File('services/reconstruction/recon/api.py').readAsStringSync();
    expect(RegExp(r'MAX_VIDEO_BYTES = (\d+) \*').firstMatch(python)!.group(1), '${CaptureVideo.maxMegabytes}');
  });

  test('part spots match the service', () {
    final python = File('services/reconstruction/recon/fit.py').readAsStringSync();
    final names = RegExp(r'Spot = Literal\[(.*?)\]').firstMatch(python)!.group(1)!;
    expect(RegExp(r'"(\w+)"').allMatches(names).map((m) => m.group(1)), PartSpot.values.map((s) => s.name));
  });

  test('following a scan survives short network drops, but not a missing scan', () async {
    final ok = _Service(_carId, [503, {'status': 'running', 'stage': 'shape', 'progress': .6}, 502, done(_carId)]);
    expect((await ok.api.follow(_carId).toList()).map((s) => s.status), [ScanStatus.running, ScanStatus.done]);
    expect(_Service(_carId, [404]).api.follow(_carId).toList(), throwsA(isA<ServiceException>()));
  });

  Future<ProviderContainer> show(WidgetTester tester, Widget screen, [List<CarModel> cars = const []]) async {
    tester.view.physicalSize = const Size(1200, 3600);
    tester.view.devicePixelRatio = 1.5;
    addTearDown(tester.view.reset);
    final container = ProviderContainer(overrides: [garageProvider.overrideWith(() => _Garage(cars))]);
    addTearDown(container.dispose);
    final router = GoRouter(initialLocation: '/go', routes: [
      GoRoute(path: '/', builder: (_, _) => const Text('garage'), routes: [GoRoute(path: 'go', builder: (_, _) => screen)]),
    ]);
    await tester.pumpWidget(UncontrolledProviderScope(container: container, child: MaterialApp.router(routerConfig: router)));
    await tester.pumpAndSettle();
    return container;
  }

  Future<void> film(WidgetTester tester) async {
    await tester.tap(find.text('Record'));
    await tester.pumpAndSettle();
  }

  testWidgets('scan a car and add it to the garage', (tester) async {
    final service = _Service(_carId, [done(_carId)]);
    final garage = await show(tester, ScanScreen(api: service.api, photoSource: _Gallery()));
    ElevatedButton build() => tester.widget(find.widgetWithText(ElevatedButton, 'Build 3D model'));
    expect(build().onPressed, isNull, reason: 'a video first');
    await film(tester);
    expect(build().onPressed, isNotNull);

    await tester.enterText(find.widgetWithText(TextFormField, 'Make'), 'BMW');
    await tester.enterText(find.widgetWithText(TextFormField, 'Model'), 'X7');
    await tester.enterText(find.widgetWithText(TextFormField, 'Year'), '2024');
    await tester.tap(find.text('Build 3D model'));
    await tester.pumpAndSettle();
    expect(find.textContaining('viewer http://svc${_url(_carId)}'), findsOneWidget);
    expect(find.text('Roughly matches.'), findsOneWidget);
    expect(find.text('Size and proportions corrected to a real BMW X7.'), findsOneWidget);
    for (final (field, value) in [('make', 'BMW'), ('model', 'X7'), ('year', '2024')]) {
      expect(service.upload, contains('name="$field"\r\n\r\n$value\r\n'), reason: 'they correct the scan');
    }
    expect(service.upload, allOf(contains('name="video"; filename="walk.mp4"'), contains('\x01\x02\x03\x04\x05\x06')));

    await tester.tap(find.text('Add to garage'));
    await tester.pumpAndSettle();
    final car = garage.read(garageProvider).single;
    expect((car.brand, car.name, car.modelUrl, car.colorHex), ('BMW', 'X7', _url(_carId), '#C81E1E'));
  });

  testWidgets('a failed scan keeps the video and says why', (tester) async {
    final service = _Service(_partId, [{'status': 'failed', 'error': 'Stand further back.'}]);
    await show(tester, ScanScreen(api: service.api, photoSource: _Gallery()));
    await film(tester);
    await tester.tap(find.text('One part'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextFormField), '120');
    await tester.tap(find.text('Build 3D model'));
    await tester.pumpAndSettle();
    expect(find.text('Stand further back.'), findsOneWidget);
    expect(find.text('Video ready'), findsOneWidget);
    expect(service.upload, contains('1.2'), reason: 'centimetres become metres');
  });

  testWidgets('a video that is too large is refused before it is sent', (tester) async {
    await show(tester, ScanScreen(api: _Service(_carId, [done(_carId)]).api, photoSource: _Gallery()));
    await tester.tap(find.text('Choose video'));
    await tester.pumpAndSettle();
    expect(find.textContaining('The limit is 400 MB'), findsOneWidget);
    expect(find.text('Video ready'), findsNothing);
  });

  testWidgets('four photos are enough for a rough car', (tester) async {
    final service = _Service(_carId, [done(_carId)]);
    await show(tester, ScanScreen(api: service.api, photoSource: _Gallery()));
    await tester.tap(find.text('4 photos (rough)'));
    await tester.pumpAndSettle();
    ElevatedButton build() => tester.widget(find.widgetWithText(ElevatedButton, 'Build 3D model'));
    for (final side in ['Front', 'Left side', 'Rear', 'Right side']) {
      expect(build().onPressed, isNull);
      await tester.tap(find.text(side));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Take photo'));
      await tester.pumpAndSettle();
    }
    expect(build().onPressed, isNotNull);
  });

  testWidgets('a scanned part goes on a scanned car', (tester) async {
    final car = CarModel.demo.first.copyWith(modelUrl: _url(_carId));
    final service = _Service(_partId, [done(_partId)]);
    final garage = await show(tester, ScanScreen(api: service.api, photoSource: _Gallery()), [car, CarModel.demo[1]]);
    await film(tester);
    await tester.tap(find.text('One part'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextFormField), '120');
    await tester.tap(find.text('Build 3D model'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Put it on'));
    await tester.pumpAndSettle();
    expect(find.text(CarModel.demo[1].fullName), findsNothing, reason: 'only scanned cars can take parts');
    await tester.tap(find.text(car.fullName).last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Roof'));
    await tester.tap(find.text('Try it on'));
    await tester.pumpAndSettle();
    expect((service.fit!['part_id'], service.fit!['spot']), (_partId, 'roof'));
    await tester.tap(find.text('Keep it on this car'));
    await tester.pumpAndSettle();
    expect(garage.read(garageProvider).first.modelUrl, _url(_bothId));
    expect(garage.read(garageProvider), hasLength(2));
  });

  testWidgets('a scanned car can be repainted and saved', (tester) async {
    final car = CarModel.demo.first.copyWith(modelUrl: _url(_carId), colorHex: '#123456');
    final garage = await show(tester, ModBuilderScreen(car: car), [car]);
    expect(find.textContaining('#123456'), findsOneWidget, reason: 'opens in its own colour');
    await tester.tap(find.text('Bayside Racing Blue').last);
    await tester.pumpAndSettle();
    expect(find.textContaining('#1565c0'), findsOneWidget);
    await tester.tap(find.byTooltip('Save Build to Garage'));
    await tester.pumpAndSettle();
    expect(garage.read(garageProvider).single.colorHex, '#1565C0');
  });

  testWidgets('a car from a GLB link changes paint and rims, and keeps both', (tester) async {
    const link = 'https://cars.example/x7.glb';
    final car = CarModel.demo.first.copyWith(modelUrl: link, colorHex: '#123456', isCustomUpload: true);
    final garage = await show(tester, ModBuilderScreen(car: car), [car]);
    expect(find.text('viewer $link #123456 rims null'), findsOneWidget);
    await tester.tap(find.text('Bayside Racing Blue').last);
    await tester.tap(find.text('WHEELS & STANCE'));
    await tester.pumpAndSettle();
    await tester.tap(find.bySemanticsLabel('Rims Gold'));
    await tester.pumpAndSettle();
    expect(find.text('viewer $link #1565c0 rims #CFA94E'), findsOneWidget);
    await tester.tap(find.byTooltip('Save Build to Garage'));
    await tester.pumpAndSettle();
    final saved = garage.read(garageProvider).single;
    expect((saved.colorHex, saved.rimHex, saved.modelFile), ('#1565C0', '#CFA94E', link));
  });

  testWidgets('a scan says that its rims cannot change', (tester) async {
    final car = CarModel.demo.first.copyWith(modelUrl: _url(_carId));
    await show(tester, ModBuilderScreen(car: car), [car]);
    await tester.tap(find.text('WHEELS & STANCE'));
    await tester.pumpAndSettle();
    expect(find.textContaining('one piece with the body'), findsOneWidget);
    expect(find.bySemanticsLabel('Rims Gold'), findsNothing);
  });
}
