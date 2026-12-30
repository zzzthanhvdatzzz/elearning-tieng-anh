export const ASSIGNMENT_KIND_LABELS = {
  practice: "Trắc nghiệm",
  listening: "Nghe",
  speaking: "Nói",
  reading: "Đọc",
  writing: "Viết",
} as const;

export type AssignmentKind = keyof typeof ASSIGNMENT_KIND_LABELS;

export function isAssignmentKind(kind: string): kind is AssignmentKind {
  return Object.prototype.hasOwnProperty.call(ASSIGNMENT_KIND_LABELS, kind);
}

export type AssignmentLink = {
  id: number;
  kind: string;
  lesson_id: number | null;
  standalone_practice?: boolean;
};

export function assignmentHref(assignment: AssignmentLink): string | null {
  if (assignment.standalone_practice) return `/assignments/${assignment.id}/practice`;
  if (!assignment.lesson_id) return null;
  const route = assignment.kind === "writing"
    ? "writing"
    : assignment.kind === "speaking"
      ? "speaking"
      : "practice";
  return `/${route}/${assignment.lesson_id}?assignment_id=${assignment.id}`;
}

export function assignmentDeadline(value: string, locale: string): string {
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString(locale, {
    timeZone: "Asia/Ho_Chi_Minh",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}
