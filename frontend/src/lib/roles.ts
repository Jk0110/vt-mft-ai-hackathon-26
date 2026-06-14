/**
 * Role-based access configuration.
 *
 * A single source of truth that decides, for each persona:
 *   - which persona routes are visible / reachable
 *   - the landing page after a role is chosen
 *   - which write/action features are permitted
 *
 * The same role string is sent to the backend as the ``X-User-Role`` header,
 * where it is re-checked (defense in depth) — never trust the client alone.
 */
import type { Role } from './userId';

/** Feature flags that gate write/action buttons inside the persona pages. */
export type Feature =
  | 'developer.tools' // run review / scan / wikify
  | 'developer.prComment' // post PR review comments
  | 'developer.wikiPublish' // publish docs to wiki
  | 'sprint.plan' // generate / edit / publish a sprint plan
  | 'executive.view'; // view executive dashboards & chat

export interface RoleConfig {
  label: string;
  /** One-line description shown on the role-selection screen. */
  blurb: string;
  /** Route the user lands on right after selecting this role. */
  home: string;
  /** Persona routes this role may open. */
  routes: string[];
  /** Action features this role may perform. */
  features: Feature[];
}

export const ROLE_CONFIG: Record<Role, RoleConfig> = {
  developer: {
    label: 'Developer',
    blurb: 'Review code, scan for secrets, generate docs, and inspect pull requests.',
    home: '/developer',
    routes: ['/developer'],
    features: ['developer.tools', 'developer.prComment', 'developer.wikiPublish'],
  },
  manager: {
    label: 'Manager',
    blurb: 'Plan and publish sprints, manage team capacity, and track sprint health.',
    home: '/sprint',
    routes: ['/sprint'],
    features: ['sprint.plan'],
  },
  executive: {
    label: 'Executive',
    blurb: 'A read-only, aggregated view of project health, throughput, risk, and trends.',
    home: '/executive',
    routes: ['/executive'],
    features: ['executive.view'],
  },
};

/** Does this role have permission to open the given route prefix? */
export function canAccessRoute(role: Role, pathname: string): boolean {
  return ROLE_CONFIG[role].routes.some((route) => pathname.startsWith(route));
}

/** Is this action feature enabled for the role? */
export function hasFeature(role: Role, feature: Feature): boolean {
  return ROLE_CONFIG[role].features.includes(feature);
}

/** Landing route for a role. */
export function homeFor(role: Role): string {
  return ROLE_CONFIG[role].home;
}
