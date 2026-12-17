import "./TabList.css"
import { useEffect, useId, useState, type CSSProperties, type ReactNode } from "react"
import type { DietaryPrefs, GuestResponse, InvitationRequest, Reply } from "../api/generated/model"
import cancelIcon from "../assets/icons/cancle.png"
import checkIcon from "../assets/icons/checkmark.png"
import editIcon from "../assets/icons/edit.png"
import plusIcon from "../assets/icons/plus.png"
import { AutoTextarea, BackArrow, IconPicker, McScreen, PassphraseField } from "./common"
import { TABLIST_BACKGROUND } from "./config"
import {
    DIET_OPTIONS,
    dietOption,
    formatDate,
    guestIconUrl,
    inviteLink,
    NO_REPLY,
    randomPassphrase,
    REPLY_OPTIONS,
    replyOption,
    unknownPlayer,
    type RowChanges,
    type TabEvent,
    type TabRow,
} from "./eventData"
import { MC_COLORS } from "./mcFormat"
import { McSelect, type McOption } from "./McSelect"
import { McText } from "./McText"

/** Eine neue Einladung samt dem, was die Tabliste bis zum Neuladen anzeigt */
export type PendingInvite = { request: InvitationRequest; name: string; iconUrl: string }

type TabListProps = {
    event: TabEvent
    /** Host oder Admin: darf alle Zeilen bearbeiten und Gäste einladen */
    canManage: boolean
    isAdmin: boolean
    /** alle Gäste für das Einladen-Menü (nur für canManage) */
    guests?: GuestResponse[]
    onSaveRow: (row: TabRow, changes: RowChanges) => Promise<void>
    onRemoveRow?: (row: TabRow) => Promise<void>
    onInvite: (invites: PendingInvite[]) => Promise<void>
    /** Hinweis über den Einladungslinks neuer Gäste */
    linksNote?: string
    /** Button oben rechts */
    corner?: ReactNode
    onBack: () => void
    backLabel: string
    /** Fehler beim Speichern, die nicht zu einer Zeile gehören */
    notice?: ReactNode
    /** true, solange eine Zeile oder eine Einladung ungespeicherte Änderungen hat */
    onDirtyChange?: (dirty: boolean) => void
}

// ---------- kleine Bausteine ----------

function Ping({ reply }: { reply: Reply | null }) {
    const option = replyOption(reply)
    return (
        <span className="tab-row__ping" data-tip={option?.label ?? NO_REPLY.label}>
            <img src={option?.icon ?? NO_REPLY.icon} alt={option?.label ?? NO_REPLY.label} />
        </span>
    )
}

function DietPicker({ value, onChange, disabled }: { value: DietaryPrefs | null; onChange: (v: DietaryPrefs | null) => void; disabled?: boolean }) {
    return (
        <div className="tab-edit__choices" role="group" aria-label="Essen">
            {DIET_OPTIONS.map((option) => (
                <button
                    key={option.value}
                    type="button"
                    className="tab-tag"
                    aria-pressed={value === option.value}
                    disabled={disabled}
                    onClick={() => onChange(value === option.value ? null : option.value)}
                >
                    [{option.tag}]
                </button>
            ))}
        </div>
    )
}

function ReplyPicker({ value, onChange, disabled }: { value: Reply | null; onChange: (v: Reply | null) => void; disabled?: boolean }) {
    return (
        <div className="tab-edit__choices" role="group" aria-label="Antwort">
            {REPLY_OPTIONS.map((option) => (
                <button
                    key={option.value}
                    type="button"
                    className="tab-ping-choice"
                    aria-pressed={value === option.value}
                    aria-label={option.label}
                    data-tip={option.label}
                    disabled={disabled}
                    onClick={() => onChange(value === option.value ? null : option.value)}
                >
                    <img src={option.icon} alt="" />
                </button>
            ))}
        </div>
    )
}

function HostToggle({ value, onChange }: { value: boolean; onChange: (v: boolean) => void }) {
    return (
        <button
            type="button"
            className="tab-tag tab-tag--host"
            aria-pressed={value}
            data-tip="Hosts sehen und bearbeiten alles an diesem Event und können Gäste einladen"
            onClick={() => onChange(!value)}
        >
            [Host]
        </button>
    )
}

function Field({ label, children }: { label: string; children: (id: string) => ReactNode }) {
    const id = useId()
    return (
        <div className="tab-edit__field">
            <label className="mc-label" htmlFor={id}>
                {label}
            </label>
            {children(id)}
        </div>
    )
}

