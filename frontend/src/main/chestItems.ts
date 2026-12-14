/*
 * Inhalt der Unterseiten-Kiste.
 * Mit link: echtes Item (klickbar, per Tab erreichbar). Ohne link: Deko.
 * name: Tooltip-Text, "" = leerer Tooltip, weglassen = kein Tooltip.
 * Spätere Einträge überschreiben frühere im selben Slot.
 */
import back from "../assets/items/back.png"
import bell from "../assets/items/bell.png"
import cake from "../assets/items/cake.png"
import purple from "../assets/items/purple.png"

export const rows = 5
export const columns = 9

export const mcColor = {
    black: "#000000",
    darkBlue: "#0000aa",
    darkGreen: "#00aa00",
    darkAqua: "#00aaaa",
    darkRed: "#aa0000",
    darkPurple: "#aa00aa",
    gold: "#ffaa00",
    gray: "#aaaaaa",
    darkGray: "#555555",
    blue: "#5555ff",
    green: "#55ff55",
    aqua: "#55ffff",
    red: "#ff5555",
    lightPurple: "#ff55ff",
    yellow: "#ffff55",
    white: "#ffffff",
}

export type ChestItem = {
    icon: string
    link?: string
    name?: string
    color?: string
    italic?: boolean
}

type Placed = ChestItem & { row: number; column: number }

export function fillRow(row: number, item: ChestItem, from = 1, to = columns): Placed[] {
    return Array.from({ length: to - from + 1 }, (_, i) => ({ ...item, row, column: from + i }))
}

export function fillColumn(column: number, item: ChestItem, from = 1, to = rows): Placed[] {
    return Array.from({ length: to - from + 1 }, (_, i) => ({ ...item, row: from + i, column }))
}

const purplePane: ChestItem = { icon: purple, name: "" }

const placed: Placed[] = [
    ...fillRow(1, purplePane),
    ...fillRow(rows, purplePane),
    ...fillColumn(1, purplePane),
    ...fillColumn(columns, purplePane),
    { icon: bell, link: "wol", name: "Wake on Lan", row: 3, column: 4 },
    { icon: cake, link: "birthday-2026", name: "Geburtstag 2026", color: mcColor.darkPurple, row: 3, column: 6 },
    { icon: back, link: "/", name: "Zurück", color: mcColor.darkRed, row: rows, column: 1 },
]

/* Slot-Index (0 = oben links) → Item. Alles außerhalb der Kiste wird ignoriert. */
export const chestSlots = new Map(
    placed
        .filter(({ row, column }) => row >= 1 && row <= rows && column >= 1 && column <= columns)
        // ...item consolidates item in one; [(1),(2)] (1) Verwandelt row, collumn in index. [] wird zu tuple, liste an tuple = Map
        .map(({ row, column, ...item }) => [(row - 1) * columns + column - 1, item] as const)
)
