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
