import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"

import { authApi, type RegisterRequest, type UserOut } from "@/api/auth"
import { clearToken, getToken } from "@/api/http"
import { homeFor } from "@/lib/roles"
import useCustomToast from "./useCustomToast"

export const isLoggedIn = () => getToken() !== null

export const currentUserQuery = {
  queryKey: ["currentUser"],
  queryFn: authApi.me,
  staleTime: 5 * 60 * 1000,
}

const useAuth = () => {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { showErrorToast, showSuccessToast } = useCustomToast()

  const { data: user } = useQuery<UserOut>({
    ...currentUserQuery,
    enabled: isLoggedIn(),
  })

  const loginMutation = useMutation({
    mutationFn: async ({
      email,
      password,
    }: {
      email: string
      password: string
    }) => {
      await authApi.login(email, password)
      return queryClient.fetchQuery(currentUserQuery)
    },
    onSuccess: (me) => navigate({ to: homeFor(me.role) }),
    onError: (error) => showErrorToast(error.message),
  })

  const signUpMutation = useMutation({
    mutationFn: (data: RegisterRequest) => authApi.register(data),
    onSuccess: () => {
      showSuccessToast("Hesabınız oluşturuldu, giriş yapabilirsiniz.")
      navigate({ to: "/login" })
    },
    onError: (error) => showErrorToast(error.message),
  })

  const logout = () => {
    clearToken()
    queryClient.clear()
    navigate({ to: "/login" })
  }

  return { user, loginMutation, signUpMutation, logout }
}

export default useAuth
