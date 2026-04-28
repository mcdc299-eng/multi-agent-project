import type { CompressionResponse } from "../types";

interface CompressionPanelProps {
  result: CompressionResponse | null;
}

export function CompressionPanel({ result }: CompressionPanelProps) {
  if (!result) {
    return <p className="ec-muted">Compression result will appear here.</p>;
  }

  return (
    <div className="ec-stack">
      <p>
        <strong>Compressed Output Type:</strong> {result.compressed_output_type}
      </p>
      <p>
        <strong>Summary:</strong> {result.summary}
      </p>
      <p>
        <strong>Best Next Action:</strong> {result.best_next_action}
      </p>
      <p>
        <strong>Success Signal:</strong> {result.success_signal}
      </p>
      <p>
        <strong>Stop Condition:</strong> {result.stop_condition}
      </p>
    </div>
  );
}
