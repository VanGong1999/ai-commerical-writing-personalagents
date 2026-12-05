/** list-edit: canonical Studio implementation, public exports in ../NinesLesson2Panels.tsx. */

export function listEdit(value: string, sep = /[、,，\n]/): string[] {
  return value
    .split(sep)
    .map((s) => s.trim())
    .filter(Boolean);
}
