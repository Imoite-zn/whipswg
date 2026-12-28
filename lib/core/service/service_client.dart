import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;

/// A failure with a message that can be shown to the person as is.
class ServiceException implements Exception {
  const ServiceException(this.message, {this.statusCode});
  final String message;
  final int? statusCode;

  @override
  String toString() => message;
}

class UploadFile {
  const UploadFile(this.name, this.bytes);
  final String name;
  final Uint8List bytes;
}

/// Talks to the 3D service in `services/reconstruction`.
///
/// Set the address when you run or build the app:
/// `flutter run --dart-define=RECON_API_URL=http://10.0.2.2:8000`
class ServiceClient {
  ServiceClient({String? baseUrl, String? token, http.Client? client})
      : baseUrl = (baseUrl ?? _envUrl).replaceAll(RegExp(r'/+$'), ''),
        _token = token ?? _envToken,
        _http = client ?? http.Client();

  static const _envUrl = String.fromEnvironment(
    'RECON_API_URL',
    defaultValue: 'http://localhost:8000',
  );
  static const _envToken = String.fromEnvironment('RECON_API_TOKEN');

  final String baseUrl;
  final String _token;
  final http.Client _http;

  /// Cars store service links without the address ("/v1/..."), so they still
  /// work after the service moves. Full links are returned unchanged.
  String resolve(String url) => url.startsWith('/') ? '$baseUrl$url' : url;

  Future<dynamic> getJson(String path) =>
      _send(http.Request('GET', Uri.parse('$baseUrl$path')));

  Future<dynamic> postJson(String path, Object body) => _send(
        http.Request('POST', Uri.parse('$baseUrl$path'))
          ..headers['Content-Type'] = 'application/json'
          ..body = jsonEncode(body),
      );

  Future<dynamic> delete(String path) =>
      _send(http.Request('DELETE', Uri.parse('$baseUrl$path')));

  Future<dynamic> upload(
    String path, {
    required List<UploadFile> photos,
    Map<String, String> fields = const {},
  }) {
    final request = http.MultipartRequest('POST', Uri.parse('$baseUrl$path'))
      ..fields.addAll(fields)
      ..files.addAll(photos.map(
        (p) => http.MultipartFile.fromBytes('photos', p.bytes, filename: p.name),
      ));
    return _send(request, timeout: const Duration(minutes: 5));
  }

  /// Sends one large file from storage. [onProgress] goes from 0 to 1.
  Future<dynamic> uploadVideo(
    String path, {
    required Stream<List<int>> stream,
    required int length,
    required String name,
    Map<String, String> fields = const {},
    void Function(double done)? onProgress,
  }) {
    var sent = 0;
    final counted = stream.map((chunk) {
      sent += chunk.length;
      onProgress?.call(length == 0 ? 1 : (sent / length).clamp(0, 1));
      return chunk;
    });
    final request = http.MultipartRequest('POST', Uri.parse('$baseUrl$path'))
      ..fields.addAll(fields)
      ..files.add(http.MultipartFile('video', counted, length, filename: name));
    return _send(request, timeout: const Duration(minutes: 15));
  }

  Future<dynamic> _send(
    http.BaseRequest request, {
    Duration timeout = const Duration(seconds: 60),
  }) async {
    if (_token.isNotEmpty) request.headers['Authorization'] = 'Bearer $_token';
    final http.Response response;
    try {
      response = await http.Response.fromStream(
        await _http.send(request).timeout(timeout),
      ).timeout(timeout);
    } on TimeoutException {
      throw const ServiceException(
        'The 3D service took too long to answer. Check your connection and try again.',
      );
    } catch (_) {
      throw const ServiceException(
        'Could not reach the 3D service. Check your connection and try again.',
      );
    }
    dynamic body;
    try {
      body = response.body.isEmpty ? null : jsonDecode(utf8.decode(response.bodyBytes));
    } catch (_) {
      body = null;
    }
    if (response.statusCode >= 400) {
      final detail = body is Map ? body['detail'] : null;
      throw ServiceException(
        detail is String ? detail : 'The 3D service had a problem (${response.statusCode}). Try again.',
        statusCode: response.statusCode,
      );
    }
    return body;
  }
}
