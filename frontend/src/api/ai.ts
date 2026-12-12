import { apiGet } from "./client";

export interface AiStatus {
  provider: string;
  model: string;
  available: boolean;
  model_installed: boolean;
  installed_models: string[];
  error: string | null;
}

export const getAiStatus = () => apiGet<AiStatus>("/ai/status");
