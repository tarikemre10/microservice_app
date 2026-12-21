import { api, setToken } from "./http"

export type Role = "customer" | "restaurant" | "courier"

export type UserOut = {
  id: string
  email: string
  full_name: string
  role: Role
}

export type RegisterRequest = {
  email: string
  password: string
  full_name: string
  role: Role
}

type Token = { access_token: string; token_type: string }

export const authApi = {
  register: (body: RegisterRequest) => api<UserOut>("/auth/register", { body }),
  login: async (email: string, password: string) => {
    const token = await api<Token>("/auth/login", {
      form: { username: email, password },
      anonymous: true,
    })
    setToken(token.access_token)
  },
  me: () => api<UserOut>("/auth/me"),
}
