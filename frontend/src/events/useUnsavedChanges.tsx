import { useEffect, useRef, useState } from "react"
import { useBlocker } from "react-router"
import { LeaveDialog } from "./LeaveDialog"

/*
 * Warnt vor dem Verlassen, solange `dirty` gilt: innerhalb der App (Zurück-Pfeil, Esc, Browser-Zurück)
 * mit dem Bestätigungsdialog, beim Schließen oder Neuladen des Tabs mit dem Dialog des Browsers.
 * `dialog` muss die Seite rendern. `allowLeave()` direkt vor einem gewollten Wechsel aufrufen,
 * etwa nach dem Speichern, weil der neue Zustand dann noch nicht gerendert ist.
 * `confirmLeave(action)` fragt vor Aktionen nach, die die Seite ohne Navigation verlassen (Abmelden).
 */
export function useUnsavedChanges(dirty: boolean) {
    const leaving = useRef(false)
    /** wartet auf den Dialog; als Objekt, weil useState Funktionen sonst aufruft */
    const [pending, setPending] = useState<{ action: () => void } | null>(null)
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

    let dialog = null
    if (blocker.state === "blocked") dialog = <LeaveDialog onStay={() => blocker.reset()} onLeave={() => blocker.proceed()} />
    else if (pending)
        dialog = (
            <LeaveDialog
                onStay={() => setPending(null)}
                onLeave={() => {
                    setPending(null)
                    pending.action()
                }}
            />
        )

    const allowLeave = () => {
        leaving.current = true
    }
    const confirmLeave = (action: () => void) => (dirty ? setPending({ action }) : action())
    return { dialog, allowLeave, confirmLeave }
}
