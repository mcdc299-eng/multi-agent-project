import type { ProviderCapability, ProviderRunRecord } from "./types";

/** Historical failures stay visible, but only successful replies from currently
 * enabled providers can be sent into a new review or synthesis. */
export function eligibleTurnParticipants(
  runs: ProviderRunRecord[],
  providers: ProviderCapability[],
): ProviderRunRecord[] {
  const enabled = new Set(providers.filter(p => p.enabled).map(p => p.provider_id));
  const seen = new Set<string>();
  return runs.filter(run => {
    if (!enabled.has(run.provider_id) || !["success", "ok"].includes(run.status) || !run.output?.trim() || seen.has(run.provider_id)) return false;
    seen.add(run.provider_id);
    return true;
  });
}
