export type NavCategoryKey = "discover" | "plan" | "intelligence" | "travel-tools";

export interface SecondaryNavItem {
  id: string;
  label: string;
  href: string;
  description: string;
  matchPath: string;
  matchQuery?: { key: string; val: string };
  keywords?: string[];
}

export interface PrimaryCategory {
  key: NavCategoryKey;
  label: string;
  defaultHref: string;
  description: string;
  items: SecondaryNavItem[];
}

export const PRIMARY_NAV_CATEGORIES: PrimaryCategory[] = [
  {
    key: "discover",
    label: "Discover",
    defaultHref: "/destinations",
    description: "Find destinations, explore places and discover travel opportunities.",
    items: [
      {
        id: "discover-destinations",
        label: "Discover Destinations",
        href: "/destinations",
        description: "Filter escapes by season, budget, style & Hindsight match",
        matchPath: "/destinations",
        keywords: ["explore", "gallery", "smart picks", "regions", "places"],
      },
      {
        id: "destination-intelligence",
        label: "Destination Intelligence",
        href: "/destinations?view=intelligence",
        description: "Climate telemetry, gateways, hidden gems, dining & stays dossier",
        matchPath: "/destinations",
        matchQuery: { key: "view", val: "intelligence" },
        keywords: ["dossier", "weather", "attractions", "field guide", "climate"],
      },
    ],
  },
  {
    key: "plan",
    label: "Plan",
    defaultHref: "/planner",
    description: "Create itineraries, organize trips and coordinate group travel.",
    items: [
      {
        id: "ai-trip-planner",
        label: "AI Trip Planner",
        href: "/planner",
        description: "Search trains, flights & buses, discover stays & test what-if scenarios",
        matchPath: "/planner",
        keywords: ["plan", "search", "flights", "buses", "trains", "hotels", "what-if", "simulator", "recommendations"],
      },
      {
        id: "my-trips",
        label: "My Trips",
        href: "/trips",
        description: "Persisted itineraries, day-by-day editing & explorer tiers",
        matchPath: "/trips",
        keywords: ["itinerary", "saved trips", "journeys", "what-if", "edit day"],
      },
      {
        id: "group-travel",
        label: "Group Travel",
        href: "/groups",
        description: "Collaborative invites, member preferences, voting & settlements",
        matchPath: "/groups",
        keywords: ["friends", "family", "invite", "voting", "split", "settle"],
      },
      {
        id: "route-atlas",
        label: "Route Atlas",
        href: "/map",
        description: "Interactive pins, day-wise routes, distances & local transport options",
        matchPath: "/map",
        keywords: ["map", "directions", "stations", "nearby", "taxi", "transit"],
      },
    ],
  },
  {
    key: "intelligence",
    label: "Intelligence",
    defaultHref: "/intelligence",
    description: "Access AI-powered insights, travel predictions, simulations and decision-support features.",
    items: [
      {
        id: "travel-digital-twin",
        label: "Travel Digital Twin",
        href: "/intelligence",
        description: "Learned persona, inferred traits & Before/After Hindsight proof",
        matchPath: "/intelligence",
        keywords: ["digital twin", "profile insights", "before after", "personality"],
      },
      {
        id: "hindsight-memory",
        label: "Hindsight Memory",
        href: "/intelligence?view=memory",
        description: "Retain, Recall & Reflect workbench plus chronological memory timeline",
        matchPath: "/intelligence",
        matchQuery: { key: "view", val: "memory" },
        keywords: ["retain", "recall", "reflect", "memories", "timeline"],
      },
      {
        id: "reality-checker",
        label: "Reality Checker",
        href: "/reality-checker",
        description: "Deterministic feasibility scores, pacing warnings & schedule corrections",
        matchPath: "/reality-checker",
        keywords: ["audit", "feasible", "conflicts", "warnings", "weather risk"],
      },
    ],
  },
  {
    key: "travel-tools",
    label: "Travel Tools",
    defaultHref: "/budget",
    description: "Access practical tools for managing travel expenses, transportation and unexpected disruptions.",
    items: [
      {
        id: "budget-studio",
        label: "Budget Studio",
        href: "/budget",
        description: "Track travel expenses, budgets, payer splits and spending insights.",
        matchPath: "/budget",
        keywords: ["expenses", "spending", "charts", "overrun", "categories", "travel tools"],
      },
      {
        id: "railway-intelligence",
        label: "Railway Intelligence",
        href: "/railways",
        description: "Explore train journeys and railway travel intelligence.",
        matchPath: "/railways",
        keywords: ["trains", "irctc", "corridor", "classes", "running days", "transportation", "travel tools"],
      },
      {
        id: "bus-intelligence",
        label: "Bus Intelligence",
        href: "/buses",
        description: "State RTC & city bus schedules, live GPS fleets & traffic alerts via Reclaim City",
        matchPath: "/buses",
        keywords: ["bus", "ksrtc", "tnstc", "apsrtc", "tgsrtc", "bmtc", "mtc", "reclaim"],
      },
      {
        id: "rescue-centre",
        label: "Rescue Centre",
        href: "/rescue",
        description: "Manage travel disruptions, cascading impacts and recovery plans.",
        matchPath: "/rescue",
        keywords: ["delay", "disruption", "recovery", "missed connection", "emergency", "travel tools"],
      },
    ],
  },
];

