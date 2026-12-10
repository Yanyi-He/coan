/**
 * One practice round with the speaking coach, step by step. The sentences are English learning
 * material and stay English in both interfaces (marked lang="en"); the step names are translated.
 */
export function CoachExample({ steps, title }: { steps: string[]; title: string }) {
  const [said, transcript, corrections, natural] = steps;
  return (
    <figure className="coach-example">
      <figcaption className="coach-example__title">{title}</figcaption>
      <dl className="coach-example__rows">
        <div>
          <dt>{said}</dt>
          <dd><span className="coach-example__wave" aria-hidden="true" /></dd>
        </div>
        <div>
          <dt>{transcript}</dt>
          <dd lang="en">I am work in Toronto since two years.</dd>
        </div>
        <div>
          <dt>{corrections}</dt>
          <dd lang="en">
            I <del>am work</del> <ins>have been working</ins> in Toronto <del>since</del> <ins>for</ins> two years.
          </dd>
        </div>
        <div>
          <dt>{natural}</dt>
          <dd lang="en">I&apos;ve been working in Toronto for the past two years.</dd>
        </div>
      </dl>
    </figure>
  );
}
