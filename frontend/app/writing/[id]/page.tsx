import WritingView from "./WritingView";

export const instant = false;

export default async function Page({ params, searchParams }: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ assignment_id?: string | string[] }>;
}) {
  const [{ id }, { assignment_id }] = await Promise.all([params, searchParams]);
  const assignmentId = Array.isArray(assignment_id) ? assignment_id[0] : assignment_id;
  return <WritingView key={`${id}:${assignmentId}`} lessonId={id} assignmentId={assignmentId} />;
}
