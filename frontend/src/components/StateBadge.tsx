const LABELS: Record<string, string> = {
  permitted: 'Permitted',
  likely_violation: 'Likely Violation',
  needs_review: 'Needs Review',
  insufficient_evidence: 'Insufficient Evidence',
};

export function StateBadge({ state }: { state: string }) {
  return (
    <span className={`badge badge-${state}`}>
      {LABELS[state] || state}
    </span>
  );
}
