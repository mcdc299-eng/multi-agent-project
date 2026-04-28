interface CopyButtonProps {
  label: string;
  text: string;
  onError: (message: string) => void;
  className?: string;
}

export function CopyButton({ label, text, onError, className }: CopyButtonProps) {
  return (
    <button
      type="button"
      className={className ?? "ec-btn ec-btn-ghost"}
      onClick={() =>
        navigator.clipboard.writeText(text).catch(() => onError(`Could not copy ${label}`))
      }
    >
      Copy {label}
    </button>
  );
}

