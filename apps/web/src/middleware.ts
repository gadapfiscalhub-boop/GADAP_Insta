import { createServerClient, type CookieOptions } from "@supabase/ssr";
import { hasVerifiedTwoFactor, MFA_ONBOARDING_PATH } from "@gadap/shared";
import { NextResponse, type NextRequest } from "next/server";

const PROTECTED_PREFIXES = [
  "/selecionar-marca",
  "/estudio",
  "/series",
  "/calendario",
  "/faturamento",
  "/portal",
  "/clientes-marcas",
  "/administracao",
];

export async function middleware(request: NextRequest) {
  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const publicKey =
    process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ||
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;

  if (!url || !publicKey) {
    return NextResponse.next({ request });
  }

  let response = NextResponse.next({ request });
  const supabase = createServerClient(url, publicKey, {
    global: {
      fetch: (input: RequestInfo | URL, init?: RequestInit) =>
        fetch(input, { ...init, cache: "no-store" }),
    },
    cookies: {
      getAll() {
        return request.cookies.getAll();
      },
      setAll(cookiesToSet: Array<{ name: string; value: string; options: CookieOptions }>) {
        for (const { name, value } of cookiesToSet) {
          request.cookies.set(name, value);
        }
        response = NextResponse.next({ request });
        for (const { name, value, options } of cookiesToSet) {
          response.cookies.set(name, value, options);
        }
      },
    },
  });

  const {
    data: { user },
  } = await supabase.auth.getUser();

  const pathname = request.nextUrl.pathname;
  const isProtected = PROTECTED_PREFIXES.some((prefix) => pathname.startsWith(prefix));

  if (isProtected && !user) {
    const loginUrl = request.nextUrl.clone();
    loginUrl.pathname = "/acesso";
    return NextResponse.redirect(loginUrl);
  }

  if (user && isProtected) {
    const { data: assurance } = await supabase.auth.mfa.getAuthenticatorAssuranceLevel();
    const isAdminArea =
      pathname.startsWith("/administracao") || pathname.startsWith("/faturamento");
    const needsTwoFactor =
      assurance?.nextLevel && hasVerifiedTwoFactor(assurance.nextLevel) &&
      !hasVerifiedTwoFactor(assurance.currentLevel);

    if (
      (isAdminArea && !hasVerifiedTwoFactor(assurance?.currentLevel)) ||
      needsTwoFactor
    ) {
      const mfaUrl = request.nextUrl.clone();
      mfaUrl.pathname = MFA_ONBOARDING_PATH;
      return NextResponse.redirect(mfaUrl);
    }
  }

  return response;
}

export const config = {
  matcher: [
    "/selecionar-marca/:path*",
    "/estudio/:path*",
    "/series/:path*",
    "/calendario/:path*",
    "/faturamento/:path*",
    "/portal/:path*",
    "/clientes-marcas/:path*",
    "/administracao/:path*",
    "/acesso/:path*",
  ],
};
