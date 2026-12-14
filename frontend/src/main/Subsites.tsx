import "./Subsites.css"
import { useEffect, useState, type CSSProperties, type FocusEvent, type MouseEvent } from "react"
import { useNavigate } from "react-router"
import background from "../assets/backgrounds/winter.webp"
import { chestSlots, columns, rows, type ChestItem } from "./chestItems"

type Tooltip = { item: ChestItem; x: number; y: number }

type SlotProps = {
    item?: ChestItem
    onShowTooltip: (tooltip: Tooltip | null) => void
}

/* Echte Items (mit link) sind Buttons, alles andere ein div ohne Tab-Stopp. */
function Slot({ item, onShowTooltip }: SlotProps) {
    const navigate = useNavigate()
    const hasTooltip = item?.name !== undefined

    const showAtMouse = (event: MouseEvent) => {
        onShowTooltip(item && hasTooltip ? { item, x: event.clientX, y: event.clientY } : null)
    }

    // With the keyboard there is no cursor, so pretend it sits in the slot's centre.
    const showAtSlot = (event: FocusEvent<HTMLButtonElement>) => {
        if (!item || !hasTooltip) return onShowTooltip(null)
        const rect = event.currentTarget.getBoundingClientRect()
        onShowTooltip({ item, x: rect.left + rect.width / 2, y: rect.top + rect.height / 2 })
    }

    const icon = item && <img className="slot__item" src={item.icon} alt="" />

    if (!item?.link) {
        return (
            <div className="slot" onMouseMove={showAtMouse} onMouseLeave={() => onShowTooltip(null)}>
                {icon}
            </div>
        )
    }

    const link = item.link
    return (
        <button
            className="slot slot--link"
            aria-label={item.name || link}
            onClick={() => navigate(link.startsWith("/") ? link : `/${link}`)}
            onMouseMove={showAtMouse}
            onMouseLeave={() => onShowTooltip(null)}
            onFocus={showAtSlot}
            onBlur={() => onShowTooltip(null)}
        >
            {icon}
        </button>
    )
}

function Subsites() {
    const navigate = useNavigate()
    const [tooltip, setTooltip] = useState<Tooltip | null>(null)

    // Esc schließt das Inventar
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

            <section className="chest" aria-labelledby="chest-title" style={{ "--columns": columns } as CSSProperties}>
                <h1 id="chest-title" className="chest__title">
                    Unterseiten
                </h1>
                <div className="chest__slots">
                    {Array.from({ length: rows * columns }, (_, i) => (
                        <Slot key={i} item={chestSlots.get(i)} onShowTooltip={setTooltip} />
                    ))}
                </div>
            </section>

            {tooltip && (
                <div
                    className={`tooltip${flip ? " tooltip--flipped" : ""}${tooltip.item.italic ? " tooltip--italic" : ""}`}
                    style={
                        {
                            "--x": `${tooltip.x}px`,
                            "--y": `${tooltip.y}px`,
                            "--tooltip-color": tooltip.item.color,
                        } as CSSProperties
                    }
                    aria-hidden="true"
                >
                    <span className="tooltip__text">{tooltip.item.name}</span>
                </div>
            )}
        </div>
    )
}

export default Subsites
