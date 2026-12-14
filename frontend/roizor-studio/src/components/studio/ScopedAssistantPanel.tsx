import { useId, useState } from "react";
import { AssistantHistory } from "./AssistantHistory";
import { AssistantPanel, type AssistantEngine, type Message } from "./AssistantPanel";
import { Button } from "@/components/ui/button";
import { IconButton } from "@/components/ui/icon-button";
import type { AssistantSelection, DraftPreview } from "@/lib/assistantApi";
import { PlusIcon } from "@/lib/icons";
import { useSession } from "@/lib/session";
import { useRagAssistant } from "@/lib/useRagAssistant";

type Props<A extends { label: string }> = {
  base: AssistantEngine<A>;
  selection: AssistantSelection;
  preview?: DraftPreview;
  revision?: string;
  onClose: () => void;
  onShowStep?: (id: string) => void;
};

export function ScopedAssistantPanel<A extends { label: string }>(props: Props<A>) {
  const email = useSession()?.email;
  const contextKey = JSON.stringify([email, props.selection.business_area_id, props.selection.spec_id]);
  return <AssistantConversation key={contextKey} {...props} email={email} />;
}

function AssistantConversation<A extends { label: string }>({ email, ...props }: Props<A> & { email?: string }) {
  const [generation, setGeneration] = useState(0);
  const [historyOpen, setHistoryOpen] = useState(false);
  const historyId = useId();
  const history = historyOpen && email ? <AssistantHistory
    id={historyId}
    email={email}
    area={props.selection.business_area_id}
    onClose={() => setHistoryOpen(false)}
  /> : undefined;

  return <LiveAssistant key={generation} {...props} history={history} headerActions={<>
    {email && <Button variant="ghost" size="sm" aria-expanded={historyOpen} aria-controls={historyOpen ? historyId : undefined}
      onClick={() => setHistoryOpen((open) => !open)}>{historyOpen ? "Chat" : "History"}</Button>}
    <IconButton variant="ghost" size="sm" icon={PlusIcon} label="New chat"
      onClick={() => { setHistoryOpen(false); setGeneration((value) => value + 1); }} />
  </>} />;
}

function LiveAssistant<A extends { label: string }>({
  base, selection, preview, revision, onClose, onShowStep, history, headerActions,
}: Props<A> & Pick<React.ComponentProps<typeof AssistantPanel<A>>, "history" | "headerActions">) {
  const [messages, setMessages] = useState<Message<A>[]>([]);
  const engine = useRagAssistant(base, selection, preview, !history, revision);
  return <AssistantPanel engine={engine} messages={messages} onMessages={setMessages} onAction={() => false}
    onClose={onClose} onShowStep={onShowStep} history={history} headerActions={headerActions} />;
}
