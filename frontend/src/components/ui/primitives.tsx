"use client";

import React from "react";
import { cn } from "@/lib/utils";

type CardSurface = "ivory" | "cream" | "espresso";

export function Card({
  className,
  surface = "ivory",
  children,
  ...props
}: React.HTMLAttributes<HTMLDivElement> & {
  surface?: CardSurface;
}) {
  const surfaces: Record<CardSurface, string> = {
    ivory:
      "border border-[#D5C5AA]/75 bg-[#FFFCF5] text-[#30251F] shadow-[0_2px_18px_rgba(48,37,31,0.035)]",
    cream:
      "border border-[#D5C5AA]/85 bg-[#F1EBDD] text-[#30251F]",
    espresso:
      "border border-[#30251F] bg-[#30251F] text-[#FFFCF5] shadow-[0_10px_30px_rgba(48,37,31,0.14)]",
  };

  return (
    <div
      className={cn(
        "rounded-2xl transition-all duration-300",
        surfaces[surface],
        className
      )}
      {...props}
    >
      {children}
    </div>
  );
}

export function CardHeader({
  className,
  children,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={cn("px-6 pt-6 pb-3.5", className)} {...props}>
      {children}
    </div>
  );
}

export function CardContent({
  className,
  children,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={cn("px-6 pb-6", className)} {...props}>
      {children}
    </div>
  );
}

export function InsetPanel({
  className,
  children,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "rounded-xl bg-[#F1EBDD]/75 border border-[#D5C5AA]/75 p-4 text-[#30251F]",
        className
      )}
      {...props}
    >
      {children}
    </div>
  );
}

type ButtonVariant = "primary" | "secondary" | "tertiary" | "olive" | "outline" | "ghost" | "danger";

export function Button({
  className,
  variant = "primary",
  size = "md",
  children,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant;
  size?: "sm" | "md" | "lg";
}) {
  const variants: Record<ButtonVariant, string> = {
    primary:
      "bg-[#30251F] text-[#FFFCF5] hover:bg-[#241B16] shadow-[0_2px_10px_rgba(48,37,31,0.12)] disabled:opacity-50",
    secondary:
      "bg-[#A77B55] text-white hover:bg-[#916845] shadow-[0_2px_10px_rgba(167,123,85,0.18)] disabled:opacity-50",
    tertiary:
      "border border-[#D5C5AA] bg-transparent text-[#30251F] hover:bg-[#F1EBDD] hover:border-[#A77B55]/60 disabled:opacity-50",
    olive:
      "bg-[#777A60] text-[#FFFCF5] hover:bg-[#62654E] shadow-xs disabled:opacity-50",
    outline:
      "border border-[#D5C5AA] bg-[#FFFCF5] text-[#30251F] hover:bg-[#F1EBDD] hover:border-[#A77B55]/60 disabled:opacity-50",
    ghost:
      "text-[#75675A] hover:bg-[#F1EBDD] hover:text-[#30251F]",
    danger:
      "bg-[#8F4133] text-[#FFFCF5] hover:bg-[#763428] disabled:opacity-50",
  };
  const sizes = {
    sm: "px-3.5 py-1.5 text-[13px] rounded-full",
    md: "px-5 py-2.5 text-[14px] rounded-full",
    lg: "px-6 py-3 text-[14px] rounded-full",
  };
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-2 font-sans font-semibold tracking-[0.005em] transition-all duration-200 active:scale-[0.99] cursor-pointer disabled:cursor-not-allowed",
        variants[variant],
        sizes[size],
        className
      )}
      {...props}
    >
      {children}
    </button>
  );
}

type BadgeVariant =
  | "default"
  | "teal"
  | "navy"
  | "amber"
  | "rose"
  | "emerald"
  | "bronze"
  | "olive"
  | "espresso";

export function Badge({
  className,
  variant = "default",
  children,
}: {
  className?: string;
  variant?: BadgeVariant;
  children: React.ReactNode;
}) {
  const styles: Record<BadgeVariant, string> = {
    default: "bg-[#F1EBDD] text-[#75675A] border-[#D5C5AA]/80",
    teal: "bg-[#EEF0E6] text-[#5B6647] border-[#D6DAC9]",
    olive: "bg-[#EEF0E6] text-[#5B6647] border-[#D6DAC9]",
    emerald: "bg-[#EEF0E6] text-[#5B6647] border-[#D6DAC9]",
    navy: "bg-[#30251F] text-[#FFFCF5] border-[#30251F]",
    espresso: "bg-[#30251F] text-[#FFFCF5] border-[#30251F]",
    amber: "bg-[#F7EFE4] text-[#8D613A] border-[#D5C5AA]",
    bronze: "bg-[#F7EFE4] text-[#8D613A] border-[#D5C5AA]",
    rose: "bg-[#F8EAE6] text-[#8F4133] border-[#E5C7C0]",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium tracking-[0.01em]",
        styles[variant],
        className
      )}
    >
      {children}
    </span>
  );
}

export function Input({
  className,
  ...props
}: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={cn(
        "w-full rounded-xl border border-[#D5C5AA] bg-[#FFFCF5] px-3.5 py-2.5 font-sans font-medium text-sm text-[#30251F] placeholder:font-normal placeholder:text-[#75675A]/75 transition-colors focus:border-[#A77B55] focus:outline-none focus:ring-2 focus:ring-[#A77B55]/20",
        className
      )}
      {...props}
    />
  );
}

