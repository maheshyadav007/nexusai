/** A count that means someone has to act, as opposed to a quiet tally like unread mail. */
export function AttentionCount({ value }: { value: number }) {
  return <span className="text-sm font-medium tabular-nums text-status-danger">{value}</span>;
}
