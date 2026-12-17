"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import Script from "next/script";
import { Lock, Mail, MapPin, User as UserIcon } from "lucide-react";
import { apiRequest, setAuthSession } from "@/lib/api";
import { EDITORIAL_IMAGERY } from "@/lib/imagery";
import {
  Button,
  Card,
  CardContent,
  EditorialImage,
  Input,
  SectionLabel,
  StatusNotice,
} from "@/components/ui/primitives";

declare global {
  interface Window {
    google?: {
      accounts?: {
        id?: {
          initialize: (config: {
            client_id: string;
            callback: (resp: { credential?: string }) => void;
          }) => void;
          renderButton: (
            parent: HTMLElement,
            options: Record<string, unknown>
          ) => void;
        };
      };
    };
  }
}

interface GoogleStatusResponse {
  enabled: boolean;
  mode: "oauth_code" | "google_identity_services" | "not_configured";
  client_id: string | null;
  redirect_uris: string[];
}

function GoogleGlyph() {
  return (
    <svg className="h-4 w-4 shrink-0" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
      />
      <path
        fill="#FBBC05"
        d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
      />
    </svg>
  );
}

const ENV_GOOGLE_CLIENT_ID = process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID?.trim() || null;

export default function AuthPage() {
  const router = useRouter();
  const handledCodeRef = useRef<string | null>(null);
  const gsiContainerRef = useRef<HTMLDivElement | null>(null);

  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [homeCity, setHomeCity] = useState("Hyderabad");
  const [loading, setLoading] = useState(false);
  const [googleLoading, setGoogleLoading] = useState(false);
  const [gsiReady, setGsiReady] = useState(false);
  const [googleStatus, setGoogleStatus] = useState<GoogleStatusResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (typeof window !== "undefined" && window.google?.accounts?.id) {
      setGsiReady(true);
    }
    apiRequest<GoogleStatusResponse>("/api/auth/google/status", { auth: false })
      .then(setGoogleStatus)
      .catch(() => {});
  }, []);

  const effectiveClientId = googleStatus?.client_id || ENV_GOOGLE_CLIENT_ID;
  const effectiveGoogleMode: GoogleStatusResponse["mode"] =
    googleStatus?.mode === "oauth_code"
      ? "oauth_code"
      : effectiveClientId
      ? "google_identity_services"
      : "not_configured";

  useEffect(() => {
    if (effectiveGoogleMode !== "google_identity_services" || !effectiveClientId) return;
    if (!gsiReady || !gsiContainerRef.current) return;
    const gsi = window.google?.accounts?.id;
    if (!gsi) return;

    gsi.initialize({
      client_id: effectiveClientId,
      callback: async (response) => {
        if (!response.credential) {
          setError("Google Sign-In did not return a valid credential.");
          return;
        }
        setError(null);
        setNotice(null);
        setGoogleLoading(true);
        try {
          const res = await apiRequest<{
            access_token: string;
            user: Record<string, unknown>;
          }>("/api/auth/google/token", {
            method: "POST",
            auth: false,
            body: JSON.stringify({ credential: response.credential }),
          });
          setAuthSession(res.access_token, res.user);
          router.replace("/dashboard");
        } catch (err) {
          setError(
            err instanceof Error ? err.message : "Google Sign-In failed."
          );
          setGoogleLoading(false);
        }
      },
    });

    gsiContainerRef.current.innerHTML = "";
    const width = Math.max(
      240,
      Math.min(400, gsiContainerRef.current.offsetWidth || 360)
    );
    gsi.renderButton(gsiContainerRef.current, {
      theme: "outline",
      size: "large",
      shape: "pill",
      text: mode === "login" ? "continue_with" : "signup_with",
      width,
    });
  }, [effectiveGoogleMode, effectiveClientId, gsiReady, mode, router]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const oauthError = params.get("error");
    if (oauthError) {
      const desc = params.get("error_description");
      setError(
        oauthError === "access_denied"
          ? "Google sign-in was cancelled."
          : desc || `Google sign-in failed (${oauthError}).`
      );
      window.history.replaceState({}, "", "/auth");
      return;
    }

    const code = params.get("code");
    const state = params.get("state");
    if (!code || !state) return;
    if (handledCodeRef.current === code) return;
    handledCodeRef.current = code;

    window.history.replaceState({}, "", "/auth");

    setError(null);
    setNotice(null);
    setGoogleLoading(true);

    const redirectUri = `${window.location.origin}/auth`;

    apiRequest<{ access_token: string; user: Record<string, unknown> }>(
      "/api/auth/google/callback",
      {
        method: "POST",
        auth: false,
        body: JSON.stringify({
          code,
          state,
          redirect_uri: redirectUri,
        }),
      }
    )
      .then((res) => {
        setAuthSession(res.access_token, res.user);
        router.replace("/dashboard");
      })
      .catch((err) => {
        setError(
          err instanceof Error ? err.message : "Google authentication failed."
        );
        setGoogleLoading(false);
      });
  }, [router]);

  const handleGoogleSignIn = async () => {
    setError(null);
    setNotice(null);

    if (effectiveGoogleMode === "not_configured") {
      const currentOrigin =
        typeof window !== "undefined" ? window.location.origin : "http://localhost:3000";
      setNotice(
        `Google Sign-In is waiting for your Google Client ID to be added to this deployment. Authorized origin: ${currentOrigin}`
      );
      return;
    }

    if (effectiveGoogleMode === "google_identity_services") {
      if (!gsiReady || !window.google?.accounts?.id) {
        setNotice("Loading Google Sign-In button. If blocked, allow accounts.google.com.");
      }
      return;
    }

    setGoogleLoading(true);
    try {
      const redirectUri =
        typeof window !== "undefined" ? `${window.location.origin}/auth` : "";
      const qs = redirectUri
        ? `?redirect_uri=${encodeURIComponent(redirectUri)}`
        : "";
      const res = await apiRequest<{ authorization_url: string }>(
        `/api/auth/google/url${qs}`,
        { auth: false }
      );
      if (typeof window !== "undefined") {
        window.location.assign(res.authorization_url);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not start Google Sign-In."
      );
      setGoogleLoading(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    setLoading(true);
    try {
      const endpoint =
        mode === "login" ? "/api/auth/login" : "/api/auth/register";
      const payload =
        mode === "login"
          ? { email, password }
          : { email, password, name, home_city: homeCity };
      const res = await apiRequest<{
        access_token: string;
        user: Record<string, unknown>;
      }>(endpoint, {
        method: "POST",
        auth: false,
        body: JSON.stringify(payload),
      });
      setAuthSession(res.access_token, res.user);
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  };

  const busy = loading || googleLoading;

  return (
    <div className="min-h-screen bg-[#F8F4EA] grid lg:grid-cols-12">
      {effectiveGoogleMode === "google_identity_services" && (
        <Script
          src="https://accounts.google.com/gsi/client"
          strategy="afterInteractive"
          onLoad={() => setGsiReady(true)}
          onReady={() => {
            if (window.google?.accounts?.id) setGsiReady(true);
          }}
        />
      )}

      {/* Left Editorial Photography Panel */}
      <div className="hidden lg:flex lg:col-span-6 flex-col justify-between bg-[#30251F] text-[#F8F4EA] p-12 relative overflow-hidden">
        <EditorialImage
          src={EDITORIAL_IMAGERY.terraceHorizon}
          alt="Warm sunlit architectural terrace"
          className="absolute inset-0 h-full w-full object-cover opacity-55"
        />
        <div className="absolute inset-0 bg-gradient-to-t from-[#241B16]/90 via-[#241B16]/45 to-[#241B16]/40" />

        <div className="relative z-10">
          <Link href="/" className="font-editorial text-3xl text-[#FFFCF5] tracking-[-0.03em]">
            tripmind
          </Link>
        </div>

        <div className="relative z-10 space-y-4 max-w-md">
          <p className="text-[11px] uppercase tracking-[0.2em] text-[#D8B491]">
            Personal Travel Digital Twin
          </p>
          <h1 className="font-editorial text-4xl leading-[1.15] text-[#FFFCF5]">
            Every journey you take makes your next itinerary wiser.
          </h1>
          <p className="text-[#E6DDCF]/85 text-sm leading-relaxed">
            Access your persistent Hindsight memory bank, deterministic Travel Reality Checker,
            Group Optimization workspace, and live Disruption Rescue Centre.
          </p>
        </div>

        <p className="relative z-10 text-xs text-[#D7CBBF]/80 tracking-wide">
          TripMind · Self-Learning Travel Intelligence
        </p>
      </div>

      {/* Right Auth Card */}
      <div className="lg:col-span-6 flex flex-col items-center justify-center p-6 sm:p-10">
        <div className="w-full max-w-md mb-6 lg:hidden flex items-center justify-between">
          <Link href="/" className="font-editorial text-2xl text-[#30251F]">
            tripmind
          </Link>
          <Link href="/destinations" className="text-xs text-[#75675A] hover:text-[#30251F]">
            Explore Destinations →
          </Link>
        </div>

        <Card className="w-full max-w-md">
          <CardContent className="p-7 sm:p-9 space-y-5">
            <div>
              <SectionLabel>Traveller Access</SectionLabel>
              <h2 className="font-editorial text-3xl text-[#30251F] mt-1">
                {mode === "login" ? "Welcome back" : "Begin your Digital Twin"}
              </h2>
              <p className="text-sm text-[#75675A] mt-1">
                {mode === "login"
                  ? "Sign in to continue curating realistic journeys."
                  : "Register to build your personalized Hindsight travel bank."}
              </p>
            </div>

            <div className="grid grid-cols-2 rounded-full bg-[#F1EBDD] p-1 border border-[#D5C5AA]">
              <button
                type="button"
                onClick={() => {
                  setMode("login");
                  setError(null);
                  setNotice(null);
                }}
                className={`py-2 text-xs font-medium rounded-full transition-all cursor-pointer ${
                  mode === "login"
                    ? "bg-[#FFFCF5] text-[#30251F] shadow-xs"
                    : "text-[#75675A] hover:text-[#30251F]"
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode("register");
                  setError(null);
                  setNotice(null);
                }}
                className={`py-2 text-xs font-medium rounded-full transition-all cursor-pointer ${
                  mode === "register"
                    ? "bg-[#FFFCF5] text-[#30251F] shadow-xs"
                    : "text-[#75675A] hover:text-[#30251F]"
                }`}
              >
                Create Account
              </button>
            </div>

            {error && <StatusNotice type="error" message={error} />}
            {notice && (
              <StatusNotice
                type="warning"
                title="Google Sign-In Setup Required"
                message={notice}
              />
            )}

            {effectiveGoogleMode === "google_identity_services" && gsiReady ? (
              <div
                ref={gsiContainerRef}
                className="w-full flex justify-center min-h-[42px]"
              />
            ) : (
              <Button
                type="button"
                variant="outline"
                className="w-full"
                onClick={handleGoogleSignIn}
                disabled={busy}
              >
                <GoogleGlyph />
                {googleLoading ? "Connecting with Google..." : "Continue with Google"}
              </Button>
            )}

            <div className="relative flex items-center py-0.5">
              <div className="flex-grow border-t border-[#D5C5AA]/80" />
              <span className="px-3 text-[11px] uppercase tracking-[0.14em] text-[#9E9083]">
                or with email
              </span>
              <div className="flex-grow border-t border-[#D5C5AA]/80" />
            </div>

            <form onSubmit={handleSubmit} className="space-y-4">
              {mode === "register" && (
                <>
                  <div>
                    <label className="block text-xs font-medium text-[#75675A] mb-1.5">
                      Full Name
                    </label>
                    <div className="relative">
                      <UserIcon className="h-4 w-4 text-[#9E9083] absolute left-3.5 top-3" />
                      <Input
                        required
                        value={name}
                        onChange={(e) => setName(e.target.value)}
                        placeholder="Priya Nair"
                        className="pl-10"
                      />
                    </div>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-[#75675A] mb-1.5">
                      Home City
                    </label>
                    <div className="relative">
                      <MapPin className="h-4 w-4 text-[#9E9083] absolute left-3.5 top-3" />
                      <Input
                        required
                        value={homeCity}
                        onChange={(e) => setHomeCity(e.target.value)}
                        placeholder="Hyderabad"
                        className="pl-10"
                      />
                    </div>
                  </div>
                </>
              )}

              <div>
                <label className="block text-xs font-medium text-[#75675A] mb-1.5">
                  Email Address
                </label>
                <div className="relative">
                  <Mail className="h-4 w-4 text-[#9E9083] absolute left-3.5 top-3" />
                  <Input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@example.com"
                    className="pl-10"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-medium text-[#75675A] mb-1.5">
                  Password
                </label>
                <div className="relative">
                  <Lock className="h-4 w-4 text-[#9E9083] absolute left-3.5 top-3" />
                  <Input
                    type="password"
                    required
                    minLength={6}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Minimum 6 characters"
                    className="pl-10"
                  />
                </div>
              </div>

              <Button
                type="submit"
                variant="primary"
                className="w-full"
                disabled={busy}
              >
                {loading
                  ? "Authenticating..."
                  : mode === "login"
                  ? "Sign In to TripMind"
                  : "Create Account & Digital Twin"}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
