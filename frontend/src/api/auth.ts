import client from "./client";
import type { TokenResponse, User } from "../types";

export const authApi = {
  register: (data: { username: string; email: string; password: string }) =>
    client.post<User>("/auth/register", data).then((r) => r.data),

  login: (data: { email: string; password: string }) =>
    client.post<TokenResponse>("/auth/login", data).then((r) => r.data),

  logout: () => client.post("/auth/logout"),

  me: () => client.get<User>("/auth/me").then((r) => r.data),
};
