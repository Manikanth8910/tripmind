"use client";

import React from "react";
import Link from "next/link";
import { usePathname, useSearchParams } from "next/navigation";
import {
  ACCOUNT_NAV_ITEMS,
  PRIMARY_NAV_CATEGORIES,
  SecondaryNavItem,
  isSecondaryItemActive,
  resolveActiveCategory,
} from "@/lib/navigation";
import { cn } from "@/lib/utils";

export function InlineEditorialTabs({
  className,
}: {
  className?: string;
}) {
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const activeGroup = resolveActiveCategory(pathname);

  const activeCategoryObj = PRIMARY_NAV_CATEGORIES.find((c) => c.key === activeGroup);
  // Travel Tools renders via the header dropdown rather than inline editorial tabs
  const items: SecondaryNavItem[] | null =
    activeGroup === "travel-tools"
      ? null
      : activeCategoryObj
      ? activeCategoryObj.items
      : activeGroup === "account"
      ? ACCOUNT_NAV_ITEMS
      : null;

  if (!items || items.length === 0) return null;

  return (
    <nav
      aria-label="Section feature navigation"
      className={cn(
        "flex items-center gap-4 sm:gap-6 lg:gap-7 overflow-x-auto no-scrollbar max-w-full",
        className
      )}
    >
      {items.map((item, idx) => {
        const active = isSecondaryItemActive(item, pathname, searchParams);
        return (
          <React.Fragment key={item.id}>
            {idx > 0 && (
              <span
                aria-hidden="true"
                className="h-3.5 w-px bg-[#D5C5AA] shrink-0"
              />
            )}
            <Link
              href={item.href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "relative pb-3 font-sans font-medium text-[14px] tracking-[0.005em] whitespace-nowrap transition-colors duration-200 shrink-0 group",
                active
                  ? "text-[#30251F]"
                  : "text-[#75675A] hover:text-[#30251F]"
              )}
            >
              <span>{item.label}</span>
              <span
                className={cn(
                  "absolute inset-x-0 bottom-0 h-[2px] transition-all duration-200",
                  active
                    ? "bg-[#A77B55] opacity-100"
                    : "bg-[#D5C5AA] opacity-0 group-hover:opacity-70"
                )}
              />
            </Link>
          </React.Fragment>
        );
      })}
    </nav>
  );
}
