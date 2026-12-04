/** Convert a datetime-local wall-clock value to an ISO instant.
 *
 * This must run in the browser: the BFF container uses TZ=UTC, so forwarding
 * the bare string would reparse it in the wrong zone and shift the requested
 * range (the default dataset end was rejected as 8h past the dataset). */
export function wallClockToUtcIso(value: string): string {
  return new Date(value).toISOString();
}
