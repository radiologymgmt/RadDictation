import { DictationWorkspace } from "@/components/DictationWorkspace";

export default async function DictationSessionPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  return <DictationWorkspace sessionId={id} />;
}
