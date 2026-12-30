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
  return new Date(value).toLocaleString(locale, { timeZone: "Asia/Ho_Chi_Minh" });
}
