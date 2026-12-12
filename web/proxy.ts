import { auth } from "@/lib/auth/server";

// Signed-out users can reach "/", the auth API and the sign-in/sign-up views.
// Everything else (e.g. /workspace) requires a session.
export default auth.middleware({
  loginUrl: "/auth/sign-in",
  publicRoutes: ["/"],
});

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
