import LessonView from "./LessonView";
import VideoBlock from "@/components/VideoBlock";

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <>
      <VideoBlock lessonId={id} />
      <LessonView key={id} lessonId={id} />
    </>
  );
}
