/** Set at build time. When empty, the "Continue with Google" option is hidden. */
export const GOOGLE_CLIENT_ID = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID ?? '';
export const GOOGLE_ENABLED = GOOGLE_CLIENT_ID !== '';
export const MIN_PASSWORD = 8;
