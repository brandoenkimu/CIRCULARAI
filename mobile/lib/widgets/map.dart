import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';

import '../core/theme.dart';

/// One marker on the map. Give [label] for a number or short text inside the pin.
class MapPin {
  final double lat;
  final double lon;
  final Color? colorOverride;
  final IconData? icon;
  final String? label;
  final VoidCallback? onTap;
  const MapPin(this.lat, this.lon, {Color? color, this.icon, this.label, this.onTap}) : colorOverride = color;

  Color get color => colorOverride ?? Brand.teal;
}

/// OpenStreetMap map used for listings, firms, routes and live tracking.
class AppMap extends StatelessWidget {
  final double height;
  final double centerLat;
  final double centerLon;
  final double zoom;
  final List<MapPin> pins;
  final List<List<double>> line; // [[lat, lon], ...] drawn as a route
  final double? radiusKm; // service radius circle around the centre
  final bool interactive;
  const AppMap({
    required this.centerLat,
    required this.centerLon,
    this.height = 220,
    this.zoom = 12,
    this.pins = const [],
    this.line = const [],
    this.radiusKm,
    this.interactive = true,
  });

  Widget _marker(MapPin p) {
    final child = Container(
      decoration: BoxDecoration(
        color: p.color,
        shape: BoxShape.circle,
        border: Border.all(color: Colors.white, width: 2),
        boxShadow: const [BoxShadow(color: Colors.black38, blurRadius: 6)],
      ),
      alignment: Alignment.center,
      child: p.label != null
          ? Text(p.label!, style: const TextStyle(color: Color(0xFF03140F), fontWeight: FontWeight.w800, fontSize: 13))
          : Icon(p.icon ?? Icons.place, color: const Color(0xFF03140F), size: 18),
    );
    return p.onTap == null ? child : GestureDetector(onTap: p.onTap, child: child);
  }

  @override
  Widget build(BuildContext context) {
    final center = LatLng(centerLat, centerLon);
    return SizedBox(
      height: height,
      child: ClipRRect(
        borderRadius: BorderRadius.circular(18),
        child: FlutterMap(
          options: MapOptions(
            initialCenter: center,
            initialZoom: zoom,
            interactionOptions: InteractionOptions(
              flags: interactive ? InteractiveFlag.all & ~InteractiveFlag.rotate : InteractiveFlag.none,
            ),
          ),
          children: [
            TileLayer(
              urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
              userAgentPackageName: 'com.circularai.circularai_app',
            ),
            if (radiusKm != null)
              CircleLayer(circles: [
                CircleMarker(
                  point: center,
                  radius: radiusKm! * 1000,
                  useRadiusInMeter: true,
                  color: Brand.teal.withOpacity(0.12),
                  borderColor: Brand.teal,
                  borderStrokeWidth: 2,
                ),
              ]),
            if (line.length > 1)
              PolylineLayer(polylines: [
                Polyline(
                  points: [for (final p in line) LatLng(p[0], p[1])],
                  strokeWidth: 4,
                  color: Brand.blue,
                ),
              ]),
            MarkerLayer(markers: [
              for (final p in pins)
                Marker(point: LatLng(p.lat, p.lon), width: 34, height: 34, child: _marker(p)),
            ]),
            const RichAttributionWidget(
              alignment: AttributionAlignment.bottomLeft,
              attributions: [TextSourceAttribution('OpenStreetMap contributors')],
            ),
          ],
        ),
      ),
    );
  }
}
