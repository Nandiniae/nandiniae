import "./EventEditor.css"
import { useQueryClient } from "@tanstack/react-query"
import { useState } from "react"
import { useNavigate, useParams } from "react-router"
import {
    createEvent,
    getGetEventQueryKey,
    getGetEventsQueryKey,
    getGetMyEventsQueryKey,
    updateEvent,
    useGetEvent,
    useGetGuests,
} from "../api/generated/events/events"
import type { EventResponse, EventUpdateRequest, InvitationRequest } from "../api/generated/model"
import { useAuth } from "../auth/authContext"
import { AutoTextarea, BackArrow, IconPicker, McScreen } from "./common"
import { EVENTS_BACKGROUND } from "./config"
import {
    errorMessage,
    errorStatus,
    eventIconUrl,
    invitationChanges,
    profileChanges,
    sortRows,
    toLocalInput,
    unknownEvent,
    type TabRow,
} from "./eventData"
import { useEscapeTo } from "./useEscapeTo"
import { useUnsavedChanges } from "./useUnsavedChanges"
import { McText } from "./McText"
import { TabList } from "./TabList"

type FormState = {
    name: string
    /** Wert des datetime-local-Felds, lokale Zeit */
    startsAt: string
    location: string
    description: string
    /** undefined = unverändert, null = entfernen, sonst Data-URL */
    icon: string | null | undefined
    iconUrl: string
}

type Draft = { row: TabRow; request: InvitationRequest }

const emptyForm = (): FormState => ({ name: "", startsAt: "", location: "", description: "", icon: undefined, iconUrl: unknownEvent })

function fromEvent(event: EventResponse): FormState {
    return {
        name: event.name,
        startsAt: toLocalInput(event.starts_at),
        location: event.location ?? "",
        description: event.description ?? "",
        icon: undefined,
        iconUrl: eventIconUrl(event),
    }
}

let draftCounter = 0