export const ACCOUNT_NAV_ITEMS: SecondaryNavItem[] = [
  {
    id: "account-profile",
    label: "Profile",
    href: "/settings",
    description: "Traveller identity, home city & travel party defaults",
    matchPath: "/settings",
    keywords: ["account", "identity", "home city", "logout"],
  },
  {
    id: "account-preferences",
    label: "Travel Preferences",
    href: "/settings?tab=preferences",
    description: "Cabin, train class, budget ceiling, seasons & travel interests",
    matchPath: "/settings",
    matchQuery: { key: "tab", val: "preferences" },
    keywords: ["interests", "budget", "comfort", "seasons", "airlines"],
  },
  {
    id: "account-settings",
    label: "Settings & Integrations",
    href: "/settings?tab=settings",
    description: "Privacy toggle, Hindsight retention controls & provider adapters",
    matchPath: "/settings",
    matchQuery: { key: "tab", val: "settings" },
    keywords: ["privacy", "integrations", "adapters", "api status"],
  },
];

export const UTILITY_NAV_ITEMS: SecondaryNavItem[] = [
  {
    id: "journal-overview",
    label: "Journal Overview (Dashboard)",
    href: "/dashboard",
    description: "Personal welcome, active journey hero, alerts & curated picks",
    matchPath: "/dashboard",
    keywords: ["home", "dashboard", "overview", "journal"],
  },
  {
    id: "notifications-feed",
    label: "Notifications & Intelligence Feed",
    href: "/notifications",
    description: "Active disruption notices, Hindsight updates & adapter status",
    matchPath: "/notifications",
    keywords: ["alerts", "notifications", "updates", "feed"],
  },
];

export function isSecondaryItemActive(
  item: SecondaryNavItem,
  pathname: string,
  searchParams: { get: (k: string) => string | null }
): boolean {
  const base = item.matchPath;
  if (item.matchQuery) {
    return (
      pathname === base &&
      searchParams.get(item.matchQuery.key) === item.matchQuery.val
    );
  }
  if (base === "/destinations") {
    return pathname === "/destinations" && searchParams.get("view") !== "intelligence";
  }
  if (base === "/intelligence") {
    return pathname === "/intelligence" && searchParams.get("view") !== "memory";
  }
  if (base === "/settings") {
    const tab = searchParams.get("tab");
    return pathname === "/settings" && (!tab || tab === "profile");
  }
  return pathname === base || pathname.startsWith(base + "/");
}

export function resolveActiveCategory(
  pathname: string
): NavCategoryKey | "account" | "utility" {
  if (pathname.startsWith("/destinations")) return "discover";
  if (
    pathname.startsWith("/planner") ||
    pathname.startsWith("/trips") ||
    pathname.startsWith("/groups") ||
    pathname.startsWith("/map") ||
    pathname.startsWith("/simulator")
  ) {
    return "plan";
  }
  if (
    pathname.startsWith("/intelligence") ||
    pathname.startsWith("/reality-checker")
  ) {
    return "intelligence";
  }
  if (
    pathname.startsWith("/budget") ||
    pathname.startsWith("/railways") ||
    pathname.startsWith("/buses") ||
    pathname.startsWith("/rescue") ||
    pathname.startsWith("/recovery")
  ) {
    return "travel-tools";
  }
  if (pathname.startsWith("/settings")) return "account";
  return "utility";
}
