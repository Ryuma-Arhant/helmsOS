/** Runway from the backend: `null` means zero burn. */
export function formatRunway(months: number | null): string {
  return months === null ? '∞' : `${months} mo`;
}
