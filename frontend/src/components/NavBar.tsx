import type { RouteId, RouteInfo } from "../routes";

interface NavBarProps {
  routes: RouteInfo[];
  active: RouteId;
}

/** Sidebar on desktop, bottom tab bar on mobile (layout handled in CSS). */
export function NavBar({ routes, active }: NavBarProps) {
  return (
    <nav className="nav" aria-label="Main">
      <div className="nav-brand">
        <img src="/favicon.svg" alt="" width={28} height={28} />
        <span>Alexa</span>
      </div>
      <ul>
        {routes.map((route) => (
          <li key={route.id}>
            <a
              href={`#/${route.id}`}
              className={route.id === active ? "nav-link active" : "nav-link"}
              aria-current={route.id === active ? "page" : undefined}
            >
              {route.icon}
              <span>{route.label}</span>
            </a>
          </li>
        ))}
      </ul>
    </nav>
  );
}
