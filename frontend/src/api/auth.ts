import { apiGet, apiRequest } from "./client";

export interface AuthStatus {
  setup_required: boolean;
  authenticated: boolean;
}

export const getAuthStatus = () => apiGet<AuthStatus>("/auth/status", 5000);
export const setupPassword = (password: string) =>
  apiRequest<AuthStatus>("POST", "/auth/setup", { password }, 20000);
export const login = (password: string) => apiRequest<AuthStatus>("POST", "/auth/login", { password }, 20000);
export const logout = () => apiRequest<void>("POST", "/auth/logout");
export const changePassword = (current_password: string, new_password: string) =>
  apiRequest<void>("POST", "/auth/password", { current_password, new_password }, 20000);

export const MIN_PASSWORD_LENGTH = 8;
