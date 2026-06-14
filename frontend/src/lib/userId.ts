/**
 * Stable per-browser user identity for the Project Assistant.
 *
 * Each browser gets a UUID stored in localStorage. The manager can
 * optionally set a friendly display name (shown in the chat header).
 *
 * The id is sent on every assistant request as the ``X-User-Id`` header
 * so the backend can isolate chat histories between users.
 */

const ID_KEY = 'easydevops-user-id';
const NAME_KEY = 'easydevops-user-name';
const ROLE_KEY = 'easydevops-user-role';

/** The three personas the app supports. */
export type Role = 'developer' | 'manager' | 'executive';

const VALID_ROLES: Role[] = ['developer', 'manager', 'executive'];

function generate(): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
    return (crypto as Crypto).randomUUID();
  }
  return `u-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`;
}

export function getUserId(): string {
  let id = localStorage.getItem(ID_KEY);
  if (!id) {
    id = generate();
    localStorage.setItem(ID_KEY, id);
  }
  return id;
}

export function getUserName(): string {
  return localStorage.getItem(NAME_KEY) ?? '';
}

export function setUserName(name: string): void {
  const trimmed = name.trim();
  if (trimmed) localStorage.setItem(NAME_KEY, trimmed);
  else localStorage.removeItem(NAME_KEY);
}

/** Friendly label for UI — falls back to a short id slice. */
export function getUserLabel(): string {
  const name = getUserName();
  if (name) return name;
  return `Manager · ${getUserId().slice(0, 6)}`;
}

/** Currently selected role, or null when the user hasn't picked one yet. */
export function getUserRole(): Role | null {
  const stored = localStorage.getItem(ROLE_KEY);
  if (stored && (VALID_ROLES as string[]).includes(stored)) {
    return stored as Role;
  }
  return null;
}

/** Persist the chosen role. Sent on every request as ``X-User-Role``. */
export function setUserRole(role: Role): void {
  localStorage.setItem(ROLE_KEY, role);
  console.info('[role] selected role:', role);
}

/** Clear the role so the role-selection screen shows again. */
export function clearUserRole(): void {
  localStorage.removeItem(ROLE_KEY);
  console.info('[role] cleared role');
}
