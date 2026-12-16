"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Lock, Mail, MapPin, Sparkles, User as UserIcon } from "lucide-react";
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

export default function AuthPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [homeCity, setHomeCity] = useState("Hyderabad");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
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

  const handleDemoLogin = async () => {
    setError(null);
    setLoading(true);
    try {
      const res = await apiRequest<{
        access_token: string;
        user: Record<string, unknown>;
      }>("/api/auth/login", {
        method: "POST",
        auth: false,
        body: JSON.stringify({
          email: "demo@tripmind.ai",
          password: "DemoPass123!",
        }),
      });
      setAuthSession(res.access_token, res.user);
      router.push("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Demo login failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#F8F4EA] grid lg:grid-cols-12">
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
          <CardContent className="p-7 sm:p-9 space-y-6">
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
                disabled={loading}
              >
                {loading
                  ? "Authenticating..."
                  : mode === "login"
                  ? "Sign In to TripMind"
                  : "Create Account & Digital Twin"}
              </Button>
            </form>

            <div className="pt-4 border-t border-[#D5C5AA]/80 space-y-2.5">
              <Button
                type="button"
                variant="secondary"
                className="w-full"
                onClick={handleDemoLogin}
                disabled={loading}
              >
                <Sparkles className="h-4 w-4" />
                One-Click Demo Traveller (demo@tripmind.ai)
              </Button>
              <p className="text-[11px] text-center text-[#75675A]">
                Explores TripMind instantly with pre-seeded Indian destinations & Hindsight memory.
              </p>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
