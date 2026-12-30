import PracticeView from "@/app/practice/[id]/PracticeView";

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <PracticeView key={id} assignmentId={id} />;
}