/**
 * String-backed numeric field so users can clear "0" or type negative deltas (e.g. "-2") cleanly.
 */
export function NumericInput({
  value,
  onValueChange,
  min,
  max,
  fallback = 0,
  allowNegative = false,
  allowDecimal = false,
  unstyled = false,
  className,
  onFocus,
  onBlur,
  ...props
}: Omit<React.InputHTMLAttributes<HTMLInputElement>, "value" | "onChange" | "type"> & {
  value: number;
  onValueChange: (val: number) => void;
  min?: number;
  max?: number;
  fallback?: number;
  allowNegative?: boolean;
  allowDecimal?: boolean;
  unstyled?: boolean;
}) {
  const [text, setText] = React.useState<string>(() => String(value));
  const [focused, setFocused] = React.useState(false);

  React.useEffect(() => {
    if (!focused) {
      setText(String(value));
    }
  }, [value, focused]);

  const clampVal = (num: number) => {
    let next = num;
    if (min !== undefined && next < min) next = min;
    if (max !== undefined && next > max) next = max;
    return next;
  };

  const parseValue = (raw: string) => {
    const parsed = allowDecimal ? parseFloat(raw) : parseInt(raw, 10);
    return Number.isNaN(parsed) ? null : parsed;
  };

  const inputProps: React.InputHTMLAttributes<HTMLInputElement> = {
    type: "text",
    inputMode: allowDecimal ? "decimal" : "numeric",
    value: text,
    className: unstyled ? cn("tabular-nums", className) : cn("tabular-nums", className),
    onFocus: (e) => {
      setFocused(true);
      onFocus?.(e);
    },
    onChange: (e) => {
      const raw = e.target.value;
      const pattern = allowNegative
        ? allowDecimal
          ? /^-?\d*\.?\d*$/
          : /^-?\d*$/
        : allowDecimal
        ? /^\d*\.?\d*$/
        : /^\d*$/;
      if (!pattern.test(raw)) return;
      setText(raw);
      if (raw === "" || raw === "-" || raw === "." || raw === "-.") {
        onValueChange(clampVal(fallback));
        return;
      }
      const parsed = parseValue(raw);
      if (parsed !== null) {
        onValueChange(clampVal(parsed));
      }
    },
    onBlur: (e) => {
      setFocused(false);
      const parsed = parseValue(text);
      const finalVal = clampVal(parsed ?? fallback);
      onValueChange(finalVal);
      setText(String(finalVal));
      onBlur?.(e);
    },
    ...props,
  };

  if (unstyled) {
    return <input {...inputProps} />;
  }

  return <Input {...inputProps} />;
}

export function Select({
  className,
  children,
  ...props
}: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={cn(
        "w-full rounded-xl border border-[#D5C5AA] bg-[#FFFCF5] px-3.5 py-2.5 font-sans font-medium text-sm text-[#30251F] transition-colors focus:border-[#A77B55] focus:outline-none focus:ring-2 focus:ring-[#A77B55]/20",
        className
      )}
      {...props}
    >
      {children}
    </select>
  );
}

export function Textarea({
  className,
  ...props
}: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      className={cn(
        "w-full rounded-xl border border-[#D5C5AA] bg-[#FFFCF5] px-3.5 py-2.5 font-sans font-medium text-sm text-[#30251F] placeholder:font-normal placeholder:text-[#75675A]/75 transition-colors focus:border-[#A77B55] focus:outline-none focus:ring-2 focus:ring-[#A77B55]/20",
        className
      )}
      {...props}
    />
  );
}

export function StatusNotice({
  type = "info",
  title,
  message,
}: {
  type?: "info" | "success" | "warning" | "error";
  title?: string;
  message: string;
}) {
  const styles = {
    info: "border-[#D5C5AA] bg-[#F1EBDD] text-[#30251F]",
    success: "border-[#D6DAC9] bg-[#EEF0E6] text-[#454E35]",
    warning: "border-[#D5C5AA] bg-[#F7EFE4] text-[#744D2C]",
    error: "border-[#E5C7C0] bg-[#F8EAE6] text-[#7A3427]",
  };
  return (
    <div className={cn("rounded-2xl border px-4 py-3.5 text-sm leading-relaxed", styles[type])}>
      {title && <p className="font-semibold mb-0.5 text-[#30251F]">{title}</p>}
      <p className="text-[13px] opacity-90">{message}</p>
    </div>
  );
}

export function SectionLabel({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <p
      className={cn(
        "text-[11px] font-sans font-medium uppercase tracking-[0.18em] text-[#A77B55]",
        className
      )}
    >
      {children}
    </p>
  );
}

export function EditorialImage({
  src,
  alt,
  className,
  fallbackSrc = "https://images.unsplash.com/photo-1501785888041-af3ef285b470?auto=format&fit=crop&w=1200&q=80",
}: {
  src: string;
  alt: string;
  className?: string;
  fallbackSrc?: string;
}) {
  return (
    <img
      src={src || fallbackSrc}
      alt={alt}
      loading="lazy"
      onError={(e) => {
        const target = e.currentTarget;
        if (target.dataset.fallbackApplied) return;
        target.dataset.fallbackApplied = "1";
        target.src = fallbackSrc;
      }}
      className={className}
    />
  );
}
