import { AuthGate } from "./components/AuthGate";
import { NavBar } from "./components/NavBar";
import { NotificationToasts } from "./components/NotificationToasts";
import { StatusBadge } from "./components/StatusBadge";
import { VoiceBar } from "./components/VoiceBar";
import { useAiStatus } from "./hooks/useAiStatus";
import { useHashRoute } from "./hooks/useHashRoute";
import { useHealth } from "./hooks/useHealth";
import { VoiceProvider } from "./hooks/voice";
import { CalendarPage } from "./pages/CalendarPage";
import { ChatPage } from "./pages/ChatPage";
import { MemoryPage } from "./pages/MemoryPage";
import { SettingsPage } from "./pages/SettingsPage";
import { TasksPage } from "./pages/TasksPage";
import { ROUTE_IDS, ROUTES } from "./routes";

const openChat = () => {
  if (window.location.hash !== "#/chat") window.location.hash = "#/chat";
};

export default function App() {
  return (
    <AuthGate>
      <AlexaApp />
    </AuthGate>
  );
}

function AlexaApp() {
  const routeId = useHashRoute(ROUTE_IDS, "chat");
  const healthInfo = useHealth();
  const ai = useAiStatus();
  const route = ROUTES.find((r) => r.id === routeId)!;

  return (
    // Speaking while on another page opens the chat, where the request is handled.
    <VoiceProvider onUnhandledUtterance={openChat}>
      <div className="app">
        <NavBar routes={ROUTES} active={routeId} />

        <main className="main">
          <header className="topbar">
            <h1>{route.label}</h1>
            <StatusBadge state={healthInfo.state} />
          </header>
          <VoiceBar />

          <div className={routeId === "chat" ? "content content-chat" : "content"}>
            {/* ChatPage stays mounted so a streaming reply survives switching tabs. */}
            <div className="route" hidden={routeId !== "chat"}>
              <ChatPage aiStatus={ai.status} />
            </div>
            {routeId === "calendar" && <CalendarPage />}
            {routeId === "tasks" && <TasksPage />}
            {routeId === "settings" && (
              <SettingsPage {...healthInfo} aiStatus={ai.status} refreshAi={ai.refresh} />
            )}
            {routeId === "memory" && <MemoryPage />}
          </div>
        </main>

        <NotificationToasts />
      </div>
    </VoiceProvider>
  );
}
