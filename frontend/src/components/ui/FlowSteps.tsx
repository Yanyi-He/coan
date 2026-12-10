/**
 * A short process drawn as numbered chips joined by lines. The lines sit in real gaps between the
 * chips, never over their text. When the row would not fit its container, the chips stack and the
 * lines turn vertical (a container query, so the same component works in wide and narrow columns).
 */
export function FlowSteps({ steps, label }: { steps: string[]; label?: string }) {
  return (
    <div className="flow-steps">
      <ol className="flow-steps__list" aria-label={label}>
        {steps.map((step, i) => (
          <li key={step} className="flow-steps__step">
            <span className="flow-steps__n" aria-hidden="true">{i + 1}</span>
            <span>{step}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}
