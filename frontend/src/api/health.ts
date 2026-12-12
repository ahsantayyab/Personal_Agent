import { apiGet } from "./client";

export interface HealthResponse {
  status: "ok" | "degraded";
  app: string;
  version: string;
  environment: string;
  database: "ok" | "error";
  timezone: string;
  server_time: string;
}

export const getHealth = () => apiGet<HealthResponse>("/health");
