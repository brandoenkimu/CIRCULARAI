import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../core/session.dart';

/// Asks the member to update when the server says a newer version exists.
/// A normal update can be postponed; when the server marks it "required" the dialog cannot be closed.
/// Call once after the first frame of a signed-in screen.
Future<void> offerUpdate(BuildContext context) async {
  final s = Session.read(context);
  if (s.updateAsked || s.appInfo == null) return;
  final info = await s.appInfo;
  if (info == null || info['update'] != true || !context.mounted) return;
  s.updateAsked = true;
  final required = info['required'] == true;
  final url = '${info['url'] ?? ''}';
  final notes = '${info['notes'] ?? ''}';
  await showDialog<void>(
    context: context,
    barrierDismissible: !required,
    builder: (ctx) => PopScope(
      canPop: !required,
      child: AlertDialog(
        title: Text(required ? 'Update required' : 'Update available'),
        content: Text(
          'CircularAI ${info['latest']} is ready.'
          '${notes.isEmpty ? '' : '\n\n$notes'}'
          '${required ? '\n\nThis version is too old to keep working. Please update to continue.' : ''}',
        ),
        actions: [
          if (!required) TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Later')),
          FilledButton(
            onPressed: () async {
              if (url.isNotEmpty) await launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);
              if (!required && ctx.mounted) Navigator.pop(ctx);
            },
            child: const Text('Update'),
          ),
        ],
      ),
    ),
  );
}
