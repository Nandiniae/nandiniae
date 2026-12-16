import {
    useLayoutEffect,
    useRef,
    useState,
    type CSSProperties,
    type InputHTMLAttributes,
    type ReactNode,
    type TextareaHTMLAttributes,
} from "react"
import { useNavigate } from "react-router"
import cancelIcon from "../assets/icons/cancle.png"
import closedEyeIcon from "../assets/icons/closed_eye.png"
import openEyeIcon from "../assets/icons/open_eye.png"
import plusIcon from "../assets/icons/plus.png"
import { HEAD_PRESETS, toIconData } from "./eventData"

/* Verschwommene Welt hinter einem Menü */
export function McScreen({ background, className, children }: { background: string; className?: string; children: ReactNode }) {
    return (
        <div className={`mc-screen${className ? ` ${className}` : ""}`}>
            <img className="mc-screen__world" src={background} alt="" />
            {children}
        </div>
    )
}

export function BackArrow({ to, onClick, label }: { to?: string; onClick?: () => void; label: string }) {
    const navigate = useNavigate()
    return <button className="mc-back-arrow" aria-label={label} onClick={onClick ?? (() => to && navigate(to))} />
}

const supportsFieldSizing = typeof CSS !== "undefined" && CSS.supports("field-sizing", "content")

/* Textarea, die mit dem Inhalt wächst */
export function AutoTextarea(props: TextareaHTMLAttributes<HTMLTextAreaElement>) {
    const ref = useRef<HTMLTextAreaElement>(null)
    useLayoutEffect(() => {
        const el = ref.current
        if (!el || supportsFieldSizing) return
        el.style.height = "auto"
        el.style.height = `${el.scrollHeight + 2}px`
    }, [props.value])
    return <textarea ref={ref} rows={1} {...props} className={`mc-field ${props.className ?? ""}`} />
}

type PassphraseFieldProps = Omit<InputHTMLAttributes<HTMLInputElement>, "type"> & {
    /** weitere Buttons rechts neben dem Auge */
    children?: ReactNode
}

/* Passphrase als Pixelpunkte, mit Augen-Button zum Aufdecken */
export function PassphraseField({ children, className, ...props }: PassphraseFieldProps) {
    const [visible, setVisible] = useState(false)
    const label = visible ? "Passphrase verstecken" : "Passphrase anzeigen"
    return (
        <div className="mc-passphrase">
            <input
                {...props}
                type={visible ? "text" : "password"}
                className={`mc-field${className ? ` ${className}` : ""}`}
                spellCheck={false}
                autoCapitalize="none"
                autoCorrect="off"
            />
            <button
                type="button"
                className="mc-button mc-button--square"
                aria-label={label}
                aria-pressed={visible}
                title={label}
                onClick={() => setVisible((v) => !v)}
            >
                <img src={visible ? openEyeIcon : closedEyeIcon} alt="" />
            </button>
            {children}
        </div>
    )
}

type IconPickerProps = {
    /** aktuelles Bild (URL oder Data-URL) */
    current: string
    /** neues Icon als Data-URL, null = entfernen */
    onChange: (icon: string | null, previewUrl: string) => void
    fallback: string
    /** Köpfe aus assets/heads anbieten */
    presets?: boolean
    maxSize?: number
    disabled?: boolean
    size?: number
}

/* Aktuelles Icon, Vorlagen zum Anklicken, Hochladen und Entfernen */
export function IconPicker({ current, onChange, fallback, presets = true, maxSize = 64, disabled, size = 16 }: IconPickerProps) {
    const fileRef = useRef<HTMLInputElement>(null)

    const pick = async (source: File | string) => {
        const data = await toIconData(source, maxSize)
        onChange(data, data)
    }

    return (
        <div className="icon-picker">
            <img
                className="icon-picker__current"
                src={current}
                alt="Aktuelles Icon"
                style={{ width: `calc(var(--px) * ${size})`, height: `calc(var(--px) * ${size})` }}
            />
            {presets &&
                HEAD_PRESETS.map((head) => (
                    <button
                        key={head.url}
                        type="button"
                        className="mc-icon-button icon-picker__preset"
                        style={{ "--icon-w": 12, "--icon-h": 12 } as CSSProperties}
                        data-tip={head.name}
                        aria-label={`Icon ${head.name}`}
                        disabled={disabled}
                        onClick={() => pick(head.url)}
                    >
                        <img src={head.url} alt="" />
                    </button>
                ))}
            <button
                type="button"
                className="mc-icon-button"
                data-tip="Eigenes Bild hochladen"
                aria-label="Eigenes Bild hochladen"
                disabled={disabled}
                onClick={() => fileRef.current?.click()}
            >
                <img src={plusIcon} alt="" />
            </button>
            <button
                type="button"
                className="mc-icon-button"
                data-tip="Icon entfernen"
                aria-label="Icon entfernen"
                disabled={disabled || current === fallback}
                onClick={() => onChange(null, fallback)}
            >
                <img src={cancelIcon} alt="" style={{ "--icon-h": 7 } as CSSProperties} />
            </button>
            <input
                ref={fileRef}
                type="file"
                accept="image/png,image/jpeg,image/webp,image/gif"
                hidden
                onChange={(event) => {
                    const file = event.target.files?.[0]
                    if (file) pick(file)
                    event.target.value = ""
                }}
            />
        </div>
    )
}