function CopyButton({ text }: { text: string }) {
    const [copied, setCopied] = useState(false)
    useEffect(() => {
        if (!copied) return
        const timer = window.setTimeout(() => setCopied(false), 1500)
        return () => window.clearTimeout(timer)
    }, [copied])
    return (
        <button
            type="button"
            className="mc-button mc-button--small mc-text"
            // ohne HTTPS gibt es keine Zwischenablage: dann bleibt Markieren und Kopieren von Hand
            disabled={!navigator.clipboard}
            onClick={() => navigator.clipboard.writeText(text).then(() => setCopied(true))}
        >
            {copied ? "Kopiert" : "Kopieren"}
        </button>
    )
}

/* Einladungslink, versteckt wie eine Passphrase, weil er sie enthält */
function LinkField({ label, url }: { label: string; url: string }) {
    return (
        <Field label={label}>
            {(id) => (
                <PassphraseField id={id} value={url} readOnly autoComplete="off" onFocus={(e) => e.target.select()}>
                    <CopyButton text={url} />
                </PassphraseField>
            )}
        </Field>
    )
}

// ---------- eine Zeile ----------

type RowProps = {
    row: TabRow
    editable: boolean
    editing: boolean
    onEdit: (editing: boolean) => void
    profileEditable: boolean
    invitationEditable: boolean
    /** Hinweis, warum die Antwort gesperrt ist */
    lockedHint?: string
    isAdmin: boolean
    canRemove: boolean
    onSave: (changes: RowChanges) => Promise<void>
    onRemove?: () => Promise<void>
    onDirty: (dirty: boolean) => void
}

