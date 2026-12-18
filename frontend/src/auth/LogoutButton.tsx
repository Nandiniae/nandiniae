import "./LogoutButton.css"
import { useLocation } from "react-router"
import { useAuth } from "./authContext"

/*
 * Kleiner Abmelden-Button unten rechts, nur sichtbar wenn jemand eingeloggt ist.
 * Die Event-Seiten brauchen die Ecken selbst; dort sitzt Abmelden im Kopf der Übersicht und, mit dieser Klasse, unten rechts in der Tabliste.
 */
export function LogoutButton() {
    const { isLoggedIn, logout, isLoggingOut } = useAuth()
    const { pathname } = useLocation()
    if (!isLoggedIn || pathname.startsWith("/events")) return null

    return (
        <button
            // auf der Startseite steht unten rechts der Copyright-Link
            className={`mc-button mc-button--small mc-text logout-button${pathname === "/" ? " logout-button--raised" : ""}`}
            onClick={logout}
            disabled={isLoggingOut}
        >
            Abmelden
        </button>
    )
}
