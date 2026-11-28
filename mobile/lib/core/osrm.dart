import 'dart:convert';

import 'package:http/http.dart' as http;

/// Road geometry between stops from the public OSRM demo server, like the website does.
/// Returns [[lat, lon], ...]. If the server is slow or unreachable, the stops are joined with straight lines.
Future<List<List<double>>> roadLine(List<List<double>> stops) async {
  if (stops.length < 2) return stops;
  final coords = stops.map((s) => '${s[1]},${s[0]}').join(';');
  try {
    final r = await http
        .get(Uri.parse('https://router.project-osrm.org/route/v1/driving/$coords?overview=full&geometries=geojson'))
        .timeout(const Duration(seconds: 8));
    if (r.statusCode == 200) {
      final j = jsonDecode(r.body) as Map<String, dynamic>;
      final routes = j['routes'] as List<dynamic>?;
      if (routes != null && routes.isNotEmpty) {
        final geo = (routes.first as Map<String, dynamic>)['geometry'] as Map<String, dynamic>;
        return [
          for (final c in geo['coordinates'] as List<dynamic>)
            [((c as List<dynamic>)[1] as num).toDouble(), (c[0] as num).toDouble()],
        ];
      }
    }
  } catch (_) {
    // fall through to straight lines
  }
  return stops;
}
