import "./Subsites.css"
import { useEffect, useState, type CSSProperties, type FocusEvent, type MouseEvent } from "react"
import { useNavigate } from "react-router"
import background from "../assets/background.webp"
import bell from "../assets/bell.png"
import cake from "../assets/cake.png"
import back from "../assets/back.png"

type Item = {
    itemPic: string
    link: string
    hoverName: string
}

type PlacedItem = Item & {
    /* Zeile 1–6 (von oben) */
    row: number
    /* Spalte 1–9 (von links) */
    column: number
}

const ROWS = 6
const COLUMNS = 9

const items: PlacedItem[] = [
    { itemPic: bell, link: "wol", hoverName: "Wake on Lan", row: 3, column: 4 },
    { itemPic: cake, link: "birthday-2026", hoverName: "Geburtstag 2026", row: 3, column: 6 },
    { itemPic: back, link: "/", hoverName: "Zurück", row: 6, column: 1 },
]

const slotContents: (Item | undefined)[] = Array.from({ length: ROWS * COLUMNS }, () => undefined)
for (const item of items) {
    const index = (item.row - 1) * COLUMNS + (item.column - 1)
    if (item.row < 1 || item.row > ROWS || item.column < 1 || item.column > COLUMNS) {
        console.warn(`"${item.hoverName}" liegt außerhalb der Kiste (Zeile ${item.row}, Spalte ${item.column}).`)
    } else if (slotContents[index]) {
        console.warn(`"${item.hoverName}" und "${slotContents[index].hoverName}" liegen beide in Zeile ${item.row}, Spalte ${item.column}.`)
    } else {
        slotContents[index] = item
    }
}

type Tooltip = { text: string; x: number; y: number }

type SlotProps = {
    item?: Item
    onShowTooltip: (tooltip: Tooltip | null) => void
}

function Slot({ item, onShowTooltip }: SlotProps) {
    const navigate = useNavigate()

    const showAtMouse = (event: MouseEvent) => {
        onShowTooltip(item ? { text: item.hoverName, x: event.clientX, y: event.clientY } : null)
    }

    // With the keyboard there is no cursor, so pretend it sits in the slot's centre.
    const showAtSlot = (event: FocusEvent<HTMLButtonElement>) => {
        if (!item) return onShowTooltip(null)
        const rect = event.currentTarget.getBoundingClientRect()
        onShowTooltip({ text: item.hoverName, x: rect.left + rect.width / 2, y: rect.top + rect.height / 2 })
    }

    return (
        <button
            className="slot"
            aria-label={item ? item.hoverName : "Leerer Slot"}
            aria-disabled={item ? undefined : true}
            onClick={item ? () => navigate(`/${item.link}`) : undefined}
            onMouseMove={showAtMouse}
            onMouseLeave={() => onShowTooltip(null)}
            onFocus={showAtSlot}
            onBlur={() => onShowTooltip(null)}
        >
            {item && <img className="slot__item" src={item.itemPic} alt="" />}
        </button>
    )
}

function Subsites() {
    const navigate = useNavigate()
    const [tooltip, setTooltip] = useState<Tooltip | null>(null)

    // Esc closes the inventory
    useEffect(() => {
        const onKey = (event: KeyboardEvent) => {
            if (event.key === "Escape") navigate("/")
        }
        window.addEventListener("keydown", onKey)
        return () => window.removeEventListener("keydown", onKey)
    }, [navigate])

    const flip = tooltip ? tooltip.x > window.innerWidth * 0.7 : false

    return (
        <div className="inventory-screen" onClick={(event) => event.target === event.currentTarget && navigate("/")}>
            <img className="inventory-screen__world" src={background} alt="" />

            <section className="chest" aria-labelledby="chest-title">
                <h1 id="chest-title" className="chest__title">
                    Unterseiten
                </h1>
                <div className="chest__slots">
                    {slotContents.map((item, i) => (
                        <Slot key={i} item={item} onShowTooltip={setTooltip} />
                    ))}
                </div>
            </section>

            {tooltip && (
                <div
                    className={`tooltip mc-text${flip ? " tooltip--flipped" : ""}`}
                    style={{ "--x": `${tooltip.x}px`, "--y": `${tooltip.y}px` } as CSSProperties}
                    aria-hidden="true"
                >
                    {tooltip.text}
                </div>
            )}
        </div>
    )
}

export default Subsites
