import { useEffect, useRef } from "react"
import { useBlocker } from "react-router"
import { LeaveDialog } from "./LeaveDialog"

/*
 * Warnt vor dem Verlassen, solange `dirty` gilt: innerhalb der App (Zurück-Pfeil, Esc, Browser-Zurück)
 * mit dem Bestätigungsdialog, beim Schließen oder Neuladen des Tabs mit dem Dialog des Browsers.
 * `dialog` muss die Seite rendern. `allowLeave()` direkt vor einem gewollten Wechsel aufrufen,
 * etwa nach dem Speichern, weil der neue Zustand dann noch nicht gerendert ist.
 */
export function useUnsavedChanges(dirty: boolean) {
    const leaving = useRef(false)
    const blocker = useBlocker(
        ({ currentLocation, nextLocation }) =>
            dirty && !leaving.current && currentLocation.pathname !== nextLocation.pathname,
    )

    useEffect(() => {
        if (!dirty) return
        const onBeforeUnload = (event: BeforeUnloadEvent) => {
            event.preventDefault()
            // ältere Browser zeigen den Dialog nur damit
            event.returnValue = true
        }
        window.addEventListener("beforeunload", onBeforeUnload)
        return () => window.removeEventListener("beforeunload", onBeforeUnload)
    }, [dirty])

    const dialog = blocker.state === "blocked" && <LeaveDialog onStay={() => blocker.reset()} onLeave={() => blocker.proceed()} />
    const allowLeave = () => {
        leaving.current = true
    }
    return { dialog, allowLeave }
}
