/*
 * Minecraft-Formatierung mit §-Codes:
 * §0–§f Farben, §k verschleiert, §l fett, §m durchgestrichen, §n unterstrichen, §o kursiv, §r zurücksetzen.
 * Wie im Spiel setzt ein Farbcode die Formatierung zurück.
 */

export const MC_COLORS: Record<string, string> = {
    "0": "#000000",
    "1": "#0000aa",
    "2": "#00aa00",
    "3": "#00aaaa",
    "4": "#aa0000",
    "5": "#aa00aa",
    "6": "#ffaa00",
    "7": "#aaaaaa",
    "8": "#555555",
    "9": "#5555ff",
    a: "#55ff55",
    b: "#55ffff",
    c: "#ff5555",
    d: "#ff55ff",
    e: "#ffff55",
    f: "#ffffff",
}

type Style = {
    color: string
    obfuscated: boolean
    bold: boolean
    strikethrough: boolean
    underline: boolean
    italic: boolean
}

type Segment = { text: string; style: Style }

const plain = (color: string): Style => ({
    color,
    obfuscated: false,
    bold: false,
    strikethrough: false,
    underline: false,
    italic: false,
})

export function parseMcText(text: string, defaultColor: string): Segment[] {
    const segments: Segment[] = []
    let style = plain(defaultColor)
    let buffer = ""
    const flush = () => {
        if (buffer) segments.push({ text: buffer, style })
        buffer = ""
    }
    for (let i = 0; i < text.length; i++) {
        const code = text[i] === "§" ? text[i + 1]?.toLowerCase() : undefined
        if (code === undefined) {
            buffer += text[i]
            continue
        }
        flush()
        i++
        if (code in MC_COLORS) style = plain(MC_COLORS[code])
        else if (code === "r") style = plain(defaultColor)
        else if (code === "k") style = { ...style, obfuscated: true }
        else if (code === "l") style = { ...style, bold: true }
        else if (code === "m") style = { ...style, strikethrough: true }
        else if (code === "n") style = { ...style, underline: true }
        else if (code === "o") style = { ...style, italic: true }
        // unbekannte Codes verschluckt das Spiel ebenfalls
    }
    flush()
    return segments
}

/* Text ohne §-Codes, z. B. für aria-label und Fenstertitel */
export function stripMcCodes(text: string): string {
    return text.replace(/§./gs, "")
}

/* Der Schatten ist im Spiel die Textfarbe mit einem Viertel der Helligkeit */
export function shadowOf(hex: string): string {
    const n = parseInt(hex.slice(1), 16)
    const quarter = (shift: number) => ((n >> shift) & 0xff) >> 2
    return `rgb(${quarter(16)} ${quarter(8)} ${quarter(0)})`
}
