import "./WOL.css"
import { useQueryClient } from "@tanstack/react-query"
import { isAxiosError } from "axios"
import { useEffect } from "react"
import { useNavigate } from "react-router"
import { getMeQueryKey } from "../api/generated/auth/auth"
import { useWol } from "../api/generated/wol/wol"
import background from "../assets/backgrounds/beach.webp"
import { useAuth } from "../auth/authContext"

function isUnauthorized(error: unknown) {
    return isAxiosError(error) && (error.response?.status === 401 || error.response?.status === 403)
}

function WOL() {
    const navigate = useNavigate()
    const queryClient = useQueryClient()
    const { isAdmin, isLoading } = useAuth()
    const wol = useWol({
        mutation: {
            // Session abgelaufen o. Ä.: /me neu holen, damit isAdmin wieder stimmt
            onError: (error) => {
                if (isUnauthorized(error)) queryClient.invalidateQueries({ queryKey: getMeQueryKey() })
            },
        },
    })

    // Esc führt zurück zu den Unterseiten
    useEffect(() => {
        const onKey = (event: KeyboardEvent) => {
            if (event.key === "Escape") navigate("/subsites")
        }
        window.addEventListener("keydown", onKey)
        return () => window.removeEventListener("keydown", onKey)
    }, [navigate])

    // Hinweis + Login für alle, die nicht Admin sind, und wenn das Backend uns doch abweist
    const needsLogin = (!isLoading && !isAdmin) || isUnauthorized(wol.error)
    const failed = wol.isError && !isUnauthorized(wol.error)

    return (
        <div className="wol-screen">
            <img className="wol-screen__world" src={background} alt="" />

            <main className="wol-screen__center">
                <h1 className="visually-hidden">Wake on LAN</h1>

                {wol.isSuccess ? (
                    <p className="mc-message mc-text" role="status">
                        Startsignal gesendet
                    </p>
                ) : (
                    <>
                        <button
                            className="mc-button mc-text"
                            onClick={() => wol.mutate()}
                            disabled={!isAdmin || wol.isPending}
                        >
                            {wol.isPending ? "Sende Startsignal…" : "PC starten"}
                        </button>

                        {failed && (
                            <p className="wol-screen__note wol-screen__note--error mc-text" role="alert">
                                Startsignal konnte nicht gesendet werden. Versuch es noch einmal.
                            </p>
                        )}

                        {needsLogin && (
                            <>
                                <p className="wol-screen__note mc-text">Melde dich als Admin an, um den PC zu starten.</p>
                                {/* OAuth braucht eine echte Seitennavigation: per axios würde der
                                    Redirect zu github.com als XHR verfolgt und an CORS scheitern. */}
                                <a className="mc-button mc-text" href="/api/auth/login/github?next=/wol">
                                    Login with Github
                                </a>
                            </>
                        )}
                    </>
                )}
            </main>

            <button className="wol-screen__back" aria-label="Zurück zu den Unterseiten" onClick={() => navigate("/subsites")} />
        </div>
    )
}

export default WOL
