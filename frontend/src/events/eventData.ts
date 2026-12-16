/*
 * Alles, was die Event-Seiten an Daten-Logik teilen:
 * Ping ↔ Antwort, Essens-Tags, Icon-URLs, Datumsformat und die Umwandlung der API-Antworten.
 */
import { isAxiosError } from "axios"
import type {
    DietaryPrefs as DietaryPrefsType,
    EventResponse,
    GuestEventResponse,
    GuestResponse,
    InvitationUpdateRequest,
    Reply as ReplyType,
} from "../api/generated/model"
import { DietaryPrefs, Reply } from "../api/generated/model"
import unknownEvent from "../assets/icons/unknown_event.png"
import unknownPlayer from "../assets/icons/unknown_player.webp"
import ping1 from "../assets/icons/ping_1.png"
import ping3 from "../assets/icons/ping_3.png"
import ping5 from "../assets/icons/ping_5.png"
import pingUnknown from "../assets/icons/ping_unknown.png"
import { EVENTS_PATH } from "./config"

const API_BASE = import.meta.env.VITE_API_URL ?? ""

// ---------- Antwort = Ping ----------

export type ReplyOption = { value: ReplyType; icon: string; label: string}

export const REPLY_OPTIONS: ReplyOption[] = [
    { value: Reply.ACCEPTED, icon: ping5, label: "Zugesagt"},
    { value: Reply.MAYBE, icon: ping3, label: "Vielleicht"},
    { value: Reply.DECLINED, icon: ping1, label: "Abgesagt"},
]

export function replyOption(reply: ReplyType | null | undefined): ReplyOption | undefined {
    return REPLY_OPTIONS.find((option) => option.value === reply)
}

export const NO_REPLY = { icon: pingUnknown, label: "Noch keine Antwort" }

// ---------- Essen = Clan-Tag ----------

export type DietOption = { value: DietaryPrefsType; tag: string}

export const DIET_OPTIONS: DietOption[] = [
    { value: DietaryPrefs.OMNIVORE, tag: "Omnivore"},
    { value: DietaryPrefs.VEGETARIAN, tag: "Veggie"},
    { value: DietaryPrefs.VEGAN, tag: "Vegan"},
]

export function dietOption(prefs: DietaryPrefsType | null | undefined): DietOption | undefined {
    return DIET_OPTIONS.find((option) => option.value === prefs)
}

// ---------- Icons ----------

export { unknownEvent, unknownPlayer }

export function guestIconUrl(guest: Pick<GuestResponse, "guest_id" | "icon_version">): string {
    return guest.icon_version == null
        ? unknownPlayer
        : `${API_BASE}/api/event/guest/${guest.guest_id}/icon?v=${guest.icon_version}`
}

export function eventIconUrl(event: { event_id: number; icon_version: number | null }): string {
    return event.icon_version == null
        ? unknownEvent
        : `${API_BASE}/api/event/${event.event_id}/icon?v=${event.icon_version}`
}

/* Köpfe aus src/assets/heads/ als Vorlagen für die Icon-Auswahl; neue Dateien erscheinen automatisch */
export const HEAD_PRESETS: { name: string; url: string }[] = Object.entries(
    import.meta.glob<string>("../assets/heads/*.{png,webp}", { eager: true, import: "default" }),
)
    .map(([path, url]) => ({ name: path.split("/").pop()!.replace(/\.\w+$/, ""), url }))
    .sort((a, b) => a.name.localeCompare(b.name))

/*
 * Lädt ein Bild (Datei oder URL) und gibt es als PNG-Data-URL zurück, höchstens maxSize Pixel groß.
 * Kleine Pixel-Art bleibt unverändert scharf, große Fotos werden verkleinert.
 */
