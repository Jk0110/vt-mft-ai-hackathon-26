/**
 * React context that exposes the active role and helpers to the whole app.
 *
 * Components call ``useRole()`` to read the current role, switch it, or check
 * whether a feature/route is permitted. Switching persists the choice via
 * userId.ts so it survives reloads and is attached to every API request.
 */
import { createContext, useCallback, useContext, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { clearUserRole, getUserRole, setUserRole, type Role } from './userId';
import { canAccessRoute, hasFeature, type Feature } from './roles';

interface RoleContextValue {
  role: Role | null;
  setRole: (role: Role) => void;
  clearRole: () => void;
  can: (feature: Feature) => boolean;
  canRoute: (pathname: string) => boolean;
}

const RoleContext = createContext<RoleContextValue | undefined>(undefined);

export function RoleProvider({ children }: { children: ReactNode }) {
  const [role, setRoleState] = useState<Role | null>(() => getUserRole());

  const setRole = useCallback((next: Role) => {
    setUserRole(next);
    setRoleState(next);
  }, []);

  const clearRole = useCallback(() => {
    clearUserRole();
    setRoleState(null);
  }, []);

  const can = useCallback(
    (feature: Feature) => (role ? hasFeature(role, feature) : false),
    [role],
  );

  const canRoute = useCallback(
    (pathname: string) => (role ? canAccessRoute(role, pathname) : false),
    [role],
  );

  const value = useMemo<RoleContextValue>(
    () => ({ role, setRole, clearRole, can, canRoute }),
    [role, setRole, clearRole, can, canRoute],
  );

  return <RoleContext.Provider value={value}>{children}</RoleContext.Provider>;
}

export function useRole(): RoleContextValue {
  const ctx = useContext(RoleContext);
  if (!ctx) {
    throw new Error('useRole must be used within a RoleProvider');
  }
  return ctx;
}
