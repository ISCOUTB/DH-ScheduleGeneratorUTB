/// Convierte un código de período de Banner en la etiqueta que se muestra
/// sobre la lista de materias.
///
/// El código es `AAAA` + período: `10` es el primer semestre y `20` el
/// segundo, así que `202620` → `2026-2P` y `202710` → `2027-1P`. Cualquier
/// otro período se muestra con el código tal cual (no se inventa etiqueta).
/// Un código vacío o mal formado da etiqueta vacía: no se muestra nada hasta
/// que el período se haya cargado.
String formatTermLabel(String term) {
  if (term.length != 6) return '';
  const semesters = {'10': '1', '20': '2'};
  final semester = semesters[term.substring(4)];
  if (semester == null) return term;
  return '${term.substring(0, 4)}-${semester}P';
}
