import AssignmentResultView from "./AssignmentResultView";

export const instant = false;

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <AssignmentResultView key={id} assignmentId={id} />;
}
