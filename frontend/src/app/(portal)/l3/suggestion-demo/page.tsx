import { notFound } from "next/navigation";
import { CaseAiSuggestion } from "@/components/l2/case/CaseAiSuggestion";
import { WelcomePanel } from "@/components/portal/WelcomePanel";

export default function Page() {
  if (process.env.NODE_ENV !== "development") notFound();
  return (
    <WelcomePanel screen="AI suggestion demo">
      <CaseAiSuggestion role="l3" />
    </WelcomePanel>
  );
}
