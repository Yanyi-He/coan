/**
 * A question asked before signing in, kept in this tab's sessionStorage until the assistant can
 * answer it. Questions stay out of URLs, where they would end up in server logs and browser history.
 */
const KEY = "coan:pending-question";

export function savePendingQuestion(question: string) {
  try {
    sessionStorage.setItem(KEY, question.slice(0, 2000));
  } catch {
    /* storage disabled: the question is simply not carried over */
  }
}

export function takePendingQuestion(): string | null {
  try {
    const question = sessionStorage.getItem(KEY);
    sessionStorage.removeItem(KEY);
    return question;
  } catch {
    return null;
  }
}
