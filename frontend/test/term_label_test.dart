// test/term_label_test.dart
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:dh_schedule_generatorutb/utils/term_utils.dart';
import 'package:dh_schedule_generatorutb/widgets/subjects_panel.dart';

/// La etiqueta del período sobre la lista de materias sale del `CURRENT_TERM`
/// del servidor (GET /api/term), no de un texto fijo en el código.

Widget _panel({required String currentTerm, required bool mobile}) {
  final panel = SubjectsPanel(
    isFullExpandedView: false,
    addedSubjects: const [],
    usedCredits: 0,
    creditLimit: 20,
    subjectColors: const {},
    onShowPanel: () {},
    onHidePanel: () {},
    onAddSubject: () {},
    onOpenCustomCourses: () {},
    onToggleCustomCourse: (_, __) {},
    onToggleExpandView: () {},
    onRemoveSubject: (_) {},
    isExpandedView: false,
    isMobileLayout: mobile,
    currentTerm: currentTerm,
  );
  // Como en HomeScreen: en móvil el panel va dentro de un scroll; en
  // escritorio es una columna lateral de altura acotada (usa Expanded).
  // La fuente de los tests dibuja cada letra como un cuadrado, así que los
  // textos fijos del panel de escritorio ("Materias Seleccionadas") desbordan
  // sus 340 px; a media escala caben. No afecta a lo que se comprueba.
  return MaterialApp(
    home: Scaffold(
      body: mobile
          ? SingleChildScrollView(child: panel)
          : Builder(
              builder: (context) => MediaQuery(
                data: MediaQuery.of(context)
                    .copyWith(textScaler: const TextScaler.linear(0.5)),
                child: panel,
              ),
            ),
    ),
  );
}

void main() {
  group('formatTermLabel', () {
    test('segundo semestre: 202620 → 2026-2P', () {
      expect(formatTermLabel('202620'), '2026-2P');
    });

    test('primer semestre: 202710 → 2027-1P', () {
      expect(formatTermLabel('202710'), '2027-1P');
    });

    test('un período desconocido se muestra con el código tal cual', () {
      expect(formatTermLabel('202601'), '202601');
    });

    test('un código vacío o mal formado da etiqueta vacía', () {
      expect(formatTermLabel(''), '');
      expect(formatTermLabel('2026'), '');
    });
  });

  group('SubjectsPanel: etiqueta del período', () {
    for (final mobile in [false, true]) {
      final layout = mobile ? 'móvil' : 'escritorio';

      testWidgets('$layout: muestra la etiqueta del período actual',
          (tester) async {
        await tester.pumpWidget(_panel(currentTerm: '202710', mobile: mobile));

        expect(find.text('2027-1P'), findsOneWidget);
        expect(find.text('2026-2P'), findsNothing);
      });

      testWidgets('$layout: sin etiqueta antes de cargar el período',
          (tester) async {
        await tester.pumpWidget(_panel(currentTerm: '', mobile: mobile));

        expect(find.text('2026-2P'), findsNothing);
      });
    }
  });
}
