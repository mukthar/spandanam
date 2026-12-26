import type { RunStatus } from "@spandanam/shared-types/admin";

import { Badge } from "@/components/ui/badge";

const LOOKS = {
  running: ["Running", "outline"],
  succeeded: ["Succeeded", "default"],
  partial: ["Some sources failed", "secondary"],
  failed: ["Failed", "destructive"],
  aborted: ["Stopped early", "secondary"],
} as const;

export function RunBadge({ status }: { status: RunStatus }) {
  const [label, variant] = LOOKS[status];
  return <Badge variant={variant}>{label}</Badge>;
}
