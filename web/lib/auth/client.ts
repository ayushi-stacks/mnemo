"use client";

import { createAuthClient } from "@neon/auth/next";

// Browser-side Neon Auth client. Talks to our own /api/auth/* route, which proxies to Neon.
export const authClient = createAuthClient();
