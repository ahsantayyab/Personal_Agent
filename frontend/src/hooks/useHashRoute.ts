import { useEffect, useState } from "react";

function readHash<T extends string>(routes: readonly T[], fallback: T): T {
  const path = window.location.hash.replace(/^#\/?/, "") as T;
  return routes.includes(path) ? path : fallback;
}

/**
 * Tiny hash router (`#/tasks`). Keeps the browser back button working without
 * a routing dependency. Can be replaced by a full router when pages need params.
 */
export function useHashRoute<T extends string>(routes: readonly T[], fallback: T): T {
  const [route, setRoute] = useState<T>(() => readHash(routes, fallback));

  useEffect(() => {
    const onChange = () => setRoute(readHash(routes, fallback));
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, [routes, fallback]);

  return route;
}
