import "./LogoutButton.css"
import { useAuth } from "./authContext"

/* Kleiner Abmelden-Button unten rechts, nur sichtbar wenn jemand eingeloggt ist. */
export function LogoutButton() {
    const { isLoggedIn, logout, isLoggingOut } = useAuth()
    if (!isLoggedIn) return null

    return (
        <button className="mc-button mc-button--small mc-text logout-button" onClick={logout} disabled={isLoggingOut}>
            Abmelden
        </button>
    )
}