export async function toIconData(source: File | string, maxSize = 64): Promise<string> {
    const url = typeof source === "string" ? source : URL.createObjectURL(source)
    try {
        const image = new Image()
        image.src = url
        await image.decode()
        const scale = Math.min(1, maxSize / Math.max(image.naturalWidth, image.naturalHeight))
        const canvas = document.createElement("canvas")
        canvas.width = Math.max(1, Math.round(image.naturalWidth * scale))
        canvas.height = Math.max(1, Math.round(image.naturalHeight * scale))
        const context = canvas.getContext("2d")!
        context.imageSmoothingEnabled = scale < 1
        context.imageSmoothingQuality = "high"
        context.drawImage(image, 0, 0, canvas.width, canvas.height)
        return canvas.toDataURL("image/png")
    } finally {
        if (typeof source !== "string") URL.revokeObjectURL(url)
    }
}

// ---------- Datum ----------

const dateFormat = new Intl.DateTimeFormat("de-DE", {
    weekday: "short",
    day: "numeric",
    month: "long",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
})

export function formatDate(iso: string): string {
    return `${dateFormat.format(new Date(iso))} Uhr`
}

/* ISO → Wert für <input type="datetime-local"> in lokaler Zeit */
export function toLocalInput(iso: string): string {
    const date = new Date(iso)
    const pad = (n: number) => String(n).padStart(2, "0")
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

// ---------- Passphrasen ----------

const WORDS = [
    "acker", "amboss", "angel", "axolotl", "bambus", "banner", "beere", "birke", "blitz", "bogen",
    "brot", "brunnen", "buch", "creeper", "diamant", "dorf", "drache", "eiche", "eimer", "eisen",
    "ender", "erz", "fackel", "falle", "feder", "fisch", "floss", "fuchs", "garten", "glas",
    "glocke", "gold", "granit", "hacke", "hase", "honig", "huegel", "insel", "kaktus", "kamin",
    "karotte", "kelp", "kerze", "kiste", "klee", "kohle", "kompass", "koralle", "kuchen", "kupfer",
    "lager", "laterne", "lava", "leiter", "lore", "magma", "melone", "moos", "muschel", "nebel",
    "netherit", "obsidian", "ozelot", "panda", "papagei", "pfeil", "pilz", "portal", "quarz", "rabe",
    "ranke", "redstone", "ruebe", "sand", "sattel", "schaf", "schild", "schnee", "schwamm", "seil",
    "smaragd", "spinne", "stern", "strand", "sumpf", "tanne", "teich", "truhe", "tuerme", "wal",
    "weizen", "werkbank", "wolf", "wolke", "wueste", "zaun", "ziege", "zucker", "zelt", "zwerg",
]

/*
 * Einladungslink: die Passphrase steht hinter dem #, das schickt der Browser nie an den Server
 * (also auch nicht in Server-Logs oder als Referer). Die Login-Seite liest sie und meldet direkt an.
 */
const LINK_KEY = "einladung"

export function inviteLink(passphrase: string): string {
    return `${window.location.origin}${EVENTS_PATH}#${LINK_KEY}=${encodeURIComponent(passphrase)}`
}

export function readInviteHash(hash: string): string | null {
    const value = new URLSearchParams(hash.replace(/^#/, "")).get(LINK_KEY)
    return value || null
}

/* Fünf zufällige Wörter, z. B. "fackel-kelp-panda-truhe-moos" (immer ≥ 16 Zeichen) */
export function randomPassphrase(): string {
    const picks = crypto.getRandomValues(new Uint32Array(5))
    return Array.from(picks, (n) => WORDS[n % WORDS.length]).join("-")
}

// ---------- Fehler ----------

export function errorStatus(error: unknown): number | undefined {
    return isAxiosError(error) ? error.response?.status : undefined
}

export function errorMessage(error: unknown, fallback: string): string {
    const status = errorStatus(error)
    if (status === 409) return "Diese Passphrase ist schon vergeben oder der Gast ist schon eingeladen."
    if (status === 403) return "Dafür fehlen dir die Rechte."
    if (status === 401) return "Du bist nicht mehr eingeloggt. Lade die Seite neu."
    if (status === 422) return "Etwas stimmt mit der Eingabe nicht. Prüf die Felder."
    return fallback
}

// ---------- Tabliste ----------

/* Eine Zeile der Tabliste, egal ob aus der vollen Sicht, der Gast-Sicht oder einem Entwurf */
export type TabRow = {
    key: string
    invitationId?: number
    guestId?: number
    name: string
    iconUrl: string
    reply: ReplyType | null
    dietaryPrefs: DietaryPrefsType | null
    /** nur bekannt für die eigene Zeile und für Hosts/Admin */
    freeText: string | null
    isHost: boolean
    isMe: boolean
    /** Name und Icon dürfen geändert werden (eigene Zeile, Admin, neuer Gast im Entwurf) */
    canEditProfile: boolean
}

export type TabEvent = {
    name: string
    startsAt: string
    location: string | null
    description: string | null
    repliesOpen: boolean
    rows: TabRow[]
}

/* Hosts zuerst, dann alphabetisch, wie Ränge in der Tabliste */
export function sortRows(rows: TabRow[]): TabRow[] {
    return [...rows].sort((a, b) => Number(b.isHost) - Number(a.isHost) || a.name.localeCompare(b.name, "de"))
}

export function toTabEvent(
    event: EventResponse | GuestEventResponse,
    me: { guestId: number | null; isAdmin: boolean },
): TabEvent {
    const base = {
        name: event.name,
        startsAt: event.starts_at,
        location: event.location,
        description: event.description,
        repliesOpen: event.replies_open,
    }
    if (event.view === "full") {
        return {
            ...base,
            rows: sortRows(
                event.invitations.map((inv) => {
                    const isMe = inv.guest.guest_id === me.guestId
                    return {
                        key: `inv-${inv.invitation_id}`,
                        invitationId: inv.invitation_id,
                        guestId: inv.guest.guest_id,
                        name: inv.guest.name,
                        iconUrl: guestIconUrl(inv.guest),
                        reply: inv.reply,
                        dietaryPrefs: inv.dietary_prefs,
                        freeText: inv.free_text,
                        isHost: inv.is_host,
                        isMe,
                        canEditProfile: isMe || me.isAdmin,
                    }
                }),
            ),
        }
    }
    const own = event.invitation
    return {
        ...base,
        rows: sortRows(
            event.invitations.map((inv) => {
                const isMe = inv.guest.guest_id === own.guest.guest_id
                return {
                    key: isMe ? `inv-${own.invitation_id}` : `guest-${inv.guest.guest_id}`,
                    invitationId: isMe ? own.invitation_id : undefined,
                    guestId: inv.guest.guest_id,
                    name: inv.guest.name,
                    iconUrl: guestIconUrl(inv.guest),
                    reply: isMe ? own.reply : inv.reply,
                    dietaryPrefs: isMe ? own.dietary_prefs : inv.dietary_prefs,
                    freeText: isMe ? own.free_text : null,
                    isHost: inv.is_host,
                    isMe,
                    canEditProfile: isMe,
                }
            }),
        ),
    }
}

/** Nur geänderte Felder einer Tablisten-Zeile; icon: Data-URL oder null (entfernen), iconUrl zum Anzeigen */
export type RowChanges = {
    name?: string
    icon?: string | null
    iconUrl?: string
    reply?: ReplyType | null
    dietaryPrefs?: DietaryPrefsType | null
    freeText?: string | null
    isHost?: boolean
}

export function profileChanges(changes: RowChanges): { name?: string; icon?: string | null } {
    return {
        ...(changes.name !== undefined && { name: changes.name }),
        ...(changes.icon !== undefined && { icon: changes.icon }),
    }
}

export function invitationChanges(changes: RowChanges): InvitationUpdateRequest {
    return {
        ...(changes.reply !== undefined && { reply: changes.reply }),
        ...(changes.dietaryPrefs !== undefined && { dietary_prefs: changes.dietaryPrefs }),
        ...(changes.freeText !== undefined && { free_text: changes.freeText }),
        ...(changes.isHost !== undefined && { is_host: changes.isHost }),
    }
}
