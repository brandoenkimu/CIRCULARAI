/// Small helpers to show money, weights and times the same way as the website.
String kes(num n) {
  final s = n.round().toString();
  final b = StringBuffer();
  for (var i = 0; i < s.length; i++) {
    if (i > 0 && (s.length - i) % 3 == 0) b.write(',');
    b.write(s[i]);
  }
  return 'KES $b';
}

String kg(num n) {
  final v = (n * 10).round() / 10;
  return '${v == v.roundToDouble() ? v.toInt() : v} kg';
}

String percent(num fraction) => '${(fraction * 100).round()}%';

const _months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

String two(int n) => n < 10 ? '0$n' : '$n';

/// "14:05" for today, otherwise "12 Nov".
String shortTime(String? iso) {
  final d = DateTime.tryParse(iso ?? '')?.toLocal();
  if (d == null) return '';
  final now = DateTime.now();
  if (d.year == now.year && d.month == now.month && d.day == now.day) {
    return '${two(d.hour)}:${two(d.minute)}';
  }
  return '${d.day} ${_months[d.month - 1]}';
}

String dateTime(String? iso) {
  final d = DateTime.tryParse(iso ?? '')?.toLocal();
  if (d == null) return '';
  return '${d.day} ${_months[d.month - 1]} ${d.year}, ${two(d.hour)}:${two(d.minute)}';
}

String statusLabel(String s) {
  switch (s) {
    case 'open':
      return 'Open';
    case 'reserved':
      return 'Reserved';
    case 'sold':
      return 'Sold';
    case 'cancelled':
      return 'Cancelled';
    case 'pending':
      return 'Awaiting payment';
    case 'paid':
      return 'Paid';
    case 'collected':
      return 'Collected';
    case 'delivered':
      return 'Delivered';
    case 'requested':
      return 'Requested';
    case 'scheduled':
      return 'Scheduled';
    case 'fulfilled':
      return 'Handed over';
    case 'success':
      return 'Paid';
    case 'failed':
      return 'Failed';
    case 'owed':
      return 'Owed to you';
    case 'received':
      return 'Received';
    case 'retained':
      return 'Platform fee';
    case 'solved':
      return 'Solved';
    default:
      return s.isEmpty ? s : s[0].toUpperCase() + s.substring(1);
  }
}

String roleLabel(String r) {
  switch (r) {
    case 'generator':
      return 'Waste generator';
    case 'collector':
      return 'Collector';
    case 'buyer':
      return 'Recycler / buyer';
    case 'manufacturer':
      return 'Manufacturer / firm';
    case 'support':
      return 'Support agent';
    case 'developer':
      return 'Developer';
    case 'maintenance':
      return 'Maintenance';
    case 'analyst':
      return 'Data analyst';
    case 'hr':
      return 'HR manager';
    case 'admin':
      return 'Administrator';
    default:
      return r;
  }
}