function Editor({ existing }: { existing?: EventResponse }) {
    const navigate = useNavigate()
    const queryClient = useQueryClient()
    const { isAdmin } = useAuth()
    const guests = useGetGuests(undefined, { query: { enabled: !existing } })

    const [step, setStep] = useState<"form" | "preview">("form")
    const [initial] = useState<FormState>(() => (existing ? fromEvent(existing) : emptyForm()))
    const [form, setForm] = useState<FormState>(initial)
    const [drafts, setDrafts] = useState<Draft[]>([])
    const [saving, setSaving] = useState(false)
    const [saveError, setSaveError] = useState<string | null>(null)
    /** offene Zeilen oder Einladungen in der Vorschau */
    const [previewDirty, setPreviewDirty] = useState(false)

    const formDirty =
        form.name !== initial.name ||
        form.startsAt !== initial.startsAt ||
        form.location !== initial.location ||
        form.description !== initial.description ||
        form.icon !== undefined
    const { dialog: leaveDialog, allowLeave } = useUnsavedChanges(formDirty || drafts.length > 0 || previewDirty)

    const leave = () => navigate(existing ? `/events/${existing.event_id}` : "/events")
    useEscapeTo(() => (step === "preview" ? setStep("form") : leave()))

    const set = <K extends keyof FormState>(key: K, value: FormState[K]) => setForm((f) => ({ ...f, [key]: value }))
    const startsAt = form.startsAt ? new Date(form.startsAt) : null
    const ready = !!form.name.trim() && !!startsAt && !Number.isNaN(startsAt.getTime())

    const save = async () => {
        if (!ready || !startsAt) return
        setSaving(true)
        setSaveError(null)
        const fields = {
            name: form.name.trim(),
            starts_at: startsAt.toISOString(),
            location: form.location.trim() || null,
            description: form.description.trim() || null,
        }
        try {
            let eventId: number
            if (existing) {
                const update: EventUpdateRequest = { ...fields, ...(form.icon !== undefined && { icon: form.icon }) }
                eventId = (await updateEvent(existing.event_id, update)).event_id
            } else {
                const created = await createEvent({
                    ...fields,
                    icon: form.icon ?? null,
                    invitations: drafts.map((draft) => draft.request),
                })
                eventId = created.event_id
            }
            await Promise.all([
                queryClient.invalidateQueries({ queryKey: getGetEventsQueryKey() }),
                queryClient.invalidateQueries({ queryKey: getGetMyEventsQueryKey() }),
                queryClient.invalidateQueries({ queryKey: getGetEventQueryKey(eventId) }),
            ])
            allowLeave()
            navigate(`/events/${eventId}`, { replace: true })
        } catch (error) {
            setSaveError(errorMessage(error, "Speichern hat nicht geklappt. Versuch es noch einmal."))
            setSaving(false)
        }
    }

    // Vorschau nur beim Anlegen; beim Bearbeiten speichert „Fertig“ direkt
    if (step === "preview" && startsAt && !existing) {
        const updateDraft = (key: string, change: (draft: Draft) => Draft) =>
            setDrafts((all) => all.map((draft) => (draft.row.key === key ? change(draft) : draft)))

        return (
            <>
            <TabList
                onDirtyChange={setPreviewDirty}
                event={{
                    repliesOpen: true,
                    rows: sortRows(drafts.map((draft) => draft.row)),
                    name: form.name.trim(),
                    startsAt: startsAt.toISOString(),
                    location: form.location.trim() || null,
                    description: form.description.trim() || null,
                }}
                canManage
                isAdmin={isAdmin}
                guests={guests.data}
                linksNote="Einladungslinks der neuen Gäste. Sie gelten, sobald du auf „Fertig“ klickst. Die Passphrasen siehst du nur jetzt."
                onSaveRow={async (row, changes) => {
                    const profile = profileChanges(changes)
                    const invitation = invitationChanges(changes)
                    updateDraft(row.key, ({ row, request }) => ({
                        row: {
                            ...row,
                            ...(changes.name !== undefined && { name: changes.name }),
                            ...(changes.iconUrl !== undefined && { iconUrl: changes.iconUrl }),
                            ...(changes.reply !== undefined && { reply: changes.reply }),
                            ...(changes.dietaryPrefs !== undefined && { dietaryPrefs: changes.dietaryPrefs }),
                            ...(changes.freeText !== undefined && { freeText: changes.freeText }),
                            ...(changes.isHost !== undefined && { isHost: changes.isHost }),
                        },
                        request: {
                            ...request,
                            ...invitation,
                            is_host: invitation.is_host ?? request.is_host,
                            guest: typeof request.guest === "number" ? request.guest : { ...request.guest, ...profile },
                        },
                    }))
                }}
                onRemoveRow={async (row) => setDrafts((all) => all.filter((draft) => draft.row.key !== row.key))}
                onInvite={async (invites) => {
                    setDrafts((all) => [
                        ...all,
                        ...invites.map(({ request, name, iconUrl }) => ({
                            request,
                            row: {
                                key: `draft-${++draftCounter}`,
                                guestId: typeof request.guest === "number" ? request.guest : undefined,
                                name,
                                iconUrl,
                                reply: null,
                                dietaryPrefs: null,
                                freeText: null,
                                isHost: !!request.is_host,
                                isMe: false,
                                canEditProfile: typeof request.guest !== "number",
                            },
                        })),
                    ])
                }}
                corner={
                    <button className="mc-button mc-button--small mc-text" disabled={saving} onClick={save}>
                        {saving ? "Speichert…" : "Fertig"}
                    </button>
                }
                notice={
                    saveError && (
                        <p className="tab__notice mc-error" role="alert">
                            {saveError}
                        </p>
                    )
                }
                onBack={() => setStep("form")}
                backLabel="Zurück zum Formular"
            />
            {leaveDialog}
            </>
        )
    }

    return (
        <McScreen background={EVENTS_BACKGROUND} className="event-editor mc-screen--dim">
            <main className="event-editor__panel">
                <h1 className="event-editor__title mc-text">{existing ? "Event bearbeiten" : "Event hinzufügen"}</h1>
                <form
                    className="event-editor__form"
                    onSubmit={(event) => {
                        event.preventDefault()
                        if (!ready) return
                        if (existing) save()
                        else setStep("preview")
                    }}
                >
                    <div>
                        <label className="mc-label" htmlFor="event-name">
                            Name
                        </label>
                        <input
                            id="event-name"
                            className="mc-field"
                            value={form.name}
                            autoFocus
                            maxLength={100}
                            aria-describedby="event-name-hint"
                            onChange={(e) => set("name", e.target.value)}
                        />
                        <p id="event-name-hint" className="event-editor__hint mc-muted">
                            {form.name.includes("§") ? <McText text={form.name} color="#ffff55" /> : "Mit §-Codes färbbar, z. B. §6 für Gold"}
                        </p>
                    </div>
                    <div>
                        <label className="mc-label" htmlFor="event-date">
                            Datum und Uhrzeit
                        </label>
                        <input
                            id="event-date"
                            className="mc-field"
                            type="datetime-local"
                            value={form.startsAt}
                            onChange={(e) => set("startsAt", e.target.value)}
                        />
                    </div>
                    <div>
                        <label className="mc-label" htmlFor="event-location">
                            Ort
                        </label>
                        <input
                            id="event-location"
                            className="mc-field"
                            value={form.location}
                            maxLength={200}
                            onChange={(e) => set("location", e.target.value)}
                        />
                    </div>
                    <div>
                        <label className="mc-label" htmlFor="event-description">
                            Beschreibung
                        </label>
                        <AutoTextarea
                            id="event-description"
                            value={form.description}
                            placeholder="Was erwartet die Gäste?"
                            onChange={(e) => set("description", e.target.value)}
                        />
                    </div>
                    <div>
                        <span className="mc-label">Icon</span>
                        <IconPicker
                            current={form.iconUrl}
                            fallback={unknownEvent}
                            presets={false}
                            maxSize={128}
                            size={32}
                            onChange={(icon, iconUrl) => setForm((f) => ({ ...f, icon, iconUrl }))}
                        />
                    </div>

                    {saveError && existing && (
                        <p className="mc-error event-editor__hint" role="alert">
                            {saveError}
                        </p>
                    )}
                    <div className="event-editor__buttons">
                        <button type="submit" className="mc-button mc-text" disabled={!ready || saving}>
                            {existing ? (saving ? "Speichert…" : "Fertig") : "Vorschau"}
                        </button>
                        <button type="button" className="mc-button mc-text" onClick={leave}>
                            Zurück
                        </button>
                    </div>
                </form>
            </main>
            {leaveDialog}
        </McScreen>
    )
}

/* /events/new und /events/:eventId/edit. Beim Bearbeiten erst laden, dann das Formular befüllen. */
function EventEditor({ mode }: { mode: "create" | "edit" }) {
    const eventId = Number(useParams().eventId)
    const existing = useGetEvent(eventId, { query: { enabled: mode === "edit" && Number.isInteger(eventId), retry: false } })

    if (mode === "create") return <Editor />
    if (existing.data?.view === "full") return <Editor key={existing.data.event_id} existing={existing.data} />

    const message = existing.isPending && Number.isInteger(eventId)
        ? null
        : existing.data?.view === "guest" || errorStatus(existing.error) === 404 || !Number.isInteger(eventId)
          ? "Dieses Event kannst du nicht bearbeiten."
          : "Das Event konnte nicht geladen werden. Lade die Seite neu."
    return (
        <McScreen background={EVENTS_BACKGROUND} className="event-editor mc-screen--dim">
            {message && <p className="event-editor__panel mc-muted">{message}</p>}
            <BackArrow to="/events" label="Zurück zu deinen Events" />
        </McScreen>
    )
}

export default EventEditor
