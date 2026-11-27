/** A bar for how far along, or how big. Quiet draws it in the muted ink, for what the AI doesn't read.
 * With no value, work is running but how far isn't known yet: the bar moves, and stands still for
 * people who asked for less motion. */
export function Progress({ label, value, max = 100, quiet = false }: { label: string; value?: number; max?: number; quiet?: boolean }) {
  if (value === undefined) {
    return (
      <div role="progressbar" aria-label={label} aria-busy className="nx-progress nx-progress-working">
        <span />
      </div>
    );
  }
  return <progress aria-label={label} value={value} max={max} className={`nx-progress ${quiet ? "nx-progress-quiet" : ""}`} />;
}
