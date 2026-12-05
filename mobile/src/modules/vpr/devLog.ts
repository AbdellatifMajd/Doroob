/**
 * Dev-only traces, shown in the terminal running `npx expo start`.
 * They make the phone ↔ VPR service link visible during real tests.
 * Never active in a production build.
 */
export function devLog(message: string): void {
  if (__DEV__) console.log(`[VPR] ${message}`);
}
