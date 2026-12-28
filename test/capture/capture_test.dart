import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:ride_swg/core/service/service_client.dart';
import 'package:ride_swg/features/capture/data/capture_photo.dart';
import 'package:ride_swg/features/capture/data/photo_source.dart';
import 'package:ride_swg/features/capture/presentation/photo_capture_panel.dart';

// A 1x1 PNG.
final pixel = base64Decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==');

class FakeSource implements PhotoSource {
  @override
  Future<Uint8List?> camera() async => pixel;
  @override
  Future<Uint8List?> gallery() async => null; // the person backed out
  @override
  Future<List<Uint8List>> galleryMany() async => [pixel, pixel, pixel];
  @override
  Future<List<Uint8List>> recoverLost() async => const [];
  @override
  Future<CaptureVideo?> recordVideo() async => null;
  @override
  Future<CaptureVideo?> galleryVideo() async => null;
  @override
  Future<CaptureVideo?> recoverLostVideo() async => null;
}

void main() {
  test('positions match the ones the service knows', () {
    final python = File('services/reconstruction/recon/slots.py').readAsStringSync();
    final known = RegExp(r'"(\w+)": \((\d+),').allMatches(python).map((m) => '${m[1]}:${m[2]}').toSet();
    expect(CaptureSlot.values.map((s) => '${s.id}:${s.angle}').toSet(), known);
  });

  group('ServiceClient', () {
    test('keeps full links and completes service links', () {
      final c = ServiceClient(baseUrl: 'http://host:1/');
      expect(c.resolve('/v1/a.glb'), 'http://host:1/v1/a.glb');
      expect(c.resolve('https://x.y/a.glb'), 'https://x.y/a.glb');
    });

    test('sends photos in order with their positions and the token', () async {
      late http.BaseRequest seen;
      late String body;
      final c = ServiceClient(
        baseUrl: 'http://h',
        token: 't',
        client: MockClient((r) async {
          seen = r;
          body = latin1.decode(r.bodyBytes);
          return http.Response('{"id":"1"}', 200);
        }),
      );
      final photos = [CapturePhoto(bytes: pixel, slot: CaptureSlot.rearLeft), CapturePhoto(bytes: pixel)];
      expect(await c.upload('/x', photos: photos.files, fields: {'slots': photos.slotsJson}), {'id': '1'});
      expect(seen.headers['Authorization'], 'Bearer t');
      expect(body, contains('["rear_left",null]'));
      expect('name="photos"'.allMatches(body).length, 2);
    });

    test('shows the reason the service gives, and a plain one when offline', () async {
      ServiceClient answering(Future<http.Response> Function() f) =>
          ServiceClient(baseUrl: 'http://h', client: MockClient((_) => f()));
      await expectLater(
        answering(() async => http.Response('{"detail":"Step back."}', 422)).getJson('/x'),
        throwsA(isA<ServiceException>().having((e) => e.message, 'message', 'Step back.')),
      );
      await expectLater(
        answering(() async => http.Response('<html>', 502)).getJson('/x'),
        throwsA(isA<ServiceException>().having((e) => e.statusCode, 'status', 502)),
      );
      await expectLater(
        answering(() async => throw const SocketException('no')).getJson('/x'),
        throwsA(isA<ServiceException>().having((e) => e.message, 'message', contains('Could not reach'))),
      );
    });
  });

  testWidgets('fills a position from the camera, adds extras and removes them', (tester) async {
    var photos = <CapturePhoto>[];
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: StatefulBuilder(
          builder: (_, set) => SingleChildScrollView(
            child: PhotoCapturePanel(photos: photos, source: FakeSource(), onChanged: (p) => set(() => photos = p)),
          ),
        ),
      ),
    ));
    await tester.tap(find.text('Rear'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Take photo'));
    await tester.pumpAndSettle();
    expect(photos.single.slot, CaptureSlot.rear);

    await tester.ensureVisible(find.byTooltip('Choose from gallery'));
    await tester.tap(find.byTooltip('Choose from gallery'));
    await tester.pumpAndSettle();
    expect(photos.length, 4);
    expect(find.text('Walk-around photos (3)'), findsOneWidget);
    await tester.ensureVisible(find.bySemanticsLabel('Remove photo 1'));
    await tester.tap(find.bySemanticsLabel('Remove photo 1'));
    await tester.pumpAndSettle();
    expect(photos.length, 3);

    await tester.ensureVisible(find.text('Rear'));
    await tester.tap(find.text('Rear'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Choose from gallery'));
    await tester.pumpAndSettle();
    expect(photos.where((p) => p.slot == CaptureSlot.rear).length, 1, reason: 'backing out keeps the photo');

    await tester.ensureVisible(find.byTooltip('Choose from gallery'));
    await tester.tap(find.byTooltip('Choose from gallery'));
    await tester.pumpAndSettle();
    expect(photos.length, 5, reason: 'nobody is asked for more than five');
  });
}
