/**
 * Proxy (ex middleware) de Supabase para refrescar sesiones y proteger rutas.
 * Reemplaza el anterior middleware de Clerk.
 */
import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";

// Rutas públicas que no requieren autenticación
const publicRoutes = ["/", "/sign-in", "/sign-up", "/auth/callback"];

function isPublicRoute(pathname: string): boolean {
  return publicRoutes.some(
    (route) => pathname === route || pathname.startsWith(`${route}/`)
  );
}

/**
 * Acceso restringido (ej. durante una demo con tokens limitados).
 * USUARIOS_PERMITIDOS: emails separados por coma, variable solo de servidor
 * (no lleva NEXT_PUBLIC_, así la lista no llega al navegador). Vacía = sin restricción.
 * El backend aplica la misma lista: este bloqueo es la parte visible, el del backend
 * es el que protege los tokens.
 */
function usuariosPermitidos(): Set<string> {
  return new Set(
    (process.env.USUARIOS_PERMITIDOS ?? "")
      .split(",")
      .map((email) => email.trim().toLowerCase())
      .filter(Boolean)
  );
}

function redirigirASignIn(request: NextRequest, aviso: string): NextResponse {
  const url = request.nextUrl.clone();
  url.pathname = "/sign-in";
  url.search = `?aviso=${aviso}`;
  return NextResponse.redirect(url);
}

export async function proxy(request: NextRequest) {
  let supabaseResponse = NextResponse.next({ request });

  const supabase = createServerClient(
    process.env.NEXT_PUBLIC_SUPABASE_URL!,
    process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY!,
    {
      cookies: {
        getAll() {
          return request.cookies.getAll();
        },
        setAll(cookiesToSet) {
          cookiesToSet.forEach(({ name, value }) =>
            request.cookies.set(name, value)
          );
          supabaseResponse = NextResponse.next({ request });
          cookiesToSet.forEach(({ name, value, options }) =>
            supabaseResponse.cookies.set(name, value, options)
          );
        },
      },
    }
  );

  // Refrescar la sesión si es necesario (mantiene la sesión activa)
  const {
    data: { user },
  } = await supabase.auth.getUser();

  const permitidos = usuariosPermitidos();
  const pathname = request.nextUrl.pathname;

  if (permitidos.size > 0) {
    // Registro cerrado mientras haya restricción
    if (pathname === "/sign-up") {
      return redirigirASignIn(request, "registro-cerrado");
    }
    // Usuario logueado que no está en la lista: se cierra su sesión
    if (user && !isPublicRoute(pathname) && !permitidos.has((user.email ?? "").toLowerCase())) {
      await supabase.auth.signOut();
      const respuesta = redirigirASignIn(request, "restringido");
      // signOut() dejó las cookies de sesión vacías en supabaseResponse: hay que pasarlas a la redirección
      supabaseResponse.cookies.getAll().forEach((cookie) => respuesta.cookies.set(cookie));
      return respuesta;
    }
  }

  // Si la ruta es protegida y el usuario no está autenticado, redirigir a sign-in
  if (!user && !isPublicRoute(request.nextUrl.pathname)) {
    const url = request.nextUrl.clone();
    url.pathname = "/sign-in";
    return NextResponse.redirect(url);
  }

  // Si el usuario está autenticado y está en sign-in o sign-up, redirigir al dashboard
  if (user && (request.nextUrl.pathname === "/sign-in" || request.nextUrl.pathname === "/sign-up")) {
    const url = request.nextUrl.clone();
    url.pathname = "/dashboard";
    return NextResponse.redirect(url);
  }

  return supabaseResponse;
}

export const config = {
  matcher: [
    "/((?!_next|[^?]*\\.(?:html?|css|js(?!on)|jpe?g|webp|png|gif|svg|ttf|woff2?|ico|csv|docx?|xlsx?|zip|webmanifest)).*)",
    "/(api|trpc)(.*)",
  ],
};