function TabRowItem({ row, editable, editing, onEdit, profileEditable, invitationEditable, lockedHint, isAdmin, canRemove, onSave, onRemove, onDirty }: RowProps) {
    const [name, setName] = useState(row.name)
    const [icon, setIcon] = useState<string | null | undefined>(undefined)
    const [iconUrl, setIconUrl] = useState(row.iconUrl)
    const [reply, setReply] = useState(row.reply)
    const [diet, setDiet] = useState(row.dietaryPrefs)
    const [freeText, setFreeText] = useState(row.freeText ?? "")
    const [isHost, setIsHost] = useState(row.isHost)
    const [busy, setBusy] = useState(false)
    const [error, setError] = useState<string | null>(null)

    const start = () => {
        setName(row.name)
        setIcon(undefined)
        setIconUrl(row.iconUrl)
        setReply(row.reply)
        setDiet(row.dietaryPrefs)
        setFreeText(row.freeText ?? "")
        setIsHost(row.isHost)
        setError(null)
        onEdit(true)
    }

    const collectChanges = () => {
        const changes: RowChanges = {}
        if (profileEditable && name.trim() !== row.name) changes.name = name.trim()
        if (profileEditable && icon !== undefined) Object.assign(changes, { icon, iconUrl })
        if (invitationEditable) {
            if (reply !== row.reply) changes.reply = reply
            if (diet !== row.dietaryPrefs) changes.dietaryPrefs = diet
            const text = freeText.trim() || null
            if (text !== (row.freeText ?? null)) changes.freeText = text
        }
        if (isAdmin && isHost !== row.isHost) changes.isHost = isHost
        return changes
    }

    const dirty = editing && Object.keys(collectChanges()).length > 0
    useEffect(() => {
        onDirty(dirty)
        return () => onDirty(false)
        // onDirty ist bei jedem Rendern neu, gemeldet wird nur der Wechsel
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [dirty])

    const save = async () => {
        const changes = collectChanges()
        if (profileEditable && !name.trim()) return setError("Der Name darf nicht leer sein.")
        if (Object.keys(changes).length === 0) return onEdit(false)
        setBusy(true)
        setError(null)
        try {
            await onSave(changes)
            onEdit(false)
        } catch (e) {
            setError(e instanceof Error && e.message ? e.message : "Speichern hat nicht geklappt.")
        } finally {
            setBusy(false)
        }
    }

    const remove = async () => {
        if (!onRemove) return
        setBusy(true)
        try {
            await onRemove()
        } catch (e) {
            setError(e instanceof Error && e.message ? e.message : "Ausladen hat nicht geklappt.")
            setBusy(false)
        }
    }

    const diet_ = dietOption(editing ? diet : row.dietaryPrefs)
    const shownHost = editing ? isHost : row.isHost
    const shownName = editing && profileEditable ? name.trim() || row.name : row.name

    return (
        <li className={`tab-row${editing ? " tab-row--editing" : ""}${row.isMe ? " tab-row--me" : ""}`}>
            <div className="tab-row__line">
                <img className="tab-row__head" src={editing ? iconUrl : row.iconUrl} alt="" />
                <span className="tab-row__name">
                    {shownHost ? (
                        <span className="tab-row__host">Host | {shownName}</span>
                    ) : (
                        <span>{shownName}</span>
                    )}
                    {diet_ && <span className="tab-row__diet"> [{diet_.tag}]</span>}
                </span>
                {editable && (
                    <span className="tab-row__actions">
                        {editing ? (
                            <>
                                <button
                                    type="button"
                                    className="mc-icon-button"
                                    style={{ "--icon-w": 9 } as CSSProperties}
                                    aria-label="Speichern"
                                    data-tip="Speichern"
                                    disabled={busy}
                                    onClick={save}
                                >
                                    <img src={checkIcon} alt="" />
                                </button>
                                <button
                                    type="button"
                                    className="mc-icon-button"
                                    style={{ "--icon-h": 7 } as CSSProperties}
                                    aria-label="Abbrechen"
                                    data-tip="Abbrechen"
                                    disabled={busy}
                                    onClick={() => onEdit(false)}
                                >
                                    <img src={cancelIcon} alt="" />
                                </button>
                            </>
                        ) : (
                            <button
                                type="button"
                                className={`mc-icon-button tab-row__edit${row.isMe ? " tab-row__edit--own" : ""}`}
                                aria-label={row.isMe ? "Deine Antwort bearbeiten" : `${row.name} bearbeiten`}
                                data-tip={row.isMe ? "Bearbeiten" : `${row.name} bearbeiten`}
                                onClick={start}
                            >
                                <img src={editIcon} alt="" />
                            </button>
                        )}
                    </span>
                )}
                <Ping reply={editing ? reply : row.reply} />
            </div>
            {!editing && row.freeText && <p className="tab-row__note">{row.freeText}</p>}

            {editing && (
                <div
                    className="tab-edit"
                    onKeyDown={(event) => {
                        if (event.key === "Escape") {
                            event.stopPropagation()
                            onEdit(false)
                        }
                    }}
                >
                    {profileEditable && (
                        <>
                            <div className="tab-edit__field">
                                <span className="mc-label">Icon</span>
                                <IconPicker
                                    current={iconUrl}
                                    fallback={unknownPlayer}
                                    onChange={(data, url) => {
                                        setIcon(data)
                                        setIconUrl(url)
                                    }}
                                />
                            </div>
                            <Field label="Name">
                                {(id) => (
                                    <input
                                        id={id}
                                        className="mc-field"
                                        value={name}
                                        maxLength={40}
                                        autoFocus
                                        onChange={(e) => setName(e.target.value)}
                                        onKeyDown={(e) => e.key === "Enter" && save()}
                                    />
                                )}
                            </Field>
                        </>
                    )}
                    <div className="tab-edit__pair">
                        <div className="tab-edit__field">
                            <span className="mc-label">Antwort</span>
                            <ReplyPicker value={reply} onChange={setReply} disabled={!invitationEditable} />
                        </div>
                        <div className="tab-edit__field">
                            <span className="mc-label">Essen</span>
                            <DietPicker value={diet} onChange={setDiet} disabled={!invitationEditable} />
                        </div>
                        {isAdmin && (
                            <div className="tab-edit__field">
                                <span className="mc-label">Rang</span>
                                <HostToggle value={isHost} onChange={setIsHost} />
                            </div>
                        )}
                    </div>
                    <AutoTextarea
                        aria-label="Anmerkung"
                        placeholder="Falls du noch etwas anmerken willst"
                        value={freeText}
                        maxLength={2000}
                        disabled={!invitationEditable}
                        onChange={(e) => setFreeText(e.target.value)}
                    />
                    {lockedHint && !invitationEditable && <p className="tab-edit__note mc-muted">{lockedHint}</p>}
                    {error && (
                        <p className="tab-edit__note mc-error" role="alert">
                            {error}
                        </p>
                    )}
                    {canRemove && onRemove && (
                        <button type="button" className="mc-button mc-button--small mc-text tab-edit__remove" disabled={busy} onClick={remove}>
                            Ausladen
                        </button>
                    )}
                </div>
            )}
        </li>
    )
}

// ---------- neue Einladungen ----------

type InviteDraft = {
    key: number
    /** "" = noch nichts gewählt, "new" = neuer Gast, Zahl = bestehender Gast */
    choice: "" | "new" | number
    name: string
    passphrase: string
    icon: string | null
    iconUrl: string
    isHost: boolean
}

let draftKey = 0
const emptyDraft = (): InviteDraft => ({
    key: ++draftKey,
    choice: "",
    name: "",
    passphrase: randomPassphrase(),
    icon: null,
    iconUrl: unknownPlayer,
    isHost: false,
})

function draftProblem(draft: InviteDraft): string | null {
    if (draft.choice === "") return "Wähl für jede Zeile einen Gast aus."
    if (draft.choice === "new" && !draft.name.trim()) return "Neue Gäste brauchen einen Namen."
    if (draft.choice === "new" && draft.passphrase.length < 16) return "Passphrasen brauchen mindestens 16 Zeichen."
    return null
}

type InviteRowsProps = {
    guests: GuestResponse[]
    invitedIds: Set<number>
    isAdmin: boolean
    onInvite: (invites: PendingInvite[]) => Promise<void>
    linksNote?: string
    onDirty: (dirty: boolean) => void
}

function InviteRows({ guests, invitedIds, isAdmin, onInvite, linksNote, onDirty }: InviteRowsProps) {
    const [drafts, setDrafts] = useState<InviteDraft[]>([])
    const dirty = drafts.length > 0
    useEffect(() => {
        onDirty(dirty)
        return () => onDirty(false)
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [dirty])
    /** Links der zuletzt eingeladenen neuen Gäste; die Passphrasen gibt es nur jetzt */
    const [links, setLinks] = useState<{ name: string; url: string }[]>([])
    const [busy, setBusy] = useState(false)
    const [error, setError] = useState<string | null>(null)

    const update = (key: number, patch: Partial<InviteDraft>) =>
        setDrafts((all) => all.map((draft) => (draft.key === key ? { ...draft, ...patch } : draft)))

    const submit = async () => {
        const problem = drafts.map(draftProblem).find(Boolean)
        if (problem) return setError(problem)
        const invites: PendingInvite[] = drafts.map((draft) => {
            if (draft.choice === "new") {
                return {
                    request: {
                        guest: { name: draft.name.trim(), passphrase: draft.passphrase, icon: draft.icon },
                        is_host: draft.isHost,
                    },
                    name: draft.name.trim(),
                    iconUrl: draft.iconUrl,
                }
            }
            const guest = guests.find((g) => g.guest_id === draft.choice)!
            return { request: { guest: guest.guest_id, is_host: draft.isHost }, name: guest.name, iconUrl: guestIconUrl(guest) }
        })
        setBusy(true)
        setError(null)
        try {
            await onInvite(invites)
            setLinks(
                drafts
                    .filter((draft) => draft.choice === "new")
                    .map((draft) => ({ name: draft.name.trim(), url: inviteLink(draft.passphrase) })),
            )
            setDrafts([])
        } catch (e) {
            setError(e instanceof Error && e.message ? e.message : "Einladen hat nicht geklappt.")
        } finally {
            setBusy(false)
        }
    }

    return (
        <>
            {drafts.map((draft) => {
                const taken = new Set(drafts.filter((d) => d.key !== draft.key).map((d) => d.choice))
                const options: McOption[] = [
                    { value: "new", label: "Neuer Gast", icon: plusIcon },
                    ...guests
                        .filter((g) => !invitedIds.has(g.guest_id) && !taken.has(g.guest_id))
                        .map((g) => ({ value: String(g.guest_id), label: g.name, icon: guestIconUrl(g) })),
                ]
                const chosen = typeof draft.choice === "number" ? guests.find((g) => g.guest_id === draft.choice) : undefined
                return (
                    <li key={draft.key} className="tab-row tab-row--editing tab-row--invite">
                        <div className="tab-row__line">
                            <img className="tab-row__head" src={chosen ? guestIconUrl(chosen) : draft.iconUrl} alt="" />
                            <span className="tab-row__name">
                                {draft.isHost ? (
                                    <span className="tab-row__host">Host | {chosen?.name ?? (draft.name || "Neuer Gast")}</span>
                                ) : (
                                    <span className="mc-muted">{chosen?.name ?? (draft.name || "Neuer Gast")}</span>
                                )}
                            </span>
                            <span className="tab-row__actions">
                                <button
                                    type="button"
                                    className="mc-icon-button"
                                    style={{ "--icon-h": 7 } as CSSProperties}
                                    aria-label="Zeile entfernen"
                                    data-tip="Zeile entfernen"
                                    onClick={() => setDrafts((all) => all.filter((d) => d.key !== draft.key))}
                                >
                                    <img src={cancelIcon} alt="" />
                                </button>
                            </span>
                        </div>
                        <div className="tab-edit">
                            <Field label="Gast">
                                {(id) => (
                                    <McSelect
                                        id={id}
                                        autoFocus
                                        value={String(draft.choice)}
                                        options={options}
                                        placeholder="Gast auswählen…"
                                        onChange={(value) => update(draft.key, { choice: value === "new" ? value : Number(value) })}
                                    />
                                )}
                            </Field>
                            {draft.choice === "new" && (
                                <>
                                    <Field label="Name">
                                        {(id) => (
                                            <input
                                                id={id}
                                                className="mc-field"
                                                value={draft.name}
                                                maxLength={40}
                                                onChange={(e) => update(draft.key, { name: e.target.value })}
                                            />
                                        )}
                                    </Field>
                                    <Field label="Passphrase (mindestens 16 Zeichen)">
                                        {(id) => (
                                            <PassphraseField
                                                id={id}
                                                value={draft.passphrase}
                                                autoComplete="new-password"
                                                onChange={(e) => update(draft.key, { passphrase: e.target.value })}
                                            >
                                                <button
                                                    type="button"
                                                    className="mc-button mc-button--small mc-text"
                                                    title="Neue zufällige Passphrase"
                                                    onClick={() => update(draft.key, { passphrase: randomPassphrase() })}
                                                >
                                                    Würfeln
                                                </button>
                                            </PassphraseField>
                                        )}
                                    </Field>
                                    <div className="tab-edit__field">
                                        <span className="mc-label">Icon</span>
                                        <IconPicker
                                            current={draft.iconUrl}
                                            fallback={unknownPlayer}
                                            onChange={(data, url) => update(draft.key, { icon: data, iconUrl: url })}
                                        />
                                    </div>
                                </>
                            )}
                            {isAdmin && (
                                <div className="tab-edit__field">
                                    <span className="mc-label">Rang</span>
                                    <HostToggle value={draft.isHost} onChange={(isHost) => update(draft.key, { isHost })} />
                                </div>
                            )}
                        </div>
                    </li>
                )
            })}

            <li className="tab-row tab-row--add">
                <div className="tab-row__line">
                    <button
                        type="button"
                        className="mc-icon-button"
                        aria-label="Gast einladen"
                        data-tip={drafts.length ? "Noch jemanden einladen" : "Gäste einladen"}
                        disabled={busy}
                        onClick={() => setDrafts((all) => [...all, emptyDraft()])}
                    >
                        <img src={plusIcon} alt="" />
                    </button>
                    {drafts.length > 0 && (
                        <span className="tab-row__actions tab-row__actions--start">
                            <button
                                type="button"
                                className="mc-icon-button"
                                style={{ "--icon-w": 9 } as CSSProperties}
                                aria-label={drafts.length === 1 ? "Einladung verschicken" : `${drafts.length} Einladungen verschicken`}
                                data-tip={drafts.length === 1 ? "Einladen" : `Alle ${drafts.length} einladen`}
                                disabled={busy}
                                onClick={submit}
                            >
                                <img src={checkIcon} alt="" />
                            </button>
                            <button
                                type="button"
                                className="mc-icon-button"
                                style={{ "--icon-h": 7 } as CSSProperties}
                                aria-label="Alle verwerfen"
                                data-tip="Alle verwerfen"
                                disabled={busy}
                                onClick={() => {
                                    setDrafts([])
                                    setError(null)
                                }}
                            >
                                <img src={cancelIcon} alt="" />
                            </button>
                        </span>
                    )}
                </div>
                {error && (
                    <p className="tab-edit__note mc-error" role="alert">
                        {error}
                    </p>
                )}
                {links.length > 0 && (
                    <div className="tab-edit tab-links">
                        <div className="tab-links__head">
                            <p className="tab-edit__note mc-muted">
                                {linksNote ?? "Einladungslinks der neuen Gäste. Die Passphrasen siehst du nur jetzt, kopier sie dir."}
                            </p>
                            <button
                                type="button"
                                className="mc-icon-button"
                                style={{ "--icon-h": 7 } as CSSProperties}
                                aria-label="Links ausblenden"
                                data-tip="Ausblenden"
                                onClick={() => setLinks([])}
                            >
                                <img src={cancelIcon} alt="" />
                            </button>
                        </div>
                        {links.map((link, i) => (
                            <LinkField key={`${i}-${link.url}`} label={link.name} url={link.url} />
                        ))}
                    </div>
                )}
            </li>
        </>
    )
}

// ---------- die ganze Liste ----------

export function TabList({ event, canManage, isAdmin, guests, onSaveRow, onRemoveRow, onInvite, linksNote, corner, onBack, backLabel, notice, onDirtyChange }: TabListProps) {
    const [editingKey, setEditingKey] = useState<string | null>(null)
    /** Zeilen und Einladungen mit ungespeicherten Änderungen */
    const [dirtyParts, setDirtyParts] = useState<ReadonlySet<string>>(new Set())
    const markDirty = (part: string) => (dirty: boolean) =>
        setDirtyParts((all) => {
            if (all.has(part) === dirty) return all
            const next = new Set(all)
            if (dirty) next.add(part)
            else next.delete(part)
            return next
        })
    const dirty = dirtyParts.size > 0
    useEffect(() => {
        onDirtyChange?.(dirty)
        return () => onDirtyChange?.(false)
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [dirty])
    const invitedIds = new Set(event.rows.flatMap((row) => (row.guestId === undefined ? [] : [row.guestId])))
    const hasFooterText = !!(event.location?.trim() || event.description?.trim())

    return (
        <McScreen background={TABLIST_BACKGROUND} className={`tab-screen${corner ? " tab-screen--corner" : ""}`}>
            <main className={`tab${editingKey !== null || canManage ? " tab--wide" : ""}`}>
                <h1 className="tab__header">
                    <span className="tab__invite">Du bist herzlich eingeladen zum </span>
                    <McText text={event.name} color={MC_COLORS.e} />
                </h1>

                <ul className="tab__rows" aria-label="Gäste">
                    {event.rows.map((row) => {
                        const editable = row.isMe || canManage
                        const invitationKnown = row.invitationId !== undefined || row.key.startsWith("draft")
                        const invitationEditable = invitationKnown && (canManage || event.repliesOpen)
                        return (
                            <TabRowItem
                                key={row.key}
                                row={row}
                                editable={editable}
                                editing={editingKey === row.key}
                                onEdit={(on) => setEditingKey(on ? row.key : null)}
                                profileEditable={row.canEditProfile}
                                invitationEditable={invitationEditable}
                                lockedHint="Das Event hat schon begonnen, Antworten sind geschlossen."
                                isAdmin={isAdmin}
                                canRemove={canManage && !row.isMe && (isAdmin || !row.isHost)}
                                onSave={(changes) => onSaveRow(row, changes)}
                                onRemove={onRemoveRow && (() => onRemoveRow(row))}
                                onDirty={markDirty(`row:${row.key}`)}
                            />
                        )
                    })}
                    {event.rows.length === 0 && (
                        <li className="tab-row tab-row--empty mc-muted">Noch niemand eingeladen.</li>
                    )}
                    {canManage && (
                        <InviteRows guests={guests ?? []} invitedIds={invitedIds} isAdmin={isAdmin} onInvite={onInvite} linksNote={linksNote} onDirty={markDirty("invite")} />
                    )}
                </ul>

                <footer className="tab__footer">
                    {event.location?.trim() && <McText text={event.location} className="tab__footer-line" />}
                    <McText text={formatDate(event.startsAt)} color={MC_COLORS["7"]} className="tab__footer-line" />
                    {event.description?.trim() && <McText text={event.description} className="tab__footer-line" />}
                    {!hasFooterText && (
                        <McText text="Schau dich doch auf dem Rest der Webseite um ^^" className="tab__footer-line" />
                    )}
                </footer>
                {notice}
            </main>

            {corner && <div className="tab-screen__corner">{corner}</div>}
            <BackArrow onClick={onBack} label={backLabel} />
        </McScreen>
    )
}
