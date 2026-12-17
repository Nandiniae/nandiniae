import "./LeaveDialog.css"
import { useEffect, useId, useRef } from "react"

type LeaveDialogProps = {
    onStay: () => void
    onLeave: () => void
}

/* Bestätigung wie im Spiel: Titel, grauer Hinweis, zwei Knöpfe nebeneinander. Esc bleibt auf der Seite. */
export function LeaveDialog({ onStay, onLeave }: LeaveDialogProps) {
    const ref = useRef<HTMLDialogElement>(null)
    const titleId = useId()
    const textId = useId()

    useEffect(() => {
        const dialog = ref.current
        if (dialog && !dialog.open) dialog.showModal()
    }, [])

    return (
        <dialog
            ref={ref}
            className="mc-confirm"
            aria-labelledby={titleId}
            aria-describedby={textId}
            onCancel={(event) => {
                event.preventDefault()
                onStay()
            }}
        >
            <h2 id={titleId} className="mc-confirm__title mc-text">
                Änderungen verwerfen?
            </h2>
            <p id={textId} className="mc-confirm__text mc-muted">
                Du hast etwas geändert, aber noch nicht gespeichert. Wenn du die Seite verlässt, geht es verloren.
            </p>
            <div className="mc-confirm__buttons">
                <button type="button" className="mc-button mc-text" onClick={onLeave}>
                    Verwerfen
                </button>
                <button type="button" className="mc-button mc-text" autoFocus onClick={onStay}>
                    Weiter bearbeiten
                </button>
            </div>
        </dialog>
    )
}
