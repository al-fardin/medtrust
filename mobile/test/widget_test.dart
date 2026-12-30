import 'package:flutter_test/flutter_test.dart';
import 'package:medtrust_mobile/services/medex_service.dart';

void main() {
  test('NativeMedExService normalizes pharmaceutical salts and blocks FDC modifier drop', () {
    expect(NativeMedExService.normalizeMolecule('Amlodipine Besilate'), 'amlodipine');
    expect(NativeMedExService.normalizeMolecule('Olmesartan Medoxomil'), 'olmesartan');
    expect(NativeMedExService.normalizeMolecule('Acetaminophen'), 'paracetamol');
    expect(NativeMedExService.brandNamesMatch('Olmecar A', 'Olmecar'), isFalse);
    expect(NativeMedExService.brandNamesMatch('Napa', 'Napa Extra'), isFalse);
    expect(NativeMedExService.brandNamesMatch('Napa Extra', 'Napa Extra'), isTrue);
    expect(NativeMedExService.extractStrengthNumbers('Bizoran 5/20'), [5.0, 20.0]);
  });
}
