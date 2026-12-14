import { useQueryClient } from "@tanstack/react-query"
import { useMemo, type ReactNode } from "react"
import { getMeQueryKey, useLogout, useMe } from "../api/generated/auth/auth"
import { AuthContext, type Auth } from "./authContext"

/*
 * Kennt den eingeloggten Nutzer über GET /api/auth/me.
 * Nach einem Gast-Login per API: queryClient.invalidateQueries({ queryKey: getMeQueryKey() }).
 * Der GitHub-Login lädt die Seite neu, da wird /me ohnehin frisch geholt.
 */
export function AuthProvider({ children }: { children: ReactNode }) {
    const queryClient = useQueryClient()
    const me = useMe({ query: { staleTime: 5 * 60 * 1000, retry: false } })

    const { mutate: logout, isPending: isLoggingOut } = useLogout({
        mutation: {
            onSuccess: () => {
                queryClient.setQueryData(getMeQueryKey(), null)
                // alles andere war womöglich nutzerspezifisch
                queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== getMeQueryKey()[0] })
            },
        },
    })

    const value = useMemo<Auth>(() => {
        const user = me.data
        return {
            user,
            isLoading: me.isPending,
            isLoggedIn: !!user,
            isAdmin: user?.role === "admin",
            isGuest: user?.role === "guest",
            logout: () => logout(),
            isLoggingOut,
        }
    }, [me.data, me.isPending, logout, isLoggingOut])

    return <AuthContext value={value}>{children}</AuthContext>
}
