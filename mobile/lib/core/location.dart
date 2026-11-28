import 'package:flutter/material.dart';
import 'package:geolocator/geolocator.dart';

import '../widgets/common.dart';

/// Ask for permission if needed and read the phone's position once. Returns null (with a message) on failure.
Future<Position?> currentPosition(BuildContext context) async {
  try {
    if (!await Geolocator.isLocationServiceEnabled()) {
      if (context.mounted) toast(context, 'Turn on location (GPS) and try again.', error: true);
      return null;
    }
    var p = await Geolocator.checkPermission();
    if (p == LocationPermission.denied) p = await Geolocator.requestPermission();
    if (p == LocationPermission.denied || p == LocationPermission.deniedForever) {
      if (context.mounted) {
        toast(context, 'Location permission is off. Allow it in the phone settings.', error: true);
      }
      return null;
    }
    return await Geolocator.getCurrentPosition(
      desiredAccuracy: LocationAccuracy.high,
      timeLimit: const Duration(seconds: 20),
    );
  } catch (_) {
    if (context.mounted) toast(context, 'Could not get your location.', error: true);
    return null;
  }
}
