import { NavBar } from "./components/NavBar";
import { StatusBadge } from "./components/StatusBadge";
import { useHashRoute } from "./hooks/useHashRoute";
import { useHealth } from "./hooks/useHealth";
import { ChatPage } from "./pages/ChatPage";
import { PlaceholderPage } from "./pages/PlaceholderPage";
import { SettingsPage } from "./pages/SettingsPage";
import { ROUTE_IDS, ROUTES } from "./routes";

export default function App() {
  const routeId = useHashRoute(ROUTE_IDS, "chat");
  const healthInfo = useHealth();
  const route = ROUTES.find((r) => r.id === routeId)!;

  return (
    <div className="app">
      <NavBar routes={ROUTES} active={routeId} />

      <main className="main">
        <header className="topbar">
          <h1>{route.label}</h1>
          <StatusBadge state={healthInfo.state} />
        </header>

        <div className="content">
          {routeId === "chat" && <ChatPage />}
          {routeId === "settings" && <SettingsPage {...healthInfo} />}
          {routeId !== "chat" && routeId !== "settings" && <PlaceholderPage route={route} />}
        </div>
      </main>
    </div>
  );
}
