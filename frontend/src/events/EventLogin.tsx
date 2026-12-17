import "./EventLogin.css"
import { useQueryClient } from "@tanstack/react-query"
import { useEffect, useRef, useState, type ReactNode } from "react"
import { useLocation, useNavigate } from "react-router"
import { getMeQueryKey, useLoginUser } from "../api/generated/auth/auth"
import { useAuth } from "../auth/authContext"
import { BackArrow, McScreen, PassphraseField } from "./common"
import { EVENTS_BACKGROUND } from "./config"
import { errorStatus, readInviteHash } from "./eventData"

type EventLoginProps = {
    /** Passphrase aus einem Einladungslink: wird sofort abgeschickt */
    linkPassphrase?: string
    /** nach dem Login (true) oder wenn der Link nicht gilt (false) */
    onLinkDone?: (ok: boolean) => void
}

/* Nur ein Textfeld: Passphrase eingeben, Enter drücken. Admins melden sich unten rechts über GitHub an. */
function EventLogin({ linkPassphrase, onLinkDone }: EventLoginProps) {
    const queryClient = useQueryClient()
    const navigate = useNavigate()
    const location = useLocation()
    const [passphrase, setPassphrase] = useState(linkPassphrase ?? "")
    const login = useLoginUser({
        mutation: {
            onSuccess: async () => {
                // vielleicht war schon ein anderer Gast angemeldet: dessen Daten nicht weiter zeigen
                queryClient.removeQueries({ predicate: (query) => query.queryKey[0] !== getMeQueryKey()[0] })
                await queryClient.invalidateQueries({ queryKey: getMeQueryKey() })
                onLinkDone?.(true)
            },
        },
    })

    // Einladungslink: einmal abschicken (der Ref hält StrictMode vom doppelten Login ab)
    const linkSent = useRef(false)
    useEffect(() => {
        if (!linkPassphrase || linkSent.current) return
        linkSent.current = true
        login.mutate({ data: { passphrase: linkPassphrase } }, { onError: () => onLinkDone?.(false) })
    }, [linkPassphrase, login, onLinkDone])

    useEffect(() => {
        const onKey = (event: KeyboardEvent) => {
            if (event.key === "Escape") navigate("/subsites")
        }
        window.addEventListener("keydown", onKey)
        return () => window.removeEventListener("keydown", onKey)
    }, [navigate])

    const status = errorStatus(login.error)
    const error = !login.isError
        ? null
        : status === 401
          ? linkPassphrase && passphrase === linkPassphrase
              ? "Dieser Einladungslink gilt nicht mehr. Frag nach einem neuen."
              : "Diese Passphrase kennen wir nicht. Schau noch mal in deine Einladung."
          : status === 429
            ? "Zu viele Versuche. Warte eine Minute und probier es dann noch einmal."
            : "Login hat nicht geklappt. Versuch es noch einmal."

    return (
        <McScreen background={EVENTS_BACKGROUND} className="event-login mc-screen--dim">
            <main className="event-login__center">
                <h1 className="visually-hidden">Events</h1>
                <form
                    className="event-login__form"
                    onSubmit={(event) => {
                        event.preventDefault()
                        if (passphrase) login.mutate({ data: { passphrase } })
                    }}
                >
                    <label className="mc-label" htmlFor="event-passphrase">
                        {linkPassphrase && login.isPending ? "Einladung wird geöffnet…" : "Passphrase"}
                    </label>
                    <PassphraseField
                        id="event-passphrase"
                        autoComplete="current-password"
                        enterKeyHint="go"
                        autoFocus
                        value={passphrase}
                        // readOnly statt disabled: so bleibt der Fokus im Feld, falls es nicht klappt
                        readOnly={login.isPending}
                        aria-invalid={!!error}
                        aria-describedby={error ? "event-login-error" : undefined}
                        onChange={(event) => {
                            setPassphrase(event.target.value)
                            if (login.isError) login.reset()
                        }}
                    />
                    <p id="event-login-error" className="event-login__note mc-error" role="alert">
                        {error}
                    </p>
                </form>
            </main>

            {/* OAuth braucht eine echte Seitennavigation, kein XHR */}
            <a
                className="mc-button mc-button--small mc-text event-login__admin"
                href={`/api/auth/login/github?next=${encodeURIComponent(location.pathname)}`}
            >
                Admin-Login
            </a>
            <BackArrow to="/subsites" label="Zurück zu den Unterseiten" />
        </McScreen>
    )
}

/*
 * Zeigt den Login, solange niemand eingeloggt ist, sonst die Seite.
 * Mit Einladungslink (#einladung=…) wird zuerst damit angemeldet, auch wenn schon ein anderer Gast
 * eingeloggt ist. Der Admin bleibt Admin. Die Passphrase verschwindet sofort aus der Adresszeile.
 */
export function EventGate({ children }: { children: ReactNode }) {
    const { isLoading, isLoggedIn, isAdmin } = useAuth()
    const location = useLocation()
    const navigate = useNavigate()
    const [linkPassphrase, setLinkPassphrase] = useState(() => readInviteHash(window.location.hash))

    // #einladung=… aus Adresszeile und Verlauf entfernen
    useEffect(() => {
        if (readInviteHash(location.hash) !== null)
            navigate({ pathname: location.pathname, search: location.search, hash: "" }, { replace: true })
    }, [location, navigate])

    // Link in die Adresszeile eines schon offenen Tabs eingefügt
    useEffect(() => {
        const onHash = () => {
            const passphrase = readInviteHash(window.location.hash)
            if (passphrase !== null) setLinkPassphrase(passphrase)
        }
        window.addEventListener("hashchange", onHash)
        return () => window.removeEventListener("hashchange", onHash)
    }, [])

    if (isLoading) return <McScreen background={EVENTS_BACKGROUND}>{null}</McScreen>
    if (linkPassphrase && !isAdmin) {
        return (
            <EventLogin
                key={linkPassphrase}
                linkPassphrase={linkPassphrase}
                // Wer schon eingeloggt ist, landet bei einem ungültigen Link einfach in seinen Events
                onLinkDone={(ok) => (ok || isLoggedIn) && setLinkPassphrase(null)}
            />
        )
    }
    if (!isLoggedIn) return <EventLogin />
    return children
}
