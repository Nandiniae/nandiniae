import { createContext, useContext } from "react"
import type { MeResponse } from "../api/generated/model"

export type Auth = {
    /** null = nicht eingeloggt, undefined = wird noch geladen */
    user: MeResponse | null | undefined
    isLoading: boolean
    isLoggedIn: boolean
    isAdmin: boolean
    isGuest: boolean
    logout: () => void
    isLoggingOut: boolean
}

export const AuthContext = createContext<Auth | null>(null)

export function useAuth(): Auth {
    const auth = useContext(AuthContext)
    if (!auth) throw new Error("useAuth muss innerhalb von <AuthProvider> benutzt werden")
    return auth
}
