import { useEffect, useState } from "react";

import { completeRun, getRunReview } from "../api";
import type { CompressedOutputType, CompleteRunResponse, RunReviewResponse } from "../types";

const OUTPUT_TYPES: CompressedOutputType[] = [
  "decision",
  "implementation_task",
  "experiment",
  "artifact",
  "behavior_change",
  "defer_with_reason",
];

interface RunReviewPanelProps {
  runId: string | null;
  onError: (message: string) => void;
  onAfterComplete: () => Promise<void>;
}

export function RunReviewPanel({ runId, onError, onAfterComplete }: RunReviewPanelProps) {
  const [review, setReview] = useState<RunReviewResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [lastDone, setLastDone] = useState<CompleteRunResponse | null>(null);
  const [compressedType, setCompressedType] = useState<CompressedOutputType>("defer_with_reason");
  const [decision, setDecision] = useState("");
  const [chosenOption, setChosenOption] = useState("");
  const [reason, setReason] = useState("");
  const [alternativesRejected, setAlternativesRejected] = useState("");
  const [risks, setRisks] = useState("");
  const [confidence, setConfidence] = useState("");
  const [nextAction, setNextAction] = useState("");
  const [successSignal, setSuccessSignal] = useState("");
  const [stopCondition, setStopCondition] = useState("");

  useEffect(() => {
    setLastDone(null);
    if (!runId) {
      setReview(null);
      return;
    }
    let cancelled = false;
    void (async () => {
      try {
        const r = await getRunReview(runId);
        if (!cancelled) {
          setReview(r);
          setCompressedType(r.recommended_completion_type);
        }
      } catch (err) {
        if (!cancelled) {
          onError(err instanceof Error ? err.message : "Failed to load run review");
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [runId]);

  const onSubmit = async () => {
    if (!runId) {
      onError("Create a run first.");
      return;
    }
    if (!reason.trim() || !confidence.trim() || !nextAction.trim()) {
      onError("Reason, confidence, and next action are required.");
      return;
    }
    setBusy(true);
    onError("");
    try {
      const res = await completeRun(runId, {
        compressed_output_type: compressedType,
        reason: reason.trim(),
        confidence: confidence.trim(),
        next_action: nextAction.trim(),
        decision: decision.trim() || null,
        chosen_option: chosenOption.trim() || null,
        alternatives_rejected: alternativesRejected.trim() || null,
        risks: risks.trim() || null,
        success_signal: successSignal.trim() || null,
        stop_condition: stopCondition.trim() || null,
      });
      setLastDone(res);
      const r2 = await getRunReview(runId);
      setReview(r2);
      await onAfterComplete();
    } catch (err) {
      onError(err instanceof Error ? err.message : "Complete run failed");
    } finally {
      setBusy(false);
    }
  };

  if (!runId) {
    return (
      <section className="ec-card">
        <h2>Run review / complete</h2>
        <p>Create a run to review and complete it with a decision record.</p>
      </section>
    );
  }

  const status = review?.run.completion_status ?? "open";
  const isDefer = compressedType === "defer_with_reason";

  return (
    <section className="ec-card">
      <h2>Run review / complete</h2>
      {review ? (
        <div style={{ fontSize: 14, marginBottom: 12 }}>
          <p>
            <strong>Completion status:</strong> {status}
            {review.run.completed_at ? (
              <>
                {" "}
                · <span style={{ color: "#64748b" }}>{review.run.completed_at}</span>
              </>
            ) : null}
          </p>
          <p>
            <strong>Recommended type:</strong> <code>{review.recommended_completion_type}</code>
          </p>
          {review.missing_items.length > 0 ? (
            <p>
              <strong>Missing / suggested items:</strong> {review.missing_items.join(", ")}
            </p>
          ) : null}
          {isDefer ? (
            <p style={{ background: "#fff7ed", padding: 8, borderRadius: 6, border: "1px solid #fdba74" }}>
              You selected <strong>defer with reason</strong>; the run will be marked <strong>deferred</strong>{" "}
              after complete.
            </p>
          ) : null}
        </div>
      ) : (
        <p>Loading review…</p>
      )}

      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          <span>Compressed output type</span>
          <select
            className="ec-btn"
            style={{ width: "100%", textAlign: "left" }}
            value={compressedType}
            onChange={(e) => setCompressedType(e.target.value as CompressedOutputType)}
            disabled={busy}
          >
            {OUTPUT_TYPES.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          Decision (optional)
          <textarea className="ec-textarea" style={{ minHeight: 72 }} value={decision} onChange={(e) => setDecision(e.target.value)} disabled={busy} />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          Chosen option (optional)
          <input className="ec-textarea" style={{ minHeight: 44 }} value={chosenOption} onChange={(e) => setChosenOption(e.target.value)} disabled={busy} />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          Reason (required)
          <textarea className="ec-textarea" style={{ minHeight: 88 }} value={reason} onChange={(e) => setReason(e.target.value)} disabled={busy} />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          Alternatives rejected (optional)
          <textarea className="ec-textarea" style={{ minHeight: 64 }} value={alternativesRejected} onChange={(e) => setAlternativesRejected(e.target.value)} disabled={busy} />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          Risks (optional)
          <textarea className="ec-textarea" style={{ minHeight: 64 }} value={risks} onChange={(e) => setRisks(e.target.value)} disabled={busy} />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          Confidence (required)
          <input className="ec-textarea" style={{ minHeight: 44 }} value={confidence} onChange={(e) => setConfidence(e.target.value)} disabled={busy} />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          Next action (required)
          <textarea className="ec-textarea" style={{ minHeight: 72 }} value={nextAction} onChange={(e) => setNextAction(e.target.value)} disabled={busy} />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          Success signal (optional)
          <input className="ec-textarea" style={{ minHeight: 44 }} value={successSignal} onChange={(e) => setSuccessSignal(e.target.value)} disabled={busy} />
        </label>
        <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
          Stop condition (optional)
          <input className="ec-textarea" style={{ minHeight: 44 }} value={stopCondition} onChange={(e) => setStopCondition(e.target.value)} disabled={busy} />
        </label>
      </div>

      <div className="ec-actions" style={{ marginTop: 12 }}>
        <button type="button" className="ec-btn ec-btn-primary" onClick={() => void onSubmit()} disabled={busy}>
          Complete run
        </button>
      </div>

      {lastDone ? (
        <div style={{ marginTop: 14, padding: 10, background: "#f0fdf4", border: "1px solid #86efac", borderRadius: 6 }}>
          <strong>Last decision record</strong>
          <pre className="ec-pre" style={{ marginTop: 8 }}>
            {JSON.stringify(lastDone.decision_record, null, 2)}
          </pre>
          <p style={{ fontSize: 13 }}>
            Artifact id: <code>{lastDone.created_artifact_id}</code> · Run status:{" "}
            <strong>{lastDone.run.completion_status}</strong>
          </p>
        </div>
      ) : null}
    </section>
  );
}
