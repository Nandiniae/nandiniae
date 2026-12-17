import { useEffect } from "react"

/* Esc führt zurück, außer man tippt gerade irgendwo oder ein Dialog ist offen */
export function useEscapeTo(action: () => void) {
    useEffect(() => {
        const onKey = (event: KeyboardEvent) => {
            const target = event.target as HTMLElement
            if (event.key !== "Escape" || target.closest("input, textarea, select, [role=combobox], dialog")) return
            action()
        }
        window.addEventListener("keydown", onKey)
        return () => window.removeEventListener("keydown", onKey)
    }, [action])
}
