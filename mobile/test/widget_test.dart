import 'package:flutter_test/flutter_test.dart';
import 'package:medtrust_mobile/services/medex_service.dart';
import 'package:medtrust_mobile/services/update_service.dart';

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

  test('AppUpdateService accurately detects newer semantic versions', () {
    expect(AppUpdateService.isNewerVersion('v1.2.0', '1.1.0'), isTrue);
    expect(AppUpdateService.isNewerVersion('1.1.1', '1.1.0'), isTrue);
    expect(AppUpdateService.isNewerVersion('v1.1.0', '1.1.0'), isFalse);
    expect(AppUpdateService.isNewerVersion('1.0.2', '1.1.0'), isFalse);
  });
}
