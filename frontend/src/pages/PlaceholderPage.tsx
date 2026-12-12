import type { RouteInfo } from "../routes";

export function PlaceholderPage({ route }: { route: RouteInfo }) {
  return (
    <section className="card placeholder">
      <div className="placeholder-icon">{route.icon}</div>
      <h2>{route.label}</h2>
      <p>{route.description}</p>
      <span className="pill">Coming in {route.milestone}</span>
    </section>
  );
}
