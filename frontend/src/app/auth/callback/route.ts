/**
 * Route handler para el callback de autenticación OAuth de Supabase.
 * Intercambia el code por una sesión y redirige al dashboard.
 */
import { createClient } from "@/lib/supabase/server";
import { NextResponse } from "next/server";

/**
 * Solo deja volver a rutas de esta app. Sin este control, next=@evil.example
 * armaba http://localhost:3000@evil.example (host evil.example), y next=//evil.example
 * o /\evil.example también salen del dominio. Los caracteres de control se rechazan
 * porque el navegador los borra: /%09/evil.example terminaría siendo //evil.example.
 */
function rutaInterna(next: string | null): string {
  if (
    !next ||
    !next.startsWith("/") ||
    next.startsWith("//") ||
    next.includes("\\") ||
    /[\x00-\x1f\x7f]/.test(next)
  ) {
    return "/dashboard";
  }
  return next;
}

export async function GET(request: Request) {
  const { searchParams, origin } = new URL(request.url);
  const code = searchParams.get("code");
  const next = rutaInterna(searchParams.get("next"));

  if (code) {
    const supabase = await createClient();
    const { error } = await supabase.auth.exchangeCodeForSession(code);
    if (!error) {
      return NextResponse.redirect(`${origin}${next}`);
    }
  }

  // Si hay un error, redirigir al sign-in con mensaje
  return NextResponse.redirect(`${origin}/sign-in`);
}
