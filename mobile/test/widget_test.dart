import 'package:flutter_test/flutter_test.dart';
import 'package:circularai_app/core/format.dart';

void main() {
  test('money is formatted with thousands separators', () {
    expect(kes(0), 'KES 0');
    expect(kes(1234), 'KES 1,234');
    expect(kes(1234567), 'KES 1,234,567');
  });

  test('weights drop a pointless .0', () {
    expect(kg(5), '5 kg');
    expect(kg(2.5), '2.5 kg');
  });

  test('percent rounds', () {
    expect(percent(0.926), '93%');
  });

  test('status labels are readable', () {
    expect(statusLabel('pending'), 'Awaiting payment');
    expect(statusLabel('whatever'), 'Whatever');
  });
}
