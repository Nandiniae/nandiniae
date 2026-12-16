import { useEffect, useState, type CSSProperties, type ReactNode } from "react"
import { MC_COLORS, parseMcText, shadowOf } from "./mcFormat"

/* Text mit §-Codes, Zeilenumbrüche bleiben erhalten (Details in mcFormat.ts) */

const OBFUSCATION_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789#$%&?"

function scramble(text: string) {
    return text.replace(/\S/g, () => OBFUSCATION_CHARS[Math.floor(Math.random() * OBFUSCATION_CHARS.length)])
}

/* bekommt key={text}, damit neuer Text auch neu verschleiert wird */
function Obfuscated({ text }: { text: string }) {
    const [shown, setShown] = useState(() => scramble(text))
    useEffect(() => {
        if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return
        const timer = window.setInterval(() => setShown(scramble(text)), 60)
        return () => window.clearInterval(timer)
    }, [text])
    return <span aria-hidden="true">{shown}</span>
}

type McTextProps = {
    text: string
    /** Farbe ohne §-Code, als Hex */
    color?: string
    className?: string
}

export function McText({ text, color = MC_COLORS.f, className }: McTextProps) {
    const segments = parseMcText(text, color)
    return (
        <span className={className}>
            {segments.map(({ text, style }, i) => {
                const css: CSSProperties = {
                    color: style.color,
                    textShadow: `var(--px) var(--px) 0 ${shadowOf(style.color)}`,
                    fontWeight: style.bold ? 700 : undefined,
                    fontStyle: style.italic ? "italic" : undefined,
                    textDecoration:
                        [style.underline && "underline", style.strikethrough && "line-through"]
                            .filter(Boolean)
                            .join(" ") || undefined,
                }
                const lines = text.split("\n")
                const content: ReactNode[] = lines.flatMap((line, j) => [
                    j > 0 ? <br key={`br${j}`} /> : null,
                    style.obfuscated ? <Obfuscated key={`${j}:${line}`} text={line} /> : line,
                ])
                return (
                    <span key={i} style={css}>
                        {content}
                    </span>
                )
            })}
        </span>
    )
}
