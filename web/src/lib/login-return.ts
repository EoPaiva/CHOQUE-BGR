type LoginQuery = {
  returnTo?: string | string[];
  callbackUrl?: string | string[];
};

export function safeLoginReturnTo(
  value: string | FormDataEntryValue | null | undefined,
  fallback = "/dashboard",
): string {
  const candidate = typeof value === "string" ? value : "";
  if (!candidate.startsWith("/")) return fallback;

  try {
    // Reject both literal and encoded network-path/backslash forms before
    // passing a destination to Auth.js. A browser may normalize backslashes
    // as authority separators, so a raw startsWith("/") check is not enough.
    const decoded = decodeURIComponent(candidate);
    if (
      decoded.startsWith("//")
      || decoded.startsWith("/\\")
      || /[\u0000-\u001f\u007f]/.test(decoded)
    ) return fallback;

    const base = new URL("https://choque.invalid");
    const destination = new URL(candidate, base);
    return destination.origin === base.origin ? candidate : fallback;
  } catch {
    return fallback;
  }
}

export function resolveLoginDestination(query: LoginQuery): string {
  const current = typeof query.returnTo === "string" ? query.returnTo : undefined;
  const legacy = typeof query.callbackUrl === "string" ? query.callbackUrl : undefined;
  return safeLoginReturnTo(current ?? legacy, "/dashboard");
}

export function buildLoginUrl(destination: string, authUrl: string | undefined): string {
  const safeDestination = safeLoginReturnTo(destination, "/dashboard");
  const query = `returnTo=${encodeURIComponent(safeDestination)}`;
  if (!authUrl) return `/login?${query}`;

  const login = new URL("/login", authUrl);
  login.search = query;
  return login.toString();
}
