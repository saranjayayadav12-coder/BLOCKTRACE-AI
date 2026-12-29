/** Minimal zero-dependency className joiner for @blocktrace/ui components. */
export function cn(...values: Array<string | false | null | undefined>): string {
  return values.filter(Boolean).join(" ");
}
