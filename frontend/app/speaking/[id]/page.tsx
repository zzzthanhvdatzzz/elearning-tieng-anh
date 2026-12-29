import SpeakingView from "./SpeakingView";

export const instant = false;

export default async function Page({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ assignment_id?: string | string[] }>;
}) {
  const { id } = await params;
  const { assignment_id } = await searchParams;
  const assignmentId = Array.isArray(assignment_id) ? assignment_id[0] : assignment_id;
  return <SpeakingView key={`${id}:${assignmentId ?? ""}`} lessonId={id} assignmentId={assignmentId} />;
}
