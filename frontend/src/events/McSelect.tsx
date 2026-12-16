import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react"

export type McOption = {
    value: string
    label: string
    /** kleines Pixelbild vor dem Text, z. B. ein Kopf */
    icon?: string
}

type McSelectProps = {
    id?: string
    value: string
    options: McOption[]
    /** grauer Text, solange nichts gewählt ist */
    placeholder?: string
    onChange: (value: string) => void
    autoFocus?: boolean
}

/*
 * Ausklappliste im Stil der Spiel-Listen: schwarzes Feld wie ein Textfeld, darunter eine Liste,
 * in der der gewählte Eintrag grau und der unter Maus/Tastatur weiß umrandet ist.
 * Tastatur wie bei <select>: Pfeile, Pos1/Ende, Enter/Leertaste, Esc, Anfangsbuchstabe.
 */
export function McSelect({ id, value, options, placeholder = "Auswählen…", onChange, autoFocus }: McSelectProps) {
    const [open, setOpen] = useState(false)
    const [active, setActive] = useState(-1)
    const rootRef = useRef<HTMLDivElement>(null)
    const listId = useId()
    const selectedIndex = options.findIndex((option) => option.value === value)
    const selected = options[selectedIndex]

    // Klick daneben schließt
    useEffect(() => {
        if (!open) return
        const onDown = (event: PointerEvent) => {
            if (!rootRef.current?.contains(event.target as Node)) setOpen(false)
        }
        document.addEventListener("pointerdown", onDown)
        return () => document.removeEventListener("pointerdown", onDown)
    }, [open])

    // markierten Eintrag im sichtbaren Bereich halten
    useEffect(() => {
        if (open && active >= 0) document.getElementById(`${listId}-${active}`)?.scrollIntoView({ block: "nearest" })
    }, [open, active, listId])

    const openList = () => {
        setActive(Math.max(0, selectedIndex))
        setOpen(true)
    }

    const choose = (index: number) => {
        const option = options[index]
        if (option) onChange(option.value)
        setOpen(false)
    }

    const onKeyDown = (event: KeyboardEvent) => {
        const move = (index: number) => {
            event.preventDefault()
            setActive(Math.max(0, Math.min(options.length - 1, index)))
        }
        if (!open) {
            if (["ArrowDown", "ArrowUp", "Enter", " "].includes(event.key)) {
                event.preventDefault()
                openList()
            }
            return
        }
        if (event.key === "Escape") {
            // nur die Liste schließen, nicht die Seite verlassen
            event.preventDefault()
            event.stopPropagation()
            setOpen(false)
        } else if (event.key === "ArrowDown") move(active + 1)
        else if (event.key === "ArrowUp") move(active - 1)
        else if (event.key === "Home") move(0)
        else if (event.key === "End") move(options.length - 1)
        else if (event.key === "Enter" || event.key === " ") {
            event.preventDefault()
            choose(active)
        } else if (event.key === "Tab") setOpen(false)
        else if (event.key.length === 1) {
            // zum nächsten Eintrag mit diesem Anfangsbuchstaben
            const letter = event.key.toLowerCase()
            const order = options.map((_, i) => (active + 1 + i) % options.length)
            const next = order.find((i) => options[i].label.replace(/^\W+/, "").toLowerCase().startsWith(letter))
            if (next !== undefined) move(next)
        }
    }

    return (
        <div ref={rootRef} className={`mc-select${open ? " mc-select--open" : ""}`}>
            <button
                id={id}
                type="button"
                role="combobox"
                className="mc-field mc-select__button"
                aria-haspopup="listbox"
                aria-expanded={open}
                aria-controls={listId}
                aria-activedescendant={open && active >= 0 ? `${listId}-${active}` : undefined}
                autoFocus={autoFocus}
                onClick={() => (open ? setOpen(false) : openList())}
                onKeyDown={onKeyDown}
            >
                {selected ? (
                    <>
                        {selected.icon && <img className="mc-select__icon" src={selected.icon} alt="" />}
                        <span className="mc-select__label">{selected.label}</span>
                    </>
                ) : (
                    <span className="mc-select__label mc-select__placeholder">{placeholder}</span>
                )}
            </button>
            <ul id={listId} className="mc-select__list" role="listbox" hidden={!open}>
                {options.map((option, index) => (
                    <li
                        key={option.value}
                        id={`${listId}-${index}`}
                        role="option"
                        aria-selected={index === selectedIndex}
                        className={`mc-select__option${index === active ? " mc-select__option--active" : ""}`}
                        // Fokus bleibt auf dem Button
                        onMouseDown={(event) => event.preventDefault()}
                        onMouseEnter={() => setActive(index)}
                        onClick={() => choose(index)}
                    >
                        {option.icon && <img className="mc-select__icon" src={option.icon} alt="" />}
                        <span className="mc-select__label">{option.label}</span>
                    </li>
                ))}
            </ul>
        </div>
    )
}
