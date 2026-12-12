import { createNeonAuth } from "@neon/auth/next/server";

// Server-side Neon Auth: route handler, proxy (route protection) and session APIs.
export const auth = createNeonAuth({
  baseUrl: process.env.NEON_AUTH_BASE_URL!,
  cookies: { secret: process.env.NEON_AUTH_COOKIE_SECRET! },
});
