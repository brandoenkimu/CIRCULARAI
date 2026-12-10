import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

import 'session.dart';

/// An error the user can read. [fields] holds per-field form errors when the server sent them.
class ApiException implements Exception {
  final String message;
  final int status;
  final String? code;
  final Map<String, dynamic>? fields;

  ApiException(this.message, {this.status = 0, this.code, this.fields});

  @override
  String toString() => message;
}

/// Thin client for the CircularAI JSON API (/api/v1/...). Adds the bearer token,
/// turns errors into [ApiException]s and signs the user out when the token expires.
class Api {
  final Session session;
  Api(this.session);

  static const Duration _timeout = Duration(seconds: 60); // allows for a slow first request on a sleeping server

  Uri _uri(String path, [Map<String, String>? query]) {
    final base = session.baseUrl.replaceAll(RegExp(r'/+$'), '');
    return Uri.parse('$base/api/v1/$path').replace(queryParameters: query);
  }

  Map<String, String> _headers({bool json = true}) {
    final h = <String, String>{'Accept': 'application/json'};
    if (json) h['Content-Type'] = 'application/json';
    final t = session.token;
    if (t != null) h['Authorization'] = 'Bearer $t';
    return h;
  }

  Future<Map<String, dynamic>> get(String path, {Map<String, String>? query}) =>
      _send(() => http.get(_uri(path, query), headers: _headers(json: false)));

  Future<Map<String, dynamic>> post(String path, {Map<String, dynamic>? body}) => _send(
      () => http.post(_uri(path), headers: _headers(), body: jsonEncode(body ?? <String, dynamic>{})));

  Future<Map<String, dynamic>> patch(String path, {Map<String, dynamic>? body}) => _send(
      () => http.patch(_uri(path), headers: _headers(), body: jsonEncode(body ?? <String, dynamic>{})));

  /// Upload a form with an optional photo (listing photo, scan).
  Future<Map<String, dynamic>> upload(
    String path, {
    required Map<String, String> fields,
    String? fileField,
    String? filePath,
    List<String> filePaths = const [], // several files under the same field name (social posts)
  }) {
    return _send(() async {
      final req = http.MultipartRequest('POST', _uri(path));
      req.headers.addAll(_headers(json: false));
      req.fields.addAll(fields);
      if (fileField != null && filePath != null) {
        req.files.add(await http.MultipartFile.fromPath(fileField, filePath));
      }
      if (fileField != null) {
        for (final f in filePaths) {
          req.files.add(await http.MultipartFile.fromPath(fileField, f));
        }
      }
      final streamed = await req.send();
      return http.Response.fromStream(streamed);
    });
  }

  Future<Map<String, dynamic>> _send(Future<http.Response> Function() run) async {
    http.Response r;
    try {
      r = await run().timeout(_timeout);
    } on SocketException {
      throw ApiException(
          'Cannot reach the server. Check your internet connection or the server address in Settings.');
    } on TimeoutException {
      throw ApiException('The server took too long to answer. Please try again.');
    } on HandshakeException {
      throw ApiException('Secure connection failed. Check the server address (https).');
    } on http.ClientException {
      throw ApiException('Cannot reach the server. Check your connection and try again.');
    }
    Map<String, dynamic> body = <String, dynamic>{};
    try {
      final decoded = jsonDecode(utf8.decode(r.bodyBytes));
      if (decoded is Map<String, dynamic>) body = decoded;
    } catch (_) {
      // not JSON (for example an HTML error page from a proxy)
    }
    if (r.statusCode >= 200 && r.statusCode < 300) return body;
    if (r.statusCode == 401 && body['code'] == 'auth') {
      await session.expire();
    }
    final msg = body['error'] is String
        ? body['error'] as String
        : (r.statusCode >= 500
            ? 'The server had a problem. Please try again shortly.'
            : 'Something went wrong (${r.statusCode}).');
    throw ApiException(
      msg,
      status: r.statusCode,
      code: body['code'] as String?,
      fields: body['fields'] is Map<String, dynamic> ? body['fields'] as Map<String, dynamic> : null,
    );
  }
}
